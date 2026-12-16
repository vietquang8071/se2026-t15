"""Pure calendar resolution for already verified temporal claims."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.schemas.temporal import TemporalResolution
from app.services.temporal_grammar import MONTHS as _MONTHS, _DAY_OFFSETS, recognize_temporal_expression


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




class TemporalResolver:
    """Resolve approved finite grammars without consulting external state."""

    def resolve(
        self, temporal_input: TemporalInput, *, cited_date: date | None = None
    ) -> TemporalResolution:
        if not isinstance(temporal_input, TemporalInput):
            raise ValueError("Expected TemporalInput.")
        grammar = recognize_temporal_expression(temporal_input.raw_expression)
        value = grammar.normalized
        anchor = temporal_input.anchor_date
        context = cited_date or temporal_input.verified_context
        sources = temporal_input.source_segment_ids
        start = end = exact = None
        used_context = False
        try:
            if grammar.kind == "iso":
                match = grammar.groups
                exact = date.fromisoformat(match[1])
            elif grammar.kind == "vi_date":
                match = grammar.groups
                exact = date(int(match[3]), int(match[2]), int(match[1]))
            elif grammar.kind == "en_month_first":
                match = grammar.groups
                exact = date(int(match[3]), _MONTHS[match[1]], int(match[2]))
            elif grammar.kind == "en_day_first":
                match = grammar.groups
                exact = date(int(match[3]), _MONTHS[match[2]], int(match[1]))
            elif grammar.kind == "iso_range":
                match = grammar.groups
                start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2])
            elif grammar.kind == "vi_range":
                match = grammar.groups
                start, end = date(int(match[4]), int(match[3]), int(match[1])), date(int(match[4]), int(match[3]), int(match[2]))
            elif grammar.kind == "en_range":
                match = grammar.groups
                start, end = date(int(match[5]), _MONTHS[match[1]], int(match[2])), date(int(match[5]), _MONTHS[match[3]], int(match[4]))
            elif grammar.kind == "week_range":
                start = anchor - timedelta(days=anchor.weekday()) + timedelta(days=7 if value in ("tuần sau", "next week") else 0)
                end = start + timedelta(days=6)
            elif grammar.kind == "month_end":
                year, month = anchor.year, anchor.month
                if value in ("cuối tháng sau", "end of next month"):
                    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
                end = date(year, month, calendar.monthrange(year, month)[1])
                start = end - timedelta(days=4)
            elif grammar.kind == "fixed_offset":
                exact = anchor + timedelta(days=_DAY_OFFSETS[value])
            elif grammar.kind == "numeric_offset":
                match = grammar.groups
                index, token = next((i, token) for i, token in enumerate(match[1:]) if token is not None)
                number = int(token)
                if number <= 365000:
                    result = anchor + timedelta(days=-number if index in (2, 3) else number)
                    if index in (4, 5):
                        start, end = anchor, result
                    else:
                        exact = result
            elif grammar.kind == "weekday":
                target = grammar.weekday
                delta = (target - anchor.weekday()) % 7
                if grammar.weekday_mode == "next_week":
                    delta = 7 - anchor.weekday() + target
                elif grammar.weekday_mode != "inclusive" and delta == 0:
                    delta = 7
                exact = anchor + timedelta(days=delta)
            else:
                if context is not None:
                    components = None
                    if grammar.kind == "partial_day":
                        match = grammar.groups
                        components = (int(match[1]), None, None)
                    elif grammar.kind == "partial_day_month":
                        match = grammar.groups
                        components = (int(match[1]), int(match[2]), None)
                    elif grammar.kind == "partial_month_year":
                        match = grammar.groups
                        components = (None, int(match[1]), int(match[2]))
                    elif grammar.kind == "partial_en_month_year":
                        match = grammar.groups
                        components = (None, _MONTHS[match[1]], int(match[2]))
                    elif grammar.kind == "context_range":
                        match = grammar.groups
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
        if used_context and cited_date is None:
            sources = temporal_input.evidence_order
        status = "exact_date" if exact is not None else "date_range" if start is not None and end is not None else "unresolved"
        return TemporalResolution(status=status, resolved_date=exact.isoformat() if exact else None, start_date=start.isoformat() if start else None, end_date=end.isoformat() if end else None, needs_review=status != "exact_date", source_segment_ids=list(sources))


# Capture the resolver before callers can replace its implementation.
_ORIGINAL_RESOLVE_METHOD = TemporalResolver.resolve
_ORIGINAL_RESOLVE_CODE = _ORIGINAL_RESOLVE_METHOD.__code__
