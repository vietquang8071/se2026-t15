import asyncio
import itertools
import json
from datetime import date

import httpx
import pytest

from app.application import create_app
from app.core.config import Settings
from app.providers.errors import ProviderFailureError
from app.providers.models import ProviderResult, ProviderUsage
from app.providers.openrouter import OpenRouterAdapter
from app.schemas.request import TranscriptSegment
from app.services.factory import create_grouped_extraction_service, create_verified_extraction_service
from app.services.grouped_execution_models import UsageSnapshot
from app.services.pipeline_profile import FOUR_MODULE_PROFILE, TEMPORAL_PROFILE
from app.services.grouped_diagnostics import SyntheticEvaluationAuthorization
from test_grouped_execution import action, request
from test_grouped_publication import PublicationProvider
from test_grouped_safeguards import dated
from test_grouped_conflicts import relation
from test_temporal_runtime_b4 import base_action, candidate_for, checks_for, exchange as exchange_temporal, verdict
from test_verified_extraction_service import make_request as make_temporal_request


async def call(provider, modules, *, notifier=None, req=None, timeout=180,
               evaluation_trace_sink=None, evaluation_authorization=None, profile=FOUR_MODULE_PROFILE, **setting_overrides):
    settings = Settings(openrouter_model='model', llm_service_token='secret', llm_service_request_timeout_seconds=timeout, **setting_overrides)
    service = create_grouped_extraction_service(settings, provider=provider, provider_name='fake', model_id='model',
        evaluation_trace_sink=evaluation_trace_sink, evaluation_authorization=evaluation_authorization, profile=profile)
    app = create_app(settings=settings, extraction_service=service, profile=profile,
                     completion_notifier=notifier)
    body = req if isinstance(req, dict) else (req or request(modules)).model_dump(mode='json')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        return await client.post('/v1/extractions', json=body,
                                 headers={'Authorization': 'Bearer secret'})


_SUPPORTED_MODULES = ('meeting_summary', 'action_items', 'decision_log', 'open_issues')
_SUPPORTED_SUBSETS = [subset for n in range(1, 5)
                      for subset in itertools.combinations(_SUPPORTED_MODULES, n)]


def test_real_http_composition_for_all_supported_masks():
    generations = 0
    for modules in _SUPPORTED_SUBSETS:
        provider = PublicationProvider()
        response = asyncio.run(call(provider, list(modules)))
        assert response.status_code == 200, response.text
        data = response.json()
        count = 1 + int(bool(set(modules) & {'action_items', 'decision_log', 'open_issues'})) + int('meeting_summary' in modules)
        generations += len(provider.calls)
        assert len(provider.calls) == count
        expected_stages = (['group_a'] if set(modules) & {'action_items', 'decision_log', 'open_issues'} else [])
        if 'meeting_summary' in modules:
            expected_stages.append('group_b')
        expected_stages.append('verification')
        observed_stages = [
            'group_a' if call.messages[1].content.startswith('# Group A\n')
            else 'group_b' if call.messages[1].content.startswith('# Group B\n')
            else 'verification' if call.messages[1].content.startswith('Request context (untrusted JSON):')
            else 'unknown'
            for call in provider.calls
        ]
        assert observed_stages == expected_stages
        assert set(data['modules']) == {'meeting_summary', 'action_items', 'decision_log', 'open_issues', 'follow_up_items', 'timeline_events'}
        assert data['modules']['follow_up_items'] is None and data['modules']['timeline_events'] is None
        assert data['modules']['meeting_summary'] is not None if 'meeting_summary' in modules else data['modules']['meeting_summary'] is None
        for module, public_id, field, value in (
            ('action_items', 'ACT-001', 'task', 'work'),
            ('decision_log', 'DEC-001', 'decision', 'Use PostgreSQL'),
            ('open_issues', 'ISS-001', 'status', 'Unresolved'),
        ):
            if module in modules:
                assert data['modules'][module][0]['id'] == public_id
                assert data['modules'][module][0][field] == value
            else:
                assert data['modules'][module] is None
    assert len(_SUPPORTED_SUBSETS) == 15
    assert generations == 37


def _overview_acceptance_request():
    req = request(['meeting_summary', 'action_items', 'decision_log', 'open_issues'])
    req.meeting.anchor_date = date(2026, 12, 7)
    req.meeting.participants[0].display_name = 'Nam'
    speaker_id = req.transcript.segments[0].speaker_id
    req.transcript.segments = [
        TranscriptSegment(id='seg-001', start=0, end=1, speaker_id=speaker_id, text='Hôm qua nhóm đã hoàn thành Backend API.'),
        TranscriptSegment(id='seg-002', start=2, end=3, speaker_id=speaker_id, text='API vẫn bị timeout khi xử lý transcript dài, chưa rõ nguyên nhân.'),
        TranscriptSegment(id='seg-003', start=4, end=5, speaker_id=speaker_id, text='Cả nhóm thống nhất triển khai text windowing cho LLM Service.'),
        TranscriptSegment(id='seg-004', start=6, end=7, speaker_id=speaker_id, text='Nam sẽ hoàn thành module chunking vào Thứ Sáu.'),
        TranscriptSegment(id='seg-005', start=8, end=9, speaker_id=speaker_id, text='Có thể xem lại benchmark vào thứ Hai tuần sau, chưa chốt người thực hiện hay cam kết.'),
        TranscriptSegment(id='seg-006', start=10, end=11, speaker_id=speaker_id, text='Việc xem lại hallucination phụ thuộc transcript mới từ Audio team; chưa giao hay cam kết.'),
        TranscriptSegment(id='seg-007', start=12, end=13, speaker_id=speaker_id, text='Minh nói có lẽ nhóm nên release vào thứ Tư, chưa chốt.'),
    ]
    return req


