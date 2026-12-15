"""Final request-bound grouped state and complete deterministic recomputation."""
from __future__ import annotations

from typing import TYPE_CHECKING
from dataclasses import dataclass, field
from hashlib import sha256
import pickle

from app.services.grouped_evidence import GroupedEvidenceVerifiedExtraction, EvaluationVerified
from app.services.grouped_publication_models import ArtifactDisposition
from app.services.temporal_resolver import TemporalResolver, _ORIGINAL_RESOLVE_CODE, _ORIGINAL_RESOLVE_METHOD
from app.services.validation_models import EvidenceVerificationFailure

if TYPE_CHECKING:
    from app.services.grouped_conflicts import ConflictAction, ConflictDecision, ConflictIssue
    from app.services.grouped_duplicates import GroupedDuplicateSelectedExtraction

_RESOLVE_METHOD = _ORIGINAL_RESOLVE_METHOD
_RESOLVE_CODE = _ORIGINAL_RESOLVE_CODE


@dataclass(frozen=True, slots=True)
class RetainedSummary:
    overview: str = field(repr=False)
    source_segment_ids: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class RetainedTopic:
    target_id: str
    topic: str = field(repr=False)
    brief_discussion: str = field(repr=False)
    source_segment_ids: tuple[str, ...] = field(repr=False)


def _check_resolver(resolver):
    if (type(resolver) is not TemporalResolver or vars(resolver) or TemporalResolver.resolve is not _RESOLVE_METHOD
            or _RESOLVE_METHOD.__code__ is not _RESOLVE_CODE):
        raise ValueError('Incompatible temporal resolver.')


def _materialize(selected):
    from app.services.grouped_duplicates import GroupedDuplicateSelectedExtraction
    if type(selected) is not GroupedDuplicateSelectedExtraction:
        raise ValueError()
    selected.validate()
    return _materialize_validated(selected)


def _materialize_validated(selected):
    conflict = selected.conflict_processed
    verified = conflict.safeguarded.mandatory.verified
    source = verified.extraction.source_validated
    targets = source.original_targets
    claims = source.claims
    relationships = verified.validated_output.relationships
    verified_empty_actions = conflict.safeguarded.mandatory.verified_empty_actions
    verified_empty_decisions = conflict.safeguarded.mandatory.verified_empty_decisions
    verified_empty_issues = conflict.safeguarded.mandatory.verified_empty_issues
    inventory = {claim.claim_id: i for i, claim in enumerate(claims)}
    by_target = {d.target_id: d for d in conflict.dispositions}
    survivors = selected.survivor_target_ids
    for target in survivors:
        if target == 'summary':
            basis_ids = ('summary.overview',)
        elif target.startswith('actions['):
            basis_ids = (f'{target}.task',)
        elif target.startswith('decisions['):
            basis_ids = (f'{target}.decision', f'{target}.active_state')
        elif target.startswith('issues['):
            basis_ids = (f'{target}.issue_or_question', f'{target}.unresolved_state')
        else:
            basis_ids = (target,)
        if any(claim_id not in inventory for claim_id in basis_ids) or target in by_target:
            raise ValueError()
        by_target[target] = ArtifactDisposition(target, 'retained', 'publication_gates_passed',
                                                tuple(sorted(basis_ids, key=inventory.__getitem__)), None)
    for mapping in selected.duplicate_mappings:
        representative = mapping.representative_target_id
        target = mapping.suppressed_target_id
        relation = mapping.relationship
        if (target in by_target or representative not in survivors or relation.kind != 'duplicate'
                or relation not in relationships):
            raise ValueError()
        target_claim = (f'{target}.task' if target.startswith('actions[') else
                        f'{target}.decision' if target.startswith('decisions[') else
                        f'{target}.issue_or_question' if target.startswith('issues[') else target)
        rep_claim = (f'{representative}.task' if representative.startswith('actions[') else
                     f'{representative}.decision' if representative.startswith('decisions[') else
                     f'{representative}.issue_or_question' if representative.startswith('issues[') else representative)
        if set((target_claim, rep_claim)) != set((relation.left_claim_id, relation.right_claim_id)):
            raise ValueError()
        basis = tuple(sorted((target_claim, rep_claim), key=inventory.__getitem__))
        by_target[target] = ArtifactDisposition(target, 'duplicate_suppressed', 'direct_duplicate', basis, representative)
    if len(by_target) != len(targets) or set(by_target) != set(targets):
        raise ValueError()
    dispositions = tuple(by_target[target] for target in targets)
    summary = None
    topics = ()
    if source.group_b is not None:
        if 'summary' not in survivors:
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Summary overview is unavailable.')
        group = source.group_b
        candidate = group.source_valid_candidate.meeting_summary
        summary = RetainedSummary(candidate.overview, tuple(candidate.source_segment_ids))
        topics = tuple(RetainedTopic(f'summary.key_topics[{index}]', item.topic, item.brief_discussion,
                                     tuple(item.source_segment_ids))
                       for index, item in zip(group.topic_indexes, candidate.key_topics, strict=True)
                       if f'summary.key_topics[{index}]' in survivors)
    actions = tuple(item for item in conflict.actions if item.target_id in survivors)
    decisions = tuple(item for item in conflict.decisions if item.target_id in survivors)
    issues = tuple(item for item in conflict.issues if item.target_id in survivors)
    if tuple(t.target_id for t in topics) != tuple(t for t in survivors if t.startswith('summary.key_topics[')):
        raise ValueError()
    if tuple(a.target_id for a in actions) != tuple(t for t in survivors if t.startswith('actions[')):
        raise ValueError()
    if tuple(item.target_id for item in decisions) != tuple(t for t in survivors if t.startswith('decisions[')):
        raise ValueError()
    if tuple(item.target_id for item in issues) != tuple(t for t in survivors if t.startswith('issues[')):
        raise ValueError()
    original = source.original_candidate
    if original.action_items and not actions:
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Action Item.')
    if original.action_items == [] and not verified_empty_actions:
        raise ValueError()
    if original.decision_log and not decisions:
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Decision.')
    if original.decision_log == [] and not verified_empty_decisions:
        raise ValueError()
    if original.open_issues and not issues:
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Open Issue.')
    if original.open_issues == [] and not verified_empty_issues:
        raise ValueError()
    retained = tuple(d.target_id for d in dispositions if d.kind == 'retained')
    if retained != survivors:
        raise ValueError()
    return (targets, survivors, summary, topics, actions, decisions, issues, dispositions,
            verified_empty_actions, verified_empty_decisions, verified_empty_issues)


