import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.schemas.candidates import GroupACandidate, GroupBCandidate
from app.schemas.request import ExtractionRequest
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import GroupedSourceValidator
from app.services.validation_models import SourceValidationFailure


FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
DECISION_FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/decision_only_request.json'


def plan_for(modules, fixture=FIXTURE):
    data = json.loads(fixture.read_text())
    data['extraction']['requested_modules'] = modules
    return GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))


def action(sources, task='Task', **changes):
    return {'task': task, 'owner': None, 'raw_due_expression': None,
            'priority': None, 'context': None, 'source_segment_ids': sources,
            'temporal_source_segment_ids': [], 'temporal_context_candidate': None, **changes}


def group_a(actions=None, decisions=None, issues=None):
    return GroupACandidate.model_validate({'decision_log': decisions, 'open_issues': issues, 'action_items': actions})


def decision(sources, name='Decision'):
    return {'decision': name, 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': sources}


def issue(sources, content='Issue', **changes):
    return {'issue_or_question': content, 'raised_by': None, 'blocker_severity': None,
            'source_segment_ids': sources, **changes}


def group_b(overview_sources, topics):
    return GroupBCandidate.model_validate({'meeting_summary': {'overview': 'Overview', 'source_segment_ids': overview_sources, 'key_topics': topics}})


def topic(sources, name='Topic'):
    return {'topic': name, 'brief_discussion': 'Discussion', 'source_segment_ids': sources}


def test_actions_preserve_original_indexes_and_source_snapshot():
    plan = plan_for(['action_items'])
    original = group_a([action(['seg-a2', 'seg-a1'], 'one'), action(['unknown'], 'bad'), action(['seg-a2'], 'three')])
    state = GroupedSourceValidator().validate(plan, 'group_a', original)
    assert state.action_indexes == (0, 2)
    assert [item.task for item in state.source_valid_candidate.action_items] == ['one', 'three']
    assert state.source_valid_candidate.action_items[0].source_segment_ids == ['seg-a1', 'seg-a2']
    assert state.original_candidate.action_items[0].source_segment_ids == ['seg-a2', 'seg-a1']
    assert [(s.segment_id, s.start, s.transcript_order) for s in state.source_segments] == [
        ('seg-a1', 12.5, 0), ('seg-a2', 18.3, 1)]
    assert [(d.target_id, d.kind, d.cause, d.basis_claim_ids, d.representative_target_id)
            for d in state.dispositions] == [('actions[1]', 'source_invalid', 'invalid_source_reference', (), None)]
    original.action_items[0].task = 'mutated'
    copy = state.original_candidate
    copy.action_items[0].task = 'changed'
    assert state.original_candidate.action_items[0].task == 'one'


def test_decisions_preserve_original_indexes_normalized_sources_and_source_dispositions():
    plan = plan_for(['decision_log'], DECISION_FIXTURE)
    original = group_a(decisions=[decision(['seg-d3', 'seg-d1'], 'active'),
                                  decision(['unknown'], 'invalid'), decision(['seg-d2'], 'third')])
    state = GroupedSourceValidator().validate(plan, 'group_a', original)
    assert state.decision_indexes == (0, 2)
    assert [item.decision for item in state.source_valid_candidate.decision_log] == ['active', 'third']
    assert state.source_valid_candidate.decision_log[0].source_segment_ids == ['seg-d1', 'seg-d3']
    assert state.original_candidate.decision_log[0].source_segment_ids == ['seg-d3', 'seg-d1']
    assert [(item.target_id, item.kind) for item in state.dispositions] == [('decisions[1]', 'source_invalid')]
    assert state.plan.request_id == 'req-decision-only-01'
    assert state.plan.request.transcript.revision_id == 'decision-r1'
    with pytest.raises(ValueError):
        replace(state, decision_indexes=(0, 1))


def test_issues_preserve_original_indexes_normalized_sources_and_source_dispositions():
    plan = plan_for(['open_issues'])
    original = group_a(issues=[issue(['seg-a2', 'seg-a1'], 'timeout remains'),
                               issue(['unknown'], 'invalid'), issue(['seg-a2'], 'WAV still fails')])
    state = GroupedSourceValidator().validate(plan, 'group_a', original)

    assert state.issue_indexes == (0, 2)
    assert [item.issue_or_question for item in state.source_valid_candidate.open_issues] == [
        'timeout remains', 'WAV still fails']
    assert state.source_valid_candidate.open_issues[0].source_segment_ids == ['seg-a1', 'seg-a2']
    assert state.original_candidate.open_issues[0].source_segment_ids == ['seg-a2', 'seg-a1']
    assert [(item.target_id, item.kind) for item in state.dispositions] == [('issues[1]', 'source_invalid')]
    with pytest.raises(ValueError):
        replace(state, issue_indexes=(0, 1))


def test_issue_empty_and_all_invalid_have_distinct_outcomes():
    plan = plan_for(['open_issues'])
    empty = GroupedSourceValidator().validate(plan, 'group_a', group_a(issues=[]))
    assert empty.source_valid_candidate.open_issues == []
    assert empty.issue_indexes == () and empty.dispositions == ()
    with pytest.raises(SourceValidationFailure) as error:
        GroupedSourceValidator().validate(plan, 'group_a', group_a(issues=[issue(['unknown'])]))
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_decision_empty_and_all_invalid_have_distinct_outcomes():
    plan = plan_for(['decision_log'], DECISION_FIXTURE)
    empty = GroupedSourceValidator().validate(plan, 'group_a', group_a(decisions=[]))
    assert empty.source_valid_candidate.decision_log == []
    assert empty.decision_indexes == () and empty.dispositions == ()
    with pytest.raises(SourceValidationFailure) as error:
        GroupedSourceValidator().validate(plan, 'group_a', group_a(decisions=[decision(['unknown'])]))
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_action_empty_and_all_invalid_have_distinct_outcomes():
    plan = plan_for(['action_items'])
    empty = GroupedSourceValidator().validate(plan, 'group_a', group_a([]))
    assert empty.source_valid_candidate.action_items == []
    assert empty.dispositions == ()
    with pytest.raises(SourceValidationFailure) as error:
        GroupedSourceValidator().validate(plan, 'group_a', group_a([action(['unknown'])]))
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


@pytest.mark.parametrize('temporal_context', [False, True])
def test_unknown_temporal_sources_exclude_whole_action(temporal_context):
    unknown = action(['seg-a1', 'unknown'], raw_due_expression='Friday',
                     temporal_source_segment_ids=['seg-a1'] if temporal_context else ['unknown'],
                     temporal_context_candidate=({'day': 1, 'month': None, 'year': None,
                                                   'source_segment_ids': ['unknown']} if temporal_context else None))
    plan = plan_for(['action_items'])
    state = GroupedSourceValidator().validate(plan, 'group_a', group_a([action(['seg-a1']), unknown]))
    assert state.action_indexes == (0,)
    assert [d.target_id for d in state.dispositions] == ['actions[1]']


def test_summary_keeps_valid_overview_and_original_topic_indexes():
    plan = plan_for(['meeting_summary'])
    candidate = group_b(['seg-a1'], [topic(['seg-a2'], 'first'), topic(['unknown']), topic(['seg-a1'], 'third')])
    state = GroupedSourceValidator().validate(plan, 'group_b', candidate)
    assert state.topic_indexes == (0, 2)
    assert [t.topic for t in state.source_valid_candidate.meeting_summary.key_topics] == ['first', 'third']
    assert [d.target_id for d in state.dispositions] == ['summary.key_topics[1]']
    assert state.source_valid_candidate.meeting_summary.source_segment_ids == ['seg-a1']
    all_invalid = GroupedSourceValidator().validate(plan, 'group_b', group_b(['seg-a1'], [topic(['unknown'])]))
    assert all_invalid.source_valid_candidate.meeting_summary.key_topics == []
    empty = GroupedSourceValidator().validate(plan, 'group_b', group_b(['seg-a1'], []))
    assert empty.dispositions == ()
    with pytest.raises(SourceValidationFailure) as error:
        GroupedSourceValidator().validate(plan, 'group_b', group_b(['unknown'], []))
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_trusted_corruption_and_wrong_stage_rejected_without_content():
    plan = plan_for(['action_items'])
    candidate = group_a([action(['seg-a1'], 'PRIVATE_SENTINEL')])
    candidate.action_items[0].source_segment_ids.append('seg-a1')
    with pytest.raises(ValueError) as error:
        GroupedSourceValidator().validate(plan, 'group_a', candidate)
    assert 'PRIVATE_SENTINEL' not in str(error.value)
    with pytest.raises(ValueError):
        GroupedSourceValidator().validate(plan, 'group_b', group_b(['seg-a1'], []))
    with pytest.raises(ValueError):
        GroupedSourceValidator().validate(plan, 'group_a', group_b(['seg-a1'], []))


def test_disposition_and_index_tampering_rejected():
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a',
        group_a([action(['seg-a1']), action(['unknown']), action(['seg-a2'])]))
    for changes in ({'dispositions': ()}, {'dispositions': state.dispositions * 2},
                    {'action_indexes': (0, 1)}, {'action_indexes': (0,)},
                    {'issue_indexes': (0, 1)}, {'issue_indexes': (0,)},
                    {'source_segments': state.source_segments[:-1]}):
        with pytest.raises(ValueError):
            replace(state, **changes)
    assert 'Task' not in repr(state)


