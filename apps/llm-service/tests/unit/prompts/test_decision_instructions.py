from pathlib import Path


def test_decision_instructions_cover_d02_without_extending_candidate_schema():
    prompt = (Path(__file__).parents[3] / 'app/prompts/extract_v1_2/modules/decision_log.md').read_text()
    lowered = prompt.lower()

    for concept in ('consensus', 'authority', 'supersede', 'negative choices', 'temporary duration', 'conditions'):
        assert concept in lowered
    assert 'rationale' in lowered and 'alternatives_considered' in lowered
    assert all(f'`{field}`' in prompt for field in ('decision', 'rationale', 'alternatives_considered', 'source_segment_ids'))
    assert 'do not add ids, timestamps, lifecycle flags, authority fields' in lowered
