import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.config import Settings
from app.prompts.grouped_renderer import GroupAHints, GroupedPromptRenderer, project_group_a_hints
from app.prompts.renderer import PromptRendererError
from app.schemas.candidates import GroupACandidate
from app.schemas.request import ExtractionRequest
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import GroupedSourceValidator
from app.services.validation_models import SourceValidationFailure

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'


def prepare():
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items', 'meeting_summary']
    plan = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    return data, plan


def item(task, ids):
    return {'task': task, 'owner': None, 'raw_due_expression': None, 'priority': 'High',
            'context': 'private context', 'source_segment_ids': ids,
            'temporal_source_segment_ids': [], 'temporal_context_candidate': None}


def state(plan, actions):
    candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': actions})
    return candidate, GroupedSourceValidator().validate(plan, 'group_a', candidate)


def test_projection_filters_and_isolates():
    _, plan = prepare()
    original, group = state(plan, [item('  Làm nếu QA đạt  ', ['seg-a2', 'seg-a1']), item('excluded', ['missing']), item('third', ['seg-a2'])])
    expected = {'decisions': None, 'open_issues': None, 'actions': [
        {'task': '  Làm nếu QA đạt  ', 'owner': None, 'raw_due_expression': None, 'source_segment_ids': ['seg-a1', 'seg-a2']},
        {'task': 'third', 'owner': None, 'raw_due_expression': None, 'source_segment_ids': ['seg-a2']}]}
    projected = project_group_a_hints(plan, group)
    assert projected.model_dump() == expected
    original.action_items[0].task = 'changed'
    group.source_valid_candidate.action_items[0].task = 'changed'
    projected.actions.clear()
    assert project_group_a_hints(plan, group).model_dump() == expected
    with pytest.raises(SourceValidationFailure):
        state(plan, [item('excluded', ['missing'])])


@pytest.mark.parametrize('field', ['request_id', 'meeting_id', 'revision', 'transcript'])
def test_wrong_request_is_rejected(field):
    data, plan = prepare()
    _, group = state(plan, [item('private sentinel', ['seg-a1'])])
    if field == 'request_id': data['request_id'] = 'other'
    elif field == 'meeting_id': data['meeting']['id'] = 'other'
    elif field == 'revision': data['transcript']['revision_id'] = 'other'
    else: data['transcript']['segments'][0]['text'] = 'other transcript'
    other = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    with pytest.raises(ValueError) as error:
        project_group_a_hints(other, group)
    assert 'private sentinel' not in str(error.value)


def test_renderer_rejects_raw_and_tampered_source():
    _, plan = prepare()
    _, group = state(plan, [item('private sentinel', ['seg-a1'])])
    bundle = plan.bundles[1]
    renderer = GroupedPromptRenderer(Settings())
    for invalid in (None, {}, GroupAHints(decisions=None, open_issues=None, actions=[])):
        with pytest.raises(PromptRendererError):
            renderer.render(plan, bundle, group_a=invalid)
    object.__setattr__(group, 'action_indexes', (9,))
    with pytest.raises(PromptRendererError) as error:
        renderer.render(plan, bundle, group_a=group)
    assert 'private sentinel' not in str(error.value)
    assert 'private sentinel' not in repr(group)
