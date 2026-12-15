"""Conflict operations over one immutable, request-bound safeguard snapshot."""
from dataclasses import dataclass, field
from hashlib import sha256
import pickle

from app.services.grouped_safeguards import (
    GroupedSafeguardedExtraction, SafeguardedAction, SafeguardedDecision, SafeguardedIssue,
)
from app.services.grouped_publication_models import ArtifactDisposition
from app.services.grouped_temporal import IndependentResolution
from app.services.validation_models import EvidenceVerificationFailure, REVIEW_REASON_ORDER


@dataclass(frozen=True, slots=True)
class ConflictAction:
    source: SafeguardedAction = field(repr=False)
    target_id: str
    owner: str | None = field(repr=False)
    priority: str | None = field(repr=False)
    context: str | None = field(repr=False)
    raw_due_expression: str | None = field(repr=False)
    independent_temporal: object = field(repr=False)
    publication_resolution: IndependentResolution | None = field(repr=False)
    optional_review_reasons: tuple[str, ...]
    temporal_review_reasons: tuple[str, ...]
    review_reasons: tuple[str, ...]
    resolved_pending_relationships: tuple = field(repr=False)


@dataclass(frozen=True, slots=True)
class ConflictDecision:
    source: SafeguardedDecision = field(repr=False)
    target_id: str
    decision: str = field(repr=False)
    rationale: str | None = field(repr=False)
    alternatives_considered: str | None = field(repr=False)
    review_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConflictIssue:
    source: SafeguardedIssue = field(repr=False)
    target_id: str
    issue_or_question: str = field(repr=False)
    raised_by: str | None = field(repr=False)
    blocker_severity: str | None = field(repr=False)
    review_reasons: tuple[str, ...]


def _ordered(reasons):
    return tuple(reason for reason in REVIEW_REASON_ORDER if reason in reasons)


def _interval(item):
    if item is None:
        return None
    result = item.resolution
    if result.status == 'exact_date':
        return result.resolved_date, result.resolved_date
    if result.status == 'date_range':
        return result.start_date, result.end_date
    return None


