"""Internal finalized execution records for grouped extraction; no provider calls."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import sha256
from math import isfinite
from secrets import token_bytes, token_hex

from app.providers.models import ProviderObservations, ProviderUsage
from app.services.grouped_aggregation import GroupedSourceValidatedExtraction
from app.services.grouped_planning import GroupedExtractionPlan
from app.services.grouped_source_validation import SourceValidatedGroup, _binding
from app.services.pipeline_profile import PipelineProfile, FOUR_MODULE_PROFILE, GROUPED_PROFILES


def _number(value, *, positive=False):
    return type(value) in (int, float) and isfinite(value) and (value > 0 if positive else value >= 0)


def _identity(value):
    return type(value) is str and bool(value) and value == value.strip() and not any(c.isspace() or ord(c) < 32 for c in value)


def _utc(value):
    return type(value) is datetime and value.tzinfo is not None and value.utcoffset() == timedelta(0)


@dataclass(frozen=True, slots=True)
class EffectiveGenerationSettings:
    max_output_tokens: int
    temperature: float
    structured_output_mode: str
    provider_timeout_seconds: float
    require_parameters: bool | None = None
    allow_fallbacks: bool | None = None
    application_fallback: bool = False

    def __post_init__(self):
        self.validate()

    def validate(self):
        if (type(self.max_output_tokens) is not int or self.max_output_tokens <= 0
                or not _number(self.temperature) or self.temperature != 0
                or type(self.structured_output_mode) is not str or self.structured_output_mode != 'json_object'
                or not _number(self.provider_timeout_seconds, positive=True)
                or (self.require_parameters is not None and type(self.require_parameters) is not bool)
                or (self.allow_fallbacks is not None and type(self.allow_fallbacks) is not bool)
                or self.allow_fallbacks is True or type(self.application_fallback) is not bool or self.application_fallback):
            raise ValueError('Invalid effective generation settings.')


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int | None = None

    def __post_init__(self):
        self.validate()

    def validate(self):
        if (any(type(v) is not int or v < 0 for v in (self.input_tokens, self.output_tokens))
                or (self.reasoning_tokens is not None
                    and (type(self.reasoning_tokens) is not int or self.reasoning_tokens < 0))):
            raise ValueError('Invalid token usage.')

    @classmethod
    def from_provider(cls, usage: ProviderUsage):
        if (type(usage) is not ProviderUsage
                or set(usage.__dict__) != {'input_tokens', 'output_tokens', 'reasoning_tokens'}
                or usage.__pydantic_extra__):
            raise ValueError('Invalid token usage.')
        return cls(usage.input_tokens, usage.output_tokens, usage.reasoning_tokens)

    def to_provider(self):
        self.validate()
        return ProviderUsage(input_tokens=self.input_tokens, output_tokens=self.output_tokens,
                             reasoning_tokens=self.reasoning_tokens)


_FAILURE_CODES = {
    'configuration': {'PROVIDER_CONFIGURATION_ERROR'},
    'capacity': {'PROVIDER_FAILURE'},
    'provider_rate_limit': {'PROVIDER_RATE_LIMIT'},
    'provider_timeout': {'PROVIDER_TIMEOUT'},
    'request_timeout': {'REQUEST_TIMEOUT'},
    'cancelled': {None},
    'provider_failure': {'PROVIDER_FAILURE'},
    'provider_truncated': {'PROVIDER_FAILURE'},
    'candidate_schema_invalid': {'INVALID_STRUCTURED_OUTPUT'},
    'source_validation_failed': {'UNVERIFIED_EVIDENCE'},
    'verdict_schema_invalid': {'INVALID_STRUCTURED_OUTPUT'},
    'evidence_rejected': {'UNVERIFIED_EVIDENCE'},
    'strict_absence_failed': {'UNVERIFIED_EVIDENCE'},
    'unsafe_conflict': {'UNVERIFIED_EVIDENCE'},
    'representative_unavailable': {'UNVERIFIED_EVIDENCE'},
    'internal_invariant': {'INTERNAL_ERROR'},
}


def _observations(values):
    settings = values['effective_settings']
    usage = values['token_usage']
    profile = values['profile']
    material = (values.get('stage_id'), values['association_binding'], values.get('candidate_observation_binding'), values['requested_modules'],
                tuple(getattr(profile, name) for name in ('extraction', 'candidate', 'evidence', 'verdict', 'temporal_policy')),
                values['provider'], values['requested_model_id'], values['returned_model_id'],
                values['started_at'].isoformat(), values['completed_at'].isoformat(), values.get('elapsed_seconds'),
                None if usage is None else (usage.input_tokens, usage.output_tokens, usage.reasoning_tokens),
                None if values.get('provider_observations') is None else tuple(
                    getattr(values['provider_observations'], name) for name in (
                        'returned_model_id', 'input_tokens', 'output_tokens', 'reasoning_tokens',
                        'actual_cost_usd', 'upstream_route', 'finish_category')),
                tuple(getattr(settings, name) for name in ('max_output_tokens', 'temperature', 'structured_output_mode',
                      'provider_timeout_seconds', 'require_parameters', 'allow_fallbacks', 'application_fallback')),
                values['outcome'], values['error_code'], values.get('finish_category'), values.get('failure_category'),
                values.get('actual_cost_usd'), values.get('upstream_route'), values.get('artifact_count'),
                values.get('source_valid_count'), values.get('claim_count'), values.get('relationship_count'),
                values.get('prompt_input_sha256'), values.get('candidate_parse_diagnostic'))
    if values.get('verifier_schema_diagnostic') is not None:
        material += (values['verifier_schema_diagnostic'],)
    return sha256(repr(material).encode('utf-8')).digest()


def candidate_observation_binding(context, stage, stage_id, payload_json):
    return sha256(repr((context.execution_id, _binding(context.plan), stage, stage_id, payload_json)).encode()).digest()


@dataclass(frozen=True, slots=True)
class RequestExecutionContext:
    plan: GroupedExtractionPlan = field(repr=False)
    execution_id: bytes = field(default_factory=lambda: token_bytes(32), repr=False)
    verification_required: bool = False

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if (type(self.plan) is not GroupedExtractionPlan or type(self.plan._integrity) is not bytes
                    or type(self.execution_id) is not bytes or len(self.execution_id) != 32
                    or type(self.verification_required) is not bool):
                raise ValueError()
            self.plan.validate()
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Invalid execution context.') from None

    @property
    def execution_stages(self):
        self.validate()
        if not self.verification_required:
            return self.plan.stages
        requested = self.plan.request.extraction.requested_modules
        mask = tuple(m for m in ('meeting_summary', 'action_items', 'decision_log', 'open_issues') if m in requested)
        return self.plan.stages + (('verification', mask),)


@dataclass(frozen=True, slots=True)
class GenerationStageMetadata:
    context: RequestExecutionContext = field(repr=False)
    plan: GroupedExtractionPlan = field(repr=False)
    stage: str
    requested_modules: tuple[str, ...]
    profile: PipelineProfile
    provider: str
    requested_model_id: str
    returned_model_id: str | None
    started_at: datetime
    completed_at: datetime
    token_usage: UsageSnapshot | None
    effective_settings: EffectiveGenerationSettings
    outcome: str
    error_code: str | None
    finish_category: str | None = None
    failure_category: str | None = None
    elapsed_seconds: float | None = None
    stage_id: str = ''
    provider_observations: ProviderObservations | None = field(default=None, repr=False)
    actual_cost_usd: float | None = None
    upstream_route: str | None = None
    artifact_count: int | None = None
    source_valid_count: int | None = None
    claim_count: int | None = None
    relationship_count: int | None = None
    prompt_input_sha256: str | None = None
    candidate_parse_diagnostic: tuple | None = None
    verifier_schema_diagnostic: tuple | None = None
    candidate_binding: bytes | None = field(default=None, repr=False)
    candidate_observation_binding: bytes | None = field(default=None, repr=False)
    plan_binding: bytes = field(default=b'', repr=False)
    association_binding: bytes = field(default=b'', repr=False)
    verification_binding: bytes | None = field(default=None, repr=False)
    prompt_binding: bytes | None = field(default=None, repr=False)
    observation_binding: bytes = field(default=b'', repr=False)

    def __post_init__(self):
        self.validate()

    @classmethod
    def create(cls, context, stage, *, source_validated=None, verification_binding=None, prompt_binding=None, **kwargs):
        try:
            if type(context) is not RequestExecutionContext:
                raise ValueError()
            context.validate()
            plan = context.plan
            candidate_binding = None
            if source_validated is not None:
                if type(source_validated) is not SourceValidatedGroup:
                    raise ValueError()
                source_validated.validate()
                if source_validated.plan != plan or source_validated.stage != stage:
                    raise ValueError()
                candidate_binding = source_validated._original_binding
            stage_id = kwargs.pop('stage_id', None) or token_hex(16)
            kwargs['stage_id'] = stage_id
            plan_binding = _binding(plan)
            stages = dict(context.execution_stages)
            association = sha256(context.execution_id + bytes([context.verification_required]) + plan_binding + stage_id.encode() + stage.encode() + (candidate_binding or b'') + (verification_binding or b'') + (prompt_binding or b'')).digest()
            observations = _observations(dict(kwargs, requested_modules=stages[stage], profile=plan.profile, association_binding=association))
            return cls(context=context, plan=plan, stage=stage, requested_modules=stages[stage],
                       profile=plan.profile, candidate_binding=candidate_binding,
                       plan_binding=plan_binding, association_binding=association,
                       verification_binding=verification_binding, prompt_binding=prompt_binding, observation_binding=observations, **kwargs)
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError('Invalid generation stage metadata.') from None

    def validate(self):
        try:
            if type(self.context) is not RequestExecutionContext or type(self.plan) is not GroupedExtractionPlan:
                raise ValueError()
            self.context.validate()
            self.plan.validate()
            if (self.context.plan != self.plan or type(self.plan._integrity) is not bytes
                    or type(self.plan_binding) is not bytes or self.plan_binding != _binding(self.plan)
                    or type(self.stage) is not str or self.stage not in dict(self.context.execution_stages)
                    or type(self.requested_modules) is not tuple
                    or any(type(m) is not str for m in self.requested_modules)
                    or not self.requested_modules or self.requested_modules != dict(self.context.execution_stages)[self.stage]
                    or type(self.profile) is not PipelineProfile or self.profile not in GROUPED_PROFILES
                    or any(type(getattr(self.profile, name)) is not str for name in ('extraction', 'candidate', 'evidence', 'verdict', 'temporal_policy'))
                    or not _identity(self.provider) or not _identity(self.requested_model_id)
                    or (self.returned_model_id is not None and not _identity(self.returned_model_id))
                    or not _utc(self.started_at) or not _utc(self.completed_at) or self.completed_at < self.started_at
                    or (self.elapsed_seconds is not None and not _number(self.elapsed_seconds))
                    or not _identity(self.stage_id)
                    or (self.actual_cost_usd is not None and not _number(self.actual_cost_usd))
                    or (self.provider_observations is not None
                        and type(self.provider_observations) is not ProviderObservations)
                    or (self.upstream_route is not None and not _identity(self.upstream_route))
                    or any(value is not None and (type(value) is not int or value < 0) for value in
                           (self.artifact_count, self.source_valid_count, self.claim_count, self.relationship_count))
                    or (self.prompt_input_sha256 is not None and
                        (type(self.prompt_input_sha256) is not str or len(self.prompt_input_sha256) != 64 or
                         any(c not in '0123456789abcdef' for c in self.prompt_input_sha256)))
                    or type(self.effective_settings) is not EffectiveGenerationSettings
                    or (self.candidate_binding is not None and type(self.candidate_binding) is not bytes)
                    or (self.candidate_observation_binding is not None and
                        (type(self.candidate_observation_binding) is not bytes or len(self.candidate_observation_binding) != 32))
                    or (self.verification_binding is not None and type(self.verification_binding) is not bytes)
                    or (self.prompt_binding is not None and type(self.prompt_binding) is not bytes)
                    or type(self.association_binding) is not bytes
                    or self.association_binding != sha256(self.context.execution_id + bytes([self.context.verification_required]) + self.plan_binding + self.stage_id.encode() + self.stage.encode() + (self.candidate_binding or b'') + (self.verification_binding or b'') + (self.prompt_binding or b'')).digest()):
                raise ValueError()
            self.effective_settings.validate()
            if self.token_usage is not None:
                if type(self.token_usage) is not UsageSnapshot:
                    raise ValueError()
                self.token_usage.validate()
            if self.provider_observations is not None:
                observed = self.provider_observations
                expected_usage = (UsageSnapshot(observed.input_tokens, observed.output_tokens,
                                                observed.reasoning_tokens)
                                  if observed.input_tokens is not None and observed.output_tokens is not None
                                  else None)
                if (self.outcome != 'failed' or self.returned_model_id != observed.returned_model_id
                        or self.token_usage != expected_usage
                        or self.actual_cost_usd != observed.actual_cost_usd
                        or self.upstream_route != observed.upstream_route
                        or self.finish_category != observed.finish_category):
                    raise ValueError()
            diagnostic = self.candidate_parse_diagnostic
            verifier_diagnostic = self.verifier_schema_diagnostic
            if diagnostic is not None or verifier_diagnostic is not None:
                from app.parsing.candidates import _schema_fields
                from app.schemas.candidates import STAGE_MODELS
                from app.schemas.verification import EvidenceVerificationOutputV15

                categories = ('invalid_json', 'duplicate_keys', 'invalid_root', 'schema_violation')
                if verifier_diagnostic is not None:
                    if diagnostic is not None or self.failure_category != 'verdict_schema_invalid':
                        raise ValueError()
                    diagnostic = verifier_diagnostic
                    categories += ('claim_coverage_mismatch', 'invalid_verdict')
                    model = EvidenceVerificationOutputV15
                else:
                    if self.failure_category != 'candidate_schema_invalid':
                        raise ValueError()
                    categories += ('request_mask_mismatch', 'other')
                    model = STAGE_MODELS[self.stage]
                if (type(diagnostic) is not tuple or len(diagnostic) != 2 or diagnostic[0] not in categories
                        or type(diagnostic[1]) is not tuple or len(diagnostic[1]) > 10):
                    raise ValueError()
                allowed = _schema_fields(model)
                for path, kind in diagnostic[1]:
                    if (type(path) is not tuple or len(path) > 8 or any(type(p) is not str or (p != '*' and p not in allowed) for p in path)
                            or kind not in {'missing', 'extra_forbidden', 'string_type', 'string_too_short', 'list_type', 'model_type', 'literal_error', 'int_type', 'greater_than_equal', 'less_than_equal', 'value_error', 'too_short', 'too_long', 'other'}):
                        raise ValueError()
            if (type(self.observation_binding) is not bytes or self.observation_binding !=
                    _observations({name: getattr(self, name) for name in self.__dataclass_fields__})):
                raise ValueError()
            if self.finish_category is not None and (type(self.finish_category) is not str or self.finish_category not in ('stop', 'length', 'other', 'unknown')):
                raise ValueError()
            if type(self.outcome) is not str:
                raise ValueError()
            if self.outcome == 'succeeded':
                if (self.returned_model_id != self.requested_model_id or self.error_code is not None
                        or self.failure_category is not None or self.finish_category != 'stop'
                        or (self.stage != 'verification' and (type(self.candidate_binding) is not bytes or len(self.candidate_binding) != 32))
                        or (self.stage == 'verification' and (self.candidate_binding is not None or type(self.verification_binding) is not bytes or len(self.verification_binding) != 32 or type(self.prompt_binding) is not bytes or len(self.prompt_binding) != 32))
                        or (self.stage != 'verification' and (self.verification_binding is not None or self.prompt_binding is not None))):
                    raise ValueError()
            elif self.outcome == 'failed':
                if (type(self.failure_category) is not str or self.failure_category not in _FAILURE_CODES
                        or self.verification_binding is not None or self.prompt_binding is not None
                        or (self.error_code is not None and type(self.error_code) is not str)
                        or self.error_code not in _FAILURE_CODES[self.failure_category]
                        or (self.failure_category == 'cancelled' and self.error_code is not None)
                        or (self.failure_category in ('candidate_schema_invalid', 'source_validation_failed', 'verdict_schema_invalid')
                            and (self.returned_model_id != self.requested_model_id
                                 or self.finish_category != 'stop' or self.candidate_binding is not None))
                        or (self.failure_category == 'verdict_schema_invalid' and self.stage != 'verification')
                        or (self.stage == 'verification' and self.failure_category in ('candidate_schema_invalid', 'source_validation_failed'))
                        or (self.stage == 'verification' and self.candidate_binding is not None)
                        or (self.failure_category == 'provider_truncated'
                            and self.finish_category not in (None, 'length'))):
                    raise ValueError()
            else:
                raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            raise ValueError('Invalid generation stage metadata.') from None


@dataclass(frozen=True, slots=True)
class ExecutedExtractionGroup:
    source_validated: SourceValidatedGroup = field(repr=False)
    metadata: GenerationStageMetadata

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if type(self.source_validated) is not SourceValidatedGroup or type(self.metadata) is not GenerationStageMetadata:
                raise ValueError()
            self.source_validated.validate()
            self.metadata.validate()
            source, meta = self.source_validated, self.metadata
            if (type(source.plan._integrity) is not bytes or meta.outcome != 'succeeded' or meta.stage != source.stage or meta.requested_modules != source.mask
                    or meta.profile != source.plan.profile or meta.plan != source.plan
                    or meta.plan_binding != source._plan_binding or meta.candidate_binding != source._original_binding):
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Invalid executed extraction group.') from None


@dataclass(frozen=True, slots=True)
class GroupedExecutionResult:
    source_validated: GroupedSourceValidatedExtraction = field(repr=False)
    executed_groups: tuple[ExecutedExtractionGroup, ...]
    extraction_completed_at: datetime

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if type(self.source_validated) is not GroupedSourceValidatedExtraction or type(self.executed_groups) is not tuple:
                raise ValueError()
            self.source_validated.validate()
            if not self.executed_groups or len(self.executed_groups) != len(self.source_validated.plan.stages):
                raise ValueError()
            previous = None
            first = None
            for group, (stage, mask) in zip(self.executed_groups, self.source_validated.plan.stages, strict=True):
                if type(group) is not ExecutedExtractionGroup:
                    raise ValueError()
                group.validate()
                meta = group.metadata
                if (meta.stage != stage or meta.requested_modules != mask
                        or group.source_validated != self.source_validated.group_for_stage(stage)
                        or (previous is not None and meta.started_at < previous.completed_at)):
                    raise ValueError()
                if first is None:
                    first = meta
                elif (meta.context != first.context
                      or meta.context.execution_id != first.context.execution_id
                      or meta.provider != first.provider or meta.requested_model_id != first.requested_model_id
                      or meta.returned_model_id != first.returned_model_id
                      or meta.effective_settings.temperature != first.effective_settings.temperature
                      or meta.effective_settings.structured_output_mode != first.effective_settings.structured_output_mode
                      or meta.effective_settings.provider_timeout_seconds != first.effective_settings.provider_timeout_seconds
                      or meta.effective_settings.require_parameters != first.effective_settings.require_parameters
                      or meta.effective_settings.allow_fallbacks != first.effective_settings.allow_fallbacks
                      or meta.effective_settings.application_fallback != first.effective_settings.application_fallback):
                    raise ValueError()
                previous = meta
            if not _utc(self.extraction_completed_at) or self.extraction_completed_at < previous.completed_at:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Invalid grouped execution result.') from None

    @property
    def plan(self):
        self.validate()
        return self.source_validated.plan

    @property
    def stage_metadata(self):
        self.validate()
        return tuple(group.metadata for group in self.executed_groups)

    @property
    def provider(self):
        return self.stage_metadata[0].provider

    @property
    def requested_model_id(self):
        return self.stage_metadata[0].requested_model_id

    @property
    def returned_model_id(self):
        return self.stage_metadata[0].returned_model_id

    @property
    def started_at(self):
        return self.stage_metadata[0].started_at

    @property
    def extraction_usage(self):
        records = self.stage_metadata
        if any(record.token_usage is None for record in records):
            return None
        return UsageSnapshot(sum(record.token_usage.input_tokens for record in records),
                             sum(record.token_usage.output_tokens for record in records))


class RequestStageDiagnostics:
    """A caller-owned collector for one execution attempt."""

    __slots__ = ('_context', '_plan', '_plan_binding', '_records', '_evaluation_trace')

    def __init__(self, context: RequestExecutionContext, *, evaluation_trace=None):
        if type(context) is not RequestExecutionContext:
            raise ValueError('Invalid diagnostic context.')
        context.validate()
        plan = context.plan
        self._context = context
        self._plan = plan
        self._plan_binding = _binding(plan)
        self._records = ()
        if evaluation_trace is not None and (
                getattr(evaluation_trace, 'authorized', False) is not True
                or not callable(getattr(evaluation_trace, 'record_candidate', None))
                or not callable(getattr(evaluation_trace, 'record_extraction', None))
                or not callable(getattr(evaluation_trace, 'record_verification', None))):
            raise ValueError('Invalid evaluation trace collector.')
        self._evaluation_trace = evaluation_trace

    def _capture(self, method, *args):
        if self._evaluation_trace is None:
            return
        try:
            getattr(self._evaluation_trace, method)(*args)
        except Exception:
            # Optional evaluation snapshots never change extraction behavior.
            return

    def record_candidate(self, stage, candidate, stage_id):
        self._capture('record_candidate', stage, candidate, stage_id)

    def record_extraction(self, extraction):
        self._capture('record_extraction', extraction)

    def record_verification(self, verified):
        self._capture('record_verification', verified)

    def record(self, metadata: GenerationStageMetadata):
        try:
            self._validate_records(self._records)
            proposed = self._records + (metadata,)
            self._validate_records(proposed)
            self._records = proposed
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Invalid diagnostic record.') from None

    def _validate_records(self, records):
        if (type(self._context) is not RequestExecutionContext
                or type(self._plan) is not GroupedExtractionPlan
                or type(self._plan_binding) is not bytes or type(records) is not tuple):
            raise ValueError()
        self._plan.validate()
        self._context.validate()
        if (self._context.plan != self._plan or self._plan_binding != _binding(self._plan)
                or self._plan_binding != _binding(self._context.plan)
                or len(records) > len(self._context.execution_stages)):
            raise ValueError()
        previous = first = None
        for record, (stage, mask) in zip(records, self._context.execution_stages):
            if type(record) is not GenerationStageMetadata:
                raise ValueError()
            record.validate()
            if (record.context != self._context or record.context.execution_id != self._context.execution_id
                    or record.plan != self._plan or record.plan_binding != self._plan_binding
                    or record.stage != stage or record.requested_modules != mask
                    or (previous is not None and (previous.outcome == 'failed'
                                                  or record.started_at < previous.completed_at))):
                raise ValueError()
            if first is not None:
                settings, expected = record.effective_settings, first.effective_settings
                if (record.provider != first.provider or record.requested_model_id != first.requested_model_id
                        or (settings.temperature, settings.structured_output_mode, settings.provider_timeout_seconds,
                            settings.require_parameters, settings.allow_fallbacks, settings.application_fallback)
                        != (expected.temperature, expected.structured_output_mode, expected.provider_timeout_seconds,
                            expected.require_parameters, expected.allow_fallbacks, expected.application_fallback)):
                    raise ValueError()
            else:
                first = record
            previous = record

    @property
    def records(self):
        try:
            self._validate_records(self._records)
            return self._records
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Invalid diagnostic context.') from None


def evaluation_digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class EvaluationStage:
    stage: str
    provider: str
    returned_model_id: str
    started_at: datetime
    completed_at: datetime
    token_usage: UsageSnapshot | None
    input_sha256: str
    output_sha256: str

    def validate(self, expected):
        if (self.stage != expected or self.provider not in ('scripted', 'openrouter')
                or not _identity(self.returned_model_id)
                or not _utc(self.started_at) or not _utc(self.completed_at) or self.completed_at < self.started_at
                or any(len(bytes.fromhex(d)) != 32 for d in (self.input_sha256, self.output_sha256))):
            raise ValueError('Invalid evaluation generation.')
        if self.token_usage is not None:
            if type(self.token_usage) is not UsageSnapshot:
                raise ValueError()
            self.token_usage.validate()

    @property
    def profile(self):
        return FOUR_MODULE_PROFILE


@dataclass(frozen=True, slots=True)
class EvaluationOrigin:
    source_validated: GroupedSourceValidatedExtraction
    snapshot_sha256: str
    stage_metadata: tuple[EvaluationStage, ...]

    @property
    def plan(self):
        return self.source_validated.plan

    def validate(self):
        if type(self.source_validated) is not GroupedSourceValidatedExtraction:
            raise ValueError()
        self.source_validated.validate()
        candidate = self.source_validated.original_candidate.model_dump(mode='json')
        if type(self.stage_metadata) is not tuple or self.snapshot_sha256 != evaluation_digest(candidate):
            raise ValueError('Candidate snapshot changed.')
        if self.stage_metadata:
            stage, = self.stage_metadata
            if type(stage) is not EvaluationStage or stage.output_sha256 != self.snapshot_sha256:
                raise ValueError()
            stage.validate('combined_extraction')
