"""Strict V15 JSON parsing without repairs or response disclosure."""

from pydantic import ValidationError

from app.parsing.candidates import CandidateParseError, _validation_fields, parse_candidate_object
from app.schemas.verification import EvidenceVerificationOutputV15
from app.services.validation_models import EvidenceVerificationFailure


class VerifierFormatError(EvidenceVerificationFailure):
    def __init__(self, category, fields=()):
        super().__init__('INVALID_STRUCTURED_OUTPUT', 'Invalid verifier output.', diagnostic_category=category)
        self.fields = fields


def parse_evidence_v15(content: str) -> EvidenceVerificationOutputV15:
    if type(content) is not str:
        raise VerifierFormatError('invalid_json')
    try:
        return EvidenceVerificationOutputV15.model_validate(parse_candidate_object(content))
    except CandidateParseError as error:
        raise VerifierFormatError(error.category) from None
    except ValidationError as error:
        raise VerifierFormatError('schema_violation', _validation_fields(error, EvidenceVerificationOutputV15)) from None
    except (ValueError, TypeError, RecursionError):
        raise VerifierFormatError('invalid_json') from None
