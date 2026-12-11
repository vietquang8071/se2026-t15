"""Version-specific loader for ``llm05-pilot-v1`` evaluation data."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.schemas.candidates import FourModuleCandidate
from app.schemas.request import ExtractionRequest
from evaluation.llm05_schemas import (
    CaseRecord,
    GoldDocument,
    PilotManifest,
    ProbeRecord,
    RequestVariantRecord,
    RubricDocument,
)
from evaluation.llm05_validation import (
    _validate_gold,
    resolve_dataset_path,
    validate_coverage_observations,
    validate_frozen_coverage,
    validate_manifest_references,
    validate_probe,
)
from evaluation.provenance import canonical_sha256
from evaluation.validation import (
    ValidationIssue,
    validate_audio_request_consistency,
    validate_audio_transcript,
)


class DuplicateJsonKey(ValueError):
    """Raised when a versioned dataset JSON object repeats a key."""


ModelT = TypeVar("ModelT", bound=BaseModel)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJsonKey(f"Duplicate JSON object key {key!r}.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant {value}.")


@dataclass(frozen=True)
class LLM05Variant:
    record: RequestVariantRecord
    case: CaseRecord
    transcript: dict[str, Any]
    request: ExtractionRequest
    gold: GoldDocument


@dataclass(frozen=True)
class LLM05Probe:
    record: ProbeRecord
    request: ExtractionRequest
    candidate_snapshot: FourModuleCandidate


@dataclass(frozen=True)
class LLM05DatasetLoadResult:
    root: Path
    manifest: PilotManifest | None
    rubric: RubricDocument | None
    variants: tuple[LLM05Variant, ...]
    probes: tuple[LLM05Probe, ...]
    issues: tuple[ValidationIssue, ...]

    @property
    def valid(self) -> bool:
        return (
            self.manifest is not None
            and self.rubric is not None
            and not self.issues
            and len(self.variants) == len(self.manifest.request_variants)
            and len(self.probes) == len(self.manifest.probes)
        )

    def variant(self, variant_id: str) -> LLM05Variant | None:
        return next((item for item in self.variants if item.record.variant_id == variant_id), None)


def _issue(issues: list[ValidationIssue], case_id: str, code: str, message: str, path: str | None = None) -> None:
    issues.append(ValidationIssue(case_id, code, message, path))


def _read_json_path(
    root: Path,
    reference: str,
    *,
    case_id: str,
    label: str,
    issues: list[ValidationIssue],
) -> Any | None:
    try:
        path = resolve_dataset_path(root, reference)
    except (OSError, ValueError) as error:
        _issue(issues, case_id, f"{label}_invalid", str(error), reference)
        return None
    try:
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except FileNotFoundError:
        _issue(issues, case_id, "missing_file", f"Required {label} file is missing.", reference)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, DuplicateJsonKey, ValueError) as error:
        _issue(issues, case_id, f"{label}_invalid", f"Could not read {label}: {error}", reference)
    return None


def _validate_model(
    model: type[ModelT], value: Any, *, case_id: str, label: str, issues: list[ValidationIssue]
) -> ModelT | None:
    try:
        return model.model_validate(value)
    except ValidationError as error:
        for item in error.errors():
            path = ".".join(str(part) for part in item["loc"])
            _issue(issues, case_id, f"{label}_invalid", item["msg"], path)
    return None


def _asset_hashes(root: Path, manifest: PilotManifest, issues: list[ValidationIssue]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for item in manifest.files:
        try:
            path = resolve_dataset_path(root, item.path)
        except (OSError, ValueError) as error:
            _issue(issues, "dataset", "file_reference_invalid", str(error), f"files.{item.path}")
            continue
        try:
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            _issue(issues, "dataset", "file_missing", f"Could not read listed asset: {error}", item.path)
            continue
        hashes[item.path] = actual
        if actual != item.sha256:
            _issue(issues, "dataset", "digest_mismatch", f"Listed asset SHA-256 does not match file bytes.", item.path)
    return hashes


def _check_reference_digest(
    reference: str,
    expected: str,
    file_hashes: dict[str, str],
    *,
    case_id: str,
    path: str,
    issues: list[ValidationIssue],
) -> bool:
    actual = file_hashes.get(reference)
    if actual is None:
        _issue(issues, case_id, "file_reference_invalid", "Referenced file is not declared in manifest.files or is unavailable.", path)
        return False
    if actual != expected:
        _issue(issues, case_id, "digest_mismatch", "Referenced file SHA-256 does not match manifest.files.", path)
        return False
    return True


def load_llm05_dataset(root: str | Path) -> LLM05DatasetLoadResult:
    dataset_root = Path(root).resolve()
    issues: list[ValidationIssue] = []
    raw_manifest = _read_json_path(
        dataset_root,
        "dataset-manifest.json",
        case_id="dataset",
        label="manifest",
        issues=issues,
    )
    manifest = _validate_model(PilotManifest, raw_manifest, case_id="dataset", label="manifest", issues=issues) if raw_manifest is not None else None
    if manifest is None:
        return LLM05DatasetLoadResult(dataset_root, None, None, (), (), tuple(issues))

    issues.extend(validate_manifest_references(manifest))
    file_hashes = _asset_hashes(dataset_root, manifest, issues)
    all_refs: list[tuple[str, str, str, str]] = []
    for case in manifest.cases:
        all_refs.extend(((case.transcript_ref, case.transcript_sha256, case.case_id, "transcript_ref"), (case.gold_ref, case.gold_sha256, case.case_id, "gold_ref")))
    for variant in manifest.request_variants:
        all_refs.extend(((variant.request_ref, variant.request_sha256, variant.case_id, "request_ref"), (variant.gold_ref, variant.gold_sha256, variant.case_id, "gold_ref")))
    for probe in manifest.probes:
        all_refs.extend(((probe.request_ref, probe.request_sha256, probe.probe_id, "request_ref"), (probe.candidate_snapshot_ref, probe.candidate_snapshot_sha256, probe.probe_id, "candidate_snapshot_ref")))
    for reference, digest, case_id, path in all_refs:
        try:
            resolve_dataset_path(dataset_root, reference)
        except (OSError, ValueError) as error:
            _issue(issues, case_id, "file_reference_invalid", str(error), path)
            continue
        _check_reference_digest(reference, digest, file_hashes, case_id=case_id, path=path, issues=issues)

    rubric_ref = "rubric.json"
    rubric_hash = file_hashes.get(rubric_ref)
    rubric_raw = _read_json_path(dataset_root, rubric_ref, case_id="dataset", label="rubric", issues=issues)
    rubric = _validate_model(RubricDocument, rubric_raw, case_id="dataset", label="rubric", issues=issues) if rubric_raw is not None else None
    if rubric_hash is None:
        _issue(issues, "dataset", "rubric_missing", "rubric.json must be listed in manifest.files.", rubric_ref)
    if rubric is not None and rubric.schema_version != manifest.rubric_version:
        _issue(issues, "dataset", "rubric_invalid", "Rubric schema version does not match manifest.rubric_version.", "schema_version")

    case_by_id = {case.case_id: case for case in manifest.cases}
    transcript_cache: dict[str, tuple[dict[str, Any] | None, Any]] = {}
    for case in manifest.cases:
        raw_audio = _read_json_path(dataset_root, case.transcript_ref, case_id=case.case_id, label="transcript", issues=issues)
        audio_issues = validate_audio_transcript(raw_audio, case_id=case.case_id) if raw_audio is not None else []
        issues.extend(audio_issues)
        transcript_cache[case.case_id] = (raw_audio if isinstance(raw_audio, dict) else None, audio_issues)

    variants: list[LLM05Variant] = []
    loaded_gold: dict[tuple[str, str], GoldDocument] = {}
    request_by_variant: dict[str, ExtractionRequest] = {}
    gold_by_variant: dict[str, GoldDocument] = {}
    for record in manifest.request_variants:
        case = case_by_id.get(record.case_id)
        if case is None:
            continue
        raw_request = _read_json_path(dataset_root, record.request_ref, case_id=record.case_id, label="request_invalid", issues=issues)
        request = _validate_model(ExtractionRequest, raw_request, case_id=record.case_id, label="request", issues=issues) if raw_request is not None else None
        if request is not None:
            request_by_variant[record.variant_id] = request
        raw_gold = _read_json_path(dataset_root, record.gold_ref, case_id=record.case_id, label="gold", issues=issues)
        gold = _validate_model(GoldDocument, raw_gold, case_id=record.case_id, label="gold", issues=issues) if raw_gold is not None else None
        if gold is not None:
            loaded_gold[(record.variant_id, record.gold_ref)] = gold
            gold_by_variant[record.variant_id] = gold
        audio, audio_issues = transcript_cache.get(case.case_id, (None, []))
        if request is not None and isinstance(audio, dict) and not audio_issues:
            issues.extend(validate_audio_request_consistency(audio, request, case_id=case.case_id))
        if request is not None and gold is not None and rubric is not None:
            issues.extend(_validate_gold(gold, request, record, case, rubric, manifest, case_id=case.case_id))
            if request.extraction.requested_modules != record.requested_modules:
                _issue(issues, case.case_id, "module_mask_invalid", "Request modules do not match manifest mask.", "extraction.requested_modules")
        if request is not None and gold is not None and isinstance(audio, dict):
            variants.append(LLM05Variant(record, case, audio, request, gold))

    probes: list[LLM05Probe] = []
    for record in manifest.probes:
        raw_request = _read_json_path(dataset_root, record.request_ref, case_id=record.probe_id, label="probe_request", issues=issues)
        request = _validate_model(ExtractionRequest, raw_request, case_id=record.probe_id, label="probe_request", issues=issues) if raw_request is not None else None
        raw_candidate = _read_json_path(dataset_root, record.candidate_snapshot_ref, case_id=record.probe_id, label="candidate_snapshot", issues=issues)
        candidate = _validate_model(FourModuleCandidate, raw_candidate, case_id=record.probe_id, label="candidate_snapshot", issues=issues) if raw_candidate is not None else None
        if request is not None and candidate is not None:
            issues.extend(validate_probe(record, request, candidate, probe_id=record.probe_id))
            probes.append(LLM05Probe(record, request, candidate))

    if rubric is not None:
        variant_ids = {item.variant_id for item in manifest.request_variants}
        for permission in rubric.not_applicable_permissions:
            if permission.variant_id not in variant_ids:
                _issue(issues, "dataset", "rubric_reference_invalid", "N/A permission references an unknown variant.", "not_applicable_permissions")
                continue
            variant = next(item for item in manifest.request_variants if item.variant_id == permission.variant_id)
            gold = loaded_gold.get((variant.variant_id, variant.gold_ref))
            if gold is None:
                continue
            items = getattr(gold.modules, permission.module) or []
            artifact = next((item for item in items if item.gold_id == permission.gold_id), None)
            expectation = getattr(artifact.fields, permission.field, None) if artifact is not None else None
            if expectation is None or expectation.kind != "not_applicable":
                _issue(issues, variant.case_id, "rubric_reference_invalid", "N/A permission must reference a matching not_applicable gold field.", "not_applicable_permissions")

    issues.extend(validate_coverage_observations(manifest, gold_by_variant))

    if manifest.freeze_record is not None:
        if not manifest.coverage_review.checks or any(item.status != "passed" for item in manifest.coverage_review.checks):
            _issue(issues, "dataset", "freeze_invalid", "Frozen manifest requires every declared coverage check to pass.", "coverage_review.checks")
        payload = manifest.model_dump(mode="json", exclude={"freeze_record"})
        actual_payload_hash = canonical_sha256(payload)
        if actual_payload_hash != manifest.freeze_record.manifest_payload_sha256:
            _issue(issues, "dataset", "freeze_invalid", "manifest_payload_sha256 does not match the canonical manifest payload.", "freeze_record.manifest_payload_sha256")
        if rubric is not None:
            issues.extend(validate_frozen_coverage(manifest, request_by_variant, gold_by_variant, rubric))

    return LLM05DatasetLoadResult(dataset_root, manifest, rubric, tuple(variants), tuple(probes), tuple(issues))
