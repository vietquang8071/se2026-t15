import asyncio
import json
from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.errors import ExtractionServiceError
from app.providers.models import ProviderResult, ProviderUsage
from app.schemas.request import ExtractionRequest
from app.services.factory import create_grouped_extraction_orchestrator
from app.services.grouped_execution_models import RequestStageDiagnostics

FIXTURE = Path(__file__).parents[1] / 'fixtures/requests/summary_actions_request.json'


def request(modules, text='transcript-one', revision=None):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = modules
    data['transcript']['segments'][0]['text'] = text
    if revision:
        data['transcript']['revision_id'] = revision
    return ExtractionRequest.model_validate(data)


def action(task, segment='seg-a1'):
    return {'task': task, 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None, 'source_segment_ids': [segment], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}


def provider_result(stage, label='work', usage=True):
    payload = ({'decision_log': None, 'open_issues': None, 'action_items': [action(label), action('invalid', 'missing')]}
               if stage == 'a' else {'follow_up_items': None, 'timeline_events': None, 'meeting_summary': {'overview': 'summary', 'source_segment_ids': ['seg-a1'], 'key_topics': []}})
    return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=0, output_tokens=2) if usage else None)


class ScriptedProvider:
    def __init__(self, values):
        self.values = iter(values)
        self.calls = []

    async def generate(self, value):
        self.calls.append(value)
        return next(self.values)


def factory(provider, **kwargs):
    settings = Settings(openrouter_model='model', openrouter_group_a_max_output_tokens=321, openrouter_group_b_max_output_tokens=654)
    return create_grouped_extraction_orchestrator(settings, provider=provider, provider_name='fake', model_id='model', **kwargs)


@pytest.mark.parametrize('modules,stages', [(['action_items'], ['a']), (['meeting_summary'], ['b']), (['action_items', 'meeting_summary'], ['a', 'b']), (['meeting_summary', 'action_items'], ['a', 'b'])])
def test_composed_execution(modules, stages):
    provider = ScriptedProvider([provider_result(s) for s in stages])
    req = request(modules)
    result = asyncio.run(factory(provider).run(req))
    assert len(provider.calls) == len(stages)
    assert [m.stage for m in result.stage_metadata] == ['group_' + s for s in stages]
    assert [m.requested_modules for m in result.stage_metadata] == [('action_items',) if s == 'a' else ('meeting_summary',) for s in stages]
    assert [c.max_output_tokens for c in provider.calls] == [321 if s == 'a' else 654 for s in stages]
    assert all('transcript-one' in c.messages[1].content for c in provider.calls)
    assert all(m.provider == 'fake' and m.requested_model_id == m.returned_model_id == 'model' and m.effective_settings.require_parameters is None for m in result.stage_metadata)
    assert (result.extraction_usage.input_tokens, result.extraction_usage.output_tokens) == (0, 2 * len(stages))
    if stages == ['a', 'b']:
        text = provider.calls[1].messages[1].content
        assert 'work' in text and 'invalid' not in text
        assert [c.claim_id for c in result.source_validated.claims] == ['summary.overview', 'actions[0].task']
        assert result.source_validated.dispositions[0].target_id == 'actions[1]'
    elif stages == ['b']:
        assert 'unverified_group_a_hints (untrusted JSON): null' in provider.calls[0].messages[1].content


def test_missing_usage_remains_null():
    result = asyncio.run(factory(ScriptedProvider([provider_result('a'), provider_result('b', usage=False)])).run(request(['action_items', 'meeting_summary'])))
    assert result.extraction_usage is None


def test_concurrent_attempts_have_independent_hints_and_records():
    class Concurrent:
        def __init__(self):
            self.arrived = 0
            self.both = asyncio.Event()
            self.calls = []
        async def generate(self, value):
            text = value.messages[1].content
            self.calls.append(text)
            label = 'alpha' if 'transcript-alpha' in text else 'beta'
            if 'Requested modules: ["action_items"]' in text:
                self.arrived += 1
                if self.arrived == 2:
                    self.both.set()
                await self.both.wait()
                return provider_result('a', label)
            assert label in text
            assert ('beta' if label == 'alpha' else 'alpha') not in text
            return provider_result('b')
    async def run():
        provider = Concurrent()
        engine = factory(provider)
        collectors = []
        def diagnostics(context):
            collector = RequestStageDiagnostics(context)
            collectors.append(collector)
            return collector
        results = await asyncio.gather(engine.run(request(['action_items', 'meeting_summary'], 'transcript-alpha', 'rev-a'), diagnostics_factory=diagnostics), engine.run(request(['action_items', 'meeting_summary'], 'transcript-beta', 'rev-b'), diagnostics_factory=diagnostics))
        assert len(provider.calls) == 4
        assert len(collectors) == 2
        assert all([r.stage for r in c.records] == ['group_a', 'group_b'] for c in collectors)
        assert results[0].stage_metadata[0].context.execution_id != results[1].stage_metadata[0].context.execution_id
        assert [result.extraction_usage.output_tokens for result in results] == [4, 4]
    asyncio.run(run())


