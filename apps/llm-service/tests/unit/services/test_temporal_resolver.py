from datetime import date

import pytest

from app.services.temporal_resolver import TemporalInput, TemporalResolver


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2026-12-15", "2026-12-15"),
        ("vào 2026-12-15", "2026-12-15"),
        ("không muộn hơn 2026-12-15", "2026-12-15"),
        ("thứ Sáu này", "2026-10-09"),
        ("thứ Sáu tới", "2026-10-16"),
        ("ngày mai", "2026-10-10"),
    ],
)
def test_exact_dates(expression, expected):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "Asia/Ho_Chi_Minh", ("SEG-0002",)))
    assert result.status == "exact_date"
    assert result.resolved_date.isoformat() == expected
    assert result.start_date is None and result.end_date is None
    assert result.needs_review is False
    assert result.source_segment_ids == ["SEG-0002"]


@pytest.mark.parametrize(
    ("expression", "status", "first", "last"),
    [
        ("tuần sau", "date_range", "2026-10-12", "2026-10-18"),
        ("cuối tháng", "date_range", "2026-10-27", "2026-10-31"),
        ("within 0 days", "date_range", "2026-10-09", "2026-10-09"),
        ("từ 2026-12-01 đến 2026-12-03", "date_range", "2026-12-01", "2026-12-03"),
        ("từ 2026-12-03 đến 2026-12-01", "unresolved", None, None),
        ("không phải 2026-12-15", "unresolved", None, None),
        ("03/04/2026", "unresolved", None, None),
        ("2026-02-31", "unresolved", None, None),
        ("in 365001 days", "unresolved", None, None),
    ],
)
def test_ranges_and_rejections(expression, status, first, last):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "Asia/Ho_Chi_Minh", ("SEG-0002",)))
    assert result.status == status
    assert result.resolved_date is None
    assert (result.start_date.isoformat() if result.start_date else None) == first
    assert (result.end_date.isoformat() if result.end_date else None) == last
    assert result.needs_review is True
    assert result.source_segment_ids == ["SEG-0002"]


def test_context_evidence_follows_transcript_order_and_deduplicates():
    from app.services.temporal_resolver import VerifiedTemporalContext

    context = VerifiedTemporalContext("ctx", "due", "target", "request", "revision", None, 12, 2026, ("earlier", "shared"))
    value = TemporalInput("ngày 15", date(2026, 10, 9), "UTC", ("shared", "later"), context,
                          request_id="request", transcript_revision_id="revision", target_id="target",
                          temporal_claim_id="due", context_claim_id="ctx",
                          evidence_order=("earlier", "shared", "later"))
    result = TemporalResolver().resolve(value)
    assert result.resolved_date == date(2026, 12, 15)
    assert result.source_segment_ids == ["earlier", "shared", "later"]


@pytest.mark.parametrize("field", ["request_id", "transcript_revision_id", "target_id", "temporal_claim_id", "context_claim_id"])
def test_context_identity_mismatch_fails_closed(field):
    from app.services.temporal_resolver import VerifiedTemporalContext

    context = VerifiedTemporalContext("ctx", "due", "target", "request", "revision", None, 12, 2026, ("ctx-source",))
    identities = dict(request_id="request", transcript_revision_id="revision", target_id="target", temporal_claim_id="due", context_claim_id="ctx")
    identities[field] = "other"
    with pytest.raises(ValueError):
        TemporalInput("ngày 15", date(2026, 10, 9), "UTC", ("expression-source",), context,
                      evidence_order=("ctx-source", "expression-source"), **identities)


@pytest.mark.parametrize("wrapper", ["vào", "hạn", "by", "due on", "không muộn hơn", "chậm nhất", "no later than"])
def test_iso_wrappers(wrapper):
    result = TemporalResolver().resolve(TemporalInput(f"{wrapper} 2026-12-15", date(2026, 11, 23), "Asia/Ho_Chi_Minh", ("SEG-0002",)))
    assert result.status == "exact_date"
    assert result.resolved_date == date(2026, 12, 15)
    assert result.needs_review is False
    assert result.source_segment_ids == ["SEG-0002"]


