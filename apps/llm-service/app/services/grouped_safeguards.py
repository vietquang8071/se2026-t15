"""Apply safe optional-field safeguards before relationship gates."""
from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
import pickle

from app.services.grouped_publication_models import ArtifactDisposition, GroupedMandatoryValidatedExtraction
from app.services.grouped_temporal import (
    conflicting_deadline_retention_authorized,
    dependency_retention_authorized,
    resolve_verified_temporal,
)
from app.services.raw_span_validation import raw_span_matches
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure, REVIEW_REASON_ORDER


@dataclass(frozen=True, slots=True)
class SafeguardedAction:
    target_id: str
    task: str = field(repr=False)
    owner: str | None = field(repr=False)
    priority: str | None = field(repr=False)
    context: str | None = field(repr=False)
    raw_due_expression: str | None = field(repr=False)
    temporal: object = field(repr=False)
    optional_review_reasons: tuple[str, ...]
    temporal_review_reasons: tuple[str, ...]
    review_reasons: tuple[str, ...]
    original_candidate_json: str = field(repr=False)
    pending_relationships: tuple = field(repr=False)


@dataclass(frozen=True, slots=True)
class SafeguardedDecision:
    target_id: str
    decision: str = field(repr=False)
    rationale: str | None = field(repr=False)
    alternatives_considered: str | None = field(repr=False)
    review_reasons: tuple[str, ...]
    original_candidate_json: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class SafeguardedIssue:
    target_id: str
    issue_or_question: str = field(repr=False)
    raised_by: str | None = field(repr=False)
    blocker_severity: str | None = field(repr=False)
    review_reasons: tuple[str, ...]
    original_candidate_json: str = field(repr=False)


def _unsafe_decision_removals(mandatory, source, source_valid, verdicts, relationships):
    candidates, removals = {}, set()
    for target in mandatory.eligible_target_ids:
        if not target.startswith('decisions['):
            continue
        index = int(target.removeprefix('decisions[').removesuffix(']'))
        position = source.group_a.decision_indexes.index(index)
        candidate = source_valid.decision_log[position]
        candidates[target] = candidate
        removals.update(
            f'{target}.{name}'
            for name in ('rationale', 'alternatives_considered')
            if getattr(candidate, name) is not None and verdicts[f'{target}.{name}'].status != 'supported'
        )

    surviving_text = {
        target: [candidate.decision, *(
            getattr(candidate, name)
            for name in ('rationale', 'alternatives_considered')
            if getattr(candidate, name) is not None and f'{target}.{name}' not in removals
        )]
        for target, candidate in candidates.items()
    }
    surviving_claims = {
        target: {f'{target}.decision', f'{target}.active_state'}
        | {f'{target}.{name}' for name in ('rationale', 'alternatives_considered')
           if getattr(candidate, name) is not None and f'{target}.{name}' not in removals}
        for target, candidate in candidates.items()
    }
    unsafe = {}
    for claim_id in removals:
        target, name = claim_id.rsplit('.', 1)
        value = getattr(candidates[target], name)
        if any(value in text for text in surviving_text[target]):
            unsafe.setdefault(target, set()).add(claim_id)
        for relation in relationships:
            pair = {relation.left_claim_id, relation.right_claim_id}
            if (relation.kind == 'conflict' and claim_id in pair
                    and bool((pair - {claim_id}) & surviving_claims[target])):
                unsafe.setdefault(target, set()).add(claim_id)
    return unsafe


