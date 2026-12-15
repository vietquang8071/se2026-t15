"""Parse provider output into versioned internal candidate models."""

import json

from pydantic import ValidationError

from app.schemas.candidates import (
    SummaryActionsCandidate,
    SummaryActionsCandidateV2,
    GroupACandidate,
    GroupBCandidate,
    validate_group_mask,
    validate_candidate_for_request,
)
from app.schemas.request import ExtractionRequest


class CandidateParseError(Exception):
    """Base class for sanitized candidate parsing failures."""

    def __init__(self, message, *, category='other', fields=()):
        super().__init__(message)
        self.category = category
        self.fields = fields


class CandidateFormatError(CandidateParseError, ValueError):
    """Raised when output does not match the selected candidate schema."""


class CandidateRequestMismatchError(CandidateParseError):
    """Raised when candidate module values conflict with the extraction request."""


def parse_candidate(
    content: str,
    request: ExtractionRequest,
    *,
    schema_version: str = "candidate-v1",
) -> SummaryActionsCandidate | SummaryActionsCandidateV2:
    """Parse strict JSON and enforce request-aware module selection.

    This validates structure only. It does not verify that source IDs exist or
    support claims, nor does it infer or validate semantic owner/deadline data.
    """

    if not content.strip():
        raise CandidateFormatError("Candidate output must be non-empty JSON.", category='invalid_json')

    model = {
        "candidate-v1": SummaryActionsCandidate,
        "candidate-v2": SummaryActionsCandidateV2,
    }.get(schema_version)
    if model is None:
        raise CandidateFormatError("Unsupported candidate schema version.")

    try:
        candidate = model.model_validate_json(content)
    except ValidationError as error:
        errors = error.errors(include_input=False, include_url=False, include_context=False)
        category = ('invalid_json' if any(item['type'] == 'json_invalid' for item in errors) else
                    'invalid_root' if any(item['type'] == 'model_type' and not item['loc'] for item in errors) else
                    'schema_violation')
        raise CandidateFormatError(
            "Candidate output does not match the selected schema.",
            category=category,
            fields=_validation_fields(error, model),
        ) from None

    try:
        validate_candidate_for_request(candidate, request)
    except ValueError:
        raise CandidateRequestMismatchError(
            "Candidate modules do not match the extraction request.", category='request_mask_mismatch'
        ) from None

    return candidate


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


def _schema_fields(model):
    def walk(node):
        if isinstance(node, dict):
            yield from node.get('properties', {})
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)
    return frozenset(walk(model.model_json_schema()))


def _validation_fields(error, model):
    allowed = _schema_fields(model)
    types = {'missing', 'extra_forbidden', 'string_type', 'string_too_short', 'list_type',
             'model_type', 'literal_error', 'int_type', 'greater_than_equal', 'less_than_equal',
             'value_error', 'too_short', 'too_long'}
    fields = []
    for item in error.errors(include_input=False, include_url=False, include_context=False)[:10]:
        kind = item['type'] if item['type'] in types else 'other'
        loc = item['loc'][:-1] if kind == 'extra_forbidden' else item['loc']
        path = tuple(part if type(part) is str and part in allowed else '*' for part in loc[:8])
        fields.append((path, kind))
    return tuple(fields)


def parse_candidate_object(content):
    try:
        data = json.loads(content, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except _DuplicateKey:
        raise CandidateFormatError("Candidate output does not match the selected schema.", category='duplicate_keys') from None
    except (ValueError, TypeError, RecursionError):
        raise CandidateFormatError("Candidate output does not match the selected schema.", category='invalid_json') from None
    if not isinstance(data, dict):
        raise CandidateFormatError("Candidate output does not match the selected schema.", category='invalid_root')
    return data


def parse_group_candidate(
    content: str, request: ExtractionRequest, *, schema_version: str, stage: str
) -> GroupACandidate | GroupBCandidate:
    """Parse an explicitly selected group without repairing provider output."""
    model = {"group_a": GroupACandidate, "group_b": GroupBCandidate}.get(stage)
    if schema_version != "candidate-v3" or model is None:
        raise CandidateFormatError("Unsupported candidate schema version or stage.")
    data = parse_candidate_object(content)
    try:
        candidate = model.model_validate(data)
    except ValidationError as error:
        raise CandidateFormatError("Candidate output does not match the selected schema.",
                                   category='schema_violation', fields=_validation_fields(error, model)) from None
    except (ValueError, TypeError, RecursionError):
        raise CandidateFormatError("Candidate output does not match the selected schema.") from None
    try:
        validate_group_mask(candidate, request, stage)
    except ValueError:
        raise CandidateRequestMismatchError("Candidate modules do not match the extraction request.", category='request_mask_mismatch') from None
    return candidate
