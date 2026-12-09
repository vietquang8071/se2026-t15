import pytest
from pydantic import ValidationError
from app.schemas.candidates import FollowUpCandidate


def test_followup_dependency_and_temporal_invariant():
    data = dict(item='Check', responsible_party=None, target_trigger_or_date='after QA', temporal_expression=None, source_segment_ids=['seg-1'], temporal_source_segment_ids=[], temporal_context_candidate=None)
    assert FollowUpCandidate.model_validate(data).target_trigger_or_date == 'after QA'
    with pytest.raises(ValidationError):
        FollowUpCandidate.model_validate({**data, 'temporal_source_segment_ids': ['seg-1']})


from app.schemas.candidates import DecisionCandidate, OpenIssueCandidate, TimelineEventCandidate


def test_artifact_models_are_strict():
    decision = {'decision': ' D ', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['unknown', 'seg']}
    assert DecisionCandidate.model_validate(decision).source_segment_ids == ['unknown', 'seg']
    for change in ({'decision': '  '}, {'alternatives_considered': []}, {'source_segment_ids': ['a', 'a']}, {'source_segment_ids': []}, {'source_segment_ids': ['x' * 129]}, {'id': 'D-1'}):
        with pytest.raises(ValidationError):
            DecisionCandidate.model_validate({**decision, **change})
    for severity in ('High', 'Medium', 'Low'):
        assert OpenIssueCandidate.model_validate({'issue_or_question': 'Issue', 'raised_by': None, 'blocker_severity': severity, 'source_segment_ids': ['s']})
    with pytest.raises(ValidationError):
        OpenIssueCandidate.model_validate({'issue_or_question': 'Issue', 'raised_by': None, 'blocker_severity': 'high', 'source_segment_ids': ['s']})


@pytest.mark.parametrize('event_type', ['milestone', 'deadline', 'demo', 'release', 'review', 'other'])
def test_timeline_types_and_sources(event_type):
    item = {'event': 'demo', 'event_type': event_type, 'raw_statement': 'next week', 'temporal_expression': 'next week', 'source_segment_ids': ['a', 'b'], 'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': {'day': 31, 'month': 2, 'year': None, 'source_segment_ids': ['b']}}
    assert TimelineEventCandidate.model_validate(item)
    for change in ({'temporal_expression': None}, {'temporal_source_segment_ids': []}, {'temporal_source_segment_ids': ['z']}, {'temporal_source_segment_ids': ['a', 'a']}):
        with pytest.raises(ValidationError):
            TimelineEventCandidate.model_validate({**item, **change})


TIMELINE_FIXTURE = {
    'event': 'Demo', 'event_type': 'demo', 'raw_statement': 'Tuần sau sẽ demo',
    'temporal_expression': 'Tuần sau', 'source_segment_ids': ['a'],
    'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': None,
}


def test_timeline_fixture_is_valid():
    assert TimelineEventCandidate.model_validate(TIMELINE_FIXTURE)


@pytest.mark.parametrize(('field', 'value', 'error_type'), [
    ('event_type', 'Demo', 'literal_error'),
    ('temporal_expression', '', 'string_too_short'),
    ('temporal_expression', '   ', 'blank_string'),
    ('resolved_date', '2027-01-01', 'extra_forbidden'),
])
def test_timeline_single_invalid_field(field, value, error_type):
    with pytest.raises(ValidationError) as error:
        TimelineEventCandidate.model_validate({**TIMELINE_FIXTURE, field: value})
    assert any(item['loc'] == (field,) and item['type'] == error_type for item in error.value.errors())


def test_unresolved_temporal_expression_is_structurally_valid():
    candidate = TimelineEventCandidate.model_validate({
        **TIMELINE_FIXTURE,
        'raw_statement': 'Khi nhóm có thể sắp xếp, sẽ tiến hành buổi trình diễn',
        'temporal_expression': 'khi nhóm có thể sắp xếp',
    })
    assert candidate.temporal_expression == 'khi nhóm có thể sắp xếp'


