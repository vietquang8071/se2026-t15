"""Compose the draft service and its provider."""

from __future__ import annotations

from collections.abc import Callable

from app.core.config import Settings
from app.providers.openrouter import OpenRouterAdapter
from app.providers.protocol import LLMProvider
from app.services.draft_extraction import DraftExtractionService


def _select_provider(
    settings: Settings,
    *,
    provider: LLMProvider | None,
    provider_name: str | None,
) -> tuple[LLMProvider, str]:
    if provider is None:
        if provider_name not in (None, "openrouter"):
            raise ValueError(
                "The default OpenRouter provider requires provider_name 'openrouter'."
            )
        return OpenRouterAdapter(settings), "openrouter"

    if provider_name is None or not provider_name.strip():
        raise ValueError("A custom provider requires a non-empty provider_name.")
    if provider_name != provider_name.strip():
        raise ValueError("provider_name must be trimmed.")

    is_openrouter = isinstance(provider, OpenRouterAdapter)
    if is_openrouter and provider_name != "openrouter":
        raise ValueError("OpenRouterAdapter must use provider_name 'openrouter'.")
    if not is_openrouter and provider_name == "openrouter":
        raise ValueError(
            "A custom provider cannot use the reserved 'openrouter' identity."
        )
    return provider, provider_name


def create_draft_extraction_service(
    settings: Settings, *, provider=None, provider_name=None,
    on_structured_output_error: Callable[[str | None, str, Exception], None] | None = None,
):
    selected, name = _select_provider(settings, provider=provider, provider_name=provider_name)
    return DraftExtractionService(settings, selected, name, on_structured_output_error)