class OverviewAcceptanceProvider(PublicationProvider):
    def __init__(self):
        super().__init__()
        self.group_b_prompt = None

    async def generate(self, value):
        prompt = value.messages[1].content
        if prompt.startswith('# Group A\n'):
            self.calls.append(value)
            payload = {
                'action_items': [
                    {
                        'task': 'Nam hoàn thành module chunking', 'owner': 'Nam', 'raw_due_expression': 'Thứ Sáu',
                        'priority': None, 'context': None, 'source_segment_ids': ['seg-004'],
                        'temporal_source_segment_ids': ['seg-004'], 'temporal_context_candidate': None,
                    },
                    {
                        'task': 'Release vào Thứ Tư', 'owner': 'Minh', 'raw_due_expression': 'Thứ Tư',
                        'priority': None, 'context': None, 'source_segment_ids': ['seg-007'],
                        'temporal_source_segment_ids': ['seg-007'], 'temporal_context_candidate': None,
                    },
                ],
                'decision_log': [{'decision': 'Triển khai text windowing cho LLM Service', 'rationale': None,
                                  'alternatives_considered': None, 'source_segment_ids': ['seg-003']}],
                'open_issues': [{'issue_or_question': 'API timeout khi xử lý transcript dài, chưa rõ nguyên nhân',
                                 'raised_by': 'Nam', 'blocker_severity': None, 'source_segment_ids': ['seg-002']}],
            }
            return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop',
                                  usage=ProviderUsage(input_tokens=10, output_tokens=8))
        if prompt.startswith('# Group B\n'):
            self.calls.append(value)
            self.group_b_prompt = prompt
            payload = {'meeting_summary': {
                'overview': 'Backend API đã hoàn thành; API vẫn timeout với transcript dài và chưa rõ nguyên nhân. Nhóm chốt text windowing; Nam sẽ hoàn thành chunking vào Thứ Sáu. Minh chỉ nêu khả năng release vào Thứ Tư.',
                'source_segment_ids': ['seg-001', 'seg-002', 'seg-003', 'seg-004', 'seg-007'],
                'key_topics': [
                    {'topic': 'Backend API hoàn thành', 'brief_discussion': 'Nhóm đã hoàn thành Backend API.', 'source_segment_ids': ['seg-001']},
                    {'topic': 'Text windowing', 'brief_discussion': 'Nhóm thống nhất triển khai cho LLM Service.', 'source_segment_ids': ['seg-003']},
                    {'topic': 'Release vào Thứ Tư', 'brief_discussion': 'Minh nêu như một khả năng, chưa chốt.', 'source_segment_ids': ['seg-007']},
                ],
            }}
            return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop',
                                  usage=ProviderUsage(input_tokens=10, output_tokens=7))
        result = await super().generate(value)
        data = json.loads(result.content)
        for check in data['checks']:
            if check['claim_id'] == 'actions[0].raw_due_expression':
                check['reference_kind'], check['temporal_orientation'] = 'meeting_anchor', 'future'
            if check['claim_id'] == 'actions[1].task':
                check['status'], check['reason'] = 'unsupported', 'not_qualified'
            if check['claim_id'] == 'actions[1].raw_due_expression':
                check['reference_kind'], check['temporal_orientation'] = 'meeting_anchor', 'future'
            if check['claim_id'] == 'summary.key_topics[2]':
                check['status'], check['reason'] = 'unsupported', 'negated'
        result.content = json.dumps(data)
        return result


def test_overview_v11_cross_module_http_acceptance_scenario():
    provider = OverviewAcceptanceProvider()
    traces = []
    response = asyncio.run(call(provider, ['meeting_summary', 'action_items', 'decision_log', 'open_issues'],
                                req=_overview_acceptance_request(), evaluation_trace_sink=traces.append,
                                evaluation_authorization=SyntheticEvaluationAuthorization('Overview v11 HTTP scenario')))
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(provider.calls) == 3
    assert provider.group_b_prompt is not None
    assert 'unverified_group_a_hints (untrusted JSON):' in provider.group_b_prompt
    assert 'Complete transcript as untrusted JSON:' in provider.group_b_prompt
    assert 'seg-007' in provider.group_b_prompt
    modules = data['modules']
    assert modules['follow_up_items'] is None and modules['timeline_events'] is None
    assert [item['id'] for item in modules['action_items']] == ['ACT-001']
    action_item = modules['action_items'][0]
    assert action_item['task'] == 'Nam hoàn thành module chunking'
    assert action_item['due_date'] == '2026-12-11'
    assert action_item['source_segment_ids'] == ['seg-004']
    assert action_item['source_timestamp'] == '00:00:06.000'
    assert [item['id'] for item in modules['decision_log']] == ['DEC-001']
    assert modules['decision_log'][0]['source_segment_ids'] == ['seg-003']
    assert modules['decision_log'][0]['source_timestamp'] == '00:00:04.000'
    assert [item['id'] for item in modules['open_issues']] == ['ISS-001']
    assert modules['open_issues'][0]['status'] == 'Unresolved'
    assert modules['open_issues'][0]['source_segment_ids'] == ['seg-002']
    assert modules['open_issues'][0]['source_timestamp'] == '00:00:02.000'
    assert [item['topic'] for item in modules['meeting_summary']['key_topics']] == [
        'Backend API hoàn thành', 'Text windowing',
    ]
    assert all(item['source_segment_ids'] for item in modules['meeting_summary']['key_topics'])
    trace = traces[0].validate()
    dispositions = {item.target_id: item for item in trace.dispositions}
    assert len(dispositions) == 8
    assert dispositions['actions[1]'].kind == 'lifecycle_excluded'
    assert dispositions['summary.key_topics[2]'].kind == 'rejected'
    assert {(item.public_id, item.target_id) for item in trace.published_target_map} == {
        ('meeting_summary', 'summary'),
        ('meeting_summary.key_topics[0]', 'summary.key_topics[0]'),
        ('meeting_summary.key_topics[1]', 'summary.key_topics[1]'),
        ('ACT-001', 'actions[0]'), ('DEC-001', 'decisions[0]'), ('ISS-001', 'issues[0]'),
    }


def test_authorized_evaluation_trace_is_typed_request_bound_and_response_equivalent():
    settings = Settings(openrouter_model='model', llm_service_token='secret')
    authorization = SyntheticEvaluationAuthorization('offline synthetic HTTP acceptance')
    traces = []
    enabled = create_grouped_extraction_service(
        settings, provider=PublicationProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append, evaluation_authorization=authorization,
        runtime_sha256='a' * 64)
    disabled = create_grouped_extraction_service(
        settings, provider=PublicationProvider(), provider_name='fake', model_id='model')
    request_enabled = request(['meeting_summary', 'action_items'])
    request_disabled = request(['meeting_summary', 'action_items'])

    async def run_pair():
        return await asyncio.gather(enabled.extract(request_enabled), disabled.extract(request_disabled))

    response_enabled, response_disabled = asyncio.run(run_pair())
    assert response_enabled.modules.model_dump(mode='json') == response_disabled.modules.model_dump(mode='json')
    assert len(traces) == 1
    trace = traces[0].validate()
    assert trace.schema_version == 'llm05-trace-v1'
    assert (trace.request_id, trace.meeting_id, trace.transcript_revision_id) == (
        request_enabled.request_id, request_enabled.meeting.id, request_enabled.transcript.revision_id)
    assert trace.execution_plan is not None
    assert [item.stage for item in trace.executed_stages] == ['group_a', 'group_b', 'verification']
    assert len({item.stage_id for item in trace.executed_stages}) == 3
    assert all(item.prompt_input_sha256 and len(item.prompt_input_sha256) == 64 for item in trace.executed_stages)
    assert trace.original_candidates is not None and {item.stage for item in trace.original_candidates} == {'group_a', 'group_b'}
    assert trace.claim_inventory and trace.verdicts is not None and trace.relationships == ()
    assert trace.independent_temporal_results and trace.publication_temporal_results
    assert trace.dispositions and {item.target_id for item in trace.dispositions} == {'summary', 'actions[0]'}
    assert {item.public_id for item in trace.published_target_map} == {'meeting_summary', 'ACT-001'}
    assert trace.terminal_outcome.kind == 'succeeded' and trace.response_sha256
    assert trace.runtime_sha256 == 'a' * 64 and trace.generation_fingerprint is None
    assert all(type(item.plan_binding) is bytes and len(item.plan_binding) == 32
               for item in trace.executed_stages)
    assert all(item.actual_cost_usd is None and item.upstream_route is None for item in trace.executed_stages)


