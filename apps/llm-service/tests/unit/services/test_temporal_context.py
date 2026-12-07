import asyncio
from datetime import date

import pytest

from app.services.evidence import EvidenceVerifier
from app.services.temporal_context import prepare_temporal_context
from app.services.temporal_resolver import TemporalInput, TemporalResolver
from test_evidence_v14 import provider_for, source


def verified():
    value = source()
    return asyncio.run(EvidenceVerifier(provider=provider_for(value), provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))


def test_constructs_context_and_orders_claim_specific_sources():
    result = prepare_temporal_context(verified(), 0)
    assert result.expression_source_ids == ("seg-a2",)
    assert result.evidence_order == ("seg-a1", "seg-a2")
    context = result.verified_context
    assert context.target_id == "actions[0]" and context.month == 12 and context.year == 2026
    assert context.source_segment_ids == ("seg-a1",)
    temporal_input = TemporalInput("ngày 15", date(2026, 10, 9), "UTC", result.expression_source_ids, context,
        request_id=context.request_id, transcript_revision_id=context.transcript_revision_id,
        target_id=context.target_id, temporal_claim_id=context.temporal_claim_id,
        context_claim_id=context.context_claim_id, evidence_order=result.evidence_order)
    resolved = TemporalResolver().resolve(temporal_input)
    assert resolved.resolved_date == date(2026, 12, 15)
    assert resolved.source_segment_ids == ["seg-a1", "seg-a2"]


def test_unknown_action_index_is_rejected():
    with pytest.raises(ValueError):
        prepare_temporal_context(verified(), 8)


def verified_with_status(claim_id, status):
    import json
    from app.providers.models import ProviderResult
    from fakes.provider import FakeProvider
    from test_evidence_v14 import checks
    value = source()
    rows = checks(value)
    next(row for row in rows if row["claim_id"] == claim_id)["status"] = status
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": rows}), model_id="fake-model", finish_reason="stop", usage=None))
    return asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))


@pytest.mark.parametrize("claim_id", ["actions[0].task", "actions[0].raw_due_expression", "actions[0].temporal_context"])
@pytest.mark.parametrize("status", ["uncertain", "unsupported"])
def test_unverified_claim_does_not_build_context(claim_id, status):
    result = prepare_temporal_context(verified_with_status(claim_id, status), 0)
    assert result.verified_context is None
    assert result.expression_source_ids == ("seg-a2",)
    assert result.evidence_order == ("seg-a2",)


@pytest.mark.parametrize("field", ["request_id", "transcript_revision_id", "claim_id", "content", "source_segment_ids"])
def test_corrupted_claim_state_fails_closed(field):
    value = verified()
    claim = next(c for c in value.source_validated.claims if c.claim_id.endswith(".temporal_context"))
    changes = {"request_id": "other", "transcript_revision_id": "other", "claim_id": "actions[99].temporal_context",
               "content": "sensitive-bad-content", "source_segment_ids": ("unknown-secret",)}
    object.__setattr__(claim, field, changes[field])
    with pytest.raises(ValueError, match="Temporal context state is invalid") as error:
        prepare_temporal_context(value, 0)
    assert "sensitive-bad-content" not in str(error.value)
    assert "unknown-secret" not in str(error.value)


def test_missing_verdict_fails_closed():
    value = verified()
    object.__setattr__(value, "verdicts", value.verdicts[:-1])
    with pytest.raises(ValueError):
        prepare_temporal_context(value, 0)


def test_legacy_state_is_rejected():
    from test_evidence_verification import make_source, run_verifier, all_supported
    source_value = make_source()
    value, _ = run_verifier(source_value, all_supported(source_value))
    with pytest.raises(ValueError):
        prepare_temporal_context(value, 0)


def test_representation_hides_meeting_values():
    value = verified()
    result = prepare_temporal_context(value, 0)
    for secret in ("seg-a1", "seg-a2", "2026", value.source_validated.request_id, value.source_validated.transcript_revision_id):
        assert secret not in repr(result)
        assert secret not in repr(result.verified_context)


def verify_projected(projected):
    from dataclasses import replace
    from app.services.source_validation import SourceValidator
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    value = SourceValidator().validate(replace(projected, prepared_extraction=prepared))
    return asyncio.run(EvidenceVerifier(provider=provider_for(value), provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))


def test_no_expression_or_context_returns_no_verified_context():
    from test_source_validation_v2 import action, make_v2
    item = action()
    item.update(raw_due_expression=None, temporal_source_segment_ids=[], temporal_context_candidate=None)
    result = prepare_temporal_context(verify_projected(make_v2([item])), 0)
    assert result.verified_context is None and result.expression_source_ids == () and result.evidence_order == ()
    item = action()
    item["temporal_context_candidate"] = None
    result = prepare_temporal_context(verify_projected(make_v2([item])), 0)
    assert result.verified_context is None and result.evidence_order == ("seg-a2",)


def test_filtered_original_indexes_and_independent_targets():
    from test_source_validation_v2 import action, make_v2
    items = [action(), action(), action()]
    items[2]["temporal_context_candidate"]["year"] = 2027
    projected = make_v2(items)
    projected.action_items[0].temporal_source_segment_ids = ["missing"]
    value = verify_projected(projected)
    with pytest.raises(ValueError):
        prepare_temporal_context(value, 0)
    assert prepare_temporal_context(value, 1).verified_context.year == 2026
    assert prepare_temporal_context(value, 2).verified_context.year == 2027
    assert prepare_temporal_context(value, 2).verified_context.target_id == "actions[2]"


