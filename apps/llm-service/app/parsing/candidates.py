"""Strict JSON decoding shared by the draft candidate parser."""

import json


class CandidateParseError(ValueError):
    """Sanitized malformed candidate output."""


class _DuplicateKey(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey("Duplicate JSON key.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Invalid JSON constant.")


def parse_candidate_object(content):
    try:
        data = json.loads(content, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except _DuplicateKey:
        raise CandidateParseError("Candidate output does not match the selected schema.") from None
    except (ValueError, TypeError, RecursionError):
        raise CandidateParseError("Candidate output does not match the selected schema.") from None
    if not isinstance(data, dict):
        raise CandidateParseError("Candidate output does not match the selected schema.")
    return data
