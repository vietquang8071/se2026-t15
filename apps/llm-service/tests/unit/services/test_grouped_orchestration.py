import asyncio
import itertools
import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.errors import ExtractionServiceError
from app.providers.models import ProviderResult, ProviderUsage
from app.schemas.request import ExtractionRequest
from app.services.grouped_orchestration import GroupedExtractionOrchestrator
from app.services.grouped_planning import GROUPED_DEVELOPMENT_MODULES, GroupedExtractionPlan

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
ALL_MODULES = ('meeting_summary', 'action_items', 'decision_log', 'open_issues', 'follow_up_items', 'timeline_events')
NONEMPTY_MASKS = tuple(
    mask
    for size in range(1, len(ALL_MODULES) + 1)
    for mask in itertools.combinations(ALL_MODULES, size)
)


def request(modules):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = list(modules)
    return ExtractionRequest.model_validate(data)


def response(stage):
    if stage == 'a':
        body = {'decision_log': None, 'open_issues': None, 'action_items': []}
    else:
        body = {'meeting_summary': {'overview': 'overview', 'source_segment_ids': ['seg-a1'], 'key_topics': []}}
    return ProviderResult(content=json.dumps(body), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=2, output_tokens=3))


class Provider:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    async def generate(self, request):
        self.calls.append(request)
        return self.results.pop(0)


def test_two_stages_in_order_with_aggregate_usage():
    provider = Provider(response('a'), response('b'))
    engine = GroupedExtractionOrchestrator(provider=provider, provider_name='provider', model_id='model', settings=Settings())
    result = asyncio.run(engine.run(request(['meeting_summary', 'action_items'])))
    assert len(provider.calls) == 2
    assert [m.stage for m in result.stage_metadata] == ['group_a', 'group_b']
    assert result.extraction_usage.input_tokens == 4
    assert result.extraction_usage.output_tokens == 6
    assert [claim.claim_id for claim in result.source_validated.claims] == ['summary.overview', 'actions.absence']

import pytest
from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.providers.errors import ProviderConfigurationError, ProviderRateLimitError, ProviderTimeoutError, ProviderTruncatedResponseError, ProviderMalformedResponseError
from app.services.grouped_execution_models import RequestStageDiagnostics


def make(provider, **kwargs):
    settings = kwargs.pop('settings', Settings())
    return GroupedExtractionOrchestrator(provider=provider, provider_name='provider', model_id='model', settings=settings, **kwargs)


def collector_factory(records):
    def create(context):
        collector = RequestStageDiagnostics(context)
        records.append(collector)
        return collector
    return create


@pytest.mark.parametrize('modules,stages', [(['action_items'], ['a']), (['meeting_summary'], ['b']), (['meeting_summary', 'action_items'], ['a', 'b'])])
def test_group_selection_and_budgets(modules, stages):
    provider = Provider(*(response(stage) for stage in stages))
    engine = make(provider, settings=Settings(openrouter_group_a_max_output_tokens=101, openrouter_group_b_max_output_tokens=202))
    result = asyncio.run(engine.run(request(modules)))
    assert len(provider.calls) == len(stages)
    assert [call.max_output_tokens for call in provider.calls] == [101 if s == 'a' else 202 for s in stages]
    assert [x.stage for x in result.stage_metadata] == ['group_' + s for s in stages]
    if stages == ['b']:
        assert 'null' in provider.calls[0].messages[1].content


def test_all_nonempty_module_masks_have_correct_grouped_preflight_classification():
    supported = deferred = 0
    for modules in NONEMPTY_MASKS:
        provider = Provider()
        if set(modules) <= GROUPED_DEVELOPMENT_MODULES:
            plan = GroupedExtractionPlan.prepare(request(modules))
            assert plan.request.extraction.requested_modules == list(modules)
            assert provider.calls == []
            supported += 1
            continue

        with pytest.raises(ExtractionServiceError) as error:
            asyncio.run(make(provider).run(request(modules)))

        assert error.value.code == 'VALIDATION_ERROR'
        assert provider.calls == []
        deferred += 1

    assert len(NONEMPTY_MASKS) == 63
    assert supported == 15
    assert deferred == 48


