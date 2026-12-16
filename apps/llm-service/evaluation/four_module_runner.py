"""Four-module offline and explicitly authorized OpenRouter evaluation runner."""
import argparse
import asyncio
import json
import os
import platform
import stat
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from importlib.metadata import version
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.core.config import Settings
from app.parsing.candidates import CandidateParseError
from app.providers.openrouter import _endpoint_and_key
from app.schemas.response import ExtractionResponse, validate_response_for_request
from app.services.grouped_planning import GROUPED_DEVELOPMENT_MODULES, FOUR_MODULE_PROFILE, HYBRID_PROFILE, HYBRID_STRATEGY, HYBRID_CAP_FIELDS, GroupedExtractionPlan, hybrid_stage_identity
from app.services.response_builder import ResponseBuilder
from evaluation.provenance import _git_provenance
from evaluation.four_module_data import BASE, ROOT, PAIRS, RUBRIC, decode, digest, load_v4
from evaluation.four_module_probes import probes, expected_claims
from evaluation.four_module_runtime import MODEL, STAGES, Script, execute, fingerprint, output_caps

SERVICE = BASE.parent
REPO = SERVICE.parents[1]


def external(path):
    path = Path(path).resolve()
    if path.is_relative_to(REPO):
        raise ValueError('Use storage outside the repository.')
    return path


def encode(value):
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, BaseModel):
        return value.model_dump(mode='json')
    raise TypeError(type(value))


def save(path, value):
    raw = json.dumps(value, default=encode, allow_nan=False, ensure_ascii=False, indent=2)
    with external(path).open('x') as out:
        out.write(raw)


def read(path):
    return decode(external(path).read_bytes())


class CapabilityEvidence(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    source_ref: str = Field(min_length=1, max_length=500)
    observation: str = Field(min_length=1, max_length=2000)


class CapabilityAttestation(BaseModel):
    """Operator-recorded external capability evidence; never sent to the provider."""
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False, str_strip_whitespace=True)
    schema_version: Literal['llm05-openrouter-capabilities-v1']
    attested_by: str = Field(min_length=1, max_length=200)
    attested_at: AwareDatetime
    phase: Literal['smoke', 'grouped', 'paired', 'combined', 'probes']
    planned_variant_ids: list[str] = Field(min_length=1)
    runtime_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    model_id: str = Field(min_length=1, max_length=200)
    context_window_tokens: PositiveInt
    max_output_tokens: PositiveInt
    max_generation_cost_bound_usd: float = Field(gt=0)
    input_tokens_per_utf8_byte: PositiveInt | None = None
    input_framing_tokens: int | None = Field(default=None, ge=0)
    stage_input_token_bounds: dict[str, PositiveInt] | None = None
    tokenizer_bound_evidence: CapabilityEvidence | None = None
    model_availability: CapabilityEvidence
    context_capacity: CapabilityEvidence
    json_object_mode: CapabilityEvidence
    provider_routing: CapabilityEvidence
    pricing: CapabilityEvidence
    reasoning_behavior: CapabilityEvidence
    privacy_retention: CapabilityEvidence
    timeout_compatibility: CapabilityEvidence

    @model_validator(mode='after')
    def validate_legacy_bounds(self):
        names = {'input_tokens_per_utf8_byte', 'input_framing_tokens',
                 'stage_input_token_bounds', 'tokenizer_bound_evidence'}
        if self.model_fields_set & names and (not names <= self.model_fields_set or
                any(getattr(self, name) is None for name in names)):
            raise ValueError('Incomplete legacy capability bounds.')
        return self


def _effective_configuration(mode, settings=None):
    if mode == 'scripted':
        return dict(provider='scripted', model=MODEL, caps=output_caps(), temperature=0,
            mode='json_object', reasoning_effort=None, request_timeout_seconds=420, provider_timeout_seconds=120,
            client_timeout_seconds=450,
            concurrency=1, allow_fallbacks=False, require_parameters=True,
            capability_attestation_sha256=None)
    settings = settings or Settings(_env_file=None)
    key = settings.openrouter_api_key
    return dict(provider='openrouter', model=settings.openrouter_model,
        base_url=settings.openrouter_base_url, caps=output_caps(settings),
        temperature=settings.openrouter_temperature, mode=settings.openrouter_structured_output_mode,
        reasoning_effort=settings.openrouter_reasoning_effort,
        request_timeout_seconds=settings.llm_service_request_timeout_seconds,
        provider_timeout_seconds=settings.llm_service_provider_timeout_seconds,
        client_timeout_seconds=settings.llm_service_request_timeout_seconds + 30,
        concurrency=1, allow_fallbacks=False,
        require_parameters=settings.openrouter_require_parameters,
        credentials_present=bool(key and key.get_secret_value().strip()))


