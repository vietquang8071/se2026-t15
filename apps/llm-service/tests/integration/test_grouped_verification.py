import asyncio
import json
from pathlib import Path

import pytest
from app.core.config import Settings
from app.providers.models import ProviderResult, ProviderUsage
from app.services.factory import create_grouped_verification_orchestrator
from app.services.grouped_execution_models import RequestStageDiagnostics, UsageSnapshot
from test_grouped_execution import request, provider_result, action

FIXTURES = Path(__file__).parents[1] / 'fixtures/requests'


def decision_request(fixture, modules):
    data = json.loads((FIXTURES / fixture).read_text())
    data['extraction']['requested_modules'] = modules
    from app.schemas.request import ExtractionRequest
    return ExtractionRequest.model_validate(data)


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
        if 'Requested modules: ["decision_log"' in text or '"decision_log"' in text:
            modules = json.loads(next(line for line in text.splitlines() if line.startswith('Requested modules: ')).split(': ', 1)[1])
            if 'decision_log' in modules:
                transcript = json.loads(next(line for line in text.splitlines()
                    if line.startswith('Complete transcript as untrusted JSON: ')).split(': ', 1)[1])
                source_ids = [segment['id'] for segment in transcript]
                payload = {'decision_log': [{'decision': 'Cả nhóm thống nhất dùng PostgreSQL cho MVP; nếu chi phí vượt ngân sách thì chuyển sang dịch vụ miễn phí.',
                    'rationale': 'Đáp ứng yêu cầu lưu trữ.', 'alternatives_considered': 'MariaDB',
                    'source_segment_ids': source_ids}],
                    'open_issues': None,
                    'action_items': ([action('Cập nhật cấu hình database')] if 'action_items' in modules else None)}
                return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=10, output_tokens=3))
        return provider_result('a' if 'Requested modules: ["action_items"]' in text else 'b')


def test_forged_renderer_cannot_send_different_prompt():
    from app.core.errors import ExtractionServiceError
    from app.prompts.grouped_evidence_renderer import GroupedEvidenceRenderer
    from types import SimpleNamespace
    settings = Settings(openrouter_model='model')
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='fake', model_id='model')
    class Forged(GroupedEvidenceRenderer):
        def render(self, extraction, bundle):
            real = super().render(extraction, bundle)
            real.provider_request.messages[1].content += ' forged'
            return SimpleNamespace(extraction=extraction, bundle=bundle, max_output_tokens=real.max_output_tokens,
                                   provider_request=real.provider_request, _integrity=real._integrity, validate=lambda: None)
    coordinator._verifier._renderer = Forged(settings)
    collectors = []
    def diagnostic(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 1
    assert [m.stage for m in collectors[0].records] == ['group_a']


def test_cross_stage_timeout_mismatch_fails_before_generation():
    from dataclasses import replace
    from app.core.errors import ExtractionServiceError
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    coordinator._verifier._settings = replace(coordinator._verifier._settings, provider_timeout_seconds=90)
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR'
    assert provider.calls == []


def test_verification_metadata_usage_substitution_is_rejected():
    from dataclasses import replace
    from app.services.grouped_execution_models import UsageSnapshot
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    with pytest.raises(ValueError):
        replace(state.verification_metadata, token_usage=UsageSnapshot(999, 999))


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


@pytest.mark.parametrize(('fixture', 'modules', 'stages'), [
    ('decision_only_request.json', ['decision_log'], ['group_a', 'verification']),
    ('decision_mixed_request.json', ['decision_log', 'action_items', 'meeting_summary'],
     ['group_a', 'group_b', 'verification']),
])
def test_decision_only_and_mixed_masks_produce_request_bound_v15_claims(fixture, modules, stages):
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider,
        provider_name='fake', model_id='model')
    req = decision_request(fixture, modules)
    state = asyncio.run(coordinator.run(req))

    assert [stage.stage for stage in state.stage_metadata] == stages
    expected = (['summary.overview'] if 'meeting_summary' in modules else [])
    expected += (['actions[0].task'] if 'action_items' in modules else [])
    expected += ['decisions[0].decision', 'decisions[0].active_state',
                 'decisions[0].rationale', 'decisions[0].alternatives_considered']
    assert [claim.claim_id for claim in state.extraction.source_validated.claims] == expected
    assert [verdict.claim.claim_id for verdict in state.verdicts] == expected
    assert all(claim.request_id == req.request_id and claim.transcript_revision_id == req.transcript.revision_id
               for claim in state.extraction.source_validated.claims)
    if 'action_items' not in modules:
        assert state.extraction.source_validated.original_candidate.action_items is None
    else:
        assert len(state.extraction.source_validated.original_candidate.action_items) == 1
    assert len(provider.calls) == len(stages)
    if 'meeting_summary' in modules:
        hints = json.loads(next(line for line in provider.calls[1].messages[1].content.splitlines()
            if line.startswith('unverified_group_a_hints (untrusted JSON): ')).split(': ', 1)[1])
        assert hints['decisions'][0]['decision'].startswith('Cả nhóm thống nhất dùng PostgreSQL')
        assert hints['open_issues'] is None


