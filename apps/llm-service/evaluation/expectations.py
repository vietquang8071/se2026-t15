"""Validation for the frozen, evaluation-only temporal expectation overlay."""

from __future__ import annotations

import json
import copy
import hashlib
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from evaluation.loader import DatasetLoadResult
from evaluation.provenance import canonical_sha256, dataset_content_sha256

DEFAULT_EXPECTATIONS_PATH = Path(__file__).resolve().parent / "expectations" / "llm-04-temporal-v1.json"
REMEDIATION_EXPECTATIONS_PATH = Path(__file__).resolve().parent / "expectations" / "llm-04-temporal-v2.json"
FROZEN_V1_SHA256 = "d94b10654107aa46fdb7d29487aeb5f90f1be8bcec66a87d209fa81702b8b3f1"
_STATE_FIELDS = {"status", "due_date", "start_date", "end_date", "needs_review", "review_reasons"}
_EXPECTED_FIELDS = _STATE_FIELDS | {"raw_due_expression"}
_PROTECTED = re.compile(r"(?<!\w)(trước|khoảng|nếu|khi|không|chưa|đừng|sau khi)(?!\w)", re.IGNORECASE)


class ExpectationError(ValueError):
    """The frozen overlay does not match the dataset or temporal contract."""


def read_frozen_v1() -> bytes:
    try:
        data = DEFAULT_EXPECTATIONS_PATH.read_bytes()
    except OSError as error:
        raise ExpectationError("Frozen temporal expectation baseline is unavailable.") from error
    if hashlib.sha256(data).hexdigest() != FROZEN_V1_SHA256:
        raise ExpectationError("Frozen temporal expectation overlay digest mismatch.")
    return data


def _validate_state(value: Any, *, where: str, include_raw: bool = False) -> None:
    if not isinstance(value, dict) or set(value) != (_EXPECTED_FIELDS if include_raw else _STATE_FIELDS):
        raise ExpectationError(f"{where} has an invalid temporal expectation shape.")
    status = value.get("status")
    if status not in {"exact_date", "date_range", "unresolved"}:
        raise ExpectationError(f"{where} has an invalid temporal status.")
    for field in ("due_date", "start_date", "end_date"):
        current = value[field]
        if current is not None:
            try:
                if not isinstance(current, str) or date.fromisoformat(current).isoformat() != current:
                    raise ValueError
            except ValueError as error:
                raise ExpectationError(f"{where}.{field} must be an ISO YYYY-MM-DD date or null.") from error
    if not isinstance(value.get("needs_review"), bool) or not isinstance(value.get("review_reasons"), list) or any(not isinstance(reason, str) or not reason for reason in value["review_reasons"]):
        raise ExpectationError(f"{where} has invalid review expectations.")
    if status == "exact_date":
        valid = value["due_date"] is not None and value["start_date"] is None and value["end_date"] is None and not value["needs_review"] and not value["review_reasons"]
    elif status == "date_range":
        valid = value["due_date"] is None and value["start_date"] is not None and value["end_date"] is not None and value["start_date"] <= value["end_date"] and value["needs_review"] and "date_range_needs_confirmation" in value["review_reasons"]
    else:
        valid = all(value[field] is None for field in ("due_date", "start_date", "end_date")) and value["needs_review"] and "temporal_unresolved" in value["review_reasons"]
    if not valid:
        raise ExpectationError(f"{where} has inconsistent temporal state fields.")


