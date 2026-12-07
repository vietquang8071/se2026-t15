"""HTTP regression coverage for the active temporal pipeline with scripted providers."""
import json
from pathlib import Path

import pytest

from app.main import create_app
from app.services.factory import create_verified_extraction_service
from test_verified_extraction_service import (
    PipelineTestClient, ScriptedProvider, make_settings, make_request, post, result,
)

ROOT = Path(__file__).parents[2]
CASE = ROOT / "evaluation/datasets/llm-03.7-evaluation/cases/case-008"


def verdict(claim, status="supported", reason=None, reference=None, orientation=None):
    return {"claim_id": claim, "status": status, "reason": reason,
            "reference_kind": reference, "temporal_orientation": orientation}


def exchange(request, candidate, checks):
    provider = ScriptedProvider([result(json.dumps(candidate, ensure_ascii=False)),
                                 result(json.dumps({"checks": checks}))])
    settings = make_settings()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = post(client, request)
    return response, provider


def base_action(expression="ngày mai"):
    return {"task": "Gửi ghi chú", "owner": None, "raw_due_expression": expression,
            "priority": None, "context": None, "source_segment_ids": ["seg-a1"],
            "temporal_source_segment_ids": ["seg-a1"] if expression else [],
            "temporal_context_candidate": None}


def candidate_for(action):
    return {"meeting_summary": None, "action_items": [action]}


def checks_for(status="supported", reason=None, reference="meeting_anchor", orientation="future"):
    return [verdict("actions[0].task"),
            verdict("actions[0].raw_due_expression", status, reason, reference, orientation)]


@pytest.mark.parametrize("status", ["supported", "uncertain", "unsupported"])
def test_case_008_http_temporal_regression(status):
    request = json.loads((CASE / "llm-request.json").read_text(encoding="utf-8"))
    gold = json.loads((CASE / "gold.json").read_text(encoding="utf-8"))
    assert gold["action_items"][0]["due_date"] == "2026-12-15"
    candidate = {"meeting_summary": {"overview": "Nhóm chốt checklist bảo mật.", "key_topics": [],
                                      "source_segment_ids": ["SEG-0001", "SEG-0002"]},
                 "action_items": [{"task": "Gửi checklist bảo mật", "owner": "Dũng",
                     "raw_due_expression": "vào 2026-12-15", "priority": "High", "context": None,
                     "source_segment_ids": ["SEG-0001", "SEG-0002", "SEG-0003", "SEG-0004"],
                     "temporal_source_segment_ids": ["SEG-0002", "SEG-0003"], "temporal_context_candidate": None}]}
    checks = [verdict("summary.overview"), verdict("actions[0].task"), verdict("actions[0].owner"),
              verdict("actions[0].raw_due_expression", status, reference="unknown", orientation="unknown"),
              verdict("actions[0].priority")]
    response, provider = exchange(request, candidate, checks)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["contract_version"], body["request_id"], body["meeting_id"], body["transcript_revision_id"]) == (
        "1.0", request["request_id"], request["meeting"]["id"], request["transcript"]["revision_id"])
    item = body["modules"]["action_items"][0]
    assert (item["owner"], item["priority"], item["source_timestamp"]) == ("Dũng", "High", "00:00:01.000")
    assert (body["processing"]["prompt_version"], body["processing"]["evidence_prompt_version"]) == ("extract-v1.1", "evidence-v1.4")
    assert len(provider.requests) == 2
    if status == "supported":
        assert item["raw_due_expression"] == "vào 2026-12-15"
        assert item["due_date"] == "2026-12-15"
        assert item["due_date_resolution"]["status"] == "exact_date"
        assert item["due_date_resolution"]["needs_review"] is False
        assert item["due_date_resolution"]["source_segment_ids"] == ["SEG-0002", "SEG-0003"]
        assert not {"temporal_unresolved", "date_range_needs_confirmation"} & set(item["review_reasons"])
    elif status == "uncertain":
        assert item["raw_due_expression"] == "vào 2026-12-15"
        assert item["due_date"] is None and item["due_date_resolution"]["status"] == "unresolved"
        assert {"temporal_unresolved", "claim_uncertain"}.issubset(item["review_reasons"])
    else:
        assert item["raw_due_expression"] is None and item["due_date"] is None
        assert item["due_date_resolution"] is None and "evidence_unverified" in item["review_reasons"]