@pytest.mark.parametrize("weekday", ["thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])
def test_all_weekdays_on_matching_anchor(weekday):
    from datetime import timedelta
    names = ["thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    anchor = date(2026, 10, 5) + timedelta(days=names.index(weekday) % 7)
    variants = [(weekday, anchor + timedelta(days=7))]
    if weekday.startswith("thứ") or weekday == "chủ nhật":
        variants += [(f"{weekday} này", anchor), (f"{weekday} tới", anchor + timedelta(days=7)), (f"{weekday} tuần sau", anchor + timedelta(days=7))]
    else:
        variants += [(f"this {weekday}", anchor), (f"upcoming {weekday}", anchor + timedelta(days=7)), (f"next {weekday}", anchor + timedelta(days=7))]
    for expression, expected in variants:
        result = TemporalResolver().resolve(TemporalInput(expression, anchor, "UTC", ("seg",)))
        assert result.status == "exact_date" and result.resolved_date == expected
        assert result.needs_review is False and result.source_segment_ids == ["seg"]


@pytest.mark.parametrize(("expression", "anchor", "status", "first", "last"), [
    ("ngày 29 tháng 2 năm 2024", date(2026, 1, 1), "exact_date", "2024-02-29", None),
    ("December 15, 2026", date(2026, 1, 1), "exact_date", "2026-12-15", None),
    ("15 December 2026", date(2026, 1, 1), "exact_date", "2026-12-15", None),
    ("cuối tháng", date(2024, 2, 10), "date_range", "2024-02-25", "2024-02-29"),
    ("cuối tháng", date(2025, 2, 10), "date_range", "2025-02-24", "2025-02-28"),
    ("cuối tháng sau", date(2026, 12, 10), "date_range", "2027-01-27", "2027-01-31"),
    ("this week", date(2027, 1, 1), "date_range", "2026-12-28", "2027-01-03"),
    ("từ ngày 1 đến ngày 2 tháng 12 năm 2026", date(2026, 1, 1), "date_range", "2026-12-01", "2026-12-02"),
    ("from December 1 to January 2, 2026", date(2026, 1, 1), "unresolved", None, None),
    ("in 365000 days", date(2026, 1, 1), "exact_date", "3025-05-04", None),
    ("hôm qua", date.min, "unresolved", None, None),
    ("tomorrow", date.max, "unresolved", None, None),
])
def test_calendar_boundaries(expression, anchor, status, first, last):
    result = TemporalResolver().resolve(TemporalInput(expression, anchor, "UTC", ("seg",)))
    assert result.status == status
    assert (result.resolved_date.isoformat() if result.resolved_date else result.start_date.isoformat() if result.start_date else None) == first
    assert (result.end_date.isoformat() if result.end_date else None) == last
    assert result.needs_review == (status != "exact_date")
    assert result.source_segment_ids == ["seg"]


def test_case_008_resolver_regression():
    import json
    from pathlib import Path
    path = Path(__file__).parents[3] / "evaluation/datasets/llm-03.7-evaluation/cases/case-008/llm-request.json"
    request = json.loads(path.read_text())
    assert "vào 2026-12-15" in request["transcript"]["segments"][1]["text"]
    result = TemporalResolver().resolve(TemporalInput("vào 2026-12-15", date.fromisoformat(request["meeting"]["anchor_date"]), request["meeting"]["timezone"], ("SEG-0002", "SEG-0003")))
    assert result.status == "exact_date" and result.resolved_date == date(2026, 12, 15)
    assert result.needs_review is False and result.source_segment_ids == ["SEG-0002", "SEG-0003"]


def _context(**changes):
    from app.services.temporal_resolver import VerifiedTemporalContext
    values = dict(context_claim_id="ctx", temporal_claim_id="due", target_id="target", request_id="request", transcript_revision_id="revision", day=None, month=12, year=2026, source_segment_ids=("ctx-source",))
    values.update(changes)
    return VerifiedTemporalContext(**values)


def _with_context(expression, context, order=("ctx-source", "expression-source")):
    return TemporalInput(expression, date(2026, 10, 9), "UTC", ("expression-source",), context,
                         request_id="request", transcript_revision_id="revision", target_id="target", temporal_claim_id="due", context_claim_id="ctx", evidence_order=order)


@pytest.mark.parametrize(("expression", "context", "expected"), [
    ("ngày 15", _context(), date(2026, 12, 15)),
    ("15 tháng 12", _context(month=None), date(2026, 12, 15)),
    ("tháng 12 năm 2026", _context(day=15, month=None, year=None), date(2026, 12, 15)),
    ("December 2026", _context(day=15), date(2026, 12, 15)),
    ("15 tháng 11", _context(), None),
    ("ngày 15", _context(year=None), None),
])
def test_verified_context_completion(expression, context, expected):
    result = TemporalResolver().resolve(_with_context(expression, context))
    assert result.resolved_date == expected
    assert result.status == ("exact_date" if expected else "unresolved")
    assert result.source_segment_ids == (["ctx-source", "expression-source"] if expected else ["expression-source"])
    assert result.needs_review is (expected is None)


@pytest.mark.parametrize("order", [("ctx-source",), ("ctx-source", "expression-source", "extra"), ("ctx-source", "ctx-source", "expression-source")])
def test_invalid_evidence_order_rejected(order):
    with pytest.raises(ValueError):
        _with_context("ngày 15", _context(), order)


@pytest.mark.parametrize("changes", [{"day": True}, {"month": 13}, {"year": 0}, {"verification_status": "uncertain"}, {"source_segment_ids": ()}])
def test_invalid_context_rejected(changes):
    with pytest.raises(ValueError):
        _context(**changes)


@pytest.mark.parametrize("expression", ["in -1 days", "in 1.5 days", "in 999999999999999999999 days", "x 2026-12-15", "không cần trước 2026-12-15", "2026-12-15 hoặc 2026-12-20", "từ 2026-02-30 đến 2026-03-01", "sau khi có dữ liệu", "ngày 15"])
def test_unresolved_grammar(expression):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "UTC", ("seg",)))
    assert result.status == "unresolved"
    assert result.resolved_date is None and result.start_date is None and result.end_date is None
    assert result.needs_review and result.source_segment_ids == ["seg"]


def test_normalization_preserves_input():
    import unicodedata
    raw = unicodedata.normalize("NFD", "  VÀO   2026-12-15  ")
    value = TemporalInput(raw, date(2026, 1, 1), "UTC", ("seg",))
    result = TemporalResolver().resolve(value)
    assert result.resolved_date == date(2026, 12, 15)
    assert value.raw_expression == raw


def test_context_range_preserves_ordered_sources():
    result = TemporalResolver().resolve(_with_context("từ ngày 12 đến ngày 15", _context()))
    assert result.status == "date_range"
    assert result.start_date == date(2026, 12, 12) and result.end_date == date(2026, 12, 15)
    assert result.needs_review and result.source_segment_ids == ["ctx-source", "expression-source"]


@pytest.mark.parametrize("expression", ["this thứ sáu", "friday này", "next thứ sáu", "friday tuần sau"])
def test_mixed_language_weekday_grammar_is_unresolved(expression):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "UTC", ("seg",)))
    assert result.status == "unresolved"


