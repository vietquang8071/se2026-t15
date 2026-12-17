"""Offline readiness and explicitly authorized Grouped 1+3 evaluation."""

import argparse
import asyncio
import json
import os
import re
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Literal
from tempfile import NamedTemporaryFile
from time import monotonic

from pydantic import Field, ValidationError

from app.core.config import Settings
from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.prompts.registry import PromptRegistry
from app.providers.errors import ProviderConfigurationError, ProviderTimeoutError, ProviderUnavailableError
from app.providers.models import ProviderResult
from app.providers.openrouter import OpenRouterAdapter, _endpoint_and_key
from app.schemas.draft_candidates import CANDIDATE_VERSION, GROUPS
from app.services.draft_extraction import PROMPT_VERSION, RUNTIME_VERSION, estimated_input_tokens
from app.services.factory import create_draft_extraction_service
from evaluation.four_module_data import ROOT, decode, digest, load_v4
from evaluation.four_module_scoring import report, rubric_sha256, templates, validate_record
from evaluation.provenance import _git_provenance, _runtime_source_sha256, canonical_sha256
from evaluation.reporting import render_markdown, sanitize_report

REPO = Path(__file__).resolve().parents[3]
MODEL = "deepseek/deepseek-v4.1-flash-1017"
REVIEWED_GOLD = "fff843dbf75def1bfc8fe2543f1bfc1572e992c445055fb219e0ed087b376eb5"
_SAFE_DIAGNOSTIC_PART = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_SAFE_DIAGNOSTIC_TYPE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")


class EvaluationSettings(Settings):
    openrouter_model: str = MODEL
    openrouter_group_a_max_output_tokens: int = Field(default=16384, gt=0)
    openrouter_group_b_max_output_tokens: int = Field(default=16384, gt=0)
    llm_service_provider_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    llm_service_request_timeout_seconds: float = Field(default=300, gt=0, allow_inf_nan=False)
    openrouter_reasoning_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None = "low"


class SafetyStop(Exception):
    pass


def _structured_output_diagnostic(group, stage, error):
    validation_errors = []
    if isinstance(error, ValidationError):
        for item in error.errors(include_url=False, include_context=False, include_input=False)[:50]:
            location = item.get("loc", ())
            location = [
                part if type(part) is int and 0 <= part < 1_000_000 else
                part if type(part) is str and _SAFE_DIAGNOSTIC_PART.fullmatch(part) else "field"
                for part in location[:24]
            ] if isinstance(location, (list, tuple)) else []
            error_type = item.get("type")
            validation_errors.append({
                "loc": location,
                "type": error_type if type(error_type) is str and _SAFE_DIAGNOSTIC_TYPE.fullmatch(error_type)
                else "validation_error",
            })
    exception_type = type(error).__name__
    return {
        "group": group if group in ("group_a", "group_b") else None,
        "stage": stage,
        "exception_type": exception_type if _SAFE_DIAGNOSTIC_TYPE.fullmatch(exception_type) else "Exception",
        "validation_errors": validation_errors,
    }


class Script:
    def __init__(self, outputs, stages, capture_failed_output=False):
        self.stages = stages
        self.outputs = iter(outputs)
        self.calls = []
        self.capture_failed_output = capture_failed_output
        self.generated_outputs = {}

    async def generate(self, request):
        started = monotonic()
        output = next(self.outputs, None)
        stage = self.stages[len(self.calls)]
        self.calls.append({
            "stage": stage,
            "seconds": monotonic() - started,
            "stage_completed": output is not None and output.finish_reason == "stop",
            "finish_category": output.finish_reason if output else None,
            "usage": output.usage.model_dump() if output and output.usage else None,
            "actual_cost_usd": output.actual_cost_usd if output else None,
        })
        if output is None:
            raise ProviderTimeoutError
        if self.capture_failed_output:
            self.generated_outputs[stage] = output.content
        return output


def positive_decimal(value):
    try:
        amount = Decimal(str(value))
    except ArithmeticError:
        raise ValueError("Expected a finite positive USD amount.") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Expected a finite positive USD amount.")
    return amount


