"""Validate the App's emitted payloads without starting either service."""
import json
import sys

from pydantic import TypeAdapter

from app.schemas.request import ExtractionRequest


def main() -> None:
    requests = TypeAdapter(list[ExtractionRequest]).validate_json(sys.stdin.read())
    module_sets = [request.extraction.requested_modules for request in requests]
    assert module_sets == [
        ["meeting_summary", "action_items"],
        ["meeting_summary", "action_items", "decision_log", "open_issues"],
        ["meeting_summary", "action_items"],
    ]
    assert [request.meeting.anchor_date.isoformat() for request in requests] == [
        "2026-12-09", "2026-12-09", "2024-02-29",
    ]
    assert any(segment.speaker_id is None for segment in requests[1].transcript.segments)
    boundary = requests[2]
    assert len(boundary.request_id) == 128
    assert len(boundary.meeting.title) == 200
    assert len(boundary.meeting.participants[0].display_name) == 200
    assert len(boundary.transcript.segments[0].text) > 4000
    assert boundary.transcript.segments[1].start < boundary.transcript.segments[0].end
    print(json.dumps({"validated_requests": len(requests)}))


if __name__ == "__main__":
    main()