def _derive(state):
    if type(state) is not GroupedSafeguardedExtraction:
        raise ValueError()
    state.validate()
    verified = state.mandatory.verified
    claims = {v.claim.claim_id: v.claim for v in verified.validated_output.verdicts}
    by_target = {a.target_id: a for a in state.actions}
    decisions_by_target = {item.target_id: item for item in state.decisions}
    issues_by_target = {item.target_id: item for item in state.issues}
    eligible = set(state.eligible_target_ids)
    relationships = verified.validated_output.relationships
    clears, downgrades = set(), set()
    same_pairs = {frozenset((r.left_claim_id, r.right_claim_id)) for r in relationships if r.kind == 'same_temporal_target'}

    def _unsafe():
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Conflicting evidence cannot be safely published.',
                                          diagnostic_category='unsafe_conflict')

    def present(claim):
        if claim.target_id not in eligible:
            return False
        if claim.module == 'meeting_summary':
            return True
        if claim.module == 'decision_log':
            return (claim.claim_type in {'decision', 'active_state'}
                    or getattr(decisions_by_target[claim.target_id], claim.claim_type) is not None)
        if claim.module == 'open_issues':
            return (claim.claim_type in {'issue_or_question', 'unresolved_state'}
                    or getattr(issues_by_target[claim.target_id], claim.claim_type) is not None)
        item = by_target[claim.target_id]
        if claim.claim_type == 'task':
            return True
        if claim.claim_type == 'temporal_context':
            return item.temporal is not None and bool(item.temporal.context_source_ids)
        return getattr(item, claim.claim_type) is not None

    def embedded(claim):
        for item in state.actions:
            if item.target_id in eligible and any(value is not None and claim.content in value for value in
                    (item.task, item.owner, item.priority, item.context, item.raw_due_expression)):
                return True
        for item in state.decisions:
            if item.target_id in eligible and any(value is not None and claim.content in value for value in
                    (item.decision, item.rationale, item.alternatives_considered)):
                return True
        for item in state.issues:
            if item.target_id in eligible and any(value is not None and claim.content in value for value in
                    (item.issue_or_question, item.raised_by, item.blocker_severity)):
                return True
        return any(c.module == 'meeting_summary' and c.target_id in eligible and claim.content in c.content
                   for c in claims.values())

    rejected = {}
    for item in state.actions:
        if not item.pending_relationships:
            continue
        raw_id = f'{item.target_id}.raw_due_expression'
        allowed = False
        for relation in item.pending_relationships:
            other_id = relation.right_claim_id if relation.left_claim_id == raw_id else relation.left_claim_id
            other = claims[other_id]
            if (other.target_id in eligible and other.module == 'action_items'
                    and other.claim_type in {'owner', 'priority', 'context', 'raw_due_expression'}
                    and present(other)):
                allowed = True
        if not allowed:
            rejected[item.target_id] = ArtifactDisposition(item.target_id, 'rejected', 'raw_evidence_invalid', (raw_id,), None)
    eligible.difference_update(rejected)

    for relation in relationships:
        if relation.kind == 'duplicate':
            continue
        left, right = claims[relation.left_claim_id], claims[relation.right_claim_id]
        if relation.kind == 'same_temporal_target':
            if left.target_id not in eligible or right.target_id not in eligible:
                continue
            a, b = by_target[left.target_id], by_target[right.target_id]
            ia, ib = _interval(a.temporal), _interval(b.temporal)
            if ia is not None and ib is not None and (ia[1] < ib[0] or ib[1] < ia[0]):
                for item in (a, b):
                    if item.raw_due_expression is None or item.pending_relationships or item.temporal is None:
                        _unsafe()
                    if item.raw_due_expression in item.task or (item.context is not None and item.raw_due_expression in item.context):
                        _unsafe()
                    downgrades.add(item.target_id)
            continue
        active = [claim for claim in (left, right) if claim.target_id in eligible]
        if len(active) < 2:
            for inactive in (claim for claim in (left, right) if claim.target_id not in eligible):
                for claim in active:
                    if inactive.content in claim.content:
                        _unsafe()
                    if embedded(inactive):
                        _unsafe()
            continue
        active_present = [claim for claim in active if present(claim)]
        for claim in active:
            if not present(claim) and embedded(claim):
                _unsafe()
        if len(active_present) < 2:
            continue
        if (left.claim_type == right.claim_type == 'raw_due_expression'
                and frozenset((left.claim_id, right.claim_id)) in same_pairs):
            a, b = by_target[left.target_id], by_target[right.target_id]
            ia, ib = _interval(a.temporal), _interval(b.temporal)
            if ia is not None and ib is not None and (ia[1] < ib[0] or ib[1] < ia[0]):
                continue
        removable = {'owner', 'priority', 'context', 'raw_due_expression', 'rationale', 'alternatives_considered'}
        if not all((c.module == 'action_items' and c.claim_type in removable)
                   or (c.module == 'decision_log' and c.claim_type in {'rationale', 'alternatives_considered'})
                   or (c.module == 'open_issues' and c.claim_type in {'raised_by', 'blocker_severity'})
                   for c in active_present):
            _unsafe()
        for claim in active_present:
            clears.add(claim.claim_id)

    for claim_id in clears:
        claim = claims[claim_id]
        for item in state.actions:
            if item.target_id not in eligible:
                continue
            if claim.content in item.task:
                _unsafe()
            for name in ('owner', 'priority', 'context', 'raw_due_expression'):
                field_id = f'{item.target_id}.{name}'
                value = getattr(item, name)
                if field_id not in clears and value is not None and claim.content in value:
                    _unsafe()
        if any(c.module == 'meeting_summary' and c.target_id in eligible and claim.content in c.content
               for c in claims.values()):
            _unsafe()
        for item in state.decisions:
            if item.target_id not in eligible:
                continue
            if claim.content in item.decision:
                _unsafe()
            for name in ('rationale', 'alternatives_considered'):
                field_id = f'{item.target_id}.{name}'
                value = getattr(item, name)
                if field_id not in clears and value is not None and claim.content in value:
                    _unsafe()
        for item in state.issues:
            if item.target_id not in eligible:
                continue
            if claim.content in item.issue_or_question:
                _unsafe()
            for name in ('raised_by', 'blocker_severity'):
                field_id = f'{item.target_id}.{name}'
                value = getattr(item, name)
                if field_id not in clears and value is not None and claim.content in value:
                    _unsafe()

    actions, decisions, issues = [], [], []
    for item in state.actions:
        target = item.target_id
        if target in rejected:
            continue
        values = {name: getattr(item, name) for name in ('owner', 'priority', 'context', 'raw_due_expression')}
        optional, temporal = set(item.optional_review_reasons), set(item.temporal_review_reasons)
        publication = item.temporal.resolution if item.temporal is not None else None
        for name in values:
            if f'{target}.{name}' in clears:
                values[name] = None
                optional.add('conflicting_statements')
                if name == 'owner':
                    optional.add('owner_unconfirmed')
                    request = verified.extraction.source_validated.plan.request
                    candidate = verified.extraction.source_validated.original_candidate.action_items[int(target[8:-1])]
                    mapped = {speaker for participant in request.meeting.participants for speaker in participant.speaker_ids}
                    if not any(s.id in candidate.source_segment_ids and s.speaker_id in mapped for s in request.transcript.segments):
                        optional.add('speaker_unmapped')
                if name == 'raw_due_expression':
                    publication = None
                    temporal.discard('date_range_needs_confirmation')
                    temporal.discard('temporal_unresolved')
        if item.pending_relationships and f'{target}.raw_due_expression' not in clears:
            _unsafe()
        if target in downgrades and values['raw_due_expression'] is not None:
            publication = IndependentResolution('unresolved', None, None, None, True, item.temporal.expression_source_ids)
            temporal.discard('date_range_needs_confirmation')
            temporal.update(('temporal_unresolved', 'conflicting_statements'))
        actions.append(ConflictAction(item, target, values['owner'], values['priority'], values['context'],
                       values['raw_due_expression'], item.temporal, publication, _ordered(optional), _ordered(temporal),
                       _ordered(optional | temporal), item.pending_relationships))
    for item in state.decisions:
        values = {name: getattr(item, name) for name in ('rationale', 'alternatives_considered')}
        reasons = set(item.review_reasons)
        for name in values:
            if f'{item.target_id}.{name}' in clears:
                values[name] = None
                reasons.add('conflicting_statements')
        decisions.append(ConflictDecision(item, item.target_id, item.decision, values['rationale'],
                                          values['alternatives_considered'], _ordered(reasons)))
    for item in state.issues:
        values = {name: getattr(item, name) for name in ('raised_by', 'blocker_severity')}
        reasons = set(item.review_reasons)
        for name in values:
            if f'{item.target_id}.{name}' in clears:
                values[name] = None
                reasons.add('conflicting_statements')
        issues.append(ConflictIssue(item, item.target_id, item.issue_or_question, values['raised_by'],
                                    values['blocker_severity'], _ordered(reasons)))
    targets = state.mandatory.verified.extraction.source_validated.original_targets
    decided = {d.target_id: d for d in state.dispositions}
    decided.update(rejected)
    remaining = tuple(t for t in targets if t in eligible)
    dispositions = tuple(decided[t] for t in targets if t in decided)
    if set(remaining) & set(decided) or set(remaining) | set(decided) != set(targets):
        raise ValueError()
    original = state.mandatory.verified.extraction.source_validated.original_candidate
    if original.action_items and not any(t.startswith('actions[') for t in remaining):
        _unsafe()
    if original.decision_log and not any(t.startswith('decisions[') for t in remaining):
        _unsafe()
    if original.open_issues and not any(t.startswith('issues[') for t in remaining):
        _unsafe()
    return tuple(actions), tuple(decisions), tuple(issues), remaining, dispositions


