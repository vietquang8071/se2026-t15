"""Structural V15 verdict validation, bound to an executed extraction attempt."""
from dataclasses import dataclass, field, replace
from hashlib import sha256

from app.schemas.candidates import _raw_candidate_data
from app.schemas.verification import EvidenceVerificationOutputV15, VerificationCheckV15, VerificationRelationshipV15
from app.services.grouped_claims import GroupedClaimIdentity
from app.services.grouped_execution_models import GroupedExecutionResult
from app.services.validation_models import EvidenceVerificationFailure


_FAMILIES = {
    ('meeting_summary', 'overview'): 'narrative', ('meeting_summary', 'key_topic'): 'narrative',
    ('action_items', 'task'): 'qualification', ('action_items', 'owner'): 'optional',
    ('action_items', 'priority'): 'optional', ('action_items', 'context'): 'optional',
    ('action_items', 'raw_due_expression'): 'temporal', ('action_items', 'temporal_context'): 'temporal_context',
    ('action_items', 'absence'): 'absence',
    ('decision_log', 'decision'): 'business', ('decision_log', 'active_state'): 'qualification',
    ('decision_log', 'rationale'): 'optional', ('decision_log', 'alternatives_considered'): 'optional',
    ('decision_log', 'absence'): 'absence',
    ('open_issues', 'issue_or_question'): 'business', ('open_issues', 'unresolved_state'): 'qualification',
    ('open_issues', 'raised_by'): 'optional', ('open_issues', 'blocker_severity'): 'optional',
    ('open_issues', 'absence'): 'absence',
    ('follow_up_items', 'item'): 'business', ('follow_up_items', 'active_state'): 'qualification',
    ('follow_up_items', 'responsible_party'): 'optional', ('follow_up_items', 'target_trigger_or_date'): 'raw_target',
    ('follow_up_items', 'temporal_expression'): 'temporal', ('follow_up_items', 'temporal_context'): 'temporal_context',
    ('follow_up_items', 'temporal_applicability'): 'applicability', ('follow_up_items', 'absence'): 'absence',
    ('timeline_events', 'event'): 'business', ('timeline_events', 'event_state'): 'qualification',
    ('timeline_events', 'event_type'): 'event_classification', ('timeline_events', 'raw_statement'): 'verbatim',
    ('timeline_events', 'temporal_expression'): 'temporal', ('timeline_events', 'temporal_context'): 'temporal_context',
    ('timeline_events', 'absence'): 'absence',
}
_REASON = {
    'narrative': ({'insufficient_context', 'conflicting_statements'}, {'negated', 'superseded'}),
    'qualification': ({'insufficient_context', 'conflicting_statements', 'conditional_only'}, {'negated', 'superseded', 'not_qualified', 'conditional_only', 'cancelled', 'completed'}),
    'optional': ({'insufficient_context', 'conflicting_statements'}, {'negated', 'superseded'}),
    'temporal': ({'insufficient_context', 'conflicting_deadlines', 'conditional_only', 'dependency_only'}, {'negated', 'superseded', 'conditional_only', 'dependency_only'}),
    'temporal_context': ({'insufficient_context', 'conflicting_deadlines'}, {'negated', 'superseded'}),
    'absence': ({'insufficient_context'}, set()),
    'business': ({'insufficient_context', 'conflicting_statements'}, {'negated', 'superseded'}),
    'raw_target': ({'insufficient_context', 'conflicting_statements'}, {'negated', 'superseded'}),
    'event_classification': ({'insufficient_context', 'conflicting_statements'}, {'negated', 'superseded'}),
    'verbatim': ({'insufficient_context'}, set()),
    'applicability': ({'insufficient_context'}, set()),
}
_LIFECYCLE = {
    ('action_items', 'task'): {'not_qualified', 'cancelled', 'completed'},
    ('decision_log', 'active_state'): {'not_qualified'},
    ('open_issues', 'unresolved_state'): {'not_qualified', 'resolved'},
    ('follow_up_items', 'active_state'): {'not_qualified', 'cancelled', 'completed'},
    ('timeline_events', 'event_state'): {'not_qualified', 'cancelled'},
}
_CONFLICT_FAMILIES = {
    ('meeting_summary', 'overview'): 'N', ('meeting_summary', 'key_topic'): 'N',
    ('action_items', 'context'): 'N', ('action_items', 'task'): 'B',
    ('action_items', 'owner'): 'R', ('action_items', 'priority'): 'P',
    ('action_items', 'raw_due_expression'): 'E', ('action_items', 'temporal_context'): 'C',
    ('decision_log', 'decision'): 'B', ('decision_log', 'active_state'): 'B',
    ('decision_log', 'rationale'): 'N', ('decision_log', 'alternatives_considered'): 'N',
    ('open_issues', 'issue_or_question'): 'B', ('open_issues', 'unresolved_state'): 'B',
    ('open_issues', 'raised_by'): 'I', ('open_issues', 'blocker_severity'): 'S',
    ('follow_up_items', 'item'): 'B', ('follow_up_items', 'active_state'): 'B',
    ('follow_up_items', 'responsible_party'): 'R', ('follow_up_items', 'target_trigger_or_date'): 'G',
    ('follow_up_items', 'temporal_expression'): 'E', ('follow_up_items', 'temporal_context'): 'C',
    ('follow_up_items', 'temporal_applicability'): 'A',
    ('timeline_events', 'event'): 'B', ('timeline_events', 'event_state'): 'B',
    ('timeline_events', 'event_type'): 'T', ('timeline_events', 'temporal_expression'): 'E',
    ('timeline_events', 'temporal_context'): 'C',
}
_CONFLICT = {frozenset(pair.split('-')) for pair in (
    'N-N', 'N-B', 'N-R', 'N-I', 'N-P', 'N-S', 'N-T', 'N-E', 'N-C', 'N-G', 'N-A',
    'B-B', 'B-G', 'R-R', 'I-I', 'P-P', 'S-S', 'T-T', 'E-E', 'E-C', 'E-G', 'E-A', 'C-C', 'G-G', 'G-A')}
