from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict

from app.models.rule import Rule


class EvaluationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    should_alert: bool
    actual_value: float
    expected_value: float
    deviation: float
    context: Dict[str, Any]


@dataclass(frozen=True)
class SafetyCheckContext:
    now: datetime
    data_timestamp: Optional[datetime] = None
    alerts_today: int = 0
    last_alert_at: Optional[datetime] = None
    known_event: bool = False


@dataclass(frozen=True)
class SafetyCheckResult:
    is_safe: bool
    reason: Optional[str] = None


class Evaluator(ABC):
    @abstractmethod
    def evaluate(self, rule: Rule, data: Dict[str, Any]) -> EvaluationResult:
        ...


def apply_safety_checks(rule: Rule, context: SafetyCheckContext) -> SafetyCheckResult:
    checks = rule.safety_checks

    if checks.exclude_known_events and context.known_event:
        return SafetyCheckResult(False, "known_event")

    if checks.data_freshness_hours is not None and context.data_timestamp:
        max_age = timedelta(hours=checks.data_freshness_hours)
        if context.now - context.data_timestamp > max_age:
            return SafetyCheckResult(False, "stale_data")

    if checks.max_alerts_per_day is not None:
        if context.alerts_today >= checks.max_alerts_per_day:
            return SafetyCheckResult(False, "max_alerts_per_day")

    if checks.cooldown_hours is not None and context.last_alert_at:
        cooldown = timedelta(hours=checks.cooldown_hours)
        if context.now - context.last_alert_at < cooldown:
            return SafetyCheckResult(False, "cooldown_active")

    return SafetyCheckResult(True, None)
