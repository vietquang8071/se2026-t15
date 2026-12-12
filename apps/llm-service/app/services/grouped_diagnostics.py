"""Opt-in, request-local snapshots for authorized synthetic evaluation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_hex
from typing import Literal

from app.schemas.candidates import GroupACandidate, GroupBCandidate
from app.schemas.errors import HTTP_STATUS_BY_ERROR
from app.services.grouped_execution_models import (
    GenerationStageMetadata,
    RequestExecutionContext,
    RequestStageDiagnostics,
)
from app.services.grouped_publication_models import ArtifactDisposition
from app.services.grouped_temporal import IndependentResolution
from app.services.grouped_claims import GroupedClaimIdentity
from app.services.grouped_verification_models import (
    ValidatedVerificationRelationship,
    VerificationVerdictV15,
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


@dataclass(frozen=True, slots=True)
class ExecutionPlanSnapshot:
    strategy: Literal['grouped']
    requested_modules: tuple[str, ...]
    planned_stages: tuple[StagePlanSnapshot, ...]


@dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    stage: Literal['group_a', 'group_b']
    payload_json: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class TemporalResultSnapshot:
    target_id: str
    raw_expression: str | None = field(repr=False)
    resolution: IndependentResolution | None
    expression_source_ids: tuple[str, ...]
    context_source_ids: tuple[str, ...]
    review_reasons: tuple[str, ...]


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
    execution_plan: ExecutionPlanSnapshot | None
    executed_stages: tuple[GenerationStageMetadata, ...]
    original_candidates: tuple[CandidateSnapshot, ...] | None
    claim_inventory: tuple[GroupedClaimIdentity, ...] | None
    verdicts: tuple[VerificationVerdictV15, ...] | None
    relationships: tuple[ValidatedVerificationRelationship, ...] | None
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
                or (self.generation_fingerprint is not None and
                    (type(self.generation_fingerprint) is not str or not _DIGEST.fullmatch(self.generation_fingerprint)))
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
            if index:
                previous = self.executed_stages[index - 1]
                if previous.outcome == 'failed' or stage.started_at < previous.completed_at:
                    raise ValueError('Executed stages are out of order.')
            stage_ids.add(stage.stage_id)
        if self.original_candidates is not None:
            seen = set()
            for item in self.original_candidates:
                if item.stage in seen or type(item.payload_json) is not str:
                    raise ValueError('Invalid original candidate snapshot.')
                seen.add(item.stage)
                model = GroupACandidate if item.stage == 'group_a' else GroupBCandidate
                model.model_validate_json(item.payload_json)
                if item.stage not in {stage.stage for stage in self.executed_stages}:
                    raise ValueError('Candidate snapshot has no executed stage.')
        if self.execution_plan is not None:
            if type(self.execution_plan) is not ExecutionPlanSnapshot:
                raise ValueError('Invalid execution plan snapshot.')
            planned = self.execution_plan.planned_stages
            if type(planned) is not tuple or any(type(item) is not StagePlanSnapshot for item in planned):
                raise ValueError('Invalid execution plan snapshot.')
            names = tuple(item.stage for item in planned)
            if (self.execution_plan.strategy != 'grouped'
                    or type(self.execution_plan.requested_modules) is not tuple
                    or len(set(names)) != len(names)
                    or any(item.stage not in ('group_a', 'group_b', 'verification')
                           or type(item.requested_modules) is not tuple or type(item.max_output_tokens) is not int
                           or item.max_output_tokens <= 0 for item in planned)
                    or tuple(item.stage for item in self.executed_stages) != names[:len(self.executed_stages)]
                    or any(record.requested_modules != plan.requested_modules
                           for record, plan in zip(self.executed_stages, planned, strict=False))):
                raise ValueError('Invalid execution plan snapshot.')
        if self.terminal_outcome.kind == 'succeeded' and self.response_sha256 is None:
            raise ValueError('Successful trace requires a response digest.')
        if self.terminal_outcome.kind == 'succeeded' and any(value is None for value in
                (self.execution_plan, self.original_candidates, self.claim_inventory, self.verdicts,
                 self.relationships, self.independent_temporal_results, self.publication_temporal_results,
                 self.dispositions, self.published_target_map)):
            raise ValueError('Successful trace is incomplete.')
        if self.terminal_outcome.kind == 'succeeded':
            candidates = {item.stage: item for item in self.original_candidates}
            original_targets = []
            if 'group_b' in candidates:
                summary = GroupBCandidate.model_validate_json(candidates['group_b'].payload_json).meeting_summary
                if summary is not None:
                    original_targets.append('summary')
                    original_targets.extend(f'summary.key_topics[{index}]' for index in range(len(summary.key_topics)))
            if 'group_a' in candidates:
                group_a = GroupACandidate.model_validate_json(candidates['group_a'].payload_json)
                for field_name, prefix in (('action_items', 'actions'), ('decision_log', 'decisions'),
                                           ('open_issues', 'issues')):
                    artifacts = getattr(group_a, field_name)
                    if artifacts is not None:
                        original_targets.extend(f'{prefix}[{index}]' for index in range(len(artifacts)))
            disposition_targets = tuple(item.target_id for item in self.dispositions)
            retained_targets = {item.target_id for item in self.dispositions if item.kind == 'retained'}
            mapped_targets = {item.target_id for item in self.published_target_map}
            public_ids = tuple(item.public_id for item in self.published_target_map)
            if (tuple(original_targets) != disposition_targets or len(set(disposition_targets)) != len(disposition_targets)
                    or retained_targets != mapped_targets or len(mapped_targets) != len(self.published_target_map)
                    or len(set(public_ids)) != len(public_ids)):
                raise ValueError('Successful trace omits original target accounting or public mapping.')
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

    def record_candidate(self, stage, candidate):
        if not self.authorized or self._context is None or stage not in dict(self._context.plan.stages):
            raise ValueError('Candidate capture is not authorized.')
        model = GroupACandidate if stage == 'group_a' else GroupBCandidate
        if type(candidate) is not model or stage in self._candidates:
            raise ValueError('Invalid candidate snapshot.')
        self._candidates[stage] = candidate.model_dump_json()

    def record_extraction(self, extraction):
        from app.services.grouped_execution_models import GroupedExecutionResult
        if type(extraction) is not GroupedExecutionResult:
            raise ValueError('Invalid extraction snapshot.')
        first_context = extraction.executed_groups[0].metadata.context
        if (self._context is None or first_context is not self._context
                or extraction.source_validated.plan.request.request_id != self._request.request_id):
            raise ValueError('Extraction does not match this trace.')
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
            stages.append(StagePlanSnapshot(stage, mask, budget))
        return ExecutionPlanSnapshot('grouped', tuple(plan.request.extraction.requested_modules), tuple(stages))

    @staticmethod
    def _temporal_snapshot(target_id, raw, temporal):
        if temporal is None:
            return TemporalResultSnapshot(target_id, raw, None, (), (), ())
        return TemporalResultSnapshot(target_id, raw, temporal.resolution, temporal.expression_source_ids,
                                      temporal.context_source_ids, temporal.review_reasons)

    def _temporal_sections(self):
        independent = publication = None
        if self._safeguarded is not None:
            independent = tuple(self._temporal_snapshot(item.target_id, item.raw_due_expression, item.temporal)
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
        result = []
        if response.modules.meeting_summary is not None:
            result.append(PublishedTargetMapping('meeting_summary', 'meeting_summary', 'summary'))
            result.extend(PublishedTargetMapping('meeting_summary', f'meeting_summary.key_topics[{index}]', item.target_id)
                          for index, item in enumerate(self._validated.topics))
        starts = {segment.id: segment.start for segment in self._request.transcript.segments}
        for module, entries, public_entries in (
            ('action_items', self._validated.actions, response.modules.action_items),
            ('decision_log', self._validated.decisions, response.modules.decision_log),
            ('open_issues', self._validated.issues, response.modules.open_issues),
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

    def _build_trace(self):
        request = self._request
        records = () if self._stage_diagnostics is None else self._stage_diagnostics._records
        independent, publication = self._temporal_sections()
        verified = self._verified
        validated = self._validated
        return EvaluationTraceSnapshot(
            'llm05-trace-v1',
            self._context.execution_id.hex() if self._context is not None else token_hex(32),
            request.request_id, request.meeting.id, request.transcript.revision_id,
            self._runtime_sha256,
            self._context.plan._integrity.hex() if self._context is not None else None,
            self._plan_snapshot(), records,
            tuple(CandidateSnapshot(stage, payload) for stage, payload in
                  sorted(self._candidates.items(), key=lambda pair: pair[0])) if self._candidates else None,
            None if self._extraction is None else self._extraction.source_validated.claims,
            None if verified is None else verified.verdicts,
            None if verified is None else verified.relationships,
            independent, publication,
            (validated.dispositions if validated is not None else
             self._selected.conflict_processed.dispositions if self._selected is not None else
             self._conflict.dispositions if self._conflict is not None else
             self._safeguarded.dispositions if self._safeguarded is not None else
             self._mandatory.dispositions if self._mandatory is not None else None),
            self._public_target_map(), self._terminal,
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
