from __future__ import annotations

import copy
import json

import pytest
from evaluation.expectations import DEFAULT_EXPECTATIONS_PATH
from evaluation.matching import match_actions
from evaluation.temporal_scoring import aggregate_temporal_scores, evaluate_temporal_actions


@pytest.fixture
def overlay() -> dict:
    return json.loads(DEFAULT_EXPECTATIONS_PATH.read_text(encoding="utf-8"))


def _entry(overlay, case_id: str, gold_id: str) -> dict:
    return next(item for item in overlay["expectations"] if item["case_id"] == case_id and item["gold_id"] == gold_id)


def _prediction(case, *, raw: str, status: str, due_date: str | None, segment_id: str, action_id: str = "ACT-001", start_date=None, end_date=None, needs_review=False, review_reasons=None) -> dict:
    gold = case.gold["action_items"][0]
    return {
        "id": action_id,
        "task": gold["task"],
        "raw_due_expression": raw,
        "due_date": due_date,
        "source_segment_ids": [segment_id],
        "review_reasons": review_reasons or [],
        "due_date_resolution": {
            "status": status,
            "resolved_date": due_date,
            "start_date": start_date,
            "end_date": end_date,
            "needs_review": needs_review,
            "source_segment_ids": [segment_id],
        },
    }


def test_exact_date_prediction_is_supported_even_when_historical_gold_date_is_null(dataset, overlay) -> None:
    case = dataset.case("case-007")
    entry = _entry(overlay, case.case_id, "GOLD-ACT-001")
    assert case.gold["action_items"][0]["due_date"] is None
    prediction = _prediction(case, raw="thứ Hai tuần sau", status="exact_date", due_date="2026-11-23", segment_id="SEG-0003")
    score = evaluate_temporal_actions(
        [entry], [prediction], transcript_segments=case.request.transcript.segments,
        matching=match_actions([prediction], case.gold["action_items"]),
    )
    assert score["metrics"]["exact_date_accuracy"]["value"] == 1
    assert score["metrics"]["supported_span_accuracy"]["value"] == 1
    assert score["fabricated_or_unsupported_resolution_count"] == 0


def test_approved_alternative_is_temporally_correct_but_not_historical_raw_exact(dataset, overlay) -> None:
    case = dataset.case("case-011")
    historical_gold = case.gold["action_items"][2]
    entry = _entry(overlay, case.case_id, historical_gold["gold_id"])
    prediction = {
        "id": "ACT-003", "task": historical_gold["task"], "raw_due_expression": "thứ Tư tuần sau",
        "due_date": "2026-12-02", "source_segment_ids": ["SEG-0004"], "review_reasons": [],
        "due_date_resolution": {"status": "exact_date", "resolved_date": "2026-12-02", "start_date": None, "end_date": None, "needs_review": False, "source_segment_ids": ["SEG-0004"]},
    }
    score = evaluate_temporal_actions([entry], [prediction], transcript_segments=case.request.transcript.segments, matching=match_actions([prediction], [historical_gold]))
    assert score["metrics"]["raw_exact_match_accuracy"]["value"] == 0
    assert score["metrics"]["supported_span_accuracy"]["value"] == 1
    assert score["metrics"]["exact_date_accuracy"]["value"] == 1


def test_missing_expected_deadline_stays_in_accuracy_denominator(dataset, overlay) -> None:
    case = dataset.case("case-002")
    entry = _entry(overlay, case.case_id, "GOLD-ACT-001")
    score = evaluate_temporal_actions([entry], [], transcript_segments=case.request.transcript.segments, matching=match_actions([], case.gold["action_items"]))
    assert score["metrics"]["exact_date_accuracy"]["denominator"] == 1
    assert score["metrics"]["exact_date_accuracy"]["value"] == 0
    assert score["missing_deadline_count"] == 1


def test_synthetic_range_scores_both_endpoints(dataset, overlay) -> None:
    case = dataset.case("case-001")
    original = case.gold["action_items"][0]
    entry = copy.deepcopy(_entry(overlay, case.case_id, original["gold_id"]))
    for value in (entry["expected"], entry["supported_raw_spans"][0]["resolution"]):
        value.update(status="date_range", due_date=None, start_date="2026-11-20", end_date="2026-11-22", needs_review=True, review_reasons=["date_range_needs_confirmation"])
    prediction = {
        "id": "ACT-001", "task": original["task"], "raw_due_expression": original["raw_due_expression"],
        "due_date": None, "source_segment_ids": ["SEG-0002"], "review_reasons": ["date_range_needs_confirmation"],
        "due_date_resolution": {"status": "date_range", "resolved_date": None, "start_date": "2026-11-20", "end_date": "2026-11-22", "needs_review": True, "source_segment_ids": ["SEG-0002"]},
    }
    score = evaluate_temporal_actions([entry], [prediction], transcript_segments=case.request.transcript.segments, matching=match_actions([prediction], [original]))
    assert score["metrics"]["range_endpoint_accuracy"]["value"] == 1
    assert score["metrics"]["range_endpoint_accuracy"]["denominator"] == 1
    assert score["metrics"]["exact_date_accuracy"]["denominator"] == 0