def _digest(source, actions, decisions, issues, eligible, dispositions):
    return sha256(pickle.dumps((source, actions, decisions, issues, eligible, dispositions), protocol=5)).digest()


@dataclass(frozen=True, slots=True)
class GroupedConflictProcessedExtraction:
    safeguarded: GroupedSafeguardedExtraction = field(repr=False)
    actions: tuple[ConflictAction, ...] = field(repr=False)
    decisions: tuple[ConflictDecision, ...] = field(repr=False)
    issues: tuple[ConflictIssue, ...] = field(repr=False)
    eligible_target_ids: tuple[str, ...]
    dispositions: tuple[ArtifactDisposition, ...]
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    @property
    def verified_empty_actions(self):
        self.validate()
        return self.safeguarded.verified_empty_actions

    @property
    def verified_empty_decisions(self):
        self.validate()
        return self.safeguarded.verified_empty_decisions

    @property
    def verified_empty_issues(self):
        self.validate()
        return self.safeguarded.verified_empty_issues

    @property
    def relationships(self):
        self.validate()
        return self.safeguarded.relationships

    def validate(self):
        try:
            if (type(self.safeguarded) is not GroupedSafeguardedExtraction or type(self.actions) is not tuple
                    or any(type(item) is not ConflictAction for item in self.actions) or type(self._integrity) is not bytes
                    or type(self.decisions) is not tuple
                    or any(type(item) is not ConflictDecision for item in self.decisions)
                    or type(self.issues) is not tuple
                    or any(type(item) is not ConflictIssue for item in self.issues)
                    or type(self.eligible_target_ids) is not tuple or type(self.dispositions) is not tuple
                    or any(type(item) is not ArtifactDisposition for item in self.dispositions)):
                raise ValueError()
            expected = _derive(self.safeguarded)
            if (self.actions, self.decisions, self.issues, self.eligible_target_ids, self.dispositions) != expected or self._integrity != _digest(self.safeguarded, *expected):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid conflict-processed state.') from None


class GroupedConflictProcessor:
    def process(self, safeguarded: GroupedSafeguardedExtraction) -> GroupedConflictProcessedExtraction:
        try:
            result = _derive(safeguarded)
            return GroupedConflictProcessedExtraction(safeguarded, *result, _digest(safeguarded, *result))
        except EvidenceVerificationFailure as error:
            if error.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid conflict input.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid conflict input.') from None
