from app.evaluators.zscore_outlier import ZScoreOutlierEvaluator
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "anomaly",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {
                "intent": "anomaly_alert",
                "comparison_type": "zscore_outlier",
                "parameters": {"zscore_threshold": 3.0},
            },
            "sql_template_id": "anomaly_zscore",
            "alert_config": {"severity": "medium", "channels": ["slack"]},
            "safety_checks": {},
        }
    )


def test_zscore_alerts():
    rule = build_rule()
    evaluator = ZScoreOutlierEvaluator()
    result = evaluator.evaluate(rule, {"zscore": 4.0, "actual_value": 12, "expected_value": 9})
    assert result.should_alert
