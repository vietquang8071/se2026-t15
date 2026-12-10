"""Strict V15 JSON parsing without repairs or response disclosure."""
import json

from app.parsing.candidates import _unique_object, _reject_constant
from app.schemas.verification import EvidenceVerificationOutputV15
from app.services.validation_models import EvidenceVerificationFailure


def parse_evidence_v15(content: str) -> EvidenceVerificationOutputV15:
    try:
        if type(content) is not str:
            raise ValueError()
        value = json.loads(content, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if type(value) is not dict:
            raise ValueError()
        return EvidenceVerificationOutputV15.model_validate(value)
    except (ValueError, TypeError, RecursionError):
        raise EvidenceVerificationFailure('INVALID_STRUCTURED_OUTPUT', 'Invalid verifier output.') from None
