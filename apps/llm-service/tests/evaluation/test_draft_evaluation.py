import asyncio
import json

from evaluation.four_module_runner import execute, jobs
from evaluation.four_module_scoring import report, templates


def test_v4_scripted_draft_and_pending_review():
    key, item = next(iter(jobs().items()))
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
    assert records[key]["outcome"] == "completed"
    assert len(records[key]["calls"]) == 2
    assert records[key]["response"]["processing"]["evidence_prompt_version"] is None
    assert "published.summary.overview" in templates(selected, records)[key]["grounding_reviews"]
    assert report(selected, records, {})["pending_review"] == [key]