def runtime_identity(execution_mode='scripted', settings=None, *, hybrid=False):
    sources = [SERVICE/'pyproject.toml', SERVICE/'uv.lock', BASE/'provenance.py',
               BASE/'four_module_runtime.py', BASE/'four_module_runner.py', BASE/'four_module_data.py',
               BASE/'four_module_probes.py', BASE/'llm05_loader.py', BASE/'llm05_schemas.py',
               BASE/'llm05_validation.py', BASE/'validation.py']
    sources += [p for p in (SERVICE/'app').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    git_sha, clean = _git_provenance(require_clean=False)
    inventory = {str(p.relative_to(SERVICE)):digest(p) for p in sources}
    if execution_mode == 'live' and settings is None:
        settings = Settings(_env_file=None)
    config = _effective_configuration(execution_mode, settings)
    if hybrid:
        config['caps'] = {stage: getattr(settings, field) if settings is not None else Settings.model_fields[field].default
                          for stage, field in HYBRID_CAP_FIELDS.items()}
    return dict(schema_version='llm05-runtime-v1', profile=asdict(HYBRID_PROFILE if hybrid else FOUR_MODULE_PROFILE),
        capabilities=sorted(GROUPED_DEVELOPMENT_MODULES),
        git_sha=git_sha, worktree_clean=clean,
        source_sha256=fingerprint(inventory), dependency_lock_sha256=digest(SERVICE/'uv.lock'),
        runtime_environment=dict(python=platform.python_version(), pydantic=version('pydantic'),
                                 fastapi=version('fastapi'), httpx=version('httpx'),
                                 pydantic_settings=version('pydantic-settings')),
        effective_configuration=config)


def plan(phase, saved_runtime=None, *, execution_mode='scripted', settings=None,
         capability_sha256=None, evidence_version=None, resume_from=None, _previous=None, _seen=None):
    hybrid = phase == 'hybrid'
    if hybrid and execution_mode == 'scripted' and (capability_sha256 is not None or evidence_version is not None):
        raise ValueError('Scripted Hybrid plans cannot include live capability evidence.')
    variants = load_v4()
    fixtures = probes() if phase=='probes' else {}
    runtime = (runtime_identity(execution_mode, settings, hybrid=hybrid)
               if saved_runtime is None else saved_runtime)
    jobs = {}
    if hybrid:
        config = runtime['effective_configuration']
        caps = config['caps']
        expected_provider = 'openrouter' if execution_mode == 'live' else 'scripted'
        if (runtime['profile'] != asdict(HYBRID_PROFILE) or config['provider'] != expected_provider
                or set(caps) != set(HYBRID_CAP_FIELDS)
                or any(type(value) is not int or value <= 0 for value in caps.values())):
            raise ValueError('Hybrid runtime identity mismatch.')
        for name, variant in variants.items():
            stage_plan = GroupedExtractionPlan.prepare(variant.request, profile=HYBRID_PROFILE)
            if set(variant.request.extraction.requested_modules) != GROUPED_DEVELOPMENT_MODULES or (
                    tuple(stage for stage, _ in stage_plan.stages) + ('verification',) != STAGES[HYBRID_STRATEGY]):
                raise ValueError('Hybrid preflight requires full-module stage plans.')
            jobs[name.replace('-grouped', '-hybrid-v1')] = (variant.request, None, variant.gold.model_dump(mode='json'))
    elif phase == 'probes':
        for name, (request, candidate, labels, relations) in fixtures.items():
            jobs[name] = (request, candidate, (labels, relations))
    else:
        if phase in ('grouped','smoke','paired'):
            for name, v in variants.items():
                if phase == 'smoke' and name != 'EASY-01-grouped':
                    continue
                jobs[name] = (v.request, None, v.gold.model_dump(mode='json'))
        if phase in ('paired','combined'):
            for case in PAIRS:
                v = variants[case+'-grouped']
                jobs[case+'-combined'] = (v.request, None, v.gold.model_dump(mode='json'))
    if not jobs:
        raise ValueError('Unsupported phase.')
    continuation = None
    if resume_from is not None:
        parent = external(resume_from)
        parent_jobs, parent_records = _previous if _previous is not None else restore(parent, _seen=_seen)
        parent_freeze = read(parent/'freeze.json')
        if (parent_freeze['phase'] != phase or fingerprint(parent_freeze['runtime']) != fingerprint(runtime)
                or parent_freeze.get('execution_mode', 'scripted') != execution_mode
                or list(parent_jobs) != list(jobs)):
            raise ValueError('Continuation requires the same phase, runtime and planned variants.')
        jobs = {name: jobs[name] for name in jobs if parent_records[name]['outcome'] == 'not_attempted'}
        if not jobs:
            raise ValueError('No unattempted variants remain.')
        parent_auth = read(parent/'authorization.json')
        continuation = dict(parent=str(parent), index_sha256=digest(parent/'index.json'),
            replay_key=fingerprint(dict(authorization_id=parent_auth['authorization_id'],
                                        plan_sha256=fingerprint(parent_freeze))))
    entries = {}
    for name, (request, candidate, gold) in jobs.items():
        strategy = HYBRID_STRATEGY if hybrid else 'probe' if candidate else 'combined' if name.endswith('-combined') else 'grouped'
        data = dict(dataset_id='synthetic-probes' if candidate else 'llm05-pilot-v1-v4',
            variant_id=name, canonical_request_sha256=fingerprint(request.model_dump(mode='json')),
            strategy=strategy, requested_modules=request.extraction.requested_modules,
            curated_input_sha256=fingerprint(candidate) if candidate else None)
        if hybrid:
            data['stage_identities'] = [hybrid_stage_identity(stage) for stage in STAGES[strategy]]
        generation = dict(fingerprint_schema_version='llm05-generation-v2' if hybrid else 'llm05-generation-v1',
            runtime_sha256=fingerprint(runtime), generation_input_sha256=fingerprint(data),
            planned_stages=list(STAGES[strategy]), effective_generation_settings=runtime['effective_configuration'])
        v = None if candidate else variants[name.replace('-combined','-grouped').replace('-hybrid-v1', '-grouped')]
        entries[name] = dict(**data, generation_input_sha256=generation['generation_input_sha256'],
            generation_fingerprint=fingerprint(generation), request_file_sha256=v.record.request_sha256 if v else None,
            gold_sha256=fingerprint(gold), probe_claims_sha256=fingerprint(expected_claims(name,gold[0])) if candidate else None,
            gold_file_sha256=v.record.gold_sha256 if v else None,
            expected_status=v.record.expected_outcome.http_status if v else None)
    freeze = dict(phase=phase, execution_mode=execution_mode,
        capability_attestation_sha256=capability_sha256, runtime=runtime, entries=entries, planned_variant_ids=list(jobs),
        selection='first-designated', manifest_sha256=digest(ROOT/'dataset-manifest.draft.json'),
        rubric_sha256=digest(RUBRIC), planned_generations=sum(len(STAGES[e['strategy']]) for e in entries.values()))
    if evidence_version is not None:
        freeze['evidence_version'] = evidence_version
        freeze['capability_evidence_sha256'] = freeze.pop('capability_attestation_sha256')
    if continuation is not None:
        freeze['continuation'] = continuation
    return freeze, jobs


class Authorization(BaseModel):
    model_config = ConfigDict(frozen=True,extra='forbid', strict=True, allow_inf_nan=False, str_strip_whitespace=True)
    authorization_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,100}$')
    authorized_by: str = Field(min_length=1)
    authorized_at: AwareDatetime
    phase: str
    planned_variant_ids: list[str]
    runtime_sha256: str
    plan_sha256: str
    max_cases: PositiveInt
    max_generations: PositiveInt
    spend_limit_usd: float = Field(gt=0)
    stage_bound_usd: float = Field(gt=0)
    account_limit_confirmed: bool
    hard_cap_enforced_by_runner: Literal[False]
    execution_mode: Literal['scripted', 'live'] = 'scripted'
    scripted_only: Literal[True] | None = True
    capability_attestation_sha256: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    capability_evidence_sha256: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    privacy_evidence_ref: str | None = Field(default=None, min_length=1, max_length=500)
    account_evidence_ref: str | None = Field(default=None, min_length=1, max_length=500)
    account_limit_remaining_usd: float | None = Field(default=None, gt=0)
    billing_scope_confirmed: bool | None = None
    live_policy_approval_ref: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode='after')
    def validate_execution_mode(self):
        if self.execution_mode == 'scripted' and (self.scripted_only is not True
                or self.capability_attestation_sha256 is not None or self.capability_evidence_sha256 is not None
                or self.privacy_evidence_ref is not None or self.account_evidence_ref is not None
                or self.account_limit_remaining_usd is not None or self.billing_scope_confirmed is not None
                or self.live_policy_approval_ref is not None):
            raise ValueError('Scripted authorization must remain explicitly offline.')
        if self.execution_mode == 'live' and (self.scripted_only is not None
                or (self.capability_attestation_sha256 is None) == (self.capability_evidence_sha256 is None)
                or self.live_policy_approval_ref is None
                or (self.capability_evidence_sha256 is not None and
                    (self.privacy_evidence_ref is None or self.account_evidence_ref is None
                     or self.account_limit_remaining_usd is None or self.billing_scope_confirmed is not True
                     or self.spend_limit_usd > self.account_limit_remaining_usd))):
            raise ValueError('Live authorization needs capability evidence and a live policy approval reference.')
        return self


