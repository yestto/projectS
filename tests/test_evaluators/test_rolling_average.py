from app.evaluators.rolling_average import RollingAverageEvaluator
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "rolling",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {
                "intent": "anomaly_alert",
                "comparison_type": "rolling_average",
                "parameters": {"tolerance": 5},
            },
            "sql_template_id": "anomaly_zscore",
            "alert_config": {"severity": "medium", "channels": ["slack"]},
            "safety_checks": {},
        }
    )


def test_rolling_average_alerts():
    rule = build_rule()
    evaluator = RollingAverageEvaluator()
    result = evaluator.evaluate(rule, {"actual_value": 20, "expected_value": 10})
    assert result.should_alert
