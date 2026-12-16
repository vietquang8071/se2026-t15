"""Offline Grouped 1+3 evaluation with scripted provider results and human review."""

import argparse
import asyncio
import json
from pathlib import Path
from time import monotonic

from app.core.config import Settings
from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.providers.errors import ProviderTimeoutError
from app.providers.models import ProviderResult
from app.schemas.draft_candidates import CANDIDATE_VERSION, GROUPS
from app.schemas.response import ExtractionResponse, validate_response_for_request
from app.services.draft_extraction import PROMPT_VERSION, RUNTIME_VERSION
from app.services.factory import create_draft_extraction_service
from evaluation.four_module_data import ROOT, decode, digest, load_v4
from evaluation.four_module_scoring import report, templates
from evaluation.provenance import _git_provenance, _runtime_source_sha256, canonical_sha256


class Script:
    def __init__(self, outputs, modules):
        self.outputs = iter(outputs)
        self.calls = []
        self.stages = [
            f"group_{label}" for label, group in zip("ab", GROUPS, strict=True)
            if set(group).intersection(modules)
        ]

    async def generate(self, request):
        start = monotonic()
        output = next(self.outputs, None)
        call = {
            "stage": self.stages[len(self.calls)],
            "seconds": monotonic() - start,
            "stage_completed": output is not None and output.finish_reason == "stop",
            "finish_category": output.finish_reason if output else None,
            "usage": output.usage.model_dump() if output and output.usage else None,
            "actual_cost_usd": output.actual_cost_usd if output else None,
        }
        self.calls.append(call)
        if output is None:
            raise ProviderTimeoutError
        return output


def jobs():
    return {key: (variant.request, variant.gold.model_dump(mode="json"))
            for key, variant in load_v4().items()}


async def execute(selected, scripts):
    revision, clean = _git_provenance(require_clean=False)
    settings = Settings()
    runtime = {
        "strategy": RUNTIME_VERSION, "prompt_version": PROMPT_VERSION,
        "candidate_version": CANDIDATE_VERSION,
        "git_sha": revision, "worktree_clean": clean,
        "source_sha256": _runtime_source_sha256(),
        "dataset_sha256": digest(ROOT / "dataset-manifest.draft.json"),
        "mode": "scripted",
        "budgets": [settings.openrouter_group_a_max_output_tokens, settings.openrouter_group_b_max_output_tokens],
        "provider_timeout_seconds": settings.llm_service_provider_timeout_seconds,
        "request_timeout_seconds": settings.llm_service_request_timeout_seconds,
    }
    records = {}
    for key, outputs in scripts.items():
        request, _ = selected[key]
        outputs = [ProviderResult.model_validate(output) for output in outputs]
        script = Script(outputs, request.extraction.requested_modules)
        if len(outputs) > len(script.stages):
            raise ValueError("Script contains generations outside the requested groups.")
        service = create_draft_extraction_service(settings, provider=script, provider_name="script")
        start = monotonic()
        response = error = None
        try:
            response = (await service.extract(request)).model_dump(mode="json")
        except ExtractionServiceError as failure:
            error = failure.code
        except ExtractionRequestTimeoutError:
            error = "REQUEST_TIMEOUT"
        records[key] = {
            "entry": {**runtime, "generation_fingerprint": canonical_sha256({
                "runtime": runtime, "request": request.model_dump(mode="json"),
                "script": [output.model_dump(mode="json") for output in outputs],
            })},
            "response": response,
            "error": error,
            "outcome": "completed" if response else "failed",
            "calls": script.calls,
            "seconds": monotonic() - start,
        }
    return records


def load_records(path, selected):
    records = decode(path.read_bytes())
    if not records or records.keys() - selected.keys():
        raise ValueError("Unknown evaluation variants.")
    for key, row in records.items():
        if row["entry"]["dataset_sha256"] != digest(ROOT / "dataset-manifest.draft.json"):
            raise ValueError("Evaluation dataset provenance does not match.")
        if row["response"] is not None:
            validate_response_for_request(
                selected[key][0], ExtractionResponse.model_validate(row["response"]),
            )
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    actions.add_parser("validate-dataset")
    for name in ("run", "prepare-review", "score"):
        command = actions.add_parser(name)
        command.add_argument("input", type=Path)
        if name == "score":
            command.add_argument("review", type=Path)
        command.add_argument("output", type=Path)
    args = parser.parse_args()
    selected = jobs()
    if args.command == "validate-dataset":
        print(f"Validated {len(selected)} V4 request variants.")
        return
    if args.command == "run":
        scripts = decode(args.input.read_bytes())
        if not scripts or scripts.keys() - selected.keys():
            raise ValueError("Unknown evaluation variants.")
        output = asyncio.run(execute(selected, scripts))
    else:
        records = load_records(args.input, selected)
        selected = {key: selected[key] for key in records}
        if args.command == "prepare-review":
            output = templates(selected, records)
        else:
            output = report(selected, records, decode(args.review.read_bytes()))
    with args.output.open("x", encoding="utf-8") as destination:
        json.dump(output, destination, ensure_ascii=False, indent=2, allow_nan=False)
        destination.write("\n")


if __name__ == "__main__":
    main()
