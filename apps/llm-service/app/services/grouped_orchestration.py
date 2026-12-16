"""Internal, sequential grouped extraction with request-scoped diagnostics."""

import asyncio
import json
import logging
import math
import secrets
from datetime import datetime, timezone
from hashlib import sha256

from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.parsing.candidates import CandidateParseError, parse_group_candidate
from app.prompts.grouped_renderer import GroupedPromptRenderer, RenderedGroupedPrompt
from app.prompts.registry import PromptRegistry
from app.providers.errors import (
    ProviderConfigurationError, ProviderError, ProviderFailureError,
    ProviderMalformedResponseError, ProviderRateLimitError, ProviderTimeoutError,
    ProviderTruncatedResponseError,
)
from app.providers.models import ProviderMessage, ProviderObservations, ProviderRequest, ProviderResult
from app.providers.openrouter import OpenRouterAdapter
from app.providers.timeout import ProviderTimeoutBound
from app.services.grouped_aggregation import GroupedSourceAggregator
from app.services.grouped_execution_models import (
    EffectiveGenerationSettings, ExecutedExtractionGroup, GenerationStageMetadata,
    GroupedExecutionResult, RequestExecutionContext, RequestStageDiagnostics,
    UsageSnapshot, _identity, candidate_observation_binding,
)
from app.services.grouped_planning import GroupedExtractionPlan, HYBRID_PROFILE, grouped_stage_budgets
from app.schemas.candidates import SUMMARY_STAGES
from app.services.grouped_source_validation import GroupedSourceValidator, SourceValidatedGroup, _binding
from app.services.pipeline_profile import FOUR_MODULE_PROFILE, GROUPED_PROFILES
from app.services.preflight import (
    PromptPreparationError, SummaryDurationNotRepresentableError,
    UnsupportedExtractionCapabilityError,
)
from app.services.validation_models import SourceValidationFailure

_logger = logging.getLogger(__name__)

def _check_deadline(deadline):
    if asyncio.get_running_loop().time() >= deadline:
        raise ExtractionRequestTimeoutError('Request deadline exceeded.')


def _clean_model(model, fields):
    return set(model.__dict__) == set(fields) and not model.__pydantic_extra__


def _check_rendered(rendered, plan, stage, mask, settings):
    try:
        if (type(rendered) is not RenderedGroupedPrompt or rendered.stage != stage
                or type(rendered.modules) is not tuple or rendered.modules != mask
                or rendered.prompt_version != plan.profile.extraction
                or rendered.candidate_schema_version != plan.profile.candidate):
            raise ValueError()
        request = rendered.provider_request
        if (type(request) is not ProviderRequest or not _clean_model(request, ('messages', 'structured_output_mode', 'max_output_tokens', 'temperature'))
                or type(request.messages) is not list or not request.messages
                or any(type(m) is not ProviderMessage or not _clean_model(m, ('role', 'content')) for m in request.messages)):
            raise ValueError()
        raw = {'messages': [{'role': m.role, 'content': m.content} for m in request.messages],
               'structured_output_mode': request.structured_output_mode,
               'max_output_tokens': request.max_output_tokens, 'temperature': request.temperature}
        checked = ProviderRequest.model_validate(raw)
        if (checked.structured_output_mode != settings.structured_output_mode
                or type(request.max_output_tokens) is not int or request.max_output_tokens != settings.max_output_tokens
                or type(request.temperature) not in (int, float) or request.temperature != settings.temperature):
            raise ValueError()
        return checked
    except (ValueError, TypeError, AttributeError):
        raise ExtractionServiceError(code='INTERNAL_ERROR') from None