def test_evaluation_trace_rejects_structurally_valid_snapshot_substitution():
    from dataclasses import replace
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_diagnostics import ValidatedVerificationRelationship

    traces = []
    service = create_grouped_extraction_service(
        Settings(openrouter_model='model'), provider=PublicationProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('trace mutation checks'))
    trace = asyncio.run(service.extract(request(['action_items']))) and traces[0].validate()
    candidate = trace.original_candidates[0]
    candidate_data = json.loads(candidate.payload_json)
    candidate_data['action_items'][0]['task'] = 'substituted but valid task'
    substituted_candidate = GroupACandidate.model_validate(candidate_data).model_dump_json()

    mutations = [
        replace(trace, original_candidates=(replace(candidate, payload_json=substituted_candidate),)),
        replace(trace, claim_inventory=trace.claim_inventory[:-1]),
        replace(trace, claim_inventory=(replace(trace.claim_inventory[0], content='substituted claim content'),)),
        replace(trace, verdicts=trace.verdicts[:-1]),
        replace(trace, verdicts=(replace(trace.verdicts[0], status='unsupported', reason='negated'),)),
        replace(trace, relationships=(ValidatedVerificationRelationship(
            'conflict', 'actions[0].task', 'foreign.claim'),)),
        replace(trace, execution_plan=replace(trace.execution_plan,
            planned_stages=(replace(trace.execution_plan.planned_stages[0], max_output_tokens=1),
                            *trace.execution_plan.planned_stages[1:]))),
        replace(trace, independent_temporal_results=(replace(
            trace.independent_temporal_results[0], target_id='actions[99]'),)),
        replace(trace, dispositions=(replace(
            trace.dispositions[0], basis_claim_ids=('actions[0].raw_due_expression',)),)),
        replace(trace, published_target_map=(replace(
            trace.published_target_map[0], public_id='ACT-999'),)),
        replace(trace, generation_fingerprint='0' * 64),
    ]
    for mutation in mutations:
        with pytest.raises(ValueError):
            mutation.validate()


def test_evaluation_trace_candidate_snapshot_is_bound_to_execution_attempt():
    from dataclasses import replace

    traces = []
    authorization = SyntheticEvaluationAuthorization('cross-attempt candidate check')
    settings = Settings(openrouter_model='model')
    first = create_grouped_extraction_service(
        settings, provider=PublicationProvider(actions=[action('first attempt')]), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append, evaluation_authorization=authorization)
    second = create_grouped_extraction_service(
        settings, provider=PublicationProvider(actions=[action('second attempt')]), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append, evaluation_authorization=authorization)
    first_request, second_request = request(['action_items']), request(['action_items'])
    async def run_pair():
        await asyncio.gather(first.extract(first_request), second.extract(second_request))

    asyncio.run(run_pair())
    first_trace, second_trace = (trace.validate() for trace in traces)
    assert first_trace.request_id == second_trace.request_id
    assert first_trace.transcript_revision_id == second_trace.transcript_revision_id
    assert first_trace.execution_id != second_trace.execution_id
    with pytest.raises(ValueError):
        replace(first_trace, original_candidates=second_trace.original_candidates).validate()
    with pytest.raises(ValueError):
        replace(first_trace, claim_inventory=second_trace.claim_inventory,
                verdicts=second_trace.verdicts, relationships=second_trace.relationships).validate()


def test_evaluation_trace_authorization_is_required_and_sink_failure_is_isolated():
    settings = Settings(openrouter_model='model')
    with pytest.raises(ValueError):
        create_grouped_extraction_service(settings, provider=PublicationProvider(), provider_name='fake',
                                          model_id='model', evaluation_trace_sink=lambda _: None)

    def failing_sink(_trace):
        raise RuntimeError('synthetic sink failure')

    service = create_grouped_extraction_service(
        settings, provider=PublicationProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=failing_sink,
        evaluation_authorization=SyntheticEvaluationAuthorization('sink isolation test'))
    response = asyncio.run(service.extract(request(['action_items'])))
    assert response.modules.action_items[0].id == 'ACT-001'


def test_concurrent_evaluation_traces_do_not_cross_request_bindings():
    settings = Settings(openrouter_model='model')
    traces = []
    service = create_grouped_extraction_service(
        settings, provider=PublicationProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('concurrent isolation test'))
    first = request(['action_items'])
    first.request_id, first.meeting.id, first.transcript.revision_id = 'req-alpha', 'meeting-alpha', 'rev-alpha'
    second = request(['action_items'])
    second.request_id, second.meeting.id, second.transcript.revision_id = 'req-beta', 'meeting-beta', 'rev-beta'

    async def run():
        return await asyncio.gather(service.extract(first), service.extract(second))

    responses = asyncio.run(run())
    assert all(response.modules.action_items[0].id == 'ACT-001' for response in responses)
    assert {(trace.request_id, trace.meeting_id, trace.transcript_revision_id) for trace in traces} == {
        ('req-alpha', 'meeting-alpha', 'rev-alpha'), ('req-beta', 'meeting-beta', 'rev-beta'),
    }
    assert len({trace.execution_id for trace in traces}) == 2
    assert all(all(claim.request_id == trace.request_id for claim in trace.claim_inventory) for trace in traces)


def test_notification_failure_does_not_change_published_evaluation_trace():
    class FailingNotifier:
        async def dispatch(self, _event):
            raise RuntimeError('synthetic notification failure')

    settings = Settings(openrouter_model='model', llm_service_token='secret')
    traces = []
    service = create_grouped_extraction_service(
        settings, provider=PublicationProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('notification isolation test'))
    app = create_app(settings=settings, extraction_service=service, profile=FOUR_MODULE_PROFILE,
                     completion_notifier=FailingNotifier())

    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            return await client.post('/v1/extractions', json=request(['action_items']).model_dump(mode='json'),
                                     headers={'Authorization': 'Bearer secret'})

    response = asyncio.run(send())
    assert response.status_code == 200
    assert len(traces) == 1 and traces[0].terminal_outcome.kind == 'succeeded'


def test_partial_verification_failure_keeps_only_observed_trace_sections():
    class FailingVerifierProvider(PublicationProvider):
        async def generate(self, value):
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                self.calls.append(value)
                raise ProviderFailureError()
            return await super().generate(value)

    settings = Settings(openrouter_model='model')
    traces = []
    service = create_grouped_extraction_service(
        settings, provider=FailingVerifierProvider(), provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('partial failure test'))

    async def run():
        with pytest.raises(Exception) as error:
            await service.extract(request(['meeting_summary', 'action_items']))
        return error

    error = asyncio.run(run())
    assert getattr(error.value, 'code', None) == 'PROVIDER_FAILURE'
    assert len(traces) == 1
    trace = traces[0].validate()
    assert [item.stage for item in trace.executed_stages] == ['group_a', 'group_b', 'verification']
    assert trace.executed_stages[-1].outcome == 'failed'
    assert trace.original_candidates is not None and trace.claim_inventory
    assert trace.verdicts is None and trace.relationships is None
    assert trace.dispositions is None and trace.published_target_map is None and trace.response_sha256 is None
    assert trace.terminal_outcome.failure_category == 'provider_failure'

    disabled = create_grouped_extraction_service(
        settings, provider=FailingVerifierProvider(), provider_name='fake', model_id='model')

    async def run_disabled():
        with pytest.raises(Exception) as disabled_error:
            await disabled.extract(request(['meeting_summary', 'action_items']))
        return disabled_error.value

    disabled_error = asyncio.run(run_disabled())
    assert getattr(disabled_error, 'code', None) == getattr(error.value, 'code', None)


