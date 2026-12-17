import asyncio
import json
from copy import deepcopy

import pytest

from evaluation.four_module_runner import execute, jobs, load_records
from evaluation.four_module_scoring import matches, report, templates


@pytest.fixture(params=["EASY-01-grouped", "MEDIUM-03-grouped-en"])
def scripted(request):
    key = request.param
    item = jobs()[key]
    source = item[0].transcript.segments[0].id
    results = [
        {"action_items": []},
        {
            "meeting_summary": {
                "overview": "Scripted draft", "key_topics": [],
                "source_segment_ids": [source], "review_hints": [],
            },
            "decision_log": [], "open_issues": [],
        },
    ]
    selected = {key: item}
    records = asyncio.run(execute(selected, {
        key: [{"content": json.dumps(result), "model_id": "fixture", "finish_reason": "stop"}
              for result in results],
    }))
    return key, selected, records


def test_v4_scripted_draft_and_pending_review(scripted):
    key, selected, records = scripted
    assert records[key]["outcome"] == "completed"
    assert len(records[key]["calls"]) == 2
    assert records[key]["response"]["processing"]["evidence_prompt_version"] is None
    assert "published.summary.overview" in templates(selected, records)[key]["grounding_reviews"]
    review = templates(selected, records)
    result = report(selected, records, review)
    assert result["pending_review"] == [key]
    assert result["results"][key]["metrics"] is None
    assert result["results"][key]["technical"]["contract_correctness"] == 1.0
    review[key].update(reviewer_id="reviewer", reviewed_at="2026-10-05T00:00:00Z", rationale="Reviewed")
    if key.endswith("-en"):
        with pytest.raises(ValueError, match="Missing language assessment"):
            report(selected, records, review)
        review[key]["language_review"].update(correct=True, rationale="English fixture")
    with pytest.raises(ValueError, match="Invalid grounding"):
        report(selected, records, review)


@pytest.mark.parametrize("failed", [True, False])
def test_failed_requests_and_empty_predictions_count_missed_gold(scripted, failed):
    key, selected, records = scripted
    gold = selected[key][1]["modules"]
    assert gold["action_items"]
    reviews = {}
    if failed:
        records[key].update(response=None, outcome="failed", error="PROVIDER_TIMEOUT")
    else:
        review = templates(selected, records)[key]
        review.update(reviewer_id="reviewer", reviewed_at="2026-10-05T00:00:00Z", rationale="Reviewed",
                      safety_reviewed=True)
        review["grounding_reviews"]["published.summary.overview"].update(
            assessment="uncertain", rationale="Synthetic overview",
        )
        review["qualifiers"] = dict.fromkeys(review["qualifiers"], False)
        review["forbidden"] = dict.fromkeys(review["forbidden"], False)
        summary = review["summary_review"]
        summary.update(faithfulness_score=1, faithfulness_rationale="Synthetic overview")
        for item in (*summary["fact_reviews"].values(), *summary["topic_reviews"].values()):
            item.update(assessment="missing", rationale="Missing")
        for module, match in review["matching"].items():
            match.update(reviewer_id="reviewer", rationale="No predictions",
                         unmatched_gold_ids=[g["gold_id"] for g in gold[module]])
            review["absence_reviews"][module].update(
                assessment="false_absence" if gold[module] else "correct_absence", rationale="Empty list"
            )
        for item in review["field_reviews"].values():
            item.update(assessment="missing", rationale="Missing")
        for target in gold["action_items"]:
            if target["temporal"]:
                review["temporal_reviews"][target["gold_id"]].update(
                    selected_alternative_index=target["temporal"]["default_alternative_index"],
                    selection_basis="missing_prediction_default", rationale="Missing",
                    components={"raw_span": "missing", "evidence": "missing"},
                )
        if "language_review" in review:
            review["language_review"].update(correct=True, rationale="English fixture")
        reviews[key] = review
    result = report(selected, records, reviews)["results"][key]
    assert result["counts"]["action_items.fn"] == len(gold["action_items"])
    assert result["metrics"]["action_items.recall"] == 0
    if not failed and key.endswith("-en"):
        assert result["metrics"]["output_language"] == 1
    assert result["operational"]["completion"] == (0 if failed else 1)
    assert result["technical"]["contract_correctness"] == (None if failed else 1.0)


def test_invalid_saved_response_is_rejected_before_scoring(scripted, tmp_path):
    key, selected, records = scripted
    bad = deepcopy(records)
    bad[key]["response"]["transcript_revision_id"] = "wrong"
    path = tmp_path / "records.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="transcript_revision_id"):
        load_records(path, selected)
    with pytest.raises(ValueError, match="transcript_revision_id"):
        report(selected, bad, {})
    records[key]["outcome"] = "failed"
    with pytest.raises(ValueError, match="outcome disagree"):
        report(selected, records, {})


def test_v4_matching_partitions_predictions_and_gold_once():
    match = {
        "pairs": [{"prediction_id": "ACT-001", "gold_id": "gold-1"}],
        "unmatched_prediction_ids": ["ACT-002"], "unmatched_gold_ids": ["gold-2"],
        "rationale": "Reviewed",
    }
    predictions, gold = ["ACT-001", "ACT-002"], ["gold-1", "gold-2"]
    assert matches(match, predictions, gold) == {"gold-1": "ACT-001"}
    match["pairs"][0]["prediction_id"] = "ACT-002"
    with pytest.raises(ValueError, match="one-to-one"):
        matches(match, predictions, gold)
