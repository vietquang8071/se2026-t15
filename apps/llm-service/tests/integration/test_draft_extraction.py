import asyncio
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.application import create_app
from app.core.config import Settings
from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.providers.errors import ProviderTimeoutError
from app.providers.models import ProviderResult
from app.schemas.request import ExtractionRequest
from app.services.factory import create_draft_extraction_service

SOURCE = {"source_segment_ids": ["seg-a1"], "review_hints": []}
MODULES = {
    "action_items": [],
    "meeting_summary": {"overview": "Review", "key_topics": [], **SOURCE},
    "decision_log": [],
    "open_issues": [],
}
SUBSETS = [mask for n in range(1, 5) for mask in combinations(MODULES, n)]


class Script:
    def __init__(self, *outputs):
        self.outputs = iter(outputs)
        self.calls = []

    async def generate(self, request):
        self.calls.append(request)
        output = next(self.outputs)
        if isinstance(output, Exception):
            raise output
        return ProviderResult(
            content=json.dumps(output), model_id="fixture", finish_reason="stop",
            usage={"input_tokens": 10, "output_tokens": 2},
        )


def request(mask, text=None):
    path = Path(__file__).parents[1] / "fixtures/requests/summary_actions_request.json"
    data = json.loads(path.read_text())
    data["extraction"]["requested_modules"] = list(mask)
    if text:
        data["transcript"]["segments"][0]["text"] = text
    return ExtractionRequest.model_validate(data)


def service(provider, **settings):
    return create_draft_extraction_service(
        Settings(**settings), provider=provider, provider_name="script",
    )


class RawProvider:
    def __init__(self, content):
        self.content = content

    async def generate(self, _request):
        return ProviderResult(content=self.content, model_id="fixture", finish_reason="stop")


def action(raw):
    return {
        **SOURCE, "task": "Send the draft", "owner": None, "owner_speaker_id": None,
        "priority": None, "context": None,
        "deadline": {
            "raw_expression": raw, "source_segment_ids": ["seg-a1"],
            "reference": "meeting_anchor", "orientation": "future",
            "context_expression": None, "context_source_segment_ids": [],
        },
    }


@pytest.mark.parametrize("mask", SUBSETS)
@pytest.mark.parametrize("mode", ["json_object", "json_schema", "text"])
def test_all_supported_masks(mask, mode):
    group_b = {key: MODULES[key] for key in mask if key != "action_items"}
    groups = ([{"action_items": []}] if "action_items" in mask else []) + ([group_b] if group_b else [])
    provider = Script(*groups)
    response = asyncio.run(service(provider, openrouter_structured_output_mode=mode).extract(request(mask)))
    assert response.status == "completed"
    assert response.requested_modules == list(mask)
    assert response.processing.evidence_prompt_version is None
    assert response.processing.token_usage.input_tokens == 10 * len(groups)
    assert [key for key, value in response.modules.model_dump().items() if value is not None] == [
        key for key in type(response.modules).model_fields if key in mask
    ]
    assert len(provider.calls) == len(groups)
    for call, group in zip(provider.calls, groups, strict=True):
        assert call.structured_output_mode == mode
        if mode == "json_schema":
            schema = call.json_schema
            assert schema["type"] == "object"
            assert schema["additionalProperties"] is False
            assert schema["required"] == list(group)
            assert schema["properties"].keys() == group.keys()
            for definition in schema["$defs"].values():
                assert definition["additionalProperties"] is False
                assert set(definition["required"]) == definition["properties"].keys()
            if "action_items" in group:
                action_ref = schema["properties"]["action_items"]["items"]["$ref"]
                action = schema["$defs"][action_ref.rsplit("/", 1)[1]]
                deadline, null = action["properties"]["deadline"]["anyOf"]
                assert null == {"type": "null"}
                assert deadline["$ref"].rsplit("/", 1)[1] in schema["$defs"]
            if "meeting_summary" in group:
                summary_ref = schema["properties"]["meeting_summary"]["$ref"]
                summary = schema["$defs"][summary_ref.rsplit("/", 1)[1]]
                topic_ref = summary["properties"]["key_topics"]["items"]["$ref"]
                assert topic_ref.rsplit("/", 1)[1] in schema["$defs"]
        else:
            assert call.json_schema is None
        prompt = call.messages[-1].content
        assert f"Requested modules: {json.dumps(list(group))}" in prompt
        assert "Hôm nay chủ yếu rà lại tiến độ." in prompt
        assert "Asia/Ho_Chi_Minh" in prompt


