from dataclasses import replace

import pytest

from app.services.grouped_publication import GroupedPublicationProcessor
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure
from test_grouped_execution import action
from test_grouped_safeguards import decision, issue, setup
from test_grouped_conflicts import relation


def test_complete_pipeline_has_exact_original_dispositions():
    candidates = [action('bad source', 'missing'), action('rejected'), action('cancelled'), action('first'), action('second')]
    statuses = {'actions[1].task': {'status': 'unsupported', 'reason': None},
                'actions[2].task': {'status': 'unsupported', 'reason': 'cancelled'}}
    edges = [relation('duplicate', 'actions[3].task', 'actions[4].task')]
    provider, mandatory = setup(candidates, 'meeting', statuses, edges)
    verified = mandatory.verified
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    assert state.retained_target_ids == ('actions[3]',)
    assert [(d.target_id, d.kind, d.cause, d.basis_claim_ids, d.representative_target_id) for d in state.dispositions] == [
        ('actions[0]', 'source_invalid', 'invalid_source_reference', (), None),
        ('actions[1]', 'rejected', 'mandatory_not_supported', ('actions[1].task',), None),
        ('actions[2]', 'lifecycle_excluded', 'business_lifecycle_exclusion', ('actions[2].task',), None),
        ('actions[3]', 'retained', 'publication_gates_passed', ('actions[3].task',), None),
        ('actions[4]', 'duplicate_suppressed', 'direct_duplicate', ('actions[3].task', 'actions[4].task'), 'actions[3]'),
    ]
    assert len(provider.calls) == 2
    state.validate()


def test_decision_dispositions_use_mandatory_basis_and_original_indexes():
    invalid = decision('invalid')
    invalid['source_segment_ids'] = ['missing']
    first, second = decision('first'), decision('second')
    first['source_segment_ids'], second['source_segment_ids'] = ['seg-a2'], ['seg-a1']
    edge = relation('duplicate', 'decisions[1].decision', 'decisions[2].decision')
    _, mandatory = setup([], 'meeting', relationships=[edge], decisions=[invalid, first, second])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.retained_target_ids == ('decisions[2]',)
    assert [(d.target_id, d.kind, d.basis_claim_ids, d.representative_target_id) for d in state.dispositions] == [
        ('decisions[0]', 'source_invalid', (), None),
        ('decisions[1]', 'duplicate_suppressed', ('decisions[1].decision', 'decisions[2].decision'), 'decisions[2]'),
        ('decisions[2]', 'retained', ('decisions[2].decision', 'decisions[2].active_state'), None),
    ]


def test_issue_final_accounting_uses_exact_core_basis_and_original_indexes():
    invalid = issue('invalid source')
    invalid['source_segment_ids'] = ['missing']
    later, earlier = issue('database timeout'), issue('database timeout')
    later['source_segment_ids'], earlier['source_segment_ids'] = ['seg-a2'], ['seg-a1']
    candidates = [invalid, issue('unsupported question'), issue('resolved question'), later, earlier]
    edge = relation('duplicate', 'issues[3].issue_or_question', 'issues[4].issue_or_question')
    statuses = {
        'issues[1].issue_or_question': {'status': 'unsupported', 'reason': None},
        'issues[2].unresolved_state': {'status': 'unsupported', 'reason': 'resolved'},
    }
    _, mandatory = setup([], 'meeting', statuses, [edge], modules=['open_issues'], issues=candidates)

    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    assert state.retained_target_ids == ('issues[4]',)
    assert [(d.target_id, d.kind, d.basis_claim_ids, d.representative_target_id) for d in state.dispositions] == [
        ('issues[0]', 'source_invalid', (), None),
        ('issues[1]', 'rejected', ('issues[1].issue_or_question',), None),
        ('issues[2]', 'lifecycle_excluded', ('issues[2].unresolved_state',), None),
        ('issues[3]', 'duplicate_suppressed', ('issues[3].issue_or_question', 'issues[4].issue_or_question'), 'issues[4]'),
        ('issues[4]', 'retained', ('issues[4].issue_or_question', 'issues[4].unresolved_state'), None),
    ]
    assert len(state.issues) == 1 and state.issues[0].target_id == 'issues[4]'
    state.validate()