def metadata_evidence(path, phase, runtime):
    """Freeze provider-advertised metadata; a snapshot is not a billing guarantee."""
    raw = external(path).read_bytes()
    return _metadata_evidence(raw.decode('utf-8'), phase, runtime)


def _metadata_evidence(metadata_raw, phase, runtime):
    metadata = decode(metadata_raw)
    data = metadata.get('data') if isinstance(metadata, dict) else None
    if not isinstance(data, dict) or data.get('id') != MODEL or not isinstance(data.get('endpoints'), list) or not data['endpoints']:
        raise ValueError('Provider metadata has no matching model endpoints.')
    strategies = {'smoke': ('grouped',), 'grouped': ('grouped',), 'paired': ('grouped', 'combined'),
                  'combined': ('combined',), 'probes': ('probe',), 'hybrid': (HYBRID_STRATEGY,)}
    caps = runtime['effective_configuration']['caps']
    expected_caps = HYBRID_CAP_FIELDS if phase == 'hybrid' else output_caps()
    if set(caps) != set(expected_caps) or any(type(value) is not int or value <= 0 for value in caps.values()):
        raise ValueError('Invalid effective output caps.')
    cap = max(caps[s] for strategy in strategies[phase] for s in STAGES[strategy])
    bounds, contexts, outputs = [], [], []
    advertised_compatible = 0
    for endpoint in data['endpoints']:
        if not isinstance(endpoint, dict) or endpoint.get('model_id') != MODEL:
            raise ValueError('Provider endpoint identity is missing or incompatible.')
        context, output, pricing = endpoint.get('context_length'), endpoint.get('max_completion_tokens'), endpoint.get('pricing')
        if type(context) is not int or context <= 0 or type(output) is not int or output <= 0 or not isinstance(pricing, dict):
            raise ValueError('Provider capacity or pricing is unavailable.')
        if context <= cap or output < cap:
            raise ValueError('A potential route has incompatible advertised capacity.')
        parameters = endpoint.get('supported_parameters')
        if not isinstance(parameters, list) or any(type(item) is not str for item in parameters):
            raise ValueError('Provider parameter support is unavailable.')
        required = {'response_format', 'temperature', 'max_tokens'}
        if runtime['effective_configuration'].get('reasoning_effort') is not None:
            required.add('reasoning')
        if required <= set(parameters):
            advertised_compatible += 1
        allowed = {'prompt', 'completion', 'input_cache_read', 'discount', 'overrides'}
        if pricing.keys() - allowed or not isinstance(pricing.get('overrides', []), list):
            raise ValueError('Unsupported provider pricing fields.')
        for entry in [pricing, *pricing.get('overrides', [])]:
            if not isinstance(entry, dict):
                raise ValueError('Invalid pricing override.')
            if entry is not pricing and entry.keys() - {'prompt', 'completion', 'input_cache_read',
                                                         'utc_days', 'utc_start', 'utc_end'}:
                raise ValueError('Unsupported provider pricing override.')
            try:
                prompt = Decimal(str(entry.get('prompt', pricing.get('prompt'))))
                completion = Decimal(str(entry.get('completion', pricing.get('completion'))))
                cache = entry.get('input_cache_read', pricing.get('input_cache_read'))
                if cache is None and endpoint.get('supports_implicit_caching') is not False:
                    raise ValueError('Cache pricing is unavailable.')
                cache = prompt if cache is None else Decimal(str(cache))
            except Exception as exc:
                raise ValueError('Provider pricing is unavailable.') from exc
            if (not prompt.is_finite() or not completion.is_finite() or not cache.is_finite()
                    or prompt < 0 or completion < 0 or cache < 0):
                raise ValueError('Provider pricing is invalid.')
            bounds.append(max(prompt, cache) * context + completion * cap)
        contexts.append(context)
        outputs.append(output)
    bound = max(bounds)
    if bound <= 0:
        raise ValueError('Provider pricing cannot establish a positive conservative bound.')
    if not advertised_compatible:
        raise ValueError('No endpoint advertises the required parameters.')
    return dict(schema_version='llm05-provider-evidence-v1', phase=phase,
                runtime_sha256=fingerprint(runtime), model_id=MODEL,
                metadata_sha256=sha256(metadata_raw.encode('utf-8')).hexdigest(),
                metadata_raw=metadata_raw, advertised=dict(min_context=min(contexts), min_output=min(outputs),
                parameter_compatible_endpoints=advertised_compatible,
                max_generation_cost_bound_usd=str(bound)), observed=None,
                limitations='Advertised snapshot; routing, account restrictions, privacy, pricing and behavior require confirmation.')


