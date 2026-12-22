"""Finite, shared recognition of temporal expressions; no calendar arithmetic."""

import re
import unicodedata
from dataclasses import dataclass, field
from types import MappingProxyType

MONTHS = MappingProxyType(dict(zip(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"), range(1, 13))))
_WEEKDAYS = dict(zip(("thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật"), range(7)))
_WEEKDAYS.update(dict(zip(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"), range(7))))
_MONTH = "|".join(MONTHS)
_ISO = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_PATTERNS = (
    ("iso", "absolute_date", rf"(?:(?:vào|hạn|by|due on|không muộn hơn|chậm nhất|no later than) )?({_ISO})"),
    ("vi_date", "absolute_date", r"(?:ngày )?([0-9]{1,2}) tháng ([0-9]{1,2}) năm ([0-9]{4})"),
    ("en_month_first", "absolute_date", rf"({_MONTH}) ([0-9]{{1,2}}), ([0-9]{{4}})"),
    ("en_day_first", "absolute_date", rf"([0-9]{{1,2}}) ({_MONTH}) ([0-9]{{4}})"),
    ("iso_range", "absolute_range", rf"(?:lịch )?từ ({_ISO}) đến ({_ISO})"),
    ("vi_range", "absolute_range", r"từ ngày ([0-9]{1,2}) đến ngày ([0-9]{1,2}) tháng ([0-9]{1,2}) năm ([0-9]{4})"),
    ("en_range", "absolute_range", rf"from ({_MONTH}) ([0-9]{{1,2}}) to ({_MONTH}) ([0-9]{{1,2}}), ([0-9]{{4}})"),
    ("numeric_offset", "relative_day", r"(?:sau ([0-9]{1,6}) ngày|in ([0-9]{1,6}) days|([0-9]{1,6}) ngày trước|([0-9]{1,6}) days ago|trong vòng ([0-9]{1,6}) ngày(?: tính từ hôm nay)?|within ([0-9]{1,6}) days)"),
    ("partial_day", "partial_date", r"ngày ([0-9]{1,2})"),
    ("partial_day_month", "partial_date", r"([0-9]{1,2}) tháng ([0-9]{1,2})"),
    ("partial_month_year", "partial_date", r"tháng ([0-9]{1,2}) năm ([0-9]{4})"),
    ("partial_en_month_year", "partial_date", rf"({_MONTH}) ([0-9]{{4}})"),
    ("context_range", "context_range", r"từ ngày ([0-9]{1,2}) đến ngày ([0-9]{1,2})"),
)
_WEEK_RANGES = {"tuần này", "this week", "tuần sau", "next week"}
_MONTH_ENDS = {"cuối tháng", "end of this month", "cuối tháng sau", "end of next month"}
_DAY_OFFSETS = MappingProxyType({"hôm nay": 0, "today": 0, "ngày mai": 1, "tomorrow": 1, "ngày kia": 2, "the day after tomorrow": 2, "hôm qua": -1, "yesterday": -1, "hôm kia": -2, "the day before yesterday": -2})


@dataclass(frozen=True, slots=True)
class TemporalGrammarMatch:
    family: str
    kind: str
    normalized: str = field(repr=False)
    groups: tuple[str | None, ...] = field(default=(), repr=False)
    weekday: int | None = field(default=None, repr=False)
    weekday_mode: str | None = field(default=None, repr=False)


def recognize_temporal_expression(raw_expression: str) -> TemporalGrammarMatch:
    if not isinstance(raw_expression, str):
        raise ValueError("Temporal expression must be a string.")
    value = " ".join(unicodedata.normalize("NFC", raw_expression).casefold().split())
    if value in ("hạn ngày mai", "hạn tuần sau", "hạn cuối tháng"):
        value = value.removeprefix("hạn ")
    for kind, family, pattern in _PATTERNS:
        match = re.fullmatch(pattern, value)
        if match:
            if kind == "numeric_offset" and (match.group(5) is not None or match.group(6) is not None):
                family = "within_days"
            return TemporalGrammarMatch(family, kind, value, (match.group(0), *match.groups()))
    if value in _WEEK_RANGES:
        return TemporalGrammarMatch("week_range", "week_range", value)
    if value in _MONTH_ENDS:
        return TemporalGrammarMatch("month_end", "month_end", value)
    if value in _DAY_OFFSETS:
        return TemporalGrammarMatch("relative_day", "fixed_offset", value)
    for weekday, target in _WEEKDAYS.items():
        if weekday.startswith("thứ ") or weekday == "chủ nhật":
            variants = {weekday: "bare", f"{weekday} này": "inclusive", f"{weekday} tới": "future", f"{weekday} tuần sau": "next_week"}
        else:
            variants = {weekday: "bare", f"this {weekday}": "inclusive", f"upcoming {weekday}": "future", f"next {weekday}": "next_week"}
        if value in variants:
            return TemporalGrammarMatch("weekday", "weekday", value, weekday=target, weekday_mode=variants[value])
    return TemporalGrammarMatch("unknown", "unknown", value)