def test_equal_start_times_keep_transcript_order():
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    data['transcript']['segments'][1]['start'] = 12.5
    plan = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    state = GroupedSourceValidator().validate(plan, 'group_a', group_a([action(['seg-a2', 'seg-a1'])]))
    assert state.source_valid_candidate.action_items[0].source_segment_ids == ['seg-a1', 'seg-a2']
    assert state.original_candidate.action_items[0].source_segment_ids == ['seg-a2', 'seg-a1']


def test_rebinding_same_identity_with_changed_transcript_is_rejected():
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'])]))
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    data['transcript']['segments'][0]['text'] = 'different transcript'
    other = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    with pytest.raises(ValueError):
        replace(state, plan=other)


@pytest.mark.parametrize('mutation', ['extra', 'temporal_subset', 'null_temporal'])
def test_structural_corruption_fails_before_source_filtering(mutation):
    candidate = group_a([action(['seg-a1'], 'PRIVATE_SENTINEL')])
    item = candidate.action_items[0]
    if mutation == 'extra':
        candidate.action_items[0] = item.model_copy(update={'unexpected': 'secret'})
    elif mutation == 'temporal_subset':
        item.raw_due_expression = 'Friday'
        item.temporal_source_segment_ids = ['unknown']
    else:
        item.temporal_source_segment_ids = ['seg-a1']
    with pytest.raises(ValueError) as error:
        GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', candidate)
    assert 'PRIVATE_SENTINEL' not in str(error.value)
    assert 'PRIVATE_SENTINEL' not in repr(error.value)


