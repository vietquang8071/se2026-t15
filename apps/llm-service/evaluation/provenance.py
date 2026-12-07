"""Small, secret-free identities for reproducible offline and live evaluation."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

from app.core.config import Settings
from app.services.pipeline_profile import PipelineProfile, TEMPORAL_PROFILE

PACKAGE_DIR = Path(__file__).resolve().parent.parent
GENERATION_FINGERPRINT_VERSION = "llm-04.5a-generation-v1"
EVALUATION_FINGERPRINT_VERSION = "llm-04.5a-evaluation-v2"
# Preserve the live-run approval configuration used by historical provenance.
SCORER_VERSION = "llm-04-temporal-scorer-v2"
RUNTIME_IDENTITY_PATH = "/_internal/evaluation/runtime-identity"
_EXPECTED_SERVICE = object()


class ProvenanceError(ValueError):
    """Required evaluation provenance is missing or inconsistent."""


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def dataset_content_sha256(dataset_root: str | Path) -> str:
    root = Path(dataset_root).resolve()
    digest = hashlib.sha256()
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if not files or not (root / "dataset-manifest.json").is_file():
        raise ProvenanceError("Dataset content provenance is unavailable.")
    for path in files:
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(relative + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _runtime_source_sha256() -> str:
    paths = [
        *PACKAGE_DIR.joinpath("app").rglob("*.py"),
        *PACKAGE_DIR.joinpath("app", "prompts").rglob("*.md"),
        PACKAGE_DIR / "pyproject.toml",
        PACKAGE_DIR / "uv.lock",
    ]
    digest = hashlib.sha256()
    for path in sorted(set(paths)):
        if path.is_file():
            digest.update(path.relative_to(PACKAGE_DIR).as_posix().encode("utf-8") + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def _git_provenance(*, require_clean: bool) -> tuple[str, bool]:
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PACKAGE_DIR,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PACKAGE_DIR,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip() != ""
    except (OSError, subprocess.CalledProcessError) as error:
        raise ProvenanceError("Git runtime provenance is unavailable.") from error
    if len(revision) != 40 or any(char not in "0123456789abcdef" for char in revision):
        raise ProvenanceError("Git runtime revision is invalid.")
    if require_clean and dirty:
        raise ProvenanceError("Evaluation runtime must start from a clean Git revision.")
    return revision, not dirty


def runtime_configuration(settings: Settings) -> dict[str, Any]:
    return {
        "provider": "openrouter",
        "provider_base_url": settings.openrouter_base_url,
        "model_id": settings.openrouter_model,
        "structured_output_mode": settings.openrouter_structured_output_mode,
        "max_output_tokens": settings.openrouter_max_output_tokens,
        "temperature": settings.openrouter_temperature,
        "require_parameters": settings.openrouter_require_parameters,
        "provider_timeout_seconds": settings.llm_service_provider_timeout_seconds,
        "request_timeout_seconds": settings.llm_service_request_timeout_seconds,
        "service_port": settings.llm_service_port,
        "service_token_configured": settings.llm_service_token is not None,
        "provider_key_configured": settings.openrouter_api_key is not None,
    }


def profile_document(profile: PipelineProfile) -> dict[str, str]:
    return {
        "extraction": profile.extraction,
        "candidate": profile.candidate,
        "evidence": profile.evidence,
        "verdict": profile.verdict,
        "temporal_policy": profile.temporal_policy,
    }


def build_runtime_identity(
    settings: Settings,
    *,
    service: Any = _EXPECTED_SERVICE,
    require_clean: bool = False,
) -> dict[str, Any]:
    profile = TEMPORAL_PROFILE if service is _EXPECTED_SERVICE else getattr(service, "_profile", None)
    if not isinstance(profile, PipelineProfile):
        raise ProvenanceError("Actual runtime pipeline profile is unavailable.")
    expected_profile = profile_document(TEMPORAL_PROFILE)
    actual_profile = profile_document(profile)
    if actual_profile != expected_profile:
        raise ProvenanceError("Evaluation runtime does not serve the required temporal profile.")
    revision, clean = _git_provenance(require_clean=require_clean)
    return {
        "schema_version": "llm-04.5a-runtime-v1",
        "git_sha": revision,
        "worktree_clean": clean,
        "source_sha256": _runtime_source_sha256(),
        "profile": actual_profile,
        "runtime_configuration": runtime_configuration(settings),
    }


def validate_runtime_identity(actual: Any, expected: Mapping[str, Any]) -> None:
    if not isinstance(actual, dict) or actual != dict(expected):
        raise ProvenanceError("Actual runtime identity is missing or does not match the expected runtime identity.")
    if (
        actual.get("schema_version") != "llm-04.5a-runtime-v1"
        or not isinstance(actual.get("git_sha"), str)
        or len(actual["git_sha"]) != 40
        or not isinstance(actual.get("source_sha256"), str)
        or len(actual["source_sha256"]) != 64
        or not isinstance(actual.get("profile"), dict)
        or not isinstance(actual.get("runtime_configuration"), dict)
    ):
        raise ProvenanceError("Actual runtime identity is incomplete.")


def generation_fingerprint(material: Mapping[str, Any]) -> str:
    return canonical_sha256({
        "fingerprint_schema_version": GENERATION_FINGERPRINT_VERSION,
        **dict(material),
    })


def evaluation_fingerprint(
    *,
    selected_responses: Mapping[str, str | None],
    scorer_version: str,
    expectation_sha256: str,
    rubric_identity: str,
    review_sha256: str | None,
) -> str:
    return canonical_sha256({
        "fingerprint_schema_version": EVALUATION_FINGERPRINT_VERSION,
        "selected_responses": {
            case_id: {"status": "present" if digest is not None else "missing", "sha256": digest}
            for case_id, digest in sorted(selected_responses.items())
        },
        "scorer_version": scorer_version,
        "expectation_sha256": expectation_sha256,
        "rubric_identity": rubric_identity,
        "review_sha256": review_sha256,
    })
