"""Temporal scoring layered beside the historical-compatible action scorer."""

from __future__ import annotations

from typing import Any, Iterable

from evaluation.matching import MatchResult, match_actions
from evaluation.validation import normalize_raw_expression


def _value(item: Any, key: str, default: Any = None) -> Any:
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def _ratio(correct: int, denominator: int, *, pending: bool = False) -> dict[str, Any]:
    value = correct / denominator if denominator else None
    if pending:
        return {"correct": correct, "denominator": denominator, "value": None, "status": "pending_review", "provisional_value": value}
    return {"correct": correct, "denominator": denominator, "value": value, "status": "scored" if denominator else "not_applicable"}


def _resolution(item: Any) -> Any:
    return _value(item, "due_date_resolution")


def _status(item: Any) -> str | None:
    return _value(_resolution(item), "status")


def _dates(item: Any) -> tuple[Any, Any, Any]:
    resolution = _resolution(item)
    values = (_value(item, "due_date"), _value(resolution, "start_date"), _value(resolution, "end_date"))
    return tuple(value.isoformat() if hasattr(value, "isoformat") else value for value in values)  # type: ignore[return-value]


def _span_for_prediction(entry: dict[str, Any], prediction: Any, segments: dict[str, Any]) -> dict[str, Any] | None:
    raw = _value(prediction, "raw_due_expression")
    source_ids = set(_value(prediction, "source_segment_ids", []) or [])
    normalized = normalize_raw_expression(raw)
    if normalized is None:
        return None
    return next((span for span in entry["supported_raw_spans"] if normalize_raw_expression(span["text"]) == normalized and span["segment_id"] in source_ids and span["text"] in segments[span["segment_id"]].text), None)


def _source_is_structurally_supported(prediction: Any, segments: dict[str, Any]) -> bool:
    raw = _value(prediction, "raw_due_expression")
    resolution = _resolution(prediction)
    if raw is None:
        return resolution is None and _value(prediction, "due_date") is None
    source_ids = set(_value(prediction, "source_segment_ids", []) or [])
    temporal_ids = set(_value(resolution, "source_segment_ids", []) or [])
    return bool(source_ids and temporal_ids and temporal_ids.issubset(source_ids) and all(segment_id in segments for segment_id in temporal_ids) and any(raw in segments[segment_id].text for segment_id in temporal_ids))


