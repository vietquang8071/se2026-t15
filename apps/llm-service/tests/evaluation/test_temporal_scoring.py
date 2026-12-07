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


def test_matching_pending_partial_manual_resolution_and_aggregation(dataset, overlay):
    case = dataset.case('case-002')
    gold = case.gold['action_items']
    entries = [_entry(overlay, case.case_id, item['gold_id']) for item in gold]
    first = _prediction(case, raw='ngày 20 tháng 11 năm 2026', status='exact_date', due_date='2026-11-20', segment_id='SEG-0002')
    second = _prediction(case, raw='ngày 23 tháng 11 năm 2026', status='exact_date', due_date='2026-11-23', segment_id='SEG-0003', action_id='ACT-002')
    second['task'] = 'Chuẩn bị bộ kiểm thử tích hợp đăng nhập'
    matching = match_actions([first, second], gold)
    assert matching.status == 'needs_manual_review'
    score = evaluate_temporal_actions(entries, [first, second], transcript_segments=case.request.transcript.segments, matching=matching)
    metric = score['metrics']['exact_date_accuracy']
    assert metric == {'correct': 1, 'denominator': 1, 'value': None, 'status': 'pending_review', 'provisional_value': 1.0}
    assert score['missing_deadline_count'] == 0
    assert score['unmatched_predicted_deadline_count'] == 0
    assert score['pending_gold_action_count'] == score['pending_prediction_count'] == 1
    assert score['actions'][1]['status'] == 'pending_matching'
    aggregate = aggregate_temporal_scores([score, score])
    assert aggregate['metrics']['exact_date_accuracy']['status'] == 'pending_review'
    assert aggregate['metrics']['exact_date_accuracy']['value'] is None
    assert aggregate['pending_gold_action_count'] == 2
    decision = {'prediction_id': 'ACT-002', 'gold_id': gold[1]['gold_id'], 'decision': 'match', 'reviewer': 'Quang'}
    matched = match_actions([first, second], gold, decisions=[decision])
    resolved = evaluate_temporal_actions(entries, [first, second], transcript_segments=case.request.transcript.segments, matching=matched)
    assert resolved['metrics']['exact_date_accuracy']['value'] == 1
    assert resolved['metrics']['exact_date_accuracy']['denominator'] == 2
    assert resolved['matching_status'] == 'complete'
    mixed = aggregate_temporal_scores([score, resolved])
    assert mixed['metrics']['exact_date_accuracy']['status'] == 'pending_review'
    assert mixed['metrics']['exact_date_accuracy']['value'] is None
    assert mixed['metrics']['exact_date_accuracy']['provisional_value'] == 1
    decision['decision'] = 'not_match'
    rejected = match_actions([first, second], gold, decisions=[decision])
    confirmed = evaluate_temporal_actions(entries, [first, second], transcript_segments=case.request.transcript.segments, matching=rejected)
    assert confirmed['missing_deadline_count'] == 1
    assert confirmed['unmatched_predicted_deadline_count'] == 1
    assert confirmed['metrics']['exact_date_accuracy']['value'] == 0.5


def test_ambiguous_prediction_still_checks_structural_safety(dataset, overlay):
    case = dataset.case('case-002'); gold = case.gold['action_items'][:1]
    p = _prediction(case, raw='ngày không có trong transcript', status='exact_date', due_date='2099-01-01', segment_id='SEG-0002')
    p['task'] = 'Giao diện cho người dùng đăng nhập'
    matching = match_actions([p], gold)
    assert matching.status == 'needs_manual_review'
    score = evaluate_temporal_actions([_entry(overlay, case.case_id, gold[0]['gold_id'])], [p], transcript_segments=case.request.transcript.segments, matching=matching)
    assert score['fabricated_or_unsupported_resolution_count'] == 1
    assert score['missing_deadline_count'] == 0
    assert score['unmatched_predicted_deadline_count'] == 0
    assert score['metrics']['exact_date_accuracy']['status'] == 'pending_review'


def test_matching_pending_is_visible_in_markdown(dataset, overlay):
    from evaluation.reporting import render_markdown
    case=dataset.case('case-002'); gold=case.gold['action_items'][:1]
    p=_prediction(case, raw='ngày 20 tháng 11 năm 2026',status='exact_date',due_date='2026-11-20',segment_id='SEG-0002')
    p['task']='Một cách nói khác cho giao diện đăng nhập'
    score=evaluate_temporal_actions([_entry(overlay,case.case_id,gold[0]['gold_id'])],[p],transcript_segments=case.request.transcript.segments,matching=match_actions([p],gold))
    report={'evaluation_profile':'llm-04-temporal-v2','metrics':{'temporal':aggregate_temporal_scores([score])}}
    markdown=render_markdown(report)
    assert 'Matching: `pending_review`' in markdown
    assert 'exact_date_accuracy | 0 | 0 | N/A | pending_review | N/A' in markdown


@pytest.mark.parametrize(
    ("expected_status", "predicted_status", "expected_correct"),
    [
        ("exact_date", "unresolved", 0),
        ("date_range", "unresolved", 0),
        ("unresolved", "unresolved", 1),
        ("unresolved", "exact_date", 0),
    ],
)
def test_unresolved_null_correctness_requires_expected_unresolved(
    dataset, overlay, expected_status, predicted_status, expected_correct
):
    case = dataset.case("case-001")
    gold = case.gold["action_items"][0]
    entry = copy.deepcopy(_entry(overlay, case.case_id, gold["gold_id"]))

    def dates(status):
        return {
            "status": status,
            "due_date": "2026-11-20" if status == "exact_date" else None,
            "start_date": "2026-11-20" if status == "date_range" else None,
            "end_date": "2026-11-22" if status == "date_range" else None,
            "needs_review": status != "exact_date",
            "review_reasons": ["temporal_unresolved"] if status == "unresolved" else (["date_range_needs_confirmation"] if status == "date_range" else []),
        }

    expected = dates(expected_status)
    entry["expected"].update(expected)
    for span in entry["supported_raw_spans"]:
        span["resolution"].update(expected)
    prediction_values = dates(predicted_status)
    prediction = _prediction(
        case,
        raw=gold["raw_due_expression"],
        status=predicted_status,
        due_date=prediction_values["due_date"],
        segment_id=entry["supported_raw_spans"][0]["segment_id"],
        start_date=prediction_values["start_date"],
        end_date=prediction_values["end_date"],
        needs_review=prediction_values["needs_review"],
        review_reasons=prediction_values["review_reasons"],
    )
    matching = match_actions([prediction], [gold])

    score = evaluate_temporal_actions(
        [entry], [prediction], transcript_segments=case.request.transcript.segments, matching=matching
    )

    unresolved = score["metrics"]["unresolved_null_correctness"]
    assert unresolved["denominator"] == 1
    assert unresolved["correct"] == expected_correct
    assert unresolved["value"] == expected_correct
    assert score["metrics"]["temporal_status_accuracy"]["correct"] == int(expected_status == predicted_status)
    if "exact_date" in {expected_status, predicted_status}:
        exact_date = score["metrics"]["exact_date_accuracy"]
        assert exact_date["denominator"] == 1
        assert exact_date["correct"] == int(expected_status == predicted_status == "exact_date")
    if "date_range" in {expected_status, predicted_status}:
        endpoints = score["metrics"]["range_endpoint_accuracy"]
        assert endpoints["denominator"] == 1
        assert endpoints["correct"] == int(expected_status == predicted_status == "date_range")
