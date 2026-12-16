"""One shared V15 generation and its internal verified-state envelope."""
import asyncio
import json
import logging
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.config import Settings
from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.parsing.verification import parse_evidence_v15
from app.prompts.grouped_evidence_renderer import GroupedEvidenceRenderer, RenderedGroupedEvidencePrompt, _binding as prompt_binding, _make_request
from app.prompts.registry import GroupedEvidencePromptBundle, validate_grouped_evidence_bundle
from app.providers.errors import (ProviderError, ProviderConfigurationError, ProviderRateLimitError,
    ProviderTimeoutError, ProviderTruncatedResponseError)
from app.providers.timeout import ProviderTimeoutBound
from app.providers.models import ProviderMessage, ProviderRequest
from app.schemas.candidates import _raw_candidate_data
from app.services.grouped_execution_models import (GroupedExecutionResult, GenerationStageMetadata,
    EvaluationOrigin, EvaluationStage, evaluation_digest,
    RequestStageDiagnostics, EffectiveGenerationSettings, UsageSnapshot, _utc)
from app.services.grouped_planning import grouped_stage_budgets
from app.services.grouped_orchestration import (_check_deadline, _clean_model,
    _observe_provider_error, _observe_result, _prompt_input_digest, _validate_result)
from app.services.grouped_verification_models import ValidatedV15Output, validate_v15_output
from app.services.validation_models import EvidenceVerificationFailure

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GroupedEvidenceVerifiedExtraction:
    extraction: GroupedExecutionResult = field(repr=False)
    validated_output: ValidatedV15Output = field(repr=False)
    verification_metadata: GenerationStageMetadata
    bundle: GroupedEvidencePromptBundle = field(repr=False)
    verification_completed_at: datetime

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if (type(self.extraction) is not GroupedExecutionResult or type(self.validated_output) is not ValidatedV15Output
                    or type(self.verification_metadata) is not GenerationStageMetadata or type(self.bundle) is not GroupedEvidencePromptBundle):
                raise ValueError()
            self.extraction.validate()
            self.validated_output.validate()
            self.verification_metadata.validate()
            validate_grouped_evidence_bundle(self.bundle)
            meta = self.verification_metadata
            first = self.extraction.stage_metadata[0]
            req = _make_request(self.extraction, self.bundle, meta.effective_settings.max_output_tokens)
            if (self.validated_output.extraction != self.extraction or meta.stage != 'verification' or meta.outcome != 'succeeded'
                    or meta.context.execution_id != first.context.execution_id or meta.context != first.context
                    or meta.provider != first.provider or meta.requested_model_id != first.requested_model_id
                    or meta.returned_model_id != first.returned_model_id
                    or meta.verification_binding != self.validated_output._integrity
                    or meta.prompt_binding != prompt_binding(self.extraction, self.bundle, meta.effective_settings.max_output_tokens, req)
                    or meta.started_at < self.extraction.extraction_completed_at
                    or not _utc(self.verification_completed_at) or self.verification_completed_at < meta.completed_at):
                raise ValueError()
            a, b = first.effective_settings, meta.effective_settings
            if (a.temperature, a.structured_output_mode, a.provider_timeout_seconds, a.require_parameters, a.allow_fallbacks, a.application_fallback) != (b.temperature, b.structured_output_mode, b.provider_timeout_seconds, b.require_parameters, b.allow_fallbacks, b.application_fallback):
                raise ValueError()
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped verified state.') from None

    @property
    def stage_metadata(self):
        self.validate()
        return self.extraction.stage_metadata + (self.verification_metadata,)

    @property
    def token_usage(self):
        stages = self.stage_metadata
        if any(m.token_usage is None for m in stages):
            return None
        return UsageSnapshot(sum(m.token_usage.input_tokens for m in stages), sum(m.token_usage.output_tokens for m in stages))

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
    def verdicts(self):
        self.validate()
        return self.validated_output.verdicts

    @property
    def relationships(self):
        self.validate()
        return self.validated_output.relationships


def _canonical_output(data):
    checks = sorted((c['claim_id'], c['status'], c['reason'], c['reference_kind'], c['temporal_orientation']) for c in data['checks'])
    relationships = sorted((r['kind'], *sorted((r['left_claim_id'], r['right_claim_id']))) for r in data['relationships'])
    return checks, relationships


