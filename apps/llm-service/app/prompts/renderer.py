"""Render validated extraction requests into provider-neutral messages."""

from __future__ import annotations

import json
from dataclasses import dataclass
from string import Template

from app.prompts.registry import PromptBundle
from app.providers.models import ProviderMessage, ProviderRequest, StructuredOutputMode
from app.schemas.request import ExtractionRequest
from app.schemas.draft_candidates import MODULE_ADAPTERS, candidate_group_schema

_REQUIRED_PLACEHOLDERS = frozenset(
    {
        "output_language",
        "requested_modules_json",
        "meeting_context_json",
        "transcript_segments_json",
    }
)
class PromptRendererError(Exception):
    """Sanitized error raised when a request cannot be rendered safely."""


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    """Provider request and prompt/schema metadata for downstream tracking."""

    provider_request: ProviderRequest
    prompt_version: str
    candidate_schema_version: str


class PromptRenderer:
    """Build a provider request without calling a provider or altering speech."""

    def render(
        self,
        request: ExtractionRequest,
        bundle: PromptBundle,
        *,
        structured_output_mode: StructuredOutputMode = "json_object",
    ) -> RenderedPrompt:
        """Render one supported request using exactly one template pass."""

        requested_modules = request.extraction.requested_modules
        if set(requested_modules) - MODULE_ADAPTERS.keys():
            raise PromptRendererError("Unsupported requested modules for this prompt version.")

        template = Template(bundle.extraction_template)
        if not template.is_valid():
            raise PromptRendererError("Prompt template syntax is invalid.")
        if set(template.get_identifiers()) != _REQUIRED_PLACEHOLDERS:
            raise PromptRendererError("Prompt template placeholders are invalid.")

        try:
            extraction_prompt = template.substitute(
                {
                    "output_language": request.extraction.output_language,
                    "requested_modules_json": self._serialize(
                        list(requested_modules)
                    ),
                    "meeting_context_json": self._serialize(
                        request.meeting.model_dump(mode="json")
                    ),
                    "transcript_segments_json": self._serialize(
                        self._transcript_segments(request)
                    ),
                }
            )
        except (KeyError, TypeError, ValueError):
            raise PromptRendererError("Prompt request could not be rendered.") from None

        schemas = {name: MODULE_ADAPTERS[name].json_schema() for name in requested_modules}
        extraction_prompt = f"Module schemas: {self._serialize(schemas)}\n{extraction_prompt}"
        provider_request = ProviderRequest(
            messages=[
                ProviderMessage(role="system", content=bundle.system_template),
                ProviderMessage(role="user", content=extraction_prompt),
            ],
            structured_output_mode=structured_output_mode,
            json_schema=candidate_group_schema(requested_modules) if structured_output_mode == "json_schema" else None,
        )
        return RenderedPrompt(
            provider_request=provider_request,
            prompt_version=bundle.prompt_version,
            candidate_schema_version=bundle.candidate_schema_version,
        )

    @staticmethod
    def _transcript_segments(request: ExtractionRequest) -> list[dict[str, object]]:
        return [
            {
                "id": segment.id,
                "start": segment.start,
                "end": segment.end,
                "speaker_id": segment.speaker_id,
                "text": segment.text,
            }
            for segment in request.transcript.segments
        ]

    @staticmethod
    def _serialize(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
