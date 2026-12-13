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
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.core.config import Settings
from app.providers.openrouter import _endpoint_and_key
from app.schemas.response import ExtractionResponse, validate_response_for_request
from app.services.grouped_planning import GROUPED_DEVELOPMENT_MODULES, FOUR_MODULE_PROFILE
from app.services.response_builder import ResponseBuilder
from evaluation.provenance import _git_provenance
from evaluation.four_module_data import BASE, ROOT, PAIRS, RUBRIC, decode, digest, load_v4
from evaluation.four_module_probes import probes, expected_claims
from evaluation.four_module_runtime import CAPS, MODEL, STAGES, Script, execute, fingerprint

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
    input_tokens_per_utf8_byte: PositiveInt
    input_framing_tokens: int = Field(ge=0)
    stage_input_token_bounds: dict[str, PositiveInt]
    tokenizer_bound_evidence: CapabilityEvidence
    model_availability: CapabilityEvidence
    context_capacity: CapabilityEvidence
    json_object_mode: CapabilityEvidence
    provider_routing: CapabilityEvidence
    pricing: CapabilityEvidence
    reasoning_behavior: CapabilityEvidence
    privacy_retention: CapabilityEvidence
    timeout_compatibility: CapabilityEvidence


def _effective_configuration(mode, settings=None):
    if mode == 'scripted':
        return dict(provider='scripted', model=MODEL, caps=dict(CAPS), temperature=0,
            mode='json_object', request_timeout_seconds=300, provider_timeout_seconds=90,
            concurrency=1, allow_fallbacks=False, require_parameters=True,
            capability_attestation_sha256=None)
    settings = settings or Settings(_env_file=None)
    key = settings.openrouter_api_key
    return dict(provider='openrouter', model=settings.openrouter_model,
        base_url=settings.openrouter_base_url, caps=dict(group_a=settings.openrouter_group_a_max_output_tokens,
            group_b=settings.openrouter_group_b_max_output_tokens,
            combined_extraction=CAPS['combined_extraction'], verification=settings.openrouter_verifier_max_output_tokens),
        temperature=settings.openrouter_temperature, mode=settings.openrouter_structured_output_mode,
        request_timeout_seconds=settings.llm_service_request_timeout_seconds,
        provider_timeout_seconds=settings.llm_service_provider_timeout_seconds,
        concurrency=1, allow_fallbacks=False,
        require_parameters=settings.openrouter_require_parameters,
        credentials_present=bool(key and key.get_secret_value().strip()))


def runtime_identity(execution_mode='scripted', settings=None):
    sources = [SERVICE/'pyproject.toml', SERVICE/'uv.lock', BASE/'provenance.py',
               BASE/'four_module_runtime.py', BASE/'four_module_runner.py', BASE/'four_module_data.py',
               BASE/'four_module_probes.py', BASE/'llm05_loader.py', BASE/'llm05_schemas.py',
               BASE/'llm05_validation.py', BASE/'validation.py']
    sources += [p for p in (SERVICE/'app').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    git_sha, clean = _git_provenance(require_clean=False)
    inventory = {str(p.relative_to(SERVICE)):digest(p) for p in sources}
    return dict(schema_version='llm05-runtime-v1', profile=asdict(FOUR_MODULE_PROFILE),
        capabilities=sorted(GROUPED_DEVELOPMENT_MODULES),
        git_sha=git_sha, worktree_clean=clean,
        source_sha256=fingerprint(inventory), dependency_lock_sha256=digest(SERVICE/'uv.lock'),
        runtime_environment=dict(python=platform.python_version(), pydantic=version('pydantic'),
                                 fastapi=version('fastapi'), httpx=version('httpx'),
                                 pydantic_settings=version('pydantic-settings')),
        effective_configuration=_effective_configuration(execution_mode, settings))


def plan(phase, saved_runtime=None, *, execution_mode='scripted', settings=None,
         capability_sha256=None):
    variants = load_v4()
    fixtures = probes() if phase=='probes' else {}
    runtime = (runtime_identity(execution_mode, settings)
               if saved_runtime is None else saved_runtime)
    jobs = {}
    if phase == 'probes':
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
    entries = {}
    for name, (request, candidate, gold) in jobs.items():
        strategy = 'probe' if candidate else 'combined' if name.endswith('-combined') else 'grouped'
        data = dict(dataset_id='synthetic-probes' if candidate else 'llm05-pilot-v1-v4',
            variant_id=name, canonical_request_sha256=fingerprint(request.model_dump(mode='json')),
            strategy=strategy, requested_modules=request.extraction.requested_modules,
            curated_input_sha256=fingerprint(candidate) if candidate else None)
        generation = dict(fingerprint_schema_version='llm05-generation-v1', runtime_sha256=fingerprint(runtime),
            generation_input_sha256=fingerprint(data), planned_stages=list(STAGES[strategy]),
            effective_generation_settings=runtime['effective_configuration'])
        v = None if candidate else variants[name.replace('-combined','-grouped')]
        entries[name] = dict(**data, generation_input_sha256=generation['generation_input_sha256'],
            generation_fingerprint=fingerprint(generation), request_file_sha256=v.record.request_sha256 if v else None,
            gold_sha256=fingerprint(gold), probe_claims_sha256=fingerprint(expected_claims(name,gold[0])) if candidate else None,
            gold_file_sha256=v.record.gold_sha256 if v else None,
            expected_status=v.record.expected_outcome.http_status if v else None)
    freeze = dict(phase=phase, execution_mode=execution_mode,
        capability_attestation_sha256=capability_sha256, runtime=runtime, entries=entries, planned_variant_ids=list(jobs),
        selection='first-designated', manifest_sha256=digest(ROOT/'dataset-manifest.draft.json'),
        rubric_sha256=digest(RUBRIC), planned_generations=sum(len(STAGES[e['strategy']]) for e in entries.values()))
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
    live_policy_approval_ref: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode='after')
    def validate_execution_mode(self):
        if self.execution_mode == 'scripted' and (self.scripted_only is not True
                or self.capability_attestation_sha256 is not None or self.live_policy_approval_ref is not None):
            raise ValueError('Scripted authorization must remain explicitly offline.')
        if self.execution_mode == 'live' and (self.scripted_only is not None
                or self.capability_attestation_sha256 is None or self.live_policy_approval_ref is None):
            raise ValueError('Live authorization needs capability evidence and a live policy approval reference.')
        return self


