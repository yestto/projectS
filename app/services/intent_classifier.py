from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import get_settings
from app.observability.logging import get_logger
from app.observability.metrics import record_llm_tokens
from app.redis_client import get_redis
from app.services.injection_guard import InjectionGuard

logger = get_logger(__name__)

try:
    from langfuse import Langfuse
except Exception:  # pragma: no cover - optional dependency
    Langfuse = None

try:
    from openai import AsyncOpenAI
except Exception:  # pragma: no cover - optional dependency
    AsyncOpenAI = None

try:
    from anthropic import AsyncAnthropic
except Exception:  # pragma: no cover - optional dependency
    AsyncAnthropic = None


class IntentEntities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: Optional[str] = None
    product: Optional[str] = None
    metric: Optional[str] = None
    timeframe: Optional[str] = None
    region: Optional[str] = None


class IntentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: str
    entities: IntentEntities
    confidence: float = Field(ge=0.0, le=1.0)
    is_safe: bool
    rejection_reason: Optional[str] = None


class LLMClient(Protocol):
    async def classify(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        ...


@dataclass
class OpenAIClient:
    api_key: str
    model: str

    async def classify(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if AsyncOpenAI is None:
            raise RuntimeError("openai SDK is not installed")
        client = AsyncOpenAI(api_key=self.api_key)
        response = await client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        message = response.choices[0].message.content
        if response.usage:
            record_llm_tokens(self.model, "intent", response.usage.total_tokens)
        return json.loads(message)


@dataclass
class AnthropicClient:
    api_key: str
    model: str

    async def classify(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if AsyncAnthropic is None:
            raise RuntimeError("anthropic SDK is not installed")
        client = AsyncAnthropic(api_key=self.api_key)
        response = await client.messages.create(
            model=self.model,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
            max_tokens=512,
            temperature=0,
        )
        content = response.content[0].text
        return json.loads(content)


class IntentClassifier:
    def __init__(
        self,
        prompt_text: str,
        guard: Optional[InjectionGuard] = None,
        client: Optional[LLMClient] = None,
        redis_client=None,
    ) -> None:
        self._settings = get_settings()
        self._prompt_text = prompt_text
        self._guard = guard or InjectionGuard()
        self._client = client
        self._redis_client = redis_client
        self._langfuse = (
            Langfuse(
                public_key=self._settings.langfuse_public_key,
                secret_key=self._settings.langfuse_secret_key,
                host=self._settings.langfuse_host,
            )
            if Langfuse and self._settings.langfuse_public_key
            else None
        )

    async def classify(self, prompt: str) -> IntentResult:
        cache_key = self._cache_key(prompt)
        redis_client = self._redis_client
        if redis_client is None:
            try:
                redis_client = await get_redis()
            except Exception:
                redis_client = None

        if redis_client is not None:
            try:
                cached = await redis_client.get(cache_key)
                if cached:
                    return IntentResult.model_validate_json(cached)
            except Exception:
                redis_client = None

        guard_decision = self._guard.check_prompt(prompt)
        if not guard_decision.is_safe:
            result = IntentResult(
                intent="unknown",
                entities=IntentEntities(),
                confidence=0.0,
                is_safe=False,
                rejection_reason=guard_decision.rejection_reason,
            )
            if redis_client is not None:
                await redis_client.setex(
                    cache_key,
                    self._settings.llm_cache_ttl_seconds,
                    result.model_dump_json(),
                )
            return result

        client = self._client or self._select_client()
        if client is None:
            raise RuntimeError("No LLM client configured")

        attempt = 0
        last_error: Optional[Exception] = None
        while attempt < self._settings.llm_max_retries:
            attempt += 1
            try:
                result = await asyncio.wait_for(
                    self._call_llm(client, prompt), timeout=self._settings.llm_timeout_seconds
                )
                validated = IntentResult.model_validate(result)
                entity_guard = self._guard.check_entities(validated.entities.model_dump())
                if not entity_guard.is_safe:
                    validated = IntentResult(
                        intent="unknown",
                        entities=IntentEntities(),
                        confidence=0.0,
                        is_safe=False,
                        rejection_reason=entity_guard.rejection_reason,
                    )
                if redis_client is not None:
                    await redis_client.setex(
                        cache_key,
                        self._settings.llm_cache_ttl_seconds,
                        validated.model_dump_json(),
                    )
                return validated
            except (asyncio.TimeoutError, ValidationError, json.JSONDecodeError) as exc:
                last_error = exc
                await asyncio.sleep(0.2 * attempt)
            except Exception as exc:
                last_error = exc
                await asyncio.sleep(0.2 * attempt)

        logger.error("intent_classification_failed", error=str(last_error))
        return IntentResult(
            intent="unknown",
            entities=IntentEntities(),
            confidence=0.0,
            is_safe=False,
            rejection_reason="classification_failed",
        )

    async def _call_llm(self, client: LLMClient, prompt: str) -> Dict[str, Any]:
        if self._langfuse is None:
            return await client.classify(self._prompt_text, prompt)

        trace = self._langfuse.trace(name="intent_classification", input={"prompt": prompt})
        span = trace.span(name="llm_call")
        try:
            result = await client.classify(self._prompt_text, prompt)
            span.end(output=result)
            trace.end(output=result)
            return result
        except Exception as exc:
            span.end(output={"error": str(exc)})
            trace.end(output={"error": str(exc)})
            raise

    def _select_client(self) -> Optional[LLMClient]:
        if self._client is not None:
            return self._client
        if self._settings.llm_provider == "openai" and self._settings.openai_api_key:
            return OpenAIClient(self._settings.openai_api_key, self._settings.llm_model)
        if (
            self._settings.llm_provider == "anthropic"
            and self._settings.anthropic_api_key
        ):
            return AnthropicClient(
                self._settings.anthropic_api_key, self._settings.llm_model
            )
        return None

    def _cache_key(self, prompt: str) -> str:
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        return f"intent:{digest}"