def live_preflight(settings, attestation, phase, planned_variant_ids=None, runtime_sha256=None):
    blockers = []
    if not settings.openrouter_api_key or not settings.openrouter_api_key.get_secret_value().strip():
        blockers.append('OPENROUTER_API_KEY is missing.')
    try:
        _endpoint_and_key(settings)
    except Exception:
        blockers.append('OpenRouter credential or endpoint configuration is invalid.')
    if settings.openrouter_base_url.rstrip('/') != 'https://openrouter.ai/api/v1':
        blockers.append('Provider route differs from the approved OpenRouter endpoint.')
    expected = dict(model=MODEL, temperature=0, mode='json_object', request_timeout_seconds=420,
                    provider_timeout_seconds=120, client_timeout_seconds=450, concurrency=1, allow_fallbacks=False,
                    require_parameters=True)
    actual = _effective_configuration('live', settings)
    for key, value in expected.items():
        if actual.get(key) != value:
            blockers.append(f'Effective setting {key} must equal {value!r}.')
    if not attestation:
        blockers.append('Provider metadata evidence is missing.')
    elif isinstance(attestation, dict):
        if (attestation.get('schema_version') != 'llm05-provider-evidence-v1'
                or attestation.get('phase') != phase or attestation.get('runtime_sha256') != runtime_sha256
                or attestation.get('model_id') != settings.openrouter_model):
            blockers.append('Provider metadata evidence does not match the runtime and phase.')
    else:
        blockers.append('Unsupported provider evidence version.')
    return blockers