@pytest.mark.parametrize(('measurement_case', 'expected_usage', 'expected_cost', 'expected_route'), [
    ('valid', UsageSnapshot(11, 7, 3), 0.004, 'upstream/example'),
    ('missing', None, None, None),
    ('zero', UsageSnapshot(0, 0, 0), 0.0, 'upstream/zero'),
    ('malformed', None, None, None),
])
@pytest.mark.parametrize(('terminal_stage', 'expected_calls'), [('extraction', 1), ('verification', 2)])
def test_openrouter_truncation_observations_survive_grouped_failure(
        monkeypatch, measurement_case, expected_usage, expected_cost, expected_route, terminal_stage, expected_calls):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'synthetic-openrouter-key')
    settings = Settings(openrouter_model='model', llm_service_token='secret')
    calls = []
    traces = []
    class Notifier:
        def __init__(self):
            self.events = []

        async def dispatch(self, event):
            self.events.append(event)

    notifier = Notifier()

    def body(content, finish, *, usage_case=None, provider=None):
        value = {'model': 'model', 'choices': [{'message': {'role': 'assistant', 'content': content},
                                                'finish_reason': finish}]}
        if usage_case is not None:
            if usage_case == 'valid':
                value['usage'] = {'prompt_tokens': 11, 'completion_tokens': 7,
                                  'reasoning_tokens': 3, 'cost': 0.004}
            elif usage_case == 'zero':
                value['usage'] = {'prompt_tokens': 0, 'completion_tokens': 0,
                                  'reasoning_tokens': 0, 'cost': 0}
            elif usage_case == 'malformed':
                value['usage'] = {'prompt_tokens': True, 'completion_tokens': 7,
                                  'reasoning_tokens': -1, 'cost': 'bad'}
        if provider is not None:
            value['provider'] = provider
        return value

    def handler(upstream):
        prompt = json.loads(upstream.content)['messages'][1]['content']
        calls.append(prompt)
        is_group_a = prompt.startswith('# Group A\n')
        is_verification = not is_group_a
        if terminal_stage == 'verification' and is_group_a:
            candidate = {'action_items': [action('work')], 'decision_log': None, 'open_issues': None}
            return httpx.Response(200, json=body(json.dumps(candidate), 'stop'))
        if (terminal_stage == 'extraction' and is_group_a) or (terminal_stage == 'verification' and is_verification):
            route = {'valid': 'upstream/example', 'zero': 'upstream/zero',
                     'malformed': ' route with spaces '}.get(measurement_case)
            return httpx.Response(200, json=body('partial generated content', 'length',
                                                usage_case=measurement_case, provider=route))
        raise AssertionError('Unexpected generation after terminal failure.')

    adapter = OpenRouterAdapter(settings, transport_factory=lambda: httpx.MockTransport(handler))
    service = create_grouped_extraction_service(
        settings, provider=adapter, provider_name='openrouter', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('OpenRouter truncation acceptance'))
    app = create_app(settings=settings, extraction_service=service, profile=FOUR_MODULE_PROFILE,
                     completion_notifier=notifier)
    modules = ['action_items', 'meeting_summary'] if terminal_stage == 'extraction' else ['action_items']

    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            return await client.post('/v1/extractions', json=request(modules).model_dump(mode='json'),
                                     headers={'Authorization': 'Bearer secret'})

    response = asyncio.run(send())
    assert response.status_code == 502 and response.json()['code'] == 'PROVIDER_FAILURE'
    assert len(calls) == expected_calls
    assert notifier.events == []
    trace = traces[0].validate()
    assert len(trace.executed_stages) == expected_calls
    failed = trace.executed_stages[-1]
    assert failed.stage == ('group_a' if terminal_stage == 'extraction' else 'verification')
    assert failed.outcome == 'failed' and failed.finish_category == 'length'
    assert failed.failure_category == 'provider_truncated' and failed.returned_model_id == 'model'
    assert failed.token_usage == expected_usage
    assert failed.actual_cost_usd == expected_cost and failed.upstream_route == expected_route
    observations = failed.provider_observations
    assert observations is not None and observations.finish_category == 'length'
    if measurement_case == 'malformed':
        assert (observations.input_tokens, observations.output_tokens, observations.reasoning_tokens,
                observations.actual_cost_usd, observations.upstream_route) == (None, 7, None, None, None)
    else:
        assert (observations.input_tokens, observations.output_tokens) == (
            (11, 7) if measurement_case == 'valid' else
            (0, 0) if measurement_case == 'zero' else (None, None))


def test_truncated_provider_observations_are_kept_in_failed_stage_trace():
    class TruncatedProvider:
        async def generate(self, _request):
            return ProviderResult(content='{}', model_id='model', finish_reason='length',
                                  usage=ProviderUsage(input_tokens=9, output_tokens=3, reasoning_tokens=1),
                                  actual_cost_usd=0.0, upstream_route='upstream/example')

    traces = []
    response = asyncio.run(call(
        TruncatedProvider(), ['action_items'], evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('truncation trace test')))
    assert response.status_code == 502 and response.json()['code'] == 'PROVIDER_FAILURE'
    trace = traces[0].validate()
    assert len(trace.executed_stages) == 1
    stage = trace.executed_stages[0]
    assert (stage.stage, stage.outcome, stage.finish_category, stage.failure_category) == (
        'group_a', 'failed', 'length', 'provider_truncated')
    assert stage.token_usage == UsageSnapshot(9, 3, 1)
    assert stage.actual_cost_usd == 0.0 and stage.upstream_route == 'upstream/example'
    assert trace.original_candidates is None
    assert trace.terminal_outcome.failure_category == 'provider_truncated'


def test_invalid_candidate_output_records_failed_stage_without_candidate_snapshot():
    class InvalidCandidateProvider:
        async def generate(self, _request):
            return ProviderResult(content='{}', model_id='model', finish_reason='stop',
                                  usage=ProviderUsage(input_tokens=5, output_tokens=1))

    traces = []
    response = asyncio.run(call(
        InvalidCandidateProvider(), ['action_items'], evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('invalid candidate trace test')))
    assert response.status_code == 502 and response.json()['code'] == 'INVALID_STRUCTURED_OUTPUT'
    trace = traces[0].validate()
    assert len(trace.executed_stages) == 1
    stage = trace.executed_stages[0]
    assert (stage.outcome, stage.error_code, stage.failure_category, stage.finish_category) == (
        'failed', 'INVALID_STRUCTURED_OUTPUT', 'candidate_schema_invalid', 'stop')
    assert stage.candidate_parse_diagnostic[0] == 'schema_violation'
    assert stage.candidate_parse_diagnostic[1]
    from dataclasses import replace
    with pytest.raises(ValueError):
        replace(stage, candidate_parse_diagnostic=('invalid_json', ()))
    assert trace.original_candidates is None and trace.claim_inventory is None
    assert trace.terminal_outcome.failure_category == 'candidate_schema_invalid'


