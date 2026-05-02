from __future__ import annotations

from typing import Optional

from app.config import get_settings
from app.observability.logging import get_logger

logger = get_logger(__name__)

try:
    from slack_sdk.web.async_client import AsyncWebClient
except Exception:  # pragma: no cover - optional dependency
    AsyncWebClient = None


class SlackAdapter:
    def __init__(self, client: Optional[AsyncWebClient] = None) -> None:
        settings = get_settings()
        self._client = client
        self._token = settings.slack_bot_token

    async def send_message(self, channel: str, text: str) -> bool:
        if self._client is None:
            if AsyncWebClient is None or not self._token:
                logger.warning("slack_not_configured")
                return False
            self._client = AsyncWebClient(token=self._token)

        response = await self._client.chat_postMessage(channel=channel, text=text)
        return bool(response.get("ok"))