def test_diagnostic_failure_does_not_become_provider_error(monkeypatch):
    def fail(self, metadata):
        raise ValueError('private')
    monkeypatch.setattr(RequestStageDiagnostics, 'record', fail)
    provider = ScriptedProvider([provider_result('a'), provider_result('b')])
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(factory(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=RequestStageDiagnostics))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 1


def test_diagnostic_record_failure_does_not_mask_external_cancellation(monkeypatch):
    def fail(self, metadata):
        raise ValueError('private')
    monkeypatch.setattr(RequestStageDiagnostics, 'record', fail)
    class Blocked:
        def __init__(self):
            self.started = asyncio.Event()
        async def generate(self, value):
            self.started.set()
            await asyncio.Event().wait()
    async def run():
        provider = Blocked()
        task = asyncio.create_task(factory(provider).run(request(['action_items']), diagnostics_factory=RequestStageDiagnostics))
        await provider.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(run())


def test_openrouter_mock_transport_payload_matches_effective_metadata():
    import httpx
    from app.providers.openrouter import OpenRouterAdapter
    payloads = []
    def respond(http_request):
        payloads.append(json.loads(http_request.content))
        content = provider_result('a').content
        return httpx.Response(200, json={'model': 'model', 'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': content}}], 'usage': {'prompt_tokens': 5, 'completion_tokens': 7}})
    settings = Settings(openrouter_model='model', openrouter_api_key='fake-key', openrouter_group_a_max_output_tokens=321)
    adapter = OpenRouterAdapter(settings, transport_factory=lambda: httpx.MockTransport(respond))
    engine = create_grouped_extraction_orchestrator(settings, provider=adapter, provider_name='openrouter')
    settings.openrouter_model = 'changed'
    result = asyncio.run(engine.run(request(['action_items'])))
    payload, = payloads
    metadata, = result.stage_metadata
    assert payload['model'] == metadata.requested_model_id == metadata.returned_model_id == 'model'
    assert payload['max_tokens'] == metadata.effective_settings.max_output_tokens == 321
    assert payload['temperature'] == metadata.effective_settings.temperature == 0
    assert payload['response_format'] == {'type': 'json_object'}
    assert payload['provider'] == {'require_parameters': True, 'allow_fallbacks': False}
    assert (result.extraction_usage.input_tokens, result.extraction_usage.output_tokens) == (5, 7)


def test_concurrent_failure_does_not_contaminate_success_or_later_attempt():
    class Mixed:
        async def generate(self, value):
            text = value.messages[1].content
            await asyncio.sleep(0)
            if 'fail-me' in text:
                return ProviderResult(content='{', model_id='model', finish_reason='stop')
            return provider_result('a')
    async def run():
        engine = factory(Mixed())
        collectors = []
        def diagnostics(context):
            item = RequestStageDiagnostics(context)
            collectors.append(item)
            return item
        outcomes = await asyncio.gather(engine.run(request(['action_items'], 'fail-me'), diagnostics_factory=diagnostics), engine.run(request(['action_items'], 'good-one'), diagnostics_factory=diagnostics), return_exceptions=True)
        assert isinstance(outcomes[0], ExtractionServiceError)
        assert outcomes[0].code == 'INVALID_STRUCTURED_OUTPUT'
        assert outcomes[1].stage_metadata[0].outcome == 'succeeded'
        assert [c.records[0].outcome for c in collectors] == ['failed', 'succeeded']
        again = await engine.run(request(['action_items'], 'good-again'), diagnostics_factory=diagnostics)
        assert again.stage_metadata[0].outcome == 'succeeded'
        assert len(collectors) == 3 and all(len(c.records) == 1 for c in collectors)
    asyncio.run(run())


def test_diagnostic_creation_failure_is_zero_call():
    provider = ScriptedProvider([provider_result('a')])
    def fail(context):
        raise RuntimeError('sensitive')
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(factory(provider).run(request(['action_items']), diagnostics_factory=fail))
    assert error.value.code == 'INTERNAL_ERROR' and provider.calls == []
    assert 'sensitive' not in str(error.value)


def test_factory_rejects_foreign_attempt_diagnostics():
    from app.services.grouped_planning import GroupedExtractionPlan
    from app.services.grouped_execution_models import RequestExecutionContext
    plan = GroupedExtractionPlan.prepare(request(['action_items']))
    foreign = RequestStageDiagnostics(RequestExecutionContext(plan))
    provider = ScriptedProvider([provider_result('a')])
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(factory(provider).run(request(['action_items']), diagnostics_factory=lambda _: foreign))
    assert error.value.code == 'INTERNAL_ERROR' and provider.calls == []


