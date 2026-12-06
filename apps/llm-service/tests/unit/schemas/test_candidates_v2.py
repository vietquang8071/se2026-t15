from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.schemas.candidates import SummaryActionsCandidateV2


@pytest.fixture
def candidate():
    return {"meeting_summary": None, "action_items": [{"task": "Send notes", "owner": None,
        "raw_due_expression": "ngày 15", "priority": None, "context": None,
        "source_segment_ids": ["a", "b"], "temporal_source_segment_ids": ["a"],
        "temporal_context_candidate": {"day": None, "month": 12, "year": 2026, "source_segment_ids": ["b"]}}]}


def test_v2_accepts_claim_specific_evidence(candidate):
    result = SummaryActionsCandidateV2.model_validate(candidate)
    assert result.action_items[0].temporal_source_segment_ids == ["a"]


@pytest.mark.parametrize("change", [
    lambda x: x.pop("temporal_source_segment_ids"),
    lambda x: x.update(temporal_source_segment_ids=[]),
    lambda x: x.update(temporal_source_segment_ids=["a", "a"]),
    lambda x: x.update(temporal_source_segment_ids=["other"]),
    lambda x: x["temporal_context_candidate"].update(day=True),
    lambda x: x["temporal_context_candidate"].update(source_segment_ids=["other"]),
    lambda x: x["temporal_context_candidate"].update(month=None, year=None),
    lambda x: x.update(raw_due_expression=None),
])
def test_v2_rejects_invalid_evidence(candidate, change):
    payload = deepcopy(candidate)
    change(payload["action_items"][0])
    with pytest.raises(ValidationError):
        SummaryActionsCandidateV2.model_validate(payload)


def test_no_deadline_requires_empty_sources_and_null_context(candidate):
    action = candidate["action_items"][0]
    action.update(raw_due_expression=None, temporal_source_segment_ids=[], temporal_context_candidate=None)
    assert SummaryActionsCandidateV2.model_validate(candidate).action_items[0].raw_due_expression is None


@pytest.mark.parametrize("change", [
    lambda x: x.pop("temporal_context_candidate"),
    lambda x: x.update(extra="unexpected"),
    lambda x: x["temporal_context_candidate"].update(source_segment_ids=[]),
    lambda x: x["temporal_context_candidate"].update(source_segment_ids=["b", "b"]),
    lambda x: x["temporal_context_candidate"].update(month=13),
    lambda x: x["temporal_context_candidate"].update(year=0),
    lambda x: x["temporal_context_candidate"].update(day=32),
    lambda x: x["temporal_context_candidate"].update(extra="unexpected"),
    lambda x: x.update(raw_due_expression=None, temporal_source_segment_ids=[]),
])
def test_v2_rejects_additional_invalid_structures(candidate, change):
    change(candidate["action_items"][0])
    with pytest.raises(ValidationError):
        SummaryActionsCandidateV2.model_validate(candidate)
