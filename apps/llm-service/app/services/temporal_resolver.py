"""Pure calendar resolution for already verified temporal claims."""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.schemas.temporal import TemporalResolution


def _ids(ids: tuple[str, ...]) -> None:
    if (not isinstance(ids, tuple) or not ids or any(
        not isinstance(value, str) or not value.strip() or len(value) > 128 for value in ids
    ) or len(ids) != len(set(ids))):
        raise ValueError("Source IDs must be a nonempty unique tuple of valid IDs.")


@dataclass(frozen=True, slots=True)
class VerifiedTemporalContext:
    context_claim_id: str = field(repr=False)
    temporal_claim_id: str = field(repr=False)
    target_id: str = field(repr=False)
    request_id: str = field(repr=False)
    transcript_revision_id: str = field(repr=False)
    day: int | None = field(repr=False)
    month: int | None = field(repr=False)
    year: int | None = field(repr=False)
    source_segment_ids: tuple[str, ...] = field(repr=False)
    verification_status: str = "supported"

    def __post_init__(self) -> None:
        for value in (self.context_claim_id, self.temporal_claim_id, self.target_id, self.request_id, self.transcript_revision_id):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Context identity must be nonempty.")
        for value, limit in ((self.day, 31), (self.month, 12), (self.year, 9999)):
            if value is not None and (type(value) is not int or not 1 <= value <= limit):
                raise ValueError("Invalid context component.")
        if self.context_claim_id == self.temporal_claim_id:
            raise ValueError("Context and temporal claims must be distinct.")
        if self.verification_status != "supported":
            raise ValueError("Context must be supported.")
        _ids(self.source_segment_ids)


@dataclass(frozen=True, slots=True)
class TemporalInput:
    raw_expression: str = field(repr=False)
    anchor_date: date = field(repr=False)
    timezone: str = field(repr=False)
    source_segment_ids: tuple[str, ...] = field(repr=False)
    verified_context: VerifiedTemporalContext | None = field(default=None, repr=False)
    request_id: str | None = field(default=None, repr=False)
    transcript_revision_id: str | None = field(default=None, repr=False)
    target_id: str | None = field(default=None, repr=False)
    temporal_claim_id: str | None = field(default=None, repr=False)
    context_claim_id: str | None = field(default=None, repr=False)
    evidence_order: tuple[str, ...] | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.raw_expression, str) or not self.raw_expression.strip():
            raise ValueError("Expression must be nonempty.")
        if type(self.anchor_date) is not date:
            raise ValueError("Anchor must be a civil date.")
        if not isinstance(self.timezone, str) or not self.timezone:
            raise ValueError("Timezone must be an IANA key.")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Timezone must be an IANA key.") from None
        _ids(self.source_segment_ids)
        if self.verified_context is not None and not isinstance(self.verified_context, VerifiedTemporalContext):
            raise ValueError("Invalid verified context.")
        if self.verified_context is not None:
            context = self.verified_context
            fields = ("request_id", "transcript_revision_id", "target_id", "temporal_claim_id", "context_claim_id")
            if any(getattr(self, field) != getattr(context, field) for field in fields):
                raise ValueError("Context identity does not match the temporal input.")
            _ids(self.evidence_order)
            if set(self.evidence_order) != set(self.source_segment_ids) | set(context.source_segment_ids):
                raise ValueError("Evidence order must contain exactly the expression and context sources.")