_ORDER = {'duplicate': 0, 'same_temporal_target': 1, 'conflict': 2}


def _verdict_rule(claim, check):
    family = _FAMILIES.get((claim.module, claim.claim_type))
    if family is None:
        raise ValueError()
    if check.reason is not None:
        allowed = set() if check.status == 'supported' else _REASON[family][0 if check.status == 'uncertain' else 1]
        if family == 'qualification' and check.status == 'unsupported':
            allowed = {'negated', 'superseded', 'conditional_only'} | _LIFECYCLE.get((claim.module, claim.claim_type), set())
        if check.reason not in allowed:
            raise ValueError()
    temporal = family == 'temporal'
    if temporal != (check.reference_kind is not None and check.temporal_orientation is not None):
        raise ValueError()
    if not temporal and (check.reference_kind is not None or check.temporal_orientation is not None):
        raise ValueError()


def _relationship_rule(kind, left, right):
    if left.claim_id == right.claim_id or left.claim_type == 'absence' or right.claim_type == 'absence':
        raise ValueError()
    a, b = (left.module, left.claim_type), (right.module, right.claim_type)
    if kind == 'duplicate':
        if a != b or a not in {('action_items', 'task'), ('meeting_summary', 'key_topic'),
                                ('decision_log', 'decision'), ('open_issues', 'issue_or_question'),
                                ('follow_up_items', 'item'), ('timeline_events', 'event')} or left.target_id == right.target_id:
            raise ValueError()
    elif kind == 'same_temporal_target':
        temporal = {('action_items', 'raw_due_expression'), ('follow_up_items', 'temporal_expression'),
                    ('timeline_events', 'temporal_expression')}
        if a not in temporal or b not in temporal:
            raise ValueError()
    elif kind == 'conflict':
        if a not in _CONFLICT_FAMILIES or b not in _CONFLICT_FAMILIES or frozenset((_CONFLICT_FAMILIES[a], _CONFLICT_FAMILIES[b])) not in _CONFLICT:
            raise ValueError()
    else:
        raise ValueError()


@dataclass(frozen=True, slots=True)
class VerificationVerdictV15:
    claim: GroupedClaimIdentity = field(repr=False)
    status: str = field(repr=False)
    reason: str | None = field(repr=False)
    reference_kind: str | None = field(repr=False)
    temporal_orientation: str | None = field(repr=False)


@dataclass(frozen=True, slots=True)
class ValidatedVerificationRelationship:
    kind: str = field(repr=False)
    left_claim_id: str = field(repr=False)
    right_claim_id: str = field(repr=False)


def _binding(extraction, verdicts, relationships):
    context = extraction.executed_groups[0].metadata.context
    data = (context.execution_id, extraction.source_validated._binding,
            tuple((g.metadata.stage, g.metadata.requested_modules, g.metadata.profile,
                   g.metadata.provider, g.metadata.requested_model_id, g.metadata.returned_model_id,
                   g.metadata.started_at, g.metadata.completed_at, g.metadata.token_usage,
                   g.metadata.effective_settings, g.metadata.candidate_binding) for g in extraction.executed_groups),
            extraction.extraction_completed_at,
            tuple((v.claim, v.status, v.reason, v.reference_kind, v.temporal_orientation) for v in verdicts),
            tuple((r.kind, r.left_claim_id, r.right_claim_id) for r in relationships))
    # Claim repr hides content, so include all claim fields in the integrity input.
    claims = tuple((v.claim.request_id, v.claim.transcript_revision_id, v.claim.claim_id, v.claim.target_id,
                    v.claim.module, v.claim.claim_type, v.claim.content, v.claim.source_segment_ids) for v in verdicts)
    return sha256(repr((data, claims)).encode()).digest()


