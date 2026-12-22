import json
from pathlib import Path


FIXTURE = Path(__file__).parent / 'fixtures/issue_publication_review.json'
REQUIRED_DIMENSIONS = {
    'unresolved-after-assignment', 'proposed-solution-not-resolution', 'resolved-exclusion',
    'partial-resolution', 'reopened', 'deferred', 'material-scope', 'self-contained-core',
    'raiser-versus-owner', 'unknown-attribution', 'explicit-severity', 'missing-severity',
    'valid-action-overlap', 'strict-absence',
}


def test_independent_issue_gold_and_forbidden_annotations_are_source_valid():
    fixture = json.loads(FIXTURE.read_text(encoding='utf-8'))
    assert fixture['schema_version'] == 'issue-publication-review-v1'
    assert 'no extraction or verification predictions' in fixture['annotation_basis']
    assert len({case['case_id'] for case in fixture['cases']}) == len(fixture['cases'])
    assert REQUIRED_DIMENSIONS <= {dimension for case in fixture['cases'] for dimension in case['dimensions']}

    for case in fixture['cases']:
        source_ids = [segment['id'] for segment in case['transcript']]
        assert source_ids and len(source_ids) == len(set(source_ids))
        for annotation in (*case['gold_issues'], *case['forbidden_artifacts']):
            assert annotation['issue_or_question'].strip()
            assert annotation['source_segment_ids']
            assert set(annotation['source_segment_ids']) <= set(source_ids)
        for gold in case['gold_issues']:
            assert gold['raised_by'] is None or gold['raised_by'].strip()
            assert gold['blocker_severity'] in (None, 'High', 'Medium', 'Low')
        for forbidden in case['forbidden_artifacts']:
            assert forbidden['reason'].strip()
