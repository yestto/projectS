from __future__ import annotations

from datetime import datetime

from prefect import flow

from app.pipeline.orchestrator import AlertPipeline
from app.scheduler.rule_scheduler import RuleScheduler


@flow(name="scheduled_alerts")
async def scheduled_alerts(pipeline: AlertPipeline, scheduler: RuleScheduler) -> None:
    due_rules = await scheduler.due_rules(datetime.utcnow())
    for due in due_rules:
        prompt = scheduler.build_synthetic_prompt(due.rule)
        await pipeline.run(prompt, user_id="scheduler", request_id=str(due.rule.rule_id))