def _validated_data(validated):
    return {'checks': [{'claim_id': v.claim.claim_id, 'status': v.status, 'reason': v.reason,
                        'reference_kind': v.reference_kind, 'temporal_orientation': v.temporal_orientation} for v in validated.verdicts],
            'relationships': [{'kind': r.kind, 'left_claim_id': r.left_claim_id, 'right_claim_id': r.right_claim_id} for r in validated.relationships]}


class GroupedEvidenceVerifier:
    def __init__(self, extraction_orchestrator, settings, *, renderer=None):
        self._extraction_orchestrator = extraction_orchestrator
        budget = grouped_stage_budgets(settings, extraction_orchestrator._profile)['verification']
        self._renderer = renderer if renderer is not None else GroupedEvidenceRenderer(settings, budget=budget)
        first = next(iter(extraction_orchestrator._stage_settings.values()))
        self._settings = EffectiveGenerationSettings(budget, 0, 'json_object', first.provider_timeout_seconds, first.require_parameters, first.allow_fallbacks)

    def check_configuration(self, extraction_orchestrator):
        if self._extraction_orchestrator is not extraction_orchestrator or type(self._settings) is not EffectiveGenerationSettings:
            raise ProviderConfigurationError()
        try:
            extraction_orchestrator._check_provider_configuration()
            self._settings.validate()
            names = ('temperature', 'structured_output_mode', 'provider_timeout_seconds', 'require_parameters', 'allow_fallbacks', 'application_fallback')
            for settings in extraction_orchestrator._stage_settings.values():
                if type(settings) is not EffectiveGenerationSettings:
                    raise ValueError()
                settings.validate()
                if tuple(getattr(settings, name) for name in names) != tuple(getattr(self._settings, name) for name in names):
                    raise ValueError()
            if type(self._renderer._budget) is not int or self._renderer._budget != self._settings.max_output_tokens:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ProviderConfigurationError() from None

    async def verify(self, extraction, bundle, *, deadline, diagnostics):
        scope = asyncio.timeout_at(deadline)
        try:
            async with scope:
                return await self._verify(extraction, bundle, deadline, diagnostics, scope)
        except TimeoutError:
            if scope.expired():
                raise ExtractionRequestTimeoutError('Request deadline exceeded.') from None
            raise

    async def _verify(self, extraction, bundle, deadline, diagnostics, scope):
        _check_deadline(deadline)
        try:
            if type(extraction) is not GroupedExecutionResult or type(diagnostics) is not RequestStageDiagnostics:
                raise ValueError()
            extraction.validate()
            context = extraction.stage_metadata[0].context
            if not context.verification_required or diagnostics._context is not context or diagnostics.records != extraction.stage_metadata:
                raise ValueError()
            if extraction.provider != self._extraction_orchestrator._provider_name or extraction.requested_model_id != self._extraction_orchestrator._model_id:
                raise ProviderConfigurationError()
            provider_name = extraction.provider
            model_id = extraction.requested_model_id
            self.check_configuration(self._extraction_orchestrator)
            validate_grouped_evidence_bundle(bundle)
            snapshot = deepcopy(extraction)
            saved_bundle = deepcopy(bundle)
            rendered = self._renderer.render(extraction, bundle)
            if type(rendered) is not RenderedGroupedEvidencePrompt:
                raise ValueError()
            rendered.validate()
            self.check_configuration(self._extraction_orchestrator)
            expected_request = _make_request(snapshot, saved_bundle, self._settings.max_output_tokens)
            actual_request = rendered.provider_request
            if (type(actual_request) is not ProviderRequest
                    or not _clean_model(actual_request, ('messages', 'structured_output_mode', 'max_output_tokens', 'temperature'))
                    or type(actual_request.messages) is not list or len(actual_request.messages) != 2
                    or any(type(m) is not ProviderMessage or not _clean_model(m, ('role', 'content'))
                           or type(m.role) is not str or type(m.content) is not str for m in actual_request.messages)
                    or type(actual_request.max_output_tokens) is not int
                    or type(actual_request.temperature) not in (int, float)
                    or type(actual_request.structured_output_mode) is not str):
                raise ValueError()
            if (rendered.extraction != extraction or rendered.bundle != bundle or bundle != saved_bundle
                    or rendered.max_output_tokens != self._settings.max_output_tokens or extraction != snapshot
                    or _raw_candidate_data(rendered.provider_request) != _raw_candidate_data(expected_request)):
                raise ValueError()
            request_snapshot = json.dumps(_raw_candidate_data(rendered.provider_request), ensure_ascii=False, allow_nan=False, sort_keys=True)
        except ProviderConfigurationError:
            raise
        except Exception:
            raise ExtractionServiceError(code='INTERNAL_ERROR') from None
        _check_deadline(deadline)
        start = max(datetime.now(timezone.utc), extraction.extraction_completed_at)
        tick = asyncio.get_running_loop().time()
        returned = usage = finish = validated = diagnostic = None
        actual_cost = upstream_route = None
        provider_observations = None
        category, code, caught = 'internal_invariant', 'INTERNAL_ERROR', None
        try:
            response = await ProviderTimeoutBound(self._extraction_orchestrator._provider, timeout_seconds=self._settings.provider_timeout_seconds).generate(rendered.provider_request)
            returned, usage, finish, actual_cost, upstream_route = _observe_result(response)
            _validate_result(response, returned, usage, finish)
            if returned != model_id:
                raise ProviderConfigurationError()
            _check_deadline(deadline)
            extraction.validate()
            rendered.validate()
            self.check_configuration(self._extraction_orchestrator)
            if (extraction != snapshot or bundle != saved_bundle or request_snapshot != json.dumps(_raw_candidate_data(rendered.provider_request), ensure_ascii=False, allow_nan=False, sort_keys=True)):
                raise ValueError()
            try:
                parsed = parse_evidence_v15(response.content)
                original = deepcopy(_raw_candidate_data(parsed))
                validated = validate_v15_output(extraction, parsed)
                validated.validate()
                diagnostics.record_verification(validated)
            except EvidenceVerificationFailure as error:
                if error.code == 'INVALID_STRUCTURED_OUTPUT':
                    category, code = 'verdict_schema_invalid', error.code
                    diagnostic = (error.diagnostic_category or 'invalid_verdict', getattr(error, 'fields', ()))
                raise
            extraction.validate()
            rendered.validate()
            self.check_configuration(self._extraction_orchestrator)
            if (extraction != snapshot or bundle != saved_bundle
                    or request_snapshot != json.dumps(_raw_candidate_data(rendered.provider_request), ensure_ascii=False, allow_nan=False, sort_keys=True)
                    or validated.extraction != extraction
                    or _canonical_output(original) != _canonical_output(_validated_data(validated))):
                raise ValueError()
            _check_deadline(deadline)
            category, code = None, None
        except asyncio.CancelledError as error:
            caught = error
            category, code = ('request_timeout', 'REQUEST_TIMEOUT') if scope.expired() else ('cancelled', None)
        except ExtractionRequestTimeoutError as error:
            caught, category, code = error, 'request_timeout', 'REQUEST_TIMEOUT'
        except ProviderError as error:
            caught, code = error, error.code
            category = ('configuration' if isinstance(error, ProviderConfigurationError) else 'provider_rate_limit' if isinstance(error, ProviderRateLimitError) else 'provider_timeout' if isinstance(error, ProviderTimeoutError) else 'provider_truncated' if isinstance(error, ProviderTruncatedResponseError) else 'provider_failure')
            observed = _observe_provider_error(error)
            if observed[-1] is not None:
                returned, usage, finish, actual_cost, upstream_route, provider_observations = observed
            elif isinstance(error, ProviderTruncatedResponseError):
                finish = 'length'
        except EvidenceVerificationFailure as error:
            caught = error
            if error.code != 'INVALID_STRUCTURED_OUTPUT':
                category, code = 'internal_invariant', 'INTERNAL_ERROR'
        except Exception:
            caught = ExtractionServiceError(code='INTERNAL_ERROR')
            category, code = 'internal_invariant', 'INTERNAL_ERROR'
        completed = max(datetime.now(timezone.utc), start)
        elapsed = max(0.0, asyncio.get_running_loop().time() - tick)
        try:
            meta = GenerationStageMetadata.create(context, 'verification', provider=provider_name,
                requested_model_id=model_id, returned_model_id=returned,
                started_at=start, completed_at=completed, token_usage=usage, effective_settings=self._settings,
                outcome='succeeded' if caught is None else 'failed', error_code=code, finish_category=finish,
                failure_category=category, elapsed_seconds=elapsed,
                provider_observations=provider_observations,
                verification_binding=validated._integrity if caught is None else None,
                prompt_binding=rendered._integrity if caught is None else None,
                actual_cost_usd=actual_cost, upstream_route=upstream_route,
                artifact_count=len(extraction.source_validated.original_targets),
                source_valid_count=len(extraction.source_validated.original_targets) - len(extraction.source_validated.dispositions),
                claim_count=len(extraction.source_validated.claims),
                relationship_count=len(validated.relationships) if validated is not None else None,
                prompt_input_sha256=_prompt_input_digest(rendered.provider_request),
                verifier_schema_diagnostic=diagnostic)
            final = None
            if caught is None:
                try:
                    final = GroupedEvidenceVerifiedExtraction(extraction, validated, meta, bundle, completed)
                except Exception:
                    caught = ExtractionServiceError(code='INTERNAL_ERROR')
                    meta = GenerationStageMetadata.create(context, 'verification', provider=provider_name,
                        requested_model_id=model_id, returned_model_id=returned,
                        started_at=start, completed_at=completed, token_usage=usage, effective_settings=self._settings,
                        outcome='failed', error_code='INTERNAL_ERROR', finish_category=finish,
                        failure_category='internal_invariant', elapsed_seconds=elapsed,
                    provider_observations=provider_observations,
                        actual_cost_usd=actual_cost, upstream_route=upstream_route,
                        artifact_count=len(extraction.source_validated.original_targets),
                        source_valid_count=len(extraction.source_validated.original_targets) - len(extraction.source_validated.dispositions),
                        claim_count=len(extraction.source_validated.claims),
                        relationship_count=len(validated.relationships) if validated is not None else None,
                        prompt_input_sha256=_prompt_input_digest(rendered.provider_request))
            if caught is None and asyncio.get_running_loop().time() >= deadline:
                caught = ExtractionRequestTimeoutError('Request deadline exceeded.')
                completed = max(datetime.now(timezone.utc), start)
                meta = GenerationStageMetadata.create(context, 'verification', provider=provider_name,
                    requested_model_id=model_id, returned_model_id=returned,
                    started_at=start, completed_at=completed, token_usage=usage, effective_settings=self._settings,
                    outcome='failed', error_code='REQUEST_TIMEOUT', finish_category=finish,
                    failure_category='request_timeout', elapsed_seconds=max(0.0, asyncio.get_running_loop().time() - tick),
                    provider_observations=provider_observations,
                    actual_cost_usd=actual_cost, upstream_route=upstream_route,
                    artifact_count=len(extraction.source_validated.original_targets),
                    source_valid_count=len(extraction.source_validated.original_targets) - len(extraction.source_validated.dispositions),
                    claim_count=len(extraction.source_validated.claims),
                    relationship_count=len(validated.relationships) if validated is not None else None,
                    prompt_input_sha256=_prompt_input_digest(rendered.provider_request))
                final = None
            diagnostics.record(meta)
        except Exception:
            if isinstance(caught, asyncio.CancelledError):
                _logger.warning('Unable to finalize grouped stage diagnostics during cancellation.')
                raise caught from None
            raise ExtractionServiceError(code='INTERNAL_ERROR') from None
        if caught is not None:
            raise caught
        _check_deadline(deadline)
        return final


