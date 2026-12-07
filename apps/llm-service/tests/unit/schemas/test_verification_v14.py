import pytest
from pydantic import ValidationError

from app.schemas.verification import EvidenceVerificationOutputV14


def check(**updates):
    value = {"claim_id": "actions[0].raw_due_expression", "status": "supported", "reason": None,
             "reference_kind": "meeting_anchor", "temporal_orientation": "future"}
    value.update(updates)
    return {"checks": [value]}


def test_extended_verification_accepts_temporal_metadata():
    result = EvidenceVerificationOutputV14.model_validate(check())
    assert result.checks[0].reference_kind == "meeting_anchor"


@pytest.mark.parametrize("updates", [
    {"reason": "negated"}, {"status": "uncertain", "reason": "superseded"},
    {"status": "unsupported", "reason": "conflicting_deadlines"},
    {"reference_kind": "invented"}, {"temporal_orientation": True}, {"extra": "unexpected"},
])
def test_invalid_extended_verdicts_rejected(updates):
    with pytest.raises(ValidationError):
        EvidenceVerificationOutputV14.model_validate(check(**updates))


def test_metadata_fields_are_required():
    payload = check()
    payload["checks"][0].pop("reason")
    with pytest.raises(ValidationError):
        EvidenceVerificationOutputV14.model_validate(payload)


@pytest.mark.parametrize(("status", "reason"), [
    ("supported", None), ("uncertain", None), ("uncertain", "conditional_only"),
    ("uncertain", "dependency_only"), ("uncertain", "conflicting_deadlines"),
    ("uncertain", "insufficient_context"), ("unsupported", None),
    ("unsupported", "conditional_only"), ("unsupported", "dependency_only"),
    ("unsupported", "negated"), ("unsupported", "superseded"),
])
def test_allowed_status_reason_pairs(status, reason):
    assert EvidenceVerificationOutputV14.model_validate(check(status=status, reason=reason)).checks[0].reason == reason


def test_v14_output_is_rejected_by_legacy_schema():
    from app.schemas.verification import EvidenceVerificationOutput
    with pytest.raises(ValidationError):
        EvidenceVerificationOutput.model_validate(check())


def test_verification_check_repr_hides_sensitive_metadata():
    result = EvidenceVerificationOutputV14.model_validate(check(claim_id="secret-claim"))
    representation = repr(result.checks[0])
    assert "secret-claim" not in representation
    assert "meeting_anchor" not in representation