def test_cleanup_and_exact_deduplication():
    first = action("thứ Sáu này")
    first["source_segment_ids"] = ["unknown", "seg-a1", "seg-a1"]
    first["review_hints"] = ["conflict"]
    conflicting = deepcopy(first)
    duplicate = deepcopy(first)
    duplicate["source_segment_ids"] = ["seg-a1"]
    conflicting["context"] = "Separate context"
    blank = {**first, "task": " "}
    unsourced = {**first, "source_segment_ids": []}
    provider = Script({"action_items": [first, blank, duplicate, conflicting, unsourced]})
    response = asyncio.run(service(provider).extract(request(["action_items"])))
    items = response.modules.action_items
    assert [item.id for item in items] == ["ACT-001", "ACT-002"]
    assert items[0].source_timestamp == "00:00:12.500"
    assert items[0].source_segment_ids == ["seg-a1"]
    assert set(items[0].review_reasons) == {
        "owner_unconfirmed", "evidence_unverified", "conflicting_statements", "temporal_unresolved",
    }
    assert items[0].due_date_resolution.status == "unresolved"


@pytest.mark.parametrize(("raw", "text", "status", "date"), [
    ("thứ Sáu này", "Tôi sẽ gửi bản ghi chú vào thứ Sáu này.", "exact_date", "2026-10-09"),
    ("tuần sau", "Tôi sẽ gửi bản ghi chú tuần sau.", "date_range", None),
    ("hạn ngày mai", "Gửi bản ghi chú, hạn ngày mai.", "exact_date", "2026-10-06"),
    ("hạn tuần sau", "Gửi bản ghi chú, hạn tuần sau.", "date_range", None),
    ("hạn cuối tháng", "Gửi bản ghi chú, hạn cuối tháng.", "date_range", None),
    ("Lịch từ 2028-03-07 đến 2028-03-10", "Lịch từ 2028-03-07 đến 2028-03-10.", "date_range", None),
    ("trong vòng 3 ngày tính từ hôm nay", "Gửi trong vòng 3 ngày tính từ hôm nay.", "date_range", None),
    ("hạn ngày mai hoặc ngày kia", "Gửi, hạn ngày mai hoặc ngày kia.", "unresolved", None),
    ("2027-02-29", "Gửi ngày 2027-02-29.", "unresolved", None),
    ("sau khi có dữ liệu", "Tôi sẽ gửi bản ghi chú sau khi có dữ liệu.", "unresolved", None),
    ("ngày mai", "Tôi sẽ gửi bản ghi chú.", None, None),
])
def test_temporal_policy(raw, text, status, date):
    provider = Script({"action_items": [action(raw)]})
    response = asyncio.run(service(provider).extract(request(["action_items"], text)))
    item = response.modules.action_items[0]
    assert (item.due_date_resolution.status if item.due_date_resolution else None) == status
    assert (item.due_date.isoformat() if item.due_date else None) == date
    assert ("temporal_unresolved" in item.review_reasons) == (status in ("unresolved", None))
    assert item.raw_due_expression == (raw if status else None)
    if status:
        assert item.due_date_resolution.source_segment_ids == ["seg-a1"]
    assert ("date_range_needs_confirmation" in item.review_reasons) == (status == "date_range")


def test_dependency_deadline_is_distinct_from_missing_deadline():
    dependent = action("sau khi có dữ liệu")
    dependent["deadline"].update(reference="other", orientation="unspecified")
    missing = {**dependent, "task": "File the notes", "deadline": None}
    response = asyncio.run(service(Script({"action_items": [dependent, missing]})).extract(
        request(["action_items"], "Gửi bản nháp sau khi có dữ liệu. Lưu ghi chú."),
    ))
    first, second = response.modules.action_items
    assert first.raw_due_expression == "sau khi có dữ liệu"
    assert first.due_date is None
    assert first.due_date_resolution.status == "unresolved"
    assert "temporal_unresolved" in first.review_reasons
    assert second.raw_due_expression is second.due_date_resolution is None
    assert "temporal_unresolved" not in second.review_reasons


