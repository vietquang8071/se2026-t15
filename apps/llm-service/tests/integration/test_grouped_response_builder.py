from app.services.grouped_publication import GroupedPublicationProcessor
from app.services.grouped_response_builder import GroupedResponseBuilder
from app.services.temporal_resolver import TemporalResolver
from test_grouped_execution import action
from test_grouped_safeguards import decision, issue, setup


def build(decisions, *, statuses=None):
    _, mandatory = setup([], 'meeting', statuses, decisions=decisions)
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)
    return GroupedResponseBuilder().build(state)


def test_decision_response_sorts_by_numeric_own_start_then_original_index():
    late, early, tied = decision('late'), decision('early'), decision('tied')
    late['source_segment_ids'] = ['seg-a2']
    tied['source_segment_ids'] = ['seg-a1']
    response = build([late, early, tied])

    items = response.modules.decision_log
    assert [(item.id, item.decision, item.source_timestamp, item.source_segment_ids) for item in items] == [
        ('DEC-001', 'early', '00:00:12.500', ['seg-a1']),
        ('DEC-002', 'tied', '00:00:12.500', ['seg-a1']),
        ('DEC-003', 'late', '00:00:18.300', ['seg-a2']),
    ]


def test_decision_response_preserves_nulls_and_optional_review():
    candidate = decision('conditional choice')
    candidate['rationale'] = 'Only if QA passes'
    candidate['alternatives_considered'] = None
    response = build([candidate], statuses={'decisions[0].rationale': {'status': 'unsupported', 'reason': None}})

    item, = response.modules.decision_log
    assert item.decision == 'conditional choice'
    assert item.rationale is item.alternatives_considered is None
    assert item.needs_review is True
    assert item.review_reasons == ['evidence_unverified']


def test_empty_decision_response_is_empty_only_for_supported_original_absence():
    response = build([])
    assert response.modules.decision_log == []


def test_issue_response_sorts_by_numeric_own_start_then_original_index():
    late, early, tied = issue('late issue'), issue('early issue'), issue('tied issue')
    late['source_segment_ids'] = ['seg-a2']
    tied['source_segment_ids'] = ['seg-a1']
    _, mandatory = setup([], 'meeting', issues=[late, early, tied])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    response = GroupedResponseBuilder().build(state)

    items = response.modules.open_issues
    assert [(item.id, item.issue_or_question, item.source_timestamp, item.source_segment_ids, item.status)
            for item in items] == [
        ('ISS-001', 'early issue', '00:00:12.500', ['seg-a1'], 'Unresolved'),
        ('ISS-002', 'tied issue', '00:00:12.500', ['seg-a1'], 'Unresolved'),
        ('ISS-003', 'late issue', '00:00:18.300', ['seg-a2'], 'Unresolved'),
    ]


def test_issue_response_preserves_nulls_and_optional_review():
    candidate = issue('Database timeout remains unresolved', raised_by='Lan', blocker_severity='High')
    _, mandatory = setup([], 'meeting',
        {'issues[0].raised_by': {'status': 'unsupported', 'reason': 'negated'}}, issues=[candidate])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    response = GroupedResponseBuilder().build(state)

    item, = response.modules.open_issues
    assert item.issue_or_question == 'Database timeout remains unresolved'
    assert item.raised_by is None and item.blocker_severity == 'High'
    assert item.status == 'Unresolved'
    assert item.needs_review is True
    assert item.review_reasons == ['evidence_unverified']


def test_empty_issue_response_requires_supported_original_absence():
    response = GroupedResponseBuilder().build(
        GroupedPublicationProcessor(resolver=TemporalResolver()).process(
            setup([], 'meeting', issues=[])[1].verified))

    assert response.modules.open_issues == []


def test_mixed_group_a_response_keeps_ids_and_each_artifacts_own_sources():
    action_item = action('Investigate timeout', 'seg-a2')
    decision_item = decision('Use chunked uploads')
    issue_item = issue('Legacy uploads still fail')
    decision_item['source_segment_ids'] = ['seg-a1']
    issue_item['source_segment_ids'] = ['seg-a2']
    _, mandatory = setup([action_item], 'meeting', decisions=[decision_item],
                         modules=['action_items', 'decision_log', 'open_issues'], issues=[issue_item])
    state = GroupedPublicationProcessor(resolver=TemporalResolver()).process(mandatory.verified)

    response = GroupedResponseBuilder().build(state)

    assert [(item.id, item.source_segment_ids, item.source_timestamp)
            for item in response.modules.action_items] == [('ACT-001', ['seg-a2'], '00:00:18.300')]
    assert [(item.id, item.source_segment_ids, item.source_timestamp)
            for item in response.modules.decision_log] == [('DEC-001', ['seg-a1'], '00:00:12.500')]
    assert [(item.id, item.source_segment_ids, item.source_timestamp)
            for item in response.modules.open_issues] == [('ISS-001', ['seg-a2'], '00:00:18.300')]
