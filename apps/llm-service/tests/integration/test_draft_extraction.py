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
def test_all_supported_masks(mask):
    group_b = {key: MODULES[key] for key in mask if key != "action_items"}
    groups = ([{"action_items": []}] if "action_items" in mask else []) + ([group_b] if group_b else [])
    provider = Script(*groups)
    response = asyncio.run(service(provider).extract(request(mask)))
    assert response.status == "completed"
    assert response.requested_modules == list(mask)
    assert response.processing.evidence_prompt_version is None
    assert response.processing.token_usage.input_tokens == 10 * len(groups)
    assert [key for key, value in response.modules.model_dump().items() if value is not None] == [
        key for key in type(response.modules).model_fields if key in mask
    ]
    assert len(provider.calls) == len(groups)
    for call, group in zip(provider.calls, groups, strict=True):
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
