"""Request-bound, structural source preparation for grouped candidates."""

from dataclasses import dataclass, field
from hashlib import sha256

from app.schemas.candidates import (
    GroupACandidate, GroupBCandidate, _raw_candidate_data, validate_group_mask,
)
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.validation_models import SourceSegmentReference, SourceValidationFailure


@dataclass(frozen=True, slots=True)
class SourceInvalidDisposition:
    target_id: str
    kind: str = 'source_invalid'
    cause: str = 'invalid_source_reference'
    basis_claim_ids: tuple[str, ...] = ()
    representative_target_id: str | None = None


def _valid_source_segments(value: object) -> bool:
    return type(value) is tuple and all(
        type(item) is SourceSegmentReference
        and type(item.segment_id) is str
        and type(item.start) in (int, float)
        and type(item.transcript_order) is int
        for item in value
    )


def _valid_dispositions(value: object) -> bool:
    return type(value) is tuple and all(
        type(item) is SourceInvalidDisposition
        and type(item.target_id) is str
        and type(item.kind) is str and type(item.cause) is str
        and type(item.basis_claim_ids) is tuple
        and all(type(claim) is str for claim in item.basis_claim_ids)
        and item.representative_target_id is None
        for item in value
    )


def _source_index(plan: GroupedExtractionPlan) -> tuple[SourceSegmentReference, ...]:
    index = tuple(SourceSegmentReference(s.id, s.start, i)
                  for i, s in enumerate(plan.request.transcript.segments))
    if len({item.segment_id for item in index}) != len(index):
        raise ValueError('Invalid grouped source index.')
    return index


def _candidate(plan: GroupedExtractionPlan, stage: str, candidate: object):
    try:
        plan.validate()
        model = {'group_a': GroupACandidate, 'group_b': GroupBCandidate}[stage]
        if stage not in dict(plan.stages) or type(candidate) is not model:
            raise ValueError('Invalid grouped candidate.')
        checked = model.model_validate(_raw_candidate_data(candidate))
        validate_group_mask(checked, plan.request, stage)
        return checked
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise ValueError('Invalid grouped source preparation state.') from None


def _derive(plan: GroupedExtractionPlan, stage: str, candidate: object):
    checked = _candidate(plan, stage, candidate)
    index = _source_index(plan)
    by_id = {item.segment_id: item for item in index}

    def normalize(ids):
        if any(source not in by_id for source in ids):
            raise SourceValidationFailure('UNVERIFIED_EVIDENCE', 'Candidate references an unknown source.')
        return sorted(ids, key=lambda source: (by_id[source].start, by_id[source].transcript_order))

    data = _raw_candidate_data(checked)
    dispositions = []
    decision_indexes = []
    issue_indexes = []
    action_indexes = []
    topic_indexes = []
    if stage == 'group_a':
        decisions = data['decision_log']
        if decisions is not None:
            retained = []
            for i, decision in enumerate(decisions):
                try:
                    decision['source_segment_ids'] = normalize(decision['source_segment_ids'])
                except SourceValidationFailure:
                    dispositions.append(SourceInvalidDisposition(f'decisions[{i}]'))
                    continue
                retained.append(decision)
                decision_indexes.append(i)
            if decisions and not retained:
                raise SourceValidationFailure('UNVERIFIED_EVIDENCE', 'No Decision has valid sources.')
            data['decision_log'] = retained
        issues = data['open_issues']
        if issues is not None:
            retained = []
            for i, issue in enumerate(issues):
                try:
                    issue['source_segment_ids'] = normalize(issue['source_segment_ids'])
                except SourceValidationFailure:
                    dispositions.append(SourceInvalidDisposition(f'issues[{i}]'))
                    continue
                retained.append(issue)
                issue_indexes.append(i)
            if issues and not retained:
                raise SourceValidationFailure('UNVERIFIED_EVIDENCE', 'No Open Issue has valid sources.')
            data['open_issues'] = retained
        actions = data['action_items']
        if actions is not None:
            retained = []
            for i, action in enumerate(actions):
                try:
                    action['source_segment_ids'] = normalize(action['source_segment_ids'])
                    action['temporal_source_segment_ids'] = normalize(action['temporal_source_segment_ids'])
                    context = action['temporal_context_candidate']
                    if context is not None:
                        context['source_segment_ids'] = normalize(context['source_segment_ids'])
                except SourceValidationFailure:
                    dispositions.append(SourceInvalidDisposition(f'actions[{i}]'))
                    continue
                retained.append(action)
                action_indexes.append(i)
            if actions and not retained:
                raise SourceValidationFailure('UNVERIFIED_EVIDENCE', 'No Action Item has valid sources.')
            data['action_items'] = retained
    else:
        summary = data['meeting_summary']
        if summary is not None:
            summary['source_segment_ids'] = normalize(summary['source_segment_ids'])
            retained = []
            for i, topic in enumerate(summary['key_topics']):
                try:
                    topic['source_segment_ids'] = normalize(topic['source_segment_ids'])
                except SourceValidationFailure:
                    dispositions.append(SourceInvalidDisposition(f'summary.key_topics[{i}]'))
                    continue
                retained.append(topic)
                topic_indexes.append(i)
            summary['key_topics'] = retained
    model = type(checked)
    valid = model.model_validate(data)
    return (checked, valid, index, tuple(decision_indexes), tuple(issue_indexes), tuple(action_indexes),
            tuple(topic_indexes), tuple(dispositions))