def load_temporal_expectations(
    dataset: DatasetLoadResult,
    *,
    overlay: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if overlay is None:
        try:
            overlay = json.loads(DEFAULT_EXPECTATIONS_PATH.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ExpectationError("Could not read the frozen temporal expectation overlay.") from error
    if not isinstance(overlay, dict) or overlay.get("schema_version") != "llm-04-temporal-expectations-v1":
        raise ExpectationError("Temporal expectation overlay schema version is invalid.")
    if set(overlay) != {"schema_version", "expectation_version", "frozen_at", "dataset", "source_policy", "base_state_distribution", "expectations"}:
        raise ExpectationError("Temporal expectation overlay has missing or unknown top-level fields.")
    if overlay.get("expectation_version") == "llm-04-temporal-v2":
        try:
            original = json.loads(read_frozen_v1().decode("utf-8"))
            load_temporal_expectations(dataset, overlay=original)
            approved = copy.deepcopy(original)
            approved["expectation_version"] = "llm-04-temporal-v2"
            for entry in approved["expectations"]:
                if (entry["case_id"], entry["gold_id"]) == ("case-006", "GOLD-ACT-001"):
                    span = copy.deepcopy(entry["supported_raw_spans"][0])
                    span.update(text="thứ Ba tuần tới", kind="approved_alternative")
                    entry["supported_raw_spans"].append(span)
                if (entry["case_id"], entry["gold_id"]) == ("case-008", "GOLD-ACT-001"):
                    entry["contextual_evidence"] = [{"segment_id": "SEG-0004", "kind": "confirmation"}]
            case = dataset.case("case-006")
            if case is None or not any("thứ Ba tuần tới" in segment.text for segment in case.request.transcript.segments if segment.id == "SEG-0004"):
                raise ValueError("Alternative span is absent.")
            case = dataset.case("case-008")
            if case is None or not any(segment.id == "SEG-0004" and "xác nhận cả hạn" in segment.text for segment in case.request.transcript.segments):
                raise ValueError("Confirmation evidence is absent.")
            if overlay != approved:
                raise ValueError("Unapproved v2 expectation change.")
            return overlay
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ExpectationError("Invalid remediation v2 overlay or dataset binding.") from error
    if overlay.get("expectation_version") != "llm-04-temporal-v1" or overlay.get("source_policy") != "docs/llm/spec/temporal-resolution-v1.md":
        raise ExpectationError("Temporal expectation overlay identity is invalid.")
    try:
        if date.fromisoformat(overlay["frozen_at"]).isoformat() != overlay["frozen_at"]:
            raise ValueError
    except (TypeError, ValueError) as error:
        raise ExpectationError("Temporal expectation overlay freeze date must use ISO YYYY-MM-DD.") from error
    if overlay.get("dataset") != {
        "dataset_id": dataset.manifest.get("dataset_id"),
        "dataset_version": dataset.manifest.get("dataset_version"),
        "content_sha256": dataset_content_sha256(dataset.root),
    }:
        raise ExpectationError("Temporal expectation overlay is bound to a different dataset revision.")

    cases = {case.case_id: case for case in dataset.cases}
    gold_by_identity = {
        (case.case_id, action["gold_id"]): (case, action)
        for case in dataset.cases
        for action in case.gold["action_items"]
    }
    entries = overlay.get("expectations")
    if not isinstance(entries, list):
        raise ExpectationError("Temporal expectation list is missing.")
    found: dict[tuple[str, str], dict[str, Any]] = {}
    segments_by_case = {
        case_id: {segment.id: segment for segment in case.request.transcript.segments}
        for case_id, case in cases.items()
    }
    distribution = {"exact_date": 0, "unresolved": 0, "date_range": 0}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ExpectationError("Each temporal expectation must be an object.")
        if set(entry) != {"case_id", "gold_id", "expected", "supported_raw_spans", "evidence_references", "rule_refs"}:
            raise ExpectationError("Temporal v1 expectation entry has missing or unknown fields.")
        identity = (entry.get("case_id"), entry.get("gold_id"))
        if identity in found:
            raise ExpectationError(f"duplicate temporal expectation identity {identity!r}.")
        if identity not in gold_by_identity:
            raise ExpectationError(f"Temporal expectation references an unknown gold action {identity!r}.")
        case, gold = gold_by_identity[identity]
        expected = entry.get("expected")
        _validate_state(expected, where=f"{identity[0]}/{identity[1]}.expected", include_raw=True)
        if expected.get("raw_due_expression") != gold.get("raw_due_expression"):
            raise ExpectationError(f"Base raw expectation differs from historical gold for {identity!r}.")
        distribution[expected["status"]] += 1

        evidence_ids = gold.get("deadline_evidence_segment_ids") or []
        evidence = entry.get("evidence_references")
        if not isinstance(evidence, list) or not evidence:
            raise ExpectationError(f"Temporal evidence references are missing for {identity!r}.")
        evidence_ref_ids = [ref.get("segment_id") for ref in evidence if isinstance(ref, dict) and set(ref) == {"segment_id"}]
        if len(evidence_ref_ids) != len(evidence) or len(evidence_ref_ids) != len(set(evidence_ref_ids)) or set(evidence_ref_ids) != set(evidence_ids):
            raise ExpectationError(f"Temporal evidence references do not exactly match gold evidence for {identity!r}.")
        segments = segments_by_case[case.case_id]
        if any(segment_id not in segments for segment_id in evidence_ref_ids):
            raise ExpectationError(f"Temporal evidence references unknown transcript segments for {identity!r}.")

        spans = entry.get("supported_raw_spans")
        if not isinstance(spans, list) or not spans:
            raise ExpectationError(f"Supported raw spans are missing for {identity!r}.")
        seen_spans: set[tuple[str, str]] = set()
        gold_raw_supported = False
        for span in spans:
            if not isinstance(span, dict) or set(span) != {"text", "segment_id", "kind", "resolution"}:
                raise ExpectationError(f"Supported span shape is invalid for {identity!r}.")
            text, segment_id, kind = span["text"], span["segment_id"], span["kind"]
            if not isinstance(text, str) or not text.strip() or kind not in {"gold_raw", "approved_alternative"}:
                raise ExpectationError(f"Supported span values are invalid for {identity!r}.")
            if (text, segment_id) in seen_spans:
                raise ExpectationError(f"Duplicate supported span for {identity!r}.")
            seen_spans.add((text, segment_id))
            segment = segments.get(segment_id)
            if segment is None or text not in segment.text or segment_id not in evidence_ref_ids:
                raise ExpectationError(f"Supported span is absent from cited transcript evidence for {identity!r}.")
            if kind == "gold_raw" and text == gold.get("raw_due_expression"):
                gold_raw_supported = True
            if kind == "approved_alternative":
                base = unicodedata.normalize("NFC", gold.get("raw_due_expression") or "").casefold()
                alternative = unicodedata.normalize("NFC", text).casefold()
                if any(token.casefold() not in alternative for token in _PROTECTED.findall(base)):
                    raise ExpectationError(f"Approved alternative drops a temporal qualifier for {identity!r}.")
            _validate_state(span["resolution"], where=f"{identity[0]}/{identity[1]}.supported_raw_spans")
        if expected["raw_due_expression"] is not None and not gold_raw_supported:
            raise ExpectationError(f"Gold raw span is missing for {identity!r}.")
        refs = entry.get("rule_refs")
        if not isinstance(refs, list) or not refs or len(refs) != len(set(refs)) or any(not isinstance(ref, str) or not re.fullmatch(r"R(?:0[1-9]|1[0-8])", ref) for ref in refs):
            raise ExpectationError(f"Temporal rule references are invalid for {identity!r}.")
        found[identity] = entry

    if set(found) != set(gold_by_identity):
        raise ExpectationError("Temporal expectation overlay is not complete for all gold actions.")
    if overlay.get("base_state_distribution") != distribution or distribution != {"exact_date": 4, "unresolved": 14, "date_range": 0}:
        raise ExpectationError("Temporal expectation base state distribution is inconsistent.")
    try:
        baseline = json.loads(read_frozen_v1())
        if canonical_sha256(overlay) != canonical_sha256(baseline):
            raise ExpectationError("Temporal v1 expectations differ from the frozen baseline.")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ExpectationError("Frozen temporal expectation baseline is invalid.") from error
    return overlay
