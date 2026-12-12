import pytest
from app.parsing.verification import parse_evidence_v15
from app.services.validation_models import EvidenceVerificationFailure


def test_strict_json_rejects_duplicate_keys_and_hides_input():
    with pytest.raises(EvidenceVerificationFailure) as error:
        parse_evidence_v15('{"checks":[],"checks":[],"private sentinel":1}')
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'
    assert 'private sentinel' not in str(error.value)


@pytest.mark.parametrize('payload', ['[]', '```json\n{}\n```', '{', '{"checks":NaN,"relationships":[]}', '{"checks":[{"claim_id":"x","claim_id":"x"}],"relationships":[]}', '{"checks":[],"relationships":[{"kind":"conflict","kind":"conflict"}]}'])
def test_rejects_invalid_json_without_echo(payload):
    with pytest.raises(EvidenceVerificationFailure) as error:
        parse_evidence_v15(payload)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'