class LiveBudget:
    def __init__(self, plan, capture_failed_output=False):
        self.plan = plan
        self.capture_failed_output = capture_failed_output
        self.generated_outputs = {}
        self.spent = Decimal(0)
        self.generations = 0
        self.stop = None
        self.calls = []

    def before(self, request):
        bound = Decimal(self.plan["provider_evidence"]["max_generation_cost_usd"])
        if self.generations >= self.plan["max_generations"]:
            raise SafetyStop("GENERATION_LIMIT")
        if self.spent + bound > Decimal(self.plan["spend_limit_usd"]):
            raise SafetyStop("INSUFFICIENT_BUDGET")
        self.generations += 1
        call = {"stage": self.stages[len(self.calls)]}
        self.calls.append(call)
        return call, monotonic()

    def observe(self, context, *, cost=None, model=None, route=None, usage=None, finish=None):
        call, started = context
        call.update(seconds=monotonic() - started, stage_completed=finish == "stop",
                    finish_category=finish, usage=usage, actual_cost_usd=cost,
                    model_id=model, upstream_route=route)
        if cost is not None:
            self.spent += Decimal(str(cost))
        if model is not None and model != self.plan["configuration"]["openrouter_model"]:
            self.stop = "UNEXPECTED_MODEL"
        elif cost is None:
            self.stop = "UNKNOWN_CHARGE"
        elif Decimal(str(cost)) > Decimal(self.plan["provider_evidence"]["max_generation_cost_usd"]):
            self.stop = "COST_BOUND_EXCEEDED"

    def success(self, context, result):
        self.observe(context, cost=result.actual_cost_usd, model=result.model_id,
                     route=result.upstream_route, finish=result.finish_reason,
                     usage=result.usage.model_dump() if result.usage else None)
        if self.capture_failed_output:
            self.generated_outputs[context[0]["stage"]] = result.content
        if self.stop:
            raise SafetyStop(self.stop)

    def failure(self, context, error):
        obs = getattr(error, "observations", None)
        self.observe(context, **({
            "cost": obs.actual_cost_usd, "model": obs.returned_model_id,
            "route": obs.upstream_route, "finish": obs.finish_category,
            "usage": obs.model_dump(include={"input_tokens", "output_tokens", "reasoning_tokens"}),
        } if obs else {}))
        if isinstance(error, (ProviderConfigurationError, ProviderUnavailableError)):
            self.stop = "PROVIDER_CONFIGURATION_ERROR"


def jobs():
    result = {key: (variant.request, variant.gold.model_dump(mode="json"))
              for key, variant in load_v4().items()}
    if canonical_sha256({key: gold for key, (_, gold) in result.items()}) != REVIEWED_GOLD:
        raise ValueError("V4 gold differs from the project lead's reviewed fingerprint.")
    return result


def asset_bindings(selected):
    return {
        key: {"request_sha256": canonical_sha256(request.model_dump(mode="json")),
              "gold_sha256": canonical_sha256(gold)}
        for key, (request, gold) in selected.items()
    }