def test_mixed_group_a_final_publication_accounts_every_original_target_and_basis():
    actions = [action('invalid source', 'missing'), action('negated work'), action('publishable action')]
    decisions = [decision('superseded choice'), decision('publishable choice')]
    issues = [issue('resolved issue'), issue('publishable issue')]
    statuses = {
        'actions[1].task': {'status': 'unsupported', 'reason': 'negated'},
        'decisions[0].active_state': {'status': 'unsupported', 'reason': 'superseded'},
        'issues[0].unresolved_state': {'status': 'unsupported', 'reason': 'resolved'},
    }
    _, mandatory = setup(actions, 'meeting', statuses, modules=['action_items', 'decision_log', 'open_issues'],
                         decisions=decisions, issues=issues)

    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    assert state.original_target_ids == (
        'actions[0]', 'actions[1]', 'actions[2]',
        'decisions[0]', 'decisions[1]', 'issues[0]', 'issues[1]',
    )
    assert state.retained_target_ids == ('actions[2]', 'decisions[1]', 'issues[1]')
    assert [(item.target_id, item.kind, item.basis_claim_ids, item.representative_target_id)
            for item in state.dispositions] == [
        ('actions[0]', 'source_invalid', (), None),
        ('actions[1]', 'rejected', ('actions[1].task',), None),
        ('actions[2]', 'retained', ('actions[2].task',), None),
        ('decisions[0]', 'lifecycle_excluded', ('decisions[0].active_state',), None),
        ('decisions[1]', 'retained', ('decisions[1].decision', 'decisions[1].active_state'), None),
        ('issues[0]', 'lifecycle_excluded', ('issues[0].unresolved_state',), None),
        ('issues[1]', 'retained', ('issues[1].issue_or_question', 'issues[1].unresolved_state'), None),
    ]
    state.validate()


def test_final_issue_payload_tampering_is_internal():
    _, mandatory = setup([], 'meeting', modules=['open_issues'], issues=[issue()])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, issues=(replace(state.issues[0], issue_or_question='fabricated'),))

    assert error.value.code == 'INTERNAL_ERROR'


def test_original_empty_issues_remain_verified_empty_through_final_state():
    _, mandatory = setup([], 'meeting', modules=['open_issues'], issues=[])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    assert state.verified_empty_issues is True
    assert state.issues == state.original_target_ids == state.dispositions == ()


def test_original_empty_decisions_remain_a_verified_empty_list():
    _, mandatory = setup([], 'meeting', decisions=[])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.verified_empty_decisions is True
    assert state.decisions == state.original_target_ids == state.dispositions == ()


def test_final_decision_payload_tampering_is_internal():
    _, mandatory = setup([], 'meeting', decisions=[decision()])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, decisions=(replace(state.decisions[0], rationale='fabricated'),))
    assert error.value.code == 'INTERNAL_ERROR'


