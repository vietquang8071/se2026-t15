import pytest

from app.services.grouped_publication_models import ArtifactDisposition


@pytest.mark.parametrize('kind,cause,basis,representative', [
    ('retained', 'publication_gates_passed', ('actions[0].task',), None),
    ('source_invalid', 'invalid_source_reference', (), None),
    ('rejected', 'mandatory_not_supported', ('actions[0].task',), None),
    ('rejected', 'unsafe_optional_removal', ('actions[0].owner',), None),
    ('rejected', 'raw_evidence_invalid', ('actions[0].raw_due_expression',), None),
    ('rejected', 'temporal_not_publishable', ('actions[0].raw_due_expression',), None),
    ('lifecycle_excluded', 'business_lifecycle_exclusion', ('actions[0].task',), None),
    ('duplicate_suppressed', 'direct_duplicate', ('actions[0].task', 'actions[1].task'), 'actions[1]'),
])
def test_allowed_pairs(kind, cause, basis, representative):
    assert ArtifactDisposition('actions[0]', kind, cause, basis, representative).kind == kind


@pytest.mark.parametrize('values', [
    ('actions[0]', 'retained', 'mandatory_not_supported', ('actions[0].task',), None),
    ('actions[0]', 'rejected', 'mandatory_not_supported', ['actions[0].task'], None),
    ('actions[0]', 'rejected', 'mandatory_not_supported', ('x', 'x'), None),
    ('actions[0]', 'source_invalid', 'invalid_source_reference', ('x',), None),
    ('actions[0]', 'rejected', 'mandatory_not_supported', (), None),
    ('actions[0]', 'duplicate_suppressed', 'direct_duplicate', ('x',), None),
    ('actions[0]', 'duplicate_suppressed', 'direct_duplicate', ('x',), 'actions[0]'),
    ('actions[0]', 'rejected', 'mandatory_not_supported', ('x',), 'actions[1]'),
    ('actions[00]', 'rejected', 'mandatory_not_supported', ('x',), None),
    (True, 'rejected', 'mandatory_not_supported', ('x',), None),
    ('actions[0]', 'rejected', 'mandatory_not_supported', (True,), None),
])
def test_invalid_structure(values):
    with pytest.raises(ValueError):
        ArtifactDisposition(*values)
