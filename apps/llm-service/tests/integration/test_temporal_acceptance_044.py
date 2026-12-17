"""Canonical calendar cases through Grouped 1+3."""
import asyncio
import pytest

from test_draft_extraction import Script, action, request, service


@pytest.mark.parametrize(("case_id", "raw", "anchor", "status", "first", "last", "orientation"), [
    ("P01", "2026-12-15", "2026-10-05", "exact_date", "2026-12-15", None, "future"),
    ("P03", "ngày 15 tháng 12 năm 2026", "2026-10-05", "exact_date", "2026-12-15", None, "future"),
    ("P04", "December 15, 2026", "2026-10-05", "exact_date", "2026-12-15", None, "future"),
    ("P06", "tuần này", "2026-10-05", "date_range", "2026-10-05", "2026-10-11", "present"),
    ("B05", "tuần sau", "2026-12-30", "date_range", "2027-01-04", "2027-01-10", "future"),
    ("B10", "2026-02-29", "2026-02-01", "unresolved", None, None, "future"),
    ("N01", "30/02/2026", "2026-10-05", "unresolved", None, None, "future"),
    ("N02", "ngày 12", "2026-10-05", "unresolved", None, None, "future"),
    ("N03", "15 tháng 12", "2026-10-05", "unresolved", None, None, "future"),
    ("N04", "thứ Sáu hoặc thứ Hai", "2026-10-05", "unresolved", None, None, "future"),
    ("N09-due", "sau khi có dữ liệu", "2026-10-05", "unresolved", None, None, "future"),
    ("X06", "Friday", "2026-10-10", "unresolved", None, None, "past"),
    ("X15", "không muộn hơn 2026-12-15", "2026-10-05", "exact_date", "2026-12-15", None, "future"),
    ("X47", "  VA\u0300O 2026-12-15  ", "2026-10-05", "exact_date", "2026-12-15", None, "future"),
], ids=["P01", "P03", "P04", "P06", "B05", "B10", "N01", "N02", "N03", "N04", "N09-due", "X06", "X15", "X47"])
def test_matrix_safeguard_and_contract(case_id, raw, anchor, status, first, last, orientation):
    payload = request(["action_items"], f"Tôi sẽ gửi ghi chú: {raw}").model_dump(mode="json")
    payload["meeting"]["anchor_date"] = anchor
    from app.schemas.request import ExtractionRequest
    item = action(raw)
    item["deadline"]["orientation"] = orientation
    provider = Script({"action_items": [item]})
    response = asyncio.run(service(provider).extract(ExtractionRequest.model_validate(payload)))
    item = response.modules.action_items[0].model_dump(mode="json")
    resolution = item["due_date_resolution"]
    assert item["raw_due_expression"] == raw and resolution["status"] == status
    assert item["due_date"] == (first if status == "exact_date" else None)
    assert resolution["resolved_date"] == (first if status == "exact_date" else None)
    assert resolution["start_date"] == (first if status == "date_range" else None)
    assert resolution["end_date"] == last
    assert resolution["needs_review"] == (status != "exact_date")
    assert resolution["source_segment_ids"] == ["seg-a1"]
    assert item["review_reasons"] == (["owner_unconfirmed"] + (["date_range_needs_confirmation"] if status == "date_range" else ["temporal_unresolved"] if status == "unresolved" else []))
    assert len(provider.calls) == 1