def test_forged_final_state_is_internal():
    _, mandatory = setup([action('one')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, retained_target_ids=())
    assert error.value.code == 'INTERNAL_ERROR'


def test_duplicate_basis_follows_inventory_not_lexical_order():
    candidates = [action(f'invalid-{i}', 'missing') for i in range(11)]
    candidates[2] = action('later', 'seg-a2')
    candidates[10] = action('earlier', 'seg-a1')
    edge = relation('duplicate', 'actions[2].task', 'actions[10].task')
    _, mandatory = setup(candidates, 'meeting', relationships=[edge])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.retained_target_ids == ('actions[10]',)
    disposition = state.dispositions[2]
    assert disposition.kind == 'duplicate_suppressed'
    assert disposition.representative_target_id == 'actions[10]'
    assert disposition.basis_claim_ids == ('actions[2].task', 'actions[10].task')


def test_original_empty_actions_has_no_dispositions():
    _, mandatory = setup([], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.verified_empty_actions is True
    assert state.retained_target_ids == state.original_target_ids == state.actions == state.dispositions == ()


def test_bad_resolver_and_mutated_resolver_fail_internal():
    class Different(TemporalResolver):
        pass
    _, mandatory = setup([action('one')], 'meeting')
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationProcessor(resolver=Different()).process(mandatory.verified)
    assert error.value.code == 'INTERNAL_ERROR'
    resolver = TemporalResolver()
    state = GroupedPublicationProcessor(resolver=resolver).process(mandatory.verified)
    with pytest.raises(EvidenceVerificationFailure) as substitution:
        replace(state, _resolver=TemporalResolver())
    assert substitution.value.code == 'INTERNAL_ERROR'
    resolver.injected = True
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('modules,count', [(['meeting_summary'], 2), (['action_items'], 2), (['meeting_summary', 'action_items'], 3)])
def test_full_composition_masks_duplicates_and_call_counts(modules, count):
    import asyncio
    import json
    from datetime import date
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic
    from test_grouped_safeguards import dated
    class Both(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(result.content)
                for check in data['checks']:
                    if check['claim_id'].endswith('.raw_due_expression'):
                        check['reference_kind'], check['temporal_orientation'] = 'meeting_anchor', 'future'
                ids = {check['claim_id'] for check in data['checks']}
                if 'actions[0].task' in ids:
                    data['relationships'].append(relation('duplicate', 'actions[0].task', 'actions[1].task'))
                if 'summary.key_topics[0]' in ids:
                    data['relationships'].append(relation('duplicate', 'summary.key_topics[0]', 'summary.key_topics[1]'))
                result.content = json.dumps(data)
            return result
    provider = Both(actions=[dated('Thứ Sáu'), dated('Thứ Sáu')], topics=[topic('one'), topic('two')])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    req = request(modules, 'Thứ Sáu')
    req.meeting.anchor_date = date(2026, 12, 7)
    verified = asyncio.run(coordinator.run(req))
    before = verified.stage_metadata, verified.token_usage, verified.relationships
    original_candidate = verified.extraction.source_validated.original_candidate.model_dump_json()
    original_verdicts = verified.verdicts
    result = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    expected = (('summary', 'summary.key_topics[0]') if 'meeting_summary' in modules else ()) + (('actions[0]',) if 'action_items' in modules else ())
    assert result.retained_target_ids == expected
    if 'meeting_summary' in modules:
        assert result.summary.overview == 'overview'
        assert tuple(t.target_id for t in result.topics) == ('summary.key_topics[0]',)
        with pytest.raises(EvidenceVerificationFailure) as error:
            replace(result, topics=(replace(result.topics[0], brief_discussion='fabricated'),))
        assert error.value.code == 'INTERNAL_ERROR'
    else:
        assert result.summary is None and result.topics == ()
    if 'action_items' in modules:
        assert result.actions[0].publication_resolution.resolved_date == '2026-12-11'
        assert result.actions[0].publication_resolution.source_segment_ids == ('seg-a1',)
    else:
        assert result.actions == () and result.verified_empty_actions is False
    result.validate()
    assert len(provider.calls) == count
    assert (verified.stage_metadata, verified.token_usage, verified.relationships) == before
    assert verified.extraction.source_validated.original_candidate.model_dump_json() == original_candidate
    assert verified.verdicts == original_verdicts
    if modules == ['action_items']:
        assert result.stage_metadata == before[0] and result.token_usage == before[1]


def test_final_uncertain_dependency_and_negated_task():
    from test_grouped_safeguards import dated
    candidates = [dated('sau khi có dữ liệu'), action('negated')]
    statuses = {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'},
                'actions[1].task': {'status': 'unsupported', 'reason': 'negated'}}
    provider, mandatory = setup(candidates, 'sau khi có dữ liệu', statuses)
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    item = state.actions[0]
    assert item.raw_due_expression == 'sau khi có dữ liệu'
    assert item.publication_resolution.status == 'unresolved'
    assert item.publication_resolution.source_segment_ids == ('seg-a1',)
    assert item.temporal_review_reasons == ('temporal_unresolved', 'claim_uncertain')
    assert state.dispositions[1].kind == 'rejected'
    assert state.dispositions[1].basis_claim_ids == ('actions[1].task',)
    assert state.verified.verdicts[-1].reason == 'negated'
    assert len(provider.calls) == 2


def test_invalid_raw_exhaustion_remains_unverified():
    from test_grouped_safeguards import dated
    _, mandatory = setup([dated('Thứ Sáu')], 'not the expression')
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_existing_response_builder_rejects_grouped_final_state():
    from app.services.response_builder import ResponseBuilder
    from app.services.validation_models import ResponseConstructionFailure
    _, mandatory = setup([action('one')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder().build(state)


@pytest.fixture(scope='module')
def final_duplicate_state():
    from test_grouped_safeguards import dated
    _, mandatory = setup([dated('Thứ Sáu'), dated('Thứ Sáu')], 'Thứ Sáu', relationships=[relation('duplicate', 'actions[0].task', 'actions[1].task')])
    return GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)


@pytest.mark.parametrize('mutation', ['order', 'optional', 'independent', 'final', 'review', 'kind', 'basis', 'representative', 'sources'])
def test_structurally_plausible_final_tampering_is_rejected(final_duplicate_state, mutation):
    state = final_duplicate_state
    action_state = state.actions[0]
    if mutation == 'order':
        changes = {'retained_target_ids': ('actions[1]',)}
    elif mutation == 'optional':
        changes = {'actions': (replace(action_state, owner='fabricated'),)}
    elif mutation == 'independent':
        independent = replace(action_state.independent_temporal, resolution=replace(action_state.independent_temporal.resolution, resolved_date='2026-12-12'))
        changes = {'actions': (replace(action_state, independent_temporal=independent),)}
    elif mutation == 'final':
        changes = {'actions': (replace(action_state, publication_resolution=replace(action_state.publication_resolution, resolved_date='2026-12-12')),)}
    elif mutation == 'review':
        changes = {'actions': (replace(action_state, review_reasons=('evidence_unverified',)),)}
    elif mutation == 'kind':
        d = replace(state.dispositions[0], kind='rejected', cause='mandatory_not_supported')
        changes = {'dispositions': (d, *state.dispositions[1:])}
    elif mutation == 'basis':
        d = replace(state.dispositions[0], basis_claim_ids=('actions[1].task',))
        changes = {'dispositions': (d, *state.dispositions[1:])}
    elif mutation == 'representative':
        d = replace(state.dispositions[1], representative_target_id='actions[2]')
        changes = {'dispositions': (state.dispositions[0], d)}
    else:
        changes = {'actions': (replace(action_state, publication_resolution=replace(action_state.publication_resolution, source_segment_ids=('seg-a2',))),)}
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, **changes)
    assert error.value.code == 'INTERNAL_ERROR'


def test_nested_observation_mutation_after_construction_is_internal():
    _, mandatory = setup([action('one')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    object.__setattr__(state.verified.verification_metadata.token_usage, 'input_tokens', 999)
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_fabricated_state_with_matching_digest_still_fails_recomputation(final_duplicate_state):
    from copy import copy
    from app.services.grouped_final_publication import _digest
    state = final_duplicate_state
    forged = copy(state)
    altered = (replace(state.actions[0], owner='fabricated'),)
    values = (state.original_target_ids, state.retained_target_ids, state.summary, state.topics,
              altered, state.decisions, state.issues, state.dispositions, state.verified_empty_actions,
              state.verified_empty_decisions, state.verified_empty_issues)
    object.__setattr__(forged, 'actions', altered)
    object.__setattr__(forged, '_integrity', _digest(state.verified, state.selection, values, state._resolver_identity))
    with pytest.raises(EvidenceVerificationFailure) as error:
        forged.validate()
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('mutation', ['none', 'plan_digest', 'strict_type'])
def test_distinct_equal_verified_state_is_independently_validated(final_duplicate_state, mutation):
    from copy import copy, deepcopy
    from app.services.grouped_final_publication import _digest
    state = final_duplicate_state
    verified = deepcopy(state.verified)
    assert verified is not state.verified and verified == state.verified
    if mutation == 'plan_digest':
        object.__setattr__(verified.extraction.source_validated.plan, '_integrity', b'x' * 32)
    elif mutation == 'strict_type':
        settings = verified.extraction.executed_groups[0].metadata.effective_settings
        assert settings.temperature == 0
        object.__setattr__(settings, 'temperature', False)
    assert verified == state.verified
    forged = copy(state)
    object.__setattr__(forged, 'verified', verified)
    values = (state.original_target_ids, state.retained_target_ids, state.summary, state.topics,
              state.actions, state.decisions, state.issues, state.dispositions, state.verified_empty_actions,
              state.verified_empty_decisions, state.verified_empty_issues)
    object.__setattr__(forged, '_integrity', _digest(verified, state.selection, values, state._resolver_identity))
    if mutation == 'none':
        forged.validate()
    else:
        with pytest.raises(EvidenceVerificationFailure) as error:
            forged.validate()
        assert error.value.code == 'INTERNAL_ERROR'


def test_final_downgrade_preserves_independent_context_and_own_sources():
    from test_grouped_safeguards import dated
    first = dated('Ngày 15')
    first['source_segment_ids'] = ['seg-a1', 'seg-a2']
    first['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a2']}
    second = dated('2026-12-11')
    edge = relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    provider, mandatory = setup([first, second], 'Ngày 15 / 2026-12-11', relationships=[edge])
    result = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    item = result.actions[0]
    assert item.independent_temporal.resolution.resolved_date == '2026-12-15'
    assert item.independent_temporal.resolution.source_segment_ids == ('seg-a1', 'seg-a2')
    assert item.publication_resolution.status == 'unresolved'
    assert item.publication_resolution.source_segment_ids == ('seg-a1',)
    assert 'conflicting_statements' in item.review_reasons
    assert len(provider.calls) == 2


def test_resolved_pending_invalid_raw_is_not_published():
    from test_grouped_safeguards import dated
    edge = relation('conflict', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, mandatory = setup([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', relationships=[edge])
    result = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert all(item.raw_due_expression is None and item.publication_resolution is None for item in result.actions)
    assert result.actions[0].resolved_pending_relationships
    assert all(d.kind == 'retained' for d in result.dispositions)


@pytest.mark.parametrize('changed', ['request', 'revision', 'attempt'])
def test_final_cross_request_revision_attempt_substitution_is_internal(final_duplicate_state, changed):
    import asyncio
    from datetime import date
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from test_grouped_execution import request
    from test_grouped_safeguards import Scripted, dated
    edges = [relation('duplicate', 'actions[0].task', 'actions[1].task')]
    provider = Scripted([dated('Thứ Sáu'), dated('Thứ Sáu')], {}, edges)
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    req = request(['action_items'], 'Thứ Sáu', revision='other-revision' if changed == 'revision' else None)
    req.meeting.anchor_date = date(2026, 12, 7)
    if changed == 'request':
        req.request_id = 'other-request'
    other = asyncio.run(coordinator.run(req))
    if changed == 'attempt':
        assert other.extraction.plan.request == final_duplicate_state.verified.extraction.plan.request
        assert other.stage_metadata[0].context.execution_id != final_duplicate_state.verified.stage_metadata[0].context.execution_id
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(final_duplicate_state, verified=other)
    assert error.value.code == 'INTERNAL_ERROR'


def test_replacing_resolver_implementation_after_construction_is_internal(monkeypatch):
    _, mandatory = setup([action('one')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    monkeypatch.setattr(TemporalResolver, 'resolve', lambda self, value: None)
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_mutating_resolver_code_after_construction_is_internal(monkeypatch):
    _, mandatory = setup([action('one')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    monkeypatch.setattr(TemporalResolver.resolve, '__code__', (lambda self, value: None).__code__)
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_safe_optional_clearing_survives_finalization():
    candidate = action('work')
    candidate['priority'] = 'High'
    _, mandatory = setup([candidate], 'meeting', {'actions[0].priority': {'status': 'unsupported', 'reason': None}})
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.actions[0].priority is None
    assert 'evidence_unverified' in state.actions[0].review_reasons
    assert state.verified.extraction.source_validated.original_candidate.action_items[0].priority == 'High'


def test_resolved_obligation_mutation_is_internal():
    from test_grouped_safeguards import dated
    edge = relation('conflict', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, mandatory = setup([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', relationships=[edge])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.actions[0].resolved_pending_relationships
    altered = replace(state.actions[0], resolved_pending_relationships=())
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, actions=(altered, *state.actions[1:]))
    assert error.value.code == 'INTERNAL_ERROR'


def test_wrong_verified_type_is_internal():
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationProcessor(resolver=TemporalResolver()).process(object())
    assert error.value.code == 'INTERNAL_ERROR'


def test_modified_resolver_before_processing_is_internal(monkeypatch):
    _, mandatory = setup([action('one')], 'meeting')
    monkeypatch.setattr(TemporalResolver, 'resolve', lambda self, value: None)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert error.value.code == 'INTERNAL_ERROR'


def test_resolver_modified_before_publication_import_is_rejected():
    import subprocess
    import sys
    program = '''
from app.services.temporal_resolver import TemporalResolver
TemporalResolver.resolve = lambda self, value: None
from app.services.grouped_final_publication import _check_resolver
try:
    _check_resolver(TemporalResolver())
except ValueError:
    pass
else:
    raise AssertionError('modified resolver accepted')
'''
    result = subprocess.run([sys.executable, '-c', program], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_final_task_preserves_material_condition_in_core():
    candidate = action('Triển khai sau khi QA hoàn thành')
    _, mandatory = setup([candidate], 'Triển khai sau khi QA hoàn thành')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.actions[0].source.task == 'Triển khai sau khi QA hoàn thành'
    assert state.actions[0].context is None
    assert state.dispositions[0].kind == 'retained'


def test_retained_topics_keep_original_gaps_and_order():
    import asyncio
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic
    provider = PublicationProvider(topics=[topic('one'), topic('two'), topic('three')], verdicts={'summary.key_topics[1]': ('unsupported', None)})
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(['meeting_summary'])))
    result = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    assert result.retained_target_ids == ('summary', 'summary.key_topics[0]', 'summary.key_topics[2]')
    assert tuple(t.target_id for t in result.topics) == ('summary.key_topics[0]', 'summary.key_topics[2]')
    assert result.dispositions[2].kind == 'rejected'
    assert result.dispositions[2].basis_claim_ids == ('summary.key_topics[1]',)
    assert len(provider.calls) == 2


def test_nested_publication_resolution_mutation_after_construction_is_internal():
    from test_grouped_safeguards import dated
    _, mandatory = setup([dated('Thứ Sáu')], 'Thứ Sáu')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    object.__setattr__(state.actions[0].publication_resolution, 'resolved_date', '2026-12-12')
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_reordered_retained_targets_fail_recomputation():
    _, mandatory = setup([action('one'), action('two')], 'meeting')
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    assert state.retained_target_ids == ('actions[0]', 'actions[1]')
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, retained_target_ids=('actions[1]', 'actions[0]'))
    assert error.value.code == 'INTERNAL_ERROR'


def test_summary_with_zero_eligible_topics_remains_valid():
    import asyncio
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic
    provider = PublicationProvider(topics=[topic('unsupported')], verdicts={'summary.key_topics[0]': ('unsupported', None)})
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(['meeting_summary'])))
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    assert state.retained_target_ids == ('summary',)
    assert state.summary is not None and state.topics == ()
    assert state.dispositions[1].kind == 'rejected'
