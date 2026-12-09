"""Deterministic, request-bound planning for future grouped extraction."""

from dataclasses import dataclass, field
from hashlib import sha256

from app.schemas.candidates import GROUP_MODULES
from app.schemas.request import ExtractionRequest
from app.prompts.registry import PromptRegistry, PromptRegistryError
from app.services.pipeline_profile import PipelineProfile, SIX_MODULE_PROFILE
from app.services.preflight import (
    SUPPORTED_MODULES,
    SummaryDurationNotRepresentableError,
    UnsupportedExtractionCapabilityError,
    PromptPreparationError,
)


def plan_group_masks(request: ExtractionRequest) -> tuple[tuple[str, tuple[str, ...]], ...]:
    requested = set(request.extraction.requested_modules)
    return tuple(
        (stage, mask)
        for stage, modules in GROUP_MODULES.items()
        if (mask := tuple(module for module in modules if module in requested))
    )


@dataclass(frozen=True, slots=True)
class GroupedExtractionPlan:
    _request_json: str = field(repr=False)
    profile: PipelineProfile
    stages: tuple[tuple[str, tuple[str, ...]], ...]
    _request_digest: bytes = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, '_request_digest', sha256(self._request_json.encode('utf-8')).digest())
        self.validate()

    @classmethod
    def prepare(cls, request: ExtractionRequest, *, profile: PipelineProfile = SIX_MODULE_PROFILE, registry: PromptRegistry | None = None) -> 'GroupedExtractionPlan':
        if profile != SIX_MODULE_PROFILE:
            raise ValueError('Grouped extraction requires the six-module profile.')
        snapshot = ExtractionRequest.model_validate_json(request.model_dump_json())
        if 'meeting_summary' in snapshot.extraction.requested_modules and round(snapshot.meeting.duration_seconds / 60, 2) <= 0:
            raise SummaryDurationNotRepresentableError
        if not set(snapshot.extraction.requested_modules) <= SUPPORTED_MODULES:
            raise UnsupportedExtractionCapabilityError
        stages = plan_group_masks(snapshot)
        prompt_registry = registry if registry is not None else PromptRegistry()
        try:
            for stage, modules in stages:
                bundle = prompt_registry.get_grouped(profile.extraction, stage, modules)
                if (bundle.prompt_version != profile.extraction
                        or bundle.candidate_schema_version != profile.candidate
                        or bundle.stage != stage
                        or tuple(name for name, _ in bundle.module_templates) != modules):
                    raise PromptRegistryError('Incompatible grouped prompt bundle.')
        except PromptRegistryError:
            raise PromptPreparationError from None
        return cls(snapshot.model_dump_json(), profile, stages)

    @property
    def request(self) -> ExtractionRequest:
        return ExtractionRequest.model_validate_json(self._request_json)

    @property
    def request_id(self) -> str:
        return self.request.request_id

    def validate(self) -> None:
        request = self.request
        if (self._request_digest != sha256(self._request_json.encode('utf-8')).digest()
                or self.profile != SIX_MODULE_PROFILE or self.stages != plan_group_masks(request)
                or not set(request.extraction.requested_modules) <= SUPPORTED_MODULES):
            raise ValueError('Grouped plan is inconsistent.')
