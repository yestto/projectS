from app.evaluators.composite import CompositeEvaluator
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "composite",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {
                "intent": "anomaly_alert",
                "comparison_type": "composite",
                "parameters": {"mode": "OR"},
            },
            "sql_template_id": "anomaly_zscore",
            "alert_config": {"severity": "medium", "channels": ["slack"]},
            "safety_checks": {},
        }
    )


def test_composite_or():
    rule = build_rule()
    evaluator = CompositeEvaluator()
    result = evaluator.evaluate(
        rule,
        {
            "results": [{"should_alert": False}, {"should_alert": True}],
            "actual_value": 0,
            "expected_value": 0,
            "deviation": 0,
        },
    )
    assert result.should_alert
