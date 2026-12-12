import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.schemas.candidates import GroupACandidate, GroupBCandidate
from app.schemas.request import ExtractionRequest
from app.services.grouped_aggregation import GroupedSourceAggregator
from app.services.grouped_claims import (ABSENCE_PROPOSITION, DECISION_ACTIVE_STATE_PROPOSITION,
                                         ISSUE_UNRESOLVED_STATE_PROPOSITION, GroupedClaimIdentity)
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import GroupedSourceValidator
from app.services.validation_models import SourceValidationFailure

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
DECISION_FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/decision_only_request.json'
MIXED_FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/decision_mixed_request.json'


def setup(modules, fixture=FIXTURE):
    data = json.loads(fixture.read_text())
    data['extraction']['requested_modules'] = modules
    return GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))


def action(ids, **kwargs):
    return {'task': ' Gửi báo cáo ', 'owner': None, 'raw_due_expression': None,
            'priority': None, 'context': None, 'source_segment_ids': ids,
            'temporal_source_segment_ids': [], 'temporal_context_candidate': None, **kwargs}


def a(plan, actions=None, decisions=None, issues=None):
    candidate = GroupACandidate.model_validate({'decision_log': decisions, 'open_issues': issues, 'action_items': actions})
    return GroupedSourceValidator().validate(plan, 'group_a', candidate)


def decision(ids, **kwargs):
    return {'decision': 'Use PostgreSQL for MVP', 'rationale': None, 'alternatives_considered': None,
            'source_segment_ids': ids, **kwargs}


def issue(ids, question='Issue', **kwargs):
    return {'issue_or_question': question, 'raised_by': None, 'blocker_severity': None,
            'source_segment_ids': ids, **kwargs}


def b(plan, topics=None):
    candidate = GroupBCandidate.model_validate({'meeting_summary': {'overview': 'Tổng kết', 'source_segment_ids': ['seg-a1'],
                            'key_topics': topics or []}})
    return GroupedSourceValidator().validate(plan, 'group_b', candidate)


def test_both_groups_inventory_and_original_indexes():
    plan = setup(['action_items', 'meeting_summary'])
    actions = [action(['seg-a2', 'seg-a1'], owner='Lan', priority='High', context=' ctx ',
                      raw_due_expression='  thứ Sáu ', temporal_source_segment_ids=['seg-a2'],
                      temporal_context_candidate={'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a1']}),
               action(['missing']), action(['seg-a2'])]
    topics = [{'topic': 'A', 'brief_discussion': 'B', 'source_segment_ids': ['seg-a2']},
              {'topic': 'bad', 'brief_discussion': 'bad', 'source_segment_ids': ['missing']},
              {'topic': 'C', 'brief_discussion': 'D', 'source_segment_ids': ['seg-a1']}]
    state = GroupedSourceAggregator().aggregate(plan, a(plan, actions), b(plan, topics))
    assert [c.claim_id for c in state.claims] == ['summary.overview', 'summary.key_topics[0]', 'summary.key_topics[2]',
        'actions[0].task', 'actions[0].owner', 'actions[0].priority', 'actions[0].context',
        'actions[0].raw_due_expression', 'actions[0].temporal_context', 'actions[2].task']
    assert state.claims[1].content == 'Topic: A\nDiscussion: B'
    assert state.claims[1].source_segment_ids == ('seg-a2',)
    assert state.claims[7].content == '  thứ Sáu '
    assert state.claims[7].source_segment_ids == ('seg-a2',)
    assert state.claims[8].content == '{"day":null,"month":12,"year":2026}'
    assert state.claims[8].source_segment_ids == ('seg-a1',)
    assert state.claims[3].content == ' Gửi báo cáo '
    assert len(state.original_candidate.action_items) == 3
    assert len(state.source_valid_candidate.action_items) == 2
    assert state.original_candidate.action_items[0].source_segment_ids == ['seg-a2', 'seg-a1']
    assert [d.target_id for d in state.dispositions] == ['summary.key_topics[1]', 'actions[1]']
    assert state.original_targets == ('summary', 'summary.key_topics[0]', 'summary.key_topics[1]', 'summary.key_topics[2]', 'actions[0]', 'actions[1]', 'actions[2]')
    copy = state.source_valid_candidate
    copy.action_items[0].task = 'changed'
    assert state.source_valid_candidate.action_items[0].task == ' Gửi báo cáo '
    assert 'Gửi báo cáo' not in repr(state) and 'Gửi báo cáo' not in repr(state.claims[3])


