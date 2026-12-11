from __future__ import annotations

from copy import deepcopy
from typing import Any

HISTORICAL_MODULES = ("meeting_summary", "action_items")
PUBLIC_MODULES = (
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
    "follow_up_items",
    "timeline_events",
)


def project_response_to_request(
    response_payload: dict[str, Any], request_payload: dict[str, Any]
) -> dict[str, Any]:
    projected = deepcopy(response_payload)
    requested = request_payload["extraction"]["requested_modules"]
    if set(projected["modules"]) != set(PUBLIC_MODULES) or not set(requested) <= set(
        PUBLIC_MODULES
    ):
        raise AssertionError("HTTP fixture does not match the Contract v1 module shape.")
    projected["requested_modules"] = list(requested)
    for module in PUBLIC_MODULES:
        if module not in requested:
            projected["modules"][module] = None
    return projected