def _notify_diagnostics(diagnostics, stage, value):
    if diagnostics is None:
        return
    try:
        diagnostics.record_publication_stage(stage, value)
    except Exception:
        # Optional content diagnostics cannot change publication behavior.
        return


def _pipeline(verified, resolver, diagnostics=None):
    from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
    from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
    from app.services.grouped_conflicts import GroupedConflictProcessor
    from app.services.grouped_duplicates import GroupedDuplicateProcessor
    if type(verified) not in (GroupedEvidenceVerifiedExtraction, EvaluationVerified):
        raise ValueError()
    _check_resolver(resolver)
    mandatory = GroupedMandatoryPublicationProcessor().process(verified)
    _notify_diagnostics(diagnostics, 'mandatory', mandatory)
    safeguarded = GroupedPublicationSafeguardProcessor(resolver=resolver).process(mandatory)
    _notify_diagnostics(diagnostics, 'safeguarded', safeguarded)
    conflict = GroupedConflictProcessor().process(safeguarded)
    _notify_diagnostics(diagnostics, 'conflict', conflict)
    selected = GroupedDuplicateProcessor().process(conflict)
    _notify_diagnostics(diagnostics, 'selected', selected)
    return selected, _materialize(selected)


def _digest(verified, selected, values, resolver_identity):
    return sha256(pickle.dumps((verified, selected, values, resolver_identity), protocol=5)).digest()


@dataclass(frozen=True, slots=True)
class GroupedValidatedExtraction:
    verified: GroupedEvidenceVerifiedExtraction = field(repr=False)
    selection: GroupedDuplicateSelectedExtraction = field(repr=False)
    original_target_ids: tuple[str, ...]
    retained_target_ids: tuple[str, ...]
    summary: RetainedSummary | None = field(repr=False)
    topics: tuple[RetainedTopic, ...] = field(repr=False)
    actions: tuple[ConflictAction, ...] = field(repr=False)
    decisions: tuple[ConflictDecision, ...] = field(repr=False)
    issues: tuple[ConflictIssue, ...] = field(repr=False)
    dispositions: tuple[ArtifactDisposition, ...]
    verified_empty_actions: bool
    verified_empty_decisions: bool
    verified_empty_issues: bool
    _resolver: TemporalResolver = field(repr=False, compare=False)
    _resolver_identity: int = field(repr=False)
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def validate(self):
        from app.services.grouped_duplicates import GroupedDuplicateSelectedExtraction
        from app.services.grouped_conflicts import ConflictAction, ConflictDecision, ConflictIssue
        try:
            if (type(self.verified) not in (GroupedEvidenceVerifiedExtraction, EvaluationVerified)
                    or type(self.selection) is not GroupedDuplicateSelectedExtraction
                    or type(self.original_target_ids) is not tuple or type(self.retained_target_ids) is not tuple
                    or any(type(x) is not str for x in self.original_target_ids + self.retained_target_ids)
                    or (self.summary is not None and type(self.summary) is not RetainedSummary)
                    or type(self.topics) is not tuple or any(type(x) is not RetainedTopic for x in self.topics)
                    or type(self.actions) is not tuple or any(type(x) is not ConflictAction for x in self.actions)
                    or type(self.decisions) is not tuple or any(type(x) is not ConflictDecision for x in self.decisions)
                    or type(self.issues) is not tuple or any(type(x) is not ConflictIssue for x in self.issues)
                    or type(self.dispositions) is not tuple or any(type(x) is not ArtifactDisposition for x in self.dispositions)
                    or type(self.verified_empty_actions) is not bool or type(self.verified_empty_decisions) is not bool
                    or type(self.verified_empty_issues) is not bool
                    or type(self._integrity) is not bytes
                    or type(self._resolver_identity) is not int or self._resolver_identity != id(self._resolver)):
                raise ValueError()
            _check_resolver(self._resolver)
            # Selection validation recursively recomputes the preceding publication stages.
            self.selection.validate()
            selection_verified = self.selection.conflict_processed.safeguarded.mandatory.verified
            if selection_verified is not self.verified:
                self.verified.validate()
                if selection_verified != self.verified:
                    raise ValueError()
            values = _materialize_validated(self.selection)
            actual = (self.original_target_ids, self.retained_target_ids, self.summary, self.topics,
                      self.actions, self.decisions, self.issues, self.dispositions, self.verified_empty_actions,
                      self.verified_empty_decisions, self.verified_empty_issues)
            if (actual != values
                    or self._integrity != _digest(self.verified, self.selection, actual, self._resolver_identity)):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid final grouped publication state.') from None

    @property
    def relationships(self):
        self.validate()
        return self.verified.relationships

    @property
    def duplicate_mappings(self):
        self.validate()
        return self.selection.duplicate_mappings

    @property
    def stage_metadata(self):
        self.validate()
        return self.verified.stage_metadata

    @property
    def token_usage(self):
        self.validate()
        return self.verified.token_usage
