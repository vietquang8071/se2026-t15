"""Composition helpers for the internal candidate extraction pipeline."""

from __future__ import annotations

from copy import deepcopy

from app.core.config import Settings
from app.prompts.grouped_renderer import GroupedPromptRenderer
from app.providers.errors import ProviderConfigurationError
from app.providers.openrouter import OpenRouterAdapter
from app.providers.protocol import LLMProvider
from app.providers.timeout import ProviderTimeoutBound
from app.services.evidence import EvidenceVerifier
from app.services.orchestration import CandidateExtractionOrchestrator
from app.services.pipeline_profile import (
    HISTORICAL_PROFILES,
    LEGACY_PROFILE,
    PipelineProfile,
    FOUR_MODULE_PROFILE,
    TEMPORAL_PROFILE,
)
from app.services.temporal_resolver import TemporalResolver
from app.services.preflight import ExtractionPreflight, SUPPORTED_MODULES
from app.services.projection import ExtractionProjector
from app.services.response_builder import ResponseBuilder
from app.services.source_validation import SourceValidator
from app.services.temporal_safeguards import TemporalReviewProcessor
from app.services.verified_extraction import VerifiedExtractionService
from app.services.grouped_orchestration import GroupedExtractionOrchestrator
from app.services.grouped_planning import grouped_stage_budgets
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


def create_draft_extraction_service(settings: Settings, *, provider=None, provider_name=None):
    selected, name = _select_provider(settings, provider=provider, provider_name=provider_name)
    return DraftExtractionService(settings, selected, name)


def _validate_capabilities(preflight: ExtractionPreflight) -> None:
    if not preflight._supported_modules <= SUPPORTED_MODULES:
        raise ValueError("Preflight capabilities do not match the historical pipeline.")


def _grouped_settings_snapshot(settings: Settings) -> Settings:
    """Revalidate the full caller-owned configuration without coercing mutations."""
    try:
        if (type(settings) is not Settings or set(settings.__dict__) != set(Settings.model_fields)
                or settings.__pydantic_extra__):
            raise ValueError()
        return Settings.model_validate(deepcopy(settings.__dict__), strict=True)
    except (ValueError, TypeError, AttributeError):
        raise ProviderConfigurationError() from None


def create_grouped_extraction_orchestrator(
    settings: Settings,
    *,
    provider: LLMProvider | None = None,
    provider_name: str | None = None,
    model_id: str | None = None,
    registry=None,
    renderer=None,
    source_validator=None,
    aggregator=None,
    require_parameters: bool | None = None,
    allow_fallbacks: bool | None = None,
    profile: PipelineProfile = FOUR_MODULE_PROFILE,
) -> GroupedExtractionOrchestrator:
    """Compose the internal development pipeline without executing a request."""
    snapshot = _grouped_settings_snapshot(settings)
    if (snapshot.openrouter_structured_output_mode != 'json_object'
            or snapshot.openrouter_temperature != 0):
        raise ProviderConfigurationError()
    if provider is not None and not isinstance(provider, OpenRouterAdapter) and model_id is None:
        raise ProviderConfigurationError()
    if provider_name is not None and type(provider_name) is not str:
        raise ProviderConfigurationError()
    configured_model = snapshot.openrouter_model
    if model_id is not None and (type(model_id) is not str or model_id != configured_model):
        raise ProviderConfigurationError()
    selected, selected_name = _select_provider(snapshot, provider=provider, provider_name=provider_name)
    if isinstance(selected, OpenRouterAdapter):
        adapter_settings = _grouped_settings_snapshot(selected._settings)
        if (adapter_settings.openrouter_model != configured_model
                or adapter_settings.openrouter_reasoning_effort != snapshot.openrouter_reasoning_effort
                or adapter_settings.llm_service_provider_timeout_seconds != snapshot.llm_service_provider_timeout_seconds
                or adapter_settings.openrouter_require_parameters is not True
                or snapshot.openrouter_require_parameters is not True):
            raise ProviderConfigurationError()
        selected = selected.with_settings(adapter_settings)
    selected_renderer = renderer if renderer is not None else GroupedPromptRenderer(snapshot)
    return GroupedExtractionOrchestrator(
        provider=selected, provider_name=selected_name, model_id=configured_model,
        settings=snapshot, renderer=selected_renderer, registry=registry,
        source_validator=source_validator, aggregator=aggregator, profile=profile,
        require_parameters=require_parameters, allow_fallbacks=allow_fallbacks,
    )


def create_candidate_orchestrator(
    settings: Settings,
    *,
    provider: LLMProvider | None = None,
    provider_name: str | None = None,
    preflight: ExtractionPreflight | None = None,
) -> CandidateExtractionOrchestrator:
    """Build the internal orchestrator without performing network I/O.

    The default composition is OpenRouter. A custom provider must declare its
    own identity so test or alternate providers cannot be mislabeled.
    """

    selected_preflight = preflight if preflight is not None else ExtractionPreflight()
    _validate_capabilities(selected_preflight)
    selected_provider, selected_name = _select_provider(
        settings, provider=provider, provider_name=provider_name
    )

    return CandidateExtractionOrchestrator(
        provider=selected_provider,
        preflight=selected_preflight,
        provider_name=selected_name,
    )