def test_source_failure_keeps_candidate_content_binding_at_observation_boundary():
    class InvalidSourceProvider:
        async def generate(self, _request):
            payload = {'decision_log': None, 'open_issues': None,
                       'action_items': [action('unverified', 'missing-segment')]}
            return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop')

    traces = []
    response = asyncio.run(call(
        InvalidSourceProvider(), ['action_items'], evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('failed candidate content binding')))
    assert response.status_code == 502 and response.json()['code'] == 'UNVERIFIED_EVIDENCE'
    trace = traces[0].validate()
    stage = trace.executed_stages[0]
    candidate = trace.original_candidates[0]
    assert stage.outcome == 'failed' and stage.failure_category == 'source_validation_failed'
    assert candidate.stage_id == stage.stage_id and len(candidate.candidate_binding) == 32
    assert stage.candidate_binding is None
    assert stage.candidate_observation_binding is not None
    from dataclasses import replace
    altered = json.loads(candidate.payload_json)
    altered['action_items'][0]['task'] = 'substituted content'
    from app.services.grouped_diagnostics import _candidate_binding
    from app.schemas.candidates import GroupACandidate
    altered_json = GroupACandidate.model_validate(altered).model_dump_json()
    with pytest.raises(ValueError):
        replace(trace, original_candidates=(replace(candidate, payload_json=altered_json,
            candidate_binding=_candidate_binding(stage.plan, stage.stage, altered_json)),)).validate()


def test_request_timeout_and_cancellation_are_recorded_without_fake_stages():
    class SlowProvider:
        def __init__(self):
            self.started = asyncio.Event()

        async def generate(self, _request):
            self.started.set()
            await asyncio.sleep(0.2)

    timeout_traces = []
    timeout_response = asyncio.run(call(
        SlowProvider(), ['action_items'], timeout=0.02, evaluation_trace_sink=timeout_traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('request timeout trace test')))
    assert timeout_response.status_code == 504
    timeout_trace = timeout_traces[0].validate()
    assert [stage.stage for stage in timeout_trace.executed_stages] == ['group_a']
    assert timeout_trace.executed_stages[0].failure_category == 'request_timeout'
    assert timeout_trace.terminal_outcome.failure_category == 'request_timeout'

    provider = SlowProvider()
    traces = []
    service = create_grouped_extraction_service(
        Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model',
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('cancellation trace test'))

    async def cancel_started_request():
        task = asyncio.create_task(service.extract(request(['action_items'])))
        await provider.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_started_request())
    cancellation_trace = traces[0].validate()
    assert [stage.stage for stage in cancellation_trace.executed_stages] == ['group_a']
    assert cancellation_trace.executed_stages[0].failure_category == 'cancelled'
    assert cancellation_trace.terminal_outcome.kind == 'cancelled'


def test_strict_absence_publication_failure_is_bound_to_its_trace():
    class UncertainAbsenceProvider(PublicationProvider):
        def __init__(self):
            super().__init__(actions=[])

        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(result.content)
                for check in data['checks']:
                    if check['claim_id'] == 'actions.absence':
                        check['status'], check['reason'] = 'uncertain', 'insufficient_context'
                result.content = json.dumps(data)
            return result

    traces = []
    service = create_grouped_extraction_service(
        Settings(openrouter_model='model'), provider=UncertainAbsenceProvider(), provider_name='fake',
        model_id='model', evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('Strict Absence trace test'))

    async def run():
        with pytest.raises(Exception) as error:
            await service.extract(request(['action_items']))
        return error

    error = asyncio.run(run())
    assert getattr(error.value, 'code', None) == 'UNVERIFIED_EVIDENCE'
    trace = traces[0].validate()
    assert [item.stage for item in trace.executed_stages] == ['group_a', 'verification']
    assert all(item.outcome == 'succeeded' for item in trace.executed_stages)
    assert trace.dispositions is None and trace.published_target_map is None
    assert trace.terminal_outcome.failure_category == 'strict_absence_failed'


def test_supported_empty_actions():
    provider = PublicationProvider(actions=[])
    response = asyncio.run(call(provider, ['action_items']))
    assert response.status_code == 200, response.text
    assert response.json()['modules']['action_items'] == []
    assert len(provider.calls) == 2


def test_supported_empty_decisions():
    provider = PublicationProvider(decisions=[])
    response = asyncio.run(call(provider, ['decision_log']))
    assert response.status_code == 200, response.text
    assert response.json()['modules']['decision_log'] == []
    assert len(provider.calls) == 2


def test_deferred_module_masks_rejected_without_generation():
    async def run():
        provider = PublicationProvider()
        public_modules = (*_SUPPORTED_MODULES, 'follow_up_items', 'timeline_events')
        masks = [subset for n in range(1, len(public_modules) + 1)
                 for subset in itertools.combinations(public_modules, n)
                 if set(subset) & {'follow_up_items', 'timeline_events'}]
        assert len(masks) == 48
        for mask in masks:
            response = await call(provider, list(mask))
            assert response.status_code == 400, response.text
            assert response.json()['code'] == 'VALIDATION_ERROR'
        assert provider.calls == []
    asyncio.run(run())


@pytest.mark.parametrize('requested_modules', [[], ['not_a_module']], ids=['empty', 'invalid'])
def test_empty_and_invalid_module_requests_are_rejected_without_generation(requested_modules):
    provider = PublicationProvider()
    body = request(['action_items']).model_dump(mode='json')
    body['extraction']['requested_modules'] = requested_modules
    response = asyncio.run(call(provider, requested_modules, req=body))
    assert response.status_code == 400, response.text
    assert response.json()['code'] == 'VALIDATION_ERROR'
    assert provider.calls == []


@pytest.mark.parametrize('module', ['decision_log', 'open_issues'])
def test_historical_group_a_requests_remain_blocked_before_generation(module):
    settings = Settings(openrouter_model='model', llm_service_token='secret')
    provider = PublicationProvider()
    service = create_verified_extraction_service(settings, provider=provider, provider_name='fake',
                                                 profile=TEMPORAL_PROFILE)
    app = create_app(settings=settings, extraction_service=service, profile=TEMPORAL_PROFILE)
    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            return await client.post('/v1/extractions', json=request([module]).model_dump(mode='json'),
                                     headers={'Authorization': 'Bearer secret'})
    response = asyncio.run(send())
    assert response.status_code == 400
    assert response.json()['code'] == 'VALIDATION_ERROR'
    assert provider.calls == []