def test_fabricated_disposition_for_valid_action_rejected():
    from app.services.grouped_source_validation import SourceInvalidDisposition

    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'])]))
    with pytest.raises(ValueError):
        replace(state, dispositions=(SourceInvalidDisposition('actions[0]'),))


def test_consistent_replacement_of_original_and_valid_snapshots_rejected():
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'])]))
    replacement = group_a([action(['seg-a1'], 'fabricated')]).model_dump_json()
    with pytest.raises(ValueError):
        replace(state, _original_json=replacement, _valid_json=replacement)


@pytest.mark.parametrize('change', ['request_id', 'revision_id'])
def test_rebinding_different_request_identity_is_rejected(change):
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'])]))
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    if change == 'request_id':
        data['request_id'] = 'different-request'
    else:
        data['transcript']['revision_id'] = 'different-revision'
    other = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    with pytest.raises(ValueError):
        replace(state, plan=other)


def test_mask_and_valid_copy_are_isolated():
    plan = plan_for(['action_items'])
    with pytest.raises(ValueError):
        GroupedSourceValidator().validate(plan, 'group_a', group_a(None))
    state = GroupedSourceValidator().validate(plan, 'group_a', group_a([action(['seg-a1'])]))
    copy = state.source_valid_candidate
    copy.action_items[0].task = 'changed'
    assert state.source_valid_candidate.action_items[0].task == 'Task'
    with pytest.raises(ValueError):
        replace(state, mask=('decision_log',))


