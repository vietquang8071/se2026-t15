import json
from dataclasses import replace

import pytest

from app.schemas.candidates import SummaryActionsCandidateV2
from app.services.models import PreparedExtraction
from app.services.projection import ExtractionProjector
from app.services.source_validation import SourceValidator
from app.services.validation_models import SourceValidationFailure
from test_source_validation import make_projected, summary


def make_v2(actions):
    base = make_projected({"meeting_summary": summary(), "action_items": []})
    candidate = SummaryActionsCandidateV2.model_validate({"meeting_summary": summary(), "action_items": actions})
    return ExtractionProjector().project(PreparedExtraction(
        request=base.prepared_extraction.request, candidate=candidate, prompt_version="extract-v1.1",
        candidate_schema_version="candidate-v2", model_id="test-model"))


def action():
    return {"task": "Send", "owner": None, "raw_due_expression": "ngày 15", "priority": None,
            "context": None, "source_segment_ids": ["seg-a2", "seg-a1"],
            "temporal_source_segment_ids": ["seg-a2"],
            "temporal_context_candidate": {"day": None, "month": 12, "year": 2026,
                                           "source_segment_ids": ["seg-a1"]}}


def test_v2_claim_specific_sources_and_context_content():
    result = SourceValidator().validate(make_v2([action()]))
    claims = {claim.claim_id: claim for claim in result.claims}
    assert claims["actions[0].task"].source_segment_ids == ("seg-a1", "seg-a2")
    assert claims["actions[0].raw_due_expression"].source_segment_ids == ("seg-a2",)
    assert claims["actions[0].temporal_context"].source_segment_ids == ("seg-a1",)
    assert json.loads(claims["actions[0].temporal_context"].content) == {"day": None, "month": 12, "year": 2026}


def test_invalid_action_does_not_leave_orphan_claims():
    projected = make_v2([action(), action()])
    projected.action_items[0].temporal_source_segment_ids = ["missing"]
    result = SourceValidator().validate(projected)
    assert result.action_claim_indexes == (1,)
    assert not any(c.claim_id.startswith("actions[0]") for c in result.claims)
    assert any(c.claim_id == "actions[1].temporal_context" for c in result.claims)


def test_all_invalid_actions_fail_closed():
    projected = make_v2([action()])
    projected.action_items[0].temporal_source_segment_ids = ["missing"]
    with pytest.raises(SourceValidationFailure):
        SourceValidator().validate(projected)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "wrong_id", "wrong_request", "wrong_revision", "wrong_content", "wrong_sources"])
def test_tampered_claims_fail_invariants(mutation):
    result = SourceValidator().validate(make_v2([action()]))
    claims = list(result.claims)
    index = next(i for i, c in enumerate(claims) if c.claim_id == "actions[0].temporal_context")
    original = claims[index]
    if mutation == "missing":
        claims.pop(index)
    elif mutation == "duplicate":
        claims.append(original)
    else:
        field, value = {"wrong_id": ("claim_id", "actions[1].temporal_context"),
            "wrong_request": ("request_id", "other"), "wrong_revision": ("transcript_revision_id", "other"),
            "wrong_content": ("content", '{"day":5}'), "wrong_sources": ("source_segment_ids", ("seg-a2",))}[mutation]
        claims[index] = replace(original, **{field: value})
    with pytest.raises(ValueError):
        replace(result, claims=tuple(claims))


def test_mutated_retained_context_is_rejected():
    result = SourceValidator().validate(make_v2([action()]))
    result.action_candidates[0].temporal_context_candidate.month = 11
    with pytest.raises(ValueError):
        result.validate_invariants()


def test_mutated_raw_expression_is_rejected():
    result = SourceValidator().validate(make_v2([action()]))
    result.action_candidates[0].raw_due_expression = "ngày 20"
    with pytest.raises(ValueError):
        result.validate_invariants()


def test_v2_absence_and_no_deadline():
    empty = SourceValidator().validate(make_v2([]))
    assert [c.claim_id for c in empty.claims if c.claim_id.startswith("actions")] == ["actions.absence"]
    item = action()
    item.update(raw_due_expression=None, temporal_source_segment_ids=[], temporal_context_candidate=None)
    result = SourceValidator().validate(make_v2([item]))
    assert [c.claim_id for c in result.claims if c.claim_id.startswith("actions")] == ["actions[0].task"]