def evaluate_temporal_actions(
    expectations: list[dict[str, Any]],
    predictions: Iterable[Any],
    *,
    transcript_segments: Iterable[Any],
    matching: MatchResult | None = None,
) -> dict[str, Any]:
    predicted = list(predictions)
    segment_map = {segment.id: segment for segment in transcript_segments}
    gold = expectations
    if matching is None:
        matching = match_actions(predicted, gold)
    pred_by_id = {_value(item, "id"): item for item in predicted}
    expectation_by_id = {entry["gold_id"]: entry for entry in gold}
    prediction_to_expectation = {pred_id: expectation_by_id[gold_id] for pred_id, gold_id in matching.pairs if gold_id in expectation_by_id and pred_id in pred_by_id}
    by_expectation = {entry["gold_id"]: pred_by_id.get(next((pred_id for pred_id, matched_gold in matching.pairs if matched_gold == entry["gold_id"]), "")) for entry in gold}

    metrics = {name: [0, 0] for name in ("raw_exact_match_accuracy", "supported_span_accuracy", "exact_date_accuracy", "temporal_status_accuracy", "range_endpoint_accuracy", "unresolved_null_correctness", "needs_review_correctness", "review_reasons_correctness", "temporal_evidence_correctness")}
    per_action: list[dict[str, Any]] = []
    missing_deadline_count = fabricated_or_unsupported = unmatched_temporal_claim_count = pending_semantic = 0
    matching_pending = matching.status != "complete"
    ambiguous_gold = set(matching.ambiguous_gold_ids)
    ambiguous_predictions = set(matching.ambiguous_prediction_ids)
    for entry in gold:
        if entry["gold_id"] in ambiguous_gold:
            per_action.append({"gold_id": entry["gold_id"], "prediction_id": None, "status": "pending_matching", "supported_span": None, "checks": {}})
            continue
        expected = entry["expected"]
        prediction = by_expectation[entry["gold_id"]]
        span = _span_for_prediction(entry, prediction, segment_map) if prediction is not None else None
        state = span["resolution"] if span is not None else expected
        raw = _value(prediction, "raw_due_expression") if prediction is not None else None
        resolution = _resolution(prediction) if prediction is not None else None
        predicted_status = _value(resolution, "status")
        due_date, start_date, end_date = _dates(prediction) if prediction is not None else (None, None, None)
        raw_correct = normalize_raw_expression(raw) == normalize_raw_expression(expected["raw_due_expression"])
        supported_correct = span is not None
        status_correct = predicted_status == state["status"]
        date_applicable = state["status"] == "exact_date" or due_date is not None
        date_correct = due_date == state["due_date"]
        range_applicable = state["status"] == "date_range" or predicted_status == "date_range"
        range_correct = start_date == state["start_date"] and end_date == state["end_date"]
        unresolved_applicable = state["status"] == "unresolved" or predicted_status == "unresolved"
        unresolved_correct = state["status"] == "unresolved" and predicted_status == "unresolved" and due_date is None and start_date is None and end_date is None
        needs_review_correct = _value(resolution, "needs_review") == state["needs_review"]
        temporal_reasons = {"temporal_unresolved", "date_range_needs_confirmation"}
        review_reasons_correct = set(_value(prediction, "review_reasons", []) if prediction is not None else []) & temporal_reasons == set(state["review_reasons"])
        evidence_ids = {ref["segment_id"] for ref in entry["evidence_references"]}
        evidence_ids.update(ref["segment_id"] for ref in entry.get("contextual_evidence", []))
        temporal_ids = set(_value(resolution, "source_segment_ids", []) or [])
        allowed_ids = {candidate["segment_id"] for candidate in entry["supported_raw_spans"] if span is not None and candidate["text"] == span["text"]}
        temporal_evidence_correct = bool(span is not None and temporal_ids and temporal_ids.issubset(set(_value(prediction, "source_segment_ids", []) or [])) and temporal_ids.issubset(evidence_ids) and temporal_ids & allowed_ids)
        checks = {
            "raw_exact_match_accuracy": raw_correct,
            "supported_span_accuracy": supported_correct,
            "temporal_status_accuracy": status_correct,
            "needs_review_correctness": needs_review_correct,
            "review_reasons_correctness": review_reasons_correct,
            "temporal_evidence_correctness": temporal_evidence_correct,
        }
        for name, is_correct in checks.items():
            metrics[name][0] += int(is_correct)
            metrics[name][1] += 1
        if date_applicable:
            metrics["exact_date_accuracy"][0] += int(date_correct)
            metrics["exact_date_accuracy"][1] += 1
        if range_applicable:
            metrics["range_endpoint_accuracy"][0] += int(range_correct)
            metrics["range_endpoint_accuracy"][1] += 1
        if unresolved_applicable:
            metrics["unresolved_null_correctness"][0] += int(unresolved_correct)
            metrics["unresolved_null_correctness"][1] += 1
        if expected["raw_due_expression"] is not None and (prediction is None or raw is None or resolution is None):
            missing_deadline_count += 1
        has_derived_resolution = due_date is not None or predicted_status in {"exact_date", "date_range"}
        policy_supported = span is not None and predicted_status == state["status"] and (
            (state["status"] == "exact_date" and due_date == state["due_date"])
            or (state["status"] == "date_range" and start_date == state["start_date"] and end_date == state["end_date"])
            or state["status"] == "unresolved"
        )
        if prediction is not None and has_derived_resolution and (
            not temporal_evidence_correct or not _source_is_structurally_supported(prediction, segment_map) or not policy_supported
        ):
            fabricated_or_unsupported += 1
        per_action.append({"gold_id": entry["gold_id"], "prediction_id": _value(prediction, "id") if prediction is not None else None, "status": "matched" if prediction is not None else "missing", "supported_span": None if span is None else {"text": span["text"], "segment_id": span["segment_id"], "kind": span["kind"]}, "checks": {**checks, "exact_date_accuracy": date_correct if date_applicable else None, "range_endpoint_accuracy": range_correct if range_applicable else None, "unresolved_null_correctness": unresolved_correct if unresolved_applicable else None}})

    matched_prediction_ids = set(prediction_to_expectation)
    for prediction in predicted:
        prediction_id = _value(prediction, "id")
        if prediction_id in matched_prediction_ids and prediction_id not in ambiguous_predictions:
            continue
        raw = _value(prediction, "raw_due_expression")
        due_date = _value(prediction, "due_date")
        status = _status(prediction)
        if raw is not None or due_date is not None or status in {"exact_date", "date_range"}:
            if prediction_id in matching.unmatched_prediction_ids:
                unmatched_temporal_claim_count += 1
            if not _source_is_structurally_supported(prediction, segment_map):
                fabricated_or_unsupported += 1
            elif prediction_id in matching.unmatched_prediction_ids and (due_date is not None or status == "date_range"):
                pending_semantic += 1
    return {
        "metrics": {name: _ratio(correct, denominator, pending=matching_pending) for name, (correct, denominator) in metrics.items()},
        "matching_status": "pending_review" if matching_pending else "complete",
        "pending_gold_action_count": len(ambiguous_gold),
        "pending_prediction_count": len(ambiguous_predictions),
        "fabricated_or_unsupported_resolution_count": fabricated_or_unsupported,
        "missing_deadline_count": missing_deadline_count,
        "unmatched_predicted_deadline_count": unmatched_temporal_claim_count,
        "pending_semantic_resolution_count": pending_semantic,
        "actions": per_action,
    }


def aggregate_temporal_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    metric_names = set(scores[0]["metrics"]) if scores else {"raw_exact_match_accuracy", "supported_span_accuracy", "exact_date_accuracy", "temporal_status_accuracy", "range_endpoint_accuracy", "unresolved_null_correctness", "needs_review_correctness", "review_reasons_correctness", "temporal_evidence_correctness"}
    aggregate = {}
    for name in sorted(metric_names):
        correct = sum(score["metrics"][name]["correct"] for score in scores)
        denominator = sum(score["metrics"][name]["denominator"] for score in scores)
        aggregate[name] = _ratio(correct, denominator, pending=any(score["metrics"][name]["status"] == "pending_review" for score in scores))
    return {
        "metrics": aggregate,
        "matching_status": "pending_review" if any(score.get("matching_status") == "pending_review" for score in scores) else "complete",
        "pending_gold_action_count": sum(score.get("pending_gold_action_count", 0) for score in scores),
        "pending_prediction_count": sum(score.get("pending_prediction_count", 0) for score in scores),
        "fabricated_or_unsupported_resolution_count": sum(score["fabricated_or_unsupported_resolution_count"] for score in scores),
        "missing_deadline_count": sum(score["missing_deadline_count"] for score in scores),
        "unmatched_predicted_deadline_count": sum(score["unmatched_predicted_deadline_count"] for score in scores),
        "pending_semantic_resolution_count": sum(score.get("pending_semantic_resolution_count", 0) for score in scores),
    }
