from __future__ import annotations

from typing import Any, Dict

from app.evaluators.base import EvaluationResult, Evaluator
from app.models.rule import Rule


class AbsoluteThresholdEvaluator(Evaluator):
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        actual = float(data.get("actual_value", 0))
        threshold = float(rule.trigger_conditions.parameters.get("threshold", 0))
        should_alert = actual <= threshold
        return EvaluationResult(
            should_alert=should_alert,
            actual_value=actual,
            expected_value=threshold,
            deviation=threshold - actual,
            context={"threshold": threshold},
        )