@pytest.mark.parametrize(("anchor", "raw", "context", "expected"), [
    ("2027-12-31", "hạn ngày mai", None, "2028-01-01"),
    ("2026-10-05", "ngày 29", "tháng 2 năm 2028", "2028-02-29"),
    ("2026-10-05", "ngày 29", "2028-02-29", "2028-02-29"),
    ("2026-10-05", "ngày 29", "tháng 2 năm 2027", None),
    ("2026-10-05", "ngày 29", None, None),
])
def test_temporal_calendar_boundaries(anchor, raw, context, expected):
    from datetime import date

    req = request(["action_items"], f"Hạn: {raw}.\n{context or ''}")
    req.meeting.anchor_date = date.fromisoformat(anchor)
    candidate = action(raw)
    if context:
        candidate["deadline"].update(context_expression=context, context_source_segment_ids=["seg-a1"])
    response = asyncio.run(service(Script({"action_items": [candidate]})).extract(req))
    item = response.modules.action_items[0]
    assert item.raw_due_expression == raw
    assert item.due_date_resolution.source_segment_ids == ["seg-a1"]
    assert item.due_date_resolution.status == ("exact_date" if expected else "unresolved")
    assert item.due_date == (date.fromisoformat(expected) if expected else None)
    assert ("temporal_unresolved" in item.review_reasons) == (expected is None)


@pytest.mark.parametrize(("raw", "orientation", "status"), [
    ("cuối tháng", "present", "date_range"),
    ("end of this month", "present", "date_range"),
    ("end of next month", "present", "unresolved"),
    ("tuần sau", "present", "unresolved"),
    ("thứ Hai này", "present", "exact_date"),
    ("thứ Hai tới", "present", "unresolved"),
    ("0 days ago", "future", "exact_date"),
    ("1 day", "future", "unresolved"),
    ("1 ngày trước", "future", "unresolved"),
    ("within 3 days", "present", "date_range"),
])
def test_calendar_orientation(raw, orientation, status):
    candidate = action(raw)
    candidate["deadline"]["orientation"] = orientation
    provider = Script({"action_items": [candidate]})
    result = asyncio.run(service(provider).extract(request(["action_items"], f"Hạn {raw}.")))
    assert result.modules.action_items[0].due_date_resolution.status == status


@pytest.mark.parametrize(("owner", "speaker", "expected", "warnings"), [
    ("Minh", "speaker_1", "Minh", []),
    ("Minh", "unmapped", "Minh", []),
    (None, "speaker_1", "Alex", []),
    (None, "unmapped", None, ["speaker_unmapped", "owner_unconfirmed"]),
])
def test_explicit_owner_precedes_speaker_fallback(owner, speaker, expected, warnings):
    candidate = {**action(""), "deadline": None, "owner": owner, "owner_speaker_id": speaker}
    result = asyncio.run(service(Script({"action_items": [candidate]})).extract(request(["action_items"])))
    assert result.modules.action_items[0].owner == expected
    assert result.modules.action_items[0].review_reasons == warnings


def test_public_duplicates_are_removed_after_mapping_and_temporal_cleanup():
    first = {**action("absent"), "owner": "Alex"}
    second = {**action("also absent"), "owner_speaker_id": "speaker_1"}
    distinct_source = {**second, "source_segment_ids": ["seg-a2"]}
    distinct_source["deadline"] = {**second["deadline"], "source_segment_ids": ["seg-a2"]}
    hinted = {**first, "review_hints": ["uncertain"]}
    provider = Script({"action_items": [first, second, distinct_source, hinted]})
    result = asyncio.run(service(provider).extract(request(["action_items"])))
    items = result.modules.action_items
    assert [item.id for item in items] == ["ACT-001", "ACT-002", "ACT-003"]
    assert [item.source_segment_ids for item in items] == [["seg-a1"], ["seg-a1"], ["seg-a2"]]
    assert items[0].owner == "Alex"
    assert "claim_uncertain" in items[1].review_reasons


