from dataclasses import replace
from datetime import datetime, timezone, timedelta

import pytest

from app.services.grouped_execution_models import EffectiveGenerationSettings, UsageSnapshot


def test_settings_and_usage_are_strict_and_immutable():
    settings = EffectiveGenerationSettings(8192, 0, 'json_object', 60.0, True, False)
    assert settings.max_output_tokens == 8192
    for value in (True, 1.0, 0, -1):
        with pytest.raises(ValueError):
            replace(settings, max_output_tokens=value)
    for value in (float('nan'), float('inf'), -1, 3):
        with pytest.raises(ValueError):
            replace(settings, temperature=value)
    for value in (True, 1.0, -1):
        with pytest.raises(ValueError):
            UsageSnapshot(value, 0)
    assert UsageSnapshot(0, 0).input_tokens == 0

import json
from pathlib import Path
from app.schemas.request import ExtractionRequest
from app.schemas.candidates import GroupACandidate, GroupBCandidate
from app.providers.models import ProviderUsage
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import GroupedSourceValidator
from app.services.grouped_aggregation import GroupedSourceAggregator
from app.services.grouped_execution_models import GenerationStageMetadata, ExecutedExtractionGroup, GroupedExecutionResult, RequestStageDiagnostics, RequestExecutionContext

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def prepare(modules=('action_items', 'meeting_summary'), change=None):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = list(modules)
    if change:
        change(data)
    return GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))


def source(plan, stage, task='task'):
    if stage == 'group_a':
        candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': [{'task': task, 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None, 'source_segment_ids': ['seg-a1'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}]})
    else:
        candidate = GroupBCandidate.model_validate({'meeting_summary': {'overview': 'summary', 'source_segment_ids': ['seg-a1'], 'key_topics': []}})
    return GroupedSourceValidator().validate(plan, stage, candidate)


def metadata(plan, stage, group=None, *, context=None, **changes):
    defaults = dict(provider='provider', requested_model_id='model', returned_model_id='model',
                    started_at=START + timedelta(seconds=0 if stage == 'group_a' else 2),
                    completed_at=START + timedelta(seconds=1 if stage == 'group_a' else 3),
                    token_usage=UsageSnapshot(9000 if stage == 'group_a' else 9500, 1200 if stage == 'group_a' else 1500),
                    effective_settings=EffectiveGenerationSettings(8192, 0, 'json_object', 60, True, False),
                    outcome='succeeded', error_code=None, finish_category='stop')
    defaults.update(changes)
    return GenerationStageMetadata.create(context or RequestExecutionContext(plan), stage, source_validated=group, **defaults)


def result(modules=('action_items', 'meeting_summary'), usages=(True, True)):
    plan = prepare(modules)
    groups = {stage: source(plan, stage) for stage, _ in plan.stages}
    aggregate = GroupedSourceAggregator().aggregate(plan, groups.get('group_a'), groups.get('group_b'))
    context = RequestExecutionContext(plan)
    executed = tuple(ExecutedExtractionGroup(g, metadata(plan, stage, g, context=context, token_usage=(UsageSnapshot(9000 if stage == 'group_a' else 9500, 1200 if stage == 'group_a' else 1500) if usages[0 if stage == 'group_a' else 1] else None))) for stage, g in groups.items())
    return GroupedExecutionResult(aggregate, executed, START + timedelta(seconds=4))


@pytest.mark.parametrize('modules', [
    ('open_issues',), ('decision_log', 'open_issues'),
    ('meeting_summary', 'action_items', 'decision_log', 'open_issues'),
])
def test_verification_stage_mask_includes_requested_open_issues(modules):
    context = RequestExecutionContext(prepare(modules), verification_required=True)
    assert context.execution_stages[-1] == ('verification', modules)


@pytest.mark.parametrize('modules,expected', [(('action_items',), (9000, 1200)), (('meeting_summary',), (9500, 1500)), (('action_items', 'meeting_summary'), (18500, 2700))])
def test_result_usage_and_order(modules, expected):
    state = result(modules)
    assert (state.extraction_usage.input_tokens, state.extraction_usage.output_tokens) == expected
    assert tuple(m.stage for m in state.stage_metadata) == tuple(s for s, _ in state.plan.stages)


@pytest.mark.parametrize('usages', [(False, True), (True, False), (False, False)])
def test_incomplete_usage_is_unknown(usages):
    assert result(usages=usages).extraction_usage is None