@pytest.mark.parametrize('bad,error,category,code', [
    (ProviderResult(content='{', model_id='model', finish_reason='stop'), ExtractionServiceError, 'candidate_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'),
    (ProviderResult(content='{}', model_id='other', finish_reason='stop'), ProviderConfigurationError, 'configuration', 'PROVIDER_CONFIGURATION_ERROR'),
    (ProviderResult(content='{}', model_id='model', finish_reason='length'), ProviderTruncatedResponseError, 'provider_truncated', 'PROVIDER_FAILURE'),
    (object(), ProviderMalformedResponseError, 'provider_failure', 'PROVIDER_FAILURE'),
])
def test_group_a_failures_are_recorded_and_stop(bad, error, category, code):
    provider = Provider(bad, response('b'))
    records = []
    with pytest.raises(error):
        asyncio.run(make(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert len(provider.calls) == 1
    record, = records[0].records
    assert (record.outcome, record.failure_category, record.error_code) == ('failed', category, code)
    if category == 'candidate_schema_invalid':
        assert record.finish_category == 'stop'
    if category == 'configuration':
        assert record.returned_model_id == 'other'


def test_group_b_failure_preserves_a_and_observed_usage():
    bad = ProviderResult(content='{', model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=4, output_tokens=5))
    provider = Provider(response('a'), bad)
    records = []
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'
    assert [(m.stage, m.outcome) for m in records[0].records] == [('group_a', 'succeeded'), ('group_b', 'failed')]
    assert records[0].records[1].token_usage.input_tokens == 4


def test_mutated_result_and_usage_fail_closed():
    for mutation in ('extra', 'usage'):
        bad = response('a')
        if mutation == 'extra':
            bad.__dict__['sentinel'] = 'sensitive'
        else:
            bad.usage.input_tokens = True
        provider = Provider(bad)
        with pytest.raises(ProviderMalformedResponseError):
            asyncio.run(make(provider).run(request(['action_items'])))
        assert len(provider.calls) == 1


def test_source_validation_failure_recorded():
    bad = response('b')
    bad.content = json.dumps({'meeting_summary': {'overview': 'private sentinel', 'source_segment_ids': ['missing'], 'key_topics': []}})
    records = []
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(Provider(bad)).run(request(['meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert error.value.code == 'UNVERIFIED_EVIDENCE'
    record, = records[0].records
    assert (record.failure_category, record.finish_category) == ('source_validation_failed', 'stop')
    assert 'private sentinel' not in repr(record) + str(error.value)


def test_distinct_diagnostics_for_identical_request():
    provider = Provider(response('a'), response('a'))
    records = []
    engine = make(provider)
    async def run():
        one = await engine.run(request(['action_items']), diagnostics_factory=collector_factory(records))
        two = await engine.run(request(['action_items']), diagnostics_factory=collector_factory(records))
        assert one.stage_metadata[0].context.execution_id != two.stage_metadata[0].context.execution_id
    asyncio.run(run())
    assert len(records) == 2 and len(records[0].records) == len(records[1].records) == 1


def test_expired_deadline_means_no_call():
    async def run():
        provider = Provider()
        with pytest.raises(ExtractionRequestTimeoutError):
            await make(provider).run(request(['action_items']), deadline=asyncio.get_running_loop().time() - 1)
        assert provider.calls == []
    asyncio.run(run())


class BlockingProvider:
    def __init__(self, initial=None):
        self.calls = 0
        self.started = asyncio.Event()
        self.finished = asyncio.Event()
        self.initial = initial

    async def generate(self, request):
        self.calls += 1
        if self.initial is not None and self.calls == 1:
            return self.initial
        self.started.set()
        try:
            await asyncio.Event().wait()
        finally:
            self.finished.set()


@pytest.mark.parametrize('stage', ['a', 'b'])
def test_external_cancellation_keeps_partial_diagnostics(stage):
    async def run():
        provider = BlockingProvider(response('a') if stage == 'b' else None)
        records = []
        task = asyncio.create_task(make(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
        await provider.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert provider.finished.is_set()
        assert [(r.stage, r.failure_category) for r in records[0].records] == ([('group_a', None), ('group_b', 'cancelled')] if stage == 'b' else [('group_a', 'cancelled')])
        assert records[0].records[-1].error_code is None
    asyncio.run(run())


@pytest.mark.parametrize('total', [False, True])
def test_timeout_ownership(total):
    async def run():
        provider = BlockingProvider()
        records = []
        settings = Settings(llm_service_provider_timeout_seconds=0.03 if not total else 1, llm_service_request_timeout_seconds=0.03 if total else 1)
        error = ExtractionRequestTimeoutError if total else ProviderTimeoutError
        with pytest.raises(error):
            await make(provider, settings=settings).run(request(['action_items']), diagnostics_factory=collector_factory(records))
        assert provider.finished.is_set()
        record, = records[0].records
        assert record.failure_category == ('request_timeout' if total else 'provider_timeout')
    asyncio.run(run())


def test_incompatible_renderer_budget_fails_before_any_call():
    from app.prompts.grouped_renderer import GroupedPromptRenderer
    provider = Provider(response('a'), response('b'))
    renderer = GroupedPromptRenderer(Settings(openrouter_group_b_max_output_tokens=5))
    with pytest.raises((ProviderConfigurationError, ExtractionServiceError)):
        asyncio.run(make(provider, renderer=renderer).run(request(['action_items', 'meeting_summary'])))
    assert provider.calls == []


def test_aggregation_failure_keeps_both_success_records():
    class Broken:
        def aggregate(self, *args):
            raise ValueError('private sentinel')
    provider = Provider(response('a'), response('b'))
    records = []
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider, aggregator=Broken()).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert error.value.code == 'INTERNAL_ERROR'
    assert [r.outcome for r in records[0].records] == ['succeeded', 'succeeded']
    assert 'private sentinel' not in str(error.value)


def test_deadline_during_synchronous_source_validation_stops_group_b():
    import time
    from app.services.grouped_source_validation import GroupedSourceValidator
    class SlowValidator:
        def validate(self, *args):
            result = GroupedSourceValidator().validate(*args)
            time.sleep(0.05)
            return result
    async def run():
        provider = Provider(response('a'), response('b'))
        records = []
        with pytest.raises(ExtractionRequestTimeoutError):
            await make(provider, source_validator=SlowValidator()).run(request(['action_items', 'meeting_summary']), deadline=asyncio.get_running_loop().time() + 0.03, diagnostics_factory=collector_factory(records))
        assert len(provider.calls) == 1
        assert records[0].records[0].failure_category == 'request_timeout'
    asyncio.run(run())


def test_group_b_hints_only_contain_source_valid_actions_and_complete_transcript():
    def action(task, source):
        return {'task': task, 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None,
                'source_segment_ids': [source], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}
    first = response('a')
    first.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': [action('allowed task', 'seg-a1'), action('excluded task', 'unknown')]})
    req = request(['action_items', 'meeting_summary'])
    provider = Provider(first, response('b'))
    result = asyncio.run(make(provider).run(req))
    text = provider.calls[1].messages[1].content
    assert 'allowed task' in text and 'excluded task' not in text
    assert all(segment.text in text for segment in req.transcript.segments)
    assert result.source_validated.dispositions[0].target_id == 'actions[1]'


def test_empty_actions_and_b_only_have_distinct_hints():
    provider = Provider(response('a'), response('b'))
    asyncio.run(make(provider).run(request(['action_items', 'meeting_summary'])))
    assert '"actions": []' in provider.calls[1].messages[1].content
    only = Provider(response('b'))
    asyncio.run(make(only).run(request(['meeting_summary'])))
    assert 'unverified_group_a_hints (untrusted JSON): null' in only.calls[0].messages[1].content


@pytest.mark.parametrize('total', [False, True])
def test_timeout_during_b_preserves_successful_a(total):
    async def run():
        provider = BlockingProvider(response('a'))
        records = []
        settings = Settings(llm_service_provider_timeout_seconds=1 if total else 0.03,
                            llm_service_request_timeout_seconds=0.03 if total else 1)
        with pytest.raises(ExtractionRequestTimeoutError if total else ProviderTimeoutError):
            await make(provider, settings=settings).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records))
        assert provider.calls == 2 and provider.finished.is_set()
        assert [(r.outcome, r.failure_category) for r in records[0].records] == [('succeeded', None), ('failed', 'request_timeout' if total else 'provider_timeout')]
    asyncio.run(run())


def test_rate_limit_retains_retry_information():
    class Limited:
        async def generate(self, value):
            raise ProviderRateLimitError(retry_after_seconds=3)
    records = []
    with pytest.raises(ProviderRateLimitError) as error:
        asyncio.run(make(Limited()).run(request(['action_items']), diagnostics_factory=collector_factory(records)))
    assert error.value.retry_after_seconds == 3 and error.value.retryable
    assert records[0].records[0].error_code == 'PROVIDER_RATE_LIMIT'


def test_missing_group_b_resource_is_zero_call(tmp_path):
    from app.prompts.registry import PromptRegistry, PromptRegistryError
    class MissingB(PromptRegistry):
        def get_grouped(self, version, stage, modules):
            if stage == 'group_b':
                raise PromptRegistryError('secret sentinel')
            return super().get_grouped(version, stage, modules)
    provider = Provider(response('a'))
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider, registry=MissingB()).run(request(['action_items', 'meeting_summary'])))
    assert error.value.code == 'PROVIDER_CONFIGURATION_ERROR' and provider.calls == []
    assert 'secret sentinel' not in str(error.value)


def test_deadline_during_b_render_keeps_only_completed_a():
    import time
    from app.prompts.grouped_renderer import GroupedPromptRenderer
    class SlowB(GroupedPromptRenderer):
        def render(self, plan, bundle, **kwargs):
            value = super().render(plan, bundle, **kwargs)
            if bundle.stage == 'group_b':
                time.sleep(0.05)
            return value
    async def run():
        provider = Provider(response('a'), response('b'))
        records = []
        with pytest.raises(ExtractionRequestTimeoutError):
            await make(provider, renderer=SlowB(Settings())).run(request(['action_items', 'meeting_summary']), deadline=asyncio.get_running_loop().time() + 0.03, diagnostics_factory=collector_factory(records))
        assert len(provider.calls) == 1
        assert [(r.stage, r.outcome) for r in records[0].records] == [('group_a', 'succeeded')]
    asyncio.run(run())


def test_openrouter_configuration_drift_is_rejected_before_call():
    from app.providers.openrouter import OpenRouterAdapter
    config = Settings(openrouter_model='model')
    provider = OpenRouterAdapter(config)
    engine = make(provider, settings=config)
    config.openrouter_model = 'other'
    with pytest.raises(ProviderConfigurationError):
        asyncio.run(engine.run(request(['action_items'])))


def test_existing_timeout_wrapper_is_not_double_wrapped():
    from app.providers.timeout import ProviderTimeoutBound
    with pytest.raises(ProviderConfigurationError):
        make(ProviderTimeoutBound(Provider(), timeout_seconds=1))


def test_all_invalid_actions_stop_before_b_and_record_source_failure():
    bad = response('a')
    bad.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': [{'task': 'private sentinel', 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None, 'source_segment_ids': ['missing'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}]})
    provider = Provider(bad, response('b'))
    records = []
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert error.value.code == 'UNVERIFIED_EVIDENCE' and len(provider.calls) == 1
    assert records[0].records[0].failure_category == 'source_validation_failed'
    assert 'private sentinel' not in repr(records[0].records) + str(error.value)


def test_bad_mask_stops_before_b():
    bad = response('a')
    bad.content = json.dumps({'decision_log': [], 'open_issues': None, 'action_items': []})
    provider = Provider(bad, response('b'))
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider).run(request(['action_items', 'meeting_summary'])))
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT' and len(provider.calls) == 1