def test_capacity_preflights_both_groups_with_rendered_messages_and_output_budget():
    req = request(["action_items", "meeting_summary"])
    results = [{"action_items": []}, {"meeting_summary": MODULES["meeting_summary"]}]
    observed = Script(*results)
    limits = {"openrouter_group_a_max_output_tokens": 1, "openrouter_group_b_max_output_tokens": 12000}
    asyncio.run(service(observed, **limits).extract(req))
    first, second = [
        sum(len(message.model_dump_json().encode("utf-8")) for message in call.messages)
        + 32 + call.max_output_tokens
        for call in observed.calls
    ]
    assert second > first
    rejected = Script()
    with pytest.raises(ExtractionServiceError) as error:
        asyncio.run(service(rejected, openrouter_context_capacity_tokens=second - 1, **limits).extract(req))
    assert error.value.code == "TRANSCRIPT_TOO_LONG"
    assert error.value.retryable is False
    assert rejected.calls == []
    boundary = Script(*results)
    asyncio.run(service(boundary, openrouter_context_capacity_tokens=second, **limits).extract(req))
    assert len(boundary.calls) == 2


def test_capacity_rejection_uses_http_413_envelope():
    async def check():
        provider = Script()
        settings = Settings(llm_service_token="test-only", openrouter_context_capacity_tokens=1)
        app = create_app(
            settings=settings,
            extraction_service=create_draft_extraction_service(
                settings, provider=provider, provider_name="script",
            ),
        )
        req = request(MODULES)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/v1/extractions", json=req.model_dump(mode="json"),
                headers={"Authorization": "Bearer test-only"},
            )
        assert response.status_code == 413
        assert response.json()["code"] == "TRANSCRIPT_TOO_LONG"
        assert response.json()["request_id"] == req.request_id
        assert response.json()["retryable"] is False
        assert not provider.calls
    asyncio.run(check())


@pytest.mark.parametrize(("outputs", "mask", "code", "calls"), [
    ([], ["follow_up_items"], "VALIDATION_ERROR", 0),
    ([{"action_items": []}, {}], ["action_items", "meeting_summary"], "INVALID_STRUCTURED_OUTPUT", 2),
    ([{"meeting_summary": {"overview": " ", "key_topics": [], **SOURCE}}], ["meeting_summary"],
     "INVALID_STRUCTURED_OUTPUT", 1),
    ([{"action_items": []}, ProviderTimeoutError()], ["action_items", "open_issues"], "PROVIDER_TIMEOUT", 2),
])
def test_technical_failures(outputs, mask, code, calls):
    provider = Script(*outputs)
    with pytest.raises(ExtractionServiceError) as failure:
        asyncio.run(service(provider).extract(request(mask)))
    assert failure.value.code == code
    assert len(provider.calls) == calls


@pytest.mark.parametrize(("content", "mask", "stage", "group", "exception_type"), [
    ("SENSITIVE-RAW-OUTPUT {", ["action_items"], "json_parsing", "group_a", "CandidateParseError"),
    ('{"action_items":[{"task":"SENSITIVE-CANDIDATE"}]}', ["action_items"],
     "candidate_validation", "group_a", "ValidationError"),
])
def test_structured_output_diagnostics_cover_parse_and_candidate_validation(
    content, mask, stage, group, exception_type,
):
    diagnostics = []
    extraction = create_draft_extraction_service(
        Settings(), provider=RawProvider(content), provider_name="script",
        on_structured_output_error=lambda *item: diagnostics.append(item),
    )

    with pytest.raises(ExtractionServiceError) as failure:
        asyncio.run(extraction.extract(request(mask)))

    assert failure.value.code == "INVALID_STRUCTURED_OUTPUT"
    assert len(diagnostics) == 1
    observed_group, observed_stage, error = diagnostics[0]
    assert (observed_group, observed_stage, type(error).__name__) == (group, stage, exception_type)


