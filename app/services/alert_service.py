from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import update

from app.adapters.email_adapter import EmailAdapter
from app.adapters.pagerduty_adapter import PagerDutyAdapter
from app.adapters.slack_adapter import SlackAdapter
from app.config import get_settings
from app.models.alert import Alert, AlertDLQModel, AlertHistoryModel, AlertResult
from app.models.rule import RuleModel, RuleStatus
from app.observability.logging import get_logger
from app.observability.metrics import record_alert
from app.redis_client import get_redis

logger = get_logger(__name__)


class AlertService:
    def __init__(
        self,
        session_factory,
        slack_adapter: Optional[SlackAdapter] = None,
        email_adapter: Optional[EmailAdapter] = None,
        pagerduty_adapter: Optional[PagerDutyAdapter] = None,
        redis_client=None,
    ) -> None:
        self._settings = get_settings()
        self._session_factory = session_factory
        self._slack = slack_adapter or SlackAdapter()
        self._email = email_adapter or EmailAdapter()
        self._pagerduty = pagerduty_adapter or PagerDutyAdapter()
        self._redis_client = redis_client

    def generate_idempotency_key(self, rule_id: str, entity_id: str, time_bucket: str) -> str:
        raw = f"{rule_id}:{entity_id}:{time_bucket}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    async def dispatch(self, alert: Alert) -> AlertResult:
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                acquired = await self._acquire_idempotency(redis_client, alert.idempotency_key)
            except Exception as exc:
                logger.warning("redis_idempotency_unavailable", error=str(exc))
                redis_client = None
            else:
                if not acquired:
                    return AlertResult(
                        status="duplicate", message="Duplicate alert", channels=[]
                    )

        channels = self._route_severity(alert.severity)
        alert.channels = channels

        failures: List[str] = []
        for channel in channels:
            ok = await self._send_channel(channel, alert)
            if not ok:
                failures.append(channel)

        status = "sent" if not failures else "failed"
        alert.status = status
        alert.dispatched_at = datetime.utcnow()

        await self._log_history(alert)

        if failures:
            await self._write_dlq(alert, ",".join(failures))

        if redis_client is not None:
            try:
                await self._check_circuit_breaker(alert.rule_id, redis_client)
            except Exception as exc:
                logger.warning("redis_circuit_breaker_unavailable", error=str(exc))

        if status == "sent":
            record_alert(alert.rule_id, alert.severity)
        message = "Alert dispatched" if status == "sent" else "Alert dispatch failed"
        return AlertResult(status=status, message=message, channels=channels)

    async def _get_redis(self):
        if self._redis_client is not None:
            return self._redis_client
        try:
            return await get_redis()
        except Exception:
            return None

    async def _acquire_idempotency(self, redis_client, key: str) -> bool:
        ttl = int(self._settings.dedup_window_hours * 3600)
        result = await redis_client.set(key, "1", nx=True, ex=ttl)
        return bool(result)

    def _route_severity(self, severity: str) -> List[str]:
        if severity == "critical":
            return ["pagerduty", "slack_incidents"]
        if severity == "high":
            return ["slack_alerts", "email"]
        if severity == "medium":
            return ["slack_digest"]
        return ["email_digest"]

    async def _send_channel(self, channel: str, alert: Alert) -> bool:
        payload_text = json.dumps(alert.payload)
        if channel == "pagerduty":
            return await self._pagerduty.send_event(payload_text, alert.severity)
        if channel == "slack_incidents":
            return await self._slack.send_message(
                self._settings.slack_incidents_channel, payload_text
            )
        if channel == "slack_alerts":
            return await self._slack.send_message(
                self._settings.slack_alerts_channel, payload_text
            )
        if channel == "slack_digest":
            return await self._slack.send_message(
                self._settings.slack_digest_channel, payload_text
            )
        if channel == "email":
            return self._email.send_email("Alert", payload_text)
        if channel == "email_digest":
            return self._email.send_email("Alert Digest", payload_text)
        return False

    async def _log_history(self, alert: Alert) -> None:
        async with self._session_factory() as session:
            record = AlertHistoryModel(
                rule_id=alert.rule_id,
                idempotency_key=alert.idempotency_key,
                severity=alert.severity,
                payload=alert.payload,
                fired_at=alert.fired_at or datetime.utcnow(),
                dispatched_at=alert.dispatched_at,
                channels=alert.channels,
                status=alert.status,
            )
            session.add(record)
            await session.commit()

    async def _write_dlq(self, alert: Alert, failure_reason: str) -> None:
        async with self._session_factory() as session:
            record = AlertDLQModel(
                alert_id=alert.alert_id or uuid.uuid4(),
                failure_reason=failure_reason,
                retry_count=0,
                next_retry_at=datetime.utcnow() + timedelta(minutes=5),
                payload=alert.model_dump(mode="json"),
            )
            session.add(record)
            await session.commit()

    async def _check_circuit_breaker(self, rule_id: str, redis_client) -> None:
        key = f"storm:{rule_id}"
        count = await redis_client.incr(key)
        if count == 1:
            await redis_client.expire(key, self._settings.alert_storm_window_minutes * 60)
        if count > self._settings.alert_storm_threshold:
            await self._pause_rule(rule_id)
            await self._slack.send_message(
                self._settings.alert_storm_channel,
                f"Alert storm detected for rule {rule_id}. Rule paused.",
            )

    async def _pause_rule(self, rule_id: str) -> None:
        async with self._session_factory() as session:
            stmt = (
                update(RuleModel)
                .where(RuleModel.rule_id == rule_id)
                .values(status=RuleStatus.draft.value)
            )
            await session.execute(stmt)
            await session.commit()
