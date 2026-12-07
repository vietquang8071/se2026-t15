import pytest

from app.services.temporal_grammar import recognize_temporal_expression


@pytest.mark.parametrize(("expression", "family"), [
    ("vào 2026-12-15", "absolute_date"), ("ngày 15 tháng 12 năm 2026", "absolute_date"),
    ("December 15, 2026", "absolute_date"), ("từ 2026-12-01 đến 2026-12-15", "absolute_range"),
    ("thứ Sáu này", "weekday"), ("this Friday", "weekday"), ("tuần sau", "week_range"),
    ("end of next month", "month_end"), ("hôm qua", "relative_day"), ("in 3 days", "relative_day"),
    ("within 3 days", "within_days"), ("ngày 15", "partial_date"),
    ("từ ngày 10 đến ngày 15", "context_range"), ("not 2026-12-15", "unknown"),
    ("this thứ sáu", "unknown"), ("2026-02-31", "absolute_date"),
])
def test_expression_families(expression, family):
    assert recognize_temporal_expression(expression).family == family


def test_normalization_and_full_match():
    import unicodedata
    raw = unicodedata.normalize("NFD", "  VÀO   2026-12-15  ")
    match = recognize_temporal_expression(raw)
    assert match.family == "absolute_date" and match.normalized == "vào 2026-12-15"
    assert recognize_temporal_expression("trước 2026-12-15 thêm").family == "unknown"


def test_resolver_uses_shared_recognizer(monkeypatch):
    from datetime import date
    from app.services import temporal_resolver
    from app.services.temporal_grammar import recognize_temporal_expression

    calls = []
    def fake(raw):
        calls.append(raw)
        return recognize_temporal_expression("unsupported")
    monkeypatch.setattr(temporal_resolver, "recognize_temporal_expression", fake)
    result = temporal_resolver.TemporalResolver().resolve(temporal_resolver.TemporalInput("2026-12-15", date(2026, 10, 9), "UTC", ("seg",)))
    assert calls == ["2026-12-15"]
    assert result.status == "unresolved"
