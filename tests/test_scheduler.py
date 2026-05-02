from datetime import datetime

import pytest

from app.models.rule import Rule, RuleStatus
from app.scheduler.rule_scheduler import RuleScheduler


class FakeRuleRepo:
    async def get_active_rules(self):
        return [
            Rule.model_validate(
                {
                    "rule_id": "low_sales",
                    "version": "v1",
                    "status": RuleStatus.active,
                    "created_by": "tester",
                    "schedule": "*/5 * * * *",
                    "trigger_conditions": {"intent": "low_sales_alert"},
                    "sql_template_id": "sales_drop_compare",
                    "alert_config": {"severity": "high", "channels": ["slack"]},
                    "safety_checks": {},
                }
            )
        ]


@pytest.mark.asyncio
async def test_due_rules(monkeypatch):
    scheduler = RuleScheduler(FakeRuleRepo())
    now = datetime.utcnow()
    try:
        due = await scheduler.due_rules(now)
    except RuntimeError:
        pytest.skip("croniter not installed")
    assert due