def test_unmatched_unsupported_deadline_is_counted_and_empty_metrics_are_na(dataset) -> None:
    case = dataset.case("case-001")
    extra = {"id": "ACT-999", "task": "Việc mới", "raw_due_expression": "ngày không có trong transcript", "due_date": "2026-11-20", "source_segment_ids": ["SEG-0002"], "due_date_resolution": {"status": "exact_date", "resolved_date": "2026-11-20", "start_date": None, "end_date": None, "needs_review": False, "source_segment_ids": ["SEG-0002"]}}
    result = evaluate_temporal_actions([], [extra], transcript_segments=case.request.transcript.segments, matching=match_actions([extra], []))
    assert result["unmatched_predicted_deadline_count"] == 1
    assert result["fabricated_or_unsupported_resolution_count"] == 1
    assert result["metrics"]["exact_date_accuracy"]["value"] is None
    assert aggregate_temporal_scores([])["metrics"]["range_endpoint_accuracy"]["status"] == "not_applicable"


def test_temporal_review_ignores_owner_reasons_but_requires_temporal_reason(dataset, overlay) -> None:
    case = dataset.case("case-004")
    entry = _entry(overlay, case.case_id, case.gold["action_items"][0]["gold_id"])
    span = entry["supported_raw_spans"][0]
    prediction = _prediction(case, raw=span["text"], status="unresolved", due_date=None,
                             segment_id=span["segment_id"], needs_review=True,
                             review_reasons=["owner_unconfirmed", "speaker_unmapped", "temporal_unresolved"])
    matching = match_actions([prediction], [case.gold["action_items"][0]])
    score = evaluate_temporal_actions([entry], [prediction], transcript_segments=case.request.transcript.segments, matching=matching)
    assert score["metrics"]["review_reasons_correctness"]["value"] == 1
    prediction["review_reasons"].remove("temporal_unresolved")
    score = evaluate_temporal_actions([entry], [prediction], transcript_segments=case.request.transcript.segments, matching=matching)
    assert score["metrics"]["review_reasons_correctness"]["value"] == 0


def test_unmatched_date_in_source_requires_semantic_review(dataset) -> None:
    case = dataset.case("case-008")
    extra = _prediction(case, raw="vào 2026-12-15", status="exact_date", due_date="2026-12-15", segment_id="SEG-0002")
    extra["task"] = "Việc khác"
    score = evaluate_temporal_actions([], [extra], transcript_segments=case.request.transcript.segments, matching=match_actions([extra], []))
    assert score["pending_semantic_resolution_count"] == 1
    assert score["fabricated_or_unsupported_resolution_count"] == 0


def test_exact_date_can_have_owner_review(dataset, overlay) -> None:
    case = dataset.case("case-007")
    entry = _entry(overlay, case.case_id, "GOLD-ACT-001")
    prediction = _prediction(case, raw="thứ Hai tuần sau", status="exact_date", due_date="2026-11-23", segment_id="SEG-0003", review_reasons=["owner_unconfirmed"])
    score = evaluate_temporal_actions([entry], [prediction], transcript_segments=case.request.transcript.segments, matching=match_actions([prediction], case.gold["action_items"]))
    assert score["metrics"]["review_reasons_correctness"]["value"] == 1
    assert score["metrics"]["needs_review_correctness"]["value"] == 1


def test_unmatched_range_with_incomplete_evidence_is_pending(dataset) -> None:
    case = dataset.case("case-008")
    extra = _prediction(case, raw="vào 2026-12-15", status="date_range", due_date=None,
                        segment_id="SEG-0002", start_date="2026-12-15", end_date="2026-12-20", needs_review=True)
    extra["task"] = "Việc khác"
    score = evaluate_temporal_actions([], [extra], transcript_segments=case.request.transcript.segments, matching=match_actions([extra], []))
    assert score["pending_semantic_resolution_count"] == 1
