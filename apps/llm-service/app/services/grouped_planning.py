"""Deterministic, request-bound planning for future grouped extraction."""

import json
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256

from app.prompts.registry import (
    GROUPED_PROMPT_MODULES,
    GroupedPromptBundle,
    PromptRegistry,
    PromptRegistryError,
    validate_grouped_bundle,
)
from app.schemas.candidates import GROUP_MODULES, HYBRID_MODULES, _raw_candidate_data
from app.schemas.request import ExtractionRequest
from app.services.pipeline_profile import PipelineProfile, FOUR_MODULE_PROFILE, GROUPED_PROFILES, HYBRID_PROFILE
from app.services.preflight import (
    PromptPreparationError,
    SummaryDurationNotRepresentableError,
    UnsupportedExtractionCapabilityError,
)

# Grouped development capabilities are independent of historical composition.
GROUPED_DEVELOPMENT_MODULES = frozenset({"action_items", "decision_log", "meeting_summary", "open_issues"})


HYBRID_CAP_FIELDS = {
    'action_extraction': 'openrouter_hybrid_action_max_output_tokens',
    'decision_issue_extraction': 'openrouter_hybrid_decision_issue_max_output_tokens',
    'summary_extraction': 'openrouter_hybrid_summary_max_output_tokens',
    'verification': 'openrouter_hybrid_verifier_max_output_tokens',
}
HYBRID_STRATEGY = 'hybrid-1-2-1-v1'


def hybrid_stage_identity(stage):
    version = HYBRID_PROFILE.evidence if stage == 'verification' else HYBRID_PROFILE.extraction
    return f'{HYBRID_STRATEGY}/{stage}/{version}'


def grouped_stage_budgets(settings, profile):
    if profile == HYBRID_PROFILE:
        return {stage: getattr(settings, field) for stage, field in HYBRID_CAP_FIELDS.items()}
    return {'group_a': settings.openrouter_group_a_max_output_tokens,
            'group_b': settings.openrouter_group_b_max_output_tokens,
            'verification': settings.openrouter_verifier_max_output_tokens}


def plan_group_masks(request: ExtractionRequest, profile=FOUR_MODULE_PROFILE) -> tuple[tuple[str, tuple[str, ...]], ...]:
    requested = set(request.extraction.requested_modules)
    groups = HYBRID_MODULES if profile == HYBRID_PROFILE else GROUP_MODULES
    return tuple(
        (stage, mask)
        for stage, modules in groups.items()
        if (mask := tuple(module for module in modules if module in requested))
    )


def _snapshot_request(request: ExtractionRequest) -> ExtractionRequest:
    def json_data(value: object, path: tuple[str, ...] = ()) -> object:
        if type(value) is date and path == ("meeting", "anchor_date"):
            return value.isoformat()
        if type(value) is list:
            return [json_data(item, path + ("[]",)) for item in value]
        if type(value) is dict:
            if any(type(key) is not str for key in value):
                raise TypeError("Invalid request key.")
            return {key: json_data(item, path + (key,)) for key, item in value.items()}
        if value is None or type(value) in (str, int, float, bool):
            return value
        raise TypeError("Unsupported request value.")

    try:
        raw = json.dumps(json_data(_raw_candidate_data(request)), allow_nan=False)
        return ExtractionRequest.model_validate_json(raw)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid grouped request.") from None


def _check_request(request: ExtractionRequest) -> None:
    if "meeting_summary" in request.extraction.requested_modules and round(request.meeting.duration_seconds / 60, 2) <= 0:
        raise SummaryDurationNotRepresentableError
    if not set(request.extraction.requested_modules) <= GROUPED_DEVELOPMENT_MODULES:
        raise UnsupportedExtractionCapabilityError
    if not GROUPED_DEVELOPMENT_MODULES <= GROUPED_PROMPT_MODULES:
        raise PromptPreparationError


def preflight_grouped_request(request: ExtractionRequest) -> ExtractionRequest:
    """Snapshot and reject unsupported grouped capabilities before later setup."""
    snapshot = _snapshot_request(request)
    _check_request(snapshot)
    return snapshot


@dataclass(frozen=True, slots=True)
class GroupedExtractionPlan:
    _request_json: str = field(repr=False)
    profile: PipelineProfile
    stages: tuple[tuple[str, tuple[str, ...]], ...]
    bundles: tuple[GroupedPromptBundle, ...] = field(repr=False)
    _integrity: bytes = field(repr=False, compare=False, default=b'')

    def __post_init__(self) -> None:
        self.validate()

    @staticmethod
    def _digest(request_json: str, profile: PipelineProfile, stages: tuple, bundles: tuple) -> bytes:
        return sha256(repr((request_json, profile, stages, bundles)).encode('utf-8')).digest()

    @classmethod
    def prepare(cls, request: ExtractionRequest, *, profile: PipelineProfile = FOUR_MODULE_PROFILE, registry: PromptRegistry | None = None) -> 'GroupedExtractionPlan':
        if profile not in GROUPED_PROFILES:
            raise ValueError('Grouped extraction requires the four-module profile.')
        snapshot = preflight_grouped_request(request)
        stages = plan_group_masks(snapshot, profile)
        prompt_registry = registry if registry is not None else PromptRegistry()
        try:
            bundles = tuple(prompt_registry.get_grouped(profile.extraction, stage, modules) for stage, modules in stages)
            for bundle, (stage, modules) in zip(bundles, stages, strict=True):
                validate_grouped_bundle(bundle, profile.extraction, profile.candidate, stage, modules)
        except (PromptRegistryError, TypeError, ValueError):
            raise PromptPreparationError from None
        request_json = snapshot.model_dump_json()
        integrity = cls._digest(request_json, profile, stages, bundles)
        return cls(request_json, profile, stages, bundles, integrity)

    @property
    def request(self) -> ExtractionRequest:
        try:
            return ExtractionRequest.model_validate_json(self._request_json)
        except (ValueError, TypeError):
            raise ValueError('Grouped plan has an invalid request.') from None

    @property
    def request_id(self) -> str:
        return self.request.request_id

    def validate(self) -> None:
        request = self.request
        try:
            _check_request(request)
            if (self._integrity != self._digest(self._request_json, self.profile, self.stages, self.bundles) or self.profile not in GROUPED_PROFILES
                    or type(self.stages) is not tuple or self.stages != plan_group_masks(request, self.profile)
                    or type(self.bundles) is not tuple or len(self.bundles) != len(self.stages)):
                raise ValueError('Grouped plan is inconsistent.')
            for bundle, (stage, modules) in zip(self.bundles, self.stages, strict=True):
                validate_grouped_bundle(bundle, self.profile.extraction, self.profile.candidate, stage, modules)
        except (PromptRegistryError, UnsupportedExtractionCapabilityError, SummaryDurationNotRepresentableError, PromptPreparationError, TypeError):
            raise ValueError('Grouped plan is inconsistent.') from None
