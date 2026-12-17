"""Strict extraction shapes with room for deterministic cleanup."""

from typing import Literal

from pydantic import TypeAdapter

from app.schemas.common import ContractModel
from app.schemas.response import Priority

CANDIDATE_VERSION = "candidate-v4"
GROUPS = (
    ("action_items",),
    ("meeting_summary", "decision_log", "open_issues"),
)
SUPPORTED_MODULES = frozenset(module for group in GROUPS for module in group)


class SourcedCandidate(ContractModel):
    source_segment_ids: list[str]
    review_hints: list[Literal["uncertain", "conflict"]]


class KeyTopic(SourcedCandidate):
    topic: str
    brief_discussion: str


class SummaryCandidate(SourcedCandidate):
    overview: str
    key_topics: list[KeyTopic]


class DeadlineCandidate(ContractModel):
    raw_expression: str
    source_segment_ids: list[str]
    reference: Literal["meeting_anchor", "other", "unspecified"]
    orientation: Literal["past", "present", "future", "unspecified"]
    context_expression: str | None
    context_source_segment_ids: list[str]


class ActionCandidate(SourcedCandidate):
    task: str
    owner: str | None
    owner_speaker_id: str | None
    priority: Priority | None
    context: str | None
    deadline: DeadlineCandidate | None


class DecisionCandidate(SourcedCandidate):
    decision: str
    rationale: str | None
    alternatives_considered: str | None


class IssueCandidate(SourcedCandidate):
    issue_or_question: str
    raised_by: str | None
    blocker_severity: Priority | None


MODULE_ADAPTERS = {
    "action_items": TypeAdapter(list[ActionCandidate]),
    "meeting_summary": TypeAdapter(SummaryCandidate),
    "decision_log": TypeAdapter(list[DecisionCandidate]),
    "open_issues": TypeAdapter(list[IssueCandidate]),
}


def candidate_group_schema(modules):
    properties, definitions = TypeAdapter.json_schemas([
        (name, "validation", MODULE_ADAPTERS[name]) for name in modules
    ])
    return {
        "type": "object",
        "properties": {name: properties[name, "validation"] for name in modules},
        "required": list(modules),
        "additionalProperties": False,
        **definitions,
    }