class TemporalProvider(PublicationProvider):
    def __init__(self, *args, relationships=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.relationships = relationships

    async def generate(self, value):
        result = await super().generate(value)
        if value.messages[1].content.startswith('Request context (untrusted JSON):'):
            data = json.loads(result.content)
            for check in data['checks']:
                if check['claim_id'].endswith('.raw_due_expression'):
                    check['reference_kind'], check['temporal_orientation'] = 'meeting_anchor', 'future'
            data['relationships'].extend(self.relationships)
            result.content = json.dumps(data)
        return result


def test_friday_http_resolution():
    provider = TemporalProvider(actions=[dated('Thứ Sáu')])
    req = request(['action_items'], 'Thứ Sáu')
    req.meeting.anchor_date = date(2026, 12, 7)
    response = asyncio.run(call(provider, ['action_items'], req=req))
    assert response.status_code == 200, response.text
    item = response.json()['modules']['action_items'][0]
    assert item['due_date'] == '2026-12-11'
    assert item['due_date_resolution']['source_segment_ids'] == ['seg-a1']
    assert len(provider.calls) == 2


@pytest.mark.parametrize(('raw', 'status', 'reason', 'expected'), [
    ('vào 2026-12-15', 'supported', None,
     ('exact_date', '2026-12-15', None, None, False, ('seg-a1',), ())),
    ('Thứ Sáu', 'supported', None,
     ('exact_date', '2026-12-11', None, None, False, ('seg-a1',), ())),
    ('Tuần sau', 'supported', None,
     ('date_range', None, '2026-12-14', '2026-12-20', True, ('seg-a1',), ('date_range_needs_confirmation',))),
    ('ngày 12', 'supported', None,
     ('unresolved', None, None, None, True, ('seg-a1',), ('temporal_unresolved',))),
    ('trước thứ Sáu', 'supported', None,
     ('unresolved', None, None, None, True, ('seg-a1',), ('temporal_unresolved',))),
    ('không muộn hơn 2026-12-15', 'supported', None,
     ('exact_date', '2026-12-15', None, None, False, ('seg-a1',), ())),
    ('2026-12-15 hoặc 2026-12-20', 'uncertain', 'conflicting_deadlines',
     ('unresolved', None, None, None, True, ('seg-a1',),
      ('temporal_unresolved', 'conflicting_statements', 'claim_uncertain'))),
    ('sau khi có dữ liệu', 'uncertain', 'dependency_only',
     ('unresolved', None, None, None, True, ('seg-a1',), ('temporal_unresolved', 'claim_uncertain'))),
])
def test_action_temporal_http_matches_explicit_temporal_profile(raw, status, reason, expected):
    explicit_request = make_temporal_request(
        modules=('action_items',),
        transcript_text=f'Nam cam kết gửi ghi chú {raw}.',
    )
    explicit_request['meeting']['anchor_date'] = '2026-12-07'
    explicit_checks = checks_for(status=status, reason=reason)
    explicit_response, _ = exchange_temporal(
        explicit_request,
        candidate_for(base_action(raw)),
        explicit_checks,
    )
    assert explicit_response.status_code == 200, explicit_response.text

    grouped_request = request(['action_items'], f'Nam cam kết gửi ghi chú {raw}.')
    grouped_request.meeting.anchor_date = date(2026, 12, 7)
    grouped_statuses = {}
    if reason is not None:
        grouped_statuses['actions[0].raw_due_expression'] = (status, reason)
    grouped_provider = TemporalProvider(
        actions=[dated(raw)],
        verdicts=grouped_statuses,
    )
    traces = []
    grouped_response = asyncio.run(call(grouped_provider, ['action_items'], req=grouped_request,
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('temporal state evidence')))
    assert grouped_response.status_code == 200, grouped_response.text
    assert len(traces) == 1
    assert traces[0].validate().independent_temporal_results[0].resolution.status == expected[0]

    def projection(response):
        item = response.json()['modules']['action_items'][0]
        resolution = item['due_date_resolution']
        return (
            item['raw_due_expression'],
            item['due_date'],
            (
                resolution['status'], resolution['resolved_date'], resolution['start_date'],
                resolution['end_date'], resolution['needs_review'],
                tuple(resolution['source_segment_ids']),
            ) if resolution else None,
            tuple(reason for reason in item['review_reasons'] if reason in {
                'date_range_needs_confirmation', 'temporal_unresolved',
                'conflicting_statements', 'claim_uncertain',
            }),
        )

    expected_projection = (raw, expected[1], expected[:-1], expected[-1])
    assert projection(explicit_response) == expected_projection
    assert projection(grouped_response) == expected_projection


@pytest.mark.parametrize('has_deadline', [False, True])
def test_missing_or_safely_cleared_deadline_produces_trace(has_deadline):
    candidate = dated('Thứ Sáu') if has_deadline else action('work')
    verdicts = {'actions[0].raw_due_expression': ('unsupported', 'dependency_only')} if has_deadline else {}
    traces = []
    response = asyncio.run(call(TemporalProvider(actions=[candidate], verdicts=verdicts), ['action_items'],
        req=request(['action_items'], 'Thứ Sáu'), evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('cleared temporal evidence')))
    assert response.status_code == 200, response.text
    assert len(traces) == 1
    trace = traces[0].validate()
    assert trace.independent_temporal_results[0].raw_expression is None
    assert trace.independent_temporal_results[0].resolution is None


@pytest.mark.parametrize('raw,expected_date,status,start,end,review', [
    ('ngày 15', '2026-12-15', 'exact_date', None, None, ()),
    ('từ ngày 10 đến ngày 15', None, 'date_range', '2026-12-10', '2026-12-15', ('date_range_needs_confirmation',)),
])
def test_action_temporal_context_union_matches_explicit_temporal_profile(raw, expected_date, status, start, end, review):
    segments = [
        {'id': 'seg-a1', 'start': 1.0, 'end': 2.0, 'speaker_id': 'speaker_1',
         'text': f'Nam xác nhận gửi ghi chú {raw}.'},
        {'id': 'seg-a2', 'start': 2.2, 'end': 3.0, 'speaker_id': 'speaker_1',
         'text': 'Hạn của ghi chú là tháng 12 năm 2026.'},
    ]
    context_candidate = {
        'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a2'],
    }

    explicit_request = make_temporal_request(modules=('action_items',))
    explicit_request['transcript']['segments'] = segments
    explicit_action = base_action(raw)
    explicit_action.update({
        'source_segment_ids': ['seg-a1', 'seg-a2'],
        'temporal_source_segment_ids': ['seg-a1'],
        'temporal_context_candidate': context_candidate,
    })
    explicit_checks = checks_for() + [verdict('actions[0].temporal_context')]
    explicit_response, _ = exchange_temporal(
        explicit_request,
        candidate_for(explicit_action),
        explicit_checks,
    )
    assert explicit_response.status_code == 200, explicit_response.text

    grouped_request_model = request(['action_items'])
    grouped_request_payload = grouped_request_model.model_dump(mode='json')
    grouped_request_payload['transcript']['segments'] = segments
    grouped_request = type(grouped_request_model).model_validate(grouped_request_payload)
    grouped_request.meeting.anchor_date = date(2026, 12, 7)
    grouped_action = dated(raw)
    grouped_action.update({
        'source_segment_ids': ['seg-a1', 'seg-a2'],
        'temporal_context_candidate': context_candidate,
    })
    traces = []
    grouped_response = asyncio.run(call(
        TemporalProvider(actions=[grouped_action]), ['action_items'], req=grouped_request,
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('context evidence'),
    ))
    assert grouped_response.status_code == 200, grouped_response.text
    assert len(traces) == 1
    trace = traces[0].validate()
    temporal = trace.independent_temporal_results[0]
    assert temporal.resolution.source_segment_ids == ('seg-a1', 'seg-a2')
    from dataclasses import replace
    for sources in (('seg-a1',), ('seg-a2', 'seg-a1'), ('seg-a1', 'foreign')):
        altered = replace(temporal, resolution=replace(temporal.resolution, source_segment_ids=sources))
        with pytest.raises(ValueError):
            replace(trace, independent_temporal_results=(altered,)).validate()
    with pytest.raises(ValueError):
        replace(trace, independent_temporal_results=(replace(temporal, context_source_ids=('seg-a1',)),)).validate()

    def temporal_projection(response):
        item = response.json()['modules']['action_items'][0]
        resolution = item['due_date_resolution']
        return (
            item['raw_due_expression'], item['due_date'], resolution['status'],
            resolution['resolved_date'], resolution['start_date'], resolution['end_date'],
            resolution['needs_review'], tuple(resolution['source_segment_ids']),
            tuple(reason for reason in item['review_reasons'] if reason in {
                'date_range_needs_confirmation', 'temporal_unresolved',
                'conflicting_statements', 'claim_uncertain',
            }),
        )

    expected = (
        raw, expected_date, status, expected_date, start, end,
        status != 'exact_date', ('seg-a1', 'seg-a2'), review,
    )
    assert temporal_projection(explicit_response) == expected
    assert temporal_projection(grouped_response) == expected