def preflight(selected, settings, *, mode="scripted", max_cases=21, max_generations=42,
              spend=None, evidence=None):
    if mode not in ("scripted", "live"):
        raise ValueError("Unknown execution mode.")
    if not 0 < len(selected) <= max_cases <= 21 or not 0 < max_generations <= 42:
        raise ValueError("Selection exceeds the case or generation limits.")
    service = create_draft_extraction_service(settings)
    entries = asset_bindings(selected)
    for key, (request, _) in selected.items():
        calls = service.prepare_calls(request)
        entries[key]["generations"] = [
            {"group": "a" if set(mask) <= set(GROUPS[0]) else "b",
             "estimated_input_tokens": estimated_input_tokens(call),
             "max_output_tokens": call.max_output_tokens,
             **({"json_schema_sha256": canonical_sha256(call.json_schema)} if call.json_schema else {})}
            for mask, call in calls
        ]
    planned = sum(len(entry["generations"]) for entry in entries.values())
    if planned > max_generations:
        raise ValueError("Selection exceeds the generation limit.")
    config = settings.model_dump(exclude={"openrouter_api_key", "llm_service_token"})
    config = {k: v for k, v in config.items() if k.startswith("openrouter_") or
              k in ("llm_service_provider_timeout_seconds", "llm_service_request_timeout_seconds")}
    config.update(allow_fallbacks=False, stream=False, retry=False)
    if mode == "live":
        if settings.openrouter_base_url != "https://openrouter.ai/api/v1":
            raise ValueError("Live evaluation requires the OpenRouter endpoint.")
        _endpoint_and_key(settings)
        if (not settings.openrouter_context_capacity_tokens
                or settings.openrouter_structured_output_mode not in ("json_object", "json_schema")
                or not settings.openrouter_require_parameters):
            raise ValueError("Live mode requires the OpenRouter endpoint, JSON object or JSON Schema mode, and verified context.")
        if (not isinstance(evidence, dict)
                or set(evidence) != {"configuration_sha256", "reference", "max_generation_cost_usd"}
                or not isinstance(evidence["reference"], str) or not evidence["reference"].strip()
                or evidence["configuration_sha256"] != canonical_sha256(config)):
            raise ValueError("Provider capability and pricing evidence must match the effective configuration.")
        bound = positive_decimal(evidence["max_generation_cost_usd"])
        spend = positive_decimal(spend)
        if bound > spend:
            raise ValueError("The spending limit cannot cover one generation.")
        evidence = {**evidence, "max_generation_cost_usd": str(bound),
                    "reference": sanitize_report(evidence["reference"])}
    revision, clean = _git_provenance(require_clean=False)
    plan = {
        "schema_version": "llm06-run-v1", "mode": mode, "variants": list(selected),
        "entries": entries, "planned_generations": planned, "max_cases": max_cases,
        "max_generations": max_generations, "spend_limit_usd": str(spend) if mode == "live" else None,
        "provider_evidence": evidence, "configuration": config,
        "strategy": RUNTIME_VERSION, "prompt_version": PROMPT_VERSION,
        "prompt_sha256": canonical_sha256(asdict(PromptRegistry().get(PROMPT_VERSION))),
        "candidate_version": CANDIDATE_VERSION, "git_sha": revision, "worktree_clean": clean,
        "source_sha256": _runtime_source_sha256(),
        "dataset_sha256": digest(ROOT / "dataset-manifest.draft.json"),
        "rubric_sha256": rubric_sha256(), "reviewed_gold_sha256": REVIEWED_GOLD,
        "gold_review": "Project lead review confirmed in approved LLM-06.3.1 D01/D05.",
    }

    return {**plan, "preflight_sha256": canonical_sha256(plan)}


def external(path):
    path = path.expanduser().resolve()
    if path.is_relative_to(REPO):
        raise ValueError("Use an output directory outside the repository.")
    return path


def save(path, value):
    content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    with NamedTemporaryFile(dir=path.parent) as temp:
        temp.write((content + "\n").encode())
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, path)
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