def _unsafe_issue_removals(mandatory, source, source_valid, verdicts, relationships):
    candidates, removals = {}, set()
    for target in mandatory.eligible_target_ids:
        if not target.startswith('issues['):
            continue
        index = int(target.removeprefix('issues[').removesuffix(']'))
        position = source.group_a.issue_indexes.index(index)
        candidate = source_valid.open_issues[position]
        candidates[target] = candidate
        removals.update(
            f'{target}.{name}' for name in ('raised_by', 'blocker_severity')
            if getattr(candidate, name) is not None and verdicts[f'{target}.{name}'].status != 'supported'
        )

    surviving_text = {
        target: [candidate.issue_or_question, *(
            getattr(candidate, name) for name in ('raised_by', 'blocker_severity')
            if getattr(candidate, name) is not None and f'{target}.{name}' not in removals
        )]
        for target, candidate in candidates.items()
    }
    surviving_claims = {
        target: {f'{target}.issue_or_question', f'{target}.unresolved_state'}
        | {f'{target}.{name}' for name in ('raised_by', 'blocker_severity')
           if getattr(candidate, name) is not None and f'{target}.{name}' not in removals}
        for target, candidate in candidates.items()
    }
    unsafe = {}
    for claim_id in removals:
        target, name = claim_id.rsplit('.', 1)
        value = getattr(candidates[target], name)
        if any(value in text for text in surviving_text[target]):
            unsafe.setdefault(target, set()).add(claim_id)
        for relation in relationships:
            pair = {relation.left_claim_id, relation.right_claim_id}
            if (relation.kind == 'conflict' and claim_id in pair
                    and bool((pair - {claim_id}) & surviving_claims[target])):
                unsafe.setdefault(target, set()).add(claim_id)
    return unsafe


