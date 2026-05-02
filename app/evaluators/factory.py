from __future__ import annotations

from app.evaluators.absolute_threshold import AbsoluteThresholdEvaluator
from app.evaluators.base import Evaluator
from app.evaluators.composite import CompositeEvaluator
from app.evaluators.percentage_drop import PercentageDropEvaluator
from app.evaluators.rolling_average import RollingAverageEvaluator
from app.evaluators.zscore_outlier import ZScoreOutlierEvaluator


class EvaluatorFactory:
    _registry = {
        "percentage_drop": PercentageDropEvaluator,
        "absolute_threshold": AbsoluteThresholdEvaluator,
        "zscore_outlier": ZScoreOutlierEvaluator,
        "rolling_average": RollingAverageEvaluator,
        "composite": CompositeEvaluator,
    }

    @classmethod
    def get(cls, comparison_type: str) -> Evaluator:
        evaluator_cls = cls._registry.get(comparison_type)
        if evaluator_cls is None:
            raise ValueError(f"Unknown comparison type: {comparison_type}")
        return evaluator_cls()