class Ledger:
    def __init__(self, auth, freeze, settings=None):
        if (auth.authorized_at.utcoffset().total_seconds()!=0 or auth.phase != freeze['phase'] or auth.planned_variant_ids != freeze['planned_variant_ids']
                or auth.plan_sha256 != fingerprint(freeze) or auth.runtime_sha256 != fingerprint(freeze['runtime'])
                or auth.execution_mode != freeze.get('execution_mode', 'scripted')
                or (auth.capability_evidence_sha256 if freeze.get('evidence_version') == 'metadata-v1'
                    else auth.capability_attestation_sha256) != freeze.get('capability_evidence_sha256'
                    if freeze.get('evidence_version') == 'metadata-v1' else 'capability_attestation_sha256')
                or not auth.account_limit_confirmed or auth.authorized_at > datetime.now(timezone.utc)):
            raise ValueError('Authorization mismatch.')
        if auth.execution_mode == 'live' and (not auth.live_policy_approval_ref or not
                (auth.capability_attestation_sha256 or auth.capability_evidence_sha256)):
            raise ValueError('Live authorization is blocked pending approved policy and capability evidence.')
        if auth.execution_mode == 'live' and auth.phase == 'hybrid':
            if freeze.get('evidence_version') != 'metadata-v1' or auth.capability_evidence_sha256 is None:
                raise ValueError('Hybrid live authorization requires runtime-bound provider metadata.')
            if (auth.max_cases < len(freeze['planned_variant_ids'])
                    or auth.max_generations < freeze['planned_generations']):
                raise ValueError('Hybrid live authorization must cover every planned variant and generation.')
        self.incompatible = False
        self.attested_cost_bound = None
        self.frozen_hash = fingerprint(freeze)
        self.freeze = freeze
        self.settings = settings
        self.auth, self.calls, self.cases, self.stopped = auth, [], 0, False

    def stage_matches(self, variant, index, stage):
        stages = STAGES[self.freeze['entries'][variant]['strategy']]
        return index < len(stages) and stages[index] == stage

    def reserve(self, variant, count):
        a = self.auth
        if (self.stopped or self.cases >= len(a.planned_variant_ids)
                or count != len(STAGES[self.freeze['entries'][variant]['strategy']])
                or self.cases >= a.max_cases or len(self.calls)+count > a.max_generations
                or a.planned_variant_ids[self.cases] != variant):
            self.stopped = True
            return False
        self.cases += 1
        self.start = len(self.calls)
        self.count = count
        return self.allowed(variant, 0)

    def allowed(self, variant, index):
        a = self.auth
        costs = [c['actual_cost_usd'] for c in self.calls]
        runtime = runtime_identity(self.auth.execution_mode, self.settings, hybrid=self.auth.phase == 'hybrid')
        if (self.stopped or self.frozen_hash != fingerprint(self.freeze)
                or fingerprint(runtime) != a.runtime_sha256
                or a.planned_variant_ids[self.cases-1] != variant or index >= self.count
                or self.start+index != len(costs) or None in costs
                or sum(Decimal(str(c)) for c in costs)+Decimal(str(a.stage_bound_usd)) > Decimal(str(a.spend_limit_usd))):
            self.stopped = True
        return not self.stopped