def _derive(mandatory, resolver):
    if type(mandatory) is not GroupedMandatoryValidatedExtraction:
        raise ValueError()
    mandatory.validate()
    verified = mandatory.verified
    source = verified.extraction.source_validated
    request = source.plan.request
    source_valid = source.source_valid_candidate
    original = source.original_candidate
    all_verdicts = deepcopy(verified.validated_output.verdicts)
    verdicts = {v.claim.claim_id: v for v in all_verdicts}
    relationships = verified.validated_output.relationships
    decided = {d.target_id: d for d in mandatory.dispositions}
    unsafe_decisions = _unsafe_decision_removals(mandatory, source, source_valid, verdicts, relationships)
    unsafe_issues = _unsafe_issue_removals(mandatory, source, source_valid, verdicts, relationships)
    eligible, actions, decisions, issues = [], [], [], []
    for target in mandatory.eligible_target_ids:
        if target.startswith('decisions['):
            if target in unsafe_decisions:
                unsafe = unsafe_decisions[target]
                basis = tuple(v.claim.claim_id for v in all_verdicts if v.claim.claim_id in unsafe)
                decided[target] = ArtifactDisposition(target, 'rejected', 'unsafe_optional_removal', basis, None)
                continue
            index = int(target.removeprefix('decisions[').removesuffix(']'))
            position = source.group_a.decision_indexes.index(index)
            candidate = source_valid.decision_log[position]
            values = {name: getattr(candidate, name) for name in ('rationale', 'alternatives_considered')}
            reasons = set()
            for name, value in values.items():
                if value is None:
                    continue
                verdict = verdicts[f'{target}.{name}']
                if verdict.status != 'supported':
                    values[name] = None
                    reasons.add('claim_uncertain' if verdict.status == 'uncertain' else 'evidence_unverified')
            decisions.append(SafeguardedDecision(target, candidate.decision, values['rationale'],
                values['alternatives_considered'], tuple(item for item in REVIEW_REASON_ORDER if item in reasons),
                candidate.model_dump_json()))
            eligible.append(target)
            continue
        if target.startswith('issues['):
            if target in unsafe_issues:
                unsafe = unsafe_issues[target]
                basis = tuple(v.claim.claim_id for v in all_verdicts if v.claim.claim_id in unsafe)
                decided[target] = ArtifactDisposition(target, 'rejected', 'unsafe_optional_removal', basis, None)
                continue
            index = int(target.removeprefix('issues[').removesuffix(']'))
            position = source.group_a.issue_indexes.index(index)
            candidate = source_valid.open_issues[position]
            values = {name: getattr(candidate, name) for name in ('raised_by', 'blocker_severity')}
            reasons = set()
            for name, value in values.items():
                if value is None:
                    if name == 'raised_by':
                        reasons.add('claim_uncertain')
                    continue
                verdict = verdicts[f'{target}.{name}']
                if verdict.status != 'supported':
                    values[name] = None
                    reasons.add('claim_uncertain' if verdict.status == 'uncertain' else 'evidence_unverified')
            issues.append(SafeguardedIssue(target, candidate.issue_or_question, values['raised_by'],
                values['blocker_severity'], tuple(item for item in REVIEW_REASON_ORDER if item in reasons),
                candidate.model_dump_json()))
            eligible.append(target)
            continue
        if not target.startswith('actions['):
            eligible.append(target)
            continue
        index = int(target.removeprefix('actions[').removesuffix(']'))
        candidate = source_valid.action_items[source.action_group.action_indexes.index(index)]
        reasons = set()
        values = {name: getattr(candidate, name) for name in ('owner', 'priority', 'context', 'raw_due_expression')}
        removed = []
        for name in ('owner', 'priority', 'context', 'raw_due_expression'):
            value = values[name]
            if value is None:
                if name == 'owner':
                    reasons.add('owner_unconfirmed')
                continue
            verdict = verdicts[f'{target}.{name}']
            retain_dependency = (name == 'raw_due_expression' and verdict.status == 'uncertain'
                                 and verdict.reason == 'dependency_only'
                                 and dependency_retention_authorized(mandatory, target))
            retain_conflicting_deadline = (
                name == 'raw_due_expression'
                and verdict.status == 'uncertain'
                and verdict.reason == 'conflicting_deadlines'
                and conflicting_deadline_retention_authorized(mandatory, target)
            )
            if verdict.status != 'supported' and not retain_dependency and not retain_conflicting_deadline:
                removed.append(f'{target}.{name}')
                if name == 'raw_due_expression' and f'{target}.temporal_context' in verdicts:
                    removed.append(f'{target}.temporal_context')
                values[name] = None
                if name == 'owner':
                    reasons.add('owner_unconfirmed')
                    if verdict.status == 'uncertain':
                        reasons.add('claim_uncertain')
                else:
                    reasons.add('claim_uncertain' if verdict.status == 'uncertain' else 'evidence_unverified')
        pending = ()
        raw = candidate.raw_due_expression
        raw_id = f'{target}.raw_due_expression'
        if raw is not None and verdicts[raw_id].status == 'supported':
            claim = verdicts[raw_id].claim
            if not raw_span_matches(raw, claim.source_segment_ids, tuple(request.transcript.segments)):
                pending = tuple(r for r in relationships if r.kind == 'conflict' and raw_id in (r.left_claim_id, r.right_claim_id))
                if not pending:
                    decided[target] = ArtifactDisposition(target, 'rejected', 'raw_evidence_invalid', (raw_id,), None)
                    continue
        # A conflict involving a cleared assertion needs later semantic handling;
        # fail closed if its other endpoint remains in this same artifact.
        surviving = {v.claim.claim_id for v in all_verdicts if v.claim.target_id == target} - set(removed)
        unsafe = set()
        for relation in relationships:
            if relation.kind == 'conflict':
                pair = {relation.left_claim_id, relation.right_claim_id}
                if pair.intersection(removed) and pair.intersection(surviving):
                    unsafe.update(pair.intersection(removed))
        for name in ('owner', 'priority', 'context', 'raw_due_expression'):
            claim_id = f'{target}.{name}'
            value = getattr(candidate, name)
            if claim_id in removed and value is not None:
                texts = [candidate.task] + ([values['context']] if name != 'context' and values['context'] is not None else [])
                if any(value in text for text in texts):
                    unsafe.add(claim_id)
        if unsafe:
            basis = tuple(v.claim.claim_id for v in all_verdicts if v.claim.claim_id in unsafe)
            decided[target] = ArtifactDisposition(target, 'rejected', 'unsafe_optional_removal', basis, None)
            continue
        if values['owner'] is None:
            mapped = {speaker for participant in request.meeting.participants for speaker in participant.speaker_ids}
            if not any(s.id in candidate.source_segment_ids and s.speaker_id in mapped for s in request.transcript.segments):
                reasons.add('speaker_unmapped')
        temporal = None
        if values['raw_due_expression'] is not None and not pending:
            temporal = resolve_verified_temporal(mandatory, target, resolver)
            verified.validate()
        temporal_reasons = temporal.review_reasons if temporal else ()
        optional_reasons = tuple(item for item in REVIEW_REASON_ORDER if item in reasons)
        review = tuple(item for item in REVIEW_REASON_ORDER if item in reasons or item in temporal_reasons)
        actions.append(SafeguardedAction(target, candidate.task, values['owner'], values['priority'],
                       values['context'], values['raw_due_expression'], temporal, optional_reasons,
                       temporal_reasons, review, candidate.model_dump_json(), pending))
        eligible.append(target)
    if original.action_items and not any(t.startswith('actions[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    if original.decision_log and not any(t.startswith('decisions[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    dispositions = tuple(decided[t] for t in source.original_targets if t in decided)
    if set(eligible) & set(decided) or set(eligible) | set(decided) != set(source.original_targets):
        raise ValueError()
    return tuple(eligible), dispositions, tuple(actions), tuple(decisions), tuple(issues)


def _digest(mandatory, eligible, dispositions, actions, decisions, issues):
    return sha256(pickle.dumps((mandatory, eligible, dispositions, actions, decisions, issues), protocol=5)).digest()


@dataclass(frozen=True, slots=True)
class GroupedSafeguardedExtraction:
    mandatory: GroupedMandatoryValidatedExtraction = field(repr=False)
    eligible_target_ids: tuple[str, ...]
    dispositions: tuple[ArtifactDisposition, ...]
    actions: tuple[SafeguardedAction, ...] = field(repr=False)
    decisions: tuple[SafeguardedDecision, ...] = field(repr=False)
    issues: tuple[SafeguardedIssue, ...] = field(repr=False)
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    @property
    def relationships(self):
        self.validate()
        return self.mandatory.verified.relationships

    @property
    def verified_empty_actions(self):
        self.validate()
        return self.mandatory.verified_empty_actions

    @property
    def verified_empty_decisions(self):
        self.validate()
        return self.mandatory.verified_empty_decisions

    @property
    def verified_empty_issues(self):
        self.validate()
        return self.mandatory.verified_empty_issues

    def validate(self):
        try:
            if (type(self.mandatory) is not GroupedMandatoryValidatedExtraction
                    or type(self.eligible_target_ids) is not tuple or type(self.dispositions) is not tuple
                    or type(self.actions) is not tuple or type(self._integrity) is not bytes
                    or any(type(a) is not SafeguardedAction for a in self.actions)
                    or type(self.decisions) is not tuple
                    or any(type(item) is not SafeguardedDecision for item in self.decisions)
                    or type(self.issues) is not tuple
                    or any(type(item) is not SafeguardedIssue for item in self.issues)
                    or any(type(d) is not ArtifactDisposition for d in self.dispositions)):
                raise ValueError()
            expected = _derive(self.mandatory, TemporalResolver())
            if expected != (self.eligible_target_ids, self.dispositions, self.actions, self.decisions, self.issues) or self._integrity != _digest(self.mandatory, *expected):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped safeguard state.') from None


class GroupedPublicationSafeguardProcessor:
    def __init__(self, *, resolver):
        self._resolver = resolver

    def process(self, mandatory: GroupedMandatoryValidatedExtraction) -> GroupedSafeguardedExtraction:
        try:
            derived = _derive(mandatory, self._resolver)
            return GroupedSafeguardedExtraction(mandatory, *derived, _digest(mandatory, *derived))
        except EvidenceVerificationFailure as error:
            if error.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped safeguard input.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped safeguard input.') from None
