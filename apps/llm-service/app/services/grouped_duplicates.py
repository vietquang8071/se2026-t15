"""Request-bound direct duplicate selection; no publication dispositions are made."""
from dataclasses import dataclass, field
from hashlib import sha256
import pickle

from app.services.grouped_conflicts import GroupedConflictProcessedExtraction
from app.services.grouped_verification_models import ValidatedVerificationRelationship
from app.services.temporal_grammar import recognize_temporal_expression
from app.services.validation_models import EvidenceVerificationFailure


@dataclass(frozen=True, slots=True)
class DuplicateMapping:
    suppressed_target_id: str
    representative_target_id: str
    relationship: object = field(repr=False)


def _resolution(value):
    if value is None:
        return None
    return (value.status, value.resolved_date, value.start_date, value.end_date, value.needs_review)


def _derive(processed):
    if type(processed) is not GroupedConflictProcessedExtraction:
        raise ValueError()
    processed.validate()
    state = processed.safeguarded
    verified = state.mandatory.verified
    source = verified.extraction.source_validated
    original = source.original_candidate
    source_valid = source.source_valid_candidate
    targets = source.original_targets
    eligible = set(processed.eligible_target_ids)
    verdicts = {v.claim.claim_id: v for v in verified.verdicts}
    actions = {item.target_id: item for item in processed.actions}
    decisions = {item.target_id: item for item in processed.decisions}
    issues = {item.target_id: item for item in processed.issues}
    starts = {item.segment_id: item.start for item in source.source_segments}
    conflict_neighbors = {}
    temporal_neighbors = {}
    relationships = verified.relationships
    for relation in relationships:
        if (verdicts[relation.left_claim_id].claim.target_id not in eligible
                or verdicts[relation.right_claim_id].claim.target_id not in eligible):
            continue
        if relation.kind in ('same_temporal_target', 'conflict'):
            temporal_neighbors.setdefault(relation.left_claim_id, set()).add((relation.kind, relation.right_claim_id))
            temporal_neighbors.setdefault(relation.right_claim_id, set()).add((relation.kind, relation.left_claim_id))
        if relation.kind == 'conflict':
            conflict_neighbors.setdefault(relation.left_claim_id, set()).add(relation.right_claim_id)
            conflict_neighbors.setdefault(relation.right_claim_id, set()).add(relation.left_claim_id)
    graph = {target: set() for target in processed.eligible_target_ids}
    edges = {}
    for relationship in relationships:
        if relationship.kind != 'duplicate':
            continue
        a = verdicts[relationship.left_claim_id].claim
        b = verdicts[relationship.right_claim_id].claim
        if a.target_id not in eligible or b.target_id not in eligible:
            continue
        if (a.module != b.module or (a.module, a.claim_type, b.claim_type) not in {
                ('meeting_summary', 'key_topic', 'key_topic'), ('action_items', 'task', 'task'),
                ('decision_log', 'decision', 'decision'), ('open_issues', 'issue_or_question', 'issue_or_question')}):
            raise ValueError()
        graph[a.target_id].add(b.target_id)
        graph[b.target_id].add(a.target_id)
        edges[frozenset((a.target_id, b.target_id))] = relationship

    def candidate(target):
        return original.action_items[int(target[8:-1])]

    def summary_core_is_bound(target):
        try:
            index = int(target.removeprefix('summary.key_topics[').removesuffix(']'))
            group = source.group_b
            position = group.topic_indexes.index(index)
            topic = group.source_valid_candidate.meeting_summary.key_topics[position]
            verdict = verdicts[target]
            claim = verdict.claim
            request = verified.extraction.plan.request
            return (verdict.status == 'supported' and claim.module == 'meeting_summary'
                    and claim.claim_type == 'key_topic' and claim.target_id == target
                    and claim.request_id == request.request_id
                    and claim.transcript_revision_id == request.transcript.revision_id
                    and claim.content == f'Topic: {topic.topic}\nDiscussion: {topic.brief_discussion}'
                    and claim.source_segment_ids == tuple(topic.source_segment_ids))
        except (AttributeError, IndexError, KeyError, ValueError, TypeError):
            return False

    def status(target, name):
        verdict = verdicts.get(f'{target}.{name}')
        return verdict.status if verdict is not None else None

    def decision_core_is_bound(target):
        try:
            index = int(target.removeprefix('decisions[').removesuffix(']'))
            position = source.group_a.decision_indexes.index(index)
            candidate = source_valid.decision_log[position]
            verdict = verdicts[f'{target}.decision']
            claim = verdict.claim
            request = verified.extraction.plan.request
            return (verdict.status == 'supported' and claim.module == 'decision_log'
                    and claim.claim_type == 'decision' and claim.target_id == target
                    and claim.request_id == request.request_id
                    and claim.transcript_revision_id == request.transcript.revision_id
                    and claim.content == candidate.decision
                    and claim.source_segment_ids == tuple(candidate.source_segment_ids))
        except (AttributeError, IndexError, KeyError, ValueError, TypeError):
            return False

    def issue_core_is_bound(target):
        try:
            index = int(target.removeprefix('issues[').removesuffix(']'))
            position = source.group_a.issue_indexes.index(index)
            candidate = source_valid.open_issues[position]
            verdict = verdicts[f'{target}.issue_or_question']
            claim = verdict.claim
            request = verified.extraction.plan.request
            return (verdict.status == 'supported' and claim.module == 'open_issues'
                    and claim.claim_type == 'issue_or_question' and claim.target_id == target
                    and claim.request_id == request.request_id
                    and claim.transcript_revision_id == request.transcript.revision_id
                    and claim.content == candidate.issue_or_question
                    and claim.source_segment_ids == tuple(candidate.source_segment_ids))
        except (AttributeError, IndexError, KeyError, ValueError, TypeError):
            return False

    def covers(rep, current):
        if rep.startswith('decisions['):
            pair = frozenset((rep, current))
            relationship = edges.get(pair)
            if (relationship is None or {relationship.left_claim_id, relationship.right_claim_id} != {
                    f'{rep}.decision', f'{current}.decision'}
                    or not decision_core_is_bound(rep) or not decision_core_is_bound(current)):
                return False
            r, c = decisions[rep], decisions[current]
            ro, co = original.decision_log[int(rep[10:-1])], original.decision_log[int(current[10:-1])]
            for name in ('rationale', 'alternatives_considered'):
                rv, cv = getattr(r, name), getattr(c, name)
                r_original, c_original = getattr(ro, name), getattr(co, name)
                rs, cs = status(rep, name), status(current, name)
                if cv is not None and (rv != cv or rs != cs):
                    return False
                if c_original is not None and cs == 'uncertain':
                    if (r_original != c_original or rs != cs or rv != cv
                            or 'claim_uncertain' not in c.review_reasons
                            or 'claim_uncertain' not in r.review_reasons
                            or conflict_neighbors.get(f'{current}.{name}', set())
                               != conflict_neighbors.get(f'{rep}.{name}', set())):
                        return False
                if c_original is not None and cs == 'supported' and cv is None:
                    if (r_original != c_original or rs != cs or rv is not None
                            or not conflict_neighbors.get(f'{current}.{name}')
                            or conflict_neighbors.get(f'{current}.{name}')
                               != conflict_neighbors.get(f'{rep}.{name}')
                            or 'conflicting_statements' not in r.review_reasons):
                        return False
            return True
        if rep.startswith('issues['):
            pair = frozenset((rep, current))
            relationship = edges.get(pair)
            if (relationship is None or {relationship.left_claim_id, relationship.right_claim_id} != {
                    f'{rep}.issue_or_question', f'{current}.issue_or_question'}
                    or not issue_core_is_bound(rep) or not issue_core_is_bound(current)):
                return False
            r, c = issues[rep], issues[current]
            ro, co = original.open_issues[int(rep[7:-1])], original.open_issues[int(current[7:-1])]
            for name in ('raised_by', 'blocker_severity'):
                rv, cv = getattr(r, name), getattr(c, name)
                r_original, c_original = getattr(ro, name), getattr(co, name)
                rs, cs = status(rep, name), status(current, name)
                if cv is not None and (rv != cv or rs != cs):
                    return False
                if c_original is not None and cs == 'uncertain':
                    if (r_original != c_original or rs != cs or rv != cv
                            or 'claim_uncertain' not in c.review_reasons
                            or 'claim_uncertain' not in r.review_reasons
                            or conflict_neighbors.get(f'{current}.{name}', set())
                               != conflict_neighbors.get(f'{rep}.{name}', set())):
                        return False
                if c_original is not None and cs == 'supported' and cv is None:
                    if (r_original != c_original or rs != cs or rv is not None
                            or not conflict_neighbors.get(f'{current}.{name}')
                            or conflict_neighbors.get(f'{current}.{name}')
                               != conflict_neighbors.get(f'{rep}.{name}')
                            or 'conflicting_statements' not in r.review_reasons):
                        return False
            return True
        if not rep.startswith('actions['):
            pair = frozenset((rep, current))
            relationship = edges.get(pair)
            if relationship is None:
                return False
            direct_claims = {relationship.left_claim_id, relationship.right_claim_id}
            return (direct_claims == {rep, current}
                    and summary_core_is_bound(rep) and summary_core_is_bound(current))
        r, c = actions[rep], actions[current]
        ro, co = candidate(rep), candidate(current)
        for name in ('owner', 'priority', 'context', 'raw_due_expression'):
            cv, rv = getattr(c, name), getattr(r, name)
            c_original, r_original = getattr(co, name), getattr(ro, name)
            cs, rs = status(current, name), status(rep, name)
            if cv is not None and (rv != cv or rs != cs):
                return False
            if c_original is not None and cs == 'uncertain':
                if name != 'raw_due_expression':
                    return False
                if (r_original != c_original or rs != cs or rv != cv
                        or conflict_neighbors.get(f'{current}.{name}', set()) != conflict_neighbors.get(f'{rep}.{name}', set())):
                    return False
                c_verdict, r_verdict = verdicts[f'{current}.{name}'], verdicts[f'{rep}.{name}']
                if (c_verdict.reason, c_verdict.reference_kind, c_verdict.temporal_orientation) != (r_verdict.reason, r_verdict.reference_kind, r_verdict.temporal_orientation):
                    return False
            if c_original is not None and cs == 'supported' and cv is None:
                if r_original != c_original or rs != cs or rv is not None:
                    return False
                if (getattr(c.source, name) != c_original or getattr(r.source, name) != r_original
                        or not conflict_neighbors.get(f'{current}.{name}')
                        or conflict_neighbors.get(f'{current}.{name}') != conflict_neighbors.get(f'{rep}.{name}')
                        or 'conflicting_statements' not in r.review_reasons):
                    return False
        if co.raw_due_expression is not None and status(current, 'raw_due_expression') in ('supported', 'uncertain'):
            if ro.raw_due_expression != co.raw_due_expression or r.raw_due_expression != c.raw_due_expression:
                return False
            cr = verdicts[f'{current}.raw_due_expression']
            rr = verdicts[f'{rep}.raw_due_expression']
            if (cr.status, cr.reason, cr.reference_kind, cr.temporal_orientation) != (rr.status, rr.reason, rr.reference_kind, rr.temporal_orientation):
                return False
            if _resolution(c.publication_resolution) != _resolution(r.publication_resolution):
                return False
            ci = c.independent_temporal.resolution if c.independent_temporal is not None else None
            ri = r.independent_temporal.resolution if r.independent_temporal is not None else None
            if _resolution(ci) != _resolution(ri):
                return False
            if _resolution(ci) != _resolution(c.publication_resolution):
                c_id, r_id = f'{current}.raw_due_expression', f'{rep}.raw_due_expression'
                c_edges = {edge for edge in temporal_neighbors.get(c_id, set()) if edge[1] != r_id}
                r_edges = {edge for edge in temporal_neighbors.get(r_id, set()) if edge[1] != c_id}
                if c_edges != r_edges:
                    return False
            if c.temporal_review_reasons != r.temporal_review_reasons:
                return False
            if cr.status == 'supported' and recognize_temporal_expression(co.raw_due_expression).family in ('partial_date', 'context_range'):
                cc, rc = co.temporal_context_candidate, ro.temporal_context_candidate
                cs, rs = status(current, 'temporal_context'), status(rep, 'temporal_context')
                if cc is not None and cs == 'uncertain':
                    return False
                if cc is not None and cs == 'supported':
                    if rc is None or cs != rs or (cc.day, cc.month, cc.year) != (rc.day, rc.month, rc.year):
                        return False
                    if verdicts[f'{current}.temporal_context'].reason != verdicts[f'{rep}.temporal_context'].reason:
                        return False
        return True

    def rank(target):
        claim_id = (f'{target}.task' if target.startswith('actions[') else
                    f'{target}.decision' if target.startswith('decisions[') else
                    f'{target}.issue_or_question' if target.startswith('issues[') else target)
        claim = verdicts[claim_id].claim
        timestamp = min(starts[source_id] for source_id in claim.source_segment_ids)
        count = 0
        if target.startswith('actions['):
            action = actions[target]
            count = sum(getattr(action, name) is not None and status(target, name) == 'supported'
                        for name in ('owner', 'priority', 'context', 'raw_due_expression'))
        elif target.startswith('decisions['):
            decision = decisions[target]
            count = sum(getattr(decision, name) is not None and status(target, name) == 'supported'
                        for name in ('rationale', 'alternatives_considered'))
        elif target.startswith('issues['):
            issue = issues[target]
            count = sum(getattr(issue, name) is not None and status(target, name) == 'supported'
                        for name in ('raised_by', 'blocker_severity'))
        return (-count, timestamp, int(target[target.rfind('[') + 1:-1]))

    visited, suppressed = set(), {}
    for target in processed.eligible_target_ids:
        if target in visited:
            continue
        component, todo = set(), [target]
        while todo:
            current = todo.pop()
            if current in component:
                continue
            component.add(current)
            todo.extend(graph[current] - component)
        visited.update(component)
        if len(component) == 1:
            continue
        candidates = [item for item in component if len(graph[item] & component) == len(component) - 1
                      and all(covers(item, other) for other in component if other != item)]
        if not candidates:
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No safe duplicate representative.',
                                              diagnostic_category='representative_unavailable')
        representative = min(candidates, key=rank)
        for item in component - {representative}:
            relationship = edges[frozenset((item, representative))]
            suppressed[item] = DuplicateMapping(item, representative, relationship)
    survivors = tuple(target for target in processed.eligible_target_ids if target not in suppressed)
    mappings = tuple(suppressed[target] for target in targets if target in suppressed)
    disposed = {item.target_id for item in processed.dispositions}
    if (set(survivors) & set(suppressed) or (set(survivors) | set(suppressed) | disposed) != set(targets)
            or set(survivors) & disposed or set(suppressed) & disposed
            or any(item.representative_target_id not in survivors for item in mappings)):
        raise ValueError()
    if original.action_items and not any(item.startswith('actions[') for item in survivors):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Action Item.')
    if original.decision_log and not any(item.startswith('decisions[') for item in survivors):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Decision.')
    if original.open_issues and not any(item.startswith('issues[') for item in survivors):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'No surviving Open Issue.')
    return survivors, mappings


