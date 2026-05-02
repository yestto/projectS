from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, JSON, String, TypeDecorator, Uuid, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class JSONBType(TypeDecorator):
    """Fallback to JSON for non-Postgres dialects."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB)
        return dialect.type_descriptor(JSON)


class ChannelsType(TypeDecorator):
    """Use ARRAY(String) on Postgres, JSON elsewhere."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(String))
        return dialect.type_descriptor(JSON)


class Alert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_id: Optional[uuid.UUID] = None
    rule_id: str
    idempotency_key: str
    severity: str
    payload: Dict[str, Any]
    channels: List[str]
    status: str = "pending"
    fired_at: Optional[datetime] = None
    dispatched_at: Optional[datetime] = None


class AlertResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    message: str
    alert_id: Optional[uuid.UUID] = None
    channels: List[str] = Field(default_factory=list)


class AlertHistoryModel(Base):
    __tablename__ = "alert_history"

    alert_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), unique=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONBType(), nullable=False)
    fired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    channels: Mapped[List[str]] = mapped_column(ChannelsType(), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class AlertDLQModel(Base):
    __tablename__ = "alert_dlq"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    alert_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    failure_reason: Mapped[str] = mapped_column(String, nullable=False)
    retry_count: Mapped[int] = mapped_column(default=0, nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONBType(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
