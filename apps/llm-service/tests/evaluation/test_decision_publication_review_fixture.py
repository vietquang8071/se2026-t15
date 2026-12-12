import json
from pathlib import Path


FIXTURE = Path(__file__).parent / 'fixtures/decision_publication_review.json'
REQUIRED_DIMENSIONS = {
    'consensus', 'authority', 'forbidden-proposal', 'supersession', 'uncertain-lifecycle',
    'negative-decision', 'conditional-decision', 'temporary-decision', 'distinct-scope',
    'optional-field-safety', 'conflict', 'duplicate', 'strict-absence', 'fail-closed',
}


def test_independent_decision_publication_gold_and_forbidden_annotations_are_source_valid():
    fixture = json.loads(FIXTURE.read_text(encoding='utf-8'))
    assert fixture['schema_version'] == 'decision-publication-review-v1'
    assert 'no extraction or verification predictions' in fixture['annotation_basis']
    assert len({case['case_id'] for case in fixture['cases']}) == len(fixture['cases'])
    assert REQUIRED_DIMENSIONS <= {dimension for case in fixture['cases'] for dimension in case['dimensions']}

    for case in fixture['cases']:
        source_ids = [segment['id'] for segment in case['transcript']]
        assert source_ids and len(source_ids) == len(set(source_ids))
        for annotation in (*case['gold_decisions'], *case['forbidden_artifacts']):
            assert annotation['decision'].strip()
            assert annotation['source_segment_ids']
            assert set(annotation['source_segment_ids']) <= set(source_ids)
        for gold in case['gold_decisions']:
            assert gold['rationale'] is None or gold['rationale'].strip()
            assert gold['alternatives_considered'] is None or gold['alternatives_considered'].strip()

    authority = next(
        case for case in fixture['cases']
        if case['case_id'] == 'evidenced-delegated-authority'
    )
    assert authority['transcript'][1]['text'] == 'Lan xác nhận: Tôi chốt dùng Azure cho staging.'
    assert authority['gold_decisions'][0]['source_segment_ids'] == ['seg-001', 'seg-002']

    supersession = next(
        case for case in fixture['cases']
        if case['case_id'] == 'same-scope-supersession'
    )
    assert supersession['gold_decisions'] == [{
        'decision': 'Thay Redis bằng PostgreSQL cho MVP',
        'rationale': None,
        'alternatives_considered': 'Redis',
        'source_segment_ids': ['seg-002'],
    }]