@pytest.mark.parametrize(("expression", "reference", "orientation", "expected", "date_value"), [
    ("thứ Sáu tới", "meeting_anchor", "future", "exact_date", "2026-10-09"),
    ("ngày mai", "unknown", "future", "unresolved", None),
    ("ngày mai", "other_reference", "future", "unresolved", None),
    ("tuần sau", "meeting_anchor", "future", "date_range", None),
    ("cuối tháng", "meeting_anchor", "present", "date_range", None),
])
def test_active_temporal_reference_and_ranges(expression, reference, orientation, expected, date_value):
    response, provider = exchange(make_request(modules=("action_items",)), candidate_for(base_action(expression)), checks_for(reference=reference, orientation=orientation))
    assert response.status_code == 200, response.text
    item = response.json()["modules"]["action_items"][0]
    assert item["due_date"] == date_value
    assert item["due_date_resolution"]["status"] == expected
    assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]
    assert len(provider.requests) == 2


@pytest.mark.parametrize("status", ["supported", "uncertain", "unsupported"])
def test_active_verified_empty_actions(status):
    response, provider = exchange(make_request(modules=("action_items",)), {"meeting_summary": None, "action_items": []},
                                  [verdict("actions.absence", status)])
    assert len(provider.requests) == 2
    if status == "supported":
        assert response.status_code == 200
        assert response.json()["modules"]["action_items"] == []
        assert response.json()["modules"]["meeting_summary"] is None
    else:
        assert response.json()["code"] == "UNVERIFIED_EVIDENCE"


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "unknown", "invalid_json", "model_mismatch"])
def test_active_verifier_failures_are_sanitized(mutation):
    action = base_action()
    checks = checks_for()
    if mutation == "missing":
        checks.pop()
    elif mutation == "duplicate":
        checks.append(checks[-1])
    elif mutation == "unknown":
        checks[-1]["claim_id"] = "actions[99].raw_due_expression"
    payload = "{bad" if mutation == "invalid_json" else json.dumps({"checks": checks})
    provider = ScriptedProvider([result(json.dumps(candidate_for(action))),
                                 result(payload, model="other-model" if mutation == "model_mismatch" else "offline-model")])
    settings = make_settings()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = post(client, make_request(modules=("action_items",)))
    assert response.status_code >= 400
    assert response.json()["code"] == ("PROVIDER_CONFIGURATION_ERROR" if mutation == "model_mismatch" else "INVALID_STRUCTURED_OUTPUT")
    assert "Gửi ghi chú" not in response.text and len(provider.requests) == 2


def test_active_candidate_invalid_json_and_unknown_source():
    settings = make_settings()
    for payload, expected in [("{bad", "INVALID_STRUCTURED_OUTPUT"),
                              (json.dumps(candidate_for({**base_action(), "source_segment_ids": ["unknown"], "temporal_source_segment_ids": ["unknown"]})), "UNVERIFIED_EVIDENCE")]:
        provider = ScriptedProvider([result(payload)])
        service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
        with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
            response = post(client, make_request(modules=("action_items",)))
        assert response.json()["code"] == expected and len(provider.requests) == 1


def test_active_conflicting_deadline_keeps_supported_task():
    response, _ = exchange(make_request(modules=("action_items",)), candidate_for(base_action()),
                           checks_for("uncertain", "conflicting_deadlines"))
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["task"] == "Gửi ghi chú" and item["due_date"] is None
    assert item["due_date_resolution"]["status"] == "unresolved"
    assert {"temporal_unresolved", "conflicting_statements", "claim_uncertain"}.issubset(item["review_reasons"])


@pytest.mark.parametrize(("expression", "context_status", "expected", "start", "end"), [
    ("từ ngày 10 đến ngày 15", "supported", "date_range", "2026-12-10", "2026-12-15"),
    ("ngày 15", "unsupported", "unresolved", None, None),
    ("15 tháng 11", "supported", "unresolved", None, None),
    ("2026-12-15", "supported", "exact_date", None, None),
])
def test_context_verdict_conflict_and_unused_evidence(expression, context_status, expected, start, end):
    request = json.loads((ROOT / "tests/fixtures/requests/summary_actions_request.json").read_text())
    request["extraction"]["requested_modules"] = ["action_items"]
    action = base_action(expression)
    action.update(source_segment_ids=["seg-a1", "seg-a2"], temporal_source_segment_ids=["seg-a2"],
                  temporal_context_candidate={"day": None, "month": 12, "year": 2026, "source_segment_ids": ["seg-a1"]})
    checks = checks_for(reference="unknown", orientation="unknown") + [verdict("actions[0].temporal_context", context_status)]
    response, provider = exchange(request, candidate_for(action), checks)
    assert response.status_code == 200, response.text
    resolution = response.json()["modules"]["action_items"][0]["due_date_resolution"]
    assert resolution["status"] == expected
    assert (resolution["start_date"], resolution["end_date"]) == (start, end)
    assert resolution["source_segment_ids"] == (["seg-a1", "seg-a2"] if expected == "date_range" else ["seg-a2"])
    assert len(provider.requests) == 2


