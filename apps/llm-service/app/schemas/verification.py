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
