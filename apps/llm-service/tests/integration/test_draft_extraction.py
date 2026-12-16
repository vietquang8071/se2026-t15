import asyncio
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.errors import ExtractionServiceError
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
