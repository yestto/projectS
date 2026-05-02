from __future__ import annotations

import logging

from fastapi import FastAPI

from app.api.v1.alerts import router as alerts_router
from app.api.v1.health import router as health_router
from app.api.v1.rules import router as rules_router
from app.config import get_settings
from app.db import create_engine, create_sessionmaker
from app.observability.logging import configure_logging
from app.observability.tracing import (
    configure_tracing,
    instrument_fastapi,
    instrument_redis,
    instrument_sqlalchemy,
)
from app.middleware.observability import RequestContextMiddleware
from app.redis_client import close_redis
from app.repositories.rule_repository import RuleRepository
from app.services.alert_service import AlertService
from app.services.intent_classifier import IntentClassifier
from app.services.template_engine import TemplateEngine
from app.pipeline.orchestrator import AlertPipeline

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    tracer_provider = configure_tracing(service_name="alert-system")

    app = FastAPI(title="Alert System", version="0.1.0")
    app.state.settings = settings
    app.state.tracer_provider = tracer_provider
    engine = create_engine()
    app.state.engine = engine
    app.state.session_factory = create_sessionmaker(engine)
    app.include_router(health_router)
    app.include_router(alerts_router, prefix="/api/v1")
    app.include_router(rules_router, prefix="/api/v1")
    app.add_middleware(RequestContextMiddleware)
    instrument_fastapi(app)
    instrument_sqlalchemy(engine)
    instrument_redis()

    @app.on_event("startup")
    async def startup() -> None:
        session_factory = app.state.session_factory
        rules_repo = RuleRepository(
            session_factory=session_factory,
            rules_dir=settings.rules_dir,
            embedder=None,
        )
        app.state.rule_repository = rules_repo
        await rules_repo.load_rules_from_disk()
        await rules_repo.start_hot_reload()
        app.state.template_engine = TemplateEngine(settings.sql_templates_dir)

        prompt_path = settings.prompts_dir / "intent_classifier_v1.txt"
        prompt_text = prompt_path.read_text(encoding="utf-8")
        intent_classifier = IntentClassifier(prompt_text=prompt_text)
        alert_service = AlertService(session_factory=session_factory)
        app.state.pipeline = AlertPipeline(
            session_factory=session_factory,
            rule_repository=rules_repo,
            template_engine=app.state.template_engine,
            intent_classifier=intent_classifier,
            alert_service=alert_service,
        )

    @app.on_event("shutdown")
    async def shutdown() -> None:
        rules_repo = getattr(app.state, "rule_repository", None)
        if rules_repo is not None:
            await rules_repo.stop_hot_reload()
        await close_redis()

    return app


app = create_app()