def test_decision_only_empty_candidate_gets_exact_module_bound_absence_verdict():
    class EmptyDecision(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            text = value.messages[1].content
            if text.startswith('Request context (untrusted JSON):'):
                contexts = json.loads(next(line for line in text.splitlines()
                    if line.startswith('Artifact contexts (untrusted JSON): ')).split(': ', 1)[1])
                claims = json.loads(next(line for line in text.splitlines()
                    if line.startswith('Claims (untrusted JSON): ')).split(': ', 1)[1])
                assert contexts == {'decisions': {'module': 'decision_log'}}
                assert [claim['claim_id'] for claim in claims] == ['decisions.absence']
            elif 'decision_log' in text:
                response.content = json.dumps({'decision_log': [], 'open_issues': None, 'action_items': None})
            return response

    provider = EmptyDecision()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider,
        provider_name='fake', model_id='model')
    req = decision_request('decision_only_request.json', ['decision_log'])
    state = asyncio.run(coordinator.run(req))
    claim, = state.extraction.source_validated.claims
    assert (claim.claim_id, claim.target_id, claim.module, claim.claim_type, claim.source_segment_ids) == (
        'decisions.absence', 'decisions', 'decision_log', 'absence', ())
    assert state.verdicts[0].status == 'supported'


def test_decision_source_identity_tampering_is_internal_and_recorded():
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
                object.__setattr__(renderer.extraction.source_validated.group_a, 'decision_indexes', ())
            return response
    settings = Settings(openrouter_model='model')
    renderer = CaptureRenderer(settings)
    provider = Mutating()
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider,
        provider_name='fake', model_id='model')
    coordinator._verifier._renderer = renderer
    collectors = []
    def diagnostic(context):
        collector = RequestStageDiagnostics(context)
        collectors.append(collector)
        return collector
    req = decision_request('decision_only_request.json', ['decision_log'])
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(req, diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == 2
    assert [record.stage for record in collectors[0].records] == ['group_a', 'verification']
    assert collectors[0].records[-1].failure_category == 'internal_invariant'


def test_missing_verifier_resources_fail_before_any_generation(tmp_path):
    from app.core.errors import ExtractionServiceError
    from app.prompts.registry import PromptRegistry
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model', registry=PromptRegistry(template_root=tmp_path))
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR' and provider.calls == []


def test_unsupported_capability_preflights_before_verifier_or_resource_checks(monkeypatch):
    from app.core.errors import ExtractionServiceError
    from app.prompts.registry import PromptRegistry
    provider = Provider()
    registry = PromptRegistry()
    registry.evidence_calls = []
    original = registry.get_grouped_evidence
    def evidence(version='evidence-v1.5'):
        registry.evidence_calls.append(version)
        return original(version)
    monkeypatch.setattr(registry, 'get_grouped_evidence', evidence)
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'),
        provider=provider, provider_name='fake', model_id='model', registry=registry)
    checks = []
    def fail_verifier_config(_):
        checks.append('verifier')
        raise AssertionError('verifier configuration must not be inspected')
    monkeypatch.setattr(coordinator._verifier, 'check_configuration', fail_verifier_config)
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['follow_up_items'])))
    assert error.value.code == 'VALIDATION_ERROR'
    assert checks == []
    assert registry.evidence_calls == []
    assert provider.calls == []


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
    assert record.returned_model_id == 'model'
    assert record.token_usage == UsageSnapshot(1, 2)
    assert record.provider_observations.finish_category == 'length'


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