def test_structured_output_diagnostics_cover_final_response_validation(monkeypatch):
    from app.services.draft import DraftBuilder

    diagnostics = []
    monkeypatch.setattr(DraftBuilder, "build", lambda _self, _candidates: {"action_items": [{"task": 1}]})
    extraction = create_draft_extraction_service(
        Settings(), provider=RawProvider('{"action_items":[]}'), provider_name="script",
        on_structured_output_error=lambda *item: diagnostics.append(item),
    )

    with pytest.raises(ExtractionServiceError) as failure:
        asyncio.run(extraction.extract(request(["action_items"])))

    assert failure.value.code == "INVALID_STRUCTURED_OUTPUT"
    assert len(diagnostics) == 1
    observed_group, observed_stage, error = diagnostics[0]
    assert (observed_group, observed_stage, type(error).__name__) == (
        None, "final_response_validation", "ValidationError",
    )


def test_structured_output_diagnostics_cover_draft_build_failure():
    diagnostics = []
    extraction = create_draft_extraction_service(
        Settings(),
        provider=RawProvider(
            '{"meeting_summary":{"overview":"","key_topics":[],"source_segment_ids":["seg-a1"],"review_hints":[]}}',
        ),
        provider_name="script",
        on_structured_output_error=lambda *item: diagnostics.append(item),
    )

    with pytest.raises(ExtractionServiceError) as failure:
        asyncio.run(extraction.extract(request(["meeting_summary"])))

    assert failure.value.code == "INVALID_STRUCTURED_OUTPUT"
    assert len(diagnostics) == 1
    observed_group, observed_stage, error = diagnostics[0]
    assert (observed_group, observed_stage, type(error).__name__) == (
        None, "draft_build", "ValueError",
    )


def test_production_structured_output_error_keeps_the_public_contract():
    async def check():
        req = request(["action_items"])
        settings = Settings(llm_service_token="test-only")
        app = create_app(
            settings=settings,
            extraction_service=create_draft_extraction_service(
                settings, provider=RawProvider("SENSITIVE-RAW-OUTPUT"), provider_name="script",
            ),
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/v1/extractions", json=req.model_dump(mode="json"),
                headers={"Authorization": "Bearer test-only"},
            )
        body = response.json()
        assert response.status_code == 502
        assert body["code"] == "INVALID_STRUCTURED_OUTPUT"
        assert body["request_id"] == req.request_id
        assert "structured_output_diagnostic" not in body
        assert "SENSITIVE-RAW-OUTPUT" not in response.text
    asyncio.run(check())


def test_all_deferred_masks_are_rejected_before_generation():
    names = (*MODULES, "follow_up_items", "timeline_events")
    async def check():
        provider = Script()
        extraction = service(provider)
        for count in range(1, 7):
            for mask in combinations(names, count):
                if not set(mask).intersection(names[-2:]):
                    continue
                with pytest.raises(ExtractionServiceError) as failure:
                    await extraction.extract(request(mask))
                assert failure.value.code == "VALIDATION_ERROR"
        assert not provider.calls
    asyncio.run(check())


def test_context_requires_a_direct_span():
    candidate = action("ngày 15")
    candidate["deadline"]["context_expression"] = "tháng 12 năm 2026"
    candidate["deadline"]["context_source_segment_ids"] = ["seg-a1"]
    async def extract(text):
        response = await service(Script({"action_items": [candidate]})).extract(
            request(["action_items"], text),
        )
        return response.modules.action_items[0].due_date_resolution
    assert asyncio.run(extract("Hạn là ngày 15 tháng 12 năm 2026.")).status == "exact_date"
    assert asyncio.run(extract("Hạn là ngày 15.")).status == "unresolved"


def test_uncertainty_maps_to_review_and_empty_list_survives_cleanup():
    candidate = {**action("thứ Sáu này"), "review_hints": ["uncertain"]}
    unusable = {**candidate, "source_segment_ids": []}
    response = asyncio.run(service(Script({"action_items": [candidate, unusable]})).extract(request(["action_items"])))
    assert len(response.modules.action_items) == 1
    assert "claim_uncertain" in response.modules.action_items[0].review_reasons
    empty = asyncio.run(service(Script({"action_items": [unusable]})).extract(request(["action_items"])))
    assert empty.modules.action_items == []
    assert empty.modules.meeting_summary is None


