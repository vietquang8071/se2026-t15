"""Opt-in, request-local snapshots for authorized synthetic evaluation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_hex
from typing import Literal

from app.schemas.candidates import GroupACandidate, GroupBCandidate, STAGE_MODELS
from app.services.grouped_aggregation import group_binding
from app.services.grouped_planning import HYBRID_PROFILE, HYBRID_STRATEGY, hybrid_stage_identity
from app.schemas.errors import HTTP_STATUS_BY_ERROR
from app.services.grouped_execution_models import (
    GenerationStageMetadata,
    RequestExecutionContext,
    RequestStageDiagnostics,
    candidate_observation_binding,
)
from app.services.grouped_publication_models import ArtifactDisposition
from app.services.grouped_temporal import IndependentResolution
from app.services.grouped_claims import GroupedClaimIdentity
from app.services.validation_models import _validate_review_reasons
from app.services.raw_span_validation import raw_span_matches
from app.services.grouped_source_validation import _binding as _source_plan_binding
from app.services.grouped_verification_models import (
    ValidatedVerificationRelationship,
    VerificationVerdictV15,
    _binding_components as _verification_binding_components,
    validate_verification_inventory,
)

_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_CATEGORIES = frozenset({
    'configuration', 'capacity', 'provider_rate_limit', 'provider_timeout', 'request_timeout',
    'cancelled', 'provider_failure', 'provider_truncated', 'candidate_schema_invalid',
    'source_validation_failed', 'verdict_schema_invalid', 'evidence_rejected',
    'strict_absence_failed', 'unsafe_conflict', 'representative_unavailable', 'internal_invariant',
})
_ERROR_CODES = frozenset({
    'VALIDATION_ERROR', 'PROVIDER_CONFIGURATION_ERROR', 'PROVIDER_RATE_LIMIT', 'PROVIDER_TIMEOUT',
    'PROVIDER_FAILURE', 'INVALID_STRUCTURED_OUTPUT', 'UNVERIFIED_EVIDENCE', 'INTERNAL_ERROR',
    'REQUEST_TIMEOUT',
})


def _claim_values(claim):
    return (claim.request_id, claim.transcript_revision_id, claim.claim_id, claim.target_id,
            claim.module, claim.claim_type, claim.content, claim.source_segment_ids)


def _claim_binding(execution_id, stage_metadata, claims):
    bindings = tuple((item.stage_id, item.association_binding, item.candidate_binding)
                     for item in stage_metadata if item.stage in STAGE_MODELS)
    material = (execution_id, bindings, tuple(_claim_values(claim) for claim in claims))
    return sha256(repr(material).encode()).digest()


def _candidate_binding(plan, stage, payload_json):
    return sha256(_source_plan_binding(plan) + stage.encode() + payload_json.encode()).digest()


def _temporal_values(section):
    if section is None:
        return None
    return tuple((item.target_id, item.raw_expression, item.resolution, item.expression_source_ids,
                  item.context_source_ids, item.review_reasons, item.pending_relationships) for item in section)


def _disposition_values(section):
    if section is None:
        return None
    return tuple((item.target_id, item.kind, item.cause, item.basis_claim_ids,
                  item.representative_target_id) for item in section)


def _mapping_values(section):
    if section is None:
        return None
    return tuple((item.module, item.public_id, item.target_id) for item in section)


def _publication_snapshot_binding(execution_id, claim_binding, verification_binding, stage, integrity,
                                  independent, publication, dispositions, target_map):
    material = (execution_id, claim_binding, verification_binding, stage, integrity,
                _temporal_values(independent), _temporal_values(publication),
                _disposition_values(dispositions), _mapping_values(target_map))
    return sha256(repr(material).encode()).digest()


def _list_snapshot(candidates, field_name):
    stage = 'action_extraction' if field_name == 'action_items' else 'decision_issue_extraction'
    return candidates.get(stage) or candidates.get('group_a')


def _candidate_targets(candidates):
    targets = []
    actions = {}
    summary_snapshot = candidates.get('summary_extraction') or candidates.get('group_b')
    if summary_snapshot is not None:
        summary = GroupBCandidate.model_validate_json(summary_snapshot.payload_json).meeting_summary
        if summary is not None:
            targets.append('summary')
            targets.extend(f'summary.key_topics[{index}]' for index in range(len(summary.key_topics)))
    for field_name, prefix in (('action_items', 'actions'), ('decision_log', 'decisions'),
                               ('open_issues', 'issues')):
        snapshot = _list_snapshot(candidates, field_name)
        if snapshot is not None:
            artifacts = getattr(GroupACandidate.model_validate_json(snapshot.payload_json), field_name)
            if artifacts is not None:
                targets.extend(f'{prefix}[{index}]' for index in range(len(artifacts)))
            if prefix == 'actions' and artifacts is not None:
                actions.update({f'actions[{index}]': item for index, item in enumerate(artifacts)})
    return tuple(targets), actions


@dataclass(frozen=True, slots=True)
class SyntheticEvaluationAuthorization:
    """Explicit in-process authorization for synthetic content snapshots."""

    purpose: str
    runtime_kind: Literal['synthetic_evaluation'] = 'synthetic_evaluation'

    def __post_init__(self):
        if (self.runtime_kind != 'synthetic_evaluation' or type(self.purpose) is not str
                or not self.purpose.strip() or self.purpose != self.purpose.strip()):
            raise ValueError('Invalid synthetic evaluation authorization.')


@dataclass(frozen=True, slots=True)
class StagePlanSnapshot:
    stage: str
    requested_modules: tuple[str, ...]
    max_output_tokens: int
    stage_identity: str | None = None


@dataclass(frozen=True, slots=True)
class ExecutionPlanSnapshot:
    strategy: Literal['grouped', 'hybrid-1-2-1-v1']
    requested_modules: tuple[str, ...]
    planned_stages: tuple[StagePlanSnapshot, ...]


@dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    stage: str
    stage_id: str
    candidate_binding: bytes = field(repr=False)
    payload_json: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class TemporalResultSnapshot:
    target_id: str
    raw_expression: str | None = field(repr=False)
    resolution: IndependentResolution | None
    expression_source_ids: tuple[str, ...]
    context_source_ids: tuple[str, ...]
    review_reasons: tuple[str, ...]
    pending_relationships: tuple[ValidatedVerificationRelationship, ...] = ()


@dataclass(frozen=True, slots=True)
class PublishedTargetMapping:
    module: str
    public_id: str
    target_id: str


@dataclass(frozen=True, slots=True)
class TerminalOutcome:
    kind: Literal['succeeded', 'failed', 'cancelled', 'authorization_stopped']
    http_status: int | None
    error_code: str | None
    failure_category: str | None


@dataclass(frozen=True, slots=True)
class EvaluationTraceSnapshot:
    schema_version: Literal['llm05-trace-v1']
    execution_id: str
    request_id: str
    meeting_id: str
    transcript_revision_id: str
    runtime_sha256: str | None
    generation_fingerprint: str | None
    extraction_completed_at: datetime | None
    execution_plan: ExecutionPlanSnapshot | None
    executed_stages: tuple[GenerationStageMetadata, ...]
    original_candidates: tuple[CandidateSnapshot, ...] | None
    claim_inventory: tuple[GroupedClaimIdentity, ...] | None
    claim_inventory_binding: bytes | None
    publication_stage: str | None
    publication_integrity: bytes | None = field(repr=False)
    publication_snapshot_binding: bytes | None = field(repr=False)
    verdicts: tuple[VerificationVerdictV15, ...] | None
    relationships: tuple[ValidatedVerificationRelationship, ...] | None
    verification_snapshot_binding: bytes | None = field(repr=False)
    independent_temporal_results: tuple[TemporalResultSnapshot, ...] | None
    publication_temporal_results: tuple[TemporalResultSnapshot, ...] | None
    dispositions: tuple[ArtifactDisposition, ...] | None
    published_target_map: tuple[PublishedTargetMapping, ...] | None
    terminal_outcome: TerminalOutcome
    response_sha256: str | None

    def validate(self):
        if (self.schema_version != 'llm05-trace-v1' or type(self.execution_id) is not str
                or not _DIGEST.fullmatch(self.execution_id) or any(type(value) is not str or not value for value in
                    (self.request_id, self.meeting_id, self.transcript_revision_id))
                or (self.runtime_sha256 is not None and
                    (type(self.runtime_sha256) is not str or not _DIGEST.fullmatch(self.runtime_sha256)))
                or self.generation_fingerprint is not None
                or (self.extraction_completed_at is not None and
                    (type(self.extraction_completed_at) is not datetime or self.extraction_completed_at.tzinfo is None
                     or self.extraction_completed_at.utcoffset() != timedelta(0)))
                or (self.claim_inventory_binding is not None and
                    (type(self.claim_inventory_binding) is not bytes or len(self.claim_inventory_binding) != 32))
                or (self.publication_stage is not None and self.publication_stage not in
                    ('mandatory', 'safeguarded', 'conflict', 'selected', 'validated'))
                or (self.publication_integrity is not None and
                    (type(self.publication_integrity) is not bytes or len(self.publication_integrity) != 32))
                or (self.publication_snapshot_binding is not None and
                    (type(self.publication_snapshot_binding) is not bytes or len(self.publication_snapshot_binding) != 32))
                or (self.verification_snapshot_binding is not None and
                    (type(self.verification_snapshot_binding) is not bytes
                     or len(self.verification_snapshot_binding) != 32))
                or (self.response_sha256 is not None and
                    (type(self.response_sha256) is not str or not _DIGEST.fullmatch(self.response_sha256)))
                or type(self.executed_stages) is not tuple
                or any(type(item) is not GenerationStageMetadata for item in self.executed_stages)
                or (self.original_candidates is not None and
                    (type(self.original_candidates) is not tuple or
                     any(type(item) is not CandidateSnapshot for item in self.original_candidates)))
                or (self.claim_inventory is not None and (type(self.claim_inventory) is not tuple or
                    any(type(item) is not GroupedClaimIdentity or item.request_id != self.request_id or
                        item.transcript_revision_id != self.transcript_revision_id for item in self.claim_inventory)))
                or (self.verdicts is not None and (type(self.verdicts) is not tuple or
                    any(type(item) is not VerificationVerdictV15 for item in self.verdicts)))
                or (self.relationships is not None and (type(self.relationships) is not tuple or
                    any(type(item) is not ValidatedVerificationRelationship for item in self.relationships)))
                or (self.independent_temporal_results is not None and
                    (type(self.independent_temporal_results) is not tuple or
                     any(type(item) is not TemporalResultSnapshot for item in self.independent_temporal_results)))
                or (self.publication_temporal_results is not None and
                    (type(self.publication_temporal_results) is not tuple or
                     any(type(item) is not TemporalResultSnapshot for item in self.publication_temporal_results)))
                or (self.dispositions is not None and (type(self.dispositions) is not tuple or
                    any(type(item) is not ArtifactDisposition for item in self.dispositions)))
                or (self.published_target_map is not None and (type(self.published_target_map) is not tuple or
                    any(type(item) is not PublishedTargetMapping for item in self.published_target_map)))
                or type(self.terminal_outcome) is not TerminalOutcome
                or self.terminal_outcome.kind not in ('succeeded', 'failed', 'cancelled', 'authorization_stopped')
                or self.terminal_outcome.failure_category not in (None, *_CATEGORIES)
                or self.terminal_outcome.error_code not in (None, *_ERROR_CODES)
                or (self.terminal_outcome.http_status is not None and
                    (type(self.terminal_outcome.http_status) is not int or not 100 <= self.terminal_outcome.http_status <= 599))):
            raise ValueError('Invalid evaluation trace snapshot.')
        stage_ids = set()
        first_context = None
        for index, stage in enumerate(self.executed_stages):
            stage.validate()
            if stage.stage_id in stage_ids:
                raise ValueError('Duplicate stage execution identity.')
            if stage.context.execution_id.hex() != self.execution_id:
                raise ValueError('Stage belongs to another execution.')
            request = stage.context.plan.request
            if (request.request_id != self.request_id or request.meeting.id != self.meeting_id
                    or request.transcript.revision_id != self.transcript_revision_id):
                raise ValueError('Stage request binding mismatch.')
            if first_context is None:
                first_context = stage.context
            elif (stage.context.execution_id != first_context.execution_id
                    or stage.context.plan._integrity != first_context.plan._integrity
                    or stage.context.verification_required != first_context.verification_required):
                raise ValueError('Stage execution context mismatch.')
            if index:
                previous = self.executed_stages[index - 1]
                if previous.outcome == 'failed' or stage.started_at < previous.completed_at:
                    raise ValueError('Executed stages are out of order.')
            stage_ids.add(stage.stage_id)
        if self.original_candidates is not None:
            seen = set()
            stages_by_id = {stage.stage_id: stage for stage in self.executed_stages}
            stages_by_name = {stage.stage: stage for stage in self.executed_stages}
            for item in self.original_candidates:
                if (item.stage in seen or type(item.payload_json) is not str
                        or type(item.stage_id) is not str or not item.stage_id
                        or type(item.candidate_binding) is not bytes or len(item.candidate_binding) != 32):
                    raise ValueError('Invalid original candidate snapshot.')
                seen.add(item.stage)
                stage_record = stages_by_id.get(item.stage_id)
                if stage_record is None or stage_record.stage != item.stage or stages_by_name.get(item.stage) is not stage_record:
                    raise ValueError('Candidate snapshot stage binding mismatch.')
                if item.candidate_binding != _candidate_binding(stage_record.plan, item.stage, item.payload_json):
                    raise ValueError('Candidate content binding mismatch.')
                if stage_record.candidate_observation_binding != candidate_observation_binding(
                        stage_record.context, item.stage, item.stage_id, item.payload_json):
                    raise ValueError('Candidate differs from the stage observation.')
                model = STAGE_MODELS[item.stage]
                model.model_validate_json(item.payload_json)
                if stage_record.outcome == 'succeeded' and item.candidate_binding != stage_record.candidate_binding:
                    raise ValueError('Candidate snapshot differs from validated source candidate.')
        observed_stage_ids = {stage.stage_id for stage in self.executed_stages
                              if stage.candidate_observation_binding is not None}
        snapshot_stage_ids = {item.stage_id for item in (self.original_candidates or ())}
        if observed_stage_ids != snapshot_stage_ids:
            raise ValueError('Candidate observations and snapshots differ.')
        if self.execution_plan is not None:
            if type(self.execution_plan) is not ExecutionPlanSnapshot:
                raise ValueError('Invalid execution plan snapshot.')
            planned = self.execution_plan.planned_stages
            if type(planned) is not tuple or any(type(item) is not StagePlanSnapshot for item in planned):
                raise ValueError('Invalid execution plan snapshot.')
            names = tuple(item.stage for item in planned)
            strategy = self.execution_plan.strategy
            if (strategy not in ('grouped', HYBRID_STRATEGY)
                    or type(self.execution_plan.requested_modules) is not tuple
                    or len(set(names)) != len(names)
                    or any(item.stage_identity != (hybrid_stage_identity(item.stage) if strategy == HYBRID_STRATEGY else None)
                           for item in planned)
                    or any(item.stage not in STAGE_MODELS and item.stage != 'verification'
                           or type(item.requested_modules) is not tuple or type(item.max_output_tokens) is not int
                           or item.max_output_tokens <= 0 for item in planned)
                    or tuple(item.stage for item in self.executed_stages) != names[:len(self.executed_stages)]
                    or any(record.requested_modules != plan.requested_modules
                           for record, plan in zip(self.executed_stages, planned, strict=False))
                    or any(record.effective_settings.max_output_tokens != plan.max_output_tokens
                           for record, plan in zip(self.executed_stages, planned, strict=False))):
                raise ValueError('Invalid execution plan snapshot.')
            if first_context is not None:
                expected = first_context.execution_stages
                expected_modules = first_context.plan.request.extraction.requested_modules
                expected_strategy = HYBRID_STRATEGY if first_context.plan.profile == HYBRID_PROFILE else 'grouped'
                if (strategy != expected_strategy or self.execution_plan.requested_modules != tuple(expected_modules)
                        or tuple((item.stage, item.requested_modules) for item in planned) != expected):
                    raise ValueError('Execution plan differs from effective request plan.')
        if self.claim_inventory is None:
            if (self.claim_inventory_binding is not None or self.verdicts is not None or self.relationships is not None
                    or self.verification_snapshot_binding is not None):
                raise ValueError('Verification sections lack their claim inventory.')
        else:
            claim_ids = tuple(item.claim_id for item in self.claim_inventory)
            if (len(set(claim_ids)) != len(claim_ids)
                    or self.claim_inventory_binding != _claim_binding(self.execution_id, self.executed_stages,
                                                                      self.claim_inventory)):
                raise ValueError('Claim inventory binding mismatch.')
            request = first_context.plan.request if first_context is not None else None
            segment_ids = set() if request is None else {segment.id for segment in request.transcript.segments}
            if any(not set(item.source_segment_ids).issubset(segment_ids) for item in self.claim_inventory):
                raise ValueError('Claim provenance is outside the request transcript.')
            verification = next((item for item in self.executed_stages if item.stage == 'verification'), None)
            if self.verdicts is not None or self.relationships is not None:
                if (self.verdicts is None or self.relationships is None or self.extraction_completed_at is None
                        or self.verification_snapshot_binding is None or verification is None):
                    raise ValueError('Observed verifier output is incomplete.')
                validate_verification_inventory(self.claim_inventory, self.verdicts, self.relationships)
                group_records = tuple(item for item in self.executed_stages if item.stage in STAGE_MODELS)
                group_bindings = {item.stage: item.candidate_binding for item in group_records}
                source_binding = group_binding(first_context.plan, group_bindings)
                expected_verification_binding = _verification_binding_components(
                            verification.context, source_binding, group_records, self.extraction_completed_at,
                            self.verdicts, self.relationships)
                if (self.extraction_completed_at < max(item.completed_at for item in group_records)
                        or self.verification_snapshot_binding != expected_verification_binding
                        or (verification.outcome == 'succeeded'
                            and verification.verification_binding != expected_verification_binding)
                        or (verification.outcome == 'failed' and verification.verification_binding is not None)):
                    raise ValueError('Verifier result is not bound to this extraction attempt.')
            elif self.verification_snapshot_binding is not None:
                raise ValueError('Verifier binding exists without observed verdicts.')
        if self.terminal_outcome.kind == 'succeeded' and self.response_sha256 is None:
            raise ValueError('Successful trace requires a response digest.')
        if self.terminal_outcome.kind == 'succeeded' and any(value is None for value in
                (self.execution_plan, self.original_candidates, self.claim_inventory, self.verdicts,
                 self.relationships, self.independent_temporal_results, self.publication_temporal_results,
                 self.dispositions, self.published_target_map)):
            raise ValueError('Successful trace is incomplete.')
        if self.terminal_outcome.kind == 'succeeded':
            candidates = {item.stage: item for item in self.original_candidates}
            original_targets, _ = _candidate_targets(candidates)
            disposition_targets = tuple(item.target_id for item in self.dispositions)
            retained_targets = {item.target_id for item in self.dispositions if item.kind == 'retained'}
            mapped_targets = {item.target_id for item in self.published_target_map}
            public_ids = tuple(item.public_id for item in self.published_target_map)
            if (tuple(original_targets) != disposition_targets or len(set(disposition_targets)) != len(disposition_targets)
                    or retained_targets != mapped_targets or len(mapped_targets) != len(self.published_target_map)
                    or len(set(public_ids)) != len(public_ids)):
                raise ValueError('Successful trace omits original target accounting or public mapping.')
        if self.original_candidates is not None:
            candidates = {item.stage: item for item in self.original_candidates}
            original_targets, action_candidates = _candidate_targets(candidates)
            target_set = set(original_targets)
            target_positions = {target: index for index, target in enumerate(original_targets)}
            claim_by_id = {} if self.claim_inventory is None else {
                item.claim_id: item for item in self.claim_inventory}
            request = None if first_context is None else first_context.plan.request
            segment_ids = set() if request is None else {item.id for item in request.transcript.segments}
            source_order = {} if request is None else {
                item.id: (item.start, index) for index, item in enumerate(request.transcript.segments)}
            if self.dispositions is not None:
                seen_targets = set()
                previous_position = -1
                for disposition in self.dispositions:
                    disposition.__post_init__()
                    if (disposition.target_id not in target_set or disposition.target_id in seen_targets
                            or target_positions[disposition.target_id] <= previous_position):
                        raise ValueError('Disposition is not bound to an original target.')
                    seen_targets.add(disposition.target_id)
                    previous_position = target_positions[disposition.target_id]
                    if disposition.kind != 'source_invalid':
                        basis = [claim_by_id.get(claim_id) for claim_id in disposition.basis_claim_ids]
                        if any(claim is None for claim in basis):
                            raise ValueError('Disposition references an unknown claim.')
                        if disposition.kind == 'duplicate_suppressed':
                            representative = disposition.representative_target_id
                            if representative not in target_set:
                                raise ValueError('Duplicate representative is not an original target.')
                            representative_disposition = next((item for item in self.dispositions
                                if item.target_id == representative), None)
                            if (representative_disposition is None or representative_disposition.kind != 'retained'
                                    or any(claim.target_id not in (disposition.target_id, representative) for claim in basis)
                                    or not any(relation.kind == 'duplicate'
                                        and {claim_by_id[relation.left_claim_id].target_id,
                                             claim_by_id[relation.right_claim_id].target_id}
                                            == {disposition.target_id, representative}
                                        for relation in (self.relationships or ())
                                        if relation.left_claim_id in claim_by_id and relation.right_claim_id in claim_by_id)):
                                raise ValueError('Duplicate disposition lacks its validated representative relationship.')
                        elif any(claim.target_id != disposition.target_id for claim in basis):
                            raise ValueError('Disposition claim belongs to another target.')
            if self.claim_inventory is None and any((self.independent_temporal_results,
                    self.publication_temporal_results, self.dispositions, self.published_target_map)):
                raise ValueError('Publication snapshots lack an observed claim inventory.')
            action_targets = set(action_candidates)
            for section in (self.independent_temporal_results, self.publication_temporal_results):
                if section is None:
                    continue
                seen_temporal_targets = set()
                previous = -1
                for result in section:
                    if (result.target_id not in action_targets or result.target_id in seen_temporal_targets
                            or target_positions[result.target_id] <= previous
                            or (result.raw_expression is not None and type(result.raw_expression) is not str)
                            or type(result.expression_source_ids) is not tuple
                            or type(result.context_source_ids) is not tuple
                            or type(result.review_reasons) is not tuple
                            or any(type(value) is not str for value in (*result.expression_source_ids,
                                                                         *result.context_source_ids,
                                                                         *result.review_reasons))):
                        raise ValueError('Temporal result is not bound to an original Action.')
                    seen_temporal_targets.add(result.target_id)
                    previous = target_positions[result.target_id]
                    original_action = action_candidates[result.target_id]
                    raw_id = f'{result.target_id}.raw_due_expression'
                    raw_claim = claim_by_id.get(raw_id)
                    candidate_sources = tuple(original_action.temporal_source_segment_ids)
                    if (len(set(candidate_sources)) != len(candidate_sources)
                            or any(source not in source_order for source in candidate_sources)):
                        raise ValueError('Invalid original temporal sources.')
                    canonical_sources = tuple(sorted(candidate_sources, key=source_order.__getitem__))
                    if original_action.raw_due_expression is not None:
                        if (raw_claim is None or raw_claim.target_id != result.target_id
                                or raw_claim.module != 'action_items' or raw_claim.claim_type != 'raw_due_expression'
                                or raw_claim.content != original_action.raw_due_expression
                                or raw_claim.source_segment_ids != canonical_sources):
                            raise ValueError('Temporal claim differs from original candidate evidence.')
                        original_sources = raw_claim.source_segment_ids
                    else:
                        original_sources = ()
                    pending = result.pending_relationships
                    if type(pending) is not tuple:
                        raise ValueError('Invalid pending relationships.')
                    if pending:
                        expected_pending = tuple(r for r in (self.relationships or ())
                            if r.kind == 'conflict' and raw_id in (r.left_claim_id, r.right_claim_id))
                        if (section is not self.independent_temporal_results or pending != expected_pending
                                or raw_claim is None or result.raw_expression is None
                                or result.resolution is not None or result.expression_source_ids or result.context_source_ids
                                or not any(v.claim == raw_claim and v.status == 'supported' for v in (self.verdicts or ()))
                                or raw_span_matches(result.raw_expression, raw_claim.source_segment_ids,
                                                    tuple(request.transcript.segments))):
                            raise ValueError('Invalid pending temporal conflict.')
                    if ((result.raw_expression is not None and not pending and result.expression_source_ids != original_sources)
                            or (result.raw_expression is not None and result.resolution is None and not pending)
                            or (result.raw_expression is None and result.expression_source_ids not in ((), original_sources))
                            or (result.raw_expression is None and result.resolution is not None)
                            or (original_action.raw_due_expression is None and
                                (result.raw_expression is not None or result.expression_source_ids or result.context_source_ids))
                            or not set(result.expression_source_ids).issubset(segment_ids)
                            or not set(result.context_source_ids).issubset(segment_ids)
                            or (result.raw_expression is not None
                                and result.raw_expression != original_action.raw_due_expression)):
                        raise ValueError('Temporal provenance differs from the original Action.')
                    if result.context_source_ids:
                        context_claim = claim_by_id.get(f'{result.target_id}.temporal_context')
                        if (context_claim is None or context_claim.module != 'action_items'
                                or context_claim.claim_type != 'temporal_context'
                                or result.context_source_ids != context_claim.source_segment_ids
                                or not any(v.claim == context_claim and v.status == 'supported' for v in (self.verdicts or ()))
                                or not any(v.claim.claim_id == f'{result.target_id}.raw_due_expression' and v.status == 'supported'
                                           for v in (self.verdicts or ()))):
                            raise ValueError('Temporal context is not bound to its own claim.')
                    resolution = result.resolution
                    if resolution is not None:
                        if (type(resolution) is not IndependentResolution
                                or resolution.status not in ('exact_date', 'date_range', 'unresolved')
                                or type(resolution.needs_review) is not bool
                                or type(resolution.source_segment_ids) is not tuple):
                            raise ValueError('Invalid temporal resolution snapshot.')
                        expected_sources = result.expression_source_ids
                        if resolution.status != 'unresolved' and result.context_source_ids:
                            order = {s.id: (s.start, index) for index, s in enumerate(request.transcript.segments)}
                            expected_sources = tuple(sorted(set(result.expression_source_ids) | set(result.context_source_ids), key=order.__getitem__))
                        if resolution.source_segment_ids != expected_sources:
                            raise ValueError('Temporal resolution provenance differs from used evidence.')
                        fields = (resolution.resolved_date, resolution.start_date, resolution.end_date)
                        if any(value is not None and type(value) is not str for value in fields):
                            raise ValueError('Invalid temporal date snapshot.')
                        if (resolution.status == 'exact_date'
                                and (resolution.resolved_date is None or resolution.start_date is not None
                                     or resolution.end_date is not None or resolution.needs_review)):
                            raise ValueError('Invalid exact-date resolution snapshot.')
                        if (resolution.status == 'date_range'
                                and (resolution.resolved_date is not None or resolution.start_date is None
                                     or resolution.end_date is None or not resolution.needs_review)):
                            raise ValueError('Invalid date-range resolution snapshot.')
                        if resolution.status == 'date_range' and 'date_range_needs_confirmation' not in result.review_reasons:
                            raise ValueError('Date-range result lacks review reason.')
                        if (resolution.status == 'unresolved'
                                and (any(value is not None for value in fields) or not resolution.needs_review)):
                            raise ValueError('Unresolved temporal result contains a computed date.')
                        if resolution.status == 'unresolved' and 'temporal_unresolved' not in result.review_reasons:
                            raise ValueError('Unresolved temporal result lacks review reason.')
                        if result.raw_expression is None:
                            raise ValueError('A cleared temporal expression has a resolution.')
                    _validate_review_reasons(result.review_reasons)
            if self.independent_temporal_results is not None and self.publication_temporal_results is not None:
                independent_by_target = {item.target_id: item for item in self.independent_temporal_results}
                publication_targets = {item.target_id for item in self.publication_temporal_results}
                if not publication_targets.issubset(independent_by_target):
                    raise ValueError('Publication introduced a temporal target.')
                for target in independent_by_target.keys() - publication_targets:
                    disposition = next((item for item in (self.dispositions or ()) if item.target_id == target), None)
                    if (disposition is None or disposition.kind != 'rejected'
                            or disposition.cause != 'raw_evidence_invalid'
                            or disposition.basis_claim_ids != (f'{target}.raw_due_expression',)
                            or not independent_by_target[target].pending_relationships):
                        raise ValueError('Temporal target removal lacks conflict rejection.')
                for published in self.publication_temporal_results:
                    original = independent_by_target[published.target_id]
                    if original.pending_relationships and (published.raw_expression is not None or published.resolution is not None):
                        raise ValueError('Pending temporal conflict was not cleared.')
                    if (published.raw_expression is not None and (published.expression_source_ids != original.expression_source_ids
                            or published.context_source_ids != original.context_source_ids
                            or published.raw_expression != original.raw_expression)):
                        raise ValueError('Publication temporal result changed its independent provenance.')
                    if published.raw_expression is None:
                        if published.resolution is not None:
                            raise ValueError('Cleared publication expression has a resolution.')
                    elif published.resolution != original.resolution:
                        downgraded = published.resolution
                        if (type(downgraded) is not IndependentResolution
                                or downgraded.status != 'unresolved'
                                or any(value is not None for value in (downgraded.resolved_date,
                                                                       downgraded.start_date, downgraded.end_date))
                                or not downgraded.needs_review
                                or 'temporal_unresolved' not in published.review_reasons
                                or 'conflicting_statements' not in published.review_reasons):
                            raise ValueError('Publication temporal result is not a safe downgrade.')
            if self.published_target_map is not None:
                if request is None or self.dispositions is None:
                    raise ValueError('Public target map lacks publication state.')
                retained = {item.target_id for item in self.dispositions if item.kind == 'retained'}
                if len({item.target_id for item in self.published_target_map}) != len(self.published_target_map):
                    raise ValueError('Duplicate public target mapping.')
                mapped_by_module = {}
                for item in self.published_target_map:
                    if (type(item.module) is not str or type(item.public_id) is not str
                            or type(item.target_id) is not str or item.target_id not in retained):
                        raise ValueError('Public mapping target was not retained.')
                    if item.target_id == 'summary' or item.target_id.startswith('summary.key_topics['):
                        expected_module = 'meeting_summary'
                    elif item.target_id.startswith('actions['):
                        expected_module = 'action_items'
                    elif item.target_id.startswith('decisions['):
                        expected_module = 'decision_log'
                    elif item.target_id.startswith('issues['):
                        expected_module = 'open_issues'
                    else:
                        raise ValueError('Unknown public mapping target.')
                    if item.module != expected_module or not item.public_id:
                        raise ValueError('Public mapping module is incompatible with its target.')
                    mapped_by_module.setdefault(item.module, []).append(item)
                if self.terminal_outcome.kind == 'succeeded' and {
                        item.target_id for item in self.published_target_map} != retained:
                    raise ValueError('Public mapping does not cover retained targets.')
                if any(target.startswith('summary.key_topics[') for target in retained) and 'summary' not in retained:
                    raise ValueError('Retained topic has no retained summary.')
                if any((item.module, item.target_id) == ('meeting_summary', 'summary')
                       and item.public_id != 'meeting_summary' for item in self.published_target_map):
                    raise ValueError('Summary public identity is invalid.')
                starts = {} if request is None else {segment.id: segment.start for segment in request.transcript.segments}
                expected_map = []
                if 'summary' in retained:
                    expected_map.append(PublishedTargetMapping('meeting_summary', 'meeting_summary', 'summary'))
                topics = sorted((target for target in retained if target.startswith('summary.key_topics[')),
                                key=lambda target: target_positions[target])
                expected_map.extend(PublishedTargetMapping('meeting_summary', f'meeting_summary.key_topics[{index}]', target)
                                    for index, target in enumerate(topics))
                for module, prefix, field_name in (
                        ('action_items', 'ACT', 'action_items'), ('decision_log', 'DEC', 'decision_log'),
                        ('open_issues', 'ISS', 'open_issues')):
                    entries = mapped_by_module.get(module, [])
                    if not entries:
                        continue
                    snapshot = _list_snapshot(candidates, field_name)
                    if snapshot is None:
                        raise ValueError('Public target mapping lacks its candidate source.')
                    group_a = GroupACandidate.model_validate_json(snapshot.payload_json)
                    field_values = getattr(group_a, field_name)
                    ordered = []
                    for item in entries:
                        index = int(item.target_id[item.target_id.index('[') + 1:-1])
                        source_ids = tuple(field_values[index].source_segment_ids)
                        if not source_ids or any(source_id not in starts for source_id in source_ids):
                            raise ValueError('Public mapping has invalid source provenance.')
                        ordered.append((min(starts[source_id] for source_id in source_ids), index, item))
                    ordered.sort(key=lambda value: (value[0], value[1]))
                    expected_map.extend(PublishedTargetMapping(module, f'{prefix}-{number:03d}', item.target_id)
                                         for number, (_, _, item) in enumerate(ordered, 1))
                if tuple(expected_map) != self.published_target_map:
                    raise ValueError('Public target mapping differs from deterministic publication order.')
        publication_observed = any(value is not None for value in (
            self.independent_temporal_results, self.publication_temporal_results,
            self.dispositions, self.published_target_map))
        if publication_observed:
            verification_binding = next((item.verification_binding for item in self.executed_stages
                                         if item.stage == 'verification'), None)
            if (self.publication_stage is None or self.publication_integrity is None
                    or self.publication_snapshot_binding != _publication_snapshot_binding(
                        self.execution_id, self.claim_inventory_binding, verification_binding,
                        self.publication_stage, self.publication_integrity,
                        self.independent_temporal_results, self.publication_temporal_results,
                        self.dispositions, self.published_target_map)):
                raise ValueError('Publication snapshot is not bound to its trusted publication state.')
        elif any(value is not None for value in (self.publication_stage, self.publication_integrity,
                                                 self.publication_snapshot_binding)):
            raise ValueError('Publication binding exists without observed publication state.')
        return self


class EvaluationTraceSession:
    """One authorized synthetic request attempt; never shared across calls."""

    __slots__ = (
        '_authorization', '_request', '_sink', '_runtime_sha256', '_stage_budgets', '_context',
        '_stage_diagnostics', '_candidates', '_extraction', '_verified', '_mandatory',
        '_safeguarded', '_conflict', '_selected', '_validated', '_response', '_terminal', '_trace',
    )

    def __init__(self, request, authorization: SyntheticEvaluationAuthorization, *, sink,
                 runtime_sha256=None, stage_budgets=None):
        if type(authorization) is not SyntheticEvaluationAuthorization or not callable(sink):
            raise ValueError('Evaluation snapshots require explicit synthetic authorization and a sink.')
        authorization.__post_init__()
        if runtime_sha256 is not None and (type(runtime_sha256) is not str or not _DIGEST.fullmatch(runtime_sha256)):
            raise ValueError('Invalid runtime digest.')
        self._authorization = authorization
        self._request = request
        self._sink = sink
        self._runtime_sha256 = runtime_sha256
        self._stage_budgets = dict(stage_budgets or {})
        self._context = None
        self._stage_diagnostics = None
        self._candidates = {}
        self._extraction = self._verified = None
        self._mandatory = self._safeguarded = self._conflict = self._selected = None
        self._validated = self._response = None
        self._terminal = self._trace = None

    @property
    def authorized(self):
        return self._authorization.runtime_kind == 'synthetic_evaluation'

    def make_stage_diagnostics(self, context: RequestExecutionContext):
        stage_diagnostics = RequestStageDiagnostics(context, evaluation_trace=self)
        request = context.plan.request
        if (request.request_id != self._request.request_id or request.meeting.id != self._request.meeting.id
                or request.transcript.revision_id != self._request.transcript.revision_id or self._context is not None):
            raise ValueError('Trace does not match this request attempt.')
        self._context = context
        self._stage_diagnostics = stage_diagnostics
        return self._stage_diagnostics

    def record_candidate(self, stage, candidate, stage_id):
        if not self.authorized or self._context is None or stage not in dict(self._context.plan.stages):
            raise ValueError('Candidate capture is not authorized.')
        model = STAGE_MODELS[stage]
        if (type(candidate) is not model or stage in self._candidates
                or type(stage_id) is not str or not stage_id):
            raise ValueError('Invalid candidate snapshot.')
        payload_json = candidate.model_dump_json()
        self._candidates[stage] = (stage_id, _candidate_binding(self._context.plan, stage, payload_json), payload_json)

    def record_extraction(self, extraction):
        from app.services.grouped_execution_models import GroupedExecutionResult
        if type(extraction) is not GroupedExecutionResult:
            raise ValueError('Invalid extraction snapshot.')
        first_context = extraction.executed_groups[0].metadata.context
        if (self._context is None or first_context is not self._context
                or extraction.source_validated.plan.request.request_id != self._request.request_id
                or extraction.source_validated.plan.request.meeting.id != self._request.meeting.id
                or extraction.source_validated.plan.request.transcript.revision_id != self._request.transcript.revision_id):
            raise ValueError('Extraction does not match this trace.')
        for group in extraction.executed_groups:
            metadata = group.metadata
            captured = self._candidates.get(metadata.stage)
            if (captured is None or captured[0] != metadata.stage_id
                    or captured[1] != metadata.candidate_binding
                    or captured[2] != group.source_validated._original_json):
                raise ValueError('Extraction candidate differs from the observed candidate.')
        self._extraction = extraction

    def record_verification(self, verified):
        from app.services.grouped_verification_models import ValidatedV15Output
        if type(verified) is not ValidatedV15Output:
            raise ValueError('Invalid verifier snapshot.')
        if (self._extraction is None or verified.extraction is not self._extraction
                or not hasattr(verified, 'verdicts') or not hasattr(verified, 'relationships')):
            raise ValueError('Verifier result does not match this trace.')
        self._verified = verified

    def record_publication_stage(self, name, value):
        expected = {
            'mandatory': '_mandatory', 'safeguarded': '_safeguarded', 'conflict': '_conflict',
            'selected': '_selected', 'validated': '_validated',
        }.get(name)
        if expected is None:
            raise ValueError('Unknown publication snapshot stage.')
        from app.services.grouped_publication_models import GroupedMandatoryValidatedExtraction
        from app.services.grouped_safeguards import GroupedSafeguardedExtraction
        from app.services.grouped_conflicts import GroupedConflictProcessedExtraction
        from app.services.grouped_duplicates import GroupedDuplicateSelectedExtraction
        from app.services.grouped_final_publication import GroupedValidatedExtraction
        expected_types = {
            'mandatory': GroupedMandatoryValidatedExtraction,
            'safeguarded': GroupedSafeguardedExtraction,
            'conflict': GroupedConflictProcessedExtraction,
            'selected': GroupedDuplicateSelectedExtraction,
            'validated': GroupedValidatedExtraction,
        }
        if type(value) is not expected_types[name]:
            raise ValueError('Invalid publication snapshot.')
        setattr(self, expected, value)

    def record_response(self, validated, response):
        if self._validated is not validated:
            raise ValueError('Response does not match the completed publication snapshot.')
        payload = response.model_dump(mode='json')
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
        self._response = (response, sha256(encoded).hexdigest())

    def _plan_snapshot(self):
        if self._context is None:
            return None
        plan = self._context.plan
        stages = []
        for stage, mask in self._context.execution_stages:
            budget = self._stage_budgets.get(stage)
            if type(budget) is not int or budget <= 0:
                matching = next((item for item in self._stage_diagnostics._records if item.stage == stage), None)
                budget = matching.effective_settings.max_output_tokens if matching is not None else None
            if type(budget) is not int or budget <= 0:
                return None
            identity = hybrid_stage_identity(stage) if plan.profile == HYBRID_PROFILE else None
            stages.append(StagePlanSnapshot(stage, mask, budget, identity))
        return ExecutionPlanSnapshot(HYBRID_STRATEGY if plan.profile == HYBRID_PROFILE else 'grouped', tuple(plan.request.extraction.requested_modules), tuple(stages))

    @staticmethod
    def _temporal_snapshot(target_id, raw, temporal, pending_relationships=()):
        if temporal is None:
            return TemporalResultSnapshot(target_id, raw, None, (), (), (), pending_relationships)
        return TemporalResultSnapshot(target_id, raw, temporal.resolution, temporal.expression_source_ids,
                                      temporal.context_source_ids, temporal.review_reasons)

    def _temporal_sections(self):
        independent = publication = None
        if self._safeguarded is not None:
            independent = tuple(self._temporal_snapshot(item.target_id, item.raw_due_expression, item.temporal, item.pending_relationships)
                                for item in self._safeguarded.actions)
        if self._conflict is not None:
            publication = tuple(TemporalResultSnapshot(item.target_id, item.raw_due_expression,
                item.publication_resolution, item.independent_temporal.expression_source_ids
                if item.independent_temporal is not None else (),
                item.independent_temporal.context_source_ids if item.independent_temporal is not None else (),
                item.temporal_review_reasons) for item in self._conflict.actions)
        return independent, publication

    def _public_target_map(self):
        if self._validated is None or self._response is None:
            return None
        response = self._response[0]
        return published_target_map(self._request, self._validated, response)

    def _build_trace(self):
        request = self._request
        records = () if self._stage_diagnostics is None else self._stage_diagnostics._records
        independent, publication = self._temporal_sections()
        verified = self._verified
        validated = self._validated
        claims = None if self._extraction is None else self._extraction.source_validated.claims
        claims_binding = (None if claims is None else
                          _claim_binding(self._context.execution_id.hex(), records, claims))
        dispositions = (validated.dispositions if validated is not None else
            self._selected.conflict_processed.dispositions if self._selected is not None else
            self._conflict.dispositions if self._conflict is not None else
            self._safeguarded.dispositions if self._safeguarded is not None else
            self._mandatory.dispositions if self._mandatory is not None else None)
        target_map = self._public_target_map()
        publication_stage = publication_integrity = publication_binding = None
        publication_source = next(((name, value) for name, value in (
            ('validated', self._validated), ('selected', self._selected), ('conflict', self._conflict),
            ('safeguarded', self._safeguarded), ('mandatory', self._mandatory)) if value is not None), None)
        if publication_source is not None:
            publication_stage, publication_integrity = publication_source[0], publication_source[1]._integrity
        if any(value is not None for value in (independent, publication, dispositions, target_map)):
            verification_binding = next((item.verification_binding for item in records
                                         if item.stage == 'verification'), None)
            publication_binding = _publication_snapshot_binding(
                self._context.execution_id.hex(), claims_binding, verification_binding,
                publication_stage, publication_integrity, independent, publication, dispositions, target_map)
        return EvaluationTraceSnapshot(
            'llm05-trace-v1',
            self._context.execution_id.hex() if self._context is not None else token_hex(32),
            request.request_id, request.meeting.id, request.transcript.revision_id,
            self._runtime_sha256,
            None,
            None if self._extraction is None else self._extraction.extraction_completed_at,
            self._plan_snapshot(), records,
            tuple(CandidateSnapshot(stage, values[0], values[1], values[2]) for stage, values in
                  sorted(self._candidates.items(), key=lambda pair: pair[0])) if self._candidates else None,
            claims, claims_binding, publication_stage, publication_integrity, publication_binding,
            None if verified is None else verified.verdicts,
            None if verified is None else verified.relationships,
            None if verified is None else verified._integrity,
            independent, publication,
            dispositions, target_map, self._terminal,
            None if self._response is None else self._response[1],
        ).validate()

    @staticmethod
    def _failure(error):
        from asyncio import CancelledError
        from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
        from app.providers.errors import (ProviderConfigurationError, ProviderError, ProviderRateLimitError,
            ProviderTimeoutError, ProviderTruncatedResponseError)
        from app.services.validation_models import ValidationStageFailure

        if isinstance(error, CancelledError):
            return TerminalOutcome('cancelled', None, None, 'cancelled')
        code = getattr(error, 'code', None)
        if isinstance(error, (ExtractionRequestTimeoutError, TimeoutError)):
            code = 'REQUEST_TIMEOUT'
        elif isinstance(error, ProviderError):
            code = error.code
        elif isinstance(error, ValidationStageFailure):
            code = error.code
        elif isinstance(error, ExtractionServiceError):
            code = error.code
        if isinstance(error, ProviderTruncatedResponseError):
            category = 'provider_truncated'
        elif isinstance(error, ProviderConfigurationError):
            category = 'configuration'
        elif isinstance(error, ProviderRateLimitError):
            category = 'provider_rate_limit'
        elif isinstance(error, ProviderTimeoutError) or code == 'REQUEST_TIMEOUT':
            category = 'provider_timeout' if isinstance(error, ProviderTimeoutError) else 'request_timeout'
        elif isinstance(error, ProviderError):
            category = 'provider_failure'
        else:
            category = getattr(error, 'diagnostic_category', None)
            if category is None and code == 'PROVIDER_CONFIGURATION_ERROR':
                category = 'configuration'
            elif category is None and code == 'INVALID_STRUCTURED_OUTPUT':
                category = 'verdict_schema_invalid'
            if category not in _CATEGORIES:
                category = 'evidence_rejected' if code == 'UNVERIFIED_EVIDENCE' else 'internal_invariant'
        return TerminalOutcome('failed', HTTP_STATUS_BY_ERROR.get(code), code, category)

    def finish_success(self, validated, response):
        self.record_response(validated, response)
        self._terminal = TerminalOutcome('succeeded', None, None, None)
        self._publish()

    def finish_failure(self, error):
        outcome = self._failure(error)
        records = () if self._stage_diagnostics is None else self._stage_diagnostics._records
        if (records and records[-1].outcome == 'failed'
                and records[-1].error_code == outcome.error_code):
            outcome = TerminalOutcome(outcome.kind, outcome.http_status, outcome.error_code,
                                      records[-1].failure_category)
        self._terminal = outcome
        self._publish()

    def _publish(self):
        if self._trace is not None:
            return
        try:
            trace = self._build_trace()
            self._sink(trace)
            self._trace = trace
        except Exception:
            # Evaluation storage is best-effort and cannot alter business outcomes.
            self._trace = False

    @property
    def trace(self):
        return self._trace if isinstance(self._trace, EvaluationTraceSnapshot) else None



def published_target_map(request, validated, response):
    result = []
    if response.modules.meeting_summary is not None:
        result.append(PublishedTargetMapping('meeting_summary', 'meeting_summary', 'summary'))
        result.extend(PublishedTargetMapping('meeting_summary', f'meeting_summary.key_topics[{index}]', item.target_id)
                      for index, item in enumerate(validated.topics))
    starts = {segment.id: segment.start for segment in request.transcript.segments}
    for module, entries, public_entries in (
        ('action_items', validated.actions, response.modules.action_items),
        ('decision_log', validated.decisions, response.modules.decision_log),
        ('open_issues', validated.issues, response.modules.open_issues),
    ):
        if public_entries is not None:
            ordered = []
            for entry in entries:
                original = json.loads(entry.source.original_candidate_json)
                timestamp = min(starts[source_id] for source_id in original['source_segment_ids'])
                index = int(entry.target_id[entry.target_id.rfind('[') + 1:-1])
                ordered.append((timestamp, index, entry))
            ordered.sort(key=lambda item: (item[0], item[1]))
            result.extend(PublishedTargetMapping(module, public.id, entry.target_id)
                          for (_, _, entry), public in zip(ordered, public_entries, strict=True))
    return tuple(result)
