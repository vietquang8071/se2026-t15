"""Run the independent Grouped 1+3 extraction calls and build one response."""

import asyncio
import json
from collections.abc import Callable
from datetime import datetime, timezone
from math import isfinite

from pydantic import ValidationError

from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError, SAFE_EXTRACTION_ERROR_MESSAGES
from app.parsing.candidates import CandidateParseError, parse_candidate_object
from app.prompts.registry import PROMPT_VERSION, PromptRegistry
from app.prompts.renderer import PromptRenderer
from app.providers.errors import ProviderError, ProviderMalformedResponseError, ProviderTruncatedResponseError
from app.providers.timeout import ProviderTimeoutBound
from app.schemas.draft_candidates import GROUPS, MODULE_ADAPTERS, SUPPORTED_MODULES
from app.schemas.response import ExtractionResponse, validate_response_for_request
from app.services.draft import DraftBuilder

RUNTIME_VERSION = "grouped-1+3-v1"


def estimated_input_tokens(call):
    # Conservative byte allowance for rendered messages and their framing.
    schema_bytes = len(json.dumps(call.json_schema).encode("utf-8")) if call.json_schema else 0
    return sum(len(message.model_dump_json().encode("utf-8")) for message in call.messages) + 32 + schema_bytes


class DraftExtractionService:
    def __init__(
        self, settings, provider, provider_name,
        on_structured_output_error: Callable[[str | None, str, Exception], None] | None = None,
    ):
        self.settings = settings
        self.provider = ProviderTimeoutBound(
            provider, timeout_seconds=settings.llm_service_provider_timeout_seconds,
        )
        self.provider_name = provider_name
        self.on_structured_output_error = on_structured_output_error
        self.registry = PromptRegistry()
        self.renderer = PromptRenderer()

    def _observe_structured_output_error(self, group, stage, error):
        if self.on_structured_output_error is not None:
            self.on_structured_output_error(group, stage, error)

    def prepare_calls(self, request):
        modules = request.extraction.requested_modules
        if not modules or not set(modules) <= SUPPORTED_MODULES or (
            "meeting_summary" in modules and round(request.meeting.duration_seconds / 60, 2) <= 0
        ):
            raise ExtractionServiceError(code="VALIDATION_ERROR")
        bundle = self.registry.get(PROMPT_VERSION)
        calls = []
        for group, budget in zip(GROUPS, (
            self.settings.openrouter_group_a_max_output_tokens,
            self.settings.openrouter_group_b_max_output_tokens,
        ), strict=True):
            mask = [name for name in request.extraction.requested_modules if name in group]
            if not mask:
                continue
            group_request = request.model_copy(update={
                "extraction": request.extraction.model_copy(update={"requested_modules": mask}),
            })
            prompt = self.renderer.render(
                group_request, bundle, structured_output_mode=self.settings.openrouter_structured_output_mode,
            )
            call = prompt.provider_request.model_copy(update={
                "max_output_tokens": budget,
            })
            capacity = self.settings.openrouter_context_capacity_tokens
            if capacity is not None:
                if estimated_input_tokens(call) + budget > capacity:
                    raise ExtractionServiceError(code="TRANSCRIPT_TOO_LONG")
            calls.append((mask, call))

        return calls

    async def extract(self, request):
        try:
            deadline = asyncio.get_running_loop().time() + self.settings.llm_service_request_timeout_seconds
            async with asyncio.timeout_at(deadline):
                response = await self._extract(request)
                if asyncio.get_running_loop().time() >= deadline:
                    raise ExtractionRequestTimeoutError
                return response
        except TimeoutError:
            raise ExtractionRequestTimeoutError from None
        except ProviderError as error:
            code = error.code if error.code in SAFE_EXTRACTION_ERROR_MESSAGES else "PROVIDER_FAILURE"
            retry = getattr(error, "retry_after_seconds", None)
            if type(retry) not in (int, float) or not isfinite(retry) or not 0 < retry <= 86400:
                retry = None
            raise ExtractionServiceError(
                code=code, retryable=error.retryable is True, retry_after_seconds=retry,
            ) from None
        except ValueError:
            raise ExtractionServiceError(code="INVALID_STRUCTURED_OUTPUT") from None

    async def _extract(self, request):
        started = datetime.now(timezone.utc)
        calls = self.prepare_calls(request)
        candidates = {}
        results = []
        for mask, call in calls:
            result = await self.provider.generate(call)
            if result.finish_reason == "length":
                raise ProviderTruncatedResponseError()
            if result.finish_reason != "stop":
                raise ProviderMalformedResponseError()
            if results and result.model_id != results[0].model_id:
                raise ProviderMalformedResponseError()
            group = "group_a" if set(mask) <= set(GROUPS[0]) else "group_b"
            try:
                data = parse_candidate_object(result.content)
            except CandidateParseError as error:
                self._observe_structured_output_error(group, "json_parsing", error)
                raise
            try:
                if set(data) != set(mask):
                    raise ValueError("Candidate mask does not match its group.")
                candidates.update({name: MODULE_ADAPTERS[name].validate_python(data[name]) for name in mask})
            except (ValidationError, ValueError) as error:
                self._observe_structured_output_error(group, "candidate_validation", error)
                raise
            results.append(result)

        usage = None
        if all(result.usage is not None for result in results):
            usage = {
                "input_tokens": sum(result.usage.input_tokens for result in results),
                "output_tokens": sum(result.usage.output_tokens for result in results),
            }
        try:
            builder = DraftBuilder(request)
            draft = builder.build(candidates)
        except (ValidationError, ValueError) as error:
            self._observe_structured_output_error(None, "draft_build", error)
            raise
        response_data = {
            "contract_version": request.contract_version,
            "request_id": request.request_id,
            "meeting_id": request.meeting.id,
            "transcript_revision_id": request.transcript.revision_id,
            "status": "completed",
            "requested_modules": request.extraction.requested_modules,
            "modules": {name: draft.get(name) for name in (*MODULE_ADAPTERS, "follow_up_items", "timeline_events")},
            "processing": {
                "provider": self.provider_name,
                "model_id": results[0].model_id,
                "prompt_version": PROMPT_VERSION,
                "evidence_prompt_version": None,
                "started_at": started.isoformat(),
                "completed_at": max(started, datetime.now(timezone.utc)).isoformat(),
                "token_usage": usage,
            },
        }
        try:
            response = ExtractionResponse.model_validate(response_data)
            return validate_response_for_request(request, response, transcript=builder.transcript)
        except (ValidationError, ValueError) as error:
            self._observe_structured_output_error(None, "final_response_validation", error)
            raise