def load_capability_attestation(path):
    raw = external(path).read_bytes()
    decode(raw)
    attestation = CapabilityAttestation.model_validate_json(raw)
    return attestation, fingerprint(attestation.model_dump(mode='json'))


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
    expected = dict(model=MODEL, temperature=0, mode='json_object', request_timeout_seconds=300,
                    provider_timeout_seconds=90, concurrency=1, allow_fallbacks=False,
                    require_parameters=True)
    actual = _effective_configuration('live', settings)
    for key, value in expected.items():
        if actual.get(key) != value:
            blockers.append(f'Effective setting {key} must equal {value!r}.')
    if actual['caps'] != CAPS:
        blockers.append('Effective output caps must equal the approved 8192/8192/16384/12288 values.')
    if not attestation:
        blockers.append('External capability attestation is missing.')
    else:
        strategies = {
            'smoke': ('grouped',), 'grouped': ('grouped',),
            'paired': ('grouped', 'combined'), 'combined': ('combined',), 'probes': ('probe',),
        }
        required_output_tokens = max(CAPS[stage] for strategy in strategies[phase] for stage in STAGES[strategy])
        required_stages = {stage for strategy in strategies[phase] for stage in STAGES[strategy]}
        if set(attestation.stage_input_token_bounds) != required_stages:
            blockers.append('Capability evidence must bound the complete input of every planned stage.')
        elif any(attestation.stage_input_token_bounds[stage] + CAPS[stage] > attestation.context_window_tokens
                 for stage in required_stages):
            blockers.append('Attested stage input and output budgets exceed context capacity.')
        if attestation.phase != phase:
            blockers.append('Capability attestation phase does not match the plan.')
        if planned_variant_ids is not None and attestation.planned_variant_ids != planned_variant_ids:
            blockers.append('Capability attestation variants do not match the plan.')
        if runtime_sha256 is not None and attestation.runtime_sha256 != runtime_sha256:
            blockers.append('Capability attestation runtime does not match the plan.')
        if attestation.model_id != settings.openrouter_model:
            blockers.append('Capability attestation model does not match configured model.')
        if attestation.max_output_tokens < required_output_tokens:
            blockers.append(f'Attested output capacity does not cover the {required_output_tokens}-token planned stage cap.')
        if attestation.context_window_tokens <= attestation.max_output_tokens:
            blockers.append('Attested context capacity does not exceed the maximum output cap.')
        if (attestation.attested_at.utcoffset().total_seconds() != 0
                or attestation.attested_at > datetime.now(timezone.utc)):
            blockers.append('Capability attestation timestamp must be UTC.')
    return blockers


