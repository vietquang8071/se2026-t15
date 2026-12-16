"""Deterministic cleanup and construction of the public meeting draft."""

import json

from app.schemas.draft_candidates import ActionCandidate, SummaryCandidate
from app.schemas.temporal import TemporalResolution
from app.services.raw_span_validation import raw_span_matches
from app.services.response_builder import ResponseBuilder
from app.services.temporal_grammar import recognize_temporal_expression
from app.services.temporal_resolver import TemporalInput, TemporalResolver

ARTIFACT_FIELDS = {
    "action_items": ("ACT", "task"),
    "decision_log": ("DEC", "decision"),
    "open_issues": ("ISS", "issue_or_question"),
}


class DraftBuilder:
    def __init__(self, request):
        self.request = request
        self.segments = tuple(request.transcript.segments)
        self.order = {segment.id: index for index, segment in enumerate(self.segments)}
        self.speakers = {
            speaker: participant.display_name
            for participant in request.meeting.participants
            for speaker in participant.speaker_ids
        }
        self.resolver = TemporalResolver()

    def sources(self, ids, allowed=None):
        return sorted(
            {value for value in ids if value in self.order and (allowed is None or value in allowed)},
            key=self.order.__getitem__,
        )

    def clean(self, candidate):
        fields = candidate.model_dump(exclude={"source_segment_ids", "review_hints"})
        fields = {
            key: None if isinstance(value, str) and not value.strip() else value
            for key, value in fields.items()
        }
        ids = self.sources(candidate.source_segment_ids)
        hints = sorted(set(candidate.review_hints))
        reasons = [{"uncertain": "claim_uncertain", "conflict": "conflicting_statements"}[hint]
                   for hint in hints]
        if any(value not in self.order for value in candidate.source_segment_ids):
            reasons.append("evidence_unverified")
        return {**fields, "source_segment_ids": ids}, reasons, hints

    @staticmethod
    def review(fields, reasons):
        return {**fields, "needs_review": bool(reasons), "review_reasons": list(dict.fromkeys(reasons))}

    def summary(self, candidate):
        fields, reasons, _ = self.clean(candidate)
        if not fields["overview"] or not fields["source_segment_ids"]:
            raise ValueError("Requested summary is unusable.")
        topics = {}
        for topic in candidate.key_topics:
            item, warnings, hints = self.clean(topic)
            if item["topic"] and item["brief_discussion"] and item["source_segment_ids"]:
                key = json.dumps([item, hints], sort_keys=True)
                topics.setdefault(key, (item, []))[1].extend(warnings)
        meeting = self.request.meeting
        fields.update(
            title=meeting.title,
            date=meeting.anchor_date.isoformat(),
            duration_minutes=round(meeting.duration_seconds / 60, 2),
            participants=[participant.display_name for participant in meeting.participants],
            key_topics=[self.review(item, warnings) for item, warnings in topics.values()],
        )
        return self.review(fields, reasons)

    def temporal_input(self, raw, sources):
        meeting = self.request.meeting
        return TemporalInput(raw, meeting.anchor_date, meeting.timezone, tuple(sources))

    def deadline(self, deadline, reasons):
        if deadline is None:
            return None, None
        raw = deadline["raw_expression"]
        sources = deadline["source_segment_ids"]
        if not raw_span_matches(raw, tuple(sources), self.segments):
            reasons.append("temporal_unresolved")
            return None, None

        grammar = recognize_temporal_expression(raw)
        context = deadline["context_expression"]
        context_sources = deadline["context_source_segment_ids"]
        cited_date = None
        if grammar.family in ("partial_date", "context_range") and context:
            if raw_span_matches(context, tuple(context_sources), self.segments):
                if recognize_temporal_expression(context).family == "absolute_date":
                    cited_date = self.resolver.resolve(self.temporal_input(context, context_sources)).resolved_date
        relative = grammar.family not in (
            "absolute_date", "absolute_range", "partial_date", "context_range", "unknown",
        )
        ambiguous = "claim_uncertain" in reasons or "conflicting_statements" in reasons
        eligible = not relative or (
            deadline["reference"] == "meeting_anchor" and deadline["orientation"] != "unspecified"
        )
        result = None
        if eligible and not ambiguous:
            if cited_date is not None:
                sources = self.sources(sources + context_sources)
            result = self.resolver.resolve(self.temporal_input(raw, sources), cited_date=cited_date)
            if relative and result.status != "unresolved":
                anchor = self.request.meeting.anchor_date
                start = result.resolved_date or result.start_date
                end = result.resolved_date or result.end_date
                orientation = "past" if end < anchor else "future" if start > anchor else "present"
                if deadline["orientation"] != orientation:
                    result = None
        if result is None:
            result = TemporalResolution(
                status="unresolved", resolved_date=None, start_date=None, end_date=None,
                needs_review=True, source_segment_ids=deadline["source_segment_ids"],
            )
        if result.status == "unresolved":
            reasons.append("temporal_unresolved")
        if result.status == "date_range":
            reasons.append("date_range_needs_confirmation")
        return raw, result

    def items(self, name, candidates):
        prefix, required = ARTIFACT_FIELDS[name]
        retained = {}
        for candidate in candidates:
            fields, reasons, hints = self.clean(candidate)
            ids = fields["source_segment_ids"]
            if not ids or not fields[required]:
                continue
            if isinstance(candidate, ActionCandidate) and fields["deadline"] is not None:
                deadline = fields["deadline"]
                for key in ("source_segment_ids", "context_source_segment_ids"):
                    if any(value not in ids for value in deadline[key]):
                        reasons.append("evidence_unverified")
                    deadline[key] = self.sources(deadline[key], ids)
            key = json.dumps([fields, hints], sort_keys=True)
            retained.setdefault(key, (fields, []))[1].extend(reasons)
        ordered = sorted(retained.values(), key=lambda entry: self.segments[
            self.order[entry[0]["source_segment_ids"][0]]
        ].start)
        output = []
        for index, (fields, reasons) in enumerate(ordered, 1):
            if name == "action_items":
                speaker = fields.pop("owner_speaker_id")
                if speaker is not None:
                    fields["owner"] = self.speakers.get(speaker)
                    if fields["owner"] is None:
                        reasons.append("speaker_unmapped")
                if fields["owner"] is None:
                    reasons.append("owner_unconfirmed")
                raw, result = self.deadline(fields.pop("deadline"), reasons)
                fields.update(
                    raw_due_expression=raw, due_date_resolution=result,
                    due_date=result.resolved_date.isoformat() if result and result.resolved_date else None,
                )
            if name == "open_issues":
                fields["status"] = "Unresolved"
            first = self.segments[self.order[fields["source_segment_ids"][0]]]
            fields.update(id=f"{prefix}-{index:03d}", source_timestamp=ResponseBuilder._format_timestamp(first.start))
            output.append(self.review(fields, reasons))
        return output

    def build(self, candidates):
        return {
            name: self.summary(value) if isinstance(value, SummaryCandidate) else self.items(name, value)
            for name, value in candidates.items()
        }
