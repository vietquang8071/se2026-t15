from dataclasses import replace

import pytest

from app.services.grouped_conflicts import GroupedConflictProcessor
from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure
from test_grouped_execution import action
from test_grouped_safeguards import dated, decision, issue, setup


def verified_state(candidates, text, relationships, statuses=None, *, decisions=None, modules=None, issues=None):
    provider, mandatory = setup(candidates, text, statuses, relationships, decisions, modules, issues)
    return provider, GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)


def relation(kind, a, b):
    return {'kind': kind, 'left_claim_id': a, 'right_claim_id': b}


def test_conflicting_owners_are_both_cleared():
    a, b = action('first'), action('second')
    a['owner'], b['owner'] = 'Nam', 'Lan'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    provider, state = verified_state([a, b], 'meeting', [edge])
    result = GroupedConflictProcessor().process(state)
    assert [a.owner for a in result.actions] == [None, None]
    assert all('owner_unconfirmed' in a.review_reasons and 'conflicting_statements' in a.review_reasons for a in result.actions)
    assert state.actions[0].owner == 'Nam'
    assert len(provider.calls) == 2
    result.validate()


def test_conflicting_decision_optional_fields_are_both_cleared():
    a, b = decision('Use PostgreSQL'), decision('Use MySQL')
    a['rationale'], b['rationale'] = 'Lower operational cost', 'Existing team expertise'
    edge = relation('conflict', 'decisions[0].rationale', 'decisions[1].rationale')
    _, mandatory = setup([], 'meeting', relationships=[edge], decisions=[a, b])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    result = GroupedConflictProcessor().process(state)
    assert [item.rationale for item in result.decisions] == [None, None]
    assert all('conflicting_statements' in item.review_reasons for item in result.decisions)


def test_conflicting_issue_raisers_are_both_cleared_from_immutable_snapshot():
    edge = relation('conflict', 'issues[0].raised_by', 'issues[1].raised_by')
    provider, state = verified_state([], 'database timeout', [edge], modules=['open_issues'],
        issues=[issue(raised_by='Lan'), issue('Export failure remains unresolved', raised_by='Minh')])

    result = GroupedConflictProcessor().process(state)

    assert [item.raised_by for item in result.issues] == [None, None]
    assert all(item.review_reasons == ('conflicting_statements',) for item in result.issues)
    assert [item.raised_by for item in state.issues] == ['Lan', 'Minh']
    assert len(provider.calls) == 2


def test_issue_core_conflict_fails_closed():
    edge = relation('conflict', 'issues[0].issue_or_question', 'issues[1].unresolved_state')
    _, state = verified_state([], 'database timeout', [edge], modules=['open_issues'],
        issues=[issue(), issue('A separate unresolved export failure')])

    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)

    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_action_and_issue_overlap_remain_independent():
    _, state = verified_state([action('investigate database timeout')], 'database timeout', [],
        modules=['action_items', 'open_issues'], issues=[issue()])

    result = GroupedConflictProcessor().process(state)

    assert result.eligible_target_ids == ('actions[0]', 'issues[0]')
    assert len(result.actions) == len(result.issues) == 1


def test_decision_and_issue_overlap_remain_independent():
    _, state = verified_state([], 'shared evidence', [], decisions=[decision('Use chunked uploads for new files')],
        modules=['decision_log', 'open_issues'], issues=[issue('Legacy backfills remain unresolved')])

    result = GroupedConflictProcessor().process(state)

    assert result.eligible_target_ids == ('decisions[0]', 'issues[0]')
    assert len(result.decisions) == len(result.issues) == 1


def test_action_decision_and_issue_overlap_remain_separate_with_shared_evidence():
    _, state = verified_state([action('investigate write-request timeouts')], 'shared evidence', [],
        decisions=[decision('Retry reads until investigation completes')],
        modules=['action_items', 'decision_log', 'open_issues'],
        issues=[issue('Write-request timeouts remain unresolved')])

    result = GroupedConflictProcessor().process(state)

    assert result.eligible_target_ids == ('actions[0]', 'decisions[0]', 'issues[0]')
    assert (len(result.actions), len(result.decisions), len(result.issues)) == (1, 1, 1)


