"""Immutable disposition and request-bound mandatory publication state."""
from dataclasses import dataclass, field
import re
from typing import Literal

from app.services.validation_models import EvidenceVerificationFailure

DispositionKind = Literal['retained', 'source_invalid', 'rejected', 'lifecycle_excluded', 'duplicate_suppressed']
DispositionCause = Literal['publication_gates_passed', 'invalid_source_reference', 'mandatory_not_supported',
                           'unsafe_optional_removal', 'raw_evidence_invalid', 'temporal_not_publishable',
                           'business_lifecycle_exclusion', 'direct_duplicate']
_CAUSES = {
    'retained': {'publication_gates_passed'},
    'source_invalid': {'invalid_source_reference'},
    'rejected': {'mandatory_not_supported', 'unsafe_optional_removal', 'raw_evidence_invalid', 'temporal_not_publishable'},
    'lifecycle_excluded': {'business_lifecycle_exclusion'},
    'duplicate_suppressed': {'direct_duplicate'},
}
_TARGET = re.compile(r'(?:summary|summary\.key_topics\[(?:0|[1-9][0-9]*)\]|actions\[(?:0|[1-9][0-9]*)\]|decisions\[(?:0|[1-9][0-9]*)\]|issues\[(?:0|[1-9][0-9]*)\])\Z')


@dataclass(frozen=True, slots=True)
class ArtifactDisposition:
    target_id: str
    kind: DispositionKind
    cause: DispositionCause
    basis_claim_ids: tuple[str, ...]
    representative_target_id: str | None

    def __post_init__(self):
        if (type(self.target_id) is not str or not _TARGET.fullmatch(self.target_id)
                or type(self.kind) is not str or type(self.cause) is not str
                or self.cause not in _CAUSES.get(self.kind, ())
                or type(self.basis_claim_ids) is not tuple
                or any(type(item) is not str or not item.strip() for item in self.basis_claim_ids)
                or len(set(self.basis_claim_ids)) != len(self.basis_claim_ids)
                or (self.kind == 'source_invalid' and self.basis_claim_ids)
                or (self.kind != 'source_invalid' and not self.basis_claim_ids)):
            raise ValueError('Invalid artifact disposition.')
        if self.kind == 'duplicate_suppressed':
            if (type(self.representative_target_id) is not str
                    or not _TARGET.fullmatch(self.representative_target_id)
                    or self.representative_target_id == self.target_id):
                raise ValueError('Invalid artifact disposition.')
        elif self.representative_target_id is not None:
            raise ValueError('Invalid artifact disposition.')


@dataclass(frozen=True, slots=True)
class GroupedMandatoryValidatedExtraction:
    verified: object = field(repr=False)
    eligible_target_ids: tuple[str, ...]
    dispositions: tuple[ArtifactDisposition, ...]
    verified_empty_actions: bool
    verified_empty_decisions: bool
    verified_empty_issues: bool
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def validate(self):
        from app.services.grouped_publication import _derive, _integrity
        try:
            if (type(self.eligible_target_ids) is not tuple
                    or any(type(item) is not str for item in self.eligible_target_ids)
                    or type(self.dispositions) is not tuple
                    or any(type(item) is not ArtifactDisposition for item in self.dispositions)
                    or type(self.verified_empty_actions) is not bool
                    or type(self.verified_empty_decisions) is not bool
                    or type(self.verified_empty_issues) is not bool
                    or type(self._integrity) is not bytes):
                raise ValueError()
            for item in self.dispositions:
                item.__post_init__()
            expected = _derive(self.verified)
            if (expected != (self.eligible_target_ids, self.dispositions, self.verified_empty_actions,
                             self.verified_empty_decisions, self.verified_empty_issues)
                    or self._integrity != _integrity(self.verified, *expected)):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid mandatory publication state.') from None
