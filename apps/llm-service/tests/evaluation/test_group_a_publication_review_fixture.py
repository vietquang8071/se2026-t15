import json
from pathlib import Path


FIXTURE = Path(__file__).parent / 'fixtures/group_a_publication_review.json'
REQUIRED_DIMENSIONS = {
    'pending-commitment', 'unaccepted-proposal', 'completed-before-meeting',
    'completed-during-meeting', 'cancellation', 'confirmed-reassignment',
    'partial-completion', 'deferment', 'conditional-commitment',
    'uncertain-final-state', 'issue-action-overlap', 'issue-decision-overlap',
    'shared-evidence', 'remedy-not-resolution', 'proposal-not-decision',
}


def test_independent_group_a_review_fixture_covers_action_lifecycle_and_module_overlap():
    fixture = json.loads(FIXTURE.read_text(encoding='utf-8'))
    assert fixture['schema_version'] == 'group-a-publication-review-v1'
    assert fixture['review_status'] == 'approved'
    assert 'no extraction or verification predictions' in fixture['annotation_basis']
    assert 'do not assert a successful verified absence' in fixture['annotation_basis']
    assert 'Unrequested module arrays are empty masked slots' in fixture['annotation_basis']
    assert len({case['case_id'] for case in fixture['cases']}) == len(fixture['cases'])
    assert REQUIRED_DIMENSIONS <= {dimension for case in fixture['cases'] for dimension in case['dimensions']}

    for case in fixture['cases']:
        source_ids = [segment['id'] for segment in case['transcript']]
        assert source_ids and len(source_ids) == len(set(source_ids))
        assert set(case['requested_modules']) <= {'action_items', 'decision_log', 'open_issues'}
        for module, artifacts in (
            ('action_items', case['gold_actions']),
            ('decision_log', case['gold_decisions']),
            ('open_issues', case['gold_issues']),
        ):
            if module not in case['requested_modules']:
                assert artifacts == []
            for artifact in artifacts:
                assert artifact['content'].strip()
                assert artifact['source_segment_ids']
                assert set(artifact['source_segment_ids']) <= set(source_ids)
                if 'raw_due_expression' in artifact:
                    temporal_sources = artifact['temporal_source_segment_ids']
                    assert artifact['raw_due_expression'].strip()
                    assert temporal_sources
                    assert set(temporal_sources) <= set(source_ids)
                    assert set(temporal_sources) <= set(artifact['source_segment_ids'])
                    assert all(
                        artifact['raw_due_expression'] in segment['text']
                        for segment in case['transcript']
                        if segment['id'] in temporal_sources
                    )
                    assert 'due_date' not in artifact
                    assert 'due_date_resolution' not in artifact
                else:
                    assert 'temporal_source_segment_ids' not in artifact
        for forbidden in case['forbidden_artifacts']:
            assert forbidden['module'] in case['requested_modules']
            assert forbidden['content'].strip() and forbidden['reason'].strip()
            assert forbidden['source_segment_ids']
            assert set(forbidden['source_segment_ids']) <= set(source_ids)

    cases = {case['case_id']: case for case in fixture['cases']}
    assert cases['confirmed-reassignment']['gold_actions'][0]['owner'] == 'Lan'
    assert cases['partial-completion']['gold_actions'][0]['content'] == 'Complete file validation'
    assert 'if QA passes' in cases['conditional-commitment']['gold_actions'][0]['content']
    assert cases['uncertain-final-state']['gold_actions'] == []
    assert len(cases['issue-action-overlap']['gold_actions']) == 1
    assert len(cases['issue-action-overlap']['gold_issues']) == 1
    assert len(cases['issue-decision-overlap']['gold_decisions']) == 1
    assert len(cases['issue-decision-overlap']['gold_issues']) == 1
    mixed = cases['shared-evidence-mixed-modules']
    assert all((mixed['gold_actions'], mixed['gold_decisions'], mixed['gold_issues']))
    assert mixed['gold_decisions'][0]['source_segment_ids'] == ['seg-002']
    assert 'seg-002' in mixed['gold_issues'][0]['source_segment_ids']
    proposal = cases['proposed-remedy-with-unresolved-issue']
    assert proposal['gold_decisions'] == []
    assert proposal['gold_issues']
    assert any(item['module'] == 'decision_log' for item in proposal['forbidden_artifacts'])
    for case_id, expression in (
        ('pending-commitment', 'before Friday'),
        ('deferment', 'next sprint'),
    ):
        action, = cases[case_id]['gold_actions']
        assert action['raw_due_expression'] == expression
        assert action['temporal_source_segment_ids'] == ['seg-001']
