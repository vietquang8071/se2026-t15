import asyncio
import json
from datetime import date

import httpx
import pytest

from app.application import create_app
from app.core.config import Settings
from app.services.factory import create_grouped_extraction_service, create_verified_extraction_service
from app.services.pipeline_profile import FOUR_MODULE_PROFILE, TEMPORAL_PROFILE
from test_grouped_execution import action, request
from test_grouped_publication import PublicationProvider
from test_grouped_safeguards import dated
from test_grouped_conflicts import relation
from test_temporal_runtime_b4 import base_action, candidate_for, checks_for, exchange as exchange_temporal, verdict
from test_verified_extraction_service import make_request as make_temporal_request


async def call(provider, modules, *, notifier=None, req=None, timeout=180):
    settings = Settings(openrouter_model='model', llm_service_token='secret', llm_service_request_timeout_seconds=timeout)
    service = create_grouped_extraction_service(settings, provider=provider, provider_name='fake', model_id='model')
    app = create_app(settings=settings, extraction_service=service, profile=FOUR_MODULE_PROFILE,
                     completion_notifier=notifier)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        return await client.post('/v1/extractions', json=(req or request(modules)).model_dump(mode='json'),
                                 headers={'Authorization': 'Bearer secret'})


@pytest.mark.parametrize('modules,count', [
    (['meeting_summary'], 2), (['action_items'], 2), (['decision_log'], 2), (['open_issues'], 2),
    (['action_items', 'decision_log'], 2), (['decision_log', 'open_issues'], 2),
    (['action_items', 'open_issues'], 2),
    (['meeting_summary', 'action_items'], 3), (['meeting_summary', 'decision_log'], 3),
    (['meeting_summary', 'open_issues'], 3),
    (['meeting_summary', 'action_items', 'decision_log'], 3),
    (['action_items', 'decision_log', 'open_issues'], 2),
    (['meeting_summary', 'action_items', 'decision_log', 'open_issues'], 3),
])
def test_real_http_composition(modules, count):
    provider = PublicationProvider()
    response = asyncio.run(call(provider, modules))
    assert response.status_code == 200, response.text
    data = response.json()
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
    if 'meeting_summary' not in modules:
        assert 'group_b' not in observed_stages
    assert set(data['modules']) == {'meeting_summary', 'action_items', 'decision_log', 'open_issues', 'follow_up_items', 'timeline_events'}
    assert data['modules']['meeting_summary'] is not None if 'meeting_summary' in modules else data['modules']['meeting_summary'] is None
    if 'action_items' in modules:
        assert data['modules']['action_items'][0]['id'] == 'ACT-001'
        assert data['modules']['action_items'][0]['task'] == 'work'
    else:
        assert data['modules']['action_items'] is None
    if 'decision_log' in modules:
        assert data['modules']['decision_log'][0]['id'] == 'DEC-001'
        assert data['modules']['decision_log'][0]['decision'] == 'Use PostgreSQL'
    else:
        assert data['modules']['decision_log'] is None
    if 'open_issues' in modules:
        assert data['modules']['open_issues'][0]['id'] == 'ISS-001'
        assert data['modules']['open_issues'][0]['status'] == 'Unresolved'
    else:
        assert data['modules']['open_issues'] is None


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
        for mask in (['follow_up_items'], ['timeline_events'],
                     ['open_issues', 'follow_up_items'],
                     ['meeting_summary', 'action_items', 'decision_log', 'timeline_events']):
            response = await call(provider, list(mask))
            assert response.status_code == 400, response.text
        assert provider.calls == []
    asyncio.run(run())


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
    grouped_response = asyncio.run(call(grouped_provider, ['action_items'], req=grouped_request))
    assert grouped_response.status_code == 200, grouped_response.text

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


def test_action_temporal_context_union_matches_explicit_temporal_profile():
    raw = 'ngày 15'
    segments = [
        {'id': 'seg-a1', 'start': 1.0, 'end': 2.0, 'speaker_id': 'speaker_1',
         'text': 'Nam xác nhận gửi ghi chú ngày 15.'},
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
    grouped_response = asyncio.run(call(
        TemporalProvider(actions=[grouped_action]), ['action_items'], req=grouped_request,
    ))
    assert grouped_response.status_code == 200, grouped_response.text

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
        raw, '2026-12-15', 'exact_date', '2026-12-15', None, None,
        False, ('seg-a1', 'seg-a2'), (),
    )
    assert temporal_projection(explicit_response) == expected
    assert temporal_projection(grouped_response) == expected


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
    response = asyncio.run(call(provider, ['action_items'], req=req))
    assert response.status_code == 200, response.text
    items = response.json()['modules']['action_items']
    assert [item['due_date'] for item in items] == [None, None]
    assert [item['due_date_resolution']['status'] for item in items] == ['unresolved', 'unresolved']
    assert all(item['due_date_resolution']['source_segment_ids'] == ['seg-a1'] for item in items)
    assert all('conflicting_statements' in item['review_reasons'] for item in items)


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