def ordering_state(expression, context, *, tie=False):
    from dataclasses import replace
    from app.schemas.request import ExtractionRequest
    from test_source_validation_v2 import action, make_v2
    item = action()
    item["source_segment_ids"] = ["z", "a", "y", "b", "unrelated"]
    item["temporal_source_segment_ids"] = expression
    item["temporal_context_candidate"]["source_segment_ids"] = context
    projected = make_v2([item])
    payload = projected.prepared_extraction.request.model_dump(mode="json")
    payload["transcript"]["segments"] = [
        {"id": name, "start": start, "end": start + 0.5, "speaker_id": "speaker_1", "text": "synthetic"}
        for name, start in [("z", 1.0), ("a", 1.0 if tie else 2.0), ("y", 3.0), ("b", 4.0),
                            ("unrelated", 5.0), ("seg-a1", 6.0), ("seg-a2", 7.0)]
    ]
    request = ExtractionRequest.model_validate(payload)
    return verify_projected(replace(projected, prepared_extraction=replace(projected.prepared_extraction, request=request)))


@pytest.mark.parametrize(("expression", "context", "expected"), [
    (["y"], ["z"], ("z", "y")),
    (["z"], ["y"], ("z", "y")),
    (["z", "y"], ["a", "b"], ("z", "a", "y", "b")),
    (["z", "y"], ["a", "y"], ("z", "a", "y")),
])
def test_union_uses_actual_transcript_metadata(expression, context, expected):
    result = prepare_temporal_context(ordering_state(expression, context), 0)
    assert result.evidence_order == expected
    assert "unrelated" not in result.evidence_order


def test_equal_timestamp_uses_transcript_order_not_alphabetical():
    result = prepare_temporal_context(ordering_state(["a"], ["z"], tie=True), 0)
    assert result.evidence_order == ("z", "a")


def resolve_from_helper(value, expression):
    prepared = prepare_temporal_context(value, 0)
    context = prepared.verified_context
    request = value.source_validated.projected.prepared_extraction.request
    temporal_input = TemporalInput(expression, request.meeting.anchor_date, request.meeting.timezone,
        prepared.expression_source_ids, context, request_id=context.request_id,
        transcript_revision_id=context.transcript_revision_id, target_id=context.target_id,
        temporal_claim_id=context.temporal_claim_id, context_claim_id=context.context_claim_id,
        evidence_order=prepared.evidence_order)
    return TemporalResolver().resolve(temporal_input)


def test_context_dependent_range_and_absolute_source_behavior():
    from test_source_validation_v2 import action, make_v2
    item = action()
    item["raw_due_expression"] = "từ ngày 10 đến ngày 15"
    result = resolve_from_helper(verify_projected(make_v2([item])), item["raw_due_expression"])
    assert result.status == "date_range" and result.start_date == date(2026, 12, 10)
    assert result.end_date == date(2026, 12, 15) and result.source_segment_ids == ["seg-a1", "seg-a2"]
    item["raw_due_expression"] = "2026-12-15"
    result = resolve_from_helper(verify_projected(make_v2([item])), item["raw_due_expression"])
    assert result.status == "exact_date" and result.source_segment_ids == ["seg-a2"]


@pytest.mark.parametrize("changes", [{"year": None}, {"day": 14}])
def test_incomplete_or_conflicting_context_does_not_fabricate_date(changes):
    from test_source_validation_v2 import action, make_v2
    item = action()
    item["temporal_context_candidate"].update(changes)
    result = resolve_from_helper(verify_projected(make_v2([item])), item["raw_due_expression"])
    assert result.status == "unresolved" and result.resolved_date is None
    assert result.source_segment_ids == ["seg-a2"]


@pytest.mark.parametrize("field", ["request_id", "transcript_revision_id"])
def test_cross_request_or_revision_verdict_rejected(field):
    value = verified()
    verdict = next(v for v in value.verdicts if v.claim_id.endswith(".temporal_context"))
    object.__setattr__(verdict, field, "different-secret")
    with pytest.raises(ValueError, match="Temporal context state is invalid"):
        prepare_temporal_context(value, 0)


def test_claim_source_outside_artifact_fails_closed():
    value = ordering_state(["z"], ["a"])
    claim = next(c for c in value.source_validated.claims if c.claim_id.endswith(".temporal_context"))
    object.__setattr__(claim, "source_segment_ids", ("seg-a1",))
    with pytest.raises(ValueError):
        prepare_temporal_context(value, 0)


def test_separate_requests_do_not_share_context():
    from dataclasses import replace
    from app.schemas.request import ExtractionRequest
    from test_source_validation_v2 import action, make_v2
    projected = make_v2([action()])
    payload = projected.prepared_extraction.request.model_dump(mode="json")
    payload["request_id"] = "different-request"
    payload["transcript"]["revision_id"] = "different-revision"
    other = replace(projected, prepared_extraction=replace(projected.prepared_extraction, request=ExtractionRequest.model_validate(payload)))
    first = prepare_temporal_context(verified(), 0).verified_context
    second = prepare_temporal_context(verify_projected(other), 0).verified_context
    assert first.request_id != second.request_id
    assert first.transcript_revision_id != second.transcript_revision_id