@pytest.mark.parametrize('left,right', [
    ('decisions[0].decision', 'decisions[1].decision'),
    ('decisions[0].decision', 'decisions[0].rationale'),
])
def test_conflicts_involving_decision_core_fail_closed(left, right):
    a, b = decision('Use PostgreSQL'), decision('Use MySQL')
    edge = relation('conflict', left, right)
    _, mandatory = setup([], 'meeting', relationships=[edge], decisions=[a, b])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_decision_and_action_optional_conflict_clears_both_from_snapshot():
    candidate = action('work')
    candidate['context'] = 'review in office'
    proposed = decision('Use PostgreSQL')
    proposed['rationale'] = 'review remotely'
    edge = relation('conflict', 'decisions[0].rationale', 'actions[0].context')
    _, mandatory = setup([candidate], 'meeting', relationships=[edge], decisions=[proposed],
                         modules=['decision_log', 'action_items'])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    result = GroupedConflictProcessor().process(state)
    assert result.decisions[0].rationale is None
    assert result.actions[0].context is None
    assert all('conflicting_statements' in item.review_reasons for item in (*result.decisions, *result.actions))


def test_decision_and_summary_core_conflict_fails_closed():
    proposed = decision('Use PostgreSQL')
    proposed['rationale'] = 'No summary can support this alternative'
    edge = relation('conflict', 'decisions[0].rationale', 'summary.overview')
    _, mandatory = setup([], 'meeting', relationships=[edge], decisions=[proposed],
                         modules=['decision_log', 'meeting_summary'])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_mandatory_conflict_is_terminal():
    edge = relation('conflict', 'actions[0].task', 'actions[1].task')
    _, state = verified_state([action('first'), action('second')], 'meeting', [edge])
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_three_independent_dates_downgrade_from_original_snapshot():
    candidates = [dated('2026-12-11'), dated('2026-12-14'), dated('2026-12-14')]
    edges = [relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression'), relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression')]
    _, state = verified_state(candidates, '2026-12-11 and 2026-12-14', edges)
    result = GroupedConflictProcessor().process(state)
    assert [a.publication_resolution.status for a in result.actions] == ['unresolved'] * 3
    assert [a.independent_temporal.resolution.resolved_date for a in result.actions] == ['2026-12-11', '2026-12-14', '2026-12-14']
    assert all(a.publication_resolution.source_segment_ids == ('seg-a1',) for a in result.actions)
    assert all('conflicting_statements' in a.review_reasons and 'temporal_unresolved' in a.review_reasons for a in result.actions)
    assert len(result.relationships) == 2
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, actions=result.actions[:-1])
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('field,values', [('priority', ('High', 'Low')), ('context', ('meeting online', 'meeting onsite'))])
def test_optional_conflict_clears_both(field, values):
    a, b = action('first'), action('second')
    a[field], b[field] = values
    edge = relation('conflict', f'actions[0].{field}', f'actions[1].{field}')
    _, state = verified_state([a, b], 'meeting', [edge])
    result = GroupedConflictProcessor().process(state)
    assert all(getattr(item, field) is None for item in result.actions)
    assert all('conflicting_statements' in item.review_reasons for item in result.actions)


def test_owner_in_mandatory_core_is_not_cleared():
    a, b = action('Nam completes work'), action('other')
    a['owner'], b['owner'] = 'Nam', 'Lan'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    _, state = verified_state([a, b], 'meeting', [edge])
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_equal_dates_do_not_cause_downgrade():
    candidates = [dated('2026-12-11'), dated('2026-12-11')]
    edge = relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state(candidates, '2026-12-11', [edge])
    result = GroupedConflictProcessor().process(state)
    assert [a.publication_resolution.resolved_date for a in result.actions] == ['2026-12-11', '2026-12-11']


def test_explicit_conflict_equal_dates_does_not_disappear():
    candidates = [dated('2026-12-11'), dated('2026-12-11')]
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state(candidates, '2026-12-11', [relation('same_temporal_target', *pair), relation('conflict', *pair)])
    result = GroupedConflictProcessor().process(state)
    assert all(item.raw_due_expression is None for item in result.actions)
    assert all('conflicting_statements' in item.review_reasons for item in result.actions)


def test_pending_invalid_raw_does_not_become_publication_evidence():
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', [relation('conflict', *pair)])
    result = GroupedConflictProcessor().process(state)
    assert all(item.raw_due_expression is None for item in result.actions)
    assert all(item.publication_resolution is None for item in result.actions)
    assert state.actions[0].pending_relationships
    assert result.actions[0].resolved_pending_relationships == state.actions[0].pending_relationships


