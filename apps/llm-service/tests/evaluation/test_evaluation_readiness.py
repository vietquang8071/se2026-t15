import asyncio
import json
from copy import deepcopy

import httpx
import pytest

from app.core.errors import ExtractionServiceError
from evaluation.four_module_runner import (
    MODEL, EvaluationSettings, execute, jobs, load_run, main, preflight,
)
from evaluation.four_module_scoring import report, templates
from evaluation.provenance import canonical_sha256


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


def test_full_offline_plan(inventory, monkeypatch):
    monkeypatch.delenv("OPENROUTER_REASONING_EFFORT", raising=False)
    settings = EvaluationSettings(_env_file=None)
    assert settings.openrouter_reasoning_effort == "none"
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
    assert "failed_outputs" not in records[first]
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
    markdown = (directory / "report.md").read_text()
    assert "threshold" not in json.dumps(result) + markdown
    assert "ACCEPTED" not in markdown
    assert "## Vietnamese" in markdown and "## English variant" in markdown
    assert "| Contract correctness | 2 | 2 | 1 |" in markdown
    assert "| Execution success | 2 | 3 |" in markdown
    assert "| Generation count correctness | 2 | 3 |" in markdown
    assert "| Generation sequence correctness | 3 | 3 | 1 |" in markdown
    assert "| INVALID_STRUCTURED_OUTPUT | 1 |" in markdown
    assert "```json" not in markdown
    for heading in ("Temporal correctness", "Latency (seconds)", "Token usage", "Costs (USD)"):
        assert f"### {heading}" in markdown

    path = directory / "records" / f"{second}.json"
    original = path.read_text()
    path.write_text(original.replace('"outcome": "completed"', '"outcome": "failed"'))
    with pytest.raises(ValueError, match="record provenance"):
        load_run(directory, inventory)
    damaged = json.loads(original)
    damaged["entry"].pop("record_sha256")
    damaged["calls"][0]["actual_cost_usd"] = -1
    damaged["entry"]["record_sha256"] = canonical_sha256(damaged)
    path.write_text(json.dumps(damaged))
    with pytest.raises(ValueError, match="actual_cost_usd"):
        load_run(directory, inventory)
    path.unlink()
    monkeypatch.setattr("sys.argv", ["runner", "score", str(directory), "--output", str(tmp_path / "rescore")])
    (directory / "review.json").unlink()
    main()
    partial = json.loads((tmp_path / "rescore" / "report.json").read_text())
    assert partial["missing_records"] == [second]
    overall = partial["results"]["all_variants"]
    assert overall["operational"]["planned"] == 3
    assert overall["technical_counts"]["execution_success"] == {"numerator": 1, "denominator": 2}
    assert overall["technical_counts"]["contract_correctness"] == {"numerator": 1, "denominator": 1}


def test_structured_output_diagnostics_are_sanitized_and_persisted(inventory, tmp_path):
    key = "EASY-01-grouped"
    selected = variants(inventory, key)
    outputs = script(selected[key][0])
    outputs[0]["content"] = '{"action_items":[{"task":"SENSITIVE-CANDIDATE"}]}'
    settings = EvaluationSettings(_env_file=None)
    directory = tmp_path / "diagnostic-run"
    plan = preflight(selected, settings)

    records = asyncio.run(execute(
        selected, {key: outputs}, directory=directory, settings=settings, plan=plan,
    ))
    path = directory / "records" / f"{key}.json"
    persisted = json.loads(path.read_text())
    _, loaded = load_run(directory, inventory)

    diagnostic = persisted["structured_output_diagnostic"]
    assert records[key]["structured_output_diagnostic"] == diagnostic
    assert loaded[key]["structured_output_diagnostic"] == diagnostic
    assert diagnostic["group"] == "group_a"
    assert diagnostic["stage"] == "candidate_validation"
    assert diagnostic["exception_type"] == "ValidationError"
    assert diagnostic["validation_errors"]
    assert all(set(error) == {"loc", "type"} for error in diagnostic["validation_errors"])
    assert any(error["loc"] and error["type"] == "missing" for error in diagnostic["validation_errors"])
    assert "SENSITIVE-CANDIDATE" not in path.read_text()