def test_usage_snapshot_survives_provider_mutation():
    first = response('a')
    provider = Provider(first)
    result = asyncio.run(make(provider).run(request(['action_items'])))
    first.usage.input_tokens = 99
    copy = result.stage_metadata[0].token_usage.to_provider()
    copy.output_tokens = 99
    assert (result.extraction_usage.input_tokens, result.extraction_usage.output_tokens) == (2, 3)


@pytest.mark.parametrize('mode', ['empty', 'content', 'in_place', 'source_order', 'wrong_type', 'wrong_stage', 'wrong_request', 'group_b'])
def test_source_validator_must_return_original_parsed_candidate(mode):
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_planning import GroupedExtractionPlan
    original = response('a')
    action = {'task': 'private sentinel', 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None,
              'source_segment_ids': ['seg-a2', 'seg-a1'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}
    original.content = json.dumps({'decision_log': None, 'open_issues': None, 'action_items': [action]})
    class SubstitutingValidator:
        def validate(self, plan, stage, candidate):
            if stage == 'group_a' and mode == 'group_b':
                return GroupedSourceValidator().validate(plan, stage, candidate)
            if mode == 'wrong_type':
                return object()
            if mode == 'wrong_stage':
                from app.schemas.candidates import GroupBCandidate
                other = GroupBCandidate.model_validate({'meeting_summary': {'overview': 'other', 'source_segment_ids': ['seg-a1'], 'key_topics': []}})
                return GroupedSourceValidator().validate(plan, 'group_b', other)
            if mode == 'wrong_request':
                other_request = plan.request
                other_request.transcript.revision_id = 'other-revision'
                return GroupedSourceValidator().validate(GroupedExtractionPlan.prepare(other_request), stage, candidate)
            if mode == 'in_place':
                candidate.action_items.clear()
                replacement = candidate
            else:
                replacement = candidate.model_copy(deep=True)
                if mode == 'empty':
                    replacement.action_items = []
                elif mode == 'content':
                    replacement.action_items[0].task = 'different'
                elif mode == 'source_order':
                    replacement.action_items[0].source_segment_ids.reverse()
                elif mode == 'group_b':
                    replacement.meeting_summary.overview = 'changed'
            return GroupedSourceValidator().validate(plan, stage, replacement)
    provider = Provider(original, response('b'))
    records = []
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(make(provider, source_validator=SubstitutingValidator()).run(request(['action_items', 'meeting_summary']), diagnostics_factory=collector_factory(records)))
    assert error.value.code == 'INTERNAL_ERROR'
    assert len(provider.calls) == (2 if mode == 'group_b' else 1)
    record = records[0].records[-1]
    assert (record.outcome, record.failure_category, record.error_code) == ('failed', 'internal_invariant', 'INTERNAL_ERROR')
    assert record.returned_model_id == 'model' and record.finish_category == 'stop'
    assert record.token_usage.input_tokens == 2
    assert 'private sentinel' not in str(error.value) + repr(records[0].records)
