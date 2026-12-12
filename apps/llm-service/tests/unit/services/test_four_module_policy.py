from itertools import combinations_with_replacement
from types import SimpleNamespace

import pytest

from app.services.grouped_verification_models import _relationship_rule, _verdict_rule


ENDPOINTS = {
    'N': ('meeting_summary', 'overview'), 'B': ('action_items', 'task'),
    'R': ('action_items', 'owner'), 'I': ('open_issues', 'raised_by'),
    'P': ('action_items', 'priority'), 'S': ('open_issues', 'blocker_severity'),
    'E': ('action_items', 'raw_due_expression'), 'C': ('action_items', 'temporal_context'),
}
ALLOWED = {frozenset(p.split('-')) for p in ('N-N N-B N-R N-I N-P N-S N-E N-C B-B R-R I-I P-P S-S E-E E-C C-C').split()}


def claim(module, kind, suffix):
    return SimpleNamespace(module=module, claim_type=kind, claim_id=suffix, target_id=suffix)


def test_cr01_conflict_matrix_has_exact_allowed_and_forbidden_pair_counts():
    pairs = list(combinations_with_replacement(ENDPOINTS, 2))
    assert len(ENDPOINTS) == 8
    assert len(pairs) == 36
    assert len(ALLOWED) == 16
    assert sum(frozenset(pair) not in ALLOWED for pair in pairs) == 20


@pytest.mark.parametrize('pair', list(combinations_with_replacement(ENDPOINTS, 2)))
def test_conflict_matrix(pair):
    a, b = (claim(*ENDPOINTS[k], str(i)) for i, k in enumerate(pair))
    if frozenset(pair) in ALLOWED:
        _relationship_rule('conflict', a, b)
    else:
        with pytest.raises(ValueError):
            _relationship_rule('conflict', a, b)


@pytest.mark.parametrize('module,kind', [('follow_up_items', 'item'), ('timeline_events', 'event')])
def test_deferred_claims_and_relationships_are_rejected(module, kind):
    a, b = claim(module, kind, 'a'), claim(module, kind, 'b')
    with pytest.raises(ValueError):
        _relationship_rule('duplicate', a, b)
    with pytest.raises(ValueError):
        _verdict_rule(a, SimpleNamespace(reason=None, status='supported', reference_kind=None, temporal_orientation=None))


@pytest.mark.parametrize('module,kind', [
    ('follow_up_items', 'temporal_expression'), ('timeline_events', 'temporal_expression'),
    ('follow_up_items', 'target_trigger_or_date'), ('timeline_events', 'event_type'),
    ('follow_up_items', 'temporal_applicability'),
])
def test_removed_endpoint_families_rejected(module, kind):
    deferred = claim(module, kind, 'a')
    action = claim('action_items', 'raw_due_expression', 'b')
    for relation in ('same_temporal_target', 'conflict'):
        with pytest.raises(ValueError):
            _relationship_rule(relation, deferred, action)
    with pytest.raises(ValueError):
        _verdict_rule(deferred, SimpleNamespace(reason=None, status='supported', reference_kind=None, temporal_orientation=None))
