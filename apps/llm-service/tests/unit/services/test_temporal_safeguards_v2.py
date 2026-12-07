import asyncio
import json
from dataclasses import replace
from datetime import date

import pytest

from app.providers.models import ProviderResult
from app.services.evidence import EvidenceVerifier
from app.services.source_validation import SourceValidator
from app.services.temporal_safeguards import TemporalReviewProcessor
from fakes.provider import FakeProvider
from test_evidence_v14 import checks
from test_source_validation_v2 import action, make_v2


def verify_item(item, overrides=None):
    projected = make_v2([item])
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    source = SourceValidator().validate(replace(projected, prepared_extraction=prepared))
    rows = checks(source)
    for row in rows:
        if row["claim_id"] in (overrides or {}):
            row.update(overrides[row["claim_id"]])
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": rows}), model_id="fake-model", finish_reason="stop", usage=None))
    return asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(source))


def verified(expression="ngày 15", status="supported", reason=None, reference="meeting_anchor", orientation="future"):
    item = action()
    item["raw_due_expression"] = expression
    if expression is None:
        item.update(temporal_source_segment_ids=[], temporal_context_candidate=None)
    return verify_item(item, {"actions[0].raw_due_expression": {"status": status, "reason": reason,
        "reference_kind": reference, "temporal_orientation": orientation}})


def test_v2_supported_partial_date_uses_context_sources():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified())
    assert result.action_due_dates == ("2026-12-15",)
    assert result.action_due_resolutions[0].status == "exact_date"
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a1", "seg-a2"]
    assert result.action_items[0].raw_due_expression == "ngày 15"


@pytest.mark.parametrize(("expression", "reference", "orientation", "status", "expected_date"), [
    ("vào 2026-12-15", "unknown", "unknown", "exact_date", "2026-12-15"),
    ("thứ Sáu tới", "meeting_anchor", "future", "exact_date", "2026-10-09"),
    ("tuần sau", "meeting_anchor", "future", "date_range", None),
    ("cuối tháng", "meeting_anchor", "present", "date_range", None),
    ("2026-02-31", "unknown", "unknown", "unresolved", None),
    ("ngày mai", "other_reference", "future", "unresolved", None),
    ("không phải ngày 15", "unknown", "unknown", "unresolved", None),
])
def test_v2_resolution_and_expression_only_sources(expression, reference, orientation, status, expected_date):
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified(expression, reference=reference, orientation=orientation))
    assert result.action_due_dates == (expected_date,)
    assert result.action_due_resolutions[0].status == status
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a2"]
    assert ("date_range_needs_confirmation" in result.action_review_reasons[0]) == (status == "date_range")
    assert ("temporal_unresolved" in result.action_review_reasons[0]) == (status == "unresolved")


def test_uncertain_iso_and_conflict_never_resolve():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("2026-12-15", status="uncertain", reason="conflicting_deadlines"))
    assert result.action_due_dates == (None,) and result.action_due_resolutions[0].status == "unresolved"
    assert {"conflicting_statements", "claim_uncertain", "temporal_unresolved"}.issubset(result.action_review_reasons[0])


def test_unsupported_deadline_is_cleared_but_task_retained():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("2026-12-15", status="unsupported", reason="superseded"))
    assert result.action_items[0].task == "Send" and result.action_items[0].raw_due_expression is None
    assert result.action_due_resolutions == (None,) and result.action_due_dates == (None,)
    assert "evidence_unverified" in result.action_review_reasons[0]
    assert not hasattr(result.action_items[0], "temporal_source_segment_ids")