@dataclass(frozen=True, slots=True)
class EvaluationVerified:
    validated_output: ValidatedV15Output
    verification_metadata: EvaluationStage
    max_output_tokens: int = Settings.model_fields['openrouter_verifier_max_output_tokens'].default

    @property
    def extraction(self):
        return self.validated_output.extraction

    @property
    def verdicts(self):
        return self.validated_output.verdicts

    @property
    def relationships(self):
        return self.validated_output.relationships

    def validate(self):
        from app.prompts.registry import PromptRegistry
        if (type(self.validated_output) is not ValidatedV15Output or type(self.extraction) is not EvaluationOrigin
                or type(self.verification_metadata) is not EvaluationStage):
            raise ValueError()
        self.validated_output.validate()
        meta = self.verification_metadata
        meta.validate('verification')
        bundle = PromptRegistry().get_grouped_evidence('evidence-v1.5')
        prompt = _make_request(self.extraction, bundle, self.max_output_tokens)
        if (meta.output_sha256 != self.validated_output._integrity.hex()
                or meta.input_sha256 != evaluation_digest(prompt.model_dump(mode='json'))):
            raise ValueError()
        if self.extraction.stage_metadata:
            first, = self.extraction.stage_metadata
            if (first.completed_at > meta.started_at or first.provider != meta.provider
                    or first.returned_model_id != meta.returned_model_id):
                raise ValueError()
