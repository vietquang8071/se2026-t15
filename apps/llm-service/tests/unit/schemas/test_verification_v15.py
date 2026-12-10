import pytest
from pydantic import ValidationError
from app.schemas.verification import EvidenceVerificationOutputV15


def test_v15_requires_both_roots_and_nullable_fields():
    data = {'checks': [{'claim_id': 'actions[0].task', 'status': 'supported', 'reason': None, 'reference_kind': None, 'temporal_orientation': None}], 'relationships': []}
    assert EvidenceVerificationOutputV15.model_validate(data).relationships == []
    with pytest.raises(ValidationError):
        EvidenceVerificationOutputV15.model_validate({'checks': data['checks']})
    with pytest.raises(ValidationError):
        EvidenceVerificationOutputV15.model_validate({'checks': [{'claim_id': 'x', 'status': 'supported'}], 'relationships': []})


REASONS = [None, 'conditional_only', 'dependency_only', 'negated', 'superseded', 'conflicting_deadlines', 'insufficient_context', 'conflicting_statements', 'not_qualified', 'resolved', 'cancelled', 'completed']


@pytest.mark.parametrize('status', ['supported', 'uncertain', 'unsupported'])
@pytest.mark.parametrize('reason', REASONS)
def test_global_status_reason_matrix(status, reason):
    expected = (reason is None or (status == 'uncertain' and reason in ('conditional_only', 'dependency_only', 'conflicting_deadlines', 'insufficient_context', 'conflicting_statements')) or (status == 'unsupported' and reason in ('conditional_only', 'dependency_only', 'negated', 'superseded', 'not_qualified', 'resolved', 'cancelled', 'completed')))
    data = {'checks': [{'claim_id': 'x', 'status': status, 'reason': reason, 'reference_kind': None, 'temporal_orientation': None}], 'relationships': []}
    if expected:
        assert EvidenceVerificationOutputV15.model_validate(data).checks[0].reason == reason
    else:
        with pytest.raises(ValidationError):
            EvidenceVerificationOutputV15.model_validate(data)


@pytest.mark.parametrize('bad', [
    {'checks': [], 'relationships': []}, {'checks': [], 'relationships': [], 'extra': 1},
    {'checks': 'x', 'relationships': []}, {'checks': [{'claim_id': '', 'status': 'supported', 'reason': None, 'reference_kind': None, 'temporal_orientation': None}], 'relationships': []},
    {'checks': [{'claim_id': 'x', 'status': 'supported', 'reason': None, 'reference_kind': None, 'temporal_orientation': None, 'extra': 1}], 'relationships': []},
])
def test_schema_rejects_invalid_payloads(bad):
    with pytest.raises(ValidationError):
        EvidenceVerificationOutputV15.model_validate(bad)


def test_v15_root_is_not_accepted_by_historical_contracts():
    from app.schemas.verification import EvidenceVerificationOutput, EvidenceVerificationOutputV14
    payload = {'checks': [{'claim_id': 'x', 'status': 'supported', 'reason': None,
                           'reference_kind': None, 'temporal_orientation': None}], 'relationships': []}
    for historical in (EvidenceVerificationOutput, EvidenceVerificationOutputV14):
        with pytest.raises(ValidationError):
            historical.model_validate(payload)