def _observe_result(result):
    """Return only validated observations, including those preceding a later failure."""
    model = None
    usage = None
    finish = None
    actual_cost = None
    upstream_route = None
    if type(result) is ProviderResult:
        raw = result.__dict__
        if _identity(raw.get('model_id')):
            model = raw['model_id']
        if raw.get('usage') is not None:
            try:
                usage = UsageSnapshot.from_provider(raw['usage'])
            except (ValueError, TypeError, AttributeError):
                pass
        if type(raw.get('finish_reason')) is str:
            finish = raw['finish_reason'] if raw['finish_reason'] in ('stop', 'length') else 'other'
        elif 'finish_reason' in raw and raw['finish_reason'] is None:
            finish = 'unknown'
        cost = raw.get('actual_cost_usd')
        if type(cost) in (int, float):
            try:
                numeric_cost = float(cost)
            except (OverflowError, ValueError):
                numeric_cost = None
            if numeric_cost is not None and math.isfinite(numeric_cost) and numeric_cost >= 0:
                actual_cost = numeric_cost
        route = raw.get('upstream_route')
        if _identity(route):
            upstream_route = route
    return model, usage, finish, actual_cost, upstream_route


def _observe_provider_error(error):
    observations = getattr(error, 'observations', None)
    if type(observations) is not ProviderObservations:
        return None, None, None, None, None, None
    usage = (UsageSnapshot(observations.input_tokens, observations.output_tokens,
                           observations.reasoning_tokens)
             if observations.input_tokens is not None and observations.output_tokens is not None else None)
    return (observations.returned_model_id, usage, observations.finish_category,
            observations.actual_cost_usd, observations.upstream_route, observations)


def _validate_result(result, model, usage, finish):
    if (type(result) is not ProviderResult or not _clean_model(result, ('content', 'model_id', 'finish_reason', 'usage', 'actual_cost_usd', 'upstream_route'))
            or type(result.content) is not str or not result.content.strip() or model is None
            or (result.usage is not None and usage is None)):
        raise ProviderMalformedResponseError()
    if finish == 'length':
        raise ProviderTruncatedResponseError()
    if finish != 'stop':
        raise ProviderMalformedResponseError()


def _prompt_input_digest(provider_request):
    messages = [{'role': message.role, 'content': message.content} for message in provider_request.messages]
    encoded = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return sha256(encoded).hexdigest()


def _artifact_counts(stage, original, source_valid=None):
    if original is None:
        return None, None
    if stage not in SUMMARY_STAGES:
        count = sum(len(getattr(original, name) or ()) for name in ('action_items', 'decision_log', 'open_issues'))
        if source_valid is None:
            return count, None
        valid = sum(len(getattr(source_valid, name) or ()) for name in ('action_items', 'decision_log', 'open_issues'))
        return count, valid
    summary = original.meeting_summary
    if summary is None:
        return 0, 0 if source_valid is not None else None
    count = 1 + len(summary.key_topics)
    valid = None if source_valid is None else 1 + len(source_valid.meeting_summary.key_topics)
    return count, valid


