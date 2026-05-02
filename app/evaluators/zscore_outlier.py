from __future__ import annotations

from typing import Any, Dict

from app.evaluators.base import EvaluationResult, Evaluator
from app.models.rule import Rule


class ZScoreOutlierEvaluator(Evaluator):
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        zscore = float(data.get("zscore", 0))
        threshold = float(rule.trigger_conditions.parameters.get("zscore_threshold", 3.0))
        actual = float(data.get("actual_value", 0))
        expected = float(data.get("expected_value", 0))
        should_alert = abs(zscore) >= threshold
        return EvaluationResult(
            should_alert=should_alert,
            actual_value=actual,
            expected_value=expected,
            deviation=zscore,
            context={"zscore": zscore},
        )