@pytest.mark.parametrize(("expression", "status", "reference"), [
    (None, "supported", "meeting_anchor"), ("2026-12-15", "uncertain", "meeting_anchor"),
    ("2026-12-15", "unsupported", "meeting_anchor"), ("ngày mai", "supported", "unknown"),
])
def test_ineligible_deadline_never_calls_resolver(expression, status, reference):
    from app.services.temporal_resolver import TemporalResolver
    class CountingResolver(TemporalResolver):
        def __init__(self): self.calls = 0
        def resolve(self, value):
            self.calls += 1
            return super().resolve(value)
    resolver = CountingResolver()
    TemporalReviewProcessor(temporal_policy="v2", resolver=resolver).process(verified(expression, status=status, reference=reference))
    assert resolver.calls == 0


def test_range_and_context_sources():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("từ ngày 10 đến ngày 15"))
    resolution = result.action_due_resolutions[0]
    assert resolution.status == "date_range" and resolution.start_date == date(2026, 12, 10)
    assert resolution.end_date == date(2026, 12, 15) and resolution.source_segment_ids == ["seg-a1", "seg-a2"]
    assert result.action_due_dates == (None,) and "date_range_needs_confirmation" in result.action_review_reasons[0]


def test_forged_exact_date_and_sources_are_rejected():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("2026-12-15"))
    with pytest.raises(ValueError):
        replace(result, action_due_dates=("2026-12-16",), action_due_resolutions=(result.action_due_resolutions[0].model_copy(update={"resolved_date": date(2026, 12, 16)}),))
    with pytest.raises(ValueError):
        replace(result, action_due_resolutions=(result.action_due_resolutions[0].model_copy(update={"source_segment_ids": ["seg-a1", "seg-a2"]}),))


@pytest.mark.parametrize("sources", [["seg-a1"], ["seg-a2", "seg-a1"], ["seg-a1", "seg-a2", "extra"]])
def test_context_resolution_rejects_missing_wrong_order_or_extra_sources(sources):
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified())
    with pytest.raises(ValueError):
        replace(result, action_due_resolutions=(result.action_due_resolutions[0].model_copy(update={"source_segment_ids": sources}),))


@pytest.mark.parametrize("sources", [["seg-a2", "seg-a1"], ["seg-a1", "seg-a1", "seg-a2"]])
def test_safeguarded_action_sources_must_match_canonical_candidate(sources):
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("2026-12-15"))
    with pytest.raises(ValueError):
        replace(result, action_items=(result.action_items[0].model_copy(update={"source_segment_ids": sources}),))


def test_supported_priority_cannot_be_silently_removed():
    item = action()
    item["priority"] = "High"
    result = TemporalReviewProcessor(temporal_policy="v2").process(verify_item(item))
    with pytest.raises(ValueError):
        replace(result, action_items=(result.action_items[0].model_copy(update={"priority": None}),))


@pytest.mark.parametrize("mode", ["missing", "unsupported", "uncertain", "incomplete", "conflicting"])
def test_unusable_context_does_not_fabricate_deadline(mode):
    item = action()
    overrides = {}
    if mode == "missing":
        item["temporal_context_candidate"] = None
    elif mode in ("unsupported", "uncertain"):
        overrides["actions[0].temporal_context"] = {"status": mode}
    elif mode == "incomplete":
        item["temporal_context_candidate"]["year"] = None
    else:
        item["raw_due_expression"] = "15 tháng 11"
        item["temporal_context_candidate"]["month"] = 12
    result = TemporalReviewProcessor(temporal_policy="v2").process(verify_item(item, overrides))
    assert result.action_items[0].task == "Send"
    assert result.action_due_dates == (None,)
    assert result.action_due_resolutions[0].status == "unresolved"
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a2"]
    assert "temporal_unresolved" in result.action_review_reasons[0]
    if mode == "uncertain":
        assert "claim_uncertain" in result.action_review_reasons[0]


def test_relative_offset_uses_meeting_anchor():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("ngày mai"))
    assert result.action_due_dates == ("2026-10-06",)
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a2"]


