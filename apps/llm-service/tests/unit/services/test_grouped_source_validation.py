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


def plan_for(modules):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = modules
    return GroupedExtractionPlan.prepare(ExtractionRequest.model_validate(data))


def action(sources, task='Task', **changes):
    return {'task': task, 'owner': None, 'raw_due_expression': None,
            'priority': None, 'context': None, 'source_segment_ids': sources,
            'temporal_source_segment_ids': [], 'temporal_context_candidate': None, **changes}


def group_a(actions):
    return GroupACandidate.model_validate({'decision_log': None, 'open_issues': None, 'action_items': actions})


def group_b(overview_sources, topics):
    return GroupBCandidate.model_validate({'follow_up_items': None, 'timeline_events': None,
        'meeting_summary': {'overview': 'Overview', 'source_segment_ids': overview_sources, 'key_topics': topics}})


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
