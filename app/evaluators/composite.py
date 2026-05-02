from __future__ import annotations

from typing import Any, Dict, List

from app.evaluators.base import EvaluationResult, Evaluator
from app.models.rule import Rule


class CompositeEvaluator(Evaluator):
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        results: List[Dict[str, Any]] = data.get("results", [])
        mode = rule.trigger_conditions.parameters.get("mode", "AND").upper()

        evaluations = [r.get("should_alert", False) for r in results]
        if mode == "OR":
            should_alert = any(evaluations)
        else:
            should_alert = all(evaluations) if evaluations else False

        actual = float(data.get("actual_value", 0))
        expected = float(data.get("expected_value", 0))
        deviation = float(data.get("deviation", 0))

        return EvaluationResult(
            should_alert=should_alert,
            actual_value=actual,
            expected_value=expected,
            deviation=deviation,
            context={"mode": mode, "results": results},
        )
