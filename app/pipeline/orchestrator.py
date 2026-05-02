from __future__ import annotations

import time
import uuid
from contextlib import nullcontext
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import text

from app.config import get_settings
from app.evaluators.base import SafetyCheckContext, apply_safety_checks
from app.evaluators.factory import EvaluatorFactory
from app.models.alert import Alert
from app.models.audit_log import AuditLogModel
from app.models.rule import Rule
from app.observability.logging import get_logger
from app.observability.metrics import record_rule_outcome, record_stage_duration
from app.observability.tracing import get_tracer
from app.redis_client import get_redis
from app.repositories.rule_repository import RuleRepository
from app.services.alert_service import AlertService
from app.services.intent_classifier import IntentClassifier
from app.services.sql_validator import SQLValidator
from app.services.template_engine import TemplateEngine
from app.middleware.rate_limit import rate_limit_check

logger = get_logger(__name__)


class AlertPipeline:
    def __init__(
        self,
        session_factory,
        rule_repository: RuleRepository,
        template_engine: TemplateEngine,
        intent_classifier: IntentClassifier,
        alert_service: AlertService,
    ) -> None:
        self._settings = get_settings()
        self._session_factory = session_factory
        self._rule_repository = rule_repository
        self._template_engine = template_engine
        self._intent_classifier = intent_classifier
        self._alert_service = alert_service
        self._validator = SQLValidator()
        self._tracer = get_tracer("alert_pipeline")

    async def run(self, prompt: str, user_id: str, request_id: str) -> Dict[str, Any]:
        trace_id = str(uuid.uuid4())
        start_time = time.perf_counter()

        try:
            return await self._run_inner(prompt, user_id, request_id, trace_id, start_time)
        except Exception as exc:
            logger.error("pipeline_error", error=str(exc))
            return self._response(request_id, "error", None, "pipeline_error", None, trace_id)

    async def _run_inner(
        self, prompt: str, user_id: str, request_id: str, trace_id: str, start_time: float
    ) -> Dict[str, Any]:

        stage_start = time.perf_counter()
        with self._span("rate_limit"):
            allowed, _count = await self._rate_limit(user_id)
        record_stage_duration("rate_limit", time.perf_counter() - stage_start)
        if not allowed:
            return self._response(request_id, "rejected", None, "rate_limited", None, trace_id)

        stage_start = time.perf_counter()
        with self._span("intent_classification"):
            intent_result = await self._intent_classifier.classify(prompt)
        record_stage_duration("intent", time.perf_counter() - stage_start)
        if not intent_result.is_safe:
            return self._response(
                request_id,
                "rejected",
                None,
                intent_result.rejection_reason or "unsafe_prompt",
                None,
                trace_id,
            )
        if intent_result.intent == "unknown":
            return self._response(request_id, "rejected", None, "unknown_intent", None, trace_id)

        stage_start = time.perf_counter()
        with self._span("rule_lookup"):
            rules = await self._rule_repository.search_rules_by_intent(
                intent_result.intent, intent_result.entities.model_dump()
            )
        record_stage_duration("rule_lookup", time.perf_counter() - stage_start)
        if not rules:
            return self._response(request_id, "no_alert", None, "no_matching_rule", None, trace_id)

        rule = rules[0]

        stage_start = time.perf_counter()
        with self._span("template_render"):
            params = self._build_params(rule, intent_result.entities.model_dump())
            sql = self._template_engine.render(rule.sql_template_id, params)
            sql = self._validator.enforce_row_limit(sql, self._settings.max_query_rows)
        record_stage_duration("template", time.perf_counter() - stage_start)

        stage_start = time.perf_counter()
        with self._span("query_execute"):
            data = await self._execute_query(sql, params)
        record_stage_duration("query", time.perf_counter() - stage_start)
        if data is None:
            return self._response(request_id, "error", rule.rule_id, "query_failed", None, trace_id)

        stage_start = time.perf_counter()
        with self._span("rule_evaluate"):
            evaluation = self._evaluate_rule(rule, data)
        record_stage_duration("evaluate", time.perf_counter() - stage_start)
        if not evaluation.should_alert:
            record_rule_outcome(rule.rule_id, "no_alert")
            return self._response(request_id, "no_alert", rule.rule_id, "threshold_not_met", None, trace_id)

        stage_start = time.perf_counter()
        with self._span("safety_checks"):
            data_timestamp = data.get("data_timestamp")
            if isinstance(data_timestamp, str):
                try:
                    data_timestamp = datetime.fromisoformat(data_timestamp)
                except ValueError:
                    data_timestamp = None
            safety_result = apply_safety_checks(
                rule,
                SafetyCheckContext(
                    now=datetime.utcnow(),
                    data_timestamp=data_timestamp,
                    alerts_today=0,
                    last_alert_at=None,
                    known_event=False,
                ),
            )
        record_stage_duration("safety", time.perf_counter() - stage_start)
        if not safety_result.is_safe:
            record_rule_outcome(rule.rule_id, "safety_blocked")
            return self._response(
                request_id,
                "no_alert",
                rule.rule_id,
                safety_result.reason or "safety_blocked",
                None,
                trace_id,
            )

        stage_start = time.perf_counter()
        with self._span("alert_dispatch"):
            alert = Alert(
                rule_id=rule.rule_id,
                idempotency_key=self._alert_service.generate_idempotency_key(
                    rule.rule_id, intent_result.intent, datetime.utcnow().strftime("%Y%m%d%H")
                ),
                severity=rule.alert_config.severity,
                payload={
                    "rule_id": rule.rule_id,
                    "intent": intent_result.intent,
                    "entities": intent_result.entities.model_dump(),
                    "evaluation": evaluation.model_dump(),
                },
                channels=[],
                fired_at=datetime.utcnow(),
            )
            alert_result = await self._alert_service.dispatch(alert)
        record_stage_duration("dispatch", time.perf_counter() - stage_start)

        await self._audit_log(request_id, user_id, rule.rule_id, alert_result.status)

        total = time.perf_counter() - start_time
        record_stage_duration("pipeline_total", total)

        status = "alert_fired" if alert_result.status == "sent" else alert_result.status
        record_rule_outcome(rule.rule_id, status)
        return self._response(
            request_id,
            status,
            rule.rule_id,
            alert_result.message,
            alert.model_dump(mode="json"),
            trace_id,
        )

    def _span(self, name: str):
        if self._tracer is None:
            return nullcontext()
        return self._tracer.start_as_current_span(name)

    async def _rate_limit(self, user_id: str) -> tuple[bool, int]:
        try:
            redis_client = await get_redis()
            key = f"user:{user_id}"
            return await rate_limit_check(
                redis_client, key, self._settings.rate_limit_per_minute, 60
            )
        except Exception:
            return True, 0

    def _build_params(self, rule: Rule, entities: Dict[str, Any]) -> Dict[str, Any]:
        params = dict(entities)
        params.update(rule.trigger_conditions.parameters)
        return {k: v for k, v in params.items() if v is not None}

    async def _execute_query(self, sql: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        async with self._session_factory() as session:
            if session.get_bind().dialect.name == "postgresql":
                if self._settings.readonly_role:
                    await session.execute(text(f"SET ROLE {self._settings.readonly_role}"))
                await session.execute(text("SET LOCAL statement_timeout = '30s'"))
                await self._check_query_cost(session, sql, params)

            result = await session.execute(text(sql), params)
            row = result.mappings().first()
            return dict(row) if row else None

    async def _check_query_cost(self, session, sql: str, params: Dict[str, Any]) -> None:
        if session.get_bind().dialect.name != "postgresql":
            return
        explain = await session.execute(text(f"EXPLAIN (FORMAT JSON) {sql}"), params)
        rows = explain.fetchall()
        if not rows:
            return
        plan = rows[0][0]
        total_cost = plan[0]["Plan"].get("Total Cost", 0)
        if total_cost > self._settings.query_cost_threshold:
            raise ValueError("Query cost too high")

    def _evaluate_rule(self, rule: Rule, data: Dict[str, Any]):
        comparison_type = rule.trigger_conditions.comparison_type or "percentage_drop"
        evaluator = EvaluatorFactory.get(comparison_type)
        return evaluator.evaluate(rule, data)

    async def _audit_log(self, request_id: str, user_id: str, rule_id: str, status: str) -> None:
        try:
            request_uuid = uuid.UUID(request_id)
        except ValueError:
            request_uuid = uuid.uuid4()
        async with self._session_factory() as session:
            audit = AuditLogModel(
                request_id=request_uuid,
                user_id=user_id,
                action="alert_pipeline",
                resource_type="rule",
                resource_id=rule_id,
                details={"status": status},
            )
            session.add(audit)
            await session.commit()

    def _response(
        self,
        request_id: str,
        status: str,
        rule_id: Optional[str],
        reason: str,
        alert_details: Optional[Dict[str, Any]],
        trace_id: str,
    ) -> Dict[str, Any]:
        return {
            "request_id": request_id,
            "status": status,
            "rule_id": rule_id,
            "reason": reason,
            "alert_details": alert_details,
            "trace_id": trace_id,
        }
