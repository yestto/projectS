from __future__ import annotations

import json
from typing import Optional

import httpx

from app.config import get_settings
from app.observability.logging import get_logger

logger = get_logger(__name__)


class PagerDutyAdapter:
    def __init__(self, routing_key: Optional[str] = None) -> None:
        settings = get_settings()
        self._routing_key = routing_key or settings.pagerduty_routing_key

    async def send_event(self, summary: str, severity: str) -> bool:
        if not self._routing_key:
            logger.warning("pagerduty_not_configured")
            return False

        payload = {
            "routing_key": self._routing_key,
            "event_action": "trigger",
            "payload": {
                "summary": summary,
                "severity": severity,
                "source": "alert-system",
            },
        }
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                "https://events.pagerduty.com/v2/enqueue", json=payload
            )
        return response.status_code == 202
