from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, JSON, String, TypeDecorator, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

try:
    from pgvector.sqlalchemy import Vector as PgVector
except Exception:  # pragma: no cover - optional dependency for non-Postgres tests
    PgVector = None

class JSONBType(TypeDecorator):
    """Fallback to JSON for non-Postgres dialects."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB)
        return dialect.type_descriptor(JSON)


class EmbeddingVector(TypeDecorator):
    """Use pgvector on Postgres; JSON elsewhere for tests."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and PgVector is not None:
            return dialect.type_descriptor(PgVector(self.dim))
        return dialect.type_descriptor(JSON)

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return list(value)

    def process_result_value(self, value, dialect):
        return value


class RuleStatus(str, Enum):
    active = "active"
    draft = "draft"
    deprecated = "deprecated"


class TriggerConditions(BaseModel):
    model_config = ConfigDict(extra="allow")

    intent: str
    comparison_type: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)


class AlertConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    severity: str
    channels: List[str] = Field(default_factory=list)
    message_template: Optional[str] = None


class SafetyChecks(BaseModel):
    model_config = ConfigDict(extra="allow")

    max_alerts_per_day: Optional[int] = None
    data_freshness_hours: Optional[int] = None
    cooldown_hours: Optional[int] = None
    exclude_known_events: Optional[bool] = None


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    version: str
    status: RuleStatus
    created_by: str
    trigger_conditions: TriggerConditions
    sql_template_id: str
    alert_config: AlertConfig
    safety_checks: SafetyChecks
    schedule: Optional[str] = None
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class RuleModel(Base):
    __tablename__ = "rules"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    definition: Mapped[Dict[str, Any]] = mapped_column(JSONBType(), nullable=False)
    embedding: Mapped[Optional[List[float]]] = mapped_column(EmbeddingVector(1536))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)


def rule_from_record(record: RuleModel) -> Rule:
    return Rule.model_validate(record.definition)