def create_verified_extraction_service(
    settings: Settings,
    *,
    provider: LLMProvider | None = None,
    provider_name: str | None = None,
    preflight: ExtractionPreflight | None = None,
    profile: PipelineProfile | None = None,
) -> VerifiedExtractionService:
    """Compose the complete fail-closed pipeline without performing I/O."""

    if profile is None:
        profile = {
            "legacy": LEGACY_PROFILE,
            "temporal": TEMPORAL_PROFILE,
            "four_module": FOUR_MODULE_PROFILE,
        }[settings.llm_service_pipeline_profile]
    if profile not in HISTORICAL_PROFILES:
        raise ValueError("Requested pipeline composition is unavailable.")

    selected_preflight = preflight if preflight is not None else ExtractionPreflight(prompt_version=profile.extraction)
    if selected_preflight._prompt_version != profile.extraction:
        raise ValueError("Preflight does not match pipeline profile.")
    _validate_capabilities(selected_preflight)
    selected_provider, selected_name = _select_provider(
        settings, provider=provider, provider_name=provider_name
    )
    bounded_provider = ProviderTimeoutBound(
        selected_provider,
        timeout_seconds=settings.llm_service_provider_timeout_seconds,
    )
    orchestrator = CandidateExtractionOrchestrator(
        provider=bounded_provider,
        preflight=selected_preflight,
        provider_name=selected_name,
        profile=profile,
    )
    verifier = EvidenceVerifier(
        provider=bounded_provider,
        provider_name=selected_name,
        prompt_version=profile.evidence,
    )
    processor = TemporalReviewProcessor(temporal_policy=profile.temporal_policy, resolver=TemporalResolver())
    return VerifiedExtractionService(
        orchestrator=orchestrator,
        projector=ExtractionProjector(),
        source_validator=SourceValidator(),
        verifier=verifier,
        temporal_processor=processor,
        response_builder=ResponseBuilder(temporal_processor=processor),
        profile=profile,
    )


def create_grouped_verification_orchestrator(
    settings: Settings, *, provider: LLMProvider | None = None, provider_name: str | None = None,
    model_id: str | None = None, registry=None, require_parameters: bool | None = None,
    allow_fallbacks: bool | None = None, profile: PipelineProfile = FOUR_MODULE_PROFILE,
):
    """Compose the internal extraction plus shared verifier, without network I/O."""
    from app.services.grouped_evidence import GroupedEvidenceVerifier
    from app.services.grouped_verification_orchestration import GroupedVerificationOrchestrator
    from app.prompts.registry import PromptRegistry

    snapshot = _grouped_settings_snapshot(settings)
    resources = registry if registry is not None else PromptRegistry()
    extraction = create_grouped_extraction_orchestrator(snapshot, provider=provider, provider_name=provider_name,
        model_id=model_id, registry=resources, require_parameters=require_parameters, allow_fallbacks=allow_fallbacks, profile=profile)
    return GroupedVerificationOrchestrator(extraction, GroupedEvidenceVerifier(extraction, snapshot), resources)


def create_grouped_extraction_service(settings: Settings, *, provider: LLMProvider | None = None,
                                      provider_name: str | None = None, model_id: str | None = None,
                                      evaluation_trace_sink=None, evaluation_authorization=None,
                                      runtime_sha256: str | None = None, profile: PipelineProfile = FOUR_MODULE_PROFILE):
    """Explicit development/test composition; never selected by environment startup."""
    from app.services.grouped_extraction_service import GroupedExtractionService
    from app.services.grouped_publication import GroupedPublicationProcessor
    from app.services.grouped_response_builder import GroupedResponseBuilder
    trace_factory = None
    if evaluation_trace_sink is not None or evaluation_authorization is not None or runtime_sha256 is not None:
        from app.services.grouped_diagnostics import EvaluationTraceSession, SyntheticEvaluationAuthorization
        if (not callable(evaluation_trace_sink) or type(evaluation_authorization) is not SyntheticEvaluationAuthorization
                or evaluation_authorization.runtime_kind != 'synthetic_evaluation'):
            raise ValueError('Evaluation diagnostics require explicit synthetic runtime authorization and a sink.')
        budgets = grouped_stage_budgets(settings, profile)
        trace_factory = lambda request: EvaluationTraceSession(
            request, evaluation_authorization, sink=evaluation_trace_sink,
            runtime_sha256=runtime_sha256, stage_budgets=budgets)
    orchestrator = create_grouped_verification_orchestrator(settings, provider=provider,
        provider_name=provider_name, model_id=model_id, profile=profile)
    return GroupedExtractionService(verification_orchestrator=orchestrator,
        publication_processor=GroupedPublicationProcessor(resolver=TemporalResolver()),
        response_builder=GroupedResponseBuilder(), timeout_seconds=settings.llm_service_request_timeout_seconds,
        evaluation_trace_factory=trace_factory, profile=profile)