def test_snapshot_isolated_and_strict():
    original = ProviderUsage(input_tokens=0, output_tokens=3)
    snapshot = UsageSnapshot.from_provider(original)
    original.input_tokens = 10
    copy = snapshot.to_provider()
    copy.output_tokens = 12
    assert (snapshot.input_tokens, snapshot.output_tokens) == (0, 3)
    original.__dict__['extra'] = 'sentinel'
    with pytest.raises(ValueError):
        UsageSnapshot.from_provider(original)


def test_actual_stage_measurements_are_bound_and_reasoning_stays_separate():
    plan = prepare(('action_items',))
    group = source(plan, 'group_a')
    measured_usage = UsageSnapshot.from_provider(ProviderUsage(input_tokens=10, output_tokens=7, reasoning_tokens=3))
    assert measured_usage == UsageSnapshot(10, 7, 3)
    record = metadata(plan, 'group_a', group, token_usage=measured_usage, actual_cost_usd=0.002,
                      upstream_route='upstream/model', artifact_count=1, source_valid_count=1,
                      claim_count=2, relationship_count=0, prompt_input_sha256='a' * 64)
    assert record.stage_id and len(record.stage_id) == 32
    assert record.actual_cost_usd == 0.002
    assert record.upstream_route == 'upstream/model'
    assert (record.artifact_count, record.source_valid_count, record.claim_count, record.relationship_count) == (1, 1, 2, 0)
    assert record.prompt_input_sha256 == 'a' * 64
    with pytest.raises(ValueError):
        replace(record, actual_cost_usd=0.0)


def test_failed_records_and_diagnostic_isolation():
    plan = prepare()
    group = source(plan, 'group_a')
    context = RequestExecutionContext(plan)
    first = metadata(plan, 'group_a', group, context=context)
    failed = metadata(plan, 'group_b', context=context, outcome='failed', returned_model_id=None, token_usage=None,
                      error_code='PROVIDER_TIMEOUT', finish_category=None, failure_category='provider_timeout')
    left, right = RequestStageDiagnostics(context), RequestStageDiagnostics(RequestExecutionContext(plan))
    left.record(first)
    left.record(failed)
    assert left.records == (first, failed)
    assert right.records == ()
    with pytest.raises(ValueError):
        left.record(failed)
    with pytest.raises(ValueError):
        ExecutedExtractionGroup(group, failed)


@pytest.mark.parametrize('category,code', [('candidate_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'), ('source_validation_failed', 'UNVERIFIED_EVIDENCE'), ('cancelled', None)])
def test_failure_after_response(category, code):
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', outcome='failed', returned_model_id='model', error_code=code, failure_category=category)
    assert record.returned_model_id == 'model'


def test_candidate_and_request_provenance():
    plan = prepare(('action_items',))
    original = source(plan, 'group_a')
    record = metadata(plan, 'group_a', original)
    alternative = source(plan, 'group_a', task='other')
    with pytest.raises(ValueError):
        ExecutedExtractionGroup(alternative, record)
    other = prepare(('action_items',), lambda d: d['transcript']['segments'][0].update(text='sensitive sentinel'))
    with pytest.raises(ValueError) as error:
        ExecutedExtractionGroup(source(other, 'group_a'), record)
    assert 'sensitive sentinel' not in str(error.value) + repr(record)


def test_result_rejects_inconsistent_records_and_times():
    state = result()
    with pytest.raises(ValueError):
        replace(state, executed_groups=state.executed_groups[::-1])
    with pytest.raises(ValueError):
        replace(state, executed_groups=state.executed_groups[:1])
    with pytest.raises(ValueError):
        replace(state, extraction_completed_at=START)
    group = state.executed_groups[1]
    bad = metadata(state.plan, 'group_b', group.source_validated, context=group.metadata.context, provider='other')
    with pytest.raises(ValueError):
        replace(state, executed_groups=(state.executed_groups[0], replace(group, metadata=bad)))


@pytest.mark.parametrize('changes', [dict(started_at=datetime(2026, 1, 1)), dict(completed_at=START-timedelta(seconds=1)), dict(elapsed_seconds=float('nan')), dict(provider='  '), dict(requested_model_id=' model'), dict(returned_model_id='different'), dict(outcome='failed'), dict(requested_modules=['action_items'])])
def test_metadata_rejects_corruption(changes):
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', source(plan, 'group_a'))
    with pytest.raises(ValueError):
        replace(record, **changes)


