from app.evaluators.percentage_drop import PercentageDropEvaluator
from app.models.rule import Rule, RuleStatus


def build_rule():
    return Rule.model_validate(
        {
            "rule_id": "low_sales",
            "version": "v1",
            "status": RuleStatus.active,
            "created_by": "tester",
            "trigger_conditions": {
                "intent": "low_sales_alert",
                "comparison_type": "percentage_drop",
                "parameters": {"drop_threshold_pct": 20},
            },
            "sql_template_id": "sales_drop_compare",
            "alert_config": {"severity": "high", "channels": ["slack"]},
            "safety_checks": {},
        }
    )


def test_percentage_drop_alerts():
    rule = build_rule()
    evaluator = PercentageDropEvaluator()
    result = evaluator.evaluate(rule, {"actual_value": 60, "expected_value": 100})
    assert result.should_alert
    assert result.deviation == 40.0