@pytest.mark.parametrize("timeout_kind", ["provider", "overall", "external"])
def test_generation_limits_and_cancellation(timeout_kind):
    class HangingProvider:
        def __init__(self):
            self.started = asyncio.Event()
            self.cancelled = False

        async def generate(self, _request):
            self.started.set()
            try:
                await asyncio.Future()
            finally:
                self.cancelled = True

    async def check():
        provider = HangingProvider()
        extraction = service(
            provider,
            llm_service_provider_timeout_seconds=0.01 if timeout_kind == "provider" else 1,
            llm_service_request_timeout_seconds=0.01 if timeout_kind == "overall" else 1,
        )
        task = asyncio.create_task(extraction.extract(request(["action_items", "meeting_summary"])))
        await provider.started.wait()
        if timeout_kind == "external":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        elif timeout_kind == "overall":
            with pytest.raises(ExtractionRequestTimeoutError):
                await task
        else:
            with pytest.raises(ExtractionServiceError) as failure:
                await task
            assert failure.value.code == "PROVIDER_TIMEOUT"
        assert provider.cancelled
    asyncio.run(check())


def test_http_serializes_the_four_module_draft():
    async def check():
        provider = Script(
            {"action_items": [action("thứ Sáu này")]},
            {key: value for key, value in MODULES.items() if key != "action_items"},
        )
        app = create_app(
            settings=Settings(llm_service_token="test-only"),
            extraction_service=service(provider),
        )
        payload = request(MODULES).model_dump(mode="json")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            result = await client.post(
                "/v1/extractions", json=payload, headers={"Authorization": "Bearer test-only"},
            )
        assert result.status_code == 200
        body = result.json()
        assert body["processing"]["evidence_prompt_version"] is None
        assert body["transcript_revision_id"] == payload["transcript"]["revision_id"]
        assert body["modules"]["action_items"][0]["due_date"] == "2026-10-09"
        assert body["modules"]["open_issues"] == []
        assert body["modules"]["timeline_events"] is None
    asyncio.run(check())


def test_http_sets_retry_after_header_and_marks_transient_provider_errors_retryable():
    from app.providers.errors import ProviderRateLimitError, ProviderTransientFailureError

    async def check():
        payload = request(["action_items"]).model_dump(mode="json")

        rate_app = create_app(
            settings=Settings(llm_service_token="test-only"),
            extraction_service=service(Script(ProviderRateLimitError(retry_after_seconds=12.2))),
        )
        async with AsyncClient(transport=ASGITransport(app=rate_app), base_url="http://test") as client:
            rate_res = await client.post(
                "/v1/extractions", json=payload, headers={"Authorization": "Bearer test-only"},
            )
        assert rate_res.status_code == 503
        assert rate_res.headers.get("retry-after") == "13"
        assert rate_res.json()["code"] == "PROVIDER_RATE_LIMIT"
        assert rate_res.json()["retryable"] is True
        assert rate_res.json()["retry_after_seconds"] == 12.2

        transient_app = create_app(
            settings=Settings(llm_service_token="test-only"),
            extraction_service=service(Script(ProviderTransientFailureError())),
        )
        async with AsyncClient(transport=ASGITransport(app=transient_app), base_url="http://test") as client:
            transient_res = await client.post(
                "/v1/extractions", json=payload, headers={"Authorization": "Bearer test-only"},
            )
        assert transient_res.status_code == 502
        assert transient_res.json()["code"] == "PROVIDER_FAILURE"
        assert transient_res.json()["retryable"] is True
    asyncio.run(check())


def test_draft_builder_resolves_mapped_speaker_ids_in_open_issues_and_actions():
    payload = request(["action_items", "open_issues"])
    provider = Script(
        {
            "action_items": [
                {
                    "task": "Chuẩn bị slide báo cáo",
                    "owner": "speaker_1",
                    "owner_speaker_id": None,
                    "deadline": None,
                    "priority": "Medium",
                    "context": None,
                    "source_segment_ids": ["seg-a1"],
                    "review_hints": [],
                }
            ]
        },
        {
            "open_issues": [
                {
                    "issue_or_question": "Chưa chốt khung giờ chạy thử",
                    "raised_by": "speaker_1",
                    "blocker_severity": "High",
                    "source_segment_ids": ["seg-a1"],
                    "review_hints": [],
                }
            ]
        },
    )
    result = asyncio.run(service(provider).extract(payload))
    assert result.modules.action_items[0].owner == "Alex"
    assert result.modules.open_issues[0].raised_by == "Alex"