def _digest(processed, survivors, mappings):
    return sha256(pickle.dumps((processed, survivors, mappings), protocol=5)).digest()


@dataclass(frozen=True, slots=True)
class GroupedDuplicateSelectedExtraction:
    conflict_processed: GroupedConflictProcessedExtraction = field(repr=False)
    survivor_target_ids: tuple[str, ...]
    duplicate_mappings: tuple[DuplicateMapping, ...]
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if (type(self.conflict_processed) is not GroupedConflictProcessedExtraction
                    or type(self.survivor_target_ids) is not tuple or type(self.duplicate_mappings) is not tuple
                    or any(type(item) is not str for item in self.survivor_target_ids)
                    or any(type(item) is not DuplicateMapping or type(item.suppressed_target_id) is not str
                           or type(item.representative_target_id) is not str
                           or type(item.relationship) is not ValidatedVerificationRelationship
                           for item in self.duplicate_mappings)
                    or type(self._integrity) is not bytes):
                raise ValueError()
            expected = _derive(self.conflict_processed)
            if expected != (self.survivor_target_ids, self.duplicate_mappings) or self._integrity != _digest(self.conflict_processed, *expected):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid duplicate selection state.') from None

    @property
    def relationships(self):
        self.validate()
        return self.conflict_processed.relationships

    @property
    def dispositions(self):
        self.validate()
        return self.conflict_processed.dispositions

    @property
    def verified_empty_actions(self):
        self.validate()
        return self.conflict_processed.verified_empty_actions

    @property
    def verified_empty_decisions(self):
        self.validate()
        return self.conflict_processed.verified_empty_decisions

    @property
    def verified_empty_issues(self):
        self.validate()
        return self.conflict_processed.verified_empty_issues


class GroupedDuplicateProcessor:
    def process(self, processed: GroupedConflictProcessedExtraction) -> GroupedDuplicateSelectedExtraction:
        try:
            selected = _derive(processed)
            return GroupedDuplicateSelectedExtraction(processed, *selected, _digest(processed, *selected))
        except EvidenceVerificationFailure as error:
            if error.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid duplicate selection input.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid duplicate selection input.') from None