def test_nested_mutation_is_detected_at_consumption():
    state = result(('action_items',))
    object.__setattr__(state.executed_groups[0].metadata.effective_settings, 'max_output_tokens', True)
    with pytest.raises(ValueError):
        state.validate()


def test_coordinated_candidate_binding_replacement_is_detected():
    plan = prepare(('action_items',))
    original, alternate = source(plan, 'group_a'), source(plan, 'group_a', task='other')
    record = metadata(plan, 'group_a', original)
    with pytest.raises(ValueError):
        ExecutedExtractionGroup(alternate, replace(record, candidate_binding=alternate._original_binding))


def test_mutable_plan_digest_is_rejected():
    plan = prepare(('action_items',))
    group = source(plan, 'group_a')
    record = metadata(plan, 'group_a', group)
    object.__setattr__(plan, '_integrity', bytearray(plan._integrity))
    with pytest.raises(ValueError):
        record.validate()


@pytest.mark.parametrize('changes', [
    {'provider_timeout_seconds': 0}, {'provider_timeout_seconds': float('inf')},
    {'provider_timeout_seconds': True}, {'structured_output_mode': 'text'},
    {'require_parameters': 1}, {'allow_fallbacks': 0}, {'application_fallback': True},
    {'temperature': True}, {'temperature': 0.1},
])
def test_invalid_settings(changes):
    with pytest.raises(ValueError):
        replace(EffectiveGenerationSettings(8192, 0, 'json_object', 60), **changes)


def test_distinct_attempts_cannot_exchange_diagnostic_records():
    plan = prepare(('action_items',))
    first = RequestExecutionContext(plan)
    second = RequestExecutionContext(plan)
    record = metadata(plan, 'group_a', source(plan, 'group_a'), context=first)
    with pytest.raises(ValueError):
        RequestStageDiagnostics(second).record(record)


def test_cross_stage_execution_attempts_cannot_be_combined():
    state = result()
    group = state.executed_groups[1]
    alternate = metadata(state.plan, 'group_b', group.source_validated)
    with pytest.raises(ValueError):
        replace(state, executed_groups=(state.executed_groups[0], ExecutedExtractionGroup(group.source_validated, alternate)))


def test_different_budgets_are_valid_and_not_coerced():
    state = result()
    group = state.executed_groups[1]
    settings = replace(group.metadata.effective_settings, max_output_tokens=12345)
    updated = replace(group, metadata=metadata(state.plan, 'group_b', group.source_validated, context=group.metadata.context, effective_settings=settings))
    assert replace(state, executed_groups=(state.executed_groups[0], updated)).stage_metadata[1].effective_settings.max_output_tokens == 12345


def test_usage_rejects_mutated_provider_values():
    usage = ProviderUsage(input_tokens=1, output_tokens=2)
    usage.input_tokens = True
    with pytest.raises(ValueError):
        UsageSnapshot.from_provider(usage)


def test_failed_model_mismatch_is_configuration_failure():
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', outcome='failed', returned_model_id='other',
                      error_code='PROVIDER_CONFIGURATION_ERROR', failure_category='configuration')
    assert record.returned_model_id == 'other'


@pytest.mark.parametrize('change', [
    lambda d: d.update(request_id='other'),
    lambda d: d['transcript'].update(revision_id='other'),
    lambda d: d['transcript']['segments'][0].update(text='private sentinel'),
])
def test_request_substitution_rejected(change):
    plan = prepare(('action_items',))
    group = source(plan, 'group_a')
    record = metadata(plan, 'group_a', group)
    other = prepare(('action_items',), change)
    with pytest.raises(ValueError) as error:
        ExecutedExtractionGroup(source(other, 'group_a'), record)
    assert 'private sentinel' not in str(error.value) + repr(record)


def test_mutated_source_index_rejected():
    plan = prepare(('action_items',))
    group = source(plan, 'group_a')
    record = metadata(plan, 'group_a', group)
    object.__setattr__(group, 'action_indexes', (True,))
    with pytest.raises(ValueError):
        ExecutedExtractionGroup(group, record)


def test_stage_coverage_and_duplicate_records_rejected():
    state = result()
    with pytest.raises(ValueError):
        replace(state, executed_groups=(state.executed_groups[0], state.executed_groups[0]))
    with pytest.raises(ValueError):
        replace(state, executed_groups=list(state.executed_groups))
    diagnostics = RequestStageDiagnostics(state.stage_metadata[0].context)
    diagnostics.record(state.stage_metadata[0])
    with pytest.raises(ValueError):
        diagnostics.record(state.stage_metadata[0])


