"""V15 Action temporal eligibility bound to the mandatory extraction."""
from datetime import date

from app.services.grouped_publication_models import GroupedMandatoryValidatedExtraction
from app.services.temporal_eligibility import _eligible
from app.services.temporal_grammar import recognize_temporal_expression
from app.services.temporal_resolver import VerifiedTemporalContext
from app.services.validation_models import REVIEW_REASON_ORDER, temporal_context_content


def grouped_temporal_eligible(mandatory, target_id, *, anchor_date, verified_context=None):
    try:
        if type(mandatory) is not GroupedMandatoryValidatedExtraction or type(target_id) is not str:
            raise ValueError()
        mandatory.validate()
        return _grouped_temporal_eligible(mandatory, target_id, anchor_date=anchor_date, verified_context=verified_context)
    except Exception:
        raise ValueError('Invalid grouped temporal eligibility state.') from None


def _grouped_temporal_eligible(mandatory, target_id, *, anchor_date, verified_context=None):
    verified = mandatory.verified
    request = verified.extraction.source_validated.plan.request
    if type(anchor_date) is not date or anchor_date != request.meeting.anchor_date or target_id not in mandatory.eligible_target_ids:
        raise ValueError()
    verdicts = {v.claim.claim_id: v for v in verified.validated_output.verdicts}
    task = verdicts[f'{target_id}.task']
    verdict = verdicts[f'{target_id}.raw_due_expression']
    claim = verdict.claim
    if (task.status != 'supported' or claim.module != 'action_items' or claim.claim_type != 'raw_due_expression'
            or claim.target_id != target_id or claim.request_id != request.request_id
            or claim.transcript_revision_id != request.transcript.revision_id):
        raise ValueError()
    if verified_context is not None:
        if type(verified_context) is not VerifiedTemporalContext:
            raise ValueError()
        verified_context.__post_init__()
        source = verified.extraction.source_validated
        group = source.action_group
        index = int(target_id.removeprefix('actions[').removesuffix(']'))
        position = group.action_indexes.index(index)
        action = source.source_valid_candidate.action_items[position]
        context = action.temporal_context_candidate
        context_verdict = verdicts[f'{target_id}.temporal_context']
        context_claim = context_verdict.claim
        if (context is None or verdict.status != 'supported' or context_verdict.status != 'supported'
                or context_claim.target_id != target_id or context_claim.content != temporal_context_content(context)
                or verified_context.request_id != claim.request_id
                or verified_context.transcript_revision_id != claim.transcript_revision_id
                or verified_context.target_id != target_id
                or verified_context.temporal_claim_id != claim.claim_id
                or verified_context.context_claim_id != context_claim.claim_id
                or verified_context.source_segment_ids != context_claim.source_segment_ids
                or (verified_context.day, verified_context.month, verified_context.year) != (context.day, context.month, context.year)):
            raise ValueError()
    return _eligible(recognize_temporal_expression(claim.content), verdict.status, verdict.reference_kind,
                     verdict.temporal_orientation, claim.request_id, claim.transcript_revision_id,
                     claim.claim_id, anchor_date, verified_context)


from dataclasses import dataclass, field
from app.services.raw_span_validation import raw_span_matches
from app.services.temporal_context import PreparedTemporalContext
from app.services.temporal_resolver import TemporalInput, TemporalResolver


@dataclass(frozen=True, slots=True)
class IndependentResolution:
    status: str
    resolved_date: str | None
    start_date: str | None
    end_date: str | None
    needs_review: bool
    source_segment_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GroupedTemporalResult:
    target_id: str
    raw_expression: str = field(repr=False)
    resolution: IndependentResolution
    expression_source_ids: tuple[str, ...]
    context_source_ids: tuple[str, ...]
    review_reasons: tuple[str, ...]


# Keep the original FC-D01 authorization and pin the compatible current resource.
_FC_D01_BUNDLE_INTEGRITY = bytes.fromhex('68a50ea81a6d9832a999f2fb59e6e1fe695b4687da800fb533337022b2bc355c')
_CONFLICTING_DEADLINES_BUNDLE_INTEGRITY = bytes.fromhex(
    '3c733d05a759e55e3688d545d85b523a020b98e9f6e99617817ed235a3459662'
)
_FC_D01_AUTHORIZED_BUNDLE_INTEGRITIES = frozenset({
    _FC_D01_BUNDLE_INTEGRITY,
    _CONFLICTING_DEADLINES_BUNDLE_INTEGRITY,
})


