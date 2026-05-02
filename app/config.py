from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    env: str = "local"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/alert_system"
    )
    readonly_role: str = "alerts_readonly"

    redis_url: str = "redis://localhost:6379/0"

    rules_dir: Path = Path("rules/definitions")
    sql_templates_dir: Path = Path("sql_templates")
    prompts_dir: Path = Path("app/prompts")

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 5
    llm_cache_ttl_seconds: int = 300
    llm_max_retries: int = 3

    rate_limit_per_minute: int = 10

    alert_storm_threshold: int = 100
    alert_storm_window_minutes: int = 10
    dedup_window_hours: int = 6
    alert_storm_channel: str = "#incidents"

    query_cost_threshold: float = 100000.0
    max_query_rows: int = 10000

    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None

    slack_bot_token: Optional[str] = None
    slack_alerts_channel: str = "#alerts"
    slack_incidents_channel: str = "#incidents"
    slack_digest_channel: str = "#alerts-digest"

    sendgrid_api_key: Optional[str] = None
    alert_from_email: Optional[str] = None
    alert_to_email: Optional[str] = None

    pagerduty_routing_key: Optional[str] = None

    langfuse_public_key: Optional[str] = None
    langfuse_secret_key: Optional[str] = None
    langfuse_host: Optional[str] = None

    jwt_secret: str = "change-me"
    jwt_issuer: str = "alert-system"
    jwt_audience: str = "alert-system"


@lru_cache
def get_settings() -> Settings:
    return Settings()