def test_missing_and_zero_usage_for_single_stage():
    state = result(('meeting_summary',), usages=(False, False))
    assert state.extraction_usage is None
    group = state.executed_groups[0]
    record = metadata(state.plan, 'group_b', group.source_validated, context=group.metadata.context, token_usage=UsageSnapshot(0, 0))
    state = replace(state, executed_groups=(replace(group, metadata=record),))
    assert state.extraction_usage == UsageSnapshot(0, 0)


def test_model_mismatch_and_overlapping_stages_rejected():
    state = result()
    second = state.executed_groups[1]
    different = metadata(state.plan, 'group_b', second.source_validated, context=second.metadata.context, requested_model_id='other', returned_model_id='other')
    with pytest.raises(ValueError):
        replace(state, executed_groups=(state.executed_groups[0], replace(second, metadata=different)))
    overlapping = metadata(state.plan, 'group_b', second.source_validated, context=second.metadata.context, started_at=START)
    with pytest.raises(ValueError):
        replace(state, executed_groups=(state.executed_groups[0], replace(second, metadata=overlapping)))


def test_failure_finish_category_matches_observed_failure():
    plan = prepare(('action_items',))
    with pytest.raises(ValueError):
        metadata(plan, 'group_a', outcome='failed', error_code='INVALID_STRUCTURED_OUTPUT',
                 failure_category='candidate_schema_invalid', finish_category='length')


@pytest.mark.parametrize('category,code', [('candidate_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'), ('source_validation_failed', 'UNVERIFIED_EVIDENCE')])
@pytest.mark.parametrize('changes', [dict(returned_model_id='different'), dict(returned_model_id=None), dict(finish_category=None), dict(finish_category='unknown'), dict(error_code=None)])
def test_post_response_failures_require_valid_observations(category, code, changes):
    plan = prepare(('action_items',))
    arguments = dict(outcome='failed', failure_category=category, error_code=code)
    arguments.update(changes)
    with pytest.raises(ValueError):
        metadata(plan, 'group_a', **arguments)


@pytest.mark.parametrize('corruption', ['foreign', 'reversed', 'duplicate', 'overlap', 'provider', 'model', 'settings', 'list', 'binding', 'context', 'after_failure'])
def test_diagnostics_revalidate_whole_collection(corruption):
    plan = prepare()
    context = RequestExecutionContext(plan)
    ga, gb = source(plan, 'group_a'), source(plan, 'group_b')
    first = metadata(plan, 'group_a', ga, context=context)
    second = metadata(plan, 'group_b', gb, context=context)
    collector = RequestStageDiagnostics(context)
    values = (first, second)
    if corruption == 'foreign':
        values = (metadata(plan, 'group_a', ga),)
    elif corruption == 'reversed':
        values = (second, first)
    elif corruption == 'duplicate':
        values = (first, first)
    elif corruption == 'overlap':
        values = (first, metadata(plan, 'group_b', gb, context=context, started_at=START))
    elif corruption == 'provider':
        values = (first, metadata(plan, 'group_b', gb, context=context, provider='other'))
    elif corruption == 'model':
        values = (first, metadata(plan, 'group_b', gb, context=context, requested_model_id='other', returned_model_id='other'))
    elif corruption == 'settings':
        values = (first, metadata(plan, 'group_b', gb, context=context, effective_settings=replace(second.effective_settings, provider_timeout_seconds=99)))
    elif corruption == 'list':
        values = [first]
    elif corruption == 'binding':
        collector._plan_binding = bytearray(collector._plan_binding)
    elif corruption == 'context':
        collector._context = RequestExecutionContext(prepare(('action_items',)))
    elif corruption == 'after_failure':
        failed = metadata(plan, 'group_a', context=context, outcome='failed', returned_model_id=None, token_usage=None, error_code='PROVIDER_TIMEOUT', finish_category=None, failure_category='provider_timeout')
        values = (failed, second)
    collector._records = values
    with pytest.raises(ValueError):
        _ = collector.records
    with pytest.raises(ValueError):
        collector.record(second)