def dependency_retention_authorized(mandatory, target_id):
    if type(mandatory) is not GroupedMandatoryValidatedExtraction:
        raise ValueError('Invalid grouped temporal state.')
    mandatory.validate()
    verified = mandatory.verified
    if target_id not in mandatory.eligible_target_ids or not target_id.startswith('actions['):
        raise ValueError('Invalid grouped temporal state.')
    verdicts = {v.claim.claim_id: v for v in verified.validated_output.verdicts}
    task = verdicts[f'{target_id}.task']
    verdict = verdicts[f'{target_id}.raw_due_expression']
    action = _action(mandatory, target_id)
    claim = verdict.claim
    if (task.status != 'supported' or claim.target_id != target_id
            or claim.module != 'action_items' or claim.claim_type != 'raw_due_expression'
            or claim.content != action.raw_due_expression):
        raise ValueError('Invalid grouped temporal state.')
    if verdict.status != 'uncertain' or verdict.reason != 'dependency_only':
        return False
    if verified.bundle._integrity not in _FC_D01_AUTHORIZED_BUNDLE_INTEGRITIES:
        return False
    if any(r.kind == 'conflict' and claim.claim_id in (r.left_claim_id, r.right_claim_id)
           for r in verified.validated_output.relationships):
        return False
    request = verified.extraction.source_validated.plan.request
    return raw_span_matches(action.raw_due_expression, claim.source_segment_ids, tuple(request.transcript.segments))


def conflicting_deadline_retention_authorized(mandatory, target_id):
    if type(mandatory) is not GroupedMandatoryValidatedExtraction:
        raise ValueError('Invalid grouped temporal state.')
    mandatory.validate()
    verified = mandatory.verified
    if target_id not in mandatory.eligible_target_ids or not target_id.startswith('actions['):
        raise ValueError('Invalid grouped temporal state.')
    verdicts = {v.claim.claim_id: v for v in verified.validated_output.verdicts}
    task = verdicts[f'{target_id}.task']
    verdict = verdicts[f'{target_id}.raw_due_expression']
    action = _action(mandatory, target_id)
    claim = verdict.claim
    request = verified.extraction.source_validated.plan.request
    if (task.claim.target_id != target_id or task.claim.request_id != request.request_id
            or task.claim.transcript_revision_id != request.transcript.revision_id
            or claim.module != 'action_items' or claim.claim_type != 'raw_due_expression'
            or claim.target_id != target_id or claim.request_id != request.request_id
            or claim.transcript_revision_id != request.transcript.revision_id
            or claim.content != action.raw_due_expression):
        raise ValueError('Invalid grouped temporal binding.')
    if verdict.status != 'uncertain' or verdict.reason != 'conflicting_deadlines':
        return False
    if verified.bundle._integrity != _CONFLICTING_DEADLINES_BUNDLE_INTEGRITY:
        return False
    if task.status != 'supported':
        return False
    if any(r.kind == 'conflict' and claim.claim_id in (r.left_claim_id, r.right_claim_id)
           for r in verified.validated_output.relationships):
        return False
    return raw_span_matches(action.raw_due_expression, claim.source_segment_ids, tuple(request.transcript.segments))


def _action(mandatory, target):
    source = mandatory.verified.extraction.source_validated
    index = int(target.removeprefix('actions[').removesuffix(']'))
    return source.source_valid_candidate.action_items[source.action_group.action_indexes.index(index)]


