"""Request-bound aggregation of grouped source-valid candidates and claims."""

from dataclasses import dataclass, field
from hashlib import sha256

from app.schemas.candidates import aggregate_group_candidates
from app.services.grouped_claims import (ABSENCE_PROPOSITION, DECISION_ACTIVE_STATE_PROPOSITION,
                                         ISSUE_UNRESOLVED_STATE_PROPOSITION, GroupedClaimIdentity)
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import (
    SourceValidatedGroup, _binding, _valid_dispositions, _valid_source_segments,
)
from app.services.validation_models import temporal_context_content


def _derive(plan, group_a, group_b):
    plan.validate()
    stages = dict(plan.stages)
    groups = (('group_a', group_a), ('group_b', group_b))
    for stage, group in groups:
        if (stage in stages) != (group is not None):
            raise ValueError('Invalid grouped state.')
        if group is not None:
            if type(group) is not SourceValidatedGroup:
                raise ValueError('Invalid grouped state.')
            group.validate()
            if (group.stage != stage or group.mask != stages[stage]
                    or group.plan != plan or group.plan._request_json != plan._request_json
                    or group.plan.profile != plan.profile or group.plan.stages != plan.stages
                    or group.plan.bundles != plan.bundles):
                raise ValueError('Invalid grouped state.')
    if group_a is not None and group_b is not None and group_a.source_segments != group_b.source_segments:
        raise ValueError('Invalid grouped state.')
    request = plan.request
    original = aggregate_group_candidates(request, group_a.original_candidate if group_a else None,
                                          group_b.original_candidate if group_b else None)
    valid = aggregate_group_candidates(request, group_a.source_valid_candidate if group_a else None,
                                       group_b.source_valid_candidate if group_b else None)
    sources = (group_a or group_b).source_segments
    claims = []
    targets = []
    dispositions = tuple(d for g in (group_b, group_a) if g for d in g.dispositions)

    def add(target, claim_id, module, kind, content, ids):
        claims.append(GroupedClaimIdentity(request.request_id, request.transcript.revision_id,
                                          claim_id, target, module, kind, content, tuple(ids)))

    if group_b:
        summary = valid.meeting_summary
        targets.append('summary')
        add('summary', 'summary.overview', 'meeting_summary', 'overview', summary.overview, summary.source_segment_ids)
        for i in range(len(original.meeting_summary.key_topics)):
            targets.append(f'summary.key_topics[{i}]')
        for i, topic in zip(group_b.topic_indexes, summary.key_topics, strict=True):
            target = f'summary.key_topics[{i}]'
            add(target, target, 'meeting_summary', 'key_topic', f'Topic: {topic.topic}\nDiscussion: {topic.brief_discussion}', topic.source_segment_ids)
    if group_a:
        if original.action_items is not None:
            for i in range(len(original.action_items)):
                targets.append(f'actions[{i}]')
            if not original.action_items:
                add('actions', 'actions.absence', 'action_items', 'absence', ABSENCE_PROPOSITION, ())
            for i, action in zip(group_a.action_indexes, valid.action_items, strict=True):
                target = f'actions[{i}]'
                for name in ('task', 'owner', 'priority', 'context', 'raw_due_expression', 'temporal_context'):
                    value = action.temporal_context_candidate if name == 'temporal_context' else getattr(action, name)
                    if value is None:
                        continue
                    ids = action.source_segment_ids
                    if name == 'raw_due_expression':
                        ids = action.temporal_source_segment_ids
                    elif name == 'temporal_context':
                        ids = value.source_segment_ids
                        value = temporal_context_content(value)
                    add(target, f'{target}.{name}', 'action_items', name, value, ids)
        if original.decision_log is not None:
            for i in range(len(original.decision_log)):
                targets.append(f'decisions[{i}]')
            if not original.decision_log:
                add('decisions', 'decisions.absence', 'decision_log', 'absence', ABSENCE_PROPOSITION, ())
            for i, decision in zip(group_a.decision_indexes, valid.decision_log, strict=True):
                target = f'decisions[{i}]'
                add(target, f'{target}.decision', 'decision_log', 'decision', decision.decision, decision.source_segment_ids)
                add(target, f'{target}.active_state', 'decision_log', 'active_state', DECISION_ACTIVE_STATE_PROPOSITION, decision.source_segment_ids)
                for name in ('rationale', 'alternatives_considered'):
                    value = getattr(decision, name)
                    if value is not None:
                        add(target, f'{target}.{name}', 'decision_log', name, value, decision.source_segment_ids)
        if original.open_issues is not None:
            for i in range(len(original.open_issues)):
                targets.append(f'issues[{i}]')
            if not original.open_issues:
                add('issues', 'issues.absence', 'open_issues', 'absence', ABSENCE_PROPOSITION, ())
            for i, issue in zip(group_a.issue_indexes, valid.open_issues, strict=True):
                target = f'issues[{i}]'
                add(target, f'{target}.issue_or_question', 'open_issues', 'issue_or_question',
                    issue.issue_or_question, issue.source_segment_ids)
                add(target, f'{target}.unresolved_state', 'open_issues', 'unresolved_state',
                    ISSUE_UNRESOLVED_STATE_PROPOSITION, issue.source_segment_ids)
                for name in ('raised_by', 'blocker_severity'):
                    value = getattr(issue, name)
                    if value is not None:
                        add(target, f'{target}.{name}', 'open_issues', name, value, issue.source_segment_ids)
    return original, valid, sources, tuple(targets), tuple(claims), dispositions