def test_strict_absence_and_summary_only():
    plan = setup(['action_items'])
    state = GroupedSourceAggregator().aggregate(plan, a(plan, []), None)
    assert len(state.claims) == 1
    claim = state.claims[0]
    assert (claim.target_id, claim.claim_id, claim.module, claim.claim_type, claim.content, claim.source_segment_ids) == ('actions', 'actions.absence', 'action_items', 'absence', ABSENCE_PROPOSITION, ())
    assert state.dispositions == () and state.original_targets == ()
    only_summary = setup(['meeting_summary'])
    state = GroupedSourceAggregator().aggregate(only_summary, None, b(only_summary))
    assert [c.claim_id for c in state.claims] == ['summary.overview']
    assert state.original_candidate.action_items is None
    with pytest.raises(SourceValidationFailure):
        a(plan, [action(['missing'])])


def test_decision_only_inventory_and_empty_absence_are_request_bound():
    plan = setup(['decision_log'], DECISION_FIXTURE)
    state = GroupedSourceAggregator().aggregate(plan, a(plan, decisions=[decision(['seg-d3', 'seg-d1'],
        rationale='Meets persistence requirements', alternatives_considered='MariaDB')]), None)
    assert [claim.claim_id for claim in state.claims] == [
        'decisions[0].decision', 'decisions[0].active_state',
        'decisions[0].rationale', 'decisions[0].alternatives_considered']
    assert [claim.request_id for claim in state.claims] == ['req-decision-only-01'] * 4
    assert [claim.transcript_revision_id for claim in state.claims] == ['decision-r1'] * 4
    assert state.claims[0].source_segment_ids == ('seg-d1', 'seg-d3')
    assert state.claims[1].content == DECISION_ACTIVE_STATE_PROPOSITION
    assert state.original_targets == ('decisions[0]',)
    assert state.original_candidate.action_items is None

    empty = GroupedSourceAggregator().aggregate(plan, a(plan, decisions=[]), None)
    claim, = empty.claims
    assert (claim.claim_id, claim.target_id, claim.module, claim.claim_type, claim.content, claim.source_segment_ids) == (
        'decisions.absence', 'decisions', 'decision_log', 'absence', ABSENCE_PROPOSITION, ())
    assert empty.original_targets == () and empty.dispositions == ()
    assert empty.claims[0].target_id == 'decisions'
    assert empty.source_valid_candidate.decision_log == []


def test_issue_inventory_preserves_original_targets_and_optional_claim_order():
    plan = setup(['open_issues'])
    state = GroupedSourceAggregator().aggregate(plan, a(plan, issues=[
        issue(['seg-a2', 'seg-a1'], 'Timeout remains unresolved', raised_by='Lan', blocker_severity='High'),
        issue(['missing'], 'invalid'),
        issue(['seg-a2'], 'WAV export still fails'),
    ]), None)

    assert state.original_targets == ('issues[0]', 'issues[1]', 'issues[2]')
    assert [claim.claim_id for claim in state.claims] == [
        'issues[0].issue_or_question', 'issues[0].unresolved_state',
        'issues[0].raised_by', 'issues[0].blocker_severity', 'issues[2].issue_or_question',
        'issues[2].unresolved_state']
    assert [claim.content for claim in state.claims[:4]] == [
        'Timeout remains unresolved', ISSUE_UNRESOLVED_STATE_PROPOSITION, 'Lan', 'High']
    assert state.claims[0].source_segment_ids == ('seg-a1', 'seg-a2')
    assert all(claim.module == 'open_issues' for claim in state.claims)
    assert [item.target_id for item in state.dispositions] == ['issues[1]']