def test_capture_failed_output_flag_persists_only_the_failing_group(inventory, tmp_path, monkeypatch):
    key = "EASY-01-grouped"
    selected = variants(inventory, key)
    outputs = script(selected[key][0])
    failed_output = '{"action_items": [}'
    outputs[0]["content"] = failed_output
    script_path = tmp_path / "script.json"
    script_path.write_text(json.dumps({key: outputs}))
    directory = tmp_path / "captured-run"
    monkeypatch.setattr("sys.argv", [
        "runner", "run", str(directory), "--script", str(script_path), "--case", key,
        "--capture-failed-output",
    ])

    main()

    record = json.loads((directory / "records" / f"{key}.json").read_text())
    assert record["failed_outputs"] == {"group_a": failed_output}
    assert outputs[1]["content"] not in json.dumps(record["failed_outputs"])


def test_capture_failed_output_does_not_store_successful_outputs(inventory):
    key = "EASY-01-grouped"
    selected = variants(inventory, key)
    records = asyncio.run(execute(
        selected, {key: script(selected[key][0])}, capture_failed_output=True,
    ))

    assert records[key]["outcome"] == "completed"
    assert "failed_outputs" not in records[key]


@pytest.mark.parametrize("failure_stage", ["draft_build", "final_response_validation"])
def test_capture_failed_output_keeps_all_groups_for_late_validation_failures(
    inventory, tmp_path, monkeypatch, failure_stage,
):
    from app.services.draft import DraftBuilder

    key = "EASY-01-grouped"
    selected = variants(inventory, key)
    outputs = script(selected[key][0])
    if failure_stage == "draft_build":
        def fail_build(_self, _candidates):
            raise ValueError("synthetic draft failure")
        monkeypatch.setattr(DraftBuilder, "build", fail_build)
    else:
        monkeypatch.setattr(DraftBuilder, "build", lambda _self, _candidates: {"action_items": [{"task": 1}]})
    settings = EvaluationSettings(_env_file=None)
    directory = tmp_path / failure_stage
    plan = preflight(selected, settings)

    records = asyncio.run(execute(
        selected, {key: outputs}, directory=directory, settings=settings, plan=plan,
        capture_failed_output=True,
    ))
    record = json.loads((directory / "records" / f"{key}.json").read_text())

    assert record["structured_output_diagnostic"]["stage"] == failure_stage
    assert records[key]["failed_outputs"] == {
        "group_a": outputs[0]["content"], "group_b": outputs[1]["content"],
    }
    assert record["failed_outputs"] == records[key]["failed_outputs"]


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
    mode = "json_schema" if event == "group_b" else "json_object"
    settings = EvaluationSettings(
        openrouter_api_key="fixture-secret", openrouter_context_capacity_tokens=250000,
        openrouter_structured_output_mode=mode,
    )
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
        assert payload["response_format"]["type"] == mode
        if mode == "json_schema":
            structured = payload["response_format"]["json_schema"]
            assert structured["name"] == "extraction_candidates"
            assert structured["strict"] is True
            variant = first if len(seen) < first_calls else second
            generation = plan["entries"][variant]["generations"][len(seen) % 2]
            assert generation["json_schema_sha256"] == canonical_sha256(structured["schema"])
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
                        authorized=True, transport_factory=lambda: httpx.MockTransport(handle),
                        capture_failed_output=event == "group_b"))
    _, records = load_run(directory, inventory)
    assert records[first]["error"] == error
    assert records[first]["response"] is None
    assert len(records[first]["calls"]) == first_calls
    if event == "group_b":
        diagnostic = records[first]["structured_output_diagnostic"]
        assert diagnostic["group"] == "group_b"
        assert diagnostic["stage"] == "candidate_validation"
        assert records[first]["failed_outputs"] == {"group_b": "{}"}
    if event in ("known_truncation", "group_b"):
        assert records[second]["outcome"] == "completed"
        assert len(seen) == first_calls + 2
    else:
        assert records[second]["outcome"] == "not_attempted"
        assert len(seen) == first_calls
    assert "fixture-secret" not in "".join(path.read_text() for path in directory.rglob("*.json"))


