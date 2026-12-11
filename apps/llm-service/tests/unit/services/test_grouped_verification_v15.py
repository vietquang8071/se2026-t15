import pytest
from test_grouped_execution_models import result
from app.schemas.verification import EvidenceVerificationOutputV15
from app.services.grouped_verification_models import validate_v15_output
from app.services.validation_models import EvidenceVerificationFailure


def check(claim_id, status='supported', reason=None, reference_kind=None, temporal_orientation=None):
    return {'claim_id': claim_id, 'status': status, 'reason': reason, 'reference_kind': reference_kind, 'temporal_orientation': temporal_orientation}


def test_coverage_canonicalizes_checks_and_rejects_duplicates():
    extraction = result()
    claims = extraction.source_validated.claims
    checks = [check(c.claim_id) for c in reversed(claims)]
    output = EvidenceVerificationOutputV15.model_validate({'checks': checks, 'relationships': []})
    state = validate_v15_output(extraction, output)
    assert [v.claim.claim_id for v in state.verdicts] == [c.claim_id for c in claims]
    output.checks.append(output.checks[0])
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'

from dataclasses import replace
from app.services.grouped_claims import (GroupedClaimIdentity, ABSENCE_PROPOSITION,
    DECISION_ACTIVE_STATE_PROPOSITION, ISSUE_UNRESOLVED_STATE_PROPOSITION)
from app.services.grouped_verification_models import _verdict_rule
from app.schemas.verification import VerificationCheckV15


def claim(module, kind):
    if module == 'meeting_summary':
        target = 'summary' if kind == 'overview' else 'summary.key_topics[0]'
        name = 'summary.overview' if kind == 'overview' else target
    elif kind == 'absence':
        target, name = {'decision_log': ('decisions', 'decisions.absence'),
                        'open_issues': ('issues', 'issues.absence')}.get(module, ('actions', 'actions.absence'))
    elif module == 'decision_log':
        target, name = 'decisions[0]', f'decisions[0].{kind}'
    elif module == 'open_issues':
        target, name = 'issues[0]', f'issues[0].{kind}'
    else:
        target, name = 'actions[0]', f'actions[0].{kind}'
    content = (ABSENCE_PROPOSITION if kind == 'absence' else
               DECISION_ACTIVE_STATE_PROPOSITION if kind == 'active_state' and module == 'decision_log' else
               ISSUE_UNRESOLVED_STATE_PROPOSITION if kind == 'unresolved_state' and module == 'open_issues' else 'content')
    return GroupedClaimIdentity('request', 'revision', name, target, module, kind, content,
                                () if kind == 'absence' else ('seg',))


@pytest.mark.parametrize('module,kind,status,reason,valid', [
    ('action_items','task','unsupported','completed',True), ('action_items','task','unsupported','cancelled',True),
    ('action_items','task','unsupported','not_qualified',True), ('action_items','task','unsupported','resolved',False),
    ('action_items','owner','unsupported','completed',False), ('meeting_summary','overview','uncertain','dependency_only',False),
    ('action_items','raw_due_expression','uncertain','conflicting_deadlines',True),
    ('action_items','temporal_context','uncertain','conditional_only',False),
    ('action_items','absence','unsupported',None,True), ('action_items','absence','unsupported','negated',False),
    ('decision_log','active_state','unsupported','not_qualified',True),
    ('decision_log','active_state','unsupported','completed',False),
    ('decision_log','decision','unsupported','resolved',False),
    ('decision_log','absence','uncertain','insufficient_context',True),
    ('decision_log','absence','unsupported',None,True),
])
def test_claim_reason_matrix(module,kind,status,reason,valid):
    c = claim(module,kind)
    temporal = kind == 'raw_due_expression'
    verdict = VerificationCheckV15.model_validate(check(c.claim_id,status,reason,'unknown' if temporal else None,'unknown' if temporal else None))
    if valid:
        _verdict_rule(c, verdict)
    else:
        with pytest.raises(ValueError):
            _verdict_rule(c, verdict)