def test_original_empty_issue_array_emits_only_module_bound_absence():
    plan = setup(['open_issues'])
    state = GroupedSourceAggregator().aggregate(plan, a(plan, issues=[]), None)
    claim, = state.claims

    assert (claim.target_id, claim.claim_id, claim.module, claim.claim_type, claim.content, claim.source_segment_ids) == (
        'issues', 'issues.absence', 'open_issues', 'absence', ABSENCE_PROPOSITION, ())
    assert state.original_targets == () and state.dispositions == ()


def test_issue_claim_identity_rejects_noncanonical_lifecycle_and_absence():
    with pytest.raises(ValueError):
        GroupedClaimIdentity('request', 'revision', 'issues[0].unresolved_state', 'issues[0]',
            'open_issues', 'unresolved_state', 'not canonical', ('segment',))
    with pytest.raises(ValueError):
        GroupedClaimIdentity('request', 'revision', 'issues.absence', 'issues',
            'open_issues', 'absence', 'not canonical', ())


@pytest.mark.parametrize('field', ['owner', 'priority', 'context'])
def test_optional_action_fields(field):
    plan = setup(['action_items'])
    val = 'High' if field == 'priority' else 'value'
    state = GroupedSourceAggregator().aggregate(plan, a(plan, [action(['seg-a1'], **{field: val})]), None)
    assert [c.claim_type for c in state.claims] == ['task', field]
    assert state.claims[1].content == val


def test_invalid_group_presence_and_claim_mutations():
    plan = setup(['action_items', 'meeting_summary'])
    ga, gb = a(plan, [action(['seg-a1'])]), b(plan)
    agg = GroupedSourceAggregator()
    for x, y in [(None, gb), (ga, None), (gb, ga), (ga, ga)]:
        with pytest.raises(ValueError):
            agg.aggregate(plan, x, y)
    state = agg.aggregate(plan, ga, gb)
    claim = state.claims[0]
    for claims in (state.claims[:-1], state.claims + state.claims[:1], state.claims[::-1],
                   (replace(claim, content='false'),) + state.claims[1:],
                   (replace(claim, source_segment_ids=('other',)),) + state.claims[1:]):
        with pytest.raises(ValueError):
            replace(state, claims=claims)
    with pytest.raises(ValueError):
        replace(state, original_targets=())
    with pytest.raises(ValueError):
        replace(state, source_segments=())
    with pytest.raises(ValueError):
        replace(state, dispositions=(object(),))
    with pytest.raises(ValueError):
        replace(claim, module='action_items')
    with pytest.raises(ValueError):
        replace(claim, claim_type='active_state')


def test_cross_request_and_original_snapshot_substitution():
    plan = setup(['action_items'])
    ga = a(plan, [action(['seg-a1'])])
    state = GroupedSourceAggregator().aggregate(plan, ga, None)
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    data['transcript']['segments'][0]['text'] = 'different sensitive transcript'
    other = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    with pytest.raises(ValueError) as error:
        GroupedSourceAggregator().aggregate(other, ga, None)
    assert 'different sensitive transcript' not in str(error.value)
    alternative = a(plan, [action(['seg-a1'], task='different')])
    with pytest.raises(ValueError):
        replace(state, group_a=alternative)


def test_filtered_topics_and_actions_never_create_absence():
    plan = setup(['meeting_summary', 'action_items'])
    topics = [{'topic': 'x', 'brief_discussion': 'y', 'source_segment_ids': ['missing']}]
    state = GroupedSourceAggregator().aggregate(plan, a(plan, [action(['missing']), action(['seg-a1'])]), b(plan, topics))
    assert [claim.claim_id for claim in state.claims] == ['summary.overview', 'actions[1].task']
    assert state.original_candidate.meeting_summary.key_topics[0].topic == 'x'
    assert state.source_valid_candidate.meeting_summary.key_topics == []
    assert [item.target_id for item in state.dispositions] == ['summary.key_topics[0]', 'actions[0]']