def test_projection_cannot_substitute_candidate_action():
    projected = make_v2([action()])
    forged = projected.action_items[0].model_copy(update={"task": "forged"})
    tampered = replace(projected, action_items=[forged])
    with pytest.raises((ValueError, SourceValidationFailure)):
        SourceValidator().validate(tampered)


def test_v2_evidence_order_uses_transcript_tie_breaker():
    projected = make_v2([action()])
    request = projected.prepared_extraction.request
    payload = request.model_dump(mode="json")
    payload["transcript"]["segments"][1]["start"] = payload["transcript"]["segments"][0]["start"]
    from app.schemas.request import ExtractionRequest
    tied = replace(projected, prepared_extraction=replace(projected.prepared_extraction, request=ExtractionRequest.model_validate(payload)))
    tied.action_items[0].temporal_source_segment_ids = ["seg-a2", "seg-a1"]
    tied.action_items[0].temporal_context_candidate.source_segment_ids = ["seg-a2", "seg-a1"]
    result = SourceValidator().validate(tied)
    claims = {claim.claim_id: claim for claim in result.claims}
    assert claims["actions[0].raw_due_expression"].source_segment_ids == ("seg-a1", "seg-a2")
    assert claims["actions[0].temporal_context"].source_segment_ids == ("seg-a1", "seg-a2")


@pytest.mark.parametrize("field,value", [
    ("temporal_source_segment_ids", []),
    ("temporal_source_segment_ids", ["seg-a2", "seg-a2"]),
    ("temporal_source_segment_ids", ["seg-a1", "unknown"]),
])
def test_mutated_temporal_sources_fail_closed(field, value):
    projected = make_v2([action()])
    setattr(projected.action_items[0], field, value)
    with pytest.raises(SourceValidationFailure):
        SourceValidator().validate(projected)


def test_mutated_context_sources_outside_artifact_fail_closed():
    item = action()
    item["source_segment_ids"] = ["seg-a1"]
    item["temporal_source_segment_ids"] = ["seg-a1"]
    projected = make_v2([item])
    projected.action_items[0].temporal_context_candidate.source_segment_ids = ["seg-a2"]
    with pytest.raises(SourceValidationFailure):
        SourceValidator().validate(projected)


def test_noncanonical_retained_sources_rejected():
    item = action()
    item["temporal_source_segment_ids"] = ["seg-a2", "seg-a1"]
    result = SourceValidator().validate(make_v2([item]))
    retained = result.action_candidates[0]
    retained.temporal_source_segment_ids.reverse()
    with pytest.raises(ValueError):
        result.validate_invariants()


def test_mutated_unknown_context_source_fails_closed():
    projected = make_v2([action()])
    projected.action_items[0].temporal_context_candidate.source_segment_ids = ["missing"]
    with pytest.raises(SourceValidationFailure):
        SourceValidator().validate(projected)


def test_v2_deadline_without_context_has_only_deadline_claim():
    item = action()
    item["temporal_context_candidate"] = None
    result = SourceValidator().validate(make_v2([item]))
    ids = [c.claim_id for c in result.claims if c.claim_id.startswith("actions")]
    assert ids == ["actions[0].task", "actions[0].raw_due_expression"]


def test_candidate_type_mismatch_is_rejected():
    from app.schemas.candidates import ActionItemCandidate
    projected = make_v2([action()])
    legacy = ActionItemCandidate.model_validate({k: v for k, v in action().items() if not k.startswith("temporal_")})
    tampered = replace(projected, action_items=[legacy])
    with pytest.raises((ValueError, SourceValidationFailure)):
        SourceValidator().validate(tampered)


def test_unvalidated_nested_model_copy_is_rejected_without_exception_leak():
    projected = make_v2([action()])
    forged = projected.action_items[0].model_copy(update={"temporal_context_candidate": {
        "day": None, "month": 12, "year": 2026, "source_segment_ids": ["seg-a1"]}})
    projected.prepared_extraction.candidate.action_items[0] = forged
    projected.action_items[0] = forged
    with pytest.raises(SourceValidationFailure):
        SourceValidator().validate(projected)
