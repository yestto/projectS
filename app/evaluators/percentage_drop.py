from __future__ import annotations

from typing import Any, Dict

from app.evaluators.base import EvaluationResult, Evaluator
from app.models.rule import Rule


class PercentageDropEvaluator(Evaluator):
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        actual = float(data.get("actual_value", 0))
        expected = float(data.get("expected_value", 0))
        threshold = float(rule.trigger_conditions.parameters.get("drop_threshold_pct", 0))

        if expected <= 0:
            drop_pct = 0.0
        else:
            drop_pct = ((expected - actual) / expected) * 100.0

        should_alert = drop_pct >= threshold
        return EvaluationResult(
            should_alert=should_alert,
            actual_value=actual,
            expected_value=expected,
            deviation=drop_pct,
            context={"deviation_pct": drop_pct},
        )
