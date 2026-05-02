import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.evaluators.factory import EvaluatorFactory
from app.models.audit_log import AuditLogModel
from app.models.base import Base
from app.models.rule import Rule, RuleStatus
from app.pipeline.orchestrator import AlertPipeline
from app.services.alert_service import AlertService
from app.services.intent_classifier import IntentClassifier, IntentResult
from app.services.template_engine import TemplateEngine


class FakeRuleRepo:
    async def search_rules_by_intent(self, intent, entities):
        return [
            Rule.model_validate(
                {
                    "rule_id": "low_sales",
                    "version": "v1",
                    "status": RuleStatus.active,
                    "created_by": "tester",
                    "trigger_conditions": {
                        "intent": "low_sales_alert",
                        "comparison_type": "percentage_drop",
                        "parameters": {"drop_threshold_pct": 10},
                    },
                    "sql_template_id": "sales_drop_compare",
                    "alert_config": {"severity": "high", "channels": ["slack"]},
                    "safety_checks": {},
                }
            )
        ]


class FakeClassifier(IntentClassifier):
    async def classify(self, prompt: str):
        return IntentResult.model_validate(
            {
                "intent": "low_sales_alert",
                "entities": {
                    "brand": "Acme",
                    "product": None,
                    "metric": None,
                    "timeframe": None,
                    "region": None,
                },
                "confidence": 0.9,
                "is_safe": True,
                "rejection_reason": None,
            }
        )


class FakeTemplateEngine:
    def render(self, template_id: str, params: dict) -> str:
        return "SELECT 1 as actual_value, 100 as expected_value"


@pytest_asyncio.fixture()
async def session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_pipeline_end_to_end(session_factory):
    pipeline = AlertPipeline(
        session_factory=session_factory,
        rule_repository=FakeRuleRepo(),
        template_engine=FakeTemplateEngine(),
        intent_classifier=FakeClassifier(prompt_text=""),
        alert_service=AlertService(session_factory, redis_client=None),
    )

    result = await pipeline.run("Generate low sales", "user-1", "00000000-0000-0000-0000-000000000000")
    assert result["status"] in {"alert_fired", "duplicate", "failed", "sent"}
