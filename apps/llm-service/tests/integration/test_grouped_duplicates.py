from dataclasses import replace

import pytest

from app.services.grouped_conflicts import GroupedConflictProcessor
from app.services.grouped_duplicates import GroupedDuplicateProcessor
from app.services.validation_models import EvidenceVerificationFailure
from test_grouped_execution import action
from test_grouped_conflicts import relation, verified_state
from test_grouped_safeguards import decision, issue


def processed(candidates, edges, statuses=None):
    provider, state = verified_state(candidates, 'meeting', edges, statuses)
    return provider, GroupedConflictProcessor().process(state)


def duplicate(i, j):
    return relation('duplicate', f'actions[{i}].task', f'actions[{j}].task')


def decision_duplicate(i, j):
    return relation('duplicate', f'decisions[{i}].decision', f'decisions[{j}].decision')


def issue_duplicate(i, j):
    return relation('duplicate', f'issues[{i}].issue_or_question', f'issues[{j}].issue_or_question')


def issue_processed(issues, edges, statuses=None):
    provider, safeguarded = verified_state([], 'meeting', edges, statuses,
        modules=['open_issues'], issues=issues)
    return provider, GroupedConflictProcessor().process(safeguarded)


def test_direct_duplicate_selects_one_and_preserves_original():
    provider, state = processed([action('first wording'), action('different wording')], [duplicate(0, 1)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]',)
    assert [(p.suppressed_target_id, p.representative_target_id) for p in result.duplicate_mappings] == [('actions[1]', 'actions[0]')]
    assert len(provider.calls) == 2
    assert state.eligible_target_ids == ('actions[0]', 'actions[1]')
    result.validate()
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, survivor_target_ids=('actions[1]',))
    assert error.value.code == 'INTERNAL_ERROR'


def test_decision_duplicate_keeps_supported_rationale_and_direct_provenance():
    richer, leaner = decision(), decision()
    leaner['rationale'] = None
    _, state = verified_state([], 'meeting', [decision_duplicate(0, 1)], decisions=[richer, leaner])
    result = GroupedDuplicateProcessor().process(GroupedConflictProcessor().process(state))
    assert result.survivor_target_ids == ('decisions[0]',)
    assert [(item.suppressed_target_id, item.representative_target_id) for item in result.duplicate_mappings] == [
        ('decisions[1]', 'decisions[0]')]


def test_issue_duplicate_preserves_supported_attribution_and_severity():
    richer = issue(raised_by='Lan', blocker_severity='High')
    leaner = issue()
    _, state = issue_processed([richer, leaner], [issue_duplicate(0, 1)])

    result = GroupedDuplicateProcessor().process(state)

    assert result.survivor_target_ids == ('issues[0]',)
    assert [(item.suppressed_target_id, item.representative_target_id) for item in result.duplicate_mappings] == [
        ('issues[1]', 'issues[0]')]


@pytest.mark.parametrize('fields', [
    ({'raised_by': 'Lan'}, {'blocker_severity': 'High'}),
    ({'blocker_severity': 'High'}, {'raised_by': 'Lan'}),
])
def test_issue_duplicate_does_not_merge_complementary_optional_information(fields):
    a, b = issue(**fields[0]), issue(**fields[1])
    _, state = issue_processed([a, b], [issue_duplicate(0, 1)])

    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)

    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_uncertain_issue_attribution_cannot_be_replaced_by_supported_value():
    candidates = [issue(raised_by='Lan'), issue(raised_by='Lan')]
    _, state = issue_processed(candidates, [issue_duplicate(0, 1)], {
        'issues[0].raised_by': {'status': 'uncertain', 'reason': 'insufficient_context'}})

    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)

    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_issue_duplicate_tie_breaks_by_earliest_numeric_source_timestamp():
    later, earlier = issue(), issue()
    later['source_segment_ids'], earlier['source_segment_ids'] = ['seg-a2'], ['seg-a1']
    _, state = issue_processed([later, earlier], [issue_duplicate(0, 1)])

    result = GroupedDuplicateProcessor().process(state)

    assert result.survivor_target_ids == ('issues[1]',)
    assert result.duplicate_mappings[0].suppressed_target_id == 'issues[0]'


