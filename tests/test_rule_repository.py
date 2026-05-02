import json

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.audit_log import AuditLogModel
from app.models.base import Base
from app.models.rule import Rule, RuleStatus
from app.repositories.rule_repository import RuleRepository


def build_rule(rule_id: str, intent: str, status: str = "active") -> dict:
    return {
        "rule_id": rule_id,
        "version": "v1",
        "status": status,
        "created_by": "tester",
        "description": "Test rule",
        "tags": ["test"],
        "trigger_conditions": {
            "intent": intent,
            "comparison_type": "percentage_drop",
            "parameters": {"drop_threshold_pct": 10},
        },
        "sql_template_id": "sales_drop_compare",
        "alert_config": {
            "severity": "high",
            "channels": ["slack"],
            "message_template": "Sales dropped",
        },
        "safety_checks": {
            "max_alerts_per_day": 1,
            "data_freshness_hours": 6,
            "cooldown_hours": 1,
            "exclude_known_events": False,
        },
    }


@pytest_asyncio.fixture()
async def session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


def test_rule_validation():
    rule = Rule.model_validate(build_rule("low_sales", "low_sales_alert"))
    assert rule.rule_id == "low_sales"
    assert rule.status == RuleStatus.active


@pytest.mark.asyncio
async def test_repository_loads_rules(tmp_path, session_factory):
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    (rules_dir / "low_sales.json").write_text(
        json.dumps(build_rule("low_sales", "low_sales_alert")), encoding="utf-8"
    )

    repo = RuleRepository(session_factory, rules_dir)
    await repo.load_rules_from_disk()

    rule = await repo.get_rule_by_id("low_sales")
    assert rule.rule_id == "low_sales"

    active_rules = await repo.get_active_rules()
    assert len(active_rules) == 1

    matches = await repo.search_rules_by_intent("low_sales_alert", {"brand": "X"})
    assert matches


@pytest.mark.asyncio
async def test_audit_log_on_change(tmp_path, session_factory):
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    rule_path = rules_dir / "low_sales.json"
    rule_path.write_text(
        json.dumps(build_rule("low_sales", "low_sales_alert")), encoding="utf-8"
    )

    repo = RuleRepository(session_factory, rules_dir)
    await repo.load_rules_from_disk()

    updated = build_rule("low_sales", "low_sales_alert")
    updated["version"] = "v2"
    rule_path.write_text(json.dumps(updated), encoding="utf-8")
    await repo.refresh_from_disk()

    async with session_factory() as session:
        result = await session.execute(select(AuditLogModel))
        rows = result.scalars().all()
        assert len(rows) == 2
