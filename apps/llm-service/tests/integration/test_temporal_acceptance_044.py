"""Deterministic acceptance through the active pipeline with scripted verdicts."""
import pytest

from test_temporal_runtime_b4 import base_action, candidate_for, checks_for, exchange, verdict
from test_verified_extraction_service import make_request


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
    request = make_request(modules=("action_items",), transcript_text=f"Tôi sẽ gửi ghi chú: {raw}")
    request["meeting"]["anchor_date"] = anchor
    response, provider = exchange(request, candidate_for(base_action(raw)), checks_for(orientation=orientation))
    assert response.status_code == 200, response.text
    item = response.json()["modules"]["action_items"][0]
    resolution = item["due_date_resolution"]
    assert item["raw_due_expression"] == raw and resolution["status"] == status
    assert item["due_date"] == (first if status == "exact_date" else None)
    assert resolution["resolved_date"] == (first if status == "exact_date" else None)
    assert resolution["start_date"] == (first if status == "date_range" else None)
    assert resolution["end_date"] == last
    assert resolution["needs_review"] == (status != "exact_date")
    assert resolution["source_segment_ids"] == ["seg-a1"]
    assert item["review_reasons"] == (["owner_unconfirmed"] + (["date_range_needs_confirmation"] if status == "date_range" else ["temporal_unresolved"] if status == "unresolved" else []))
    assert len(provider.requests) == 2


@pytest.mark.parametrize(("case_id", "raw", "transcript", "status", "reason", "resolution", "reasons"), [
    ("N06", "2026-12-15 hoặc 2026-12-20", "Tôi sẽ gửi ghi chú, hạn 2026-12-15 hoặc hạn 2026-12-20, chưa thống nhất.", "uncertain", "conflicting_deadlines", "unresolved", ["owner_unconfirmed", "temporal_unresolved", "conflicting_statements", "claim_uncertain"]),
    ("N07", "không cần trước 2026-12-15", "Tôi sẽ gửi ghi chú, không cần trước 2026-12-15.", "unsupported", "negated", None, ["owner_unconfirmed", "evidence_unverified"]),
    ("N08", "nếu dữ liệu về trước 2026-12-15 thì gửi", "Tôi sẽ gửi ghi chú; nếu dữ liệu về trước 2026-12-15 thì gửi bản nháp.", "uncertain", "conditional_only", "unresolved", ["owner_unconfirmed", "temporal_unresolved", "claim_uncertain"]),
    ("N10", "2026-12-15", "Tôi sẽ gửi ghi chú; 2026-12-15 là hạn của việc khác.", "unsupported", None, None, ["owner_unconfirmed", "evidence_unverified"]),
    ("X12", "nếu dữ liệu về trước 2026-12-15 thì gửi", "Tôi sẽ gửi ghi chú; nếu dữ liệu về trước 2026-12-15 thì gửi bản nháp.", "unsupported", "conditional_only", None, ["owner_unconfirmed", "evidence_unverified"]),
    ("X17b", "2026-12-20", "Tôi sẽ gửi ghi chú hạn 2026-12-15; đề xuất 2026-12-20 chưa được duyệt.", "uncertain", "conditional_only", "unresolved", ["owner_unconfirmed", "temporal_unresolved", "claim_uncertain"]),
    ("X19", "2026-12-15", "Hạn 2026-12-15 đã thay bằng 2026-12-20 cho việc gửi ghi chú.", "unsupported", "superseded", None, ["owner_unconfirmed", "evidence_unverified"]),
    ("X21", "ngày 15", "Tôi sẽ gửi ghi chú ngày 15, chưa rõ tháng năm.", "uncertain", "insufficient_context", "unresolved", ["owner_unconfirmed", "temporal_unresolved", "claim_uncertain"]),
], ids=["N06", "N07", "N08", "N10", "X12", "X17b", "X19", "X21"])
def test_scripted_verdict_semantics(case_id, raw, transcript, status, reason, resolution, reasons):
    request = make_request(modules=("action_items",), transcript_text=transcript)
    response, provider = exchange(request, candidate_for(base_action(raw)), checks_for(status, reason))
    assert response.status_code == 200, response.text
    item = response.json()["modules"]["action_items"][0]
    assert item["task"] == "Gửi ghi chú" and item["due_date"] is None
    assert item["raw_due_expression"] == (raw if resolution else None)
    assert (item["due_date_resolution"]["status"] if item["due_date_resolution"] else None) == resolution
    assert item["review_reasons"] == reasons
    if resolution:
        assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]
    assert len(provider.requests) == 2


