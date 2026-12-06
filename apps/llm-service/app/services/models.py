"""Internal data contracts between extraction pipeline stages."""

from dataclasses import dataclass, field
from datetime import datetime

from app.providers.models import ProviderUsage
from app.prompts.renderer import RenderedPrompt
from app.schemas.candidates import SummaryActionsCandidate, SummaryActionsCandidateV2
from app.schemas.request import ExtractionRequest


@dataclass(frozen=True, slots=True)
class PreparedRequest:
    """Validated request and rendered prompt, ready for provider invocation."""

    request: ExtractionRequest = field(repr=False)
    rendered_prompt: RenderedPrompt = field(repr=False)


@dataclass(frozen=True, slots=True)
class PreparedExtraction:
    """Parsed but unverified candidate and metadata from actual generation."""

    request: ExtractionRequest = field(repr=False)
    candidate: SummaryActionsCandidate | SummaryActionsCandidateV2 = field(repr=False)
    prompt_version: str
    candidate_schema_version: str
    model_id: str
    provider: str | None = None
    token_usage: ProviderUsage | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        expected = {
            "extract-v1.0": ("candidate-v1", SummaryActionsCandidate),
            "extract-v1.1": ("candidate-v2", SummaryActionsCandidateV2),
        }.get(self.prompt_version)
        if (
            expected is None
            or self.candidate_schema_version != expected[0]
            or type(self.candidate) is not expected[1]
        ):
            raise ValueError("Candidate version metadata is inconsistent.")