def test_multiple_actions_filter_task_and_keep_original_claim_identity():
    first, second, third = base_action("ngày mai"), base_action("2026-12-15"), base_action("ngày mai")
    second["task"] = "Gửi checklist"
    third["task"] = "Gửi báo cáo"
    checks = [verdict("actions[0].task", "unsupported"),
              verdict("actions[0].raw_due_expression", reference="meeting_anchor", orientation="future"),
              verdict("actions[1].task"), verdict("actions[1].raw_due_expression", reference="unknown", orientation="unknown"),
              verdict("actions[2].task"), verdict("actions[2].raw_due_expression", reference="meeting_anchor", orientation="future")]
    response, _ = exchange(make_request(modules=("action_items",)),
                           {"meeting_summary": None, "action_items": [first, second, third]}, checks)
    assert response.status_code == 200, response.text
    items = response.json()["modules"]["action_items"]
    assert [(i["task"], i["due_date"]) for i in items] == [("Gửi checklist", "2026-12-15"), ("Gửi báo cáo", "2026-10-06")]


def test_active_authentication_rejects_request_before_provider():
    provider = ScriptedProvider([])
    settings = make_settings()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = client.post("/v1/extractions", json=make_request(modules=("action_items",)))
    assert response.status_code == 401
    assert not provider.requests


def test_active_concurrent_requests_and_notification_failure_are_isolated():
    import asyncio
    from httpx import ASGITransport, AsyncClient
    from test_verified_extraction_service import RecordingCompletionNotifier, TEST_TOKEN
    class ConcurrentProvider:
        def __init__(self):
            self.requests = []
        async def generate(self, request):
            self.requests.append(request)
            if "Claims to check:" in request.messages[1].content:
                content = json.dumps({"checks": checks_for()})
            else:
                await asyncio.sleep(0)
                content = json.dumps(candidate_for(base_action()))
            return result(content)
    provider = ConcurrentProvider()
    settings = make_settings()
    notifier = RecordingCompletionNotifier(failing_request_ids={"request-a"})
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    app = create_app(settings=settings, extraction_service=service, completion_notifier=notifier)
    async def run():
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                return await asyncio.gather(*[client.post("/v1/extractions", json=make_request(request_id=identity, modules=("action_items",)),
                    headers={"Authorization": f"Bearer {TEST_TOKEN}"}) for identity in ("request-a", "request-b")])
    responses = asyncio.run(run())
    assert [r.status_code for r in responses] == [200, 200]
    assert [r.json()["request_id"] for r in responses] == ["request-a", "request-b"]
    assert all(r.json()["modules"]["action_items"][0]["due_date"] == "2026-10-06" for r in responses)
    assert len(provider.requests) == 4
    assert {e["request_id"] for e in notifier.dispatch_attempts} == {"request-a", "request-b"}


def test_multiple_actions_keep_contexts_separate():
    request = json.loads((ROOT / "tests/fixtures/requests/summary_actions_request.json").read_text())
    request["extraction"]["requested_modules"] = ["action_items"]
    first, second = base_action("ngày 15"), base_action("ngày 20")
    first.update(task="Gửi checklist", source_segment_ids=["seg-a1", "seg-a2"], temporal_source_segment_ids=["seg-a2"],
                 temporal_context_candidate={"day": None, "month": 12, "year": 2026, "source_segment_ids": ["seg-a1"]})
    second.update(task="Gửi báo cáo", source_segment_ids=["seg-a1", "seg-a2"], temporal_source_segment_ids=["seg-a1"],
                  temporal_context_candidate={"day": None, "month": 11, "year": 2026, "source_segment_ids": ["seg-a2"]})
    checks = []
    for index in (0, 1):
        checks.extend([verdict(f"actions[{index}].task"),
                       verdict(f"actions[{index}].raw_due_expression", reference="unknown", orientation="unknown"),
                       verdict(f"actions[{index}].temporal_context")])
    response, _ = exchange(request, {"meeting_summary": None, "action_items": [first, second]}, checks)
    assert response.status_code == 200, response.text
    items = response.json()["modules"]["action_items"]
    assert [(item["task"], item["due_date"]) for item in items] == [("Gửi checklist", "2026-12-15"), ("Gửi báo cáo", "2026-11-20")]
    assert all(item["due_date_resolution"]["source_segment_ids"] == ["seg-a1", "seg-a2"] for item in items)
