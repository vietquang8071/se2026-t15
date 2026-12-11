from app.services.grouped_publication import GroupedPublicationProcessor
from app.services.grouped_response_builder import GroupedResponseBuilder
from app.services.temporal_resolver import TemporalResolver
from test_grouped_safeguards import decision, setup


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