async def execute(selected, scripts=None, *, directory=None, settings=None, plan=None, authorized=False,
                  transport_factory=None, capture_failed_output=False):
    settings = (settings or EvaluationSettings()).model_copy(deep=True)
    if plan is None:
        plan = preflight(selected, settings)
    else:
        frozen = {key: value for key, value in plan.items() if key != "preflight_sha256"}
        if canonical_sha256(frozen) != plan.get("preflight_sha256"):
            raise ValueError("Frozen plan fingerprint does not match.")
        effective = preflight(
            selected, settings, mode=plan["mode"], max_cases=plan["max_cases"],
            max_generations=plan["max_generations"], spend=plan["spend_limit_usd"],
            evidence=plan["provider_evidence"],
        )
        if effective != plan:
            raise ValueError("Effective execution does not match the frozen plan.")
        plan = effective
    scripted = plan["mode"] == "scripted"
    if not scripted and (not authorized or directory is None):
        raise ValueError("Live execution requires authorization and durable storage.")
    if scripted:
        if scripts is None or scripts.keys() != selected.keys():
            raise ValueError("Provide scripted results for every selected variant.")
        scripts = {key: [ProviderResult.model_validate(item) for item in outputs]
                   for key, outputs in scripts.items()}
        for key, outputs in scripts.items():
            if len(outputs) > len(plan["entries"][key]["generations"]):
                raise ValueError("Script contains generations outside the requested groups.")
            plan["entries"][key]["script_sha256"] = canonical_sha256(
                [item.model_dump(mode="json") for item in outputs])
    if sanitize_report(plan) != plan:
        raise ValueError("Frozen plan contains sensitive-looking metadata.")
    budget = LiveBudget(plan, capture_failed_output) if not scripted else None
    plan_hash = canonical_sha256(plan)
    if directory:
        directory = external(directory)
        directory.mkdir(mode=0o700, parents=True)
        (directory / "records").mkdir()
        save(directory / "run-plan.json", plan)
        save(directory / "metadata.json", {"plan_sha256": plan_hash,
             "account_spending_limit_confirmed": not scripted})
    records = {}
    stop = None
    for key, (request, _) in selected.items():
        entry = dict(strategy=plan["strategy"], dataset_sha256=plan["dataset_sha256"],
                     plan_sha256=plan_hash, variant_id=key)
        entry["generation_fingerprint"] = canonical_sha256(entry)
        response = error = None
        calls = []
        diagnostics = []
        generated_outputs = {}
        start = monotonic()
        outcome = "not_attempted" if stop else "failed"
        if stop:
            error = stop
        else:
            stages = ["group_" + call["group"] for call in plan["entries"][key]["generations"]]
            if scripted:
                provider = Script(scripts[key], stages, capture_failed_output)
                calls = provider.calls
                generated_outputs = provider.generated_outputs
            else:
                budget.calls = calls
                budget.stages = stages
                budget.generated_outputs = generated_outputs
                provider = OpenRouterAdapter(
                    settings, transport_factory=transport_factory, before_generate=budget.before,
                    after_generate=budget.success, on_generate_error=budget.failure,
                )

            def record_diagnostic(group, stage, failure):
                diagnostics.append(_structured_output_diagnostic(group, stage, failure))

            service = create_draft_extraction_service(settings, provider=provider,
                                                       provider_name="script" if scripted else "openrouter",
                                                       on_structured_output_error=record_diagnostic)
            try:
                response = (await service.extract(request)).model_dump(mode="json")
                outcome = "completed"
            except ExtractionServiceError as failure:
                error = failure.code
                if error == "PROVIDER_CONFIGURATION_ERROR":
                    stop = error
            except ExtractionRequestTimeoutError:
                error = "REQUEST_TIMEOUT"
            except SafetyStop as failure:
                stop = error = str(failure)
                if not calls:
                    outcome = "not_attempted"
            except asyncio.CancelledError:
                stop = error = "CANCELLED"
            if budget and budget.stop and stop is None:
                stop = budget.stop
        row = records[key] = dict(entry=entry, response=response, error=error, outcome=outcome,
                                  calls=calls, seconds=monotonic() - start if outcome != "not_attempted" else None)
        if diagnostics:
            row["structured_output_diagnostic"] = diagnostics[0]
            if capture_failed_output:
                group = diagnostics[0]["group"]
                failed_outputs = (
                    dict(generated_outputs) if group is None else
                    {group: generated_outputs[group]} if group in generated_outputs else {}
                )
                if failed_outputs:
                    row["failed_outputs"] = failed_outputs
        if stop and outcome != "not_attempted":
            entry["safety_stop"] = stop
        entry["record_sha256"] = canonical_sha256(row)
        if directory:
            save(directory / "records" / f"{key}.json", row)
    return records


def load_records(path, selected):
    records = decode(path.read_bytes())
    if not records or records.keys() - selected.keys():
        raise ValueError("Unknown evaluation variants.")
    for key, row in records.items():
        if row["entry"]["dataset_sha256"] != digest(ROOT / "dataset-manifest.draft.json"):
            raise ValueError("Evaluation dataset provenance does not match.")
        validate_record(selected[key][0], row)
    return records