def test_source_preparation_does_not_log_sensitive_text(caplog):
    candidate = group_a([action(['seg-a1'], 'PRIVATE_LOG_SENTINEL')])
    GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', candidate)
    assert 'PRIVATE_LOG_SENTINEL' not in caplog.text


@pytest.mark.parametrize(('field', 'indexes'), [
    ('action_indexes', (False, 1)), ('action_indexes', (0, True)),
    ('action_indexes', (0.0, 1)), ('action_indexes', (0, 1.0)),
    ('decision_indexes', (False, 1)), ('decision_indexes', (0, True)),
    ('decision_indexes', (0.0, 1)), ('decision_indexes', (0, 1.0)),
    ('issue_indexes', (False, 1)), ('issue_indexes', (0, True)),
    ('issue_indexes', (0.0, 1)), ('issue_indexes', (0, 1.0)),
    ('topic_indexes', (False, 1)), ('topic_indexes', (0, True)),
    ('topic_indexes', (0.0, 1)), ('topic_indexes', (0, 1.0)),
])
def test_index_element_types_rejected_at_construction_and_consumption(field, indexes):
    if field == 'action_indexes':
        state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a',
            group_a([action(['seg-a1']), action(['seg-a2'])]))
    elif field == 'decision_indexes':
        state = GroupedSourceValidator().validate(plan_for(['decision_log'], DECISION_FIXTURE), 'group_a',
            group_a(decisions=[decision(['seg-d1']), decision(['seg-d2'])]))
    elif field == 'issue_indexes':
        state = GroupedSourceValidator().validate(plan_for(['open_issues']), 'group_a',
            group_a(issues=[issue(['seg-a1']), issue(['seg-a2'])]))
    else:
        state = GroupedSourceValidator().validate(plan_for(['meeting_summary']), 'group_b',
            group_b(['seg-a1'], [topic(['seg-a1']), topic(['seg-a2'])]))
    with pytest.raises(ValueError):
        replace(state, **{field: indexes})
    object.__setattr__(state, field, indexes)
    with pytest.raises(ValueError):
        state.validate()


@pytest.mark.parametrize('wrong', [False, 0.0, '0'])
def test_source_index_type_corruption_rejected(wrong):
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'])]))
    first = replace(state.source_segments[0], transcript_order=wrong)
    with pytest.raises(ValueError):
        replace(state, source_segments=(first, *state.source_segments[1:]))
    with pytest.raises(ValueError):
        replace(state, source_segments=(object(), *state.source_segments[1:]))
    object.__setattr__(state, 'source_segments', (first, *state.source_segments[1:]))
    with pytest.raises(ValueError):
        state.validate()


@pytest.mark.parametrize('field', ['_valid_json', '_original_json', '_plan_binding', '_original_binding', 'mask', 'decision_indexes', 'issue_indexes', 'action_indexes', 'source_segments', 'dispositions'])
def test_mutable_or_incompatible_storage_rejected(field):
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1'], 'PRIVATE_SENTINEL')]))
    current = getattr(state, field)
    invalid = bytearray(current.encode() if isinstance(current, str) else current) if isinstance(current, (str, bytes)) else list(current)
    with pytest.raises(ValueError) as error:
        replace(state, **{field: invalid})
    assert 'PRIVATE_SENTINEL' not in str(error.value)
    object.__setattr__(state, field, invalid)
    with pytest.raises(ValueError):
        state.validate()