def test_original_empty_actions_remain_empty():
    _, state = verified_state([], 'meeting', [])
    result = GroupedConflictProcessor().process(state)
    assert result.actions == result.eligible_target_ids == result.dispositions == ()
    assert result.safeguarded.verified_empty_actions


def test_rejected_candidate_cannot_authorize_pending_raw_removal():
    candidates = [dated('Friday'), dated('Thứ Sáu'), action('other')]
    edge = relation('conflict', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state(candidates, 'Thứ Sáu', [edge], {'actions[1].task': {'status': 'unsupported', 'reason': None}})
    result = GroupedConflictProcessor().process(state)
    assert result.eligible_target_ids == ('actions[2]',)
    assert [(d.target_id, d.cause) for d in result.dispositions] == [('actions[0]', 'raw_evidence_invalid'), ('actions[1]', 'mandatory_not_supported')]


@pytest.mark.parametrize('left,right,expected', [
    ('2026-12-11', 'từ 2026-12-10 đến 2026-12-13', ('exact_date', 'date_range')),
    ('2026-12-08', 'từ 2026-12-10 đến 2026-12-13', ('unresolved', 'unresolved')),
    ('từ 2026-12-10 đến 2026-12-13', 'từ 2026-12-12 đến 2026-12-15', ('date_range', 'date_range')),
    ('từ 2026-12-01 đến 2026-12-03', 'từ 2026-12-12 đến 2026-12-15', ('unresolved', 'unresolved')),
    ('Trước thứ Sáu', '2026-12-11', ('unresolved', 'exact_date')),
])
def test_closed_interval_consistency(left, right, expected):
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([dated(left), dated(right)], left + ' / ' + right, [relation('same_temporal_target', *pair)])
    result = GroupedConflictProcessor().process(state)
    assert tuple(item.publication_resolution.status for item in result.actions) == expected
    if expected == ('unresolved', 'unresolved'):
        assert all('date_range_needs_confirmation' not in item.temporal_review_reasons for item in result.actions)
        assert all('conflicting_statements' in item.temporal_review_reasons for item in result.actions)


def test_edge_permutations_preserve_snapshot_outcomes():
    candidates = [dated('2026-12-11'), dated('2026-12-14'), dated('2026-12-14')]
    edges = [relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression'), relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression')]
    results = []
    for order in (edges, list(reversed(edges))):
        _, state = verified_state(candidates, '2026-12-11 / 2026-12-14', order)
        result = GroupedConflictProcessor().process(state)
        results.append([(a.publication_resolution, a.review_reasons) for a in result.actions])
    assert results[0] == results[1]
    assert [item[0].status for item in results[0]] == ['unresolved'] * 3


def test_downgrade_preserves_independent_context_union():
    first = dated('Ngày 15')
    first['source_segment_ids'] = ['seg-a1', 'seg-a2']
    first['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a2']}
    second = dated('2026-12-11')
    edge = relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([first, second], 'Ngày 15 / 2026-12-11', [edge])
    result = GroupedConflictProcessor().process(state)
    assert result.actions[0].independent_temporal.resolution.resolved_date == '2026-12-15'
    assert result.actions[0].independent_temporal.resolution.source_segment_ids == ('seg-a1', 'seg-a2')
    assert result.actions[0].publication_resolution.source_segment_ids == ('seg-a1',)
    assert result.actions[0].publication_resolution.status == 'unresolved'


def test_mutated_downgraded_sources_and_reasons_are_internal():
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([dated('2026-12-11'), dated('2026-12-14')], '2026-12-11 / 2026-12-14', [relation('same_temporal_target', *pair)])
    result = GroupedConflictProcessor().process(state)
    wrong = replace(result.actions[0].publication_resolution, source_segment_ids=('seg-a2',))
    for altered in (replace(result.actions[0], publication_resolution=wrong), replace(result.actions[0], review_reasons=())):
        with pytest.raises(EvidenceVerificationFailure) as error:
            replace(result, actions=(altered, *result.actions[1:]))
        assert error.value.code == 'INTERNAL_ERROR'


def test_pending_raw_rejection_cannot_leave_original_nonempty_actions_empty():
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', [relation('conflict', *pair)], {'actions[1].task': {'status': 'unsupported', 'reason': None}})
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_conflict_output_is_not_public_response():
    from app.services.response_builder import ResponseBuilder
    from app.services.validation_models import ResponseConstructionFailure
    _, state = verified_state([action('work')], 'meeting', [])
    result = GroupedConflictProcessor().process(state)
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder().build(result)


