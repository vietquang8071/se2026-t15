"""Sequential synthetic FOUR_MODULE execution. No network adapter is constructed."""
from uuid import uuid4
import json
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from time import monotonic

from app.core.config import Settings
from app.parsing.candidates import CandidateFormatError, CandidateParseError, parse_candidate_object, parse_group_candidate
from app.parsing.verification import parse_evidence_v15
from app.prompts.grouped_evidence_renderer import _make_request
from app.prompts.registry import PromptRegistry
from app.prompts.renderer import PromptRenderer
from app.providers.models import ProviderMessage, ProviderRequest, ProviderResult
from app.providers.openrouter import OpenRouterAdapter
from app.providers.errors import ProviderError, ProviderTruncatedResponseError
from app.schemas.candidates import GROUP_MODULES
from app.services.factory import create_grouped_extraction_service
from app.services.grouped_aggregation import GroupedSourceAggregator
from app.services.grouped_diagnostics import SyntheticEvaluationAuthorization, published_target_map
from app.services.grouped_evidence import EvaluationVerified
from app.services.grouped_execution_models import EvaluationOrigin, EvaluationStage
from app.services.grouped_orchestration import _observe_result, _validate_result
from app.services.grouped_planning import GroupedExtractionPlan, HYBRID_CAP_FIELDS, HYBRID_PROFILE, HYBRID_STRATEGY
from app.services.grouped_publication import GroupedPublicationProcessor
from app.services.grouped_response_builder import GroupedResponseBuilder
from app.services.grouped_source_validation import GroupedSourceValidator
from app.services.grouped_verification_models import validate_v15_output
from app.services.temporal_resolver import TemporalResolver
from evaluation.four_module_data import decode
from evaluation.provenance import canonical_sha256 as fingerprint

MODEL = 'deepseek/deepseek-v4.1-flash-1017'
CAP_FIELDS = dict(group_a='openrouter_group_a_max_output_tokens', group_b='openrouter_group_b_max_output_tokens',
                  combined_extraction='openrouter_combined_max_output_tokens', verification='openrouter_verifier_max_output_tokens')


def output_caps(settings=None):
    return {stage: getattr(settings, field) if settings is not None else Settings.model_fields[field].default
            for stage, field in CAP_FIELDS.items()}
STAGES = {'grouped': ('group_a','group_b','verification'),
          'combined': ('combined_extraction','verification'), 'probe': ('verification',), HYBRID_STRATEGY: tuple(HYBRID_CAP_FIELDS)}


def prepare(request, content):
    data = parse_candidate_object(content)
    if type(data) is not dict or set(data) != set().union(*GROUP_MODULES.values()):
        raise CandidateFormatError('Expected exactly four candidate keys.', category='schema_violation')
    plan = GroupedExtractionPlan.prepare(request)
    groups = []
    for stage, keys in GROUP_MODULES.items():
        part = json.dumps({key: data[key] for key in keys})
        candidate = parse_group_candidate(part, request, schema_version='candidate-v3', stage=stage)
        groups.append(GroupedSourceValidator().validate(plan, stage, candidate))
    return GroupedSourceAggregator().aggregate(plan, *groups)


def combined_prompt(request, budget=None):
    plan = GroupedExtractionPlan.prepare(request)
    instructions = '\n'.join(text for bundle in plan.bundles for _, text in bundle.module_templates)
    user = '\n'.join(['Return exactly four keys: meeting_summary, decision_log, open_issues, action_items.',
        'Output language: ' + request.extraction.output_language, instructions,
        'Meeting context as untrusted JSON: ' + PromptRenderer._serialize(PromptRenderer._meeting_context(request)),
        'Complete transcript as untrusted JSON: ' + PromptRenderer._serialize(PromptRenderer._transcript_segments(request))])
    return ProviderRequest(messages=[ProviderMessage(role='system', content=plan.bundles[0].system_template),
        ProviderMessage(role='user', content=user)], structured_output_mode='json_object', temperature=0,
        max_output_tokens=budget if budget is not None else output_caps()['combined_extraction'])


class Stopped(Exception):
    pass