@pytest.mark.parametrize(("anchor", "expected"), [("2026-10-05", "2026-10-09"), ("2026-10-10", "2026-10-16")])
def test_e07_same_expression_uses_each_request_anchor(anchor, expected):
    raw = "thứ Sáu này"
    request = make_request(modules=("action_items",), transcript_text=f"Tôi gửi ghi chú {raw}.")
    request["meeting"]["anchor_date"] = anchor
    response, _ = exchange(request, candidate_for(base_action(raw)), checks_for())
    assert response.status_code == 200
    assert response.json()["modules"]["action_items"][0]["due_date"] == expected


@pytest.mark.parametrize(("case_id", "raw", "transcript"), [
    ("E08-X16", "2026-12-20", "Tôi sẽ gửi ghi chú. Hạn cũ 2026-12-15; tôi xác nhận sửa hạn thành 2026-12-20."),
    ("X17a", "2026-12-15", "Tôi sẽ gửi ghi chú hạn 2026-12-15; đề xuất 2026-12-20 chưa được duyệt."),
], ids=["E08-X16", "X17a"])
def test_confirmed_deadline_not_replaced_by_proposal(case_id, raw, transcript):
    request = make_request(modules=("action_items",), transcript_text=transcript)
    response, _ = exchange(request, candidate_for(base_action(raw)), checks_for(reference="unknown", orientation="unknown"))
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["raw_due_expression"] == raw and item["due_date"] == raw
    assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]


def test_x50_exact_temporal_with_uncertain_owner():
    request = make_request(modules=("action_items",), transcript_text="Alex có thể gửi ghi chú hạn 2026-12-15, người phụ trách chưa chắc.")
    action = base_action("2026-12-15")
    action["owner"] = "Alex"
    checks = [verdict("actions[0].task"), verdict("actions[0].owner", "uncertain"),
              verdict("actions[0].raw_due_expression", reference="unknown", orientation="unknown")]
    response, _ = exchange(request, candidate_for(action), checks)
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["owner"] is None and item["due_date"] == "2026-12-15"
    assert item["due_date_resolution"]["needs_review"] is False
    assert item["needs_review"] is True
    assert item["review_reasons"] == ["owner_unconfirmed", "claim_uncertain"]


@pytest.mark.parametrize(("case_id", "context_status", "reason", "expected_reasons"), [
    ("X09", "unsupported", "insufficient_context", ["owner_unconfirmed", "temporal_unresolved"]),
    ("X10", "uncertain", "conflicting_deadlines", ["owner_unconfirmed", "temporal_unresolved", "conflicting_statements", "claim_uncertain"]),
], ids=["X09", "X10"])
def test_wrong_or_conflicting_semantic_context(case_id, context_status, reason, expected_reasons):
    raw = "ngày 15"
    text = "Tôi gửi ghi chú ngày 15; tháng 12 liên quan việc khác." if case_id == "X09" else "Tôi gửi ghi chú ngày 15, chưa thống nhất tháng 11 hay tháng 12 năm 2026."
    request = make_request(modules=("action_items",), transcript_text=text)
    action = base_action(raw)
    action["temporal_context_candidate"] = {"day": None, "month": 12, "year": 2026, "source_segment_ids": ["seg-a1"]}
    # Unsupported context permits null or approved unsupported reasons only.
    context_reason = None if context_status == "unsupported" else reason
    checks = checks_for(reference="unknown", orientation="unknown") + [verdict("actions[0].temporal_context", context_status, context_reason)]
    response, _ = exchange(request, candidate_for(action), checks)
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["task"] == "Gửi ghi chú" and item["due_date"] is None
    assert item["due_date_resolution"]["status"] == "unresolved"
    assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]
    assert item["review_reasons"] == expected_reasons


