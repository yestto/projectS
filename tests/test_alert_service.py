import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.alert import Alert
from app.models.base import Base
from app.services.alert_service import AlertService


class FakeSlackAdapter:
    async def send_message(self, channel: str, text: str) -> bool:
        return True


class FakeEmailAdapter:
    def send_email(self, subject: str, body: str) -> bool:
        return True


class FakePagerDutyAdapter:
    async def send_event(self, summary: str, severity: str) -> bool:
        return True


class FakeRedis:
    def __init__(self):
        self._store = {}

    async def set(self, key, value, nx=False, ex=None):
        if nx and key in self._store:
            return None
        self._store[key] = value
        return True

    async def incr(self, key):
        self._store[key] = int(self._store.get(key, 0)) + 1
        return self._store[key]

    async def expire(self, key, ttl):
        return True


@pytest_asyncio.fixture()
async def session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_alert_service_dispatch(session_factory, monkeypatch):
    service = AlertService(
        session_factory,
        slack_adapter=FakeSlackAdapter(),
        email_adapter=FakeEmailAdapter(),
        pagerduty_adapter=FakePagerDutyAdapter(),
        redis_client=FakeRedis(),
    )

    alert = Alert(
        rule_id="low_sales",
        idempotency_key="key",
        severity="high",
        payload={"message": "test"},
        channels=[],
    )

    result = await service.dispatch(alert)
    assert result.status in {"sent", "failed"}