def test_source_filtering_preserves_original_claim_index():
    first, second = action(), action()
    first["temporal_source_segment_ids"] = ["unknown"]
    first["source_segment_ids"].append("unknown")
    projected = make_v2([first, second])
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    source = SourceValidator().validate(replace(projected, prepared_extraction=prepared))
    assert source.action_claim_indexes == (1,)
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": checks(source)}), model_id="fake-model", finish_reason="stop", usage=None))
    evidence = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(source))
    result = TemporalReviewProcessor(temporal_policy="v2").process(evidence)
    assert result.action_due_dates == ("2026-12-15",)
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a1", "seg-a2"]


def test_legacy_processor_rejects_v2_evidence():
    from app.services.temporal_safeguards import TemporalSafeguardFailure
    with pytest.raises(TemporalSafeguardFailure):
        TemporalReviewProcessor().process(verified())


def test_range_rejects_due_date_or_missing_review_reason():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("tuần sau"))
    with pytest.raises(ValueError):
        replace(result, action_due_dates=("2026-10-12",))
    with pytest.raises(ValueError):
        replace(result, action_review_reasons=(tuple(r for r in result.action_review_reasons[0] if r != "date_range_needs_confirmation"),))


def test_corrupted_claim_identity_is_rejected():
    from app.services.temporal_safeguards import TemporalSafeguardFailure
    evidence = verified()
    object.__setattr__(evidence.source_validated.claims[0], "request_id", "other-request")
    with pytest.raises(TemporalSafeguardFailure):
        TemporalReviewProcessor(temporal_policy="v2").process(evidence)


@pytest.mark.parametrize("extra", ["speaker_unmapped", "claim_uncertain", "evidence_unverified"])
def test_forged_review_reason_is_rejected(extra):
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified("2026-12-15"))
    from app.services.validation_models import REVIEW_REASON_ORDER
    reasons = tuple(reason for reason in REVIEW_REASON_ORDER if reason in {*result.action_review_reasons[0], extra})
    with pytest.raises(ValueError):
        replace(result, action_review_reasons=(reasons,))


def test_no_deadline_does_not_retain_temporal_metadata():
    result = TemporalReviewProcessor(temporal_policy="v2").process(verified(None))
    assert result.action_items[0].raw_due_expression is None
    assert result.action_due_dates == (None,)
    assert result.action_due_resolutions == (None,)
    assert not hasattr(result.action_items[0], "temporal_source_segment_ids")
    assert "temporal_unresolved" not in result.action_review_reasons[0]


def test_unsupported_task_is_filtered_without_dropping_other_action():
    projected = make_v2([action(), action()])
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    source = SourceValidator().validate(replace(projected, prepared_extraction=prepared))
    rows = checks(source)
    next(row for row in rows if row["claim_id"] == "actions[0].task")["status"] = "unsupported"
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": rows}), model_id="fake-model", finish_reason="stop", usage=None))
    evidence = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(source))
    result = TemporalReviewProcessor(temporal_policy="v2").process(evidence)
    assert len(result.action_items) == 1
    assert result.action_due_dates == ("2026-12-15",)
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a1", "seg-a2"]


@pytest.mark.parametrize("expression", ["hôm nay", "within 0 days", "tuần này", "next week", "cuối tháng sau"])
def test_past_orientation_is_ineligible_and_never_invokes_resolver(expression):
    from app.services.temporal_resolver import TemporalResolver
    class CountingResolver(TemporalResolver):
        def __init__(self):
            self.calls = 0
        def resolve(self, value):
            self.calls += 1
            return super().resolve(value)
    resolver = CountingResolver()
    result = TemporalReviewProcessor(temporal_policy="v2", resolver=resolver).process(
        verified(expression, orientation="past")
    )
    assert resolver.calls == 0
    assert result.action_items[0].task == "Send"
    assert result.action_items[0].raw_due_expression == expression
    assert result.action_due_dates == (None,)
    assert result.action_due_resolutions[0].status == "unresolved"
    assert result.action_due_resolutions[0].source_segment_ids == ["seg-a2"]
    assert "temporal_unresolved" in result.action_review_reasons[0]
