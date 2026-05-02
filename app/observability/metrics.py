from __future__ import annotations

try:
    from prometheus_client import Counter, Histogram
except Exception:  # pragma: no cover - optional dependency
    Counter = None
    Histogram = None


if Counter is not None:
    ALERTS_FIRED_TOTAL = Counter(
        "alerts_fired_total",
        "Number of alerts fired",
        labelnames=["rule_id", "severity"],
    )
    PIPELINE_DURATION = Histogram(
        "alert_pipeline_duration_seconds",
        "Pipeline stage duration",
        labelnames=["stage"],
    )
    LLM_TOKENS_TOTAL = Counter(
        "llm_tokens_used_total",
        "Tokens consumed by LLM",
        labelnames=["model", "purpose"],
    )
    RULES_EVALUATED_TOTAL = Counter(
        "rules_evaluated_total",
        "Rules evaluated by outcome",
        labelnames=["rule_id", "outcome"],
    )
else:
    ALERTS_FIRED_TOTAL = None
    PIPELINE_DURATION = None
    LLM_TOKENS_TOTAL = None
    RULES_EVALUATED_TOTAL = None


def record_stage_duration(stage: str, value: float) -> None:
    if PIPELINE_DURATION is not None:
        PIPELINE_DURATION.labels(stage=stage).observe(value)


def record_alert(rule_id: str, severity: str) -> None:
    if ALERTS_FIRED_TOTAL is not None:
        ALERTS_FIRED_TOTAL.labels(rule_id=rule_id, severity=severity).inc()


def record_rule_outcome(rule_id: str, outcome: str) -> None:
    if RULES_EVALUATED_TOTAL is not None:
        RULES_EVALUATED_TOTAL.labels(rule_id=rule_id, outcome=outcome).inc()


def record_llm_tokens(model: str, purpose: str, tokens: int) -> None:
    if LLM_TOKENS_TOTAL is not None:
        LLM_TOKENS_TOTAL.labels(model=model, purpose=purpose).inc(tokens)