def resolve_verified_temporal(mandatory, target_id, resolver):
    """Resolve a supported, source-grounded expression for its original Action."""
    if type(mandatory) is not GroupedMandatoryValidatedExtraction:
        raise ValueError('Invalid grouped temporal state.')
    mandatory.validate()
    if target_id not in mandatory.eligible_target_ids or not target_id.startswith('actions['):
        raise ValueError('Invalid grouped temporal state.')
    action = _action(mandatory, target_id)
    if action.raw_due_expression is None:
        return None
    verdicts = {v.claim.claim_id: v for v in mandatory.verified.validated_output.verdicts}
    verdict = verdicts[f'{target_id}.raw_due_expression']
    claim = verdict.claim
    if claim.content != action.raw_due_expression:
        raise ValueError('Invalid expression binding.')
    if verdict.status == 'uncertain' and verdict.reason == 'dependency_only':
        if not dependency_retention_authorized(mandatory, target_id):
            raise ValueError('Dependency retention is not authorized.')
        result = IndependentResolution('unresolved', None, None, None, True, claim.source_segment_ids)
        return GroupedTemporalResult(target_id, action.raw_due_expression, result, claim.source_segment_ids, (),
                                     ('temporal_unresolved', 'claim_uncertain'))
    if verdict.status == 'uncertain' and verdict.reason == 'conflicting_deadlines':
        if not conflicting_deadline_retention_authorized(mandatory, target_id):
            raise ValueError('Conflicting-deadline retention is not authorized.')
        result = IndependentResolution('unresolved', None, None, None, True, claim.source_segment_ids)
        reasons = {'temporal_unresolved', 'conflicting_statements', 'claim_uncertain'}
        return GroupedTemporalResult(
            target_id,
            action.raw_due_expression,
            result,
            claim.source_segment_ids,
            (),
            tuple(reason for reason in REVIEW_REASON_ORDER if reason in reasons),
        )
    if verdict.status != 'supported':
        raise ValueError('Expression is not supported.')
    request = mandatory.verified.extraction.source_validated.plan.request
    if not raw_span_matches(action.raw_due_expression, claim.source_segment_ids, tuple(request.transcript.segments)):
        raise ValueError('Invalid raw evidence.')
    match = recognize_temporal_expression(action.raw_due_expression)
    context = action.temporal_context_candidate
    context_verdict = verdicts.get(f'{target_id}.temporal_context')
    use_context = match.family in ('partial_date', 'context_range')
    ctx = None
    reasons = set()
    if use_context and context_verdict is not None and context_verdict.status == 'uncertain':
        reasons.add('claim_uncertain')
        if context_verdict.reason == 'conflicting_deadlines':
            reasons.add('conflicting_statements')
    sources = mandatory.verified.extraction.source_validated.source_segments
    if use_context and context is not None and context_verdict.status == 'supported':
        cc = context_verdict.claim
        if cc.target_id != target_id or cc.content != temporal_context_content(context):
            raise ValueError('Invalid context binding.')
        ctx = VerifiedTemporalContext(cc.claim_id, claim.claim_id, target_id, claim.request_id,
                claim.transcript_revision_id, context.day, context.month, context.year, cc.source_segment_ids)
    by_id = {s.segment_id: s for s in sources}
    order = tuple(sorted(set(claim.source_segment_ids) | (set(ctx.source_segment_ids) if ctx else set()),
                         key=lambda item: (by_id[item].start, by_id[item].transcript_order)))
    prepared = PreparedTemporalContext(claim.source_segment_ids, ctx, order)
    eligible = _grouped_temporal_eligible(mandatory, target_id, anchor_date=request.meeting.anchor_date, verified_context=ctx)
    if eligible:
        value = resolver.resolve(TemporalInput(raw_expression=action.raw_due_expression,
            anchor_date=request.meeting.anchor_date, timezone=request.meeting.timezone,
            source_segment_ids=prepared.expression_source_ids, verified_context=ctx,
            request_id=claim.request_id, transcript_revision_id=claim.transcript_revision_id,
            target_id=target_id, temporal_claim_id=claim.claim_id,
            context_claim_id=ctx.context_claim_id if ctx else None, evidence_order=prepared.evidence_order if ctx else None))
        status = value.status
        def iso(item):
            return item.isoformat() if item is not None else None
        result = IndependentResolution(status, iso(value.resolved_date), iso(value.start_date), iso(value.end_date),
                                       value.needs_review, tuple(value.source_segment_ids))
    else:
        result = IndependentResolution('unresolved', None, None, None, True, claim.source_segment_ids)
    if result.status == 'date_range':
        reasons.add('date_range_needs_confirmation')
    elif result.status == 'unresolved':
        reasons.add('temporal_unresolved')
    used = ctx.source_segment_ids if ctx and result.status != 'unresolved' else ()
    return GroupedTemporalResult(target_id, action.raw_due_expression, result, claim.source_segment_ids, used,
                                 tuple(reason for reason in REVIEW_REASON_ORDER if reason in reasons))
