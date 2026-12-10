import asyncio
import json

import pytest
from app.core.config import Settings
from app.providers.models import ProviderResult, ProviderUsage
from app.services.factory import create_grouped_verification_orchestrator
from app.services.grouped_execution_models import RequestStageDiagnostics
from test_grouped_execution import request, provider_result


class Provider:
    def __init__(self):
        self.calls = []
    async def generate(self, value):
        text = value.messages[1].content
        self.calls.append(value)
        if text.startswith('Request context (untrusted JSON):'):
            line = next(line for line in text.splitlines() if line.startswith('Claims (untrusted JSON): '))
            claims = json.loads(line.split(': ', 1)[1])
            checks = [{'claim_id': c['claim_id'], 'status': 'supported', 'reason': None,
                       'reference_kind': 'unknown' if c['claim_type'] == 'raw_due_expression' else None,
                       'temporal_orientation': 'unknown' if c['claim_type'] == 'raw_due_expression' else None} for c in claims]
            return ProviderResult(content=json.dumps({'checks': checks, 'relationships': []}), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=10, output_tokens=3))
        return provider_result('a' if 'Requested modules: ["action_items"]' in text else 'b')


@pytest.mark.parametrize('modules,stages', [(['action_items'], ['group_a','verification']), (['meeting_summary'], ['group_b','verification']), (['meeting_summary','action_items'], ['group_a','group_b','verification'])])
def test_complete_pipeline_executes_one_shared_verifier(modules, stages):
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    state = asyncio.run(coordinator.run(request(modules), diagnostics_factory=diagnostic))
    assert len(provider.calls) == len(stages)
    assert [m.stage for m in state.stage_metadata] == stages
    assert collectors[0].records == state.stage_metadata
    assert len({m.context.execution_id for m in state.stage_metadata}) == 1
    assert state.verification_metadata.effective_settings.max_output_tokens == 12288
    assert state.token_usage.input_tokens == 10
    assert state.token_usage.output_tokens == 2 * (len(stages)-1) + 3
    assert all(v.status == 'supported' for v in state.validated_output.verdicts)
    expected = (['summary.overview'] if 'meeting_summary' in modules else []) + (['actions[0].task'] if 'action_items' in modules else [])
    assert [v.claim.claim_id for v in state.verdicts] == expected
    assert [m.requested_modules for m in state.stage_metadata][-1] == tuple(m for m in ('meeting_summary', 'action_items') if m in modules)


def test_missing_verifier_resources_fail_before_any_generation(tmp_path):
    from app.core.errors import ExtractionServiceError
    from app.prompts.registry import PromptRegistry
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model', registry=PromptRegistry(template_root=tmp_path))
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR' and provider.calls == []


def test_verifier_invalid_json_preserves_extraction_diagnostics():
    from app.services.validation_models import EvidenceVerificationFailure
    class Bad(Provider):
        async def generate(self, value):
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                self.calls.append(value)
                return ProviderResult(content='{', model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=10, output_tokens=3))
            return await super().generate(value)
    provider = Bad()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        result = RequestStageDiagnostics(context)
        collectors.append(result)
        return result
    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT' and len(provider.calls) == 2
    assert [(m.stage, m.outcome, m.failure_category) for m in collectors[0].records] == [('group_a','succeeded',None), ('verification','failed','verdict_schema_invalid')]
    assert collectors[0].records[-1].token_usage.input_tokens == 10


@pytest.mark.parametrize('timeout_kind', ['provider', 'request', 'cancelled'])
def test_verification_timeout_and_cancellation_keep_partial_records(timeout_kind):
    from app.core.errors import ExtractionRequestTimeoutError
    from app.providers.errors import ProviderTimeoutError
    class Blocking(Provider):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
            self.finished = asyncio.Event()
        async def generate(self, value):
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                self.calls.append(value)
                self.started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    self.finished.set()
            return await super().generate(value)
    async def run():
        provider = Blocking()
        settings = Settings(openrouter_model='model', llm_service_provider_timeout_seconds=0.06 if timeout_kind == 'provider' else 2, llm_service_request_timeout_seconds=0.2 if timeout_kind == 'request' else 3)
        coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='fake', model_id='model')
        collectors = []
        def diagnostic(context):
            item = RequestStageDiagnostics(context)
            collectors.append(item)
            return item
        task = asyncio.create_task(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
        await provider.started.wait()
        if timeout_kind == 'cancelled':
            task.cancel()
        with pytest.raises({'provider': ProviderTimeoutError, 'request': ExtractionRequestTimeoutError, 'cancelled': asyncio.CancelledError}[timeout_kind]):
            await task
        assert provider.finished.is_set() and len(provider.calls) == 2
        assert [m.stage for m in collectors[0].records] == ['group_a', 'verification']
        assert collectors[0].records[-1].failure_category == {'provider': 'provider_timeout', 'request': 'request_timeout', 'cancelled': 'cancelled'}[timeout_kind]
    asyncio.run(run())


def test_valid_unsupported_verdict_is_successful_and_no_publication_gate():
    class Unsupported(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(response.content)
                data['checks'][0]['status'] = 'unsupported'
                response.content = json.dumps(data)
            return response
    provider = Unsupported()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['meeting_summary'])))
    assert state.validated_output.verdicts[0].status == 'unsupported'
    assert state.verification_metadata.outcome == 'succeeded'
    assert len(provider.calls) == 2