def _claim_replay_slot(auth, freeze, replay_dir=None):
    if replay_dir is None:
        if auth.execution_mode == 'scripted':
            replay_dir = Path('/tmp') / f'llm05-scripted-{os.getuid()}'
        else:
            state_home = Path(os.environ.get('XDG_STATE_HOME', Path.home()/'.local/state'))
            replay_dir = state_home/'llm05'/'live-replay'
    requested_dir = Path(replay_dir).expanduser()
    if requested_dir.is_symlink():
        raise ValueError('Unsafe local authorization ledger.')
    ledger_dir = external(requested_dir)
    ledger_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = ledger_dir.stat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError('Unsafe local authorization ledger.')
    path = ledger_dir/auth.authorization_id
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as out:
        json.dump(dict(plan_sha256=fingerprint(freeze), authorization_sha256=fingerprint(auth.model_dump(mode='json')),
                       execution_mode=auth.execution_mode), out, allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    continuation = freeze.get('continuation')
    if continuation is not None:
        slot = ledger_dir/('continuation-' + continuation['replay_key'])
        descriptor = os.open(slot, flags, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as out:
            out.write(auth.authorization_id)
            out.flush()
            os.fsync(out.fileno())
    if hasattr(os, 'O_DIRECTORY'):
        directory = os.open(ledger_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return path


async def run(root, freeze, jobs, auth, scripts=None, *, settings=None,
              capability_attestation=None, capability_evidence=None, transport_factory=None, replay_dir=None):
    mode = auth.execution_mode
    capability_sha256 = auth.capability_evidence_sha256
    if mode == 'live':
        if type(settings) is not Settings or type(capability_evidence) is not dict or capability_attestation is not None:
            raise ValueError('Live execution requires effective settings and capability evidence.')
        if not freeze['runtime']['worktree_clean']:
            raise ValueError('Live execution requires a clean, committed runtime revision.')
        problems = live_preflight(settings, capability_evidence, auth.phase,
                                  freeze['planned_variant_ids'], fingerprint(freeze['runtime']))
        if problems:
            raise ValueError('Live preflight blocked: ' + ' '.join(problems))
        if capability_evidence != _metadata_evidence(capability_evidence['metadata_raw'], auth.phase, freeze['runtime']):
            raise ValueError('Provider metadata evidence is inconsistent.')
        if Decimal(capability_evidence['advertised']['max_generation_cost_bound_usd']) > Decimal(str(auth.stage_bound_usd)):
            raise ValueError('Authorized stage bound is below the conservative metadata cost bound.')
        if fingerprint(capability_evidence) != capability_sha256:
            raise ValueError('Capability evidence digest mismatch.')
        expected, expected_jobs = plan(auth.phase, execution_mode=mode, settings=settings,
                                       capability_sha256=capability_sha256, evidence_version='metadata-v1',
                                       resume_from=freeze.get('continuation', {}).get('parent'))
        if scripts not in (None, {}):
            raise ValueError('Live execution does not accept scripted provider outputs.')
    else:
        if settings is not None or capability_attestation is not None or capability_evidence is not None:
            raise ValueError('Scripted execution cannot accept live settings or attestations.')
        expected, expected_jobs = plan(auth.phase, resume_from=freeze.get('continuation', {}).get('parent'))
        if type(scripts) is not dict or list(scripts) != list(jobs) or any(type(v) is not list for v in scripts.values()):
            raise ValueError('Scripts must follow the exact plan.')
    if expected != freeze or expected_jobs != jobs:
        raise ValueError('Runtime or job mismatch.')
    ledger = Ledger(auth, freeze, settings=settings)
    if capability_evidence is not None:
        ledger.attested_cost_bound = float(capability_evidence['advertised']['max_generation_cost_bound_usd'])
    folder = external(root)/auth.authorization_id
    _claim_replay_slot(auth, freeze, replay_dir)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(folder/'freeze.json', freeze)
    save(folder/'authorization.json', auth)
    capability_path = None
    if capability_evidence is not None:
        save(folder/'capability-evidence.json', capability_evidence)
        capability_path = digest(folder/'capability-evidence.json')
    hashes = {}
    was_cancelled = False
    for name, (request, candidate, _) in jobs.items():
        entry = freeze['entries'][name]
        stages = STAGES[entry['strategy']]
        script = Script(ledger, name, stages, None if mode == 'live' else scripts[name],
                        settings=settings if mode == 'live' else None,
                        transport_factory=transport_factory)
        trace, response, outcome, error = {}, None, 'not_attempted', None
        started_at = datetime.now(timezone.utc)
        start = monotonic()
        cancelled = False
        if ledger.reserve(name, len(stages)):
            try:
                async with asyncio.timeout(freeze['runtime']['effective_configuration']['client_timeout_seconds']):
                    async with asyncio.timeout(max(0, script.deadline - monotonic())):
                        response = await execute(request, script, auth.runtime_sha256, trace, candidate)
                if monotonic() >= script.deadline:
                    response = None
                    raise TimeoutError()
                outcome = 'completed'
            except asyncio.CancelledError:
                outcome, error, cancelled = 'cancelled', 'cancelled', True
                ledger.stopped = True
            except Exception as exc:
                error = getattr(exc, 'code', type(exc).__name__)
                last = script.calls[-1] if script.calls else {}
                identified_truncation = error == 'PROVIDER_FAILURE' and last.get('provider_truncated') is True
                outcome = 'failed' if identified_truncation or not ledger.stopped else 'authorization_stopped'
                truncation = (identified_truncation
                              and last.get('finish_category') == 'length' and last.get('transport_completed') is True
                              and last.get('actual_cost_usd') is not None
                              and (last.get('returned_model_id') if mode == 'live' else last.get('model_id')) == MODEL
                              and (mode != 'live' or last.get('http_status') == 200))
                if ledger.incompatible or (script.calls and not script.calls[-1]['transport_completed']):
                    ledger.stopped = True
                candidate_failure = (isinstance(exc, CandidateParseError) and exc.category in
                                     ('invalid_json', 'duplicate_keys', 'invalid_root', 'schema_violation', 'request_mask_mismatch'))
                if (not script.calls or (not truncation and not candidate_failure
                        and error not in ('INVALID_STRUCTURED_OUTPUT', 'UNVERIFIED_EVIDENCE'))):
                    ledger.stopped = True
        metadata = trace.get('executed_stages') or ()
        for i, call in enumerate(script.calls):
            if i < len(metadata):
                stage = metadata[i]
                call.update(stage_completed=stage['outcome']=='succeeded', seconds=stage['elapsed_seconds'],
                            stage_id=stage['stage_id'], failure_category=stage['failure_category'])
            else:
                call.setdefault('stage_completed',False)
                call.setdefault('seconds',monotonic()-getattr(script, 'stage_start', start))
        if outcome=='authorization_stopped':
            error = None
            if 'terminal_outcome' in trace:
                trace['terminal_outcome'] = dict(kind=outcome,http_status=None,error_code=None,failure_category=None)
        trace = decode(json.dumps(trace,default=encode,allow_nan=False))
        record = dict(entry=entry, outcome=outcome, error=error, http_status=None, calls=script.calls,
                      execution_id=trace.get('execution_id') or uuid4().hex, run_id=auth.authorization_id,
                      observed_runtime_sha256=auth.runtime_sha256, started_at=started_at,
                      completed_at=datetime.now(timezone.utc), seconds=monotonic()-start,
                      response_sha256=fingerprint(response) if response else None, trace_sha256=fingerprint(trace),
                      response=response, trace=trace)
        path = folder/(name+'.json')
        save(path, record)
        hashes[name] = digest(path)
        was_cancelled = was_cancelled or cancelled
    index = dict(plan_sha256=fingerprint(freeze), records=hashes,
                 authorization_sha256=digest(folder/'authorization.json'))
    index['capability_evidence_sha256' if mode == 'live' else 'capability_attestation_sha256'] = capability_path
    save(folder/'index.json', index)
    if was_cancelled:
        raise asyncio.CancelledError()
    return folder


def restore(folder, *, _seen=None):
    folder = external(folder)
    seen = set() if _seen is None else set(_seen)
    if folder in seen or len(seen) >= 128:
        raise ValueError('Invalid continuation chain.')
    seen.add(folder)
    index = read(folder/'index.json')
    frozen = read(folder/'freeze.json')
    auth = Authorization.model_validate_json((folder/'authorization.json').read_bytes())
    evidence_version = frozen.get('evidence_version')
    if evidence_version not in (None, 'metadata-v1'):
        raise ValueError('Unsupported capability evidence version.')
    if evidence_version == 'metadata-v1' and auth.execution_mode != 'live':
        raise ValueError('Metadata evidence requires a live execution record.')
    Ledger(auth, frozen)
    continuation = frozen.get('continuation')
    previous = None
    if continuation is not None:
        if type(continuation) is not dict or set(continuation) != {'parent', 'index_sha256', 'replay_key'}:
            raise ValueError('Invalid continuation provenance.')
        previous = restore(continuation['parent'], _seen=seen)
    current, jobs = plan(frozen['phase'], frozen['runtime'],
                         execution_mode=frozen.get('execution_mode', 'scripted'),
                         capability_sha256=frozen.get('capability_evidence_sha256' if evidence_version == 'metadata-v1'
                                                      else 'capability_attestation_sha256'),
                         evidence_version=evidence_version,
                         resume_from=continuation['parent'] if continuation is not None else None,
                         _previous=previous, _seen=seen)
    if 'execution_mode' not in frozen and auth.execution_mode == 'scripted':
        current.pop('execution_mode')
        current.pop('capability_attestation_sha256')
    if current != frozen or frozen['runtime']['profile'] != asdict(HYBRID_PROFILE if frozen['phase'] == 'hybrid' else FOUR_MODULE_PROFILE):
        raise ValueError('Runtime profile or planned material mismatch.')
    expected_provider = 'openrouter' if auth.execution_mode == 'live' else 'scripted'
    if (digest(folder/'authorization.json') != index['authorization_sha256']
            or fingerprint(frozen) != index['plan_sha256'] or list(index['records']) != list(jobs)
            or frozen['runtime']['effective_configuration']['provider'] != expected_provider
            or index.get('capability_evidence_sha256' if evidence_version == 'metadata-v1'
                         else 'capability_attestation_sha256') != (digest(folder/('capability-evidence.json'
                if evidence_version == 'metadata-v1' else 'capability-attestation.json'))
                if auth.execution_mode == 'live' else None)):
        raise ValueError('Freeze mismatch.')
    if auth.execution_mode == 'live':
        if evidence_version == 'metadata-v1':
            evidence = read(folder/'capability-evidence.json')
            if (fingerprint(evidence) != auth.capability_evidence_sha256 or evidence !=
                    _metadata_evidence(evidence['metadata_raw'], frozen['phase'], frozen['runtime'])):
                raise ValueError('Provider metadata provenance mismatch.')
        else:
            attestation = CapabilityAttestation.model_validate_json((folder/'capability-attestation.json').read_bytes())
            if (fingerprint(attestation.model_dump(mode='json', exclude_unset=True)) != auth.capability_attestation_sha256
                or attestation.phase != frozen['phase']
                or attestation.planned_variant_ids != frozen['planned_variant_ids']
                or attestation.runtime_sha256 != fingerprint(frozen['runtime'])
                or attestation.model_id != frozen['runtime']['effective_configuration']['model']):
                raise ValueError('Capability attestation provenance mismatch.')
    records = {}
    for name, (request, candidate, _) in jobs.items():
        path = folder/(name+'.json')
        row = read(path)
        if digest(path) != index['records'][name] or row['entry'] != frozen['entries'][name]:
            raise ValueError('Execution mismatch.')
        if (row['observed_runtime_sha256'] != auth.runtime_sha256 or row['run_id'] != auth.authorization_id
                or row['trace_sha256'] != fingerprint(row['trace'])
                or row['response_sha256'] != (fingerprint(row['response']) if row['response'] else None)):
            raise ValueError('Record integrity failure.')
        stages = list(STAGES[row['entry']['strategy']])
        actual = [call['stage'] for call in row['calls']]
        if (actual != stages[:len(actual)] or row['outcome'] not in ('not_attempted','failed','cancelled','completed','authorization_stopped')
                or (row['outcome']=='not_attempted' and actual)
                or (candidate is not None and row['response'] is not None)):
            raise ValueError('Unexpected execution origin.')
        if row['outcome'] == 'completed':
            if (actual != stages or not all(c['stage_completed'] for c in row['calls'])
                    or not row['trace'].get('verdicts') or not row['trace'].get('claim_inventory')):
                raise ValueError('Incomplete stages.')
            if candidate is None:
                response = validate_response_for_request(request, ExtractionResponse.model_validate(row['response']))
                expected_prompt = 'combined-v1' if row['entry']['strategy']=='combined' else frozen['runtime']['profile']['extraction']
                if (response.processing.prompt_version != expected_prompt
                        or response.processing.provider != expected_provider
                        or response.processing.model_id!=frozen['runtime']['effective_configuration']['model']
                        or response.processing.evidence_prompt_version!=FOUR_MODULE_PROFILE.evidence):
                    raise ValueError('Incompatible processing metadata.')
                starts = {s.id:s.start for s in request.transcript.segments}
                for items in (response.modules.action_items,response.modules.decision_log,response.modules.open_issues):
                    for item in items:
                        if item.source_timestamp != ResponseBuilder._format_timestamp(min(starts[i] for i in item.source_segment_ids)):
                            raise ValueError('Source timestamp mismatch.')
        elif row['response'] is not None:
            raise ValueError('Partial publication.')
        records[name] = row
    if previous is not None:
        parent_jobs, parent_records = previous
        records = {name: records[name] if parent_records[name]['outcome'] == 'not_attempted'
                   else parent_records[name] for name in parent_jobs}
        return parent_jobs, records
    return jobs, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate-dataset')
    for cmd in ('preflight','run'):
        p = sub.add_parser(cmd)
        p.add_argument('phase', choices=['smoke','grouped','paired','combined','probes','hybrid'])
        p.add_argument('--mode', choices=['scripted','live'], default='scripted')
        p.add_argument('--model-endpoints', type=Path)
        p.add_argument('--resume-from', type=Path)
        if cmd == 'preflight':
            p.add_argument('--authorization', type=Path)
        if cmd == 'run':
            p.add_argument('root',type=Path)
            p.add_argument('authorization',type=Path)
            p.add_argument('scripts',type=Path, nargs='?')
    for cmd in ('prepare-review','score','report'):
        p = sub.add_parser(cmd)
        p.add_argument('folder',type=Path)
        if cmd != 'prepare-review':
            p.add_argument('reviews',type=Path)
        p.add_argument('output',type=Path)
    args = parser.parse_args()
    if args.command == 'validate-dataset':
        print(len(load_v4()), 'draft V4 requests,', len(probes()), 'synthetic probes')
    elif args.command in ('preflight','run'):
        if args.command == 'preflight':
            settings = Settings(_env_file=None) if args.mode == 'live' else None
            evidence = None
            capability_sha256 = None
            if args.authorization and args.mode != 'live':
                parser.error('--authorization is available only for live preflight.')
            runtime = runtime_identity(args.mode, settings, hybrid=args.phase == 'hybrid')
            metadata_error = None
            if args.model_endpoints:
                if args.mode != 'live':
                    parser.error('Provider metadata applies only to live preflight.')
                try:
                    evidence = metadata_evidence(args.model_endpoints, args.phase, runtime)
                    capability_sha256 = fingerprint(evidence)
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    metadata_error = str(exc)
            freeze, _ = plan(args.phase, runtime, execution_mode=args.mode, settings=settings,
                             capability_sha256=capability_sha256,
                             evidence_version='metadata-v1' if args.mode == 'live' else None,
                             resume_from=args.resume_from)
            blockers = []
            if args.mode == 'live':
                blockers = live_preflight(settings, evidence, args.phase,
                                          freeze['planned_variant_ids'], fingerprint(freeze['runtime']))
                if metadata_error:
                    blockers.append('Provider metadata invalid: ' + metadata_error)
                if not freeze['runtime']['worktree_clean']:
                    blockers.append('Live evaluation requires a clean, committed runtime revision.')
                if not args.authorization:
                    blockers.append('Per-phase live authorization is missing.')
                    blockers.append('Verified account, billing-scope and privacy evidence is missing.')
                else:
                    try:
                        auth = Authorization.model_validate_json(external(args.authorization).read_bytes())
                        Ledger(auth, freeze, settings)
                        first_variant = freeze['planned_variant_ids'][0]
                        first_stage_count = len(STAGES[freeze['entries'][first_variant]['strategy']])
                        if (evidence is None or Decimal(str(auth.stage_bound_usd)) < Decimal(evidence['advertised']['max_generation_cost_bound_usd'])
                                or auth.max_generations < first_stage_count
                                or auth.spend_limit_usd < auth.stage_bound_usd):
                            blockers.append('Authorization limits do not cover the attested bound and first invocation plan.')
                    except Exception as exc:
                        blockers.append(f'Live authorization check failed: {getattr(exc, "message", str(exc))}')
            print(json.dumps(dict(freeze=freeze,plan_sha256=fingerprint(freeze),
                                  runtime_sha256=fingerprint(freeze['runtime']),
                                  prerequisites=dict(ready=not blockers, blockers=blockers,
                                      capability_evidence_sha256=capability_sha256,
                                      advertised=evidence['advertised'] if evidence else None,
                                      observed=None)),
                             indent=2))
        else:
            raw = external(args.authorization).read_bytes()
            decode(raw)
            auth = Authorization.model_validate_json(raw)
            if auth.execution_mode != args.mode:
                parser.error('Selected --mode does not match the authorization record.')
            settings = Settings(_env_file=None) if args.mode == 'live' else None
            evidence = None
            capability_sha256 = None
            runtime = runtime_identity(args.mode, settings, hybrid=args.phase == 'hybrid')
            if args.model_endpoints:
                if args.mode != 'live':
                    parser.error('Provider metadata applies only to live execution.')
                evidence = metadata_evidence(args.model_endpoints, args.phase, runtime)
                capability_sha256 = fingerprint(evidence)
            freeze, jobs = plan(args.phase, runtime, execution_mode=args.mode, settings=settings,
                                capability_sha256=capability_sha256,
                                evidence_version='metadata-v1' if args.mode == 'live' else None,
                                resume_from=args.resume_from)
            scripts = read(args.scripts) if args.scripts else None
            if args.mode == 'scripted' and scripts is None:
                parser.error('Scripted execution requires a scripts JSON file.')
            print(asyncio.run(run(args.root, freeze, jobs, auth, scripts, settings=settings,
                                  capability_evidence=evidence)))
    else:
        from evaluation.four_module_scoring import templates, report
        jobs, records = restore(args.folder)
        result = (templates(jobs, records) if args.command == 'prepare-review' else
                  report(jobs, records, read(args.reviews)))
        save(args.output, result)


if __name__ == '__main__':
    main()