@pytest.mark.parametrize('field', ['request_id', 'meeting_id', 'revision'])
def test_incompatible_group_identity_rejected(field):
    plan = setup(['action_items'])
    original = a(plan, [action(['seg-a1'])])
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    if field == 'request_id':
        data['request_id'] = 'different'
    elif field == 'meeting_id':
        data['meeting']['id'] = 'different'
    else:
        data['transcript']['revision_id'] = 'different'
    other = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    with pytest.raises(ValueError):
        GroupedSourceAggregator().aggregate(other, original, None)


def test_claim_shape_rejects_invalid_fields_and_absence():
    claim = GroupedClaimIdentity('request', 'revision', 'actions[0].task', 'actions[0]',
                                 'action_items', 'task', 'private', ('segment',))
    for changes in ({'source_segment_ids': ()}, {'source_segment_ids': ('x', 'x')},
                    {'claim_id': 'actions[1].task'}, {'target_id': 'actions[01]'},
                    {'claim_type': 'unknown'}, {'module': 'decision_log'}, {'target_id': None}):
        with pytest.raises(ValueError):
            replace(claim, **changes)
    with pytest.raises(ValueError):
        GroupedClaimIdentity('request', 'revision', 'actions.absence', 'actions',
                             'action_items', 'absence', 'incorrect', ())
    valid_decision = GroupedClaimIdentity('request', 'revision', 'decisions[0].active_state', 'decisions[0]',
        'decision_log', 'active_state', DECISION_ACTIVE_STATE_PROPOSITION, ('segment',))
    with pytest.raises(ValueError):
        replace(valid_decision, content='not the canonical lifecycle proposition')
    with pytest.raises(ValueError):
        GroupedClaimIdentity('request', 'revision', 'decisions.absence', 'decisions',
            'decision_log', 'absence', 'not canonical', ())


@pytest.mark.parametrize('modules', [['action_items', 'meeting_summary', 'decision_log'],
                                    ['decision_log', 'meeting_summary', 'action_items']])
def test_claim_order_independent_of_request_order(modules):
    plan = setup(modules, MIXED_FIXTURE)
    before = plan.request.model_dump_json()
    state = GroupedSourceAggregator().aggregate(plan, a(plan, [action(['seg-a1'])], [decision(['seg-d1'])]), b(plan))
    assert [claim.claim_id for claim in state.claims] == [
        'summary.overview', 'actions[0].task', 'decisions[0].decision', 'decisions[0].active_state']
    assert plan.request.model_dump_json() == before
    assert len(state.original_candidate.decision_log) == 1
    assert state.original_candidate.open_issues is None
    assert set(state.original_candidate.model_fields_set) == {'meeting_summary', 'action_items', 'decision_log', 'open_issues'}


@pytest.mark.parametrize('modules', [
    ['meeting_summary', 'action_items', 'decision_log', 'open_issues'],
    ['open_issues', 'decision_log', 'action_items', 'meeting_summary'],
])
def test_four_module_claim_order_is_canonical(modules):
    plan = setup(modules, MIXED_FIXTURE)
    state = GroupedSourceAggregator().aggregate(
        plan, a(plan, [action(['seg-a1'])], [decision(['seg-d1'])], [issue(['seg-d2'], 'Pending issue')]), b(plan))

    assert [claim.claim_id for claim in state.claims] == [
        'summary.overview', 'actions[0].task', 'decisions[0].decision', 'decisions[0].active_state',
        'issues[0].issue_or_question', 'issues[0].unresolved_state']
    assert {(claim.request_id, claim.transcript_revision_id) for claim in state.claims} == {
        ('req-decision-mixed-01', 'decision-mixed-r1')}
    assert len(state.original_candidate.open_issues) == 1


def test_inconsistent_group_state_and_skipped_group_are_rejected():
    plan = setup(['action_items'])
    group = a(plan, [action(['seg-a1'])])
    summary_plan = setup(['meeting_summary'])
    summary = b(summary_plan)
    with pytest.raises(ValueError):
        GroupedSourceAggregator().aggregate(plan, group, summary)
    object.__setattr__(group, 'action_indexes', (1,))
    with pytest.raises(ValueError):
        GroupedSourceAggregator().aggregate(plan, group, None)