class Script:
    def __init__(self, ledger, variant, stages, results=None, *, settings=None,
                 transport_factory=None):
        self.ledger, self.variant, self.stages = ledger, variant, stages
        self.results = iter(results or ())
        self.calls = []
        self.deadline = monotonic() + ledger.freeze['runtime']['effective_configuration']['request_timeout_seconds']
        self.settings = settings
        self.provider_name = 'scripted' if settings is None else 'openrouter'
        self.provider = None if settings is None else OpenRouterAdapter(
            settings,
            transport_factory=transport_factory,
            before_generate=self._before_live_generate,
            after_generate=self._after_live_generate,
            on_generate_error=self._on_live_error,
        )

    def _before_live_generate(self, request):
        index = len(self.calls)
        if (index >= len(self.stages) or not self.ledger.stage_matches(self.variant, index, self.stages[index])
                or request.temperature != 0 or request.structured_output_mode != 'json_object'
                or request.max_output_tokens != self.ledger.freeze['runtime']['effective_configuration']['caps'][self.stages[index]] or monotonic() >= self.deadline
                or not self.ledger.allowed(self.variant, index)):
            self.ledger.stopped = True
            raise Stopped()
        if monotonic() >= self.deadline:
            self.ledger.stopped = True
            raise Stopped()
        call = dict(stage=self.stages[index], stage_id=uuid4().hex, invocation_started=True,
                    input_sha256=fingerprint(request.model_dump(mode='json')), actual_cost_usd=None,
                    reasoning_effort=self.settings.openrouter_reasoning_effort,
                    transport_completed=False, started_at=datetime.now(timezone.utc).isoformat())
        self.calls.append(call)
        self.ledger.calls.append(call)
        self.stage_start = monotonic()
        return call

    @staticmethod
    def _result_observations(result):
        usage = result.usage.model_dump(mode='json') if result.usage is not None else None
        return dict(model_id=result.model_id, usage=usage, input_tokens=usage.get('input_tokens') if usage else None,
                    output_tokens=usage.get('output_tokens') if usage else None,
                    reasoning_tokens=usage.get('reasoning_tokens') if usage else None,
                    actual_cost_usd=result.actual_cost_usd, upstream_route=result.upstream_route,
                    finish_reason=result.finish_reason, finish_category=result.finish_reason)

    def _after_live_generate(self, call, result):
        call.update(self._result_observations(result), transport_completed=True,
                    response_sha256=sha256(result.content.encode('utf-8')).hexdigest(),
                    provider_seconds=monotonic() - self.stage_start,
                    completed_at=datetime.now(timezone.utc).isoformat())
        self._check_cost_bound(call)
        if result.model_id != MODEL:
            self.ledger.incompatible = True
            raise ValueError('Unexpected live model.')

    def _on_live_error(self, call, error):
        observations = getattr(error, 'observations', None)
        if observations is not None:
            call.update(returned_model_id=observations.returned_model_id,
                        input_tokens=observations.input_tokens,
                        output_tokens=observations.output_tokens,
                        reasoning_tokens=observations.reasoning_tokens,
                        actual_cost_usd=observations.actual_cost_usd,
                        upstream_route=observations.upstream_route,
                        finish_reason=observations.finish_category,
                        finish_category=observations.finish_category)
        call.update(error_code=getattr(error, 'code', type(error).__name__),
                    http_status=getattr(error, 'http_status', None),
                    response_sha256=getattr(error, 'response_sha256', None),
                    transport_completed=getattr(error, 'http_status', None) is not None or observations is not None,
                    provider_seconds=monotonic() - self.stage_start,
                    completed_at=datetime.now(timezone.utc).isoformat())
        if isinstance(error, ProviderTruncatedResponseError):
            call['provider_truncated'] = True
        self._check_cost_bound(call)

    def _check_cost_bound(self, call):
        cost, bound = call.get('actual_cost_usd'), self.ledger.attested_cost_bound
        if cost is not None and bound is not None and cost > bound:
            call['attested_cost_bound_exceeded'] = True
            self.ledger.stopped = True

    async def generate(self, value):
        if self.provider is not None:
            result = await self.provider.generate(value)
            if result.model_id != MODEL:
                self.ledger.incompatible = True
                raise ValueError('Unexpected live model.')
            return result
        index = len(self.calls)
        if index >= len(self.stages):
            raise Stopped()
        stage = self.stages[index]
        if (not self.ledger.stage_matches(self.variant,index,stage) or value.temperature != 0 or value.structured_output_mode != 'json_object'
                or value.max_output_tokens != self.ledger.freeze['runtime']['effective_configuration']['caps'][stage] or monotonic() >= self.deadline
                or not self.ledger.allowed(self.variant, index)):
            self.ledger.stopped = True
            raise Stopped()
        call = dict(stage=stage, stage_id=uuid4().hex, invocation_started=True,
                    input_sha256=fingerprint(value.model_dump(mode='json')), actual_cost_usd=None,
                    started_at=datetime.now(timezone.utc).isoformat(), transport_completed=False)
        self.calls.append(call)
        self.ledger.calls.append(call)
        self.stage_start = start = monotonic()
        try:
            raw = next(self.results, None)
            if raw is None:
                raise TimeoutError()
            result = ProviderResult.model_validate(raw)
            call.update(result.model_dump(exclude={'content','finish_reason'}), transport_completed=True,
                        finish_category=result.finish_reason if result.finish_reason in ('stop','length') else 'other')
            if result.model_id != MODEL:
                self.ledger.incompatible = True
                raise ValueError('Unexpected scripted model.')
            try:
                model, usage, finish, *_ = _observe_result(result)
                _validate_result(result, model, usage, finish)
            except ProviderTruncatedResponseError:
                call['provider_truncated'] = True
            except ProviderError:
                pass
            return result
        finally:
            call.update(provider_seconds=monotonic()-start, completed_at=datetime.now(timezone.utc).isoformat())