def test_n08_conditional_task_without_commitment_is_not_published():
    request = make_request(modules=("action_items",), transcript_text="Nếu dữ liệu về trước 2026-12-15 thì có thể gửi ghi chú.")
    checks = [verdict("actions[0].task", "uncertain", "conditional_only"),
              verdict("actions[0].raw_due_expression", "uncertain", "conditional_only", "unknown", "unknown")]
    response, _ = exchange(request, candidate_for(base_action("2026-12-15")), checks)
    assert response.json()["code"] == "UNVERIFIED_EVIDENCE"


@pytest.mark.parametrize("reason", ["negated", "unknown_reason"])
def test_x22_x23_invalid_verifier_reason_fails_closed(reason):
    request = make_request(modules=("action_items",), transcript_text="Tôi gửi ghi chú hạn 2026-12-15.")
    checks = checks_for(reference="unknown", orientation="unknown")
    checks[1]["reason"] = reason
    response, _ = exchange(request, candidate_for(base_action("2026-12-15")), checks)
    assert response.json()["code"] == "INVALID_STRUCTURED_OUTPUT"


def test_x38_other_reference_never_uses_meeting_anchor():
    request = make_request(modules=("action_items",), transcript_text="Sau khi có dữ liệu, tôi sẽ gửi ghi chú sau 3 ngày.")
    response, _ = exchange(request, candidate_for(base_action("sau 3 ngày")), checks_for(reference="other_reference"))
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["raw_due_expression"] == "sau 3 ngày" and item["due_date"] is None
    assert item["due_date_resolution"]["status"] == "unresolved"
    assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]
    assert item["review_reasons"] == ["owner_unconfirmed", "temporal_unresolved"]


def test_e06_range_preserves_ordered_owner_review_reasons():
    request = make_request(modules=("action_items",), transcript_text="Tôi sẽ gửi ghi chú tuần sau.")
    response, _ = exchange(request, candidate_for(base_action("tuần sau")), checks_for())
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert item["due_date"] is None and item["needs_review"]
    assert (item["due_date_resolution"]["start_date"], item["due_date_resolution"]["end_date"]) == ("2026-10-12", "2026-10-18")
    assert item["review_reasons"] == ["owner_unconfirmed", "date_range_needs_confirmation"]


@pytest.mark.parametrize(("case_id", "raw", "day", "month", "year"), [
    ("P10", "ngày 12", None, 12, 2026),
    ("X57", "tháng 12 năm 2026", 15, None, None),
], ids=["P10", "X57"])
def test_supported_context_completes_only_missing_components(case_id, raw, day, month, year):
    request = make_request(modules=("action_items",), transcript_text=f"Tôi sẽ gửi ghi chú {raw}; lịch xác nhận ngày 15 tháng 12 năm 2026." if case_id == "X57" else "Tôi sẽ gửi ghi chú ngày 12 tháng 12 năm 2026.")
    action = base_action(raw)
    action["temporal_context_candidate"] = {"day": day, "month": month, "year": year, "source_segment_ids": ["seg-a1"]}
    checks = checks_for(reference="unknown", orientation="unknown") + [verdict("actions[0].temporal_context")]
    response, _ = exchange(request, candidate_for(action), checks)
    assert response.status_code == 200, response.text
    item = response.json()["modules"]["action_items"][0]
    assert item["due_date"] == ("2026-12-12" if case_id == "P10" else "2026-12-15")
    assert item["due_date_resolution"]["source_segment_ids"] == ["seg-a1"]
    assert item["due_date_resolution"]["needs_review"] is False