def test_concurrent_request_deadlines_are_independent():
    from app.core.errors import ExtractionRequestTimeoutError
    class Provider:
        def __init__(self):
            self.blocked = asyncio.Event()
            self.finished = asyncio.Event()
        async def generate(self, value):
            if 'slow-request' not in value.messages[1].content:
                return provider_result('a')
            self.blocked.set()
            try:
                await asyncio.Event().wait()
            finally:
                self.finished.set()
    async def run():
        provider = Provider()
        engine = factory(provider)
        contexts = []
        def sink(context):
            result = RequestStageDiagnostics(context)
            contexts.append(result)
            return result
        slow = asyncio.create_task(engine.run(request(['action_items'], 'slow-request'), deadline=asyncio.get_running_loop().time() + 0.1, diagnostics_factory=sink))
        await provider.blocked.wait()
        fast = await engine.run(request(['action_items'], 'fast-request'), diagnostics_factory=sink)
        with pytest.raises(ExtractionRequestTimeoutError):
            await slow
        assert provider.finished.is_set()
        assert fast.stage_metadata[0].outcome == 'succeeded'
        assert contexts[0].records[0].failure_category == 'request_timeout'
        assert contexts[1].records[0].outcome == 'succeeded'
    asyncio.run(run())


def test_openrouter_length_truncation_records_observed_finish_without_guessing_usage():
    import httpx
    from app.providers.errors import ProviderTruncatedResponseError
    from app.providers.openrouter import OpenRouterAdapter
    calls = []
    def respond(http_request):
        calls.append(http_request)
        return httpx.Response(200, json={'model': 'model', 'choices': [{'finish_reason': 'length', 'message': {'role': 'assistant', 'content': '{}'}}], 'usage': {'prompt_tokens': 5, 'completion_tokens': 7}})
    settings = Settings(openrouter_model='model', openrouter_api_key='fake-key')
    adapter = OpenRouterAdapter(settings, transport_factory=lambda: httpx.MockTransport(respond))
    engine = create_grouped_extraction_orchestrator(settings, provider=adapter, provider_name='openrouter')
    collectors = []
    def diagnostics(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    with pytest.raises(ProviderTruncatedResponseError) as error:
        asyncio.run(engine.run(request(['action_items', 'meeting_summary']), diagnostics_factory=diagnostics))
    assert error.value.code == 'PROVIDER_FAILURE'
    assert len(calls) == 1
    record, = collectors[0].records
    assert (record.outcome, record.finish_category, record.failure_category, record.error_code) == ('failed', 'length', 'provider_truncated', 'PROVIDER_FAILURE')
    assert record.returned_model_id is None and record.token_usage is None


def test_group_b_model_mismatch_keeps_a_success_and_b_failure():
    from app.providers.errors import ProviderConfigurationError
    second = provider_result('b')
    second.model_id = 'different-model'
    provider = ScriptedProvider([provider_result('a'), second])
    collectors = []
    def diagnostics(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    with pytest.raises(ProviderConfigurationError):
        asyncio.run(factory(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=diagnostics))
    assert len(provider.calls) == 2
    first, failed = collectors[0].records
    assert (first.stage, first.outcome) == ('group_a', 'succeeded')
    assert (failed.stage, failed.outcome, failed.error_code, failed.returned_model_id) == (
        'group_b', 'failed', 'PROVIDER_CONFIGURATION_ERROR', 'different-model')
    assert (failed.token_usage.input_tokens, failed.token_usage.output_tokens) == (0, 2)


def test_summary_only_topics_and_unrequested_actions_are_distinct():
    item = provider_result('b')
    item.content = json.dumps({'follow_up_items': None, 'timeline_events': None,
        'meeting_summary': {'overview': 'overview', 'source_segment_ids': ['seg-a1'], 'key_topics': [
            {'topic': 'topic', 'brief_discussion': 'discussion', 'source_segment_ids': ['seg-a2']}]}})
    provider = ScriptedProvider([item])
    result = asyncio.run(factory(provider).run(request(['meeting_summary'])))
    assert len(provider.calls) == 1
    assert [item.claim_id for item in result.source_validated.claims] == ['summary.overview', 'summary.key_topics[0]']
    assert result.source_validated.original_candidate.action_items is None
    assert result.source_validated.source_valid_candidate.action_items is None
    assert result.source_validated.group_a is None
    assert 'unverified_group_a_hints (untrusted JSON): null' in provider.calls[0].messages[1].content