@pytest.mark.parametrize('cls,data', [
    (DecisionCandidate, {'decision': 'D', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['a']}),
    (OpenIssueCandidate, {'issue_or_question': 'Q', 'raised_by': None, 'blocker_severity': None, 'source_segment_ids': ['a']}),
    (FollowUpCandidate, {'item': 'I', 'responsible_party': None, 'target_trigger_or_date': None, 'temporal_expression': None, 'source_segment_ids': ['a'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}),
    (TimelineEventCandidate, {'event': 'E', 'event_type': 'demo', 'raw_statement': 'R', 'temporal_expression': 'T', 'source_segment_ids': ['a'], 'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': None}),
])
def test_all_artifact_fields_are_required(cls, data):
    for key in data:
        with pytest.raises(ValidationError):
            cls.model_validate({k: v for k, v in data.items() if k != key})


@pytest.mark.parametrize('change', [
    {'target_trigger_or_date': None, 'temporal_expression': 'tomorrow', 'temporal_source_segment_ids': ['a']},
    {'temporal_source_segment_ids': ['a']},
    {'temporal_context_candidate': {'day': 1, 'month': None, 'year': None, 'source_segment_ids': ['a']}},
    {'target_trigger_or_date': 'tomorrow', 'temporal_expression': 'tomorrow', 'temporal_source_segment_ids': []},
    {'target_trigger_or_date': 'tomorrow', 'temporal_expression': 'tomorrow', 'temporal_source_segment_ids': ['b']},
    {'target_trigger_or_date': 'tomorrow', 'temporal_expression': 'tomorrow', 'temporal_source_segment_ids': ['a', 'a']},
])
def test_followup_invalid_temporal_states(change):
    data = {'item': 'Follow up', 'responsible_party': None, 'target_trigger_or_date': None, 'temporal_expression': None, 'source_segment_ids': ['a'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}
    with pytest.raises(ValidationError):
        FollowUpCandidate.model_validate({**data, **change})


@pytest.mark.parametrize('day', [True, '2', 1.2, 0, 32, None])
def test_context_component_validation(day):
    from app.schemas.candidates import TemporalContextCandidate
    with pytest.raises(ValidationError):
        TemporalContextCandidate.model_validate({'day': day, 'month': None, 'year': None, 'source_segment_ids': ['a']})


def test_root_json_schema_required_fields():
    from app.schemas.candidates import GroupACandidate, GroupBCandidate, SixModuleCandidate
    for model, keys in [(GroupACandidate, {'decision_log', 'open_issues', 'action_items'}), (GroupBCandidate, {'follow_up_items', 'timeline_events', 'meeting_summary'}), (SixModuleCandidate, {'meeting_summary', 'action_items', 'decision_log', 'open_issues', 'follow_up_items', 'timeline_events'})]:
        schema = model.model_json_schema()
        assert set(schema['properties']) == keys
        assert set(schema['required']) == keys
        assert schema['additionalProperties'] is False


@pytest.mark.parametrize('model,fields,nullable', [
    (DecisionCandidate, {'decision', 'rationale', 'alternatives_considered', 'source_segment_ids'}, {'rationale', 'alternatives_considered'}),
    (OpenIssueCandidate, {'issue_or_question', 'raised_by', 'blocker_severity', 'source_segment_ids'}, {'raised_by', 'blocker_severity'}),
    (FollowUpCandidate, {'item', 'responsible_party', 'target_trigger_or_date', 'temporal_expression', 'source_segment_ids', 'temporal_source_segment_ids', 'temporal_context_candidate'}, {'responsible_party', 'target_trigger_or_date', 'temporal_expression', 'temporal_context_candidate'}),
    (TimelineEventCandidate, {'event', 'event_type', 'raw_statement', 'temporal_expression', 'source_segment_ids', 'temporal_source_segment_ids', 'temporal_context_candidate'}, {'temporal_context_candidate'}),
])
def test_artifact_schema_fields_and_nullability(model, fields, nullable):
    schema = model.model_json_schema()
    assert set(schema['properties']) == fields
    assert set(schema['required']) == fields
    assert schema['additionalProperties'] is False
    for field in fields:
        alternatives = schema['properties'][field].get('anyOf', [])
        assert any(item.get('type') == 'null' for item in alternatives) == (field in nullable)


@pytest.mark.parametrize('sources', [[1], [''], ['  ']])
def test_invalid_source_identifiers(sources):
    with pytest.raises(ValidationError):
        DecisionCandidate.model_validate({'decision': 'D', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': sources})


def test_followup_mixed_target_and_context_subset():
    data = {'item': 'Kiểm tra', 'responsible_party': None, 'target_trigger_or_date': 'tuần sau nếu đủ dữ liệu', 'temporal_expression': 'tuần sau', 'source_segment_ids': ['a', 'b'], 'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': {'day': 31, 'month': 2, 'year': None, 'source_segment_ids': ['b']}}
    assert FollowUpCandidate.model_validate(data).target_trigger_or_date == data['target_trigger_or_date']
    data['temporal_context_candidate']['source_segment_ids'] = ['c']
    with pytest.raises(ValidationError):
        FollowUpCandidate.model_validate(data)


@pytest.mark.parametrize('context', [
    {'day': None, 'month': 13, 'year': None, 'source_segment_ids': ['a']},
    {'day': None, 'month': None, 'year': 10000, 'source_segment_ids': ['a']},
    {'day': 1, 'month': None, 'year': None, 'source_segment_ids': []},
    {'day': 1, 'month': None, 'year': None, 'source_segment_ids': ['a', 'a']},
    {'day': 1, 'month': None, 'source_segment_ids': ['a']},
    {'day': 1, 'month': None, 'year': None, 'source_segment_ids': ['a'], 'extra': 1},
])
def test_context_invalid_details(context):
    from app.schemas.candidates import TemporalContextCandidate
    with pytest.raises(ValidationError):
        TemporalContextCandidate.model_validate(context)


def test_wrong_artifact_types_and_fields():
    with pytest.raises(ValidationError):
        DecisionCandidate.model_validate({'decision': 7, 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['a']})


def test_timeline_context_evidence_must_be_an_artifact_source():
    data = {'event': 'E', 'event_type': 'other', 'raw_statement': 'R', 'temporal_expression': 'T', 'source_segment_ids': ['a'], 'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': {'day': 1, 'month': None, 'year': None, 'source_segment_ids': ['b']}}
    with pytest.raises(ValidationError):
        TimelineEventCandidate.model_validate(data)


def test_artifact_multiple_errors_rejected():
    with pytest.raises(ValidationError) as error:
        DecisionCandidate.model_validate({'decision': '', 'rationale': None, 'alternatives_considered': [], 'source_segment_ids': []})
    assert len(error.value.errors()) >= 3


def test_root_fields_are_all_required_and_nullable():
    from app.schemas.candidates import GroupACandidate, GroupBCandidate, SixModuleCandidate
    for model in (GroupACandidate, GroupBCandidate, SixModuleCandidate):
        schema = model.model_json_schema()
        for field in schema['properties'].values():
            assert any(part.get('type') == 'null' for part in field.get('anyOf', []))
