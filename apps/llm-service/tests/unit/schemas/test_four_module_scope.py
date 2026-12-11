import pytest
from pydantic import ValidationError

from app.schemas.candidates import GroupACandidate, GroupBCandidate


def test_group_roots_are_fixed():
    assert set(GroupACandidate.model_fields) == {'decision_log', 'open_issues', 'action_items'}
    assert set(GroupBCandidate.model_fields) == {'meeting_summary'}


@pytest.mark.parametrize('key', ['follow_up_items', 'timeline_events'])
def test_group_b_rejects_deferred_null_keys(key):
    with pytest.raises(ValidationError):
        GroupBCandidate.model_validate({'meeting_summary': None, key: None})


def test_aggregate_rejects_deferred_request():
    import json
    from pathlib import Path
    from app.schemas.candidates import aggregate_group_candidates
    from app.schemas.request import ExtractionRequest
    fixture = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
    data = json.loads(fixture.read_text())
    data['extraction']['requested_modules'] = ['action_items', 'follow_up_items']
    request = ExtractionRequest.model_validate(data)
    candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': []})
    with pytest.raises(ValueError):
        aggregate_group_candidates(request, candidate, None)