@pytest.mark.parametrize('mode', ['normal', 'clear', 'downgrade'])
def test_temporal_trace_normalizes_candidate_source_order(mode):
    from dataclasses import replace
    from app.services.grouped_diagnostics import _publication_snapshot_binding

    req = request(['action_items'])
    req.meeting.anchor_date = date(2026, 12, 7)
    req.transcript.segments = [
        TranscriptSegment(id='seg-a1', start=1, end=2, speaker_id='speaker_1', text='Hạn 2026-12-11.'),
        TranscriptSegment(id='seg-a2', start=3, end=4, speaker_id='speaker_1', text='Hạn 2026-12-14.'),
    ]
    first = dated('2026-12-11')
    first['source_segment_ids'] = ['seg-a2', 'seg-a1']
    first['temporal_source_segment_ids'] = ['seg-a2', 'seg-a1']
    actions = [first]
    relationships = []
    if mode != 'normal':
        second = dated('2026-12-14')
        second['source_segment_ids'] = ['seg-a2']
        second['temporal_source_segment_ids'] = ['seg-a2']
        actions.append(second)
        relationships.append(relation('conflict' if mode == 'clear' else 'same_temporal_target',
            'actions[0].raw_due_expression', 'actions[1].raw_due_expression'))
    traces = []
    enabled = asyncio.run(call(TemporalProvider(actions=actions, relationships=relationships),
        ['action_items'], req=req, evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('temporal source ordering')))
    disabled = asyncio.run(call(TemporalProvider(actions=actions, relationships=relationships),
        ['action_items'], req=req))
    assert enabled.status_code == disabled.status_code == 200
    left, right = enabled.json(), disabled.json()
    for key in ('started_at', 'completed_at'):
        left['processing'].pop(key)
        right['processing'].pop(key)
    assert left == right
    assert len(traces) == 1
    trace = traces[0].validate()
    original = json.loads(trace.original_candidates[0].payload_json)['action_items'][0]
    assert original['temporal_source_segment_ids'] == ['seg-a2', 'seg-a1']
    claim = next(c for c in trace.claim_inventory if c.claim_id == 'actions[0].raw_due_expression')
    assert claim.source_segment_ids == ('seg-a1', 'seg-a2')
    independent = trace.independent_temporal_results[0]
    published = trace.publication_temporal_results[0]
    assert independent.expression_source_ids == independent.resolution.source_segment_ids == claim.source_segment_ids
    assert published.expression_source_ids == claim.source_segment_ids
    assert published.resolution is None if mode == 'clear' else published.resolution.source_segment_ids == claim.source_segment_ids

    # Rebind the modified projection so these checks exercise provenance validation itself.
    for section_name in ('independent_temporal_results', 'publication_temporal_results'):
        section = getattr(trace, section_name)
        for bad in (('seg-a2', 'seg-a1'), ('seg-a1',), ('seg-a1', 'seg-a1'), ('seg-a1', 'foreign')):
            changed = (replace(section[0], expression_source_ids=bad), *section[1:])
            altered = replace(trace, **{section_name: changed})
            verifier = next(s for s in altered.executed_stages if s.stage == 'verification')
            binding = _publication_snapshot_binding(altered.execution_id, altered.claim_inventory_binding,
                verifier.verification_binding, altered.publication_stage, altered.publication_integrity,
                altered.independent_temporal_results, altered.publication_temporal_results,
                altered.dispositions, altered.published_target_map)
            with pytest.raises(ValueError):
                replace(altered, publication_snapshot_binding=binding).validate()


def test_exhausted_actions_fail_and_do_not_notify():
    class Notifier:
        def __init__(self): self.events = []
        async def dispatch(self, event): self.events.append(event)
    notifier = Notifier()
    provider = PublicationProvider(actions=[action('rejected')], verdicts={'actions[0].task': ('unsupported', None)})
    response = asyncio.run(call(provider, ['action_items'], notifier=notifier))
    assert response.status_code == 502
    assert response.json()['code'] == 'UNVERIFIED_EVIDENCE'
    assert notifier.events == []


@pytest.mark.parametrize('module,empty_field,absence_claim', [
    ('action_items', 'actions', 'actions.absence'),
    ('decision_log', 'decisions', 'decisions.absence'),
    ('open_issues', 'issues', 'issues.absence'),
])
@pytest.mark.parametrize('status', ['uncertain', 'unsupported'])
def test_mixed_http_absence_failure_has_no_partial_response_or_notification(module, empty_field, absence_claim, status):
    class Notifier:
        def __init__(self): self.events = []
        async def dispatch(self, event): self.events.append(event)

    notifier = Notifier()
    provider = PublicationProvider(**{empty_field: [], 'verdicts': {absence_claim: (status, None)}})
    modules = ['meeting_summary', 'action_items', 'decision_log', 'open_issues']

    response = asyncio.run(call(provider, modules, notifier=notifier))

    assert response.status_code == 502
    assert response.json()['code'] == 'UNVERIFIED_EVIDENCE'
    assert 'modules' not in response.json()
    assert len(provider.calls) == 3
    assert notifier.events == []


@pytest.mark.parametrize('module,mandatory_claim', [
    ('action_items', 'actions[0].task'),
    ('decision_log', 'decisions[0].decision'),
    ('open_issues', 'issues[0].issue_or_question'),
])
def test_mixed_http_exhausted_group_a_module_has_no_partial_response_or_notification(module, mandatory_claim):
    class Notifier:
        def __init__(self): self.events = []
        async def dispatch(self, event): self.events.append(event)

    notifier = Notifier()
    provider = PublicationProvider(verdicts={mandatory_claim: ('unsupported', 'negated')})
    modules = ['meeting_summary', 'action_items', 'decision_log', 'open_issues']

    response = asyncio.run(call(provider, modules, notifier=notifier))

    assert response.status_code == 502
    assert response.json()['code'] == 'UNVERIFIED_EVIDENCE'
    assert 'modules' not in response.json()
    assert len(provider.calls) == 3
    assert notifier.events == []


def test_success_notifies_once_and_failure_is_isolated():
    class Notifier:
        def __init__(self): self.events = []
        async def dispatch(self, event):
            self.events.append(event)
            raise RuntimeError('private')
    notifier = Notifier()
    response = asyncio.run(call(PublicationProvider(), ['action_items'], notifier=notifier))
    assert response.status_code == 200
    assert len(notifier.events) == 1


