"""Apply the v2 temporal evidence gate to one original action claim."""

from app.schemas.temporal import TemporalResolution
from app.services.temporal_context import prepare_temporal_context
from app.services.temporal_eligibility import is_temporally_eligible
from app.services.temporal_grammar import recognize_temporal_expression
from app.services.temporal_resolver import TemporalInput, TemporalResolver
from app.services.validation_models import EvidenceVerifiedExtraction, VerificationStatus


def resolve_verified_deadline(
    extraction: EvidenceVerifiedExtraction, index: int, resolver: TemporalResolver
) -> tuple[str | None, TemporalResolution | None, frozenset[str]]:
    """Return safe raw expression, resolution and temporal review reasons."""
    source = extraction.source_validated
    position = source.action_claim_indexes.index(index)
    action = source.action_candidates[position]
    raw = action.raw_due_expression
    if raw is None:
        return None, None, frozenset()
    claim_id = f"actions[{index}].raw_due_expression"
    claims = {claim.claim_id: claim for claim in source.claims}
    verdicts = {verdict.claim_id: verdict for verdict in extraction.verdicts}
    claim = claims[claim_id]
    verdict = verdicts[claim_id]
    if verdict.status == VerificationStatus.UNSUPPORTED:
        return None, None, frozenset({"evidence_unverified"})
    reasons = set()
    if verdict.status == VerificationStatus.UNCERTAIN:
        reasons.add("claim_uncertain")
        if verdict.reason == "conflicting_deadlines":
            reasons.add("conflicting_statements")
    else:
        prepared = prepare_temporal_context(extraction, index)
        match = recognize_temporal_expression(raw)
        context_required = match.family in ("partial_date", "context_range")
        verified_context = prepared.verified_context if context_required else None
        context_verdict = verdicts.get(f"actions[{index}].temporal_context")
        if context_required and context_verdict is not None and context_verdict.status == VerificationStatus.UNCERTAIN:
            reasons.add("claim_uncertain")
            if context_verdict.reason == "conflicting_deadlines":
                reasons.add("conflicting_statements")
        request = source.projected.prepared_extraction.request
        if is_temporally_eligible(match, verdict, anchor_date=request.meeting.anchor_date,
                                  verified_context=verified_context):
            temporal_input = TemporalInput(
                raw_expression=raw, anchor_date=request.meeting.anchor_date,
                timezone=request.meeting.timezone, source_segment_ids=claim.source_segment_ids,
                verified_context=verified_context,
                request_id=source.request_id, transcript_revision_id=source.transcript_revision_id,
                target_id=f"actions[{index}]", temporal_claim_id=claim_id,
                context_claim_id=verified_context.context_claim_id if verified_context else None,
                evidence_order=prepared.evidence_order if verified_context else None,
            )
            resolution = resolver.resolve(temporal_input)
            if resolution.status == "date_range":
                reasons.add("date_range_needs_confirmation")
            elif resolution.status == "unresolved":
                reasons.add("temporal_unresolved")
            return raw, resolution, frozenset(reasons)
    reasons.add("temporal_unresolved")
    return raw, TemporalResolution(
        status="unresolved", resolved_date=None, start_date=None, end_date=None,
        needs_review=True, source_segment_ids=list(claim.source_segment_ids),
    ), frozenset(reasons)