@pytest.mark.parametrize('reference', ['meeting_anchor','other_reference','unknown'])
@pytest.mark.parametrize('orientation', ['future','present','past','unknown'])
def test_temporal_values_are_required_and_accepted(reference, orientation):
    c = claim('action_items','raw_due_expression')
    _verdict_rule(c, VerificationCheckV15.model_validate(check(c.claim_id,'unsupported',None,reference,orientation)))
    with pytest.raises(ValueError):
        _verdict_rule(c, VerificationCheckV15.model_validate(check(c.claim_id,'supported',None,reference,None)))


def test_state_detects_replacement_and_mutation():
    extraction = result()
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    state = validate_v15_output(extraction, output)
    output.checks[0].status = 'unsupported'
    assert state.verdicts[0].status == 'supported'
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, extraction=result())
    assert error.value.code == 'INTERNAL_ERROR'
    object.__setattr__(state.verdicts[0], 'status', 'unsupported')
    with pytest.raises(EvidenceVerificationFailure) as error:
        state.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_state_rejects_changed_extraction_provider_with_same_attempt():
    from test_grouped_execution_models import metadata
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    state = validate_v15_output(extraction, output)
    group, = extraction.executed_groups
    other = metadata(extraction.plan, 'group_a', group.source_validated, context=group.metadata.context, provider='other')
    altered = replace(extraction, executed_groups=(replace(group, metadata=other),))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, extraction=altered)
    assert error.value.code == 'INTERNAL_ERROR'


def extraction_with_two_actions():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult
    plan = prepare(('action_items',))
    def action(task, owner):
        return {'task': task, 'owner': owner, 'raw_due_expression': 'Friday', 'priority': None, 'context': None,
                'source_segment_ids': ['seg-a1'], 'temporal_source_segment_ids': ['seg-a1'], 'temporal_context_candidate': None}
    candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None,
                                                 'action_items': [action('one','Lan'), action('two','Minh')]})
    group = GroupedSourceValidator().validate(plan, 'group_a', candidate)
    aggregate = GroupedSourceAggregator().aggregate(plan, group, None)
    return GroupedExecutionResult(aggregate, (ExecutedExtractionGroup(group, metadata(plan, 'group_a', group)),), START + timedelta(seconds=4))


def extraction_with_two_decisions():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult

    plan = prepare(('decision_log',))
    candidates = [
        {'decision': 'Use PostgreSQL for MVP', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['seg-a1']},
        {'decision': 'Keep production database unchanged', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['seg-a2']},
    ]
    group = GroupedSourceValidator().validate(plan, 'group_a', GroupACandidate.model_validate(
        {'decision_log': candidates, 'open_issues': None, 'action_items': None}))
    aggregate = GroupedSourceAggregator().aggregate(plan, group, None)
    return GroupedExecutionResult(aggregate, (ExecutedExtractionGroup(group, metadata(plan, 'group_a', group)),), START + timedelta(seconds=4))


def extraction_with_two_issues():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult
    plan = prepare(('open_issues',))
    def issue(question):
        return {'issue_or_question': question, 'raised_by': None, 'blocker_severity': None,
                'source_segment_ids': ['seg-a1']}
    group = GroupedSourceValidator().validate(plan, 'group_a', GroupACandidate.model_validate(
        {'decision_log': None, 'open_issues': [issue('database timeout'), issue('export failure')], 'action_items': None}))
    aggregate = GroupedSourceAggregator().aggregate(plan, group, None)
    return GroupedExecutionResult(aggregate, (ExecutedExtractionGroup(group, metadata(plan, 'group_a', group)),), START + timedelta(seconds=4))


def make_output(extraction, relationships):
    checks = []
    for c in extraction.source_validated.claims:
        temporal = c.claim_type == 'raw_due_expression'
        checks.append(check(c.claim_id, reference_kind='unknown' if temporal else None, temporal_orientation='unknown' if temporal else None))
    return EvidenceVerificationOutputV15.model_validate({'checks': checks, 'relationships': relationships})


def relation(kind, a, b):
    return {'kind': kind, 'left_claim_id': a, 'right_claim_id': b}


