"""Strict internal candidates returned by extraction prompts.

These models validate structure only. Transcript-reference existence and claim
support are checked by later pipeline stages, before building public responses.
"""

from __future__ import annotations

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ContractModel, NonBlankString, OpaqueId, ensure_unique
from app.schemas.request import ExtractionRequest
from app.schemas.response import EventType, Priority

CANDIDATE_SCHEMA_VERSION = "candidate-v1"


class _SourcedCandidate(ContractModel):
    """Shared structural rules for candidates citing transcript segments."""

    source_segment_ids: list[OpaqueId] = Field(min_length=1)

    @field_validator("source_segment_ids")
    @classmethod
    def source_segment_ids_are_unique(cls, value: list[str]) -> list[str]:
        ensure_unique(value, label="source_segment_ids")
        return value


class KeyTopicCandidate(_SourcedCandidate):
    """Unverified topic and discussion text with transcript references."""

    topic: NonBlankString
    brief_discussion: NonBlankString


class MeetingSummaryCandidate(_SourcedCandidate):
    """Unverified summary content, without derived meeting metadata."""

    overview: NonBlankString
    key_topics: list[KeyTopicCandidate]


class ActionItemCandidate(_SourcedCandidate):
    """Unverified commitment candidate before temporal/evidence processing."""

    task: NonBlankString
    owner: NonBlankString | None
    raw_due_expression: NonBlankString | None
    priority: Priority | None
    context: NonBlankString | None


class TemporalContextCandidate(_SourcedCandidate):
    """Unverified date components with their own evidence."""

    day: int | None = Field(ge=1, le=31)
    month: int | None = Field(ge=1, le=12)
    year: int | None = Field(ge=1, le=9999)

    @model_validator(mode="after")
    def has_component(self) -> TemporalContextCandidate:
        if all(value is None for value in (self.day, self.month, self.year)):
            raise ValueError("Temporal context requires a date component.")
        return self


class ActionItemCandidateV2(ActionItemCandidate):
    """Candidate with claim-specific, still unverified temporal sources."""

    temporal_source_segment_ids: list[OpaqueId]
    temporal_context_candidate: TemporalContextCandidate | None

    @model_validator(mode="after")
    def temporal_sources_are_consistent(self) -> ActionItemCandidateV2:
        ensure_unique(self.temporal_source_segment_ids, label="temporal_source_segment_ids")
        if self.raw_due_expression is None:
            if self.temporal_source_segment_ids or self.temporal_context_candidate is not None:
                raise ValueError("Temporal evidence requires an expression.")
        elif not self.temporal_source_segment_ids:
            raise ValueError("Temporal expression requires evidence.")
        sources = set(self.source_segment_ids)
        if not set(self.temporal_source_segment_ids).issubset(sources):
            raise ValueError("Temporal sources must be artifact sources.")
        if self.temporal_context_candidate is not None and not set(
            self.temporal_context_candidate.source_segment_ids
        ).issubset(sources):
            raise ValueError("Temporal context sources must be artifact sources.")
        return self


class SummaryActionsCandidateV2(ContractModel):
    meeting_summary: MeetingSummaryCandidate | None
    action_items: list[ActionItemCandidateV2] | None


class SummaryActionsCandidate(ContractModel):
    """Candidate output for the currently supported summary/actions modules."""

    meeting_summary: MeetingSummaryCandidate | None
    action_items: list[ActionItemCandidate] | None


def validate_candidate_for_request(
    candidate: SummaryActionsCandidate | SummaryActionsCandidateV2,
    request: ExtractionRequest,
) -> SummaryActionsCandidate | SummaryActionsCandidateV2:
    """Ensure candidate module presence matches the request.

    This deliberately does not resolve source IDs against the transcript or
    assess whether the cited text supports any generated claim.
    """

    requested_modules = set(request.extraction.requested_modules)
    supported_modules = {"meeting_summary", "action_items"}
    unsupported_modules = requested_modules - supported_modules
    if unsupported_modules:
        names = ", ".join(sorted(unsupported_modules))
        raise ValueError(f"Unsupported requested modules: {names}.")

    if "meeting_summary" in requested_modules:
        if candidate.meeting_summary is None:
            raise ValueError("Requested meeting_summary module must not be null.")
    elif candidate.meeting_summary is not None:
        raise ValueError("Unrequested meeting_summary module must be null.")

    if "action_items" in requested_modules:
        if candidate.action_items is None:
            raise ValueError("Requested action_items module must not be null.")
    elif candidate.action_items is not None:
        raise ValueError("Unrequested action_items module must be null.")

    return candidate


class DecisionCandidate(_SourcedCandidate):
    decision: NonBlankString
    rationale: NonBlankString | None
    alternatives_considered: NonBlankString | None


class OpenIssueCandidate(_SourcedCandidate):
    issue_or_question: NonBlankString
    raised_by: NonBlankString | None
    blocker_severity: Priority | None


