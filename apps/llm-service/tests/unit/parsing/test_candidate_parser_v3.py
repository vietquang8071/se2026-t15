import itertools
import json
from pathlib import Path

import pytest

from app.parsing.candidates import CandidateFormatError, CandidateRequestMismatchError, parse_group_candidate
from app.schemas.candidates import aggregate_group_candidates
from app.schemas.request import ExtractionRequest

A = ('decision_log', 'open_issues', 'action_items')
B = ('follow_up_items', 'timeline_events', 'meeting_summary')
SUMMARY = {'overview': 'Overview', 'key_topics': [], 'source_segment_ids': ['unknown']}
DECISION = {'decision': 'Giữ nguyên ', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['unknown']}
ITEMS = {
    'decision_log': [DECISION],
    'open_issues': [{'issue_or_question': 'Issue', 'raised_by': None, 'blocker_severity': None, 'source_segment_ids': ['unknown']}],
    'action_items': [{'task': 'Task', 'owner': None, 'raw_due_expression': None, 'priority': None, 'context': None, 'source_segment_ids': ['unknown'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}],
    'follow_up_items': [{'item': 'Follow', 'responsible_party': None, 'target_trigger_or_date': None, 'temporal_expression': None, 'source_segment_ids': ['unknown'], 'temporal_source_segment_ids': [], 'temporal_context_candidate': None}],
    'timeline_events': [{'event': 'Demo', 'event_type': 'demo', 'raw_statement': 'tuần sau', 'temporal_expression': 'tuần sau', 'source_segment_ids': ['unknown'], 'temporal_source_segment_ids': ['unknown'], 'temporal_context_candidate': None}],
    'meeting_summary': SUMMARY,
}
FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'


def request_for(modules):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = list(modules)
    return ExtractionRequest.model_validate(data)


def payload_for(group, modules):
    return {name: ITEMS[name] if name in modules else None for name in group}


@pytest.mark.parametrize('count,indices', [(n, subset) for n in range(1, 7) for subset in itertools.combinations(range(6), n)])
def test_all_aggregate_masks(count, indices):
    modules = tuple((A + B)[i] for i in indices)
    request = request_for(modules)
    groups = []
    for stage, keys in [('group_a', A), ('group_b', B)]:
        groups.append(parse_group_candidate(json.dumps(payload_for(keys, modules)), request, schema_version='candidate-v3', stage=stage) if set(keys) & set(modules) else None)
    aggregate = aggregate_group_candidates(request, *groups)
    for name in A + B:
        assert (getattr(aggregate, name) is not None) == (name in modules)
        if name in modules:
            assert aggregate.model_dump()[name] == ITEMS[name]
    assert request.extraction.requested_modules == list(modules)
    if 'decision_log' in modules:
        assert aggregate.decision_log[0].decision == 'Giữ nguyên '


@pytest.mark.parametrize('stage,keys', [('group_a', A), ('group_b', B)])
@pytest.mark.parametrize('indices', [x for n in range(1, 4) for x in itertools.combinations(range(3), n)])
def test_group_masks(stage, keys, indices):
    modules = tuple(keys[i] for i in indices)
    result = parse_group_candidate(json.dumps(payload_for(keys, modules)), request_for(modules), schema_version='candidate-v3', stage=stage)
    assert set(result.model_fields_set) == set(keys)


@pytest.mark.parametrize('content', ['{}{}', '```json\n{}\n```', '[]', '{"decision_log":null,"decision_log":null}', '{"decision_log":NaN}', 'x' * 10])
def test_invalid_json_is_sanitized(content):
    with pytest.raises(CandidateFormatError) as error:
        parse_group_candidate(content, request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')
    assert content not in str(error.value)


def test_incorrect_mask_rejected():
    with pytest.raises(CandidateRequestMismatchError):
        parse_group_candidate(json.dumps(payload_for(A, [])), request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


def test_aggregation_revalidates_and_copies_mutable_data():
    request = request_for(['decision_log'])
    raw = {'decision_log': [{'decision': 'Keep', 'rationale': None, 'alternatives_considered': None, 'source_segment_ids': ['a']}], 'open_issues': None, 'action_items': None}
    group = parse_group_candidate(json.dumps(raw), request, schema_version='candidate-v3', stage='group_a')
    result = aggregate_group_candidates(request, group, None)
    group.decision_log[0].decision = ''
    assert result.decision_log[0].decision == 'Keep'
    with pytest.raises(ValueError):
        aggregate_group_candidates(request, group, None)


@pytest.mark.parametrize('content', [
    '{"decision_log":[],"decision_log":[],"open_issues":null,"action_items":null}',
    '{"decision_log":[],"decision_\\u006cog":[],"open_issues":null,"action_items":null}',
    '{"decision_log":[{"decision":"secret","decision":"secret","rationale":null,"alternatives_considered":null,"source_segment_ids":["a"]}],"open_issues":null,"action_items":null}',
])
def test_duplicate_keys_rejected(content):
    with pytest.raises(CandidateFormatError, match='Candidate output') as error:
        parse_group_candidate(content, request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')
    assert 'secret' not in str(error.value)


@pytest.mark.parametrize('change', [
    {'decision_log': None}, {'open_issues': []}, {'action_items': {}},
    {'timeline_events': None}, {'extra': None},
])
def test_invalid_group_a_shapes_or_masks(change):
    raw = payload_for(A, ['decision_log'])
    raw.update(change)
    with pytest.raises((CandidateFormatError, CandidateRequestMismatchError)):
        parse_group_candidate(json.dumps(raw), request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


@pytest.mark.parametrize('stage,modules', [('group_a', ['timeline_events']), ('group_b', ['decision_log'])])
def test_skipped_group_rejected(stage, modules):
    keys = A if stage == 'group_a' else B
    with pytest.raises(CandidateRequestMismatchError):
        parse_group_candidate(json.dumps(payload_for(keys, [])), request_for(modules), schema_version='candidate-v3', stage=stage)


def test_rejects_incorrect_aggregate_groups():
    request = request_for(['decision_log'])
    group = parse_group_candidate(json.dumps(payload_for(A, ['decision_log'])), request, schema_version='candidate-v3', stage='group_a')
    with pytest.raises(ValueError):
        aggregate_group_candidates(request, None, None)
    with pytest.raises(ValueError):
        aggregate_group_candidates(request, None, group)
    with pytest.raises(ValueError):
        aggregate_group_candidates(request_for(['action_items']), group, None)


@pytest.mark.parametrize('version,stage', [('candidate-v2', 'group_a'), ('candidate-v3', 'unknown')])
def test_unavailable_dispatch_rejected(version, stage):
    with pytest.raises(CandidateFormatError):
        parse_group_candidate('{}', request_for(['decision_log']), schema_version=version, stage=stage)


@pytest.mark.parametrize('mutation', [
    'blank', 'duplicate', 'temporal_subset', 'context', 'mask', 'missing', 'wrong_type', 'extra',
])
def test_aggregate_rejects_mutated_nested_models(mutation):
    raw = {'follow_up_items': [{'item': 'Check', 'responsible_party': None, 'target_trigger_or_date': 'tomorrow', 'temporal_expression': 'tomorrow', 'source_segment_ids': ['a'], 'temporal_source_segment_ids': ['a'], 'temporal_context_candidate': {'day': 1, 'month': None, 'year': None, 'source_segment_ids': ['a']}}], 'timeline_events': None, 'meeting_summary': None}
    request = request_for(['follow_up_items'])
    group = parse_group_candidate(json.dumps(raw), request, schema_version='candidate-v3', stage='group_b')
    item = group.follow_up_items[0]
    if mutation == 'blank':
        item.item = ' '
    elif mutation == 'duplicate':
        item.source_segment_ids.append('a')
    elif mutation == 'temporal_subset':
        item.temporal_source_segment_ids = ['other']
    elif mutation == 'context':
        item.temporal_context_candidate.day = 0
    elif mutation == 'mask':
        group.follow_up_items = None
    elif mutation == 'missing':
        del item.__dict__['responsible_party']
    elif mutation == 'wrong_type':
        item.temporal_context_candidate.day = '1'
    else:
        group.follow_up_items[0] = item.model_copy(update={'unexpected': 'secret'})
    with pytest.raises(ValueError):
        aggregate_group_candidates(request, None, group)


@pytest.mark.parametrize('raw', [
    '{"follow_up_items":[{"item":"x","responsible_party":null,"target_trigger_or_date":"t","temporal_expression":"t","source_segment_ids":["a"],"temporal_source_segment_ids":["a"],"temporal_context_candidate":{"day":1,"day":1,"month":null,"year":null,"source_segment_ids":["a"]}}],"timeline_events":null,"meeting_summary":null}',
    '{"follow_up_items":null,"timeline_events":null,"meeting_summary":{"overview":"x","source_segment_ids":["a"],"key_topics":[{"topic":"x","topic":"x","brief_discussion":"x","source_segment_ids":["a"]}]}}',
])
def test_duplicate_nested_keys_rejected(raw):
    module = 'follow_up_items' if 'follow_up_items":[' in raw else 'meeting_summary'
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(raw, request_for([module]), schema_version='candidate-v3', stage='group_b')


@pytest.mark.parametrize('constant', ['NaN', 'Infinity', '-Infinity'])
def test_nonfinite_constants_are_rejected(constant):
    raw = '{"decision_log":' + constant + ',"open_issues":null,"action_items":null}'
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(raw, request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


def test_deep_nesting_is_sanitized():
    with pytest.raises(CandidateFormatError):
        parse_group_candidate('[' * 2000 + ']' * 2000, request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


@pytest.mark.parametrize('content', ['', '  ', 'null', '123', '"text"', 'before {}', '{', '[]{}'])
def test_invalid_framing(content):
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(content, request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


def test_missing_unrequested_key_and_wrong_group_rejected():
    request = request_for(['decision_log'])
    with pytest.raises(CandidateFormatError):
        parse_group_candidate('{"decision_log":[],"action_items":null}', request, schema_version='candidate-v3', stage='group_a')
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(json.dumps(payload_for(A, ['decision_log'])), request_for(['follow_up_items']), schema_version='candidate-v3', stage='group_b')


def test_group_b_summary_mask_and_type():
    for value in (None, []):
        raw = {'follow_up_items': None, 'timeline_events': None, 'meeting_summary': value}
        with pytest.raises((CandidateFormatError, CandidateRequestMismatchError)):
            parse_group_candidate(json.dumps(raw), request_for(['meeting_summary']), schema_version='candidate-v3', stage='group_b')
    raw = {'follow_up_items': [], 'timeline_events': None, 'meeting_summary': SUMMARY}
    with pytest.raises(CandidateRequestMismatchError):
        parse_group_candidate(json.dumps(raw), request_for(['follow_up_items']), schema_version='candidate-v3', stage='group_b')


def test_whole_group_rejected_if_one_artifact_invalid():
    raw = {'decision_log': [DECISION, {**DECISION, 'decision': ''}], 'open_issues': None, 'action_items': None}
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(json.dumps(raw), request_for(['decision_log']), schema_version='candidate-v3', stage='group_a')


def test_group_payload_order_and_input_snapshot():
    raw = {'action_items': None, 'open_issues': None, 'decision_log': [DECISION, {**DECISION, 'decision': 'Thứ Sáu ', 'source_segment_ids': ['other']}]}
    request = request_for(['decision_log'])
    original = request.model_dump(mode='json')
    group = parse_group_candidate('  ' + json.dumps(raw, ensure_ascii=False) + '  ', request, schema_version='candidate-v3', stage='group_a')
    before = group.model_dump()
    result = aggregate_group_candidates(request, group, None)
    assert [item.decision for item in result.decision_log] == ['Giữ nguyên ', 'Thứ Sáu ']
    assert group.model_dump() == before
    assert request.model_dump(mode='json') == original


def test_aggregate_is_not_a_group_and_stage_is_mandatory():
    request = request_for(['decision_log'])
    aggregate = {**payload_for(A, ['decision_log']), **payload_for(B, [])}
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(json.dumps(aggregate), request, schema_version='candidate-v3', stage='group_a')
    with pytest.raises(TypeError):
        parse_group_candidate('{}', request, schema_version='candidate-v3')


def test_group_mask_error_classification():
    request = request_for(['decision_log'])
    raw = {'decision_log': None, 'open_issues': None, 'action_items': None}
    with pytest.raises(CandidateRequestMismatchError):
        parse_group_candidate(json.dumps(raw), request, schema_version='candidate-v3', stage='group_a')
    raw['decision_log'] = {}
    with pytest.raises(CandidateFormatError):
        parse_group_candidate(json.dumps(raw), request, schema_version='candidate-v3', stage='group_a')


def test_empty_lists_accepted_when_requested():
    request = request_for(['decision_log', 'open_issues', 'action_items'])
    group = parse_group_candidate('{"decision_log":[],"open_issues":[],"action_items":[]}', request, schema_version='candidate-v3', stage='group_a')
    assert group.decision_log == group.open_issues == group.action_items == []


def test_requested_order_and_cross_group_intersection():
    request = request_for(['timeline_events', 'action_items'])
    a = parse_group_candidate(json.dumps(payload_for(A, ['action_items'])), request, schema_version='candidate-v3', stage='group_a')
    b = parse_group_candidate(json.dumps(payload_for(B, ['timeline_events'])), request, schema_version='candidate-v3', stage='group_b')
    assert aggregate_group_candidates(request, a, b).timeline_events[0].temporal_expression == 'tuần sau'


def test_wrong_group_type_and_unexpected_group_are_rejected():
    request_a = request_for(['decision_log'])
    request_b = request_for(['follow_up_items'])
    group_a = parse_group_candidate(json.dumps(payload_for(A, ['decision_log'])), request_a, schema_version='candidate-v3', stage='group_a')
    group_b = parse_group_candidate(json.dumps(payload_for(B, ['follow_up_items'])), request_b, schema_version='candidate-v3', stage='group_b')
    with pytest.raises(ValueError):
        aggregate_group_candidates(request_a, group_b, None)
    with pytest.raises(ValueError):
        aggregate_group_candidates(request_a, group_a, group_b)


def test_vietnamese_raw_temporal_fields_preserve_exact_whitespace():
    modules = ['action_items', 'follow_up_items', 'timeline_events']
    request = request_for(modules)
    action_due = '  thứ Sáu này  '
    followup_target = '\tsau khi QA hoàn thành  '
    followup_expression = '  tuần tới '
    timeline_statement = '  Ngày mai nhóm sẽ demo MVP.  '
    timeline_expression = ' Ngày mai '
    group_a_raw = {
        'decision_log': None,
        'open_issues': None,
        'action_items': [{
            'task': 'Gửi bản ghi chú', 'owner': None, 'raw_due_expression': action_due,
            'priority': None, 'context': None, 'source_segment_ids': ['action'],
            'temporal_source_segment_ids': ['action'], 'temporal_context_candidate': None,
        }],
    }
    group_b_raw = {
        'follow_up_items': [{
            'item': 'Kiểm tra tiến độ', 'responsible_party': None,
            'target_trigger_or_date': followup_target,
            'temporal_expression': followup_expression, 'source_segment_ids': ['follow'],
            'temporal_source_segment_ids': ['follow'], 'temporal_context_candidate': None,
        }],
        'timeline_events': [{
            'event': 'Demo MVP', 'event_type': 'demo', 'raw_statement': timeline_statement,
            'temporal_expression': timeline_expression, 'source_segment_ids': ['timeline'],
            'temporal_source_segment_ids': ['timeline'], 'temporal_context_candidate': None,
        }],
        'meeting_summary': None,
    }
    group_a = parse_group_candidate(json.dumps(group_a_raw, ensure_ascii=False), request, schema_version='candidate-v3', stage='group_a')
    group_b = parse_group_candidate(json.dumps(group_b_raw, ensure_ascii=False), request, schema_version='candidate-v3', stage='group_b')
    aggregate = aggregate_group_candidates(request, group_a, group_b)
    assert group_a.action_items[0].raw_due_expression == action_due
    assert aggregate.action_items[0].raw_due_expression == action_due
    assert aggregate.follow_up_items[0].target_trigger_or_date == followup_target
    assert aggregate.follow_up_items[0].temporal_expression == followup_expression
    assert aggregate.timeline_events[0].raw_statement == timeline_statement
    assert aggregate.timeline_events[0].temporal_expression == timeline_expression