def test_diagnostics_allow_partial_prefix_distinct_caps_and_failed_model_mismatch():
    plan = prepare()
    context = RequestExecutionContext(plan)
    first = metadata(plan, 'group_a', source(plan, 'group_a'), context=context)
    second = metadata(plan, 'group_b', context=context, outcome='failed', returned_model_id='unexpected-model',
                      failure_category='configuration', error_code='PROVIDER_CONFIGURATION_ERROR',
                      effective_settings=replace(first.effective_settings, max_output_tokens=12345))
    collector = RequestStageDiagnostics(context)
    assert collector.records == ()
    collector.record(first)
    assert collector.records == (first,)
    collector.record(second)
    assert collector.records == (first, second)
    assert collector.records[-1].returned_model_id == 'unexpected-model'


@pytest.mark.parametrize('change', [lambda d: d.update(request_id='other'), lambda d: d['transcript'].update(revision_id='other')])
def test_diagnostics_reject_other_request_or_revision(change):
    plan = prepare()
    other = prepare(change=change)
    foreign = metadata(other, 'group_a', source(other, 'group_a'))
    collector = RequestStageDiagnostics(RequestExecutionContext(plan))
    collector._records = (foreign,)
    with pytest.raises(ValueError):
        _ = collector.records
    with pytest.raises(ValueError):
        collector.record(foreign)


def test_diagnostics_reject_proposed_mismatch_without_storing_it():
    plan = prepare()
    context = RequestExecutionContext(plan)
    first = metadata(plan, 'group_a', source(plan, 'group_a'), context=context)
    second = metadata(plan, 'group_b', source(plan, 'group_b'), context=context, provider='different')
    collector = RequestStageDiagnostics(context)
    collector.record(first)
    with pytest.raises(ValueError):
        collector.record(second)
    assert collector.records == (first,)


@pytest.mark.parametrize('category,code', [('configuration', 'PROVIDER_CONFIGURATION_ERROR'), ('provider_rate_limit', 'PROVIDER_RATE_LIMIT'), ('provider_timeout', 'PROVIDER_TIMEOUT'), ('request_timeout', 'REQUEST_TIMEOUT'), ('provider_failure', 'PROVIDER_FAILURE'), ('provider_truncated', 'PROVIDER_FAILURE'), ('internal_invariant', 'INTERNAL_ERROR')])
def test_known_failed_categories_reject_missing_and_wrong_codes(category, code):
    plan = prepare(('action_items',))
    for wrong in (None, 'VALIDATION_ERROR'):
        with pytest.raises(ValueError):
            metadata(plan, 'group_a', outcome='failed', failure_category=category, error_code=wrong)
    valid = metadata(plan, 'group_a', outcome='failed', failure_category=category, error_code=code,
                     returned_model_id=None, token_usage=None, finish_category=None)
    assert valid.error_code == code


@pytest.mark.parametrize('change', [
    {'token_usage': UsageSnapshot(999, 999)}, {'token_usage': None},
    {'started_at': START + timedelta(milliseconds=10)},
    {'completed_at': START + timedelta(seconds=2)}, {'elapsed_seconds': 4.5},
    {'effective_settings': EffectiveGenerationSettings(1234, 0, 'json_object', 60, True, False)},
    {'finish_category': 'other'}, {'provider': 'another'},
])
def test_final_observation_replacement_rejected(change):
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', source(plan, 'group_a'))
    with pytest.raises(ValueError):
        replace(record, **change)


def test_zero_usage_cannot_replace_missing_observation():
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', source(plan, 'group_a'), token_usage=None)
    with pytest.raises(ValueError):
        replace(record, token_usage=UsageSnapshot(0, 0))


def test_diagnostics_detect_in_place_usage_mutation():
    plan = prepare(('action_items',))
    context = RequestExecutionContext(plan)
    record = metadata(plan, 'group_a', source(plan, 'group_a'), context=context)
    diagnostics = RequestStageDiagnostics(context)
    diagnostics.record(record)
    object.__setattr__(record.token_usage, 'input_tokens', 999)
    with pytest.raises(ValueError):
        _ = diagnostics.records


def test_final_failed_observations_cannot_be_reclassified():
    plan = prepare(('action_items',))
    record = metadata(plan, 'group_a', outcome='failed', returned_model_id=None, token_usage=None,
                      error_code='PROVIDER_TIMEOUT', finish_category=None, failure_category='provider_timeout')
    with pytest.raises(ValueError):
        replace(record, error_code='REQUEST_TIMEOUT', failure_category='request_timeout')