def test_decision_duplicates_with_complementary_optional_information_fail_closed():
    a, b = decision(), decision()
    a['alternatives_considered'] = None
    b['rationale'] = None
    _, state = verified_state([], 'meeting', [decision_duplicate(0, 1)], decisions=[a, b])
    processed_state = GroupedConflictProcessor().process(state)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(processed_state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_uncertain_decision_optional_information_cannot_be_discarded():
    a, b = decision(), decision()
    a['rationale'] = None
    statuses = {'decisions[0].alternatives_considered': {'status': 'uncertain', 'reason': 'insufficient_context'}}
    _, state = verified_state([], 'meeting', [decision_duplicate(0, 1)], statuses,
                              decisions=[a, b])
    processed_state = GroupedConflictProcessor().process(state)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(processed_state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_decision_duplicate_preserves_original_indexes_after_source_rejection():
    invalid = decision('invalid')
    invalid['source_segment_ids'] = ['missing']
    late, early = decision('first'), decision('second')
    late['source_segment_ids'], early['source_segment_ids'] = ['seg-a2'], ['seg-a1']
    _, state = verified_state([], 'meeting', [decision_duplicate(1, 2)], decisions=[invalid, late, early])
    result = GroupedDuplicateProcessor().process(GroupedConflictProcessor().process(state))
    assert result.survivor_target_ids == ('decisions[2]',)
    assert [(item.target_id, item.kind) for item in result.dispositions] == [('decisions[0]', 'source_invalid')]
    assert result.duplicate_mappings[0].suppressed_target_id == 'decisions[1]'


def test_chain_requires_direct_central_representative():
    _, state = processed([action('first'), action('second'), action('third')], [duplicate(0, 1), duplicate(1, 2)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[1]',)
    assert [(p.suppressed_target_id, p.representative_target_id) for p in result.duplicate_mappings] == [('actions[0]', 'actions[1]'), ('actions[2]', 'actions[1]')]


def test_complementary_information_fails_closed():
    a, b = action('first'), action('second')
    a['owner'] = 'Nam'
    b['priority'] = 'High'
    _, state = processed([a, b], [duplicate(0, 1)])
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_identical_text_without_edge_is_not_suppressed():
    _, state = processed([action('same'), action('same')], [])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]', 'actions[1]')
    assert result.duplicate_mappings == ()


def test_supported_owner_covers_missing_owner():
    a, b = action('first'), action('second')
    b['owner'] = 'Nam'
    _, state = processed([a, b], [duplicate(0, 1)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[1]',)
    assert result.duplicate_mappings[0].suppressed_target_id == 'actions[0]'


def test_unsupported_owner_can_be_represented_by_supported_owner():
    a, b = action('first'), action('second')
    a['owner'], b['owner'] = 'unconfirmed', 'Nam'
    _, state = processed([a, b], [duplicate(0, 1)], {'actions[0].owner': {'status': 'unsupported', 'reason': None}})
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[1]',)


def test_uncertain_owner_cannot_be_replaced_by_asserted_owner():
    a, b = action('first'), action('second')
    a['owner'], b['owner'] = 'Nam', 'Nam'
    _, state = processed([a, b], [duplicate(0, 1)], {'actions[0].owner': {'status': 'uncertain', 'reason': None}})
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_chain_fails_when_central_candidate_lacks_endpoint_information():
    candidates = [action('first'), action('second'), action('third')]
    candidates[0]['owner'] = 'Nam'
    _, state = processed(candidates, [duplicate(0, 1), duplicate(1, 2)])
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_two_components_and_rejected_endpoint_are_separate():
    edges = [duplicate(0, 1), duplicate(2, 3), duplicate(4, 5)]
    candidates = [action(f'task {i}') for i in range(6)]
    _, state = processed(candidates, edges, {'actions[4].task': {'status': 'unsupported', 'reason': None}})
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]', 'actions[2]', 'actions[5]')
    assert [(m.suppressed_target_id, m.representative_target_id) for m in result.duplicate_mappings] == [('actions[1]', 'actions[0]'), ('actions[3]', 'actions[2]')]
    assert [(d.target_id, d.cause) for d in result.dispositions] == [('actions[4]', 'mandatory_not_supported')]


def test_summary_topics_use_direct_claim_edges():
    import asyncio
    import json
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
    from app.services.temporal_resolver import TemporalResolver
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic
    class TopicProvider(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(result.content)
                data['relationships'] = [relation('duplicate', 'summary.key_topics[0]', 'summary.key_topics[1]')]
                result.content = json.dumps(data)
            return result
    provider = TopicProvider(topics=[topic('one'), topic('two')])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(['meeting_summary'])))
    mandatory = GroupedMandatoryPublicationProcessor().process(verified)
    safeguarded = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    state = GroupedConflictProcessor().process(safeguarded)
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('summary', 'summary.key_topics[0]')
    assert [(m.suppressed_target_id, m.representative_target_id) for m in result.duplicate_mappings] == [('summary.key_topics[1]', 'summary.key_topics[0]')]
    assert len(provider.calls) == 2


def test_summary_duplicate_requires_supported_bound_cores_and_keeps_representative_content():
    import asyncio
    import json
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedPublicationProcessor
    from app.services.temporal_resolver import TemporalResolver
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic

    class TopicProvider(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                payload = json.loads(result.content)
                payload['relationships'] = [relation('duplicate', 'summary.key_topics[0]', 'summary.key_topics[1]')]
                result.content = json.dumps(payload)
            return result

    # The verifier's direct edge attests semantic core equivalence despite different wording.
    provider = TopicProvider(topics=[topic('first wording', 'seg-a2'),
        {'topic': 'Workstream', 'brief_discussion': 'Workstream continues under the approved scope.',
         'source_segment_ids': ['seg-a1']}])
    verified = asyncio.run(create_grouped_verification_orchestrator(Settings(openrouter_model='model'),
        provider=provider, provider_name='fake', model_id='model').run(request(['meeting_summary'])))
    final = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    assert final.retained_target_ids == ('summary', 'summary.key_topics[1]')
    assert [(topic.topic, topic.brief_discussion, topic.source_segment_ids) for topic in final.topics] == [
        ('Workstream', 'Workstream continues under the approved scope.', ('seg-a1',))]
    assert verified.extraction.source_validated.original_candidate.meeting_summary.key_topics[1].brief_discussion == 'Workstream continues under the approved scope.'
    assert len(provider.calls) == 2


def test_unsupported_summary_topic_cannot_be_a_duplicate_representative_or_be_suppressed():
    import asyncio
    import json
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedPublicationProcessor
    from app.services.temporal_resolver import TemporalResolver
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic

    class TopicProvider(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                payload = json.loads(result.content)
                payload['relationships'] = [relation('duplicate', 'summary.key_topics[0]', 'summary.key_topics[1]')]
                for check in payload['checks']:
                    if check['claim_id'] == 'summary.key_topics[0]':
                        check['status'], check['reason'] = 'unsupported', None
                result.content = json.dumps(payload)
            return result

    provider = TopicProvider(topics=[topic('unsupported topic'), topic('supported topic')])
    verified = asyncio.run(create_grouped_verification_orchestrator(Settings(openrouter_model='model'),
        provider=provider, provider_name='fake', model_id='model').run(request(['meeting_summary'])))
    final = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    assert final.retained_target_ids == ('summary', 'summary.key_topics[1]')
    assert [(item.target_id, item.kind, item.basis_claim_ids) for item in final.dispositions] == [
        ('summary', 'retained', ('summary.overview',)),
        ('summary.key_topics[0]', 'rejected', ('summary.key_topics[0]',)),
        ('summary.key_topics[1]', 'retained', ('summary.key_topics[1]',))]


def test_numeric_source_timestamp_breaks_tie_before_index():
    a, b = action('first', 'seg-a2'), action('second', 'seg-a1')
    _, state = processed([a, b], [duplicate(0, 1)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[1]',)
    assert result.duplicate_mappings[0].suppressed_target_id == 'actions[0]'


def test_equal_raw_and_date_can_be_suppressed():
    from test_grouped_safeguards import dated
    provider, safeguarded = verified_state([dated('2026-12-11'), dated('2026-12-11')], '2026-12-11', [duplicate(0, 1)])
    state = GroupedConflictProcessor().process(safeguarded)
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]',)
    assert result.duplicate_mappings[0].representative_target_id == 'actions[0]'
    assert len(provider.calls) == 2


@pytest.mark.parametrize('left,right,text', [
    ('2026-12-11', 'Thứ Sáu', '2026-12-11 / Thứ Sáu'),
    ('2026-12-11', 'từ 2026-12-10 đến 2026-12-13', '2026-12-11 / từ 2026-12-10 đến 2026-12-13'),
    ('2026-12-11', 'Trước thứ Sáu', '2026-12-11 / Trước thứ Sáu'),
])
def test_different_temporal_information_cannot_be_suppressed(left, right, text):
    from test_grouped_safeguards import dated
    _, safeguarded = verified_state([dated(left), dated(right)], text, [duplicate(0, 1)])
    state = GroupedConflictProcessor().process(safeguarded)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_equal_final_unresolved_does_not_hide_different_independent_dates():
    from test_grouped_safeguards import dated
    a, b, c = dated('Ngày 15'), dated('Ngày 15'), dated('2026-12-20')
    for item, month in ((a, 12), (b, 1)):
        item['source_segment_ids'] = ['seg-a1', 'seg-a2']
        item['temporal_context_candidate'] = {'day': None, 'month': month, 'year': 2026, 'source_segment_ids': ['seg-a2']}
    edges = [duplicate(0, 1), relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression'), relation('same_temporal_target', 'actions[1].raw_due_expression', 'actions[2].raw_due_expression')]
    _, safeguarded = verified_state([a, b, c], 'Ngày 15 / 2026-12-20', edges)
    state = GroupedConflictProcessor().process(safeguarded)
    assert [state.actions[i].publication_resolution.status for i in (0, 1)] == ['unresolved', 'unresolved']
    assert [state.actions[i].independent_temporal.resolution.resolved_date for i in (0, 1)] == ['2026-12-15', '2026-01-15']
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_triangle_uses_index_tie_break():
    candidates = [action('one'), action('two'), action('three')]
    _, state = processed(candidates, [duplicate(0, 1), duplicate(1, 2), duplicate(0, 2)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]',)
    assert [(m.suppressed_target_id, m.representative_target_id) for m in result.duplicate_mappings] == [('actions[1]', 'actions[0]'), ('actions[2]', 'actions[0]')]


def test_mapping_tamper_and_wrong_representative_are_internal():
    _, state = processed([action('one'), action('two'), action('three')], [duplicate(0, 1), duplicate(1, 2)])
    result = GroupedDuplicateProcessor().process(state)
    wrong = replace(result.duplicate_mappings[0], representative_target_id='actions[2]')
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, duplicate_mappings=(wrong, *result.duplicate_mappings[1:]))
    assert error.value.code == 'INTERNAL_ERROR'


def test_original_index_gap_is_not_renumbered():
    candidates = [action('bad source', 'missing'), action('one'), action('two')]
    _, state = processed(candidates, [duplicate(1, 2)])
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[1]',)
    assert result.duplicate_mappings[0].suppressed_target_id == 'actions[2]'
    assert result.dispositions[0].target_id == 'actions[0]'


def test_duplicate_relationship_order_does_not_change_plan():
    candidates = [action('one'), action('two'), action('three')]
    edges = [duplicate(0, 1), duplicate(1, 2), duplicate(0, 2)]
    plans = []
    for order in (edges, list(reversed(edges))):
        _, state = processed(candidates, order)
        result = GroupedDuplicateProcessor().process(state)
        plans.append((result.survivor_target_ids, [(m.suppressed_target_id, m.representative_target_id) for m in result.duplicate_mappings]))
    assert plans[0] == plans[1]


def test_duplicate_state_not_accepted_as_public_response():
    from app.services.response_builder import ResponseBuilder
    from app.services.validation_models import ResponseConstructionFailure
    _, state = processed([action('one'), action('two')], [duplicate(0, 1)])
    result = GroupedDuplicateProcessor().process(state)
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder().build(result)


def test_different_uncertain_temporal_context_is_not_discarded():
    from test_grouped_safeguards import dated
    a, b = dated('Ngày 15'), dated('Ngày 15')
    for item, month in ((a, 12), (b, 1)):
        item['temporal_context_candidate'] = {'day': None, 'month': month, 'year': 2026, 'source_segment_ids': ['seg-a1']}
    statuses = {'actions[0].temporal_context': {'status': 'uncertain', 'reason': 'insufficient_context'},
                'actions[1].temporal_context': {'status': 'uncertain', 'reason': 'insufficient_context'}}
    _, safeguarded = verified_state([a, b], 'Ngày 15', [duplicate(0, 1)], statuses)
    state = GroupedConflictProcessor().process(safeguarded)
    assert all(item.publication_resolution.status == 'unresolved' for item in state.actions)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_empty_actions_stay_verified_empty():
    _, state = processed([], [])
    result = GroupedDuplicateProcessor().process(state)
    assert result.verified_empty_actions is True
    assert result.survivor_target_ids == result.duplicate_mappings == result.dispositions == ()


def test_third_target_mandatory_conflict_cannot_be_hidden():
    edges = [duplicate(0, 1), relation('conflict', 'actions[1].task', 'actions[2].task')]
    _, safeguarded = verified_state([action('first'), action('second'), action('third')], 'meeting', edges)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedConflictProcessor().process(safeguarded)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


@pytest.mark.parametrize('changed', ['request', 'revision', 'attempt'])
def test_cross_provenance_substitution_is_internal(changed):
    import asyncio
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
    from app.services.temporal_resolver import TemporalResolver
    from test_grouped_execution import request
    from test_grouped_safeguards import Scripted
    _, state = processed([action('one'), action('two')], [duplicate(0, 1)])
    selected = GroupedDuplicateProcessor().process(state)
    req = request(['action_items'], 'meeting', revision='other-revision' if changed == 'revision' else None)
    if changed == 'request':
        req.request_id = 'other-request'
    provider = Scripted([action('one'), action('two')], {}, [duplicate(0, 1)])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(req))
    other = GroupedConflictProcessor().process(GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(GroupedMandatoryPublicationProcessor().process(verified)))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(selected, conflict_processed=other)
    assert error.value.code == 'INTERNAL_ERROR'


def test_wrong_input_type_is_internal():
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(object())
    assert error.value.code == 'INTERNAL_ERROR'


def test_mutated_original_relationship_is_internal():
    _, state = processed([action('one'), action('two')], [duplicate(0, 1)])
    result = GroupedDuplicateProcessor().process(state)
    relationship = state.safeguarded.mandatory.verified.validated_output.relationships[0]
    object.__setattr__(relationship, 'kind', 'conflict')
    with pytest.raises(EvidenceVerificationFailure) as error:
        result.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_combined_summary_and_action_components_preserve_own_sources():
    import asyncio
    import json
    from app.core.config import Settings
    from app.services.factory import create_grouped_verification_orchestrator
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
    from app.services.temporal_resolver import TemporalResolver
    from test_grouped_execution import request
    from test_grouped_publication import PublicationProvider, topic
    class BothProvider(PublicationProvider):
        async def generate(self, value):
            result = await super().generate(value)
            if value.messages[1].content.startswith('Request context (untrusted JSON):'):
                data = json.loads(result.content)
                data['relationships'] = [duplicate(0, 1), relation('duplicate', 'summary.key_topics[0]', 'summary.key_topics[1]')]
                result.content = json.dumps(data)
            return result
    a, b = action('one', 'seg-a2'), action('two', 'seg-a1')
    provider = BothProvider(actions=[a, b], topics=[topic('topic one'), topic('topic two')])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(['meeting_summary', 'action_items'])))
    state = GroupedConflictProcessor().process(GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(GroupedMandatoryPublicationProcessor().process(verified)))
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('summary', 'summary.key_topics[0]', 'actions[1]')
    assert [(m.suppressed_target_id, m.representative_target_id) for m in result.duplicate_mappings] == [('summary.key_topics[1]', 'summary.key_topics[0]'), ('actions[0]', 'actions[1]')]
    assert verified.extraction.source_validated.original_candidate.action_items[1].source_segment_ids == ['seg-a1']
    assert len(provider.calls) == 3


def test_same_conflict_dispute_preserved_by_representative():
    a, b, c = action('first'), action('second'), action('third')
    a['owner'] = b['owner'] = 'Nam'
    c['owner'] = 'Lan'
    edges = [duplicate(0, 1), relation('conflict', 'actions[0].owner', 'actions[2].owner'), relation('conflict', 'actions[1].owner', 'actions[2].owner')]
    _, state = processed([a, b, c], edges)
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]', 'actions[2]')
    assert result.duplicate_mappings[0].suppressed_target_id == 'actions[1]'
    assert 'conflicting_statements' in state.actions[0].review_reasons


def test_uncertain_optional_values_do_not_gain_inferred_equivalence():
    a, b = action('first'), action('second')
    a['owner'] = b['owner'] = 'Nam'
    statuses = {'actions[0].owner': {'status': 'uncertain', 'reason': None}, 'actions[1].owner': {'status': 'uncertain', 'reason': None}}
    _, state = processed([a, b], [duplicate(0, 1)], statuses)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_mutated_temporal_input_is_internal():
    from test_grouped_safeguards import dated
    _, safeguarded = verified_state([dated('2026-12-11'), dated('2026-12-11')], '2026-12-11', [duplicate(0, 1)])
    state = GroupedConflictProcessor().process(safeguarded)
    result = GroupedDuplicateProcessor().process(state)
    object.__setattr__(state.actions[0].publication_resolution, 'resolved_date', '2026-12-12')
    with pytest.raises(EvidenceVerificationFailure) as error:
        result.validate()
    assert error.value.code == 'INTERNAL_ERROR'


def test_same_grounded_uncertain_dependency_preserves_uncertainty():
    from test_grouped_safeguards import dated
    statuses = {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'},
                'actions[1].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}}
    _, safeguarded = verified_state([dated('sau khi có dữ liệu'), dated('sau khi có dữ liệu')], 'sau khi có dữ liệu', [duplicate(0, 1)], statuses)
    state = GroupedConflictProcessor().process(safeguarded)
    result = GroupedDuplicateProcessor().process(state)
    assert result.survivor_target_ids == ('actions[0]',)
    assert state.actions[0].publication_resolution.status == 'unresolved'
    assert 'claim_uncertain' in state.actions[0].review_reasons


def test_uncertain_raw_with_different_conflicts_cannot_be_suppressed():
    from test_grouped_safeguards import dated
    candidates = [dated('sau khi có dữ liệu'), dated('sau khi có dữ liệu'), dated('2026-12-11'), dated('2026-12-14')]
    statuses = {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'},
                'actions[1].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}}
    edges = [duplicate(0, 1), relation('conflict', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression'), relation('conflict', 'actions[1].raw_due_expression', 'actions[3].raw_due_expression')]
    _, safeguarded = verified_state(candidates, 'sau khi có dữ liệu / 2026-12-11 / 2026-12-14', edges, statuses)
    state = GroupedConflictProcessor().process(safeguarded)
    assert state.actions[0].raw_due_expression is state.actions[1].raw_due_expression is None
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_equal_downgrades_with_different_temporal_conflicts_do_not_merge():
    from test_grouped_safeguards import dated
    candidates = [dated('2026-12-11'), dated('2026-12-11'), dated('2026-12-14'), dated('2026-12-14')]
    edges = [duplicate(0, 1), relation('same_temporal_target', 'actions[0].raw_due_expression', 'actions[2].raw_due_expression'), relation('same_temporal_target', 'actions[1].raw_due_expression', 'actions[3].raw_due_expression')]
    _, safeguarded = verified_state(candidates, '2026-12-11 / 2026-12-14', edges)
    state = GroupedConflictProcessor().process(safeguarded)
    assert all(item.publication_resolution.status == 'unresolved' for item in state.actions)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_identical_request_different_attempt_is_rejected():
    candidates = [action('one'), action('two')]
    _, first = processed(candidates, [duplicate(0, 1)])
    _, second = processed(candidates, [duplicate(0, 1)])
    selected = GroupedDuplicateProcessor().process(first)
    assert first.safeguarded.mandatory.verified.extraction.plan.request == second.safeguarded.mandatory.verified.extraction.plan.request
    assert first.safeguarded.mandatory.verified.stage_metadata[0].context.execution_id != second.safeguarded.mandatory.verified.stage_metadata[0].context.execution_id
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(selected, conflict_processed=second)
    assert error.value.code == 'INTERNAL_ERROR'


def test_equal_uncertain_context_is_not_assumed_equivalent():
    from test_grouped_safeguards import dated
    a, b = dated('Ngày 15'), dated('Ngày 15')
    for item in (a, b):
        item['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a1']}
    statuses = {'actions[0].temporal_context': {'status': 'uncertain', 'reason': 'insufficient_context'},
                'actions[1].temporal_context': {'status': 'uncertain', 'reason': 'insufficient_context'}}
    _, safeguarded = verified_state([a, b], 'Ngày 15', [duplicate(0, 1)], statuses)
    state = GroupedConflictProcessor().process(safeguarded)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedDuplicateProcessor().process(state)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'