def _fingerprint(plan, group_a, group_b):
    return sha256(repr((_binding(plan), tuple(g._original_binding if g else None for g in (group_a, group_b)))).encode()).digest()


@dataclass(frozen=True, slots=True)
class GroupedSourceValidatedExtraction:
    plan: GroupedExtractionPlan = field(repr=False)
    group_a: SourceValidatedGroup | None = field(repr=False)
    group_b: SourceValidatedGroup | None = field(repr=False)
    source_segments: tuple = field(repr=False)
    original_targets: tuple[str, ...]
    claims: tuple[GroupedClaimIdentity, ...] = field(repr=False)
    dispositions: tuple = field(repr=False)
    _binding: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if (type(self._binding) is not bytes or not _valid_source_segments(self.source_segments)
                    or not _valid_dispositions(self.dispositions)
                    or type(self.original_targets) is not tuple
                    or any(type(target) is not str for target in self.original_targets)
                    or type(self.claims) is not tuple
                    or any(type(claim) is not GroupedClaimIdentity for claim in self.claims)):
                raise ValueError('Invalid storage types.')
            if self._binding != _fingerprint(self.plan, self.group_a, self.group_b):
                raise ValueError('Invalid binding.')
            _, _, sources, targets, claims, dispositions = _derive(self.plan, self.group_a, self.group_b)
            if (type(self.source_segments) is not tuple or self.source_segments != sources
                    or type(self.original_targets) is not tuple or self.original_targets != targets
                    or type(self.claims) is not tuple or self.claims != claims
                    or type(self.dispositions) is not tuple or self.dispositions != dispositions):
                raise ValueError('Invalid derived state.')
        except (ValueError, TypeError, AttributeError, KeyError):
            raise ValueError('Invalid grouped aggregate state.') from None

    @property
    def original_candidate(self):
        self.validate()
        return _derive(self.plan, self.group_a, self.group_b)[0]

    @property
    def source_valid_candidate(self):
        self.validate()
        return _derive(self.plan, self.group_a, self.group_b)[1]


class GroupedSourceAggregator:
    def aggregate(self, plan: GroupedExtractionPlan, group_a: SourceValidatedGroup | None, group_b: SourceValidatedGroup | None) -> GroupedSourceValidatedExtraction:
        try:
            _, _, sources, targets, claims, dispositions = _derive(plan, group_a, group_b)
            return GroupedSourceValidatedExtraction(plan, group_a, group_b, sources, targets, claims,
                                                     dispositions, _fingerprint(plan, group_a, group_b))
        except (ValueError, TypeError, AttributeError, KeyError):
            raise ValueError('Invalid grouped aggregate state.') from None
