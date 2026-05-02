from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from celery import Celery
from sqlalchemy import select, update

from app.config import get_settings
from app.models.alert import Alert, AlertDLQModel
from app.services.alert_service import AlertService
from app.adapters.slack_adapter import SlackAdapter
from app.db import create_sessionmaker

celery_app = Celery("alert_dlq")


@celery_app.task(name="dlq_retry")
def retry_dlq() -> None:
    asyncio.run(_retry_async())


async def _retry_async() -> None:
    settings = get_settings()
    session_factory = create_sessionmaker()
    alert_service = AlertService(session_factory)
    slack = SlackAdapter()

    async with session_factory() as session:
        stmt = select(AlertDLQModel).where(
            AlertDLQModel.next_retry_at <= datetime.utcnow()
        )
        result = await session.execute(stmt)
        entries = result.scalars().all()

    for entry in entries:
        if entry.retry_count >= 5:
            await slack.send_message(
                settings.slack_incidents_channel,
                f"DLQ alert {entry.alert_id} exceeded retry limit.",
            )
            async with session_factory() as session:
                await session.execute(
                    update(AlertDLQModel)
                    .where(AlertDLQModel.id == entry.id)
                    .values(next_retry_at=None, retry_count=entry.retry_count)
                )
                await session.commit()
            continue
        alert = Alert.model_validate(entry.payload)
        result = await alert_service.dispatch(alert)
        async with session_factory() as session:
            if result.status == "sent":
                await session.delete(entry)
            else:
                next_retry = datetime.utcnow() + timedelta(minutes=5)
                await session.execute(
                    update(AlertDLQModel)
                    .where(AlertDLQModel.id == entry.id)
                    .values(
                        retry_count=entry.retry_count + 1,
                        next_retry_at=next_retry,
                    )
                )
            await session.commit()