def test_relationship_order_is_canonical_and_no_transitive_inference():
    extraction = extraction_with_two_actions()
    relations = [relation('conflict','actions[1].owner','actions[0].owner'), relation('duplicate','actions[1].task','actions[0].task'),
                 relation('conflict','actions[1].raw_due_expression','actions[0].raw_due_expression'),
                 relation('same_temporal_target','actions[0].raw_due_expression','actions[1].raw_due_expression')]
    a = validate_v15_output(extraction, make_output(extraction, relations))
    b = validate_v15_output(extraction, make_output(extraction, list(reversed(relations))))
    assert a.relationships == b.relationships
    assert [r.kind for r in a.relationships] == ['duplicate','same_temporal_target','conflict','conflict']
    assert len(a.relationships) == 4


def test_decision_duplicate_and_conflict_relationships_use_canonical_core_claims():
    extraction = extraction_with_two_decisions()
    duplicate = validate_v15_output(extraction, make_output(extraction, [
        relation('duplicate', 'decisions[1].decision', 'decisions[0].decision')]))
    assert [(item.kind, item.left_claim_id, item.right_claim_id) for item in duplicate.relationships] == [
        ('duplicate', 'decisions[0].decision', 'decisions[1].decision')]

    conflict = validate_v15_output(extraction, make_output(extraction, [
        relation('conflict', 'decisions[0].active_state', 'decisions[1].decision')]))
    assert len(conflict.relationships) == 1
    for invalid in (
        relation('duplicate', 'decisions[0].active_state', 'decisions[1].active_state'),
        relation('same_temporal_target', 'decisions[0].decision', 'decisions[1].decision'),
        relation('duplicate', 'decisions[0].decision', 'decisions.absence'),
    ):
        with pytest.raises(EvidenceVerificationFailure) as error:
            validate_v15_output(extraction, make_output(extraction, [invalid]))
        assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_issue_duplicate_and_conflict_relationships_use_canonical_core_claims():
    extraction = extraction_with_two_issues()
    duplicate = validate_v15_output(extraction, make_output(extraction, [
        relation('duplicate', 'issues[1].issue_or_question', 'issues[0].issue_or_question')]))
    assert [(item.kind, item.left_claim_id, item.right_claim_id) for item in duplicate.relationships] == [
        ('duplicate', 'issues[0].issue_or_question', 'issues[1].issue_or_question')]
    conflict = validate_v15_output(extraction, make_output(extraction, [
        relation('conflict', 'issues[0].unresolved_state', 'issues[1].issue_or_question')]))
    assert len(conflict.relationships) == 1
    for invalid in (
        relation('duplicate', 'issues[0].unresolved_state', 'issues[1].unresolved_state'),
        relation('duplicate', 'issues[0].issue_or_question', 'issues.absence'),
        relation('duplicate', 'issues[0].issue_or_question', 'actions[0].task'),
    ):
        with pytest.raises(EvidenceVerificationFailure) as error:
            validate_v15_output(extraction, make_output(extraction, [invalid]))
        assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


@pytest.mark.parametrize('relations', [
    [relation('duplicate','actions[0].task','actions[1].task'), relation('duplicate','actions[1].task','actions[0].task')],
    [relation('duplicate','actions[0].task','actions[1].task'), relation('conflict','actions[1].task','actions[0].task')],
    [relation('duplicate','actions[0].owner','actions[1].owner')],
    [relation('same_temporal_target','actions[0].owner','actions[1].raw_due_expression')],
    [relation('conflict','actions[0].owner','actions[1].task')],
    [relation('conflict','actions[0].task','unknown')],
    [relation('conflict','actions[0].task','actions[0].task')],
])
def test_invalid_relationships_fail_closed(relations):
    extraction = extraction_with_two_actions()
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, make_output(extraction, relations))
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_relationship_with_unsupported_endpoint_is_preserved():
    extraction = extraction_with_two_actions()
    output = make_output(extraction, [relation('duplicate','actions[0].task','actions[1].task')])
    output.checks[0].status = 'unsupported'
    state = validate_v15_output(extraction, output)
    assert len(state.relationships) == 1 and state.verdicts[0].status == 'unsupported'


def test_unexpected_nested_unchecked_field_rejected():
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    output.checks[0].__dict__['sensitive'] = 'secret'
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT' and 'secret' not in str(error.value)


