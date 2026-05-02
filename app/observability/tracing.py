from __future__ import annotations

from typing import Optional

try:
    from opentelemetry import trace
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.export import ConsoleSpanExporter
except Exception:  # pragma: no cover - optional dependency
    trace = None
    FastAPIInstrumentor = None
    RedisInstrumentor = None
    SQLAlchemyInstrumentor = None
    TracerProvider = None
    Resource = None
    BatchSpanProcessor = None
    ConsoleSpanExporter = None


_DEF_TRACER_PROVIDER: Optional[TracerProvider] = None


def configure_tracing(service_name: str) -> Optional[TracerProvider]:
    global _DEF_TRACER_PROVIDER
    if trace is None or TracerProvider is None:
        return None

    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _DEF_TRACER_PROVIDER = provider
    return provider


def instrument_fastapi(app) -> None:
    if FastAPIInstrumentor is not None:
        FastAPIInstrumentor.instrument_app(app)


def instrument_sqlalchemy(engine) -> None:
    if SQLAlchemyInstrumentor is not None:
        SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def instrument_redis() -> None:
    if RedisInstrumentor is not None:
        RedisInstrumentor().instrument()


def get_tracer(name: str):
    if trace is None:
        return None
    return trace.get_tracer(name)