def test_x18_deadlines_remain_bound_to_each_task():
    request = make_request(modules=("action_items",), transcript_text="Tôi gửi ghi chú ngày 2026-12-15 và gửi báo cáo ngày 2026-12-20.")
    first, second = base_action("2026-12-15"), base_action("2026-12-20")
    second["task"] = "Gửi báo cáo"
    checks = [verdict("actions[0].task"), verdict("actions[0].raw_due_expression", reference="unknown", orientation="unknown"),
              verdict("actions[1].task"), verdict("actions[1].raw_due_expression", reference="unknown", orientation="unknown")]
    response, _ = exchange(request, {"meeting_summary": None, "action_items": [first, second]}, checks)
    assert response.status_code == 200
    assert [(a["task"], a["due_date"]) for a in response.json()["modules"]["action_items"]] == [("Gửi ghi chú", "2026-12-15"), ("Gửi báo cáo", "2026-12-20")]


def test_e11_invalid_timezone_rejected_before_resolver_and_provider():
    from app.main import create_app
    from app.services.factory import create_verified_extraction_service
    from app.services.temporal_resolver import TemporalResolver
    from test_verified_extraction_service import PipelineTestClient, ScriptedProvider, make_settings, post
    class CountingResolver(TemporalResolver):
        def __init__(self): self.calls = 0
        def resolve(self, value):
            self.calls += 1
            return super().resolve(value)
    request = make_request(modules=("action_items",), transcript_text="Tôi sẽ gửi ghi chú thứ Sáu này.")
    request["meeting"]["timezone"] = "UTC+7"
    provider, settings, resolver = ScriptedProvider([]), make_settings(), CountingResolver()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    service._temporal_processor._resolver = resolver
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = post(client, request)
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert not provider.requests and resolver.calls == 0


def test_x51_missing_temporal_metadata_fails_before_evidence():
    from app.main import create_app
    from app.services.factory import create_verified_extraction_service
    from test_verified_extraction_service import PipelineTestClient, ScriptedProvider, make_settings, post, result
    import json
    request = make_request(modules=("action_items",), transcript_text="Tôi gửi ghi chú hạn 2026-12-15.")
    action = base_action("2026-12-15")
    del action["temporal_source_segment_ids"]
    provider, settings = ScriptedProvider([result(json.dumps(candidate_for(action)))]), make_settings()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = post(client, request)
    assert response.json()["code"] == "INVALID_STRUCTURED_OUTPUT"
    assert len(provider.requests) == 1


def test_x52_shared_resolver_recomputes_range_without_provider_calls():
    import json
    from app.main import create_app
    from app.services.factory import create_verified_extraction_service
    from app.services.temporal_resolver import TemporalResolver
    from test_verified_extraction_service import PipelineTestClient, ScriptedProvider, make_settings, post, result
    class CountingResolver(TemporalResolver):
        def __init__(self): self.calls = 0
        def resolve(self, value):
            self.calls += 1
            return super().resolve(value)
    request = make_request(modules=("action_items",), transcript_text="Tôi sẽ gửi ghi chú tuần sau.")
    provider = ScriptedProvider([result(json.dumps(candidate_for(base_action("tuần sau")))), result(json.dumps({"checks": checks_for()}))])
    settings, resolver = make_settings(), CountingResolver()
    service = create_verified_extraction_service(settings, provider=provider, provider_name="offline-test-provider")
    service._temporal_processor._resolver = resolver
    assert service._response_builder._temporal_processor is service._temporal_processor
    with PipelineTestClient(create_app(settings=settings, extraction_service=service)) as client:
        response = post(client, request)
    assert response.status_code == 200
    item = response.json()["modules"]["action_items"][0]
    assert (item["due_date_resolution"]["start_date"], item["due_date_resolution"]["end_date"]) == ("2026-10-12", "2026-10-18")
    assert "date_range_needs_confirmation" in item["review_reasons"]
    assert resolver.calls >= 2 and len(provider.requests) == 2