@pytest.mark.parametrize('module,kind,uncertain,unsupported', [
    ('meeting_summary','overview', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('meeting_summary','key_topic', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('action_items','task', {'insufficient_context','conflicting_statements','conditional_only'}, {'negated','superseded','not_qualified','conditional_only','cancelled','completed'}),
    ('action_items','owner', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('action_items','priority', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('action_items','context', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('action_items','raw_due_expression', {'insufficient_context','conflicting_deadlines','conditional_only','dependency_only'}, {'negated','superseded','conditional_only','dependency_only'}),
    ('action_items','temporal_context', {'insufficient_context','conflicting_deadlines'}, {'negated','superseded'}),
    ('action_items','absence', {'insufficient_context'}, set()),
    ('decision_log','decision', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('decision_log','active_state', {'insufficient_context','conflicting_statements','conditional_only'}, {'negated','superseded','not_qualified','conditional_only'}),
    ('decision_log','rationale', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('decision_log','alternatives_considered', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('decision_log','absence', {'insufficient_context'}, set()),
    ('open_issues','issue_or_question', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('open_issues','unresolved_state', {'insufficient_context','conflicting_statements','conditional_only'}, {'negated','superseded','not_qualified','conditional_only','resolved'}),
    ('open_issues','raised_by', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('open_issues','blocker_severity', {'insufficient_context','conflicting_statements'}, {'negated','superseded'}),
    ('open_issues','absence', {'insufficient_context'}, set()),
])
@pytest.mark.parametrize('status', ['supported','uncertain','unsupported'])
@pytest.mark.parametrize('reason', [None,'conditional_only','dependency_only','negated','superseded','conflicting_deadlines','insufficient_context','conflicting_statements','not_qualified','resolved','cancelled','completed'])
def test_current_claim_policy_all_status_reason_pairs(module, kind, uncertain, unsupported, status, reason):
    c = claim(module, kind)
    expected = reason is None or (status == 'uncertain' and reason in uncertain) or (status == 'unsupported' and reason in unsupported)
    temporal = kind == 'raw_due_expression'
    try:
        checked = VerificationCheckV15.model_validate(check(c.claim_id, status, reason, 'unknown' if temporal else None, 'unknown' if temporal else None))
        _verdict_rule(c, checked)
        actual = True
    except ValueError:
        actual = False
    assert actual == expected


def test_full_conflict_family_allowlist_independent_fixture():
    from types import SimpleNamespace
    from app.services.grouped_verification_models import _relationship_rule
    members = {'N': ('meeting_summary','overview'), 'N_rationale': ('decision_log','rationale'),
               'N_alternatives': ('decision_log','alternatives_considered'), 'B': ('action_items','task'),
               'B_decision': ('decision_log','decision'), 'B_active': ('decision_log','active_state'),
               'R': ('action_items','owner'), 'I': ('open_issues','raised_by'),
               'P': ('action_items','priority'), 'S': ('open_issues','blocker_severity'),
               'E': ('action_items','raw_due_expression'), 'C': ('action_items','temporal_context')}
    allowed = {'NN','NB','NR','NI','NP','NS','NE','NC','BB','RR','II','PP','SS','EE','EC','CC'}
    for identity1, pair1 in members.items():
        for identity2, pair2 in members.items():
            family1, family2 = identity1[0], identity2[0]
            left = SimpleNamespace(module=pair1[0], claim_type=pair1[1], claim_id='left', target_id='same')
            right = SimpleNamespace(module=pair2[0], claim_type=pair2[1], claim_id='right', target_id='same')
            expected = family1+family2 in allowed or family2+family1 in allowed
            try:
                _relationship_rule('conflict', left, right)
                actual = True
            except ValueError:
                actual = False
            assert actual == expected, (identity1, identity2)


@pytest.mark.parametrize('modification', ['missing','duplicate','unknown','source_invalid','unrequested','optional'])
def test_inventory_coverage_failures_are_invalid_output(modification):
    extraction = extraction_with_two_actions()
    output = make_output(extraction, [])
    if modification == 'missing':
        output.checks.pop()
    elif modification == 'duplicate':
        output.checks.append(output.checks[0].model_copy(deep=True))
    else:
        identifier = {'unknown':'other', 'source_invalid':'actions[8].task', 'unrequested':'summary.overview', 'optional':'actions[0].priority'}[modification]
        output.checks.append(VerificationCheckV15.model_validate(check(identifier)))
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_non_temporal_claim_cannot_carry_temporal_metadata():
    extraction = extraction_with_two_actions()
    output = make_output(extraction, [])
    output.checks[0].reference_kind = 'unknown'
    output.checks[0].temporal_orientation = 'unknown'
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_mutated_trusted_extraction_and_mutable_state_collections_are_internal_errors():
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    state = validate_v15_output(extraction, output)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, verdicts=list(state.verdicts))
    assert error.value.code == 'INTERNAL_ERROR'
    object.__setattr__(extraction.source_validated, 'original_targets', ('incorrect',))
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INTERNAL_ERROR'


def test_wrong_relationship_and_unknown_inputs_do_not_leak_private_content():
    extraction = extraction_with_two_actions()
    output = make_output(extraction, [relation('conflict','actions[0].task','sensitive sentinel')])
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert 'sensitive sentinel' not in str(error.value) + repr(error.value)


@pytest.mark.parametrize('modules', [('action_items',), ('meeting_summary',), ('action_items','meeting_summary')])
def test_exact_coverage_for_each_supported_composition(modules):
    extraction = result(modules)
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in reversed(extraction.source_validated.claims)], 'relationships': []})
    state = validate_v15_output(extraction, output)
    assert tuple(v.claim.claim_id for v in state.verdicts) == tuple(c.claim_id for c in extraction.source_validated.claims)


def test_absence_verdict_is_valid_structurally_without_publication_decision():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult
    plan = prepare(('action_items',))
    candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': []})
    group = GroupedSourceValidator().validate(plan, 'group_a', candidate)
    extraction = GroupedExecutionResult(GroupedSourceAggregator().aggregate(plan, group, None),
                    (ExecutedExtractionGroup(group, metadata(plan, 'group_a', group)),), START + timedelta(seconds=4))
    for status in ('supported', 'uncertain', 'unsupported'):
        output = EvidenceVerificationOutputV15.model_validate({'checks': [check('actions.absence',status)], 'relationships': []})
        assert validate_v15_output(extraction, output).verdicts[0].status == status


def test_untrusted_direct_entry_repr_hides_arbitrary_fields():
    from app.services.grouped_verification_models import VerificationVerdictV15, ValidatedVerificationRelationship
    verdict = VerificationVerdictV15(claim('action_items','task'), 'private sentinel', None, None, None)
    relation = ValidatedVerificationRelationship('private sentinel', 'left', 'right')
    assert 'private sentinel' not in repr(verdict) + repr(relation)


def test_unchecked_string_subclass_mutation_is_rejected():
    class MutableIdentity(str):
        pass
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    output.checks[0].status = MutableIdentity('supported')
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_unknown_typed_family_fails_closed():
    from types import SimpleNamespace
    candidate = SimpleNamespace(module='action_items', claim_type='active_state')
    with pytest.raises(ValueError):
        _verdict_rule(candidate, VerificationCheckV15.model_validate(check('x')))


def test_future_lifecycle_pairs_are_exact():
    from types import SimpleNamespace
    for module, kind, reason, valid in [
        ('decision_log', 'active_state', 'not_qualified', True),
        ('decision_log', 'active_state', 'completed', False),
        ('open_issues', 'unresolved_state', 'resolved', True),
        ('follow_up_items', 'active_state', 'completed', False),
        ('timeline_events', 'event_state', 'completed', False),
        ('timeline_events', 'event_state', 'cancelled', False),
    ]:
        candidate = SimpleNamespace(module=module, claim_type=kind)
        v = VerificationCheckV15.model_validate(check('x', 'unsupported', reason))
        if valid:
            _verdict_rule(candidate, v)
        else:
            with pytest.raises(ValueError):
                _verdict_rule(candidate, v)


def test_same_attempt_different_candidate_content_cannot_replace_extraction():
    from test_grouped_execution_models import source, metadata
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    state = validate_v15_output(extraction, output)
    plan = extraction.plan
    altered_group = source(plan, 'group_a', task='different candidate')
    same_context = extraction.executed_groups[0].metadata.context
    altered = replace(extraction,
        source_validated=GroupedSourceAggregator().aggregate(plan, altered_group, None),
        executed_groups=(ExecutedExtractionGroup(altered_group, metadata(plan, 'group_a', altered_group, context=same_context)),))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, extraction=altered)
    assert error.value.code == 'INTERNAL_ERROR'


def test_summary_topic_duplicate_uses_original_topic_ids():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupBCandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult
    plan = prepare(('meeting_summary',))
    topics = [{'topic': name, 'brief_discussion': 'discussion', 'source_segment_ids': [sid]} for name, sid in [('first','seg-a1'), ('bad','missing'), ('third','seg-a2')]]
    candidate = GroupBCandidate.model_validate({'meeting_summary': {'overview': 'overview', 'source_segment_ids': ['seg-a1'], 'key_topics': topics}})
    group = GroupedSourceValidator().validate(plan, 'group_b', candidate)
    extraction = GroupedExecutionResult(GroupedSourceAggregator().aggregate(plan, None, group),
                    (ExecutedExtractionGroup(group, metadata(plan, 'group_b', group)),), START + timedelta(seconds=4))
    output = make_output(extraction, [relation('duplicate', 'summary.key_topics[2]', 'summary.key_topics[0]')])
    state = validate_v15_output(extraction, output)
    assert [v.claim.claim_id for v in state.verdicts] == ['summary.overview', 'summary.key_topics[0]', 'summary.key_topics[2]']
    assert (state.relationships[0].left_claim_id, state.relationships[0].right_claim_id) == ('summary.key_topics[0]', 'summary.key_topics[2]')
    invalid = make_output(extraction, [relation('conflict', 'summary.overview', 'summary.key_topics[1]')])
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, invalid)
    assert error.value.code == 'INVALID_STRUCTURED_OUTPUT'


def test_extreme_corrupt_trusted_numbers_are_sanitized_as_internal():
    extraction = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in extraction.source_validated.claims], 'relationships': []})
    object.__setattr__(extraction.executed_groups[0].metadata.effective_settings, 'provider_timeout_seconds', 10 ** 1000)
    with pytest.raises(EvidenceVerificationFailure) as error:
        validate_v15_output(extraction, output)
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('change', [lambda d: d.update(request_id='other'), lambda d: d['transcript'].update(revision_id='other'), lambda d: d['transcript']['segments'][0].update(text='different transcript')])
def test_changed_request_cannot_replace_bound_execution_even_with_same_attempt(change):
    from test_grouped_execution_models import prepare, source, metadata
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup
    original = result(('action_items',))
    output = EvidenceVerificationOutputV15.model_validate({'checks': [check(c.claim_id) for c in original.source_validated.claims], 'relationships': []})
    state = validate_v15_output(original, output)
    changed_plan = prepare(('action_items',), change)
    changed_context = replace(original.executed_groups[0].metadata.context, plan=changed_plan)
    changed_group = source(changed_plan, 'group_a')
    changed_result = replace(original,
        source_validated=GroupedSourceAggregator().aggregate(changed_plan, changed_group, None),
        executed_groups=(ExecutedExtractionGroup(changed_group, metadata(changed_plan, 'group_a', changed_group, context=changed_context)),))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, extraction=changed_result)
    assert error.value.code == 'INTERNAL_ERROR'


def test_duplicate_relationships_do_not_infer_transitive_edges():
    from test_grouped_execution_models import prepare, metadata, START
    from datetime import timedelta
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_source_validation import GroupedSourceValidator
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_execution_models import ExecutedExtractionGroup, GroupedExecutionResult
    plan = prepare(('action_items',))
    def action(task):
        return {'task': task, 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None,
                'source_segment_ids': ['seg-a1'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}
    candidate = GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': [action('a'), action('b'), action('c')]})
    group = GroupedSourceValidator().validate(plan, 'group_a', candidate)
    extraction = GroupedExecutionResult(GroupedSourceAggregator().aggregate(plan, group, None),
                    (ExecutedExtractionGroup(group, metadata(plan, 'group_a', group)),), START + timedelta(seconds=4))
    output = make_output(extraction, [relation('duplicate', 'actions[0].task', 'actions[1].task'), relation('duplicate', 'actions[1].task', 'actions[2].task')])
    state = validate_v15_output(extraction, output)
    assert [(r.left_claim_id, r.right_claim_id) for r in state.relationships] == [
        ('actions[0].task', 'actions[1].task'), ('actions[1].task', 'actions[2].task')]