class Ledger:
    def __init__(self, auth, freeze, settings=None):
        if (auth.authorized_at.utcoffset().total_seconds()!=0 or auth.phase != freeze['phase'] or auth.planned_variant_ids != freeze['planned_variant_ids']
                or auth.plan_sha256 != fingerprint(freeze) or auth.runtime_sha256 != fingerprint(freeze['runtime'])
                or auth.execution_mode != freeze.get('execution_mode', 'scripted')
                or auth.capability_attestation_sha256 != freeze.get('capability_attestation_sha256')
                or not auth.account_limit_confirmed or auth.authorized_at > datetime.now(timezone.utc)):
            raise ValueError('Authorization mismatch.')
        if auth.execution_mode == 'live' and (not auth.live_policy_approval_ref or not auth.capability_attestation_sha256):
            raise ValueError('Live authorization is blocked pending approved policy and capability evidence.')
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
        runtime = runtime_identity(self.auth.execution_mode, self.settings)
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
    if hasattr(os, 'O_DIRECTORY'):
        directory = os.open(ledger_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return path


async def run(root, freeze, jobs, auth, scripts=None, *, settings=None,
              capability_attestation=None, transport_factory=None, replay_dir=None):
    mode = auth.execution_mode
    capability_sha256 = auth.capability_attestation_sha256
    if mode == 'live':
        if type(settings) is not Settings or type(capability_attestation) is not CapabilityAttestation:
            raise ValueError('Live execution requires effective settings and capability evidence.')
        if not freeze['runtime']['worktree_clean']:
            raise ValueError('Live execution requires a clean, committed runtime revision.')
        problems = live_preflight(settings, capability_attestation, auth.phase,
                                  freeze['planned_variant_ids'], fingerprint(freeze['runtime']))
        if problems:
            raise ValueError('Live preflight blocked: ' + ' '.join(problems))
        if capability_attestation.max_generation_cost_bound_usd > auth.stage_bound_usd:
            raise ValueError('Authorized stage bound is below the attested conservative generation cost bound.')
        if fingerprint(capability_attestation.model_dump(mode='json')) != capability_sha256:
            raise ValueError('Capability attestation digest mismatch.')
        expected, expected_jobs = plan(auth.phase, execution_mode=mode, settings=settings,
                                       capability_sha256=capability_sha256)
        if scripts not in (None, {}):
            raise ValueError('Live execution does not accept scripted provider outputs.')
    else:
        if settings is not None or capability_attestation is not None:
            raise ValueError('Scripted execution cannot accept live settings or attestations.')
        expected, expected_jobs = plan(auth.phase)
        if type(scripts) is not dict or list(scripts) != list(jobs) or any(type(v) is not list for v in scripts.values()):
            raise ValueError('Scripts must follow the exact plan.')
    if expected != freeze or expected_jobs != jobs:
        raise ValueError('Runtime or job mismatch.')
    ledger = Ledger(auth, freeze, settings=settings)
    if capability_attestation is not None:
        ledger.attested_cost_bound = capability_attestation.max_generation_cost_bound_usd
        ledger.capacity_attestation = capability_attestation
    folder = external(root)/auth.authorization_id
    _claim_replay_slot(auth, freeze, replay_dir)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(folder/'freeze.json', freeze)
    save(folder/'authorization.json', auth)
    capability_path = None
    if capability_attestation is not None:
        save(folder/'capability-attestation.json', capability_attestation)
        capability_path = digest(folder/'capability-attestation.json')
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
                async with asyncio.timeout(330):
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
                outcome = 'authorization_stopped' if ledger.stopped else 'failed'
                if ledger.incompatible or (script.calls and not script.calls[-1]['transport_completed']):
                    ledger.stopped = True
                if error in ('PROVIDER_CONFIGURATION_ERROR','PROVIDER_RATE_LIMIT','PROVIDER_TIMEOUT',
                             'PROVIDER_FAILURE','PROVIDER_UNAVAILABLE','INTERNAL_ERROR',
                             'REQUEST_TIMEOUT','TimeoutError') or not script.calls:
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
    save(folder/'index.json', dict(plan_sha256=fingerprint(freeze), records=hashes,
        authorization_sha256=digest(folder/'authorization.json'),
        capability_attestation_sha256=capability_path))
    if was_cancelled:
        raise asyncio.CancelledError()
    return folder


def restore(folder):
    folder = external(folder)
    index = read(folder/'index.json')
    frozen = read(folder/'freeze.json')
    auth = Authorization.model_validate_json((folder/'authorization.json').read_bytes())
    Ledger(auth, frozen)
    current, jobs = plan(frozen['phase'], frozen['runtime'],
                         execution_mode=frozen.get('execution_mode', 'scripted'),
                         capability_sha256=frozen.get('capability_attestation_sha256'))
    if current != frozen or frozen['runtime']['profile'] != asdict(FOUR_MODULE_PROFILE):
        raise ValueError('Runtime profile or planned material mismatch.')
    expected_provider = 'openrouter' if auth.execution_mode == 'live' else 'scripted'
    if (digest(folder/'authorization.json') != index['authorization_sha256']
            or fingerprint(frozen) != index['plan_sha256'] or list(index['records']) != list(jobs)
            or frozen['runtime']['effective_configuration']['provider'] != expected_provider
            or index.get('capability_attestation_sha256') != (digest(folder/'capability-attestation.json')
                if auth.execution_mode == 'live' else None)):
        raise ValueError('Freeze mismatch.')
    if auth.execution_mode == 'live':
        attestation = CapabilityAttestation.model_validate_json((folder/'capability-attestation.json').read_bytes())
        if (fingerprint(attestation.model_dump(mode='json')) != auth.capability_attestation_sha256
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
                expected_prompt = 'combined-v1' if row['entry']['strategy']=='combined' else FOUR_MODULE_PROFILE.extraction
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
    return jobs, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate-dataset')
    for cmd in ('preflight','run'):
        p = sub.add_parser(cmd)
        p.add_argument('phase', choices=['smoke','grouped','paired','combined','probes'])
        p.add_argument('--mode', choices=['scripted','live'], default='scripted')
        p.add_argument('--capability-attestation', type=Path)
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
            attestation = None
            capability_sha256 = None
            if args.authorization and args.mode != 'live':
                parser.error('--authorization is available only for live preflight.')
            if args.capability_attestation:
                if args.mode != 'live':
                    parser.error('Capability attestations apply only to live preflight.')
                attestation, capability_sha256 = load_capability_attestation(args.capability_attestation)
            freeze, _ = plan(args.phase, execution_mode=args.mode, settings=settings,
                             capability_sha256=capability_sha256)
            blockers = []
            if args.mode == 'live':
                blockers = live_preflight(settings, attestation, args.phase,
                                          freeze['planned_variant_ids'], fingerprint(freeze['runtime']))
                if not freeze['runtime']['worktree_clean']:
                    blockers.append('Live evaluation requires a clean, committed runtime revision.')
                if not args.authorization:
                    blockers.append('Per-phase live authorization is missing.')
                else:
                    try:
                        auth = Authorization.model_validate_json(external(args.authorization).read_bytes())
                        Ledger(auth, freeze, settings)
                        first_variant = freeze['planned_variant_ids'][0]
                        first_stage_count = len(STAGES[freeze['entries'][first_variant]['strategy']])
                        if (attestation is None or auth.stage_bound_usd < attestation.max_generation_cost_bound_usd
                                or auth.max_generations < first_stage_count
                                or auth.spend_limit_usd < auth.stage_bound_usd):
                            blockers.append('Authorization limits do not cover the attested bound and first invocation plan.')
                    except Exception as exc:
                        blockers.append(f'Live authorization check failed: {getattr(exc, "message", str(exc))}')
            print(json.dumps(dict(freeze=freeze,plan_sha256=fingerprint(freeze),
                                  runtime_sha256=fingerprint(freeze['runtime']),
                                  prerequisites=dict(ready=not blockers, blockers=blockers,
                                      capability_attestation_schema='llm05-openrouter-capabilities-v1')),
                             indent=2))
        else:
            raw = external(args.authorization).read_bytes()
            decode(raw)
            auth = Authorization.model_validate_json(raw)
            if auth.execution_mode != args.mode:
                parser.error('Selected --mode does not match the authorization record.')
            settings = Settings(_env_file=None) if args.mode == 'live' else None
            attestation = None
            capability_sha256 = None
            if args.capability_attestation:
                if args.mode != 'live':
                    parser.error('Capability attestations apply only to live execution.')
                attestation, capability_sha256 = load_capability_attestation(args.capability_attestation)
            freeze, jobs = plan(args.phase, execution_mode=args.mode, settings=settings,
                                capability_sha256=capability_sha256)
            scripts = read(args.scripts) if args.scripts else None
            if args.mode == 'scripted' and scripts is None:
                parser.error('Scripted execution requires a scripts JSON file.')
            print(asyncio.run(run(args.root, freeze, jobs, auth, scripts, settings=settings,
                                  capability_attestation=attestation)))
    else:
        from evaluation.four_module_scoring import templates, report
        jobs, records = restore(args.folder)
        result = (templates(jobs, records) if args.command == 'prepare-review' else
                  report(jobs, records, read(args.reviews)))
        save(args.output, result)


if __name__ == '__main__':
    main()
