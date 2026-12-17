import asyncio
import json

import httpx
import pytest

from app.core.errors import ExtractionServiceError
from evaluation.four_module_runner import (
    MODEL, EvaluationSettings, execute, jobs, load_run, main, preflight,
)
from evaluation.four_module_scoring import report, templates
from evaluation.provenance import canonical_sha256
from evaluation.reporting import render_markdown


@pytest.fixture(scope="module")
def inventory():
    return jobs()


def variants(inventory, *keys):
    return {key: inventory[key] for key in keys}


def script(request):
    def output(candidate):
        return dict(content=json.dumps(candidate), model_id="fixture", finish_reason="stop")
    return [output({"action_items": []}), output({
        "meeting_summary": {"overview": "Scripted", "key_topics": [],
                            "source_segment_ids": [request.transcript.segments[0].id], "review_hints": []},
        "decision_log": [], "open_issues": [],
    })]


def test_full_offline_plan(inventory):
    settings = EvaluationSettings(_env_file=None)
    plan = preflight(inventory, settings)
    assert len(plan["variants"]) == 21
    assert plan["planned_generations"] == 42
    assert plan["gold_review"]
    assert {call["max_output_tokens"] for entry in plan["entries"].values()
            for call in entry["generations"]} == {16384}
    with pytest.raises(ValueError, match="generation limit"):
        preflight(inventory, settings, max_generations=41)
    with pytest.raises(ExtractionServiceError) as error:
        preflight(inventory, EvaluationSettings(openrouter_context_capacity_tokens=16384))
    assert error.value.code == "TRANSCRIPT_TOO_LONG"


def test_scripted_run_persistence_and_offline_rescoring(inventory, tmp_path, monkeypatch):
    first, second, english = "EASY-01-grouped", "EASY-02-grouped", "MEDIUM-03-grouped-en"
    selected = variants(inventory, first, second, english)
    outputs = {key: script(request) for key, (request, _) in selected.items()}
    outputs[first][0]["content"] = "invalid JSON"
    script_path = tmp_path / "script.json"
    script_path.write_text(json.dumps(outputs))
    directory = tmp_path / "run"
    run_command = ["runner", "run", str(directory), "--script", str(script_path)]
    for key in selected:
        run_command.extend(["--case", key])
    monkeypatch.setattr("sys.argv", run_command)
    main()
    with pytest.raises(FileExistsError):
        main()
    planned, records = load_run(directory, inventory)
    assert records[first]["outcome"] == "failed"
    assert len(records[first]["calls"]) == 1
    assert records[second]["outcome"] == "completed"
    assert records[english]["outcome"] == "completed"
    assert report({first: planned[first]}, {first: records[first]}, {})["completeness"] == "COMPLETE"

    monkeypatch.setattr("sys.argv", ["runner", "prepare-review", str(directory)])
    main()
    reviews = json.loads((directory / "review.json").read_text())
    assert reviews[english]["language_review"]["correct"] is None
    reviews[second]["gold_sha256"] = "wrong"
    with pytest.raises(ValueError, match="binding"):
        report(planned, records, reviews)
    monkeypatch.setattr("sys.argv", ["runner", "score", str(directory)])
    main()
    result = json.loads((directory / "report.json").read_text())
    assert result["completeness"] == "INCOMPLETE"
    assert result["results"]["vietnamese"]["counts"]["action_items.fn"] > 0
    assert result["results"]["vietnamese"]["semantic_scope"] == [first]
    assert result["results"]["english_variant"]["operational"]["planned"] == 1
    assert result["results"]["all_variants"]["operational"]["expected_generations"] == 6
    assert "threshold" not in json.dumps(result) + render_markdown(result)
    assert "ACCEPTED" not in render_markdown(result)

    path = directory / "records" / f"{second}.json"
    original = path.read_text()
    path.write_text(original.replace('"outcome": "completed"', '"outcome": "failed"'))
    with pytest.raises(ValueError, match="record provenance"):
        load_run(directory, inventory)
    path.unlink()
    monkeypatch.setattr("sys.argv", ["runner", "score", str(directory), "--output", str(tmp_path / "rescore")])
    (directory / "review.json").unlink()
    main()
    partial = json.loads((tmp_path / "rescore" / "report.json").read_text())
    assert partial["missing_records"] == [second]
    assert partial["results"]["all_variants"]["operational"]["planned"] == 3


@pytest.mark.parametrize(("event", "error", "first_calls"), [
    ("unknown", "UNKNOWN_CHARGE", 1),
    ("model", "UNEXPECTED_MODEL", 1),
    ("budget", "INSUFFICIENT_BUDGET", 1),
    ("auth", "PROVIDER_CONFIGURATION_ERROR", 1),
    ("cancel", "CANCELLED", 1),
    ("known_truncation", "PROVIDER_FAILURE", 1),
    ("group_b", "INVALID_STRUCTURED_OUTPUT", 2),
])
def test_live_controls_with_offline_transport(inventory, tmp_path, event, error, first_calls):
    first, second = "EASY-01-grouped", "EASY-02-grouped"
    selected = variants(inventory, first, second)
    settings = EvaluationSettings(openrouter_api_key="fixture-secret", openrouter_context_capacity_tokens=250000)
    config = preflight(selected, settings)["configuration"]
    evidence = {"configuration_sha256": canonical_sha256(config), "reference": "mock route fixture",
                "max_generation_cost_usd": "1.20" if event == "budget" else "0.10"}
    plan = preflight(selected, settings, mode="live", spend="2", evidence=evidence,
                     max_cases=2, max_generations=4)
    directory = tmp_path / "live-fixture"
    seen = []

    def handle(request):
        payload = json.loads(request.content)
        assert payload["provider"]["allow_fallbacks"] is False
        assert payload["model"] == MODEL
        assert payload["max_tokens"] == 16384
        assert (directory / "run-plan.json").exists()
        seen.append(payload)
        index = len(seen)
        if index == 1 and event == "auth":
            return httpx.Response(401)
        if index == 1 and event == "cancel":
            raise asyncio.CancelledError
        continuing = event in ("known_truncation", "group_b") and index > first_calls
        if continuing:
            assert (directory / "records" / f"{first}.json").exists()
        offset = index - first_calls - 1 if continuing else index - 1
        content = script(selected[second if continuing else first][0])[offset]["content"]
        return httpx.Response(200, json={
            "model": "unexpected" if event == "model" else MODEL, "provider": "mock",
            "usage": {"prompt_tokens": 3, "completion_tokens": 2,
                      "cost": None if event == "unknown" else 1 if event == "budget" else .05},
            "choices": [{"finish_reason": "length" if event == "known_truncation" and index == 1 else "stop",
                         "message": {"role": "assistant", "content": "{}" if event == "group_b" and index == 2 else content}}],
        })

    with pytest.raises(ValueError, match="authorization"):
        asyncio.run(execute(selected, directory=directory, settings=settings, plan=plan))
    asyncio.run(execute(selected, directory=directory, settings=settings, plan=plan,
                        authorized=True, transport_factory=lambda: httpx.MockTransport(handle)))
    _, records = load_run(directory, inventory)
    assert records[first]["error"] == error
    assert records[first]["response"] is None
    assert len(records[first]["calls"]) == first_calls
    if event in ("known_truncation", "group_b"):
        assert records[second]["outcome"] == "completed"
        assert len(seen) == first_calls + 2
    else:
        assert records[second]["outcome"] == "not_attempted"
        assert len(seen) == first_calls
    assert "fixture-secret" not in "".join(path.read_text() for path in directory.rglob("*.json"))