@pytest.mark.parametrize("change", ["model", "timeout", "budget", "request", "selection_order",
                                    "planned_budget", "provider_evidence", "evidence_configuration"])
def test_frozen_plan_mismatch_never_invokes_provider(inventory, tmp_path, change):
    first, second = "EASY-01-grouped", "EASY-02-grouped"
    selected = variants(inventory, first, second)
    settings = EvaluationSettings(openrouter_api_key="fixture-secret", openrouter_context_capacity_tokens=250000)
    config = preflight(selected, settings)["configuration"]
    plan = preflight(selected, settings, mode="live", spend="2", evidence={
        "configuration_sha256": canonical_sha256(config), "reference": "mock route fixture",
        "max_generation_cost_usd": "0.10",
    })
    if change == "model":
        settings.openrouter_model = "other-model"
    elif change == "timeout":
        settings.llm_service_request_timeout_seconds -= 1
    elif change == "budget":
        settings.openrouter_group_b_max_output_tokens -= 1
    elif change == "request":
        selected = deepcopy(selected)
        selected[first][0].request_id = "different-request"
    elif change == "selection_order":
        selected = variants(inventory, second, first)
    elif change == "planned_budget":
        plan["entries"][first]["generations"][0]["max_output_tokens"] -= 1
        plan["preflight_sha256"] = canonical_sha256({
            key: value for key, value in plan.items() if key != "preflight_sha256"
        })
    elif change == "provider_evidence":
        plan["provider_evidence"]["max_generation_cost_usd"] = "0.01"
    else:
        plan["provider_evidence"]["configuration_sha256"] = "0" * 64
        plan["preflight_sha256"] = canonical_sha256({
            key: value for key, value in plan.items() if key != "preflight_sha256"
        })

    def unreachable():
        pytest.fail("Provider transport constructed for a mismatched plan")

    directory = tmp_path / "mismatch"
    with pytest.raises(ValueError, match="[Ff]rozen plan|Provider capability"):
        asyncio.run(execute(selected, settings=settings, plan=plan, directory=directory,
                            authorized=True, transport_factory=unreachable))
    assert not directory.exists()


def test_cost_denominators_keep_language_variant_and_failed_spend(inventory):
    first, vi, en = "EASY-01-grouped", "MEDIUM-03-grouped", "MEDIUM-03-grouped-en"
    selected = variants(inventory, first, vi, en)
    outputs = {key: script(request) for key, (request, _) in selected.items()}
    for call in (call for results in outputs.values() for call in results):
        call["actual_cost_usd"] = 0.125
    outputs[first][0]["content"] = "invalid"
    records = asyncio.run(execute(selected, outputs))

    ops = report(selected, records, {})["results"]["all_variants"]["operational"]
    assert (ops["unique_meetings"], ops["attempted"], ops["successful"]) == (2, 3, 2)
    assert ops["known_cost_usd"] == ops["actual_cost_usd"] == 0.625
    assert ops["cost_per_attempted_request"] == pytest.approx(0.625 / 3)
    assert ops["cost_per_successful_request"] == 0.625 / 2
    assert ops["unknown_charges"] == 0

    records[en]["calls"][0]["actual_cost_usd"] = None
    ops = report(selected, records, {})["results"]["all_variants"]["operational"]
    assert ops["known_cost_usd"] == 0.5
    assert ops["unknown_charges"] == 1
    assert ops["actual_cost_usd"] is ops["cost_per_attempted_request"] is ops["cost_per_successful_request"] is None
    del records[en]
    ops = report(selected, records, {})["results"]["all_variants"]["operational"]
    assert ops["missing_records"] == 1 and ops["actual_cost_usd"] is None