def test_context_range_conflicting_day_is_unresolved():
    result = TemporalResolver().resolve(_with_context("từ ngày 12 đến ngày 15", _context(day=10)))
    assert result.status == "unresolved"
    assert result.source_segment_ids == ["expression-source"]


@pytest.mark.parametrize(("expression", "expected"), [
    ("hôm nay", "2026-10-09"), ("today", "2026-10-09"),
    ("ngày kia", "2026-10-11"), ("the day after tomorrow", "2026-10-11"),
    ("hôm qua", "2026-10-08"), ("yesterday", "2026-10-08"),
    ("hôm kia", "2026-10-07"), ("the day before yesterday", "2026-10-07"),
    ("sau 3 ngày", "2026-10-12"), ("in 3 days", "2026-10-12"),
    ("3 ngày trước", "2026-10-06"), ("3 days ago", "2026-10-06"),
])
def test_relative_offsets(expression, expected):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "UTC", ("seg",)))
    assert result.status == "exact_date" and result.resolved_date.isoformat() == expected
    assert result.start_date is None and result.end_date is None and not result.needs_review
    assert result.source_segment_ids == ["seg"]


@pytest.mark.parametrize(("expression", "first", "last"), [
    ("từ 2026-12-15 đến 2026-12-15", "2026-12-15", "2026-12-15"),
    ("from December 1 to December 15, 2026", "2026-12-01", "2026-12-15"),
    ("trong vòng 3 ngày", "2026-10-09", "2026-10-12"),
])
def test_additional_ranges(expression, first, last):
    result = TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "UTC", ("seg",)))
    assert result.status == "date_range" and result.resolved_date is None
    assert result.start_date.isoformat() == first and result.end_date.isoformat() == last
    assert result.needs_review and result.source_segment_ids == ["seg"]


def test_context_claim_must_be_distinct_from_temporal_claim():
    with pytest.raises(ValueError):
        _context(context_claim_id="due")