def _binding(plan: GroupedExtractionPlan) -> bytes:
    return sha256(repr((plan._request_json, plan.profile, plan.stages, plan.bundles)).encode()).digest()


@dataclass(frozen=True, slots=True)
class SourceValidatedGroup:
    plan: GroupedExtractionPlan = field(repr=False)
    stage: str
    mask: tuple[str, ...]
    _original_json: str = field(repr=False)
    _valid_json: str = field(repr=False)
    source_segments: tuple[SourceSegmentReference, ...] = field(repr=False)
    decision_indexes: tuple[int, ...]
    issue_indexes: tuple[int, ...]
    action_indexes: tuple[int, ...]
    topic_indexes: tuple[int, ...]
    dispositions: tuple[SourceInvalidDisposition, ...]
    _plan_binding: bytes = field(repr=False)
    _original_binding: bytes = field(repr=False)

    def __post_init__(self):
        self.validate()

    def _read(self, raw: str):
        try:
            if type(raw) is not str:
                raise ValueError('Invalid snapshot.')
            model = {'group_a': GroupACandidate, 'group_b': GroupBCandidate}[self.stage]
            return model.model_validate_json(raw)
        except (ValueError, TypeError, KeyError):
            raise ValueError('Invalid grouped source preparation state.') from None

    @property
    def original_candidate(self):
        return self._read(self._original_json)

    @property
    def source_valid_candidate(self):
        return self._read(self._valid_json)

    def validate(self):
        try:
            if (type(self._original_json) is not str or type(self._valid_json) is not str
                    or type(self._plan_binding) is not bytes or type(self._original_binding) is not bytes
                    or type(self.mask) is not tuple or any(type(item) is not str for item in self.mask)
                    or type(self.decision_indexes) is not tuple or any(type(item) is not int for item in self.decision_indexes)
                    or type(self.issue_indexes) is not tuple or any(type(item) is not int for item in self.issue_indexes)
                    or type(self.action_indexes) is not tuple or any(type(item) is not int for item in self.action_indexes)
                    or type(self.topic_indexes) is not tuple or any(type(item) is not int for item in self.topic_indexes)
                    or not _valid_source_segments(self.source_segments)
                    or not _valid_dispositions(self.dispositions)):
                raise ValueError('Invalid storage types.')
            self.plan.validate()
            expected_original = sha256(self._plan_binding + self.stage.encode() + self._original_json.encode()).digest()
            if (self._plan_binding != _binding(self.plan) or self._original_binding != expected_original
                    or self.mask != dict(self.plan.stages)[self.stage]):
                raise ValueError('Invalid binding.')
            original, valid, index, decisions, issues, actions, topics, dispositions = _derive(self.plan, self.stage, self.original_candidate)
            if (self.source_valid_candidate != valid or self.source_segments != index
                    or type(self.source_segments) is not tuple or self.decision_indexes != decisions
                    or type(self.decision_indexes) is not tuple or self.issue_indexes != issues
                    or type(self.issue_indexes) is not tuple or self.action_indexes != actions
                    or type(self.action_indexes) is not tuple or self.topic_indexes != topics
                    or type(self.topic_indexes) is not tuple or self.dispositions != dispositions
                    or type(self.dispositions) is not tuple):
                raise ValueError('Inconsistent source preparation.')
        except (ValueError, TypeError, KeyError, AttributeError, SourceValidationFailure):
            raise ValueError('Invalid grouped source preparation state.') from None


class GroupedSourceValidator:
    """Prepare independently source-valid candidates without semantic verification."""

    def validate(self, plan: GroupedExtractionPlan, stage: str, candidate: GroupACandidate | GroupBCandidate) -> SourceValidatedGroup:
        original, valid, index, decisions, issues, actions, topics, dispositions = _derive(plan, stage, candidate)
        original_json = original.model_dump_json()
        binding = _binding(plan)
        original_binding = sha256(binding + stage.encode() + original_json.encode()).digest()
        return SourceValidatedGroup(
            plan, stage, dict(plan.stages)[stage], original_json, valid.model_dump_json(),
            index, decisions, issues, actions, topics, dispositions, binding, original_binding,
        )