_MONTHS = dict(zip(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"), range(1, 13)))
_WEEKDAYS = dict(zip(("thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật"), range(7)))
_WEEKDAYS.update(dict(zip(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"), range(7))))
_MONTH = "|".join(_MONTHS)
_ISO = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"


class TemporalResolver:
    """Resolve approved finite grammars without consulting external state."""

    def resolve(self, temporal_input: TemporalInput) -> TemporalResolution:
        if not isinstance(temporal_input, TemporalInput):
            raise ValueError("Expected TemporalInput.")
        value = " ".join(unicodedata.normalize("NFC", temporal_input.raw_expression).casefold().split())
        anchor = temporal_input.anchor_date
        context = temporal_input.verified_context
        sources = temporal_input.source_segment_ids
        start = end = exact = None
        used_context = False
        try:
            match = re.fullmatch(rf"(?:(?:vào|hạn|by|due on|không muộn hơn|chậm nhất|no later than) )?({_ISO})", value)
            if match:
                exact = date.fromisoformat(match[1])
            elif match := re.fullmatch(r"(?:ngày )?([0-9]{1,2}) tháng ([0-9]{1,2}) năm ([0-9]{4})", value):
                exact = date(int(match[3]), int(match[2]), int(match[1]))
            elif match := re.fullmatch(rf"({_MONTH}) ([0-9]{{1,2}}), ([0-9]{{4}})", value):
                exact = date(int(match[3]), _MONTHS[match[1]], int(match[2]))
            elif match := re.fullmatch(rf"([0-9]{{1,2}}) ({_MONTH}) ([0-9]{{4}})", value):
                exact = date(int(match[3]), _MONTHS[match[2]], int(match[1]))
            elif match := re.fullmatch(rf"từ ({_ISO}) đến ({_ISO})", value):
                start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2])
            elif match := re.fullmatch(r"từ ngày ([0-9]{1,2}) đến ngày ([0-9]{1,2}) tháng ([0-9]{1,2}) năm ([0-9]{4})", value):
                start, end = date(int(match[4]), int(match[3]), int(match[1])), date(int(match[4]), int(match[3]), int(match[2]))
            elif match := re.fullmatch(rf"from ({_MONTH}) ([0-9]{{1,2}}) to ({_MONTH}) ([0-9]{{1,2}}), ([0-9]{{4}})", value):
                start, end = date(int(match[5]), _MONTHS[match[1]], int(match[2])), date(int(match[5]), _MONTHS[match[3]], int(match[4]))
            elif value in ("tuần này", "this week", "tuần sau", "next week"):
                start = anchor - timedelta(days=anchor.weekday()) + timedelta(days=7 if value in ("tuần sau", "next week") else 0)
                end = start + timedelta(days=6)
            elif value in ("cuối tháng", "end of this month", "cuối tháng sau", "end of next month"):
                year, month = anchor.year, anchor.month
                if value in ("cuối tháng sau", "end of next month"):
                    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
                end = date(year, month, calendar.monthrange(year, month)[1])
                start = end - timedelta(days=4)
            elif value in ("hôm nay", "today", "ngày mai", "tomorrow", "ngày kia", "the day after tomorrow", "hôm qua", "yesterday", "hôm kia", "the day before yesterday"):
                offsets = {"hôm nay": 0, "today": 0, "ngày mai": 1, "tomorrow": 1, "ngày kia": 2, "the day after tomorrow": 2, "hôm qua": -1, "yesterday": -1, "hôm kia": -2, "the day before yesterday": -2}
                exact = anchor + timedelta(days=offsets[value])
            elif match := re.fullmatch(r"(?:sau ([0-9]{1,6}) ngày|in ([0-9]{1,6}) days|([0-9]{1,6}) ngày trước|([0-9]{1,6}) days ago|trong vòng ([0-9]{1,6}) ngày|within ([0-9]{1,6}) days)", value):
                index, token = next((i, token) for i, token in enumerate(match.groups()) if token is not None)
                number = int(token)
                if number <= 365000:
                    result = anchor + timedelta(days=-number if index in (2, 3) else number)
                    if index in (4, 5):
                        start, end = anchor, result
                    else:
                        exact = result
            else:
                for weekday, target in _WEEKDAYS.items():
                    variants = (weekday, f"{weekday} này", f"{weekday} tới", f"{weekday} tuần sau") if weekday.startswith("thứ ") or weekday == "chủ nhật" else (weekday, f"this {weekday}", f"upcoming {weekday}", f"next {weekday}")
                    if value in variants:
                        delta = (target - anchor.weekday()) % 7
                        if value in (f"{weekday} tuần sau", f"next {weekday}"):
                            delta = 7 - anchor.weekday() + target
                        elif value not in (f"{weekday} này", f"this {weekday}") and delta == 0:
                            delta = 7
                        exact = anchor + timedelta(days=delta)
                        break
                else:
                    if context is not None:
                        components = None
                        if match := re.fullmatch(r"ngày ([0-9]{1,2})", value):
                            components = (int(match[1]), None, None)
                        elif match := re.fullmatch(r"([0-9]{1,2}) tháng ([0-9]{1,2})", value):
                            components = (int(match[1]), int(match[2]), None)
                        elif match := re.fullmatch(r"tháng ([0-9]{1,2}) năm ([0-9]{4})", value):
                            components = (None, int(match[1]), int(match[2]))
                        elif match := re.fullmatch(rf"({_MONTH}) ([0-9]{{4}})", value):
                            components = (None, _MONTHS[match[1]], int(match[2]))
                        elif match := re.fullmatch(r"từ ngày ([0-9]{1,2}) đến ngày ([0-9]{1,2})", value):
                            if context.month and context.year and (context.day is None or context.day == int(match[1]) == int(match[2])):
                                start = date(context.year, context.month, int(match[1]))
                                end = date(context.year, context.month, int(match[2]))
                                used_context = True
                        if components is not None:
                            given = (context.day, context.month, context.year)
                            if all(a is None or b is None or a == b for a, b in zip(components, given, strict=True)):
                                merged = tuple(a if a is not None else b for a, b in zip(components, given, strict=True))
                                if all(part is not None for part in merged):
                                    exact = date(merged[2], merged[1], merged[0])
                                    used_context = True
            if start is not None and end is not None and start > end:
                start = end = None
                used_context = False
        except (ValueError, OverflowError):
            exact = start = end = None
            used_context = False
        if used_context:
            sources = temporal_input.evidence_order
        status = "exact_date" if exact is not None else "date_range" if start is not None and end is not None else "unresolved"
        return TemporalResolution(status=status, resolved_date=exact.isoformat() if exact else None, start_date=start.isoformat() if start else None, end_date=end.isoformat() if end else None, needs_review=status != "exact_date", source_segment_ids=list(sources))
