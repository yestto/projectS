from app.evaluators.absolute_threshold import AbsoluteThresholdEvaluator
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "stockout",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {
                "intent": "stockout_alert",
                "comparison_type": "absolute_threshold",
                "parameters": {"threshold": 0},
            },
            "sql_template_id": "inventory_check",
            "alert_config": {"severity": "critical", "channels": ["slack"]},
            "safety_checks": {},
        }
    )


def test_absolute_threshold_alerts():
    rule = build_rule()
    evaluator = AbsoluteThresholdEvaluator()
    result = evaluator.evaluate(rule, {"actual_value": 0})
    assert result.should_alert
    assert result.expected_value == 0.0
