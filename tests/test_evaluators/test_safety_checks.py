from datetime import datetime, timedelta

from app.evaluators.base import SafetyCheckContext, apply_safety_checks
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "safe",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {"intent": "low_sales_alert"},
            "sql_template_id": "sales_drop_compare",
            "alert_config": {"severity": "high", "channels": ["slack"]},
            "safety_checks": {
                "max_alerts_per_day": 1,
                "data_freshness_hours": 1,
                "cooldown_hours": 2,
                "exclude_known_events": True,
            },
        }
    )


def test_safety_checks_block_stale_data():
    rule = build_rule()
    context = SafetyCheckContext(
        now=datetime.utcnow(),
        data_timestamp=datetime.utcnow() - timedelta(hours=3),
        alerts_today=0,
        last_alert_at=None,
        known_event=False,
    )
    result = apply_safety_checks(rule, context)
    assert not result.is_safe
    assert result.reason == "stale_data"