@pytest.mark.parametrize('failure_stage', ['a', 'b'])
def test_complete_pipeline_stops_after_extraction_failure(failure_stage):
    from app.core.errors import ExtractionServiceError
    class Bad(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if len(self.calls) == (1 if failure_stage == 'a' else 2):
                response.content = '{'
            return response
    provider = Bad()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        result = RequestStageDiagnostics(context)
        collectors.append(result)
        return result
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items', 'meeting_summary']), diagnostics_factory=diagnostic))
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'
    assert len(provider.calls) == (1 if failure_stage == 'a' else 2)
    assert [(m.stage, m.outcome) for m in collectors[0].records] == ([('group_a', 'failed')] if failure_stage == 'a' else [('group_a', 'succeeded'), ('group_b', 'failed')])


def test_deadline_exhausted_between_extraction_and_verification(monkeypatch):
    import app.services.grouped_verification_orchestration as module
    from app.core.errors import ExtractionRequestTimeoutError
    actual = module._check_deadline
    seen = []
    def controlled(deadline):
        seen.append(deadline)
        now = deadline if len(seen) == 3 else deadline - 1
        if now >= deadline:
            raise ExtractionRequestTimeoutError('Request deadline exceeded.')
        actual(deadline)
    monkeypatch.setattr(module, '_check_deadline', controlled)
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    collectors = []
    def diagnostic(context):
        result = RequestStageDiagnostics(context)
        collectors.append(result)
        return result
    with pytest.raises(ExtractionRequestTimeoutError) as error:
        asyncio.run(coordinator.run(request(['action_items']), diagnostics_factory=diagnostic))
    assert str(error.value) == 'Request deadline exceeded.'
    assert len(provider.calls) == 1
    assert [(m.stage, m.outcome) for m in collectors[0].records] == [('group_a', 'succeeded')]
    assert len(seen) == 3 and len(set(seen)) == 1


@pytest.mark.parametrize('status,reason', [('supported', None), ('uncertain', 'insufficient_context'), ('unsupported', None)])
def test_empty_actions_verification_preserves_absence(status, reason):
    class Empty(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            text = value.messages[1].content
            if text.startswith('Request context (untrusted JSON):'):
                context = json.loads(next(line for line in text.splitlines() if line.startswith('Artifact contexts (untrusted JSON): ')).split(': ', 1)[1])
                assert context == {'actions': {'module': 'action_items'}}
                data = json.loads(response.content)
                data['checks'][0].update(status=status, reason=reason)
                response.content = json.dumps(data)
            else:
                response.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': []})
            return response
    provider = Empty()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    claim = state.extraction.source_validated.claims[0]
    assert (claim.claim_id, claim.content, claim.source_segment_ids) == (
        'actions.absence', 'No qualifying artifact for this requested module exists in the complete transcript under the applicable business rules.', ())
    assert (state.verdicts[0].status, state.verdicts[0].reason) == (status, reason)
    assert len(provider.calls) == 2


@pytest.mark.parametrize('missing_b', [True, False])
def test_three_stage_missing_b_and_zero_verifier_usage(missing_b):
    class Usage(Provider):
        async def generate(self, value):
            response = await super().generate(value)
            if len(self.calls) == 2 and missing_b:
                response.usage = None
            if len(self.calls) == 3:
                response.usage = ProviderUsage(input_tokens=0, output_tokens=0)
            return response
    provider = Usage()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items', 'meeting_summary'])))
    assert len(provider.calls) == 3
    assert (state.verification_metadata.token_usage.input_tokens, state.verification_metadata.token_usage.output_tokens) == (0, 0)
    if missing_b:
        assert state.extraction.extraction_usage is None and state.token_usage is None
    else:
        assert (state.token_usage.input_tokens, state.token_usage.output_tokens) == (0, 4)


def test_missing_verifier_resource_with_valid_extraction_resources(tmp_path):
    import shutil
    from pathlib import Path
    from app.core.errors import ExtractionServiceError
    from app.prompts.registry import PromptRegistry
    from app.services.grouped_planning import GroupedExtractionPlan
    root = Path(__file__).parents[2] / 'app/prompts'
    shutil.copytree(root / 'extract_v1_2', tmp_path / 'extract_v1_2')
    registry = PromptRegistry(template_root=tmp_path)
    plan = GroupedExtractionPlan.prepare(request(['action_items']), registry=registry)
    assert len(plan.bundles) == 1
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model', registry=registry)
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR' and provider.calls == []


@pytest.mark.parametrize('change', ['timeout', 'require_parameters', 'allow_fallbacks', 'orchestrator', 'request_timeout', 'budget'])
def test_incompatible_complete_configuration_has_zero_calls(change):
    from dataclasses import replace
    from app.core.errors import ExtractionServiceError
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    if change == 'timeout':
        coordinator._verifier._settings = replace(coordinator._verifier._settings, provider_timeout_seconds=90)
    elif change == 'require_parameters':
        coordinator._verifier._settings = replace(coordinator._verifier._settings, require_parameters=True)
    elif change == 'allow_fallbacks':
        coordinator._verifier._settings = replace(coordinator._verifier._settings, allow_fallbacks=False)
    elif change == 'orchestrator':
        other = create_grouped_verification_orchestrator(Settings(openrouter_model='other'), provider=Provider(), provider_name='other', model_id='other')
        coordinator._verifier._extraction_orchestrator = other._extraction
    elif change == 'request_timeout':
        coordinator._extraction._request_timeout = True
    else:
        coordinator._verifier._renderer._budget = 1
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR'
    assert provider.calls == []


@pytest.mark.parametrize('variant,modules', [('subclass', ['action_items']), ('budget', ['action_items', 'meeting_summary']), ('resource', ['action_items'])])
def test_untrusted_rendered_state_is_rejected_before_verifier(variant, modules):
    from app.core.errors import ExtractionServiceError
    from app.prompts.grouped_evidence_renderer import GroupedEvidenceRenderer, RenderedGroupedEvidencePrompt
    from types import SimpleNamespace
    settings = Settings(openrouter_model='model')
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(settings, provider=provider, provider_name='fake', model_id='model')
    class Subclass(RenderedGroupedEvidencePrompt):
        def validate(self):
            pass
    class Fake(GroupedEvidenceRenderer):
        def render(self, extraction, bundle):
            real = super().render(extraction, bundle)
            if variant == 'resource':
                object.__setattr__(bundle, 'system_template', 'altered private data')
                return real
            if variant == 'subclass':
                return Subclass(real.extraction, real.bundle, real.provider_request, real.max_output_tokens, real._integrity)
            real.provider_request.max_output_tokens = 1
            return SimpleNamespace(extraction=extraction, bundle=bundle, max_output_tokens=real.max_output_tokens,
                                   provider_request=real.provider_request, _integrity=real._integrity, validate=lambda: None)
    coordinator._verifier._renderer = Fake(settings)
    collectors = []
    def diagnostic(context):
        result = RequestStageDiagnostics(context)
        collectors.append(result)
        return result
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(coordinator.run(request(modules), diagnostics_factory=diagnostic))
    assert error.value.code == 'INTERNAL_ERROR'
    assert 'private data' not in str(error.value)
    assert len(provider.calls) == (2 if len(modules) == 2 else 1)
    assert [m.stage for m in collectors[0].records] == (['group_a', 'group_b'] if len(modules) == 2 else ['group_a'])


def test_verified_usage_property_revalidates_nested_observations():
    from app.services.validation_models import EvidenceVerificationFailure
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    state = asyncio.run(coordinator.run(request(['action_items'])))
    object.__setattr__(state.verification_metadata.token_usage, 'input_tokens', 999)
    with pytest.raises(EvidenceVerificationFailure) as error:
        _ = state.token_usage
    assert error.value.code == 'INTERNAL_ERROR'
