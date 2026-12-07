from __future__ import annotations

import copy
import json

import pytest

from evaluation.expectations import (
    DEFAULT_EXPECTATIONS_PATH,
    ExpectationError,
    load_temporal_expectations,
)
from evaluation.loader import load_dataset


@pytest.fixture
def overlay() -> dict:
    return json.loads(DEFAULT_EXPECTATIONS_PATH.read_text(encoding="utf-8"))


def test_frozen_overlay_covers_all_18_gold_actions(dataset, overlay) -> None:
    loaded = load_temporal_expectations(dataset, overlay=overlay)
    assert len(loaded["expectations"]) == 18
    assert loaded["base_state_distribution"] == {
        "exact_date": 4,
        "unresolved": 14,
        "date_range": 0,
    }


def test_overlay_rejects_missing_duplicate_and_unknown_gold_identity(dataset, overlay) -> None:
    missing = copy.deepcopy(overlay)
    missing["expectations"].pop()
    with pytest.raises(ExpectationError, match="complete"):
        load_temporal_expectations(dataset, overlay=missing)

    duplicate = copy.deepcopy(overlay)
    duplicate["expectations"].append(duplicate["expectations"][0])
    with pytest.raises(ExpectationError, match="duplicate"):
        load_temporal_expectations(dataset, overlay=duplicate)

    unknown = copy.deepcopy(overlay)
    unknown["expectations"][0]["gold_id"] = "GOLD-ACT-999"
    with pytest.raises(ExpectationError, match="gold"):
        load_temporal_expectations(dataset, overlay=unknown)


def test_overlay_rejects_unverified_spans_and_inconsistent_temporal_state(dataset, overlay) -> None:
    unsupported = copy.deepcopy(overlay)
    unsupported["expectations"][0]["supported_raw_spans"][0]["text"] = "ngày không có trong transcript"
    with pytest.raises(ExpectationError, match="transcript"):
        load_temporal_expectations(dataset, overlay=unsupported)

    inconsistent = copy.deepcopy(overlay)
    inconsistent["expectations"][0]["expected"]["status"] = "exact_date"
    with pytest.raises(ExpectationError, match="inconsistent"):
        load_temporal_expectations(dataset, overlay=inconsistent)


def test_overlay_rejects_qualifier_dropping_alternative(dataset, overlay) -> None:
    changed = copy.deepcopy(overlay)
    entry = next(
        item for item in changed["expectations"]
        if item["case_id"] == "case-016" and item["gold_id"] == "GOLD-ACT-001"
    )
    entry["supported_raw_spans"].append({
        "text": "thứ Năm",
        "segment_id": "SEG-0006",
        "kind": "approved_alternative",
        "resolution": {
            "status": "exact_date",
            "due_date": "2026-12-03",
            "start_date": None,
            "end_date": None,
            "needs_review": False,
            "review_reasons": [],
        },
    })
    with pytest.raises(ExpectationError, match="qualifier"):
        load_temporal_expectations(dataset, overlay=changed)


def test_overlay_rejects_incomplete_gold_evidence_references(dataset, overlay) -> None:
    changed = copy.deepcopy(overlay)
    changed["expectations"][0]["evidence_references"] = []
    with pytest.raises(ExpectationError, match="evidence"):
        load_temporal_expectations(dataset, overlay=changed)
