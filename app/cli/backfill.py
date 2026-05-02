from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta

from app.pipeline.orchestrator import AlertPipeline
from app.scheduler.rule_scheduler import RuleScheduler


async def _run_backfill(pipeline: AlertPipeline, scheduler: RuleScheduler, hours: int) -> None:
    parser = argparse.ArgumentParser(description="Backfill scheduled rules")
    parser.add_argument("--hours", type=int, default=hours)
    args = parser.parse_args()
    now = datetime.utcnow()
    start = now - timedelta(hours=args.hours)

    current = start
    while current <= now:
        due_rules = await scheduler.due_rules(current)
        for due in due_rules:
            prompt = scheduler.build_synthetic_prompt(due.rule)
            await pipeline.run(
                prompt, user_id="scheduler", request_id=str(due.rule.rule_id)
            )
        current += timedelta(hours=1)


def main(pipeline: AlertPipeline, scheduler: RuleScheduler, hours: int = 24) -> None:
    asyncio.run(_run_backfill(pipeline, scheduler, hours))


if __name__ == "__main__":
    raise SystemExit("Backfill CLI must be wired with pipeline dependencies.")