def test_bytes_snapshot_and_invalid_nested_disposition_rejected():
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a', group_a([action(['seg-a1']), action(['unknown'])]))
    with pytest.raises(ValueError):
        replace(state, _valid_json=state._valid_json.encode())
    disposition = replace(state.dispositions[0], basis_claim_ids=[])
    with pytest.raises(ValueError):
        replace(state, dispositions=(disposition,))
    with pytest.raises(ValueError):
        replace(state, dispositions=({'target_id': 'actions[1]'},))


def test_float_two_rejected_when_equal_to_original_index():
    state = GroupedSourceValidator().validate(plan_for(['action_items']), 'group_a',
        group_a([action(['seg-a1']), action(['unknown']), action(['seg-a2'])]))
    with pytest.raises(ValueError):
        replace(state, action_indexes=(False, 2.0))


def test_temporal_sources_normalize_independently_and_claims_retain_evidence():
    from app.services.grouped_aggregation import GroupedSourceAggregator
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = ['action_items']
    data['transcript']['segments'][1]['start'] = data['transcript']['segments'][0]['start']
    third = dict(data['transcript']['segments'][1], id='seg-a3', start=25.0, end=26.0)
    data['transcript']['segments'].append(third)
    plan = GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))
    candidate = group_a([action(['seg-a3', 'seg-a2', 'seg-a1'], raw_due_expression='  trước thứ Sáu ',
        temporal_source_segment_ids=['seg-a3', 'seg-a1'],
        temporal_context_candidate={'day': 12, 'month': None, 'year': 2026,
                                    'source_segment_ids': ['seg-a3', 'seg-a2']})])
    state = GroupedSourceValidator().validate(plan, 'group_a', candidate)
    original = state.original_candidate.action_items[0]
    valid = state.source_valid_candidate.action_items[0]
    assert original.source_segment_ids == ['seg-a3', 'seg-a2', 'seg-a1']
    assert original.temporal_source_segment_ids == ['seg-a3', 'seg-a1']
    assert original.temporal_context_candidate.source_segment_ids == ['seg-a3', 'seg-a2']
    assert valid.source_segment_ids == ['seg-a1', 'seg-a2', 'seg-a3']
    assert valid.temporal_source_segment_ids == ['seg-a1', 'seg-a3']
    assert valid.temporal_context_candidate.source_segment_ids == ['seg-a2', 'seg-a3']
    assert valid.raw_due_expression == '  trước thứ Sáu '
    assert (valid.temporal_context_candidate.day, valid.temporal_context_candidate.month, valid.temporal_context_candidate.year) == (12, None, 2026)
    aggregate = GroupedSourceAggregator().aggregate(plan, state, None)
    claims = {claim.claim_type: claim for claim in aggregate.claims}
    assert claims['task'].source_segment_ids == ('seg-a1', 'seg-a2', 'seg-a3')
    assert claims['raw_due_expression'].source_segment_ids == ('seg-a1', 'seg-a3')
    assert claims['temporal_context'].source_segment_ids == ('seg-a2', 'seg-a3')


def test_corrupt_group_rejected_by_renderer_and_aggregate():
    from app.core.config import Settings
    from app.prompts.grouped_renderer import GroupedPromptRenderer
    from app.prompts.renderer import PromptRendererError
    from app.services.grouped_aggregation import GroupedSourceAggregator
    plan = plan_for(['action_items', 'meeting_summary'])
    state = GroupedSourceValidator().validate(plan, 'group_a', group_a([action(['seg-a1'])]))
    other = GroupedSourceValidator().validate(plan, 'group_b', group_b(['seg-a1'], []))
    aggregate = GroupedSourceAggregator().aggregate(plan, state, other)
    with pytest.raises(ValueError):
        replace(aggregate, _binding=bytearray(aggregate._binding))
    with pytest.raises(ValueError):
        replace(aggregate, source_segments=(replace(aggregate.source_segments[0], transcript_order=False), *aggregate.source_segments[1:]))
    object.__setattr__(state, 'action_indexes', (False,))
    with pytest.raises(PromptRendererError):
        GroupedPromptRenderer(Settings()).render(plan, plan.bundles[1], group_a=state)
    with pytest.raises(ValueError):
        aggregate.validate()
