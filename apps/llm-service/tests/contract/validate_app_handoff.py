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
    ]
    assert all(request.meeting.anchor_date.isoformat() == "2026-12-09" for request in requests)
    assert any(segment.speaker_id is None for segment in requests[1].transcript.segments)
    print(json.dumps({"validated_requests": len(requests)}))


if __name__ == "__main__":
    main()