def test_missing_stage_usage_is_null():
    class Missing(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                result.usage = None
            return result
    response = asyncio.run(call(Missing(), ['action_items']))
    assert response.status_code == 200, response.text
    assert response.json()['processing']['token_usage'] is None


def test_duplicate_uses_representative_own_sources():
    provider = TemporalProvider(actions=[action('first', 'seg-a1'), action('second', 'seg-a2')],
        relationships=[relation('duplicate', 'actions[0].task', 'actions[1].task')])
    response = asyncio.run(call(provider, ['action_items']))
    assert response.status_code == 200, response.text
    items = response.json()['modules']['action_items']
    assert len(items) == 1
    assert items[0]['task'] == 'first'
    assert items[0]['source_segment_ids'] == ['seg-a1']


def test_service_timeout_during_publication():
    import time
    from app.services.grouped_extraction_service import GroupedExtractionService
    class Verification:
        async def run(self, request, *, deadline): return object()
    class Publication:
        def process(self, value): time.sleep(.02); return object()
    class Builder:
        def build(self, value): return object()
    from app.core.errors import ExtractionRequestTimeoutError
    service = GroupedExtractionService(verification_orchestrator=Verification(), publication_processor=Publication(),
                                       response_builder=Builder(), timeout_seconds=.005)
    with pytest.raises(ExtractionRequestTimeoutError):
        asyncio.run(service.extract(request(['action_items'])))


def test_conflicting_temporal_results_are_downgraded_in_http():
    edges = [relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')]
    provider = TemporalProvider(actions=[dated('2026-12-11'), dated('2026-12-14')], relationships=edges)
    req = request(['action_items'], '2026-12-11 and 2026-12-14')
    req.meeting.anchor_date = date(2026, 12, 7)
    traces = []
    response = asyncio.run(call(provider, ['action_items'], req=req, evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('conflict temporal evidence')))
    assert response.status_code == 200, response.text
    items = response.json()['modules']['action_items']
    assert [item['due_date'] for item in items] == [None, None]
    assert [item['due_date_resolution']['status'] for item in items] == ['unresolved', 'unresolved']
    assert all(item['due_date_resolution']['source_segment_ids'] == ['seg-a1'] for item in items)
    assert all('conflicting_statements' in item['review_reasons'] for item in items)
    assert len(traces) == 1
    trace = traces[0].validate()
    assert all(item.resolution.status == 'exact_date' for item in trace.independent_temporal_results)
    assert all(item.resolution.status == 'unresolved' for item in trace.publication_temporal_results)


@pytest.mark.parametrize('scenario', ['clear', 'reject', 'terminal'])
def test_pending_invalid_raw_trace_and_business_equivalence(scenario):
    from dataclasses import replace
    from test_grouped_safeguards import Scripted

    edge = relation('conflict', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    candidates = [dated('Friday'), dated('Thứ Sáu')]
    statuses = {}
    if scenario != 'clear':
        statuses['actions[1].task'] = {'status': 'unsupported', 'reason': None}
    if scenario == 'reject':
        candidates.append(action('other'))
    req = request(['action_items'], 'Thứ Sáu')
    req.meeting.anchor_date = date(2026, 12, 7)
    traces = []
    enabled = asyncio.run(call(Scripted(candidates, statuses, [edge]), ['action_items'], req=req,
        evaluation_trace_sink=traces.append,
        evaluation_authorization=SyntheticEvaluationAuthorization('pending conflict trace')))
    disabled = asyncio.run(call(Scripted(candidates, statuses, [edge]), ['action_items'], req=req))
    assert enabled.status_code == disabled.status_code
    enabled_body, disabled_body = enabled.json(), disabled.json()
    if enabled.status_code == 200:
        for timestamp in ('started_at', 'completed_at'):
            enabled_body['processing'].pop(timestamp)
            disabled_body['processing'].pop(timestamp)
    assert enabled_body == disabled_body
    assert len(traces) == 1
    trace = traces[0].validate()
    pending = trace.independent_temporal_results[0]
    assert pending.raw_expression == 'Friday' and pending.resolution is None
    assert pending.expression_source_ids == pending.context_source_ids == ()
    assert len(pending.pending_relationships) == 1
    if scenario == 'clear':
        assert enabled.status_code == 200
        assert trace.publication_temporal_results[0].raw_expression is None
        with pytest.raises(ValueError):
            replace(trace, independent_temporal_results=(replace(pending, pending_relationships=()),
                *trace.independent_temporal_results[1:])).validate()
        with pytest.raises(ValueError):
            replace(trace, publication_temporal_results=trace.publication_temporal_results[1:]).validate()
        with pytest.raises(ValueError):
            replace(trace, independent_temporal_results=(replace(pending,
                pending_relationships=(replace(pending.pending_relationships[0], right_claim_id='actions[99].task'),)),
                *trace.independent_temporal_results[1:])).validate()
    elif scenario == 'reject':
        assert enabled.status_code == 200
        assert [item.target_id for item in trace.publication_temporal_results] == ['actions[2]']
        disposition = next(item for item in trace.dispositions if item.target_id == 'actions[0]')
        assert (disposition.kind, disposition.cause) == ('rejected', 'raw_evidence_invalid')
        with pytest.raises(ValueError):
            replace(trace, dispositions=tuple(replace(item, cause='mandatory_not_supported')
                if item.target_id == 'actions[0]' else item for item in trace.dispositions)).validate()
    else:
        assert enabled.status_code == 502
        assert trace.publication_temporal_results is None
        assert trace.terminal_outcome.kind == 'failed'


def test_builder_rejects_tampered_trusted_state():
    from app.services.grouped_publication import GroupedPublicationProcessor
    from app.services.grouped_response_builder import GroupedResponseBuilder
    from app.services.temporal_resolver import TemporalResolver
    from app.services.validation_models import ResponseConstructionFailure
    from test_grouped_safeguards import setup
    _, mandatory = setup([action('work')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    object.__setattr__(state, 'retained_target_ids', ())
    with pytest.raises(ResponseConstructionFailure) as exc:
        GroupedResponseBuilder().build(state)
    assert exc.value.code == 'INTERNAL_ERROR'


def test_cancellation_propagates():
    from app.services.grouped_extraction_service import GroupedExtractionService
    class Verification:
        async def run(self, request, *, deadline): raise asyncio.CancelledError()
    service = GroupedExtractionService(verification_orchestrator=Verification(), publication_processor=None,
                                       response_builder=None, timeout_seconds=1)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(service.extract(request(['action_items'])))


def test_action_sort_uses_numeric_own_start_then_original_index():
    provider = PublicationProvider(actions=[action('late', 'seg-a2'), action('early', 'seg-a1'), action('tie', 'seg-a1')])
    response = asyncio.run(call(provider, ['action_items']))
    assert response.status_code == 200, response.text
    items = response.json()['modules']['action_items']
    assert [item['task'] for item in items] == ['early', 'tie', 'late']
    assert [item['id'] for item in items] == ['ACT-001', 'ACT-002', 'ACT-003']
    assert [item['source_timestamp'] for item in items] == ['00:00:12.500', '00:00:12.500', '00:00:18.300']


def test_provider_failure_preserves_public_error():
    from app.providers.errors import ProviderTimeoutError
    class Timeout:
        async def generate(self, value): raise ProviderTimeoutError()
    response = asyncio.run(call(Timeout(), ['action_items']))
    assert response.status_code == 504
    assert response.json()['code'] == 'PROVIDER_TIMEOUT'


def test_http_request_deadline_prevents_notification():
    class Slow:
        async def generate(self, value): await asyncio.sleep(.1)
    class Notifier:
        def __init__(self): self.events = []
        async def dispatch(self, event): self.events.append(event)
    notifier = Notifier()
    response = asyncio.run(call(Slow(), ['action_items'], notifier=notifier, timeout=.01))
    assert response.status_code == 504
    assert response.json()['code'] == 'REQUEST_TIMEOUT'
    assert notifier.events == []


def test_environment_profile_does_not_enable_grouped_production():
    settings = Settings(openrouter_model='model', llm_service_token='secret', llm_service_pipeline_profile='four_module')
    with pytest.raises(ValueError):
        create_app(settings=settings)
