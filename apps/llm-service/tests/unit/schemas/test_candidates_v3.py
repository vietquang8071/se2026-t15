import pytest
from pydantic import ValidationError


from app.schemas.candidates import DecisionCandidate, OpenIssueCandidate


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


@pytest.mark.parametrize('cls,data', [
    (DecisionCandidate, {'decision': 'D', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['a']}),
    (OpenIssueCandidate, {'issue_or_question': 'Q', 'raised_by': None, 'blocker_severity': None, 'source_segment_ids': ['a']}),
])
def test_all_artifact_fields_are_required(cls, data):
    for key in data:
        with pytest.raises(ValidationError):
            cls.model_validate({k: v for k, v in data.items() if k != key})


@pytest.mark.parametrize('day', [True, '2', 1.2, 0, 32, None])
def test_context_component_validation(day):
    from app.schemas.candidates import TemporalContextCandidate
    with pytest.raises(ValidationError):
        TemporalContextCandidate.model_validate({'day': day, 'month': None, 'year': None, 'source_segment_ids': ['a']})


def test_root_json_schema_required_fields():
    from app.schemas.candidates import GroupACandidate, GroupBCandidate, FourModuleCandidate
    for model, keys in [(GroupACandidate, {'decision_log', 'open_issues', 'action_items'}), (GroupBCandidate, {'meeting_summary'}), (FourModuleCandidate, {'meeting_summary', 'action_items', 'decision_log', 'open_issues'})]:
        schema = model.model_json_schema()
        assert set(schema['properties']) == keys
        assert set(schema['required']) == keys
        assert schema['additionalProperties'] is False


@pytest.mark.parametrize('model,fields,nullable', [
    (DecisionCandidate, {'decision', 'rationale', 'alternatives_considered', 'source_segment_ids'}, {'rationale', 'alternatives_considered'}),
    (OpenIssueCandidate, {'issue_or_question', 'raised_by', 'blocker_severity', 'source_segment_ids'}, {'raised_by', 'blocker_severity'}),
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


def test_artifact_multiple_errors_rejected():
    with pytest.raises(ValidationError) as error:
        DecisionCandidate.model_validate({'decision': '', 'rationale': None, 'alternatives_considered': [], 'source_segment_ids': []})
    assert len(error.value.errors()) >= 3


def test_root_fields_are_all_required_and_nullable():
    from app.schemas.candidates import GroupACandidate, GroupBCandidate, FourModuleCandidate
    for model in (GroupACandidate, GroupBCandidate, FourModuleCandidate):
        schema = model.model_json_schema()
        for field in schema['properties'].values():
            assert any(part.get('type') == 'null' for part in field.get('anyOf', []))