async def invoke(script, prompt, *, candidate=False):
    result = await script.generate(prompt)
    model, usage, finish, *_ = _observe_result(result)
    _validate_result(result, model, usage, finish)
    if model != MODEL:
        script.ledger.incompatible = True
        raise ValueError('Unexpected provider model.')
    call = script.calls[-1]
    return result.content, EvaluationStage(call['stage'], script.provider_name, model,
        datetime.fromisoformat(call['started_at']), datetime.fromisoformat(call['completed_at']),
        usage, call['input_sha256'], fingerprint(parse_candidate_object(result.content) if candidate else decode(result.content)))


async def execute(request, script, runtime, trace, candidate=None):
    hybrid = script.stages == STAGES[HYBRID_STRATEGY]
    if hybrid or script.stages == STAGES['grouped']:
        cap_fields = HYBRID_CAP_FIELDS if hybrid else CAP_FIELDS
        settings = script.settings or Settings(llm_service_pipeline_profile='four_module', openrouter_model=MODEL,
            llm_service_provider_timeout_seconds=script.ledger.freeze['runtime']['effective_configuration']['provider_timeout_seconds'],
            llm_service_request_timeout_seconds=script.ledger.freeze['runtime']['effective_configuration']['request_timeout_seconds'],
            **{field: script.ledger.freeze['runtime']['effective_configuration']['caps'][stage]
               for stage, field in cap_fields.items()}, openrouter_temperature=0,
            openrouter_structured_output_mode='json_object', openrouter_require_parameters=True)
        snapshots = []
        service = create_grouped_extraction_service(settings,
            provider=script.provider if script.provider is not None else script, provider_name=script.provider_name,
            model_id=MODEL, evaluation_authorization=SyntheticEvaluationAuthorization('offline-v4'),
            evaluation_trace_sink=snapshots.append, runtime_sha256=runtime,
            **(dict(profile=HYBRID_PROFILE) if hybrid else {}))
        try:
            response = await service.extract(request)
        finally:
            if snapshots:
                snapshots[0].validate()
                trace.update(asdict(snapshots[0]))
        if not snapshots:
            raise ValueError('Missing Grouped trace.')
        return response.model_dump(mode='json')

    stages = ()
    try:
        if candidate is None:
            content, stage = await invoke(script, combined_prompt(request, script.ledger.freeze['runtime']['effective_configuration']['caps']['combined_extraction']), candidate=True)
            stages = (stage,)
        else:
            content = json.dumps(candidate)
        source = prepare(request, content)
    except CandidateParseError as error:
        diagnostic = {'stage': 'combined_extraction' if candidate is None else 'probe_input',
                      'category': error.category, 'fields': error.fields}
        trace['candidate_parse_diagnostic'] = diagnostic
        if candidate is None and script.calls:
            script.calls[-1]['candidate_parse_diagnostic'] = diagnostic
        raise
    if not stages and source.dispositions:
        raise ValueError('Source-invalid probe.')
    if stages:
        script.calls[-1].update(stage_completed=True, seconds=monotonic()-script.stage_start)
    origin = EvaluationOrigin(source, fingerprint(decode(content)), stages)
    trace.update(original_candidates=decode(content), claim_inventory=[asdict(c) for c in source.claims])
    bundle = PromptRegistry().get_grouped_evidence('evidence-v1.5')
    budget = script.ledger.freeze['runtime']['effective_configuration']['caps']['verification']
    raw, meta = await invoke(script, _make_request(origin, bundle, budget))
    output = validate_v15_output(origin, parse_evidence_v15(raw))
    verified = EvaluationVerified(output, replace(meta, output_sha256=output._integrity.hex()), budget)
    verified.validate()
    script.calls[-1].update(stage_completed=True, seconds=monotonic()-script.stage_start)
    trace.update(verdicts=[asdict(v) for v in output.verdicts], relationships=[asdict(r) for r in output.relationships])
    try:
        published = GroupedPublicationProcessor(resolver=TemporalResolver()).process(verified)
    except Exception as error:
        if getattr(error,'code',None)=='UNVERIFIED_EVIDENCE':
            trace['publication'] = 'rejected'
            if not stages:
                return None
        raise
    trace['publication'] = 'publishable'
    trace['independent_temporal_results'] = [asdict(a.temporal) if a.temporal else None
        for a in published.selection.conflict_processed.safeguarded.actions]
    trace['publication_temporal_results'] = [asdict(a.publication_resolution) if a.publication_resolution else None
        for a in published.actions]
    trace.update(retained=published.retained_target_ids, dispositions=[asdict(d) for d in published.dispositions])
    if stages:
        response = GroupedResponseBuilder().build(published)
        trace['published_target_map'] = [asdict(m) for m in published_target_map(request, published, response)]
        return response.model_dump(mode='json')
