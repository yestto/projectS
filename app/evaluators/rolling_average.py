from __future__ import annotations

from typing import Any, Dict

from app.evaluators.base import EvaluationResult, Evaluator
from app.models.rule import Rule


class RollingAverageEvaluator(Evaluator):
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        actual = float(data.get("actual_value", 0))
        expected = float(data.get("expected_value", 0))
        tolerance = float(rule.trigger_conditions.parameters.get("tolerance", 0))
        deviation = actual - expected
        should_alert = abs(deviation) >= tolerance
        return EvaluationResult(
            should_alert=should_alert,
            actual_value=actual,
            expected_value=expected,
            deviation=deviation,
            context={"tolerance": tolerance},
        )
