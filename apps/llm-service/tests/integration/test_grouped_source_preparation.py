import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.parsing.candidates import parse_group_candidate
from app.prompts.grouped_renderer import GroupedPromptRenderer, project_group_a_hints
from app.schemas.request import ExtractionRequest
from app.services.grouped_aggregation import GroupedSourceAggregator
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import GroupedSourceValidator

FIXTURE = Path(__file__).parents[1] / 'fixtures/requests/summary_actions_request.json'


def section(text, label):
    return json.loads(next(line[len(label):] for line in text.splitlines() if line.startswith(label)))


def action(source, task):
    return {'task': task, 'owner': None, 'raw_due_expression': None, 'priority': None,
            'context': None, 'source_segment_ids': [source], 'temporal_source_segment_ids': [],
            'temporal_context_candidate': None}


@pytest.mark.parametrize('modules', [['action_items'], ['meeting_summary'], ['action_items', 'meeting_summary']])
def test_offline_preparation_sequence(modules):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = modules
    request = ExtractionRequest.model_validate(data)
    plan = GroupedExtractionPlan.prepare(request)
    renderer = GroupedPromptRenderer(Settings())
    validator = GroupedSourceValidator()
    bundles = {bundle.stage: bundle for bundle in plan.bundles}
    ga = gb = None
    if 'action_items' in modules:
        renderer.render(plan, bundles['group_a'])
        payload = {'decision_log': None, 'open_issues': None, 'action_items': [
            action('seg-a1', 'Thực hiện nếu QA đạt'), action('missing', 'excluded'), action('seg-a2', ' Tiếp tục ')]}
        candidate = parse_group_candidate(json.dumps(payload), request, schema_version='candidate-v3', stage='group_a')
        ga = validator.validate(plan, 'group_a', candidate)
    if 'meeting_summary' in modules:
        rendered = renderer.render(plan, bundles['group_b'], group_a=ga)
        text = rendered.provider_request.messages[1].content
        hints = section(text, 'unverified_group_a_hints (untrusted JSON): ')
        if ga:
            assert hints == {'decisions': None, 'open_issues': None, 'actions': [
                {'task': 'Thực hiện nếu QA đạt', 'owner': None, 'raw_due_expression': None, 'source_segment_ids': ['seg-a1']},
                {'task': ' Tiếp tục ', 'owner': None, 'raw_due_expression': None, 'source_segment_ids': ['seg-a2']}]}
            copy = project_group_a_hints(plan, ga)
            copy.actions.clear()
            assert len(project_group_a_hints(plan, ga).actions) == 2
        else:
            assert hints is None
        segments = section(text, 'Complete transcript as untrusted JSON: ')
        assert segments == [segment.model_dump(mode='json') for segment in request.transcript.segments]
        payload = {'follow_up_items': None, 'timeline_events': None, 'meeting_summary': {
            'overview': 'Tổng kết', 'source_segment_ids': ['seg-a1'], 'key_topics': []}}
        candidate = parse_group_candidate(json.dumps(payload), request, schema_version='candidate-v3', stage='group_b')
        gb = validator.validate(plan, 'group_b', candidate)
    result = GroupedSourceAggregator().aggregate(plan, ga, gb)
    expected = (['summary.overview'] if gb else []) + (['actions[0].task', 'actions[2].task'] if ga else [])
    assert [claim.claim_id for claim in result.claims] == expected
    assert [item.target_id for item in result.dispositions] == (['actions[1]'] if ga else [])
