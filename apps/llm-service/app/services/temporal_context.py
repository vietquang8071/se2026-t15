"""Prepare request-bound verified temporal context for a future caller."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.candidates import ActionItemCandidateV2
from app.services.temporal_resolver import VerifiedTemporalContext
from app.services.validation_models import (
    EvidenceVerifiedExtraction,
    VerificationStatus,
    temporal_context_content,
)


@dataclass(frozen=True, slots=True)
class PreparedTemporalContext:
    """Expression sources and optional context evidence, kept out of repr."""

    expression_source_ids: tuple[str, ...] = field(repr=False)
    verified_context: VerifiedTemporalContext | None = field(repr=False)
    evidence_order: tuple[str, ...] = field(repr=False)


def prepare_temporal_context(
    extraction: EvidenceVerifiedExtraction, original_action_index: int
) -> PreparedTemporalContext:
    """Build context only from a complete, independently verified v1.4 state.

    Evidence ordering is prepared for a caller; it must only be used if the
    resolver actually uses the verified context.
    """
    try:
        if not isinstance(extraction, EvidenceVerifiedExtraction):
            raise ValueError("Invalid state.")
        if type(original_action_index) is not int or original_action_index < 0:
            raise ValueError("Invalid action index.")
        extraction.validate_invariants()
        source = extraction.source_validated
        if (source.projected.prepared_extraction.candidate_schema_version != "candidate-v2"
            or extraction.metadata.prompt_version != "evidence-v1.4"):
            raise ValueError("Incompatible verification version.")
        if original_action_index not in source.action_claim_indexes:
            raise ValueError("Action is not retained.")
        position = source.action_claim_indexes.index(original_action_index)
        action = source.action_candidates[position]
        if type(action) is not ActionItemCandidateV2:
            raise ValueError("Invalid candidate type.")
        prefix = f"actions[{original_action_index}]"
        task_id, temporal_id, context_id = (
            f"{prefix}.task", f"{prefix}.raw_due_expression", f"{prefix}.temporal_context"
        )
        claims = {claim.claim_id: claim for claim in source.claims}
        verdicts = {verdict.claim_id: verdict for verdict in extraction.verdicts}
        temporal_claim = claims.get(temporal_id)
        if action.raw_due_expression is None:
            return PreparedTemporalContext((), None, ())
        expression_ids = temporal_claim.source_segment_ids
        empty = PreparedTemporalContext(expression_ids, None, expression_ids)
        context = action.temporal_context_candidate
        if context is None:
            return empty
        if any(verdicts[claim_id].status != VerificationStatus.SUPPORTED
               for claim_id in (task_id, temporal_id, context_id)):
            return empty
        context_claim = claims[context_id]
        if context_claim.content != temporal_context_content(context):
            raise ValueError("Context claim does not match candidate.")
        artifact_sources = set(action.source_segment_ids)
        source_by_id = {item.segment_id: item for item in source.source_segments}
        combined = set(expression_ids) | set(context_claim.source_segment_ids)
        if not combined.issubset(artifact_sources) or not combined.issubset(source_by_id):
            raise ValueError("Evidence sources are invalid.")
        evidence_order = tuple(sorted(combined, key=lambda key: (
            source_by_id[key].start, source_by_id[key].transcript_order
        )))
        verified = VerifiedTemporalContext(
            context_claim_id=context_id, temporal_claim_id=temporal_id, target_id=prefix,
            request_id=source.request_id, transcript_revision_id=source.transcript_revision_id,
            day=context.day, month=context.month, year=context.year,
            source_segment_ids=context_claim.source_segment_ids,
            verification_status="supported",
        )
        return PreparedTemporalContext(expression_ids, verified, evidence_order)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise ValueError("Temporal context state is invalid.") from None
