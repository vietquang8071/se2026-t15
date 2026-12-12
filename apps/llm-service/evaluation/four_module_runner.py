"""Offline phase runner for V4 and synthetic verifier fixtures."""
import argparse
import asyncio
import json
import os
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt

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


def runtime_identity():
    sources = [SERVICE/'uv.lock', BASE/'four_module_runtime.py', BASE/'four_module_runner.py']
    sources += [p for p in (SERVICE/'app').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    git_sha, clean = _git_provenance(require_clean=False)
    inventory = {str(p.relative_to(SERVICE)):digest(p) for p in sources}
    return dict(schema_version='llm05-runtime-v1', profile=asdict(FOUR_MODULE_PROFILE),
        capabilities=sorted(GROUPED_DEVELOPMENT_MODULES),
        git_sha=git_sha, worktree_clean=clean,
        source_sha256=fingerprint(inventory), dependency_lock_sha256=digest(SERVICE/'uv.lock'),
        runtime_environment=dict(python=platform.python_version(), pydantic=version('pydantic'),
                                 fastapi=version('fastapi')),
        effective_configuration=dict(provider='scripted', model=MODEL, caps=dict(CAPS), temperature=0,
            mode='json_object', request_timeout_seconds=300, provider_timeout_seconds=90,
            concurrency=1, allow_fallbacks=False, require_parameters=True))


def plan(phase, saved_runtime=None):
    variants = load_v4()
    fixtures = probes() if phase=='probes' else {}
    runtime = runtime_identity() if saved_runtime is None else saved_runtime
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
    freeze = dict(phase=phase, runtime=runtime, entries=entries, planned_variant_ids=list(jobs),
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
    scripted_only: Literal[True]


class Ledger:
    def __init__(self, auth, freeze):
        if (auth.authorized_at.utcoffset().total_seconds()!=0 or auth.phase != freeze['phase'] or auth.planned_variant_ids != freeze['planned_variant_ids']
                or auth.plan_sha256 != fingerprint(freeze) or auth.runtime_sha256 != fingerprint(freeze['runtime'])
                or not auth.account_limit_confirmed or auth.authorized_at > datetime.now(timezone.utc)):
            raise ValueError('Authorization mismatch.')
        self.incompatible = False
        self.frozen_hash = fingerprint(freeze)
        self.freeze = freeze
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
        if (self.stopped or self.frozen_hash != fingerprint(self.freeze)
                or fingerprint(runtime_identity()) != a.runtime_sha256
                or a.planned_variant_ids[self.cases-1] != variant or index >= self.count
                or self.start+index != len(costs) or None in costs
                or sum(Decimal(str(c)) for c in costs)+Decimal(str(a.stage_bound_usd)) > Decimal(str(a.spend_limit_usd))):
            self.stopped = True
        return not self.stopped


async def run(root, freeze, jobs, auth, scripts):
    if plan(auth.phase) != (freeze, jobs):
        raise ValueError('Runtime or job mismatch.')
    ledger = Ledger(auth, freeze)
    if list(scripts) != list(jobs) or any(type(v) is not list for v in scripts.values()):
        raise ValueError('Scripts must follow the exact plan.')
    folder = external(root)/auth.authorization_id
    # One local replay namespace even when an operator changes the output path.
    ledger_dir = Path('/tmp') / f'llm05-scripted-{os.getuid()}'
    ledger_dir.mkdir(mode=0o700, exist_ok=True)
    if ledger_dir.is_symlink() or ledger_dir.stat().st_uid != os.getuid() or ledger_dir.stat().st_mode & 0o077:
        raise ValueError('Unsafe local authorization ledger.')
    save(ledger_dir/auth.authorization_id, dict(plan_sha256=auth.plan_sha256))
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(folder/'freeze.json', freeze)
    save(folder/'authorization.json', auth)
    hashes = {}
    for name, (request, candidate, _) in jobs.items():
        entry = freeze['entries'][name]
        stages = STAGES[entry['strategy']]
        script = Script(ledger, name, stages, scripts[name])
        trace, response, outcome, error = {}, None, 'not_attempted', None
        started_at = datetime.now(timezone.utc)
        start = monotonic()
        cancelled = False
        if ledger.reserve(name, len(stages)):
            try:
                async with asyncio.timeout(300):
                    response = await execute(request, script, auth.runtime_sha256, trace, candidate)
                if monotonic() >= script.deadline:
                    response = None
                    raise TimeoutError()
                outcome = 'completed'
            except asyncio.CancelledError:
                outcome, error, cancelled = 'failed', 'cancelled', True
                ledger.stopped = True
            except Exception as exc:
                error = getattr(exc, 'code', type(exc).__name__)
                outcome = 'authorization_stopped' if ledger.stopped else 'failed'
                if ledger.incompatible or (script.calls and not script.calls[-1]['transport_completed']):
                    ledger.stopped = True
                if error in ('PROVIDER_CONFIGURATION_ERROR','INTERNAL_ERROR','REQUEST_TIMEOUT','TimeoutError') or not script.calls:
                    ledger.stopped = True
        metadata = trace.get('executed_stages') or ()
        for i, call in enumerate(script.calls):
            if i < len(metadata):
                stage = metadata[i]
                call.update(stage_completed=stage['outcome']=='succeeded', seconds=stage['elapsed_seconds'],
                            stage_id=stage['stage_id'], failure_category=stage['failure_category'])
            else:
                call.setdefault('stage_completed',False)
                call.setdefault('seconds',monotonic()-script.stage_start)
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
        if cancelled:
            raise asyncio.CancelledError()
    save(folder/'index.json', dict(plan_sha256=fingerprint(freeze), records=hashes,
        authorization_sha256=digest(folder/'authorization.json')))
    return folder


def restore(folder):
    folder = external(folder)
    index = read(folder/'index.json')
    frozen = read(folder/'freeze.json')
    auth = Authorization.model_validate_json((folder/'authorization.json').read_bytes())
    Ledger(auth, frozen)
    current, jobs = plan(frozen['phase'], frozen['runtime'])
    if current != frozen or frozen['runtime']['profile'] != asdict(FOUR_MODULE_PROFILE):
        raise ValueError('Runtime profile or planned material mismatch.')
    if (digest(folder/'authorization.json') != index['authorization_sha256']
            or fingerprint(frozen) != index['plan_sha256'] or list(index['records']) != list(jobs)
            or frozen['runtime']['effective_configuration']['provider'] != 'scripted'):
        raise ValueError('Freeze mismatch.')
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
        if (actual != stages[:len(actual)] or row['outcome'] not in ('not_attempted','failed','completed','authorization_stopped')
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
                if (response.processing.prompt_version != expected_prompt or response.processing.provider!='scripted'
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
        if cmd == 'run':
            p.add_argument('root',type=Path)
            p.add_argument('authorization',type=Path)
            p.add_argument('scripts',type=Path)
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
        freeze, jobs = plan(args.phase)
        if args.command == 'preflight':
            print(json.dumps(dict(freeze=freeze,plan_sha256=fingerprint(freeze),
                                  runtime_sha256=fingerprint(freeze['runtime'])), indent=2))
        else:
            raw = external(args.authorization).read_bytes()
            decode(raw)
            auth = Authorization.model_validate_json(raw)
            print(asyncio.run(run(args.root, freeze, jobs, auth, read(args.scripts))))
    else:
        from evaluation.four_module_scoring import templates, report
        jobs, records = restore(args.folder)
        result = (templates(jobs, records) if args.command == 'prepare-review' else
                  report(jobs, records, read(args.reviews)))
        save(args.output, result)


if __name__ == '__main__':
    main()
