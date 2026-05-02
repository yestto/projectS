from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from app.models.rule import Rule
from app.observability.logging import get_logger
from app.redis_client import get_redis
from app.repositories.rule_repository import RuleRepository

try:
    from croniter import croniter
except Exception:  # pragma: no cover - optional dependency
    croniter = None

logger = get_logger(__name__)


@dataclass
class DueRule:
    rule: Rule
    scheduled_for: datetime


class RuleScheduler:
    def __init__(self, rule_repository: RuleRepository) -> None:
        self._rule_repository = rule_repository
        self._last_runs: dict[str, datetime] = {}

    async def due_rules(self, now: Optional[datetime] = None) -> List[DueRule]:
        if croniter is None:
            raise RuntimeError("croniter is required for scheduling")

        now = now or datetime.utcnow()
        rules = await self._rule_repository.get_active_rules()
        due: List[DueRule] = []
        try:
            redis_client = await get_redis()
        except Exception:
            redis_client = None

        for rule in rules:
            if not rule.schedule:
                continue
            state_key = f"schedule:{rule.rule_id}"
            last_run = None
            if redis_client is not None:
                try:
                    last_run_str = await redis_client.get(state_key)
                except Exception as exc:
                    logger.warning("scheduler_redis_unavailable", error=str(exc))
                    redis_client = None
                    last_run_str = None
                last_run = datetime.fromisoformat(last_run_str) if last_run_str else None
            if last_run is None:
                last_run = self._last_runs.get(rule.rule_id)

            if last_run is None:
                due.append(DueRule(rule=rule, scheduled_for=now))
                if redis_client is not None:
                    try:
                        await redis_client.set(state_key, now.isoformat())
                    except Exception as exc:
                        logger.warning("scheduler_redis_unavailable", error=str(exc))
                        redis_client = None
                self._last_runs[rule.rule_id] = now
                continue

            itr = croniter(rule.schedule, last_run)
            next_run = itr.get_next(datetime)
            if next_run <= now:
                due.append(DueRule(rule=rule, scheduled_for=next_run))
                if redis_client is not None:
                    try:
                        await redis_client.set(state_key, now.isoformat())
                    except Exception as exc:
                        logger.warning("scheduler_redis_unavailable", error=str(exc))
                        redis_client = None
                self._last_runs[rule.rule_id] = now

        return due

    @staticmethod
    def build_synthetic_prompt(rule: Rule) -> str:
        return f"Generate alerts for rule {rule.rule_id}"