@pytest.mark.parametrize('missing', ['extraction', 'verifier'])
def test_missing_usage_is_unknown_across_all_stages(missing):
    class Missing(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            is_verifier = value.messages[1].content.startswith('Request context (untrusted JSON):')
            if (missing == 'verifier') == is_verifier:
                response.usage = None
            return response
    provider = Missing()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    assert state.token_usage is None
    assert (state.extraction.extraction_usage is None) == (missing == 'extraction')


def test_validated_verdict_replacement_rejected():
    from dataclasses import replace
    from app.schemas.verification import EvidenceVerificationOutputV15
    from app.services.grouped_verification_models import validate_v15_output
    from app.services.validation_models import EvidenceVerificationFailure
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    checks = [{'claim_id': v.claim.claim_id, 'status': 'unsupported', 'reason': None, 'reference_kind': None, 'temporal_orientation': None} for v in state.validated_output.verdicts]
    different = validate_v15_output(state.extraction, EvidenceVerificationOutputV15.model_validate({'checks': checks, 'relationships': []}))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, validated_output=different)
    assert error.value.code == 'INTERNAL_ERROR'


def test_trusted_extraction_mutation_during_verification_is_internal_and_recorded():
    from app.core.errors import ExtractionServiceError
    from app.prompts.grouped_evidence_renderer import GroupedEvidenceRenderer
    class CaptureRenderer(GroupedEvidenceRenderer):
        def render(self, extraction, bundle):
            self.extraction = extraction
            return super().render(extraction, bundle)
    class Mutating(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                object.__setattr__(renderer.extraction.source_validated.group_a, 'action_indexes', ())
            return response
    settings = Settings(openrouter_model='model')
    renderer = CaptureRenderer(settings)
    provider = Mutating()
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='fake', model_id='model')
    coordinator._verifier._renderer = renderer
    collectors = []
    def diagnostic(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 2
    assert [record.stage for record in collectors[0].records] == ['group_a', 'verification']
    assert collectors[0].records[-1].failure_category == 'internal_invariant'


@pytest.mark.parametrize('original,replacement', [('supported', 'unsupported'), ('unsupported', 'supported')])
def test_validator_cannot_replace_parsed_verdict(monkeypatch, original, replacement):
    from app.core.errors import ExtractionServiceError
    import app.services.grouped_evidence as module
    actual = module.validate_v15_output
    def substitute(extraction, output):
        output.checks[0].status = replacement
        return actual(extraction, output)
    monkeypatch.setattr(module, 'validate_v15_output', substitute)
    class VerdictProvider(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(response.content)
                data['checks'][0]['status'] = original
                response.content = json.dumps(data)
            return response
    provider = VerdictProvider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        item = RequestStageDiagnostics(context)
        collectors.append(item)
        return item
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR' and len(provider.calls) == 2
    assert collectors[0].records[-1].failure_category == 'internal_invariant'


def test_validator_cannot_mutate_extraction_usage(monkeypatch):
    from app.core.errors import ExtractionServiceError
    import app.services.grouped_evidence as module
    actual = module.validate_v15_output

    def mutate(extraction, output):
        object.__setattr__(extraction.stage_metadata[0].token_usage, 'input_tokens', 777)
        return actual(extraction, output)

    monkeypatch.setattr(module, 'validate_v15_output', mutate)
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 2


def test_validator_cannot_remove_returned_relationship(monkeypatch):
    from app.core.errors import ExtractionServiceError
    from test_grouped_execution import action
    import app.services.grouped_evidence as module

    class PairProvider(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(response.content)
                data['relationships'] = [{'kind': 'duplicate', 'left_claim_id': 'actions[0].task', 'right_claim_id': 'actions[1].task'}]
                response.content = json.dumps(data)
            else:
                response.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': [action('first'), action('second')]})
            return response

    actual = module.validate_v15_output
    def remove(extraction, output):
        output.relationships.clear()
        return actual(extraction, output)
    monkeypatch.setattr(module, 'validate_v15_output', remove)
    provider = PairProvider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 2
    assert [(m.stage, m.outcome, m.failure_category) for m in collectors[0].records] == [
        ('group_a', 'succeeded', None), ('verification', 'failed', 'internal_invariant')]


def test_provider_cannot_mutate_rendered_verification_request():
    from app.core.errors import ExtractionServiceError
    class Mutating(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                value.messages[1].content += 'private sentinel'
            return response
    provider = Mutating()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'INTERNAL_ERROR' and len(provider.calls) == 2
    assert 'private sentinel' not in str(error.value)


def test_diagnostic_record_failure_does_not_swallow_cancellation(monkeypatch):
    original = RequestStageDiagnostics.record
    def record(self, item):
        if item.stage == 'verification':
            raise ValueError('private sentinel')
        return original(self, item)
    monkeypatch.setattr(RequestStageDiagnostics, 'record', record)
    class Blocking(Provider):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
        async def generate(self, value):
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                self.started.set()
                await asyncio.Event().wait()
            return await super().generate(value)
    async def run():
        provider = Blocking()
        coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
        task = asyncio.create_task(coordinator.run(request(['action_items'])))
        await provider.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(run())


@pytest.mark.parametrize('mode,expected_category,expected_code', [
    ('duplicate_json', 'verdict_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'),
    ('missing_verdict', 'verdict_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'),
    ('invalid_reason', 'verdict_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'),
    ('invalid_relationship', 'verdict_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'),
    ('model_mismatch', 'configuration', 'PROVIDER_CONFIGURATION_ERROR'),
    ('truncated', 'provider_truncated', 'PROVIDER_FAILURE'),
    ('rate_limit', 'provider_rate_limit', 'PROVIDER_RATE_LIMIT'),
])
def test_verifier_failure_categories_are_terminal(mode, expected_category, expected_code):
    from app.providers.errors import ProviderRateLimitError
    class Fault(Provider):
        async def generate(self, value):
            if not value.messages[1].content.startswith('Request context (untrusted JSON):'):
                return await super().generate(value)
            if mode == 'rate_limit':
                self.calls.append(value)
                raise ProviderRateLimitError(retry_after_seconds=3)
            response = await super().generate(value)
            if mode == 'model_mismatch':
                response.model_id = 'other'
            elif mode == 'truncated':
                response.finish_reason = 'length'
            elif mode == 'duplicate_json':
                response.content = '{"checks": [], "checks": [], "relationships": []}'
            else:
                data = json.loads(response.content)
                if mode == 'missing_verdict':
                    data['checks'] = []
                elif mode == 'invalid_reason':
                    data['checks'][0]['reason'] = 'completed'
                else:
                    data['relationships'] = [{'kind':'conflict', 'left_claim_id':data['checks'][0]['claim_id'], 'right_claim_id':'unknown'}]
                response.content = json.dumps(data)
            return response
    provider = Fault()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        item = RequestStageDiagnostics(context)
        collectors.append(item)
        return item
    with pytest.raises(Exception) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == expected_code
    assert len(provider.calls) == 2
    assert collectors[0].records[-1].failure_category == expected_category
    if mode == 'rate_limit':
        assert error.value.retry_after_seconds == 3


def test_concurrent_complete_executions_are_isolated():
    class Concurrent(Provider):
        def __init__(self):
            super().__init__()
            self.arrivals = 0
            self.ready = asyncio.Event()
        async def generate(self, value):
            text = value.messages[1].content
            if not text.startswith('Request context (untrusted JSON):'):
                self.arrivals += 1
                if self.arrivals == 2:
                    self.ready.set()
                await self.ready.wait()
            response = await super().generate(value)
            if text.startswith('Request context (untrusted JSON):') and 'private-alpha' in text:
                data = json.loads(response.content)
                data['checks'][0]['status'] = 'unsupported'
                response.content = json.dumps(data)
            return response
    async def run():
        provider = Concurrent()
        coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
        collectors = []
        def diagnostic(context):
            item = RequestStageDiagnostics(context)
            collectors.append(item)
            return item
        a, b = await asyncio.gather(coordinator.run(request(['action_items'], text='private-alpha', revision='rev-a'), diagnostics_factory=diagnostic), coordinator.run(request(['action_items'], text='private-beta', revision='rev-b'), diagnostics_factory=diagnostic))
        assert a.verdicts[0].status == 'unsupported' and b.verdicts[0].status == 'supported'
        assert a.verification_metadata.context.execution_id != b.verification_metadata.context.execution_id
        assert len(provider.calls) == 4 and all(len(c.records) == 2 for c in collectors)
        assert a.token_usage == b.token_usage
    asyncio.run(run())


def test_incompatible_verifier_render_budget_is_rejected_before_extraction():
    from app.core.errors import ExtractionServiceError
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    coordinator._verifier._renderer._budget = 123
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR'
    assert provider.calls == []


def test_final_envelope_failure_preserves_failed_verifier_record(monkeypatch):
    from app.core.errors import ExtractionServiceError
    import app.services.grouped_evidence as module
    def broken(*args, **kwargs):
        raise ValueError('private sentinel')
    monkeypatch.setattr(module, 'GroupedEvidenceVerifiedExtraction', broken)
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        item = RequestStageDiagnostics(context)
        collectors.append(item)
        return item
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR' and len(provider.calls) == 2
    assert [m.stage for m in collectors[0].records] == ['group_a', 'verification']
    assert collectors[0].records[-1].failure_category == 'internal_invariant'
    assert 'private sentinel' not in str(error.value)


def test_openrouter_truncation_during_verification_records_length():
    import httpx
    from app.providers.errors import ProviderTruncatedResponseError
    from app.providers.openrouter import OpenRouterAdapter
    requests = []
    def respond(http_request):
        requests.append(http_request)
        if len(requests) == 1:
            body = provider_result('a').content
            reason = 'stop'
        else:
            body, reason = '{}', 'length'
        return httpx.Response(200, json={'model':'model', 'choices':[{'finish_reason':reason, 'message':{'role':'assistant', 'content':body}}], 'usage':{'prompt_tokens':1, 'completion_tokens':2}})
    settings = Settings(openrouter_model='model', openrouter_api_key='fake-key')
    provider = OpenRouterAdapter(settings, transport_factory=lambda: httpx.MockTransport(respond))
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='openrouter')
    collectors = []
    def diagnostic(context):
        item = RequestStageDiagnostics(context)
        collectors.append(item)
        return item
    with pytest.raises(ProviderTruncatedResponseError):
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert len(requests) == 2
    record = collectors[0].records[-1]
    assert (record.stage, record.failure_category, record.finish_category, record.error_code) == ('verification','provider_truncated','length','PROVIDER_FAILURE')
    assert record.returned_model_id is None and record.token_usage is None


def test_relationships_and_unsupported_endpoint_remain_without_transformation():
    from test_grouped_execution import action
    class PairProvider(Provider):
        async def generate(self, value):
            text = value.messages[1].content
            response = await super().generate(value)
            if text.startswith('Request context (untrusted JSON):'):
                data = json.loads(response.content)
                data['checks'][0]['status'] = 'unsupported'
                data['relationships'] = [{'kind':'duplicate', 'left_claim_id':'actions[1].task', 'right_claim_id':'actions[0].task'}]
                response.content = json.dumps(data)
            else:
                response.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': [action('first'), action('second')]})
            return response
    provider = PairProvider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    assert [v.status for v in state.verdicts] == ['unsupported', 'supported']
    assert [(r.kind, r.left_claim_id, r.right_claim_id) for r in state.relationships] == [('duplicate', 'actions[0].task', 'actions[1].task')]
    assert [item.task for item in state.extraction.source_validated.source_valid_candidate.action_items] == ['first', 'second']
    assert state.verification_metadata.outcome == 'succeeded'


def test_three_stage_usage_and_distinct_output_caps():
    class Metered(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            inputs, outputs = [(9000, 1200), (9500, 1500), (10000, 1800)][len(self.calls) - 1]
            response.usage = ProviderUsage(input_tokens=inputs, output_tokens=outputs)
            return response
    provider = Metered()
    settings = Settings(openrouter_model='model', openrouter_group_a_max_output_tokens=101, openrouter_group_b_max_output_tokens=202, openrouter_verifier_max_output_tokens=303)
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items', 'meeting_summary'])))
    assert (state.extraction.extraction_usage.input_tokens, state.extraction.extraction_usage.output_tokens) == (18500, 2700)
    assert (state.token_usage.input_tokens, state.token_usage.output_tokens) == (28500, 4500)
    assert [call.max_output_tokens for call in provider.calls] == [101, 202, 303]
