import asyncio
import json

import pytest

from app.schemas.request import TranscriptSegment
from app.services.grouped_diagnostics import SyntheticEvaluationAuthorization
from app.services.grouped_planning import HYBRID_STRATEGY
from app.services.pipeline_profile import HYBRID_PROFILE
from test_grouped_execution import action, request
from test_grouped_http import _SUPPORTED_SUBSETS, call
from test_grouped_publication import PublicationProvider, topic
from test_grouped_safeguards import dated


def prompt_json(prompt, label):
    return json.loads(next(line.removeprefix(label) for line in prompt.splitlines() if line.startswith(label)))


def exchange(provider, modules, **options):
    traces = []
    response = asyncio.run(call(provider, list(modules), profile=HYBRID_PROFILE, evaluation_trace_sink=traces.append,
                                evaluation_authorization=SyntheticEvaluationAuthorization('B07.2 test'), **options))
    assert len(traces) == 1
    return response, traces[0].validate()


@pytest.mark.parametrize('modules', _SUPPORTED_SUBSETS)
def test_hybrid_http_masks_stage_order_and_budgets(modules):
    provider = PublicationProvider()
    response, trace = exchange(provider, modules, openrouter_hybrid_action_max_output_tokens=30001,
                               openrouter_hybrid_decision_issue_max_output_tokens=30002,
                               openrouter_hybrid_summary_max_output_tokens=30003,
                               openrouter_hybrid_verifier_max_output_tokens=30004)
    assert response.status_code == 200, response.text
    assert {name for name, value in response.json()['modules'].items() if value is not None} == set(modules)
    expected = [('action_extraction', ('action_items',), 30001),
                ('decision_issue_extraction', ('decision_log', 'open_issues'), 30002),
                ('summary_extraction', ('meeting_summary',), 30003)]
    expected = [(stage, tuple(name for name in mask if name in modules), cap)
                for stage, mask, cap in expected if set(mask).intersection(modules)]
    assert trace.execution_plan.strategy == HYBRID_STRATEGY
    assert [stage.stage for stage in trace.executed_stages] == [item[0] for item in expected] + ['verification']
    assert [call.max_output_tokens for call in provider.calls] == [item[2] for item in expected] + [30004]
    assert all(item.stage_identity.startswith(HYBRID_STRATEGY) for item in trace.execution_plan.planned_stages)
    for (_, mask, _), generation in zip(expected, provider.calls[:-1], strict=True):
        prompt = generation.messages[1].content
        assert prompt_json(prompt, 'Requested modules: ') == list(mask)
        assert [segment['id'] for segment in prompt_json(prompt, 'Complete transcript as untrusted JSON: ')] == [
            segment.id for segment in request(list(modules)).transcript.segments]
        if mask == ('meeting_summary',):
            hints = prompt_json(prompt, 'Unverified candidate hints (untrusted JSON): ')
            present = {key for key, value in (hints or {}).items() if value is not None}
            assert present == {key for key, module in [('actions', 'action_items'), ('decisions', 'decision_log'),
                                                        ('open_issues', 'open_issues')] if module in modules}


def test_stale_deadline_and_unknown_sources_do_not_flow_into_hints():
    modules = ['action_items', 'decision_log', 'open_issues', 'meeting_summary']
    req = request(modules, text='Submit the report Friday.')
    speaker = req.transcript.segments[0].speaker_id
    req.transcript.segments.append(TranscriptSegment(id='seg-correction', speaker_id=speaker, start=23, end=24,
                                                    text='Correction: replace Friday with Monday.'))
    provider = PublicationProvider(actions=[action('invalid source action', 'missing'), dated('Friday')],
                                   topics=[topic('Friday deadline')],
                                   verdicts={'actions[1].raw_due_expression': ('unsupported', 'superseded'),
                                             'summary.key_topics[0]': ('unsupported', 'superseded')})
    response, trace = exchange(provider, modules, req=req)
    assert response.status_code == 200, response.text
    summary_prompt = provider.calls[2].messages[1].content
    hints = prompt_json(summary_prompt, 'Unverified candidate hints (untrusted JSON): ')
    assert hints['actions'] == [{'task': 'finish report', 'owner': None, 'source_segment_ids': ['seg-a1']}]
    assert 'Friday' not in json.dumps(hints)
    assert 'superseding earlier statements' in summary_prompt
    assert 'Correction: replace Friday with Monday.' in summary_prompt
    assert response.json()['modules']['action_items'][0]['due_date'] is None
    assert response.json()['modules']['meeting_summary']['key_topics'] == []
    assert any(item.public_id == 'ACT-001' and item.target_id == 'actions[1]' for item in trace.published_target_map)


@pytest.mark.parametrize('stop_at,mutation,expected_code,diagnostic', [
    (1, 'length', 'PROVIDER_FAILURE', None),
    (2, 'hidden', 'INVALID_STRUCTURED_OUTPUT', None),
    (3, 'json', 'INVALID_STRUCTURED_OUTPUT', None),
    (4, 'extra', 'INVALID_STRUCTURED_OUTPUT', ('schema_violation', (((), 'extra_forbidden'),))),
    (4, 'coverage', 'INVALID_STRUCTURED_OUTPUT', ('claim_coverage_mismatch', ())),
    (4, 'duplicate', 'INVALID_STRUCTURED_OUTPUT', ('duplicate_keys', ())),
])
def test_terminal_failures_do_not_publish_or_call_later_stages(stop_at, mutation, expected_code, diagnostic):
    class Fault(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if len(self.calls) == stop_at:
                if mutation == 'length':
                    result.finish_reason = 'length'
                else:
                    result.content = {
                        'hidden': json.dumps(json.loads(result.content) | {'action_items': []}),
                        'json': '{',
                        'extra': json.dumps(json.loads(result.content) | {'private-key': 'private-value'}),
                        'coverage': '{"checks":[{"claim_id":"private-claim","status":"supported","reason":null,'
                                    '"reference_kind":null,"temporal_orientation":null}],"relationships":[]}',
                        'duplicate': '{"checks":[],"checks":[],"relationships":[]}',
                    }[mutation]
            return result

    provider = Fault()
    response, trace = exchange(provider, ['action_items', 'decision_log', 'open_issues', 'meeting_summary'])
    assert response.status_code == 502 and expected_code in response.text
    assert len(provider.calls) == stop_at
    assert trace.executed_stages[-1].verifier_schema_diagnostic == diagnostic
    assert trace.response_sha256 is None
    assert 'private-' not in response.text
    assert 'private-' not in repr(trace.executed_stages[-1].verifier_schema_diagnostic)
