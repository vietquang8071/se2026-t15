"""Evidence eligibility for calendar resolution; no calendar date calculation."""

from datetime import date

from app.services.temporal_grammar import TemporalGrammarMatch, _DAY_OFFSETS, recognize_temporal_expression
from app.services.temporal_resolver import VerifiedTemporalContext
from app.services.validation_models import VerificationStatus, VerificationVerdict


def is_temporally_eligible(
    match: TemporalGrammarMatch | None,
    verdict: VerificationVerdict | None,
    *,
    anchor_date: date,
    verified_context: VerifiedTemporalContext | None = None,
) -> bool:
    """Check verified semantics for one expression, leaving calendar validity to resolver."""
    if match is None:
        return False
    try:
        if type(anchor_date) is not date or not isinstance(match, TemporalGrammarMatch):
            raise ValueError("Invalid eligibility input.")
        if recognize_temporal_expression(match.normalized) != match:
            raise ValueError("Invalid grammar metadata.")
        if not isinstance(verdict, VerificationVerdict) or verdict.schema_version != "v1.4":
            raise ValueError("Extended verdict required.")
        verdict.__post_init__()
        if any(not isinstance(value, str) or not value.strip() for value in (
            verdict.request_id, verdict.transcript_revision_id
        )):
            raise ValueError("Verdict identity is invalid.")
        if not verdict.claim_id.endswith(".raw_due_expression"):
            raise ValueError("Temporal verdict required.")
        return _eligible(match, verdict.status, verdict.reference_kind, verdict.temporal_orientation,
                         verdict.request_id, verdict.transcript_revision_id, verdict.claim_id,
                         anchor_date, verified_context)
    except (AttributeError, TypeError, ValueError):
        raise ValueError("Temporal eligibility metadata is invalid.") from None


def _eligible(match, status, reference_kind, temporal_orientation, request_id,
              transcript_revision_id, claim_id, anchor_date, verified_context):
    try:
        if status != VerificationStatus.SUPPORTED:
            return False
        if match.family == "unknown":
            return False
        if match.family in ("absolute_date", "absolute_range"):
            return True
        if match.family in ("partial_date", "context_range"):
            if verified_context is None:
                return False
            if not isinstance(verified_context, VerifiedTemporalContext):
                raise ValueError("Invalid context.")
            verified_context.__post_init__()
            target = claim_id.removesuffix(".raw_due_expression")
            if (verified_context.request_id != request_id
                or verified_context.transcript_revision_id != transcript_revision_id
                or verified_context.target_id != target
                or verified_context.temporal_claim_id != claim_id
                or verified_context.context_claim_id != f"{target}.temporal_context"):
                raise ValueError("Context identity does not match verdict.")
            return True
        if reference_kind != "meeting_anchor":
            return False
        if match.family == "weekday":
            if temporal_orientation == "future":
                return True
            return (temporal_orientation == "present"
                    and match.weekday_mode == "inclusive"
                    and match.weekday == anchor_date.weekday())
        if match.family == "relative_day":
            if match.kind == "fixed_offset":
                offset = _DAY_OFFSETS[match.normalized]
            else:
                index, token = next((i, token) for i, token in enumerate(match.groups[1:]) if token is not None)
                offset = int(token) * (-1 if index in (2, 3) else 1)
            if offset < 0:
                return temporal_orientation == "past"
            if offset > 0:
                return temporal_orientation == "future"
            return temporal_orientation in ("present", "future")
        if match.family == "within_days":
            return temporal_orientation in ("present", "future")
        if match.family in ("week_range", "month_end"):
            next_period = match.normalized in (
                "tuần sau", "next week", "cuối tháng sau", "end of next month"
            )
            return (temporal_orientation == "future" if next_period
                    else temporal_orientation in ("present", "future"))
        return False
    except (AttributeError, TypeError, ValueError):
        raise ValueError("Temporal eligibility metadata is invalid.") from None