class FollowUpCandidate(_SourcedCandidate):
    item: NonBlankString
    responsible_party: NonBlankString | None
    target_trigger_or_date: NonBlankString | None
    temporal_expression: NonBlankString | None
    temporal_source_segment_ids: list[OpaqueId]
    temporal_context_candidate: TemporalContextCandidate | None

    @model_validator(mode="after")
    def temporal_sources_are_consistent(self) -> FollowUpCandidate:
        ensure_unique(self.temporal_source_segment_ids, label="temporal_source_segment_ids")
        if self.temporal_expression is None:
            if self.temporal_source_segment_ids or self.temporal_context_candidate is not None:
                raise ValueError("Temporal evidence requires an expression.")
        elif self.target_trigger_or_date is None or not self.temporal_source_segment_ids:
            raise ValueError("Temporal expression requires a target and evidence.")
        _validate_temporal_sources(self.source_segment_ids, self.temporal_source_segment_ids, self.temporal_context_candidate)
        return self


class TimelineEventCandidate(_SourcedCandidate):
    event: NonBlankString
    event_type: EventType
    raw_statement: NonBlankString
    temporal_expression: NonBlankString
    temporal_source_segment_ids: list[OpaqueId] = Field(min_length=1)
    temporal_context_candidate: TemporalContextCandidate | None

    @model_validator(mode="after")
    def temporal_sources_are_consistent(self) -> TimelineEventCandidate:
        ensure_unique(self.temporal_source_segment_ids, label="temporal_source_segment_ids")
        _validate_temporal_sources(self.source_segment_ids, self.temporal_source_segment_ids, self.temporal_context_candidate)
        return self


def _validate_temporal_sources(sources: list[str], temporal: list[str], context: TemporalContextCandidate | None) -> None:
    if not set(temporal).issubset(sources) or (context is not None and not set(context.source_segment_ids).issubset(sources)):
        raise ValueError("Temporal sources must be artifact sources.")


class GroupACandidate(ContractModel):
    decision_log: list[DecisionCandidate] | None
    open_issues: list[OpenIssueCandidate] | None
    action_items: list[ActionItemCandidateV2] | None


class GroupBCandidate(ContractModel):
    follow_up_items: list[FollowUpCandidate] | None
    timeline_events: list[TimelineEventCandidate] | None
    meeting_summary: MeetingSummaryCandidate | None


class SixModuleCandidate(ContractModel):
    meeting_summary: MeetingSummaryCandidate | None
    action_items: list[ActionItemCandidateV2] | None
    decision_log: list[DecisionCandidate] | None
    open_issues: list[OpenIssueCandidate] | None
    follow_up_items: list[FollowUpCandidate] | None
    timeline_events: list[TimelineEventCandidate] | None


GROUP_MODULES = {
    "group_a": ("decision_log", "open_issues", "action_items"),
    "group_b": ("follow_up_items", "timeline_events", "meeting_summary"),
}


def validate_group_mask(candidate: GroupACandidate | GroupBCandidate, request: ExtractionRequest, stage: str) -> None:
    modules = GROUP_MODULES[stage]
    requested = set(request.extraction.requested_modules)
    if not requested.intersection(modules):
        raise ValueError("Executed group has no requested modules.")
    if any((getattr(candidate, name) is not None) != (name in requested) for name in modules):
        raise ValueError("Group modules do not match request.")


def _raw_candidate_data(value: object) -> object:
    """Reconstruct model data without dropping fields introduced by unchecked copies."""
    from pydantic import BaseModel
    if isinstance(value, BaseModel):
        data = {key: _raw_candidate_data(item) for key, item in value.__dict__.items()}
        if value.__pydantic_extra__:
            data.update({key: _raw_candidate_data(item) for key, item in value.__pydantic_extra__.items()})
        return data
    if isinstance(value, list):
        return [_raw_candidate_data(item) for item in value]
    if isinstance(value, dict):
        return {key: _raw_candidate_data(item) for key, item in value.items()}
    return value


def aggregate_group_candidates(request: ExtractionRequest, group_a: GroupACandidate | None, group_b: GroupBCandidate | None) -> SixModuleCandidate:
    requested = set(request.extraction.requested_modules)
    values = {key: None for keys in GROUP_MODULES.values() for key in keys}
    for stage, group, model in (("group_a", group_a, GroupACandidate), ("group_b", group_b, GroupBCandidate)):
        expected = bool(requested.intersection(GROUP_MODULES[stage]))
        if expected != (group is not None) or (group is not None and type(group) is not model):
            raise ValueError("Group presence or type does not match request.")
        if group is not None:
            validated = model.model_validate(_raw_candidate_data(group))
            validate_group_mask(validated, request, stage)
            for key in GROUP_MODULES[stage]:
                values[key] = _raw_candidate_data(getattr(validated, key))
    result = SixModuleCandidate.model_validate(values)
    if any((getattr(result, key) is not None) != (key in requested) for key in values):
        raise ValueError("Aggregate modules do not match request.")
    return result
