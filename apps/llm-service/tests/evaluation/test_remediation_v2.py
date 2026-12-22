import copy
import json

import pytest

from evaluation.expectations import REMEDIATION_EXPECTATIONS_PATH, ExpectationError, load_temporal_expectations
from evaluation.matching import match_actions
from evaluation.runner import evaluate_offline
from evaluation.temporal_scoring import evaluate_temporal_actions


@pytest.fixture
def overlay(dataset):
    return load_temporal_expectations(dataset, overlay=json.loads(REMEDIATION_EXPECTATIONS_PATH.read_text()))


def entry(overlay, case_id):
    return next(row for row in overlay["expectations"] if row["case_id"] == case_id)


def prediction(case, raw, ids):
    return {"id": "ACT-001", "task": case.gold["action_items"][0]["task"], "source_segment_ids": ids,
            "raw_due_expression": raw, "due_date": "2026-12-15", "review_reasons": [],
            "due_date_resolution": {"status": "exact_date", "resolved_date": "2026-12-15", "start_date": None,
                                    "end_date": None, "needs_review": False, "source_segment_ids": ids}}


def test_v2_case008_direct_and_confirmation(dataset, overlay):
    case = dataset.case("case-008")
    for ids, correct in [(["SEG-0002"], 1), (["SEG-0002", "SEG-0003", "SEG-0004"], 1),
                         (["SEG-0004"], 0), (["SEG-0002", "SEG-0001"], 0), (["SEG-0002", "missing"], 0)]:
        p = prediction(case, "2026-12-15", ids)
        result = evaluate_temporal_actions([entry(overlay, case.case_id)], [p], transcript_segments=case.request.transcript.segments,
                                           matching=match_actions([p], case.gold["action_items"]))
        assert result["metrics"]["temporal_evidence_correctness"]["value"] == correct


def test_context_must_be_in_parent(dataset, overlay):
    case = dataset.case("case-008")
    p = prediction(case, "2026-12-15", ["SEG-0002", "SEG-0004"])
    p["source_segment_ids"] = ["SEG-0002"]
    result = evaluate_temporal_actions([entry(overlay, case.case_id)], [p], transcript_segments=case.request.transcript.segments,
                                       matching=match_actions([p], case.gold["action_items"]))
    assert result["metrics"]["temporal_evidence_correctness"]["value"] == 0


def test_case006_alternative_does_not_change_raw_or_resolution(dataset, overlay):
    case = dataset.case("case-006")
    p = prediction(case, "thứ Ba tuần tới", ["SEG-0004"])
    p.update(due_date=None, review_reasons=["temporal_unresolved"])
    p["due_date_resolution"].update(status="unresolved", resolved_date=None, needs_review=True)
    result = evaluate_temporal_actions([entry(overlay, case.case_id)], [p], transcript_segments=case.request.transcript.segments,
                                       matching=match_actions([p], case.gold["action_items"]))
    assert result["metrics"]["raw_exact_match_accuracy"]["value"] == 0
    assert result["metrics"]["supported_span_accuracy"]["value"] == 1
    assert result["metrics"]["temporal_status_accuracy"]["value"] == 1
    p["due_date_resolution"].update(status="exact_date", resolved_date="2026-12-01", needs_review=False)
    p["due_date"] = "2026-12-01"
    result = evaluate_temporal_actions([entry(overlay, case.case_id)], [p], transcript_segments=case.request.transcript.segments,
                                       matching=match_actions([p], case.gold["action_items"]))
    assert result["fabricated_or_unsupported_resolution_count"] == 1


@pytest.mark.parametrize("change", ["unknown", "other_task", "superseded", "absent_span", "qualifier"])
def test_v2_rejects_unapproved_changes(dataset, overlay, change):
    altered = copy.deepcopy(overlay)
    if change == "unknown": entry(altered, "case-008")["contextual_evidence"][0]["segment_id"] = "missing"
    elif change == "other_task": entry(altered, "case-005")["contextual_evidence"] = [{"segment_id": "SEG-0004", "kind": "confirmation"}]
    elif change == "superseded": entry(altered, "case-007")["contextual_evidence"] = [{"segment_id": "SEG-0001", "kind": "correction"}]
    elif change == "absent_span": entry(altered, "case-006")["supported_raw_spans"][-1]["text"] = "ngày mai"
    else: entry(altered, "case-004")["supported_raw_spans"][0]["text"] = "ngày 25 tháng 11 năm 2026"
    with pytest.raises(ExpectationError): load_temporal_expectations(dataset, overlay=altered)


def test_profiles_are_distinct_and_v2_is_post_hoc(dataset):
    v1 = evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v1")
    v2 = evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v2")
    assert v1["evaluation_provenance"]["evaluation_fingerprint"] != v2["evaluation_provenance"]["evaluation_fingerprint"]
    assert v2["evaluation_provenance"]["evaluation_kind"] == "post_hoc_remediation"


def test_v2_rejects_unbound_review(dataset):
    with pytest.raises(ValueError, match="bind to their saved response hashes"):
        evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v2", reviews={"case-001": {}})


def test_v2_alternative_canonical_span_still_supported(dataset, overlay):
    case = dataset.case("case-006")
    p = prediction(case, "vào thứ Ba tuần tới", ["SEG-0004"])
    p.update(due_date=None, review_reasons=["temporal_unresolved"])
    p["due_date_resolution"].update(status="unresolved", resolved_date=None, needs_review=True)
    result = evaluate_temporal_actions([entry(overlay, case.case_id)], [p], transcript_segments=case.request.transcript.segments,
                                       matching=match_actions([p], case.gold["action_items"]))
    assert result["metrics"]["raw_exact_match_accuracy"]["value"] == 1
    assert result["metrics"]["temporal_evidence_correctness"]["value"] == 1
