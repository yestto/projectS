from __future__ import annotations

from typing import Optional

from app.config import get_settings
from app.observability.logging import get_logger

logger = get_logger(__name__)

try:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail
except Exception:  # pragma: no cover - optional dependency
    SendGridAPIClient = None
    Mail = None


class EmailAdapter:
    def __init__(self, client: Optional[SendGridAPIClient] = None) -> None:
        settings = get_settings()
        self._client = client
        self._api_key = settings.sendgrid_api_key
        self._from_email = settings.alert_from_email
        self._to_email = settings.alert_to_email

    def send_email(self, subject: str, body: str) -> bool:
        if self._client is None:
            if SendGridAPIClient is None or not self._api_key:
                logger.warning("sendgrid_not_configured")
                return False
            self._client = SendGridAPIClient(self._api_key)
        if not self._from_email or not self._to_email:
            logger.warning("sendgrid_missing_emails")
            return False

        message = Mail(
            from_email=self._from_email,
            to_emails=self._to_email,
            subject=subject,
            plain_text_content=body,
        )
        response = self._client.send(message)
        return 200 <= response.status_code < 300