@pytest.mark.parametrize(("test_id", "expression", "anchor", "status", "dates"), [
    ('P01', '2026-12-15', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('P02', 'vào 2026-12-15', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('P03', 'ngày 15 tháng 12 năm 2026', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('P04', 'December 15, 2026', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('P05', 'thứ Sáu này', '2026-10-05', 'exact_date', ['2026-10-09']),
    ('P06', 'tuần này', '2026-10-05', 'date_range', ['2026-10-05', '2026-10-11']),
    ('P07', 'tuần sau', '2026-10-05', 'date_range', ['2026-10-12', '2026-10-18']),
    ('P08', 'cuối tháng', '2026-10-05', 'date_range', ['2026-10-27', '2026-10-31']),
    ('P09', 'cuối tháng sau', '2026-10-05', 'date_range', ['2026-11-26', '2026-11-30']),
    ('B01', 'thứ Sáu này', '2026-10-09', 'exact_date', ['2026-10-09']),
    ('B02', 'thứ Sáu này', '2026-01-31', 'exact_date', ['2026-02-06']),
    ('B03', 'thứ Sáu này', '2026-12-31', 'exact_date', ['2027-01-01']),
    ('B04', 'tuần này', '2026-01-01', 'date_range', ['2025-12-29', '2026-01-04']),
    ('B05', 'tuần sau', '2026-12-30', 'date_range', ['2027-01-04', '2027-01-10']),
    ('B06', 'cuối tháng', '2024-02-20', 'date_range', ['2024-02-25', '2024-02-29']),
    ('B07', 'cuối tháng', '2025-02-20', 'date_range', ['2025-02-24', '2025-02-28']),
    ('B08', '2024-02-29', '2024-02-01', 'exact_date', ['2024-02-29']),
    ('B09', 'cuối tháng sau', '2026-12-20', 'date_range', ['2027-01-27', '2027-01-31']),
    ('B10', '2026-02-29', '2026-02-01', 'unresolved', []),
    ('N01', '30/02/2026', '2026-10-05', 'unresolved', []),
    ('N02', 'ngày 12', '2026-10-05', 'unresolved', []),
    ('N03', '15 tháng 12', '2026-10-05', 'unresolved', []),
    ('N04', 'thứ Sáu hoặc thứ Hai', '2026-10-05', 'unresolved', []),
    ('N05', 'cuối tuần', '2026-10-05', 'unresolved', []),
    ('N09', 'sau khi có dữ liệu', '2026-10-05', 'unresolved', []),
    ('X01', 'thứ Sáu tới', '2026-10-09', 'exact_date', ['2026-10-16']),
    ('X02', 'thứ Sáu', '2026-10-09', 'exact_date', ['2026-10-16']),
    ('X03', 'thứ Sáu tuần sau', '2026-10-09', 'exact_date', ['2026-10-16']),
    ('X04', 'upcoming Friday', '2026-10-10', 'exact_date', ['2026-10-16']),
    ('X05', 'Friday', '2026-12-31', 'exact_date', ['2027-01-01']),
    ('X08', 'ngày 15', '2026-10-05', 'unresolved', []),
    ('X25', 'hôm nay', '2026-10-05', 'exact_date', ['2026-10-05']),
    ('X26', 'tomorrow', '2026-10-05', 'exact_date', ['2026-10-06']),
    ('X27', 'ngày kia', '2026-10-05', 'exact_date', ['2026-10-07']),
    ('X28', 'yesterday', '2026-10-05', 'exact_date', ['2026-10-04']),
    ('X29', 'hôm kia', '2026-10-05', 'exact_date', ['2026-10-03']),
    ('X30', 'sau 3 ngày', '2026-10-05', 'exact_date', ['2026-10-08']),
    ('X31', '3 days ago', '2026-10-05', 'exact_date', ['2026-10-02']),
    ('X32', 'trong vòng 3 ngày', '2026-10-05', 'date_range', ['2026-10-05', '2026-10-08']),
    ('X33', 'in 0 days', '2026-10-05', 'exact_date', ['2026-10-05']),
    ('X34', 'within 0 days', '2026-10-05', 'date_range', ['2026-10-05', '2026-10-05']),
    ('X35', 'in -3 days', '2026-10-05', 'unresolved', []),
    ('X36', 'in 365001 days', '2026-10-05', 'unresolved', []),
    ('X37', 'tomorrow', '9999-12-31', 'unresolved', []),
    ('X39', 'từ ngày 10 đến ngày 15 tháng 12 năm 2026', '2026-10-05', 'date_range', ['2026-12-10', '2026-12-15']),
    ('X40', 'từ 2026-12-10 đến 2026-12-15', '2026-10-05', 'date_range', ['2026-12-10', '2026-12-15']),
    ('X41', 'from December 10 to December 15, 2026', '2026-10-05', 'date_range', ['2026-12-10', '2026-12-15']),
    ('X42', 'từ 2026-12-15 đến 2026-12-10', '2026-10-05', 'unresolved', []),
    ('X43', 'từ 2026-02-30 đến 2026-03-05', '2026-10-05', 'unresolved', []),
    ('X44', '2026-12-10 hoặc 2026-12-15', '2026-10-05', 'unresolved', []),
    ('X46', 'deadline 2026-12-15 extra', '2026-10-05', 'unresolved', []),
    ('X48', '15 tháng 12 năm 2026', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('X49', '15 December 2026', '2026-10-05', 'exact_date', ['2026-12-15']),
    ('X54', 'khoảng cuối tháng', '2026-10-05', 'unresolved', []),
    ('X55', 'tuần này', '2026-10-07', 'date_range', ['2026-10-05', '2026-10-11']),
    ('X56', 'tuần sau', '2026-10-07', 'date_range', ['2026-10-12', '2026-10-18']),
 ], ids=['P01', 'P02', 'P03', 'P04', 'P05', 'P06', 'P07', 'P08', 'P09', 'B01', 'B02', 'B03', 'B04', 'B05', 'B06', 'B07', 'B08', 'B09', 'B10', 'N01', 'N02', 'N03', 'N04', 'N05', 'N09', 'X01', 'X02', 'X03', 'X04', 'X05', 'X08', 'X25', 'X26', 'X27', 'X28', 'X29', 'X30', 'X31', 'X32', 'X33', 'X34', 'X35', 'X36', 'X37', 'X39', 'X40', 'X41', 'X42', 'X43', 'X44', 'X46', 'X48', 'X49', 'X54', 'X55', 'X56'])
def test_matrix_resolver_cases(test_id, expression, anchor, status, dates):
    result = TemporalResolver().resolve(TemporalInput(expression, date.fromisoformat(anchor), "Asia/Ho_Chi_Minh", ("seg",)))
    assert result.status == status
    assert (result.resolved_date.isoformat() if result.resolved_date else None) == (dates[0] if status == "exact_date" else None)
    assert (result.start_date.isoformat() if result.start_date else None) == (dates[0] if status == "date_range" else None)
    assert (result.end_date.isoformat() if result.end_date else None) == (dates[1] if status == "date_range" else None)
    assert result.needs_review == (status != "exact_date")
    assert result.source_segment_ids == ["seg"]


def test_matrix_p10():
    result = TemporalResolver().resolve(_with_context("ngày 12", _context()))
    assert result.status == "exact_date" and result.resolved_date == date(2026, 12, 12)
    assert result.needs_review is False and result.source_segment_ids == ["ctx-source", "expression-source"]


def test_matrix_e07():
    resolver = TemporalResolver()
    for anchor, expected in [(date(2026, 10, 5), date(2026, 10, 9)), (date(2026, 10, 10), date(2026, 10, 16))]:
        result = resolver.resolve(TemporalInput("thứ Sáu này", anchor, "Asia/Ho_Chi_Minh", ("seg",)))
        assert result.status == "exact_date" and result.resolved_date == expected
        assert result.needs_review is False and result.source_segment_ids == ["seg"]


def test_temporal_internal_representations_hide_meeting_data():
    from app.services.temporal_resolver import VerifiedTemporalContext

    context = VerifiedTemporalContext(
        "private-context-claim", "private-temporal-claim", "private-target",
        "private-request", "private-revision", 17, 11, 2047, ("private-context-source",),
    )
    value = TemporalInput(
        "ngày 17", date(2046, 10, 9), "Asia/Ho_Chi_Minh", ("private-expression-source",), context,
        request_id="private-request", transcript_revision_id="private-revision",
        target_id="private-target", temporal_claim_id="private-temporal-claim",
        context_claim_id="private-context-claim",
        evidence_order=("private-context-source", "private-expression-source"),
    )
    for representation in (repr(value), repr(context)):
        for secret in ("private-", "ngày 17", "2047", "2046", "Ho_Chi_Minh", "day=17", "month=11"):
            assert secret not in representation
    assert TemporalResolver().resolve(value).resolved_date == date(2047, 11, 17)
