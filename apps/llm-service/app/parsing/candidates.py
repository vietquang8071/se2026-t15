"""Parse provider output into versioned internal candidate models."""

from pydantic import ValidationError

from app.schemas.candidates import (
    SummaryActionsCandidate,
    SummaryActionsCandidateV2,
    validate_candidate_for_request,
)
from app.schemas.request import ExtractionRequest


class CandidateParseError(Exception):
    """Base class for sanitized candidate parsing failures."""


class CandidateFormatError(CandidateParseError):
    """Raised when output does not match the selected candidate schema."""


class CandidateRequestMismatchError(CandidateParseError):
    """Raised when candidate module values conflict with the extraction request."""


def parse_candidate(
    content: str,
    request: ExtractionRequest,
    *,
    schema_version: str = "candidate-v1",
) -> SummaryActionsCandidate | SummaryActionsCandidateV2:
    """Parse strict JSON and enforce request-aware module selection.

    This validates structure only. It does not verify that source IDs exist or
    support claims, nor does it infer or validate semantic owner/deadline data.
    """

    if not content.strip():
        raise CandidateFormatError("Candidate output must be non-empty JSON.")

    model = {
        "candidate-v1": SummaryActionsCandidate,
        "candidate-v2": SummaryActionsCandidateV2,
    }.get(schema_version)
    if model is None:
        raise CandidateFormatError("Unsupported candidate schema version.")

    try:
        candidate = model.model_validate_json(content)
    except ValidationError:
        raise CandidateFormatError(
            "Candidate output does not match the selected schema."
        ) from None

    try:
        validate_candidate_for_request(candidate, request)
    except ValueError:
        raise CandidateRequestMismatchError(
            "Candidate modules do not match the extraction request."
        ) from None

    return candidate