def _validate_content(extraction, verdicts, relationships):
    if type(verdicts) is not tuple or type(relationships) is not tuple:
        raise ValueError()
    claims = extraction.source_validated.claims
    if len(verdicts) != len(claims):
        raise ValueError()
    by_id = {}
    for verdict, claim in zip(verdicts, claims, strict=True):
        if (type(verdict) is not VerificationVerdictV15 or type(verdict.claim) is not GroupedClaimIdentity
                or verdict.claim != claim or type(verdict.status) is not str
                or any(value is not None and type(value) is not str for value in
                       (verdict.reason, verdict.reference_kind, verdict.temporal_orientation))):
            raise ValueError()
        checked = VerificationCheckV15.model_validate({'claim_id': claim.claim_id, 'status': verdict.status, 'reason': verdict.reason,
                    'reference_kind': verdict.reference_kind, 'temporal_orientation': verdict.temporal_orientation})
        _verdict_rule(claim, checked)
        by_id[claim.claim_id] = claim
    identities = []
    kinds_by_pair = {}
    for relation in relationships:
        if (type(relation) is not ValidatedVerificationRelationship
                or any(type(value) is not str for value in (relation.kind, relation.left_claim_id, relation.right_claim_id))):
            raise ValueError()
        checked = VerificationRelationshipV15.model_validate({'kind': relation.kind, 'left_claim_id': relation.left_claim_id, 'right_claim_id': relation.right_claim_id})
        left, right = by_id[checked.left_claim_id], by_id[checked.right_claim_id]
        _relationship_rule(checked.kind, left, right)
        if checked.left_claim_id >= checked.right_claim_id:
            raise ValueError()
        identity = (checked.kind, checked.left_claim_id, checked.right_claim_id)
        if identity in identities:
            raise ValueError()
        pair = identity[1:]
        kinds_by_pair.setdefault(pair, set()).add(checked.kind)
        if 'duplicate' in kinds_by_pair[pair] and len(kinds_by_pair[pair]) > 1:
            raise ValueError()
        identities.append(identity)
    if identities != sorted(identities, key=lambda item: (_ORDER[item[0]], item[1], item[2])):
        raise ValueError()


@dataclass(frozen=True, slots=True)
class ValidatedV15Output:
    extraction: GroupedExecutionResult = field(repr=False)
    verdicts: tuple[VerificationVerdictV15, ...] = field(repr=False)
    relationships: tuple[ValidatedVerificationRelationship, ...] = field(repr=False)
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if type(self.extraction) is not GroupedExecutionResult or type(self._integrity) is not bytes:
                raise ValueError()
            self.extraction.validate()
            _validate_content(self.extraction, self.verdicts, self.relationships)
            if self._integrity != _binding(self.extraction, self.verdicts, self.relationships):
                raise ValueError()
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid trusted verifier state.') from None


def validate_v15_output(extraction: GroupedExecutionResult, output: EvidenceVerificationOutputV15) -> ValidatedV15Output:
    try:
        if type(extraction) is not GroupedExecutionResult:
            raise ValueError()
        extraction.validate()
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid trusted extraction state.') from None
    try:
        if type(output) is not EvidenceVerificationOutputV15 or type(output.checks) is not list or type(output.relationships) is not list:
            raise ValueError()
        if any(type(item) is not VerificationCheckV15 for item in output.checks) or any(type(item) is not VerificationRelationshipV15 for item in output.relationships):
            raise ValueError()
        for item in output.checks:
            if (type(item.claim_id) is not str or type(item.status) is not str
                    or any(value is not None and type(value) is not str for value in
                           (item.reason, item.reference_kind, item.temporal_orientation))):
                raise ValueError()
        for item in output.relationships:
            if any(type(value) is not str for value in (item.kind, item.left_claim_id, item.right_claim_id)):
                raise ValueError()
        checked = EvidenceVerificationOutputV15.model_validate(_raw_candidate_data(output))
        expected = extraction.source_validated.claims
        checks = {check.claim_id: check for check in checked.checks}
        if len(checks) != len(checked.checks) or set(checks) != {claim.claim_id for claim in expected}:
            raise ValueError()
        verdicts = tuple(VerificationVerdictV15(replace(claim), checks[claim.claim_id].status, checks[claim.claim_id].reason,
                           checks[claim.claim_id].reference_kind, checks[claim.claim_id].temporal_orientation) for claim in expected)
        relations = []
        for item in checked.relationships:
            left, right = sorted((item.left_claim_id, item.right_claim_id))
            relations.append(ValidatedVerificationRelationship(item.kind, left, right))
        relations = tuple(sorted(relations, key=lambda item: (_ORDER[item.kind], item.left_claim_id, item.right_claim_id)))
        _validate_content(extraction, verdicts, relations)
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        raise EvidenceVerificationFailure('INVALID_STRUCTURED_OUTPUT', 'Invalid verifier output.') from None
    return ValidatedV15Output(extraction, verdicts, relations, _binding(extraction, verdicts, relations))
