"""OpenRouter Chat Completions adapter, without business output validation."""

from __future__ import annotations

import asyncio
import hashlib
import math
from collections.abc import Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.providers.errors import (
    ProviderConfigurationError,
    ProviderEmptyContentError,
    ProviderError,
    ProviderFailureError,
    ProviderMalformedResponseError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderTransientFailureError,
    ProviderTruncatedResponseError,
    ProviderUnavailableError,
)
from app.providers.models import ProviderObservations, ProviderRequest, ProviderResult, ProviderUsage

_MAX_RETRY_AFTER_SECONDS = 86400.0


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        delay = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                return None
            delay = (date - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    if not math.isfinite(delay) or not 0 < delay <= _MAX_RETRY_AFTER_SECONDS:
        return None
    return delay


def _endpoint_and_key(settings: Settings) -> tuple[str, str]:
    secret = settings.openrouter_api_key
    key = secret.get_secret_value() if secret is not None else ""
    if not key or any(not 33 <= ord(char) <= 126 for char in key):
        raise ProviderConfigurationError()
    model = settings.openrouter_model
    base = settings.openrouter_base_url
    try:
        parts = urlsplit(base)
        valid_url = (
            parts.scheme == "https"
            and bool(parts.hostname)
            and parts.port != 0
            and not parts.username
            and not parts.password
            and not parts.query
            and not parts.fragment
            and "?" not in base
            and "#" not in base
            and not any(char.isspace() or ord(char) < 32 for char in base)
        )
    except ValueError:
        valid_url = False
    if not valid_url or not model or model != model.strip() or any(c.isspace() for c in model):
        raise ProviderConfigurationError()
    return f"{base.rstrip('/')}/chat/completions", key


def _safe_identity(value):
    return (value if type(value) is str and value and value == value.strip()
            and not any(char.isspace() or ord(char) < 32 for char in value) else None)


def _nonnegative_int(value):
    return value if type(value) is int and value >= 0 else None


def _safe_cost(value):
    if type(value) not in (int, float):
        return None
    try:
        numeric = float(value)
    except (OverflowError, ValueError):
        return None
    return numeric if math.isfinite(numeric) and numeric >= 0 else None


def _observations(data: dict) -> ProviderObservations:
    model = _safe_identity(data.get("model"))
    choice = None
    choices = data.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        choice = choices[0]
    reason = choice.get("finish_reason") if choice is not None else None
    finish = reason if reason in ("stop", "length") else "other" if type(reason) is str else "unknown"
    usage = data.get("usage")
    input_tokens = output_tokens = reasoning_tokens = actual_cost = None
    if isinstance(usage, dict):
        input_tokens = _nonnegative_int(usage.get("prompt_tokens"))
        output_tokens = _nonnegative_int(usage.get("completion_tokens"))
        details = usage.get("completion_tokens_details")
        reasoning = usage.get("reasoning_tokens")
        if reasoning is None and isinstance(details, dict):
            reasoning = details.get("reasoning_tokens")
        reasoning_tokens = _nonnegative_int(reasoning)
        actual_cost = _safe_cost(usage.get("cost"))
    return ProviderObservations(
        returned_model_id=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning_tokens,
        actual_cost_usd=actual_cost,
        upstream_route=_safe_identity(data.get("provider")),
        finish_category=finish,
    )


def _normalize_response(response: httpx.Response) -> ProviderResult:
    try:
        data = response.json()
    except (ValueError, UnicodeError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ProviderMalformedResponseError()
    observations = _observations(data)
    if data.get("error") is not None:
        raise ProviderFailureError(observations=observations)
    choices = data.get("choices")
    model = data.get("model")
    if (
        not isinstance(model, str)
        or not model.strip()
        or not isinstance(choices, list)
        or not choices
        or not isinstance(choices[0], dict)
    ):
        raise ProviderMalformedResponseError(observations=observations)
    choice = choices[0]
    if choice.get("error") is not None:
        raise ProviderFailureError(observations=observations)
    reason = choice.get("finish_reason")
    if reason == "length":
        raise ProviderTruncatedResponseError(observations=observations)
    if reason != "stop":
        raise ProviderMalformedResponseError(observations=observations)
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("role") != "assistant":
        raise ProviderMalformedResponseError(observations=observations)
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ProviderEmptyContentError(observations=observations)
    usage_data = data.get("usage")
    usage = None
    actual_cost = None
    if usage_data is not None:
        if not isinstance(usage_data, dict):
            raise ProviderMalformedResponseError(observations=observations)
        try:
            details = usage_data.get("completion_tokens_details")
            reasoning_tokens = usage_data.get("reasoning_tokens")
            if reasoning_tokens is None and isinstance(details, dict):
                reasoning_tokens = details.get("reasoning_tokens")
            if type(reasoning_tokens) is not int or reasoning_tokens < 0:
                reasoning_tokens = None
            usage = ProviderUsage(
                input_tokens=usage_data.get("prompt_tokens"),
                output_tokens=usage_data.get("completion_tokens"),
                reasoning_tokens=reasoning_tokens,
            )
        except ValidationError:
            usage = None
        if usage is None:
            raise ProviderMalformedResponseError(observations=observations)
        actual_cost = observations.actual_cost_usd
    else:
        actual_cost = None
    route = observations.upstream_route
    return ProviderResult(content=content, model_id=model, finish_reason=reason, usage=usage,
                          actual_cost_usd=actual_cost, upstream_route=route)


class OpenRouterAdapter:
    """Make one bounded request per generation; own and close the HTTP client."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport_factory: Callable[[], httpx.AsyncBaseTransport] | None = None,
        before_generate: Callable[[ProviderRequest], object] | None = None,
        after_generate: Callable[[object, ProviderResult], None] | None = None,
        on_generate_error: Callable[[object, Exception], None] | None = None,
    ) -> None:
        self._settings = settings
        self._transport_factory = transport_factory
        self._before_generate = before_generate
        self._after_generate = after_generate
        self._on_generate_error = on_generate_error

    def with_settings(self, settings: Settings) -> OpenRouterAdapter:
        return OpenRouterAdapter(
            settings,
            transport_factory=self._transport_factory,
            before_generate=self._before_generate,
            after_generate=self._after_generate,
            on_generate_error=self._on_generate_error,
        )

    async def generate(self, request: ProviderRequest) -> ProviderResult:
        endpoint, key = _endpoint_and_key(self._settings)
        mode = request.structured_output_mode or self._settings.openrouter_structured_output_mode
        payload: dict[str, object] = {
            "model": self._settings.openrouter_model,
            "messages": [message.model_dump() for message in request.messages],
            "max_tokens": (
                request.max_output_tokens
                if request.max_output_tokens is not None
                else self._settings.openrouter_max_output_tokens
            ),
            "temperature": (
                request.temperature
                if request.temperature is not None
                else self._settings.openrouter_temperature
            ),
            "stream": False,
            "provider": {
                "require_parameters": self._settings.openrouter_require_parameters,
                "allow_fallbacks": False,
            },
        }
        if mode == "json_object":
            payload["response_format"] = {"type": "json_object"}
        elif mode == "json_schema":
            if not request.json_schema:
                raise ProviderConfigurationError()
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "extraction_candidates", "strict": True, "schema": request.json_schema},
            }
        if self._settings.openrouter_reasoning_effort is not None:
            payload["reasoning"] = {"effort": self._settings.openrouter_reasoning_effort}
        timeout = self._settings.llm_service_provider_timeout_seconds
        context = None
        failure: ProviderFailureError | ProviderTimeoutError | None = None
        try:
            async with asyncio.timeout(timeout):
                async with httpx.AsyncClient(
                    transport=self._transport_factory() if self._transport_factory else None,
                    timeout=timeout,
                    follow_redirects=False,
                ) as client:
                    context = self._before_generate(request) if self._before_generate else None
                    response = await client.post(
                        endpoint, json=payload, headers={"Authorization": f"Bearer {key}"}
                    )
            if response.status_code in (401, 403):
                raise ProviderConfigurationError()
            if response.status_code == 404:
                raise ProviderUnavailableError()
            if response.status_code == 429:
                raise ProviderRateLimitError(
                    retry_after_seconds=_retry_after(response.headers.get("Retry-After"))
                )
            if response.status_code >= 500:
                raise ProviderTransientFailureError()
            if response.status_code != 200:
                raise ProviderFailureError()
            result = _normalize_response(response)
        except (TimeoutError, httpx.TimeoutException):
            failure = ProviderTimeoutError()
        except httpx.RequestError:
            failure = ProviderTransientFailureError()
        except asyncio.CancelledError as error:
            if context is not None and self._on_generate_error:
                self._on_generate_error(context, error)
            raise
        except Exception as error:
            if context is not None and self._on_generate_error:
                if isinstance(error, ProviderError):
                    if "response" in locals():
                        error.http_status = response.status_code
                        error.response_sha256 = hashlib.sha256(response.content).hexdigest()
                self._on_generate_error(context, error)
            raise
        if failure is not None:
            if context is not None and self._on_generate_error:
                self._on_generate_error(context, failure)
            raise failure
        if context is not None and self._after_generate:
            self._after_generate(context, result)
        return result