def test_already_cleared_endpoint_does_not_clear_other_value():
    a, b = action('first'), action('second')
    a['owner'], b['owner'] = 'Nam', 'Lan'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    _, state = verified_state([a, b], 'meeting', [edge], {'actions[0].owner': {'status': 'unsupported', 'reason': None}})
    result = GroupedConflictProcessor().process(state)
    assert [item.owner for item in result.actions] == [None, 'Lan']


def test_cross_attempt_substitution_is_internal():
    _, first = verified_state([action('work')], 'meeting', [])
    _, other = verified_state([action('work')], 'meeting', [])
    result = GroupedConflictProcessor().process(first)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, safeguarded=other)
    assert error.value.code == 'INTERNAL_ERROR'


def test_cleared_endpoint_still_present_in_other_core_fails_closed():
    a, b = action('first'), action('Nam performs second task')
    a['owner'], b['owner'] = 'Nam', 'Lan'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    _, state = verified_state([a, b], 'meeting', [edge], {'actions[0].owner': {'status': 'unsupported', 'reason': None}})
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_unsafe_multi_edge_plan_returns_no_partial_state():
    candidates = [dated('2026-12-11'), dated('2026-12-14'), dated('2026-12-14')]
    candidates[2]['task'] = 'Deadline is 2026-12-14'
    edges = [relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[1].raw_due_expression'), relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression')]
    _, state = verified_state(candidates, '2026-12-11 / 2026-12-14', edges)
    before = tuple(a.temporal.resolution for a in state.actions)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'
    assert tuple(a.temporal.resolution for a in state.actions) == before
    assert [item.status for item in before] == ['exact_date'] * 3


def test_duplicate_edges_are_preserved_without_suppression():
    edge = relation('duplicate', 'actions[0].task', 'actions[1].task')
    _, state = verified_state([action('first'), action('second')], 'meeting', [edge])
    result = GroupedConflictProcessor().process(state)
    assert result.eligible_target_ids == ('actions[0]', 'actions[1]')
    assert result.dispositions == ()
    assert result.relationships == state.relationships


def test_owner_conflict_clearing_adds_unmapped_speaker_review():
    import asyncio
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from test_grouped_execution import request
    from test_grouped_safeguards import Scripted
    a, b = action('first'), action('second')
    a['owner'], b['owner'] = 'Nam', 'Lan'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    provider = Scripted([a, b], {}, [edge])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    req = request(['action_items'], 'meeting')
    req.transcript.segments[0].speaker_id = 'speaker-unmapped'
    verified = asyncio.run(coordinator.run(req))
    mandatory = GroupedMandatoryPublicationProcessor().process(verified)
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    result = GroupedConflictProcessor().process(state)
    assert all(item.review_reasons == ('owner_unconfirmed', 'conflicting_statements', 'speaker_unmapped') for item in result.actions)


def test_altered_pending_input_cannot_validate_processed_state():
    pair = ('actions[0].raw_due_expression', 'actions[1].raw_due_expression')
    _, state = verified_state([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', [relation('conflict', *pair)])
    result = GroupedConflictProcessor().process(state)
    object.__setattr__(state.actions[0], 'pending_relationships', ())
    with pytest.raises(EvidenceVerificationFailure) as error:
        result.validate()
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('changed', ['request', 'revision'])
def test_cross_request_and_revision_substitution_is_internal(changed):
    import asyncio
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from test_grouped_execution import request
    from test_grouped_safeguards import Scripted
    _, state = verified_state([action('work')], 'meeting', [])
    result = GroupedConflictProcessor().process(state)
    req = request(['action_items'], 'meeting', revision='different-revision' if changed == 'revision' else None)
    if changed == 'request':
        req.request_id = 'different-request'
    provider = Scripted([action('work')], {})
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    other = asyncio.run(coordinator.run(req))
    other_state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(GroupedMandatoryPublicationProcessor().process(other))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, safeguarded=other_state)
    assert error.value.code == 'INTERNAL_ERROR'



def test_cleared_assertion_surviving_in_other_optional_field_fails():
    a, b = action('first'), action('second')
    a['owner'] = b['owner'] = 'Nam'
    edge = relation('conflict', 'actions[0].owner', 'actions[1].owner')
    _, state = verified_state([a, b], 'meeting', [edge], {'actions[0].owner': {'status': 'unsupported', 'reason': None}})
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'
