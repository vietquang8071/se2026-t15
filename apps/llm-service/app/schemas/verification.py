"""Strict, private schema returned by the semantic evidence verifier."""

from typing import Literal

from pydantic import Field, StrictStr, model_validator

from app.schemas.common import ContractModel


class VerificationCheck(ContractModel):
    claim_id: StrictStr = Field(min_length=1, max_length=256)
    status: Literal["supported", "uncertain", "unsupported"]


class EvidenceVerificationOutput(ContractModel):
    checks: list[VerificationCheck] = Field(min_length=1)


class VerificationCheckV14(VerificationCheck):
    """Extended verifier output; all metadata fields must be present."""

    claim_id: StrictStr = Field(min_length=1, max_length=256, repr=False)
    reason: Literal[
        "conditional_only", "dependency_only", "negated", "superseded",
        "conflicting_deadlines", "insufficient_context",
    ] | None = Field(repr=False)
    reference_kind: Literal["meeting_anchor", "other_reference", "unknown"] | None = Field(repr=False)
    temporal_orientation: Literal["future", "present", "past", "unknown"] | None = Field(repr=False)

    @model_validator(mode="after")
    def valid_status_reason(self):
        allowed = {
            "supported": {None},
            "uncertain": {None, "conditional_only", "dependency_only", "conflicting_deadlines", "insufficient_context"},
            "unsupported": {None, "conditional_only", "dependency_only", "negated", "superseded"},
        }
        if self.reason not in allowed[self.status]:
            raise ValueError("Invalid status and reason combination.")
        return self


class EvidenceVerificationOutputV14(ContractModel):
    checks: list[VerificationCheckV14] = Field(min_length=1)


class VerificationCheckV15(ContractModel):
    """Strict V15 check; claim meaning is supplied by trusted server state."""
    claim_id: StrictStr = Field(min_length=1, max_length=256, repr=False)
    status: Literal['supported', 'uncertain', 'unsupported']
    reason: Literal['conditional_only', 'dependency_only', 'negated', 'superseded',
                    'conflicting_deadlines', 'insufficient_context', 'conflicting_statements',
                    'not_qualified', 'resolved', 'cancelled', 'completed'] | None = Field(repr=False)
    reference_kind: Literal['meeting_anchor', 'other_reference', 'unknown'] | None = Field(repr=False)
    temporal_orientation: Literal['future', 'present', 'past', 'unknown'] | None = Field(repr=False)

    @model_validator(mode='after')
    def valid_status_reason(self):
        allowed = {
            'supported': {None},
            'uncertain': {None, 'conditional_only', 'dependency_only', 'conflicting_deadlines', 'insufficient_context', 'conflicting_statements'},
            'unsupported': {None, 'conditional_only', 'dependency_only', 'negated', 'superseded', 'not_qualified', 'resolved', 'cancelled', 'completed'},
        }
        if self.reason not in allowed[self.status]:
            raise ValueError('Invalid status and reason combination.')
        return self


class VerificationRelationshipV15(ContractModel):
    kind: Literal['duplicate', 'same_temporal_target', 'conflict']
    left_claim_id: StrictStr = Field(min_length=1, max_length=256, repr=False)
    right_claim_id: StrictStr = Field(min_length=1, max_length=256, repr=False)


class EvidenceVerificationOutputV15(ContractModel):
    checks: list[VerificationCheckV15] = Field(min_length=1, repr=False)
    relationships: list[VerificationRelationshipV15] = Field(repr=False)