def load_run(directory, available):
    plan = decode((directory / "run-plan.json").read_bytes())
    metadata = decode((directory / "metadata.json").read_bytes())
    plan_hash = canonical_sha256(plan)
    keys = plan["variants"]
    if (metadata["plan_sha256"] != plan_hash or len(keys) != len(set(keys))
            or not keys or set(keys) - available.keys() or set(keys) != plan["entries"].keys()
            or plan["dataset_sha256"] != digest(ROOT / "dataset-manifest.draft.json")
            or plan["rubric_sha256"] != rubric_sha256() or plan["reviewed_gold_sha256"] != REVIEWED_GOLD):
        raise ValueError("Run plan provenance does not match.")
    selected = {key: available[key] for key in keys}
    records = {}
    if {path.stem for path in (directory / "records").glob("*.json")} - selected.keys():
        raise ValueError("Unexpected execution record.")
    for key, binding in asset_bindings(selected).items():
        if any(plan["entries"][key][field] != value for field, value in binding.items()):
            raise ValueError("Frozen request or gold changed.")
        path = directory / "records" / f"{key}.json"
        if not path.exists():
            continue
        row = decode(path.read_bytes())
        entry = row["entry"]
        record_hash = entry.pop("record_sha256")
        binding = dict(strategy=plan["strategy"], dataset_sha256=plan["dataset_sha256"],
                       plan_sha256=plan_hash, variant_id=key)
        if (record_hash != canonical_sha256(row)
                or any(entry.get(field) != value for field, value in binding.items())
                or entry["generation_fingerprint"] != canonical_sha256(binding)):
            raise ValueError("Execution record provenance does not match.")
        entry["record_sha256"] = record_hash
        validate_record(selected[key][0], row)
        records[key] = row
    return selected, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    actions.add_parser("validate-dataset")
    for name in ("preflight", "run"):
        command = actions.add_parser(name)
        command.add_argument("--mode", choices=("scripted", "live"), default="scripted")
        command.add_argument("--case", action="append", help="Repeat for each variant ID. Default: all.")
        command.add_argument("--max-cases", type=int)
        command.add_argument("--max-generations", type=int)
        command.add_argument("--spend-limit-usd")
        command.add_argument("--provider-evidence", type=Path)
        command.add_argument("--env-file", type=Path)
        if name == "run":
            command.add_argument("directory", type=Path)
            command.add_argument("--script", type=Path)
            command.add_argument(
                "--capture-failed-output", action="store_true",
                help="Capture raw outputs only for INVALID_STRUCTURED_OUTPUT records.",
            )
            command.add_argument("--authorize-live", action="store_true")
            command.add_argument("--confirm-account-spending-limit", action="store_true")
    actions.add_parser("prepare-review").add_argument("directory", type=Path)
    score = actions.add_parser("score")
    score.add_argument("directory", type=Path)
    score.add_argument("--review", type=Path)
    score.add_argument("--output", type=Path, help="New report directory for rescoring.")
    args = parser.parse_args()
    selected = jobs()
    if args.command == "validate-dataset":
        print(f"Validated 20 V4 meetings, {len(selected)} variants and 42 planned generations.")
    elif args.command in ("preflight", "run"):
        keys = args.case or list(selected)
        if len(keys) != len(set(keys)) or set(keys) - selected.keys():
            parser.error("Unknown or duplicate variant selection.")
        selected = {key: selected[key] for key in keys}
        live = args.mode == "live"
        if live and (args.max_cases is None or args.max_generations is None):
            parser.error("Live mode requires explicit case and generation limits.")
        if args.command == "run":
            if live and (not args.authorize_live or not args.confirm_account_spending_limit or args.script):
                parser.error("Live mode requires explicit authorization and account spending limit confirmation.")
            if not live and not args.script:
                parser.error("Scripted mode requires --script.")
        settings = EvaluationSettings(_env_file=args.env_file)
        plan = preflight(selected, settings, mode=args.mode,
                         max_cases=len(keys) if args.max_cases is None else args.max_cases,
                         max_generations=2 * len(keys) if args.max_generations is None else args.max_generations,
                         spend=args.spend_limit_usd,
                         evidence=decode(args.provider_evidence.read_bytes()) if args.provider_evidence else None)
        if args.command == "preflight":
            print(json.dumps(sanitize_report({**plan, "configuration_sha256":
                                              canonical_sha256(plan["configuration"])}), indent=2))
        else:
            scripts = decode(args.script.read_bytes()) if args.script else None
            records = asyncio.run(execute(selected, scripts, directory=args.directory, settings=settings,
                                          plan=plan, authorized=live,
                                          capture_failed_output=args.capture_failed_output))
            print(json.dumps({key: row["outcome"] for key, row in records.items()}))
            if any(row["entry"].get("safety_stop") or row["outcome"] == "not_attempted"
                   for row in records.values()):
                raise SystemExit(1)
    else:
        directory = external(args.directory)
        selected, records = load_run(directory, selected)
        if args.command == "prepare-review":
            save(directory / "review.json", templates(selected, records))
        else:
            review_path = args.review or directory / "review.json"
            reviews = decode(review_path.read_bytes()) if review_path.exists() else {}
            output = external(args.output) if args.output else directory
            result = sanitize_report(report(selected, records, reviews))
            if args.output:
                output.mkdir(mode=0o700, parents=True)
            if any((output / name).exists() for name in ("report.json", "report.md")):
                raise FileExistsError("Report already exists. Use --output to rescore.")
            save(output / "report.json", result)
            save(output / "report.md", render_markdown(result))


if __name__ == "__main__":
    main()