class GroupedExtractionOrchestrator:
    """Execute extraction only; the caller owns later verification and publication."""

    def __init__(self, *, provider, provider_name, model_id, settings, renderer=None,
                 registry=None, source_validator=None, aggregator=None,
                 require_parameters=None, allow_fallbacks=None, profile=FOUR_MODULE_PROFILE):
        if (not _identity(provider_name) or not _identity(model_id)
                or not callable(getattr(provider, 'generate', None))
                or isinstance(provider, ProviderTimeoutBound)):
            raise ProviderConfigurationError()
        try:
            if isinstance(provider, OpenRouterAdapter):
                if require_parameters is not None and require_parameters is not provider._settings.openrouter_require_parameters:
                    raise ValueError()
                if allow_fallbacks is not None and allow_fallbacks is not False:
                    raise ValueError()
                require_parameters = provider._settings.openrouter_require_parameters
                allow_fallbacks = False
            if profile not in GROUPED_PROFILES:
                raise ValueError()
            stages = {stage: EffectiveGenerationSettings(budget, 0, 'json_object',
                      settings.llm_service_provider_timeout_seconds, require_parameters, allow_fallbacks)
                      for stage, budget in grouped_stage_budgets(settings, profile).items() if stage != 'verification'}
            timeout = settings.llm_service_request_timeout_seconds
            if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
                raise ValueError()
        except (ValueError, TypeError, AttributeError, OverflowError):
            raise ProviderConfigurationError() from None
        self._provider = provider
        self._provider_name = provider_name
        self._model_id = model_id
        self._reasoning_effort = settings.openrouter_reasoning_effort
        self._stage_settings = stages
        self._profile = profile
        self._request_timeout = timeout
        self._renderer = renderer if renderer is not None else GroupedPromptRenderer(settings)
        self._registry = registry if registry is not None else PromptRegistry()
        self._source_validator = source_validator if source_validator is not None else GroupedSourceValidator()
        self._aggregator = aggregator if aggregator is not None else GroupedSourceAggregator()
        if (not callable(getattr(self._renderer, 'render', None)) or not callable(getattr(self._registry, 'get_grouped', None))
                or not callable(getattr(self._source_validator, 'validate', None)) or not callable(getattr(self._aggregator, 'aggregate', None))):
            raise ProviderConfigurationError()

    def _check_provider_configuration(self):
        if isinstance(self._provider, OpenRouterAdapter):
            try:
                config = self._provider._settings
                expected = next(iter(self._stage_settings.values()))
                if (type(config.openrouter_model) is not str or config.openrouter_model != self._model_id
                        or config.openrouter_reasoning_effort != self._reasoning_effort
                        or type(config.llm_service_provider_timeout_seconds) not in (int, float)
                        or config.llm_service_provider_timeout_seconds != expected.provider_timeout_seconds
                        or type(config.openrouter_require_parameters) is not bool
                        or config.openrouter_require_parameters is not expected.require_parameters):
                    raise ValueError()
            except (ValueError, TypeError, AttributeError):
                raise ProviderConfigurationError() from None

    async def run(self, request, *, deadline=None, diagnostics_factory=None, _verification_required=False):
        loop = asyncio.get_running_loop()
        if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
            raise ValueError('Invalid request deadline.')
        effective_deadline = min(loop.time() + self._request_timeout, deadline) if deadline is not None else loop.time() + self._request_timeout
        scope = asyncio.timeout_at(effective_deadline)
        try:
            async with scope:
                _check_deadline(effective_deadline)
                try:
                    plan = GroupedExtractionPlan.prepare(request, profile=self._profile, registry=self._registry)
                except (UnsupportedExtractionCapabilityError, SummaryDurationNotRepresentableError):
                    raise ExtractionServiceError(code='VALIDATION_ERROR') from None
                except PromptPreparationError:
                    raise ExtractionServiceError(code='PROVIDER_CONFIGURATION_ERROR') from None
                except (ValueError, TypeError, AttributeError):
                    raise ExtractionServiceError(code='VALIDATION_ERROR') from None
                _check_deadline(effective_deadline)
                try:
                    self._check_provider_configuration()
                    if not isinstance(self._renderer, GroupedPromptRenderer):
                        raise ValueError()
                    for stage, _ in plan.stages:
                        configured = self._stage_settings[stage]
                        configured.validate()
                        budget = self._renderer._budgets[stage]
                        if type(budget) is not int or budget != configured.max_output_tokens:
                            raise ValueError()
                except (ValueError, TypeError, AttributeError, KeyError):
                    raise ProviderConfigurationError() from None
                if type(_verification_required) is not bool:
                    raise ExtractionServiceError(code='INTERNAL_ERROR')
                context = RequestExecutionContext(plan, verification_required=_verification_required)
                collector = None
                if diagnostics_factory is not None:
                    try:
                        collector = diagnostics_factory(context)
                        if type(collector) is not RequestStageDiagnostics or collector._context is not context or collector.records:
                            raise ValueError()
                    except Exception:
                        raise ExtractionServiceError(code='INTERNAL_ERROR') from None
                _check_deadline(effective_deadline)
                executed = []
                last_completed = None
                for index, (stage, mask) in enumerate(plan.stages):
                    group_a = executed[0].source_validated if stage == 'group_b' and executed and executed[0].metadata.stage == 'group_a' else None
                    hints = (dict(preceding=tuple(item.source_validated for item in executed) if stage in SUMMARY_STAGES else ())
                             if self._profile == HYBRID_PROFILE else dict(group_a=group_a))
                    item = await self._stage(context, stage, mask, plan.bundles[index], hints,
                                             effective_deadline, scope, collector, last_completed)
                    executed.append(item)
                    last_completed = item.metadata.completed_at
                    _check_deadline(effective_deadline)
                try:
                    groups = {item.metadata.stage: item.source_validated for item in executed}
                    if self._profile == HYBRID_PROFILE:
                        aggregate = self._aggregator.aggregate(
                            plan, groups.get('decision_issue_extraction'), groups.get('summary_extraction'),
                            action_extraction=groups.get('action_extraction'))
                    else:
                        aggregate = self._aggregator.aggregate(plan, groups.get('group_a'), groups.get('group_b'))
                    _check_deadline(effective_deadline)
                    completed = max(datetime.now(timezone.utc), last_completed)
                    result = GroupedExecutionResult(aggregate, tuple(executed), completed)
                    result.validate()
                    if collector is not None:
                        collector.record_extraction(result)
                except ExtractionRequestTimeoutError:
                    raise
                except Exception:
                    raise ExtractionServiceError(code='INTERNAL_ERROR') from None
                _check_deadline(effective_deadline)
                return result
        except TimeoutError:
            if scope.expired():
                raise ExtractionRequestTimeoutError('Request deadline exceeded.') from None
            raise

    async def _stage(self, context, stage, mask, bundle, hints, deadline, scope, collector, last_completed):
        plan = context.plan
        try:
            context.validate()
            self._check_provider_configuration()
            settings = self._stage_settings[stage]
            settings.validate()
            if dict(plan.stages)[stage] != mask:
                raise ValueError()
            rendered = self._renderer.render(plan, bundle, **hints)
            provider_request = _check_rendered(rendered, plan, stage, mask, settings)
        except (ExtractionServiceError, ProviderConfigurationError):
            raise
        except Exception:
            raise ExtractionServiceError(code='INTERNAL_ERROR') from None
        _check_deadline(deadline)
        started = datetime.now(timezone.utc)
        if last_completed is not None:
            started = max(started, last_completed)
        start_tick = asyncio.get_running_loop().time()
        stage_id = secrets.token_hex(16)
        returned_model = None
        usage = None
        finish = None
        actual_cost = None
        upstream_route = None
        provider_observations = None
        outcome = 'failed'
        code = None
        category = 'internal_invariant'
        source = None
        candidate = None
        observed_candidate = None
        parse_diagnostic = None
        caught = None
        try:
            result = await ProviderTimeoutBound(self._provider, timeout_seconds=settings.provider_timeout_seconds).generate(provider_request)
            returned_model, usage, finish, actual_cost, upstream_route = _observe_result(result)
            _validate_result(result, returned_model, usage, finish)
            if returned_model != self._model_id:
                raise ProviderConfigurationError()
            _check_deadline(deadline)
            try:
                candidate = parse_group_candidate(result.content, plan.request, schema_version=plan.profile.candidate, stage=stage)
            except CandidateParseError as error:
                parse_diagnostic = (error.category, error.fields)
                category, code = 'candidate_schema_invalid', 'INVALID_STRUCTURED_OUTPUT'
                raise ExtractionServiceError(code=code) from None
            original_json = candidate.model_dump_json()
            observed_candidate = candidate_observation_binding(context, stage, stage_id, original_json)
            if collector is not None:
                collector.record_candidate(stage, candidate, stage_id)
            _check_deadline(deadline)
            try:
                source = self._source_validator.validate(plan, stage, candidate)
            except SourceValidationFailure:
                category, code = 'source_validation_failed', 'UNVERIFIED_EVIDENCE'
                raise ExtractionServiceError(code=code) from None
            if type(source) is not SourceValidatedGroup:
                raise ValueError('Invalid source state.')
            source.validate()
            if (source.plan != plan or source._plan_binding != _binding(plan)
                    or source.stage != stage or source.mask != mask
                    or source._original_json != original_json):
                raise ValueError('Invalid source state.')
            _check_deadline(deadline)
            outcome, category = 'succeeded', None
        except asyncio.CancelledError as error:
            caught = error
            if scope.expired():
                category, code = 'request_timeout', 'REQUEST_TIMEOUT'
            else:
                category, code = 'cancelled', None
        except ExtractionRequestTimeoutError as error:
            caught, category, code = error, 'request_timeout', 'REQUEST_TIMEOUT'
        except ProviderError as error:
            caught, code = error, error.code
            observed = _observe_provider_error(error)
            if observed[-1] is not None:
                returned_model, usage, finish, actual_cost, upstream_route, provider_observations = observed
            elif isinstance(error, ProviderTruncatedResponseError):
                finish = 'length'
            category = ('configuration' if isinstance(error, ProviderConfigurationError) else
                        'provider_rate_limit' if isinstance(error, ProviderRateLimitError) else
                        'provider_timeout' if isinstance(error, ProviderTimeoutError) else
                        'provider_truncated' if isinstance(error, ProviderTruncatedResponseError) else 'provider_failure')
        except ExtractionServiceError as error:
            caught = error
            if code is None:
                code = 'INTERNAL_ERROR'
        except Exception:
            caught = ExtractionServiceError(code='INTERNAL_ERROR')
            code, category = 'INTERNAL_ERROR', 'internal_invariant'
        if caught is None:
            try:
                _check_deadline(deadline)
            except ExtractionRequestTimeoutError as error:
                caught, outcome, category, code = error, 'failed', 'request_timeout', 'REQUEST_TIMEOUT'
        completed = max(datetime.now(timezone.utc), started)
        elapsed = max(0.0, asyncio.get_running_loop().time() - start_tick)
        artifact_count, source_valid_count = _artifact_counts(
            stage, candidate,
            source.source_valid_candidate if outcome == 'succeeded' else None)
        try:
            metadata = GenerationStageMetadata.create(
                context, stage, source_validated=source if outcome == 'succeeded' else None,
                stage_id=stage_id, candidate_observation_binding=observed_candidate,
                provider=self._provider_name, requested_model_id=self._model_id,
                returned_model_id=returned_model, started_at=started, completed_at=completed,
                token_usage=usage, effective_settings=settings, outcome=outcome, error_code=code,
                finish_category=finish, failure_category=category, elapsed_seconds=elapsed,
                provider_observations=provider_observations,
                actual_cost_usd=actual_cost, upstream_route=upstream_route,
                artifact_count=artifact_count, source_valid_count=source_valid_count,
                prompt_input_sha256=_prompt_input_digest(provider_request), candidate_parse_diagnostic=parse_diagnostic)
            executed = ExecutedExtractionGroup(source, metadata) if caught is None else None
            if caught is None and asyncio.get_running_loop().time() >= deadline:
                caught = ExtractionRequestTimeoutError('Request deadline exceeded.')
                completed = max(datetime.now(timezone.utc), started)
                elapsed = max(0.0, asyncio.get_running_loop().time() - start_tick)
                metadata = GenerationStageMetadata.create(
                    context, stage, stage_id=stage_id, candidate_observation_binding=observed_candidate, provider=self._provider_name, requested_model_id=self._model_id,
                    returned_model_id=returned_model, started_at=started, completed_at=completed,
                    token_usage=usage, effective_settings=settings, outcome='failed', error_code='REQUEST_TIMEOUT',
                    finish_category=finish, failure_category='request_timeout', elapsed_seconds=elapsed,
                    provider_observations=provider_observations,
                    actual_cost_usd=actual_cost, upstream_route=upstream_route,
                    artifact_count=artifact_count, source_valid_count=source_valid_count,
                    prompt_input_sha256=_prompt_input_digest(provider_request))
                executed = None
            if collector is not None:
                collector.record(metadata)
        except Exception:
            if isinstance(caught, asyncio.CancelledError):
                _logger.warning('Unable to finalize grouped stage diagnostics during cancellation.')
                raise caught from None
            raise ExtractionServiceError(code='INTERNAL_ERROR') from None
        if caught is not None:
            raise caught
        return executed
