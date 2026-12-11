"""Cross-record validation for the LLM-05 pilot manifest and gold records."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from app.schemas.candidates import FourModuleCandidate
from app.schemas.request import ExtractionRequest
from evaluation.validation import (
    ValidationIssue,
    validate_audio_request_consistency,
    validate_audio_transcript,
)
from evaluation.llm05_schemas import (
    AggregateCoverageScope,
    CaseRecord,
    CoverageCheck,
    FieldCoverageScope,
    FieldIdentity,
    GoldDocument,
    HoldoutFreshnessLedger,
    PilotManifest,
    ProbeRecord,
    RequestVariantRecord,
    RubricDocument,
)
from evaluation.provenance import canonical_sha256


@dataclass(frozen=True)
class HoldoutFreshnessValidation:
    eligible_case_ids: frozenset[str]
    issues: tuple[ValidationIssue, ...]

    @property
    def valid(self) -> bool:
        return not self.issues


def validate_holdout_freshness(
    manifest: PilotManifest,
    ledger: HoldoutFreshnessLedger,
    *,
    after_inference: bool,
) -> HoldoutFreshnessValidation:
    """Validate a restricted, digest-bound CR-19 custody/exposure ledger.

    Only cases explicitly reviewed as unseen can qualify. The external inference
    ledger is still required to show the first authorized final-run observation
    when ``after_inference`` is true.
    """
    issues: list[ValidationIssue] = []
    eligible: set[str] = set()
    if manifest.freeze_record is None:
        _add(issues, "dataset", "freshness_invalid", "freeze_record", "Freshness evidence must bind a frozen manifest.")
        return HoldoutFreshnessValidation(frozenset(), tuple(issues))

    revision = manifest.freeze_record.manifest_payload_sha256
    current_payload_digest = canonical_sha256(manifest.model_dump(mode="json", exclude={"freeze_record"}))
    if current_payload_digest != revision:
        _add(issues, "dataset", "freshness_invalid", "freeze_record.manifest_payload_sha256", "The current canonical manifest payload no longer matches its frozen digest.")
        return HoldoutFreshnessValidation(frozenset(), tuple(issues))
    if ledger.dataset_revision != revision:
        _add(issues, "dataset", "freshness_invalid", "dataset_revision", "Freshness ledger is bound to a different frozen manifest revision.")

    expected_ids = {case.case_id for case in manifest.cases if case.split == "fresh_holdout"}
    record_by_id = {record.case_id: record for record in ledger.records}
    if set(record_by_id) != expected_ids:
        _add(issues, "dataset", "freshness_invalid", "records", "Freshness ledger must contain exactly the manifest's fresh_holdout cases.")

    freeze_time = datetime.fromisoformat(
        manifest.freeze_record.approved_at[:-1] + "+00:00"
        if manifest.freeze_record.approved_at.endswith("Z")
        else manifest.freeze_record.approved_at
    )
    for case_id, record in record_by_id.items():
        case_issue_start = len(issues)
        if record.dataset_revision != revision:
            _add(issues, case_id, "freshness_invalid", "dataset_revision", "Case freshness record is bound to a different frozen manifest revision.")
        if record.first_inference_at is not None:
            inference_time = datetime.fromisoformat(
                record.first_inference_at[:-1] + "+00:00"
                if record.first_inference_at.endswith("Z")
                else record.first_inference_at
            )
            if inference_time < freeze_time:
                _add(issues, case_id, "freshness_invalid", "first_inference_at", "Fresh holdout inference cannot precede the frozen dataset revision.")
        if after_inference and record.freshness_status == "unseen" and record.first_inference_at is None:
            _add(issues, case_id, "freshness_invalid", "first_inference_at", "Final freshness validation requires the first authorized inference timestamp.")
        if record.freshness_status == "unseen" and len(issues) == case_issue_start:
            eligible.add(case_id)

    if issues:
        eligible.clear()
    return HoldoutFreshnessValidation(frozenset(eligible), tuple(issues))


def _evaluation_input(request: ExtractionRequest) -> dict[str, Any]:
    return {
        "contract_version": request.contract_version,
        "meeting": request.meeting.model_dump(mode="json"),
        "transcript": request.transcript.model_dump(mode="json"),
        "output_language": request.extraction.output_language,
        "requested_modules": sorted(request.extraction.requested_modules),
    }


def _semantic_gold(gold: GoldDocument) -> dict[str, Any]:
    return gold.model_dump(
        mode="json",
        include={
            "schema_version",
            "case_id",
            "transcript_sha256",
            "modules",
            "forbidden_artifacts",
            "expected_relationships",
        },
    )


def validate_combined_pairs(
    manifest: PilotManifest,
    request_by_variant: dict[str, ExtractionRequest],
    gold_by_variant: dict[str, GoldDocument],
    *,
    expected_pairs: int,
) -> list[ValidationIssue]:
    """Validate one-to-one development pairs with identical inputs and gold."""
    issues: list[ValidationIssue] = []
    development_ids = {case.case_id for case in manifest.cases if case.split == "development"}
    grouped_by_case: dict[str, list[RequestVariantRecord]] = {}
    combined_by_case: dict[str, list[RequestVariantRecord]] = {}
    for variant in manifest.request_variants:
        if variant.case_id not in development_ids:
            continue
        if variant.acceptance_scope == "primary_all_four":
            grouped_by_case.setdefault(variant.case_id, []).append(variant)
        elif variant.acceptance_scope == "combined_comparison":
            combined_by_case.setdefault(variant.case_id, []).append(variant)

    if (
        len(combined_by_case) != expected_pairs
        or set(combined_by_case) != set(grouped_by_case)
        or any(len(variants) != 1 for variants in (*grouped_by_case.values(), *combined_by_case.values()))
    ):
        _add(issues, "dataset", "variant_pairing_invalid", "request_variants", "Each planned development case must have exactly one Grouped primary and one Combined comparison variant.")

    for case_id in sorted(set(grouped_by_case) | set(combined_by_case)):
        grouped = grouped_by_case.get(case_id, [])
        combined = combined_by_case.get(case_id, [])
        if len(grouped) != 1 or len(combined) != 1:
            continue
        grouped_record, combined_record = grouped[0], combined[0]
        grouped_request = request_by_variant.get(grouped_record.variant_id)
        combined_request = request_by_variant.get(combined_record.variant_id)
        if grouped_request is None or combined_request is None:
            _add(issues, case_id, "variant_pairing_invalid", "request_variants", "Both variants in each Grouped/Combined pair must have valid requests.")
        elif _evaluation_input(grouped_request) != _evaluation_input(combined_request):
            _add(issues, case_id, "variant_input_mismatch", "request_variants", "Grouped and Combined requests must use equivalent meeting, transcript, language and module inputs.")

        grouped_gold = gold_by_variant.get(grouped_record.variant_id)
        combined_gold = gold_by_variant.get(combined_record.variant_id)
        if grouped_gold is None or combined_gold is None:
            _add(issues, case_id, "variant_pairing_invalid", "request_variants", "Both variants in each Grouped/Combined pair must have valid gold.")
        elif _semantic_gold(grouped_gold) != _semantic_gold(combined_gold):
            _add(issues, case_id, "variant_gold_mismatch", "request_variants", "Grouped and Combined variants must have identical semantic gold.")
    return issues


def resolve_dataset_path(root: Path, reference: str) -> Path:
    """Resolve an in-dataset path or the approved immutable historical sibling."""
    relative = PurePosixPath(reference)
    if (
        relative.is_absolute()
        or relative.as_posix() != reference
        or "." in relative.parts
        or "\\" in reference
        or "\x00" in reference
    ):
        raise ValueError("Asset path must be a canonical relative POSIX path.")
    resolved_root = root.resolve()
    resolved = (resolved_root / Path(*relative.parts)).resolve()
    if ".." not in relative.parts:
        if not resolved.is_relative_to(resolved_root):
            raise ValueError("Asset path resolves outside the dataset directory.")
        return resolved

    historical_prefix = ("..", "llm-03.7-evaluation")
    if relative.parts[:2] != historical_prefix or relative.parts.count("..") != 1:
        raise ValueError("Parent paths are allowed only for immutable llm-03.7-evaluation assets.")
    shared_root = (resolved_root.parent / "llm-03.7-evaluation").resolve()
    if not shared_root.is_relative_to(resolved_root.parent.resolve()) or not resolved.is_relative_to(shared_root):
        raise ValueError("Historical asset path resolves outside its immutable dataset directory.")
    return resolved


def _add(issues: list[ValidationIssue], case_id: str, code: str, path: str, message: str) -> None:
    issues.append(ValidationIssue(case_id, code, message, path))


def _source_refs_known(ids: list[str], known_ids: set[str], path: str, case_id: str, issues: list[ValidationIssue]) -> None:
    for source_id in ids:
        if source_id not in known_ids:
            _add(issues, case_id, "gold_invalid", path, f"Unknown source segment ID {source_id!r}.")


def _gold_ids(gold: GoldDocument) -> set[str]:
    all_ids: list[str] = []
    positive_ids: list[str] = []
    modules = gold.modules
    if modules.meeting_summary is not None:
        positive_ids.extend(fact.fact_id for fact in modules.meeting_summary.required_facts)
        positive_ids.extend(topic.topic_id for topic in modules.meeting_summary.key_topics)
        all_ids.extend(item.forbidden_id for item in modules.meeting_summary.forbidden_facts)
    for items in (modules.action_items, modules.decision_log, modules.open_issues):
        if items is not None:
            positive_ids.extend(item.gold_id for item in items)
    all_ids.extend(positive_ids)
    all_ids.extend(item.forbidden_id for item in gold.forbidden_artifacts)
    if len(all_ids) != len(set(all_ids)):
        raise ValueError("Gold identities must be unique across facts, topics, artifacts, and forbidden records.")
    return set(positive_ids)


def _field_expectations(gold: GoldDocument):
    for module_name in ("action_items", "decision_log", "open_issues"):
        items = getattr(gold.modules, module_name)
        if items is None:
            continue
        for item in items:
            for field_name, expectation in item.fields:
                yield module_name, item.gold_id, field_name, expectation


def _primary_variants(
    manifest: PilotManifest,
    gold_by_variant: dict[str, GoldDocument],
    split: str | None,
) -> list[tuple[RequestVariantRecord, GoldDocument]]:
    case_by_id = {item.case_id: item for item in manifest.cases}
    result = []
    for variant in manifest.request_variants:
        case = case_by_id.get(variant.case_id)
        gold = gold_by_variant.get(variant.variant_id)
        if (
            variant.acceptance_scope == "primary_all_four"
            and case is not None
            and gold is not None
            and (split is None or case.split == split)
        ):
            result.append((variant, gold))
    return result


def _aggregate_coverage_count(
    manifest: PilotManifest,
    gold_by_variant: dict[str, GoldDocument],
    scope: AggregateCoverageScope,
) -> int | None:
    split_cases = [item for item in manifest.cases if scope.split is None or item.split == scope.split]
    if scope.measure == "case_count":
        return len(split_cases) if scope.module is None else None
    if scope.measure in {"historical_source_development_case_count", "historical_source_holdout_case_count"}:
        if scope.module is not None or scope.split != "historical_regression":
            return None
        source_split = "development" if scope.measure.endswith("development_case_count") else "holdout"
        return sum(item.historical_split == source_split for item in split_cases)
    variant_counts = {
        "primary_variant_count": "primary_all_four",
        "historical_original_variant_count": "historical_original",
        "combined_comparison_variant_count": "combined_comparison",
        "subset_check_variant_count": "subset_check",
    }
    if scope.measure in variant_counts:
        if scope.module is not None:
            return None
        allowed_cases = {item.case_id for item in split_cases}
        return sum(
            item.acceptance_scope == variant_counts[scope.measure] and item.case_id in allowed_cases
            for item in manifest.request_variants
        )
    if scope.measure == "probe_count":
        return len(manifest.probes) if scope.split is None and scope.module is None else None
    if scope.measure.startswith("probe_"):
        if scope.split is not None or scope.module is not None:
            return None
        if scope.measure.endswith("_claim_count"):
            expected_status = scope.measure.removeprefix("probe_").removesuffix("_claim_count")
            return sum(claim.expected_status == expected_status for probe in manifest.probes for claim in probe.expected_claims)
        if scope.measure == "probe_positive_relationship_count":
            return sum(item.expected_present for probe in manifest.probes for item in probe.expected_relationships)
        if scope.measure == "probe_negative_relationship_count":
            return sum(not item.expected_present for probe in manifest.probes for item in probe.expected_relationships)
        return None

    primary = _primary_variants(manifest, gold_by_variant, scope.split)
    if scope.measure in {"qualifying_gold_artifact_count", "genuine_empty_requested_module_count"}:
        if scope.module not in {"action_items", "decision_log", "open_issues"}:
            return None
        total = 0
        for _, gold in primary:
            items = getattr(gold.modules, scope.module)
            if items is None:
                continue
            if scope.measure == "qualifying_gold_artifact_count":
                total += len(items)
            elif not items:
                total += 1
        return total
    if scope.measure == "summary_required_fact_count":
        if scope.module != "meeting_summary":
            return None
        return sum(
            len(gold.modules.meeting_summary.required_facts)
            for _, gold in primary
            if gold.modules.meeting_summary is not None
        )
    if scope.measure in {"non_null_field_slot_count", "null_field_slot_count"}:
        if scope.module not in {None, "action_items", "decision_log", "open_issues"}:
            return None
        expected_kind = "value" if scope.measure == "non_null_field_slot_count" else "null"
        annotated_field_slots = sum(
            expectation.kind == expected_kind
            for _, gold in primary
            for module_name, _, _, expectation in _field_expectations(gold)
            if scope.module is None or module_name == scope.module
        )
        temporal_raw_slots = sum(
            (action.temporal.alternatives[action.temporal.default_alternative_index].raw_expression is not None)
            == (expected_kind == "value")
            for _, gold in primary
            if scope.module in {None, "action_items"}
            for action in (gold.modules.action_items or [])
            if action.temporal is not None
        )
        return annotated_field_slots + temporal_raw_slots
    temporal_measures = {
        "mandatory_temporal_target_count": None,
        "temporal_exact_date_target_count": "exact_date",
        "temporal_range_target_count": "date_range",
        "temporal_unresolved_target_count": "unresolved",
        "temporal_dependency_only_target_count": "dependency_only",
        "temporal_missing_target_count": "missing",
    }
    if scope.measure in temporal_measures:
        if scope.module != "action_items":
            return None
        state = temporal_measures[scope.measure]
        total = 0
        for _, gold in primary:
            for action in gold.modules.action_items or []:
                if action.temporal is None or not action.temporal.mandatory:
                    continue
                alternative = action.temporal.alternatives[action.temporal.default_alternative_index]
                if state is None or alternative.state == state:
                    total += 1
        return total
    return None


def validate_coverage_observations(
    manifest: PilotManifest,
    gold_by_variant: dict[str, GoldDocument],
) -> list[ValidationIssue]:
    """Compare each declared coverage count with the loaded, typed records."""
    issues: list[ValidationIssue] = []
    for check in manifest.coverage_review.checks:
        if isinstance(check.scope, FieldCoverageScope):
            variant_gold = gold_by_variant.get(check.scope.variant_id)
            if variant_gold is None:
                continue
            artifacts = getattr(variant_gold.modules, check.scope.module) or []
            artifact = next((item for item in artifacts if item.gold_id == check.scope.gold_id), None)
            expectation = getattr(artifact.fields, check.scope.field, None) if artifact is not None else None
            if expectation is None:
                continue
            if check.required_minimum < 1:
                _add(issues, variant_gold.case_id, "coverage_minimum_invalid", "coverage_review.checks", "Exact field coverage must require at least one observation.")
            if check.observed_count != 1:
                _add(issues, variant_gold.case_id, "coverage_count_mismatch", "coverage_review.checks", "Exact field coverage must observe its single referenced gold field.")
            continue

        actual = _aggregate_coverage_count(manifest, gold_by_variant, check.scope)
        if actual is None:
            _add(issues, "dataset", "coverage_scope_invalid", "coverage_review.checks", "Coverage measure does not match its split/module dimensions.")
        elif actual != check.observed_count:
            _add(issues, "dataset", "coverage_count_mismatch", "coverage_review.checks", f"Coverage observed_count is {check.observed_count}, independently derived count is {actual}.")
    return issues


def validate_frozen_coverage(
    manifest: PilotManifest,
    request_by_variant: dict[str, ExtractionRequest],
    gold_by_variant: dict[str, GoldDocument],
    rubric: RubricDocument,
) -> list[ValidationIssue]:
    """Require the approved D15 coverage plan before a manifest can be frozen."""
    issues: list[ValidationIssue] = []
    plan = rubric.coverage_plan
    scope_checks: dict[tuple[str, str | None, str | None], list[CoverageCheck]] = {}
    for check in manifest.coverage_review.checks:
        if isinstance(check.scope, AggregateCoverageScope):
            key = (check.scope.measure, check.scope.split, check.scope.module)
            scope_checks.setdefault(key, []).append(check)

    exact_workload_checks: list[tuple[str, str | None, str | None, int]] = [
        ("case_count", None, None, plan.total_unique_meetings),
        ("case_count", "historical_regression", None, plan.historical_meetings),
        ("case_count", "development", None, plan.new_development_meetings),
        ("case_count", "fresh_holdout", None, plan.fresh_holdout_meetings),
        ("historical_source_development_case_count", "historical_regression", None, plan.historical_development_meetings),
        ("historical_source_holdout_case_count", "historical_regression", None, plan.historical_holdout_meetings),
        ("primary_variant_count", "historical_regression", None, plan.historical_primary_all_four_grouped_variants),
        ("primary_variant_count", "development", None, plan.new_development_all_four_grouped_variants),
        ("primary_variant_count", "fresh_holdout", None, plan.fresh_holdout_all_four_grouped_variants),
        ("historical_original_variant_count", "historical_regression", None, plan.historical_original_grouped_variants),
        ("combined_comparison_variant_count", "development", None, plan.combined_development_pairs),
        ("subset_check_variant_count", None, None, plan.subset_checks),
        ("probe_count", None, None, len(plan.verifier_probes)),
    ]
    for measure, split, module, expected in exact_workload_checks:
        matching = scope_checks.get((measure, split, module), [])
        if len(matching) != 1:
            _add(issues, "dataset", "coverage_review_incomplete", "coverage_review.checks", f"Frozen workload requires exactly one check for {measure}/{split}/{module}.")
            continue
        check = matching[0]
        actual = _aggregate_coverage_count(manifest, gold_by_variant, check.scope)
        if (
            check.status != "passed"
            or check.required_minimum != expected
            or check.observed_count != expected
            or actual != expected
        ):
            _add(issues, "dataset", "workload_count_mismatch", "coverage_review.checks", f"Frozen workload {measure}/{split}/{module} must equal {expected}; review says {check.observed_count}, manifest derives {actual}.")

    if len(manifest.request_variants) != plan.full_requests:
        _add(issues, "dataset", "workload_count_mismatch", "request_variants", f"Frozen workload must contain exactly {plan.full_requests} full requests; manifest contains {len(manifest.request_variants)}.")
    planned_generations = len(manifest.probes)
    for variant in manifest.request_variants:
        if variant.strategy == "combined":
            planned_generations += 2
        else:
            modules = set(variant.requested_modules)
            planned_generations += 1 + int("meeting_summary" in modules) + int(bool(modules & {"action_items", "decision_log", "open_issues"}))
    if planned_generations != plan.planned_application_generations:
        _add(issues, "dataset", "workload_count_mismatch", "request_variants", f"Frozen workload must derive exactly {plan.planned_application_generations} application generations; manifest derives {planned_generations}.")

    minimum_coverage_checks: list[tuple[str, str | None, str | None, int]] = []
    list_modules = ("action_items", "decision_log", "open_issues")
    for module in list_modules:
        minimum_coverage_checks.extend((
            ("qualifying_gold_artifact_count", "fresh_holdout", module, plan.fresh_minimum_qualifying_artifacts_per_list_module),
            ("genuine_empty_requested_module_count", "fresh_holdout", module, plan.fresh_minimum_genuine_empty_instances_per_list_module),
        ))
    for split in (None, "fresh_holdout"):
        minimum_coverage_checks.extend((
            ("summary_required_fact_count", split, "meeting_summary", 1),
            ("non_null_field_slot_count", split, None, plan.required_field_slot_denominator_minimum),
            ("null_field_slot_count", split, None, plan.required_field_slot_denominator_minimum),
            ("mandatory_temporal_target_count", split, "action_items", plan.required_mandatory_temporal_denominator_minimum),
        ))
        for state in plan.required_temporal_states:
            state_measure = {
                "exact_date": "temporal_exact_date_target_count",
                "date_range": "temporal_range_target_count",
                "unresolved": "temporal_unresolved_target_count",
                "dependency_only": "temporal_dependency_only_target_count",
                "missing": "temporal_missing_target_count",
            }[state]
            minimum_coverage_checks.append((state_measure, split, "action_items", 1))
    for measure in (
        "probe_supported_claim_count",
        "probe_uncertain_claim_count",
        "probe_unsupported_claim_count",
    ):
        minimum_coverage_checks.append((measure, None, None, rubric.probe_thresholds.minimum_claims_per_status))
    minimum_coverage_checks.extend((
        ("probe_positive_relationship_count", None, None, rubric.probe_thresholds.minimum_positive_relationship_labels),
        ("probe_negative_relationship_count", None, None, rubric.probe_thresholds.minimum_negative_relationship_labels),
    ))

    for measure, split, module, minimum in minimum_coverage_checks:
        matching = scope_checks.get((measure, split, module), [])
        if len(matching) != 1:
            _add(issues, "dataset", "coverage_review_incomplete", "coverage_review.checks", f"Frozen coverage requires exactly one check for {measure}/{split}/{module}.")
            continue
        check = matching[0]
        if check.status != "passed" or check.required_minimum != minimum:
            _add(issues, "dataset", "coverage_review_incomplete", "coverage_review.checks", f"Frozen coverage check {check.check_id!r} must be passed with required_minimum={minimum}.")
        actual = _aggregate_coverage_count(manifest, gold_by_variant, check.scope)
        if actual is None or actual < minimum:
            _add(issues, "dataset", "coverage_quota_failed", "coverage_review.checks", f"Frozen coverage measure {measure}/{split}/{module} observed {actual}, required at least {minimum}.")

    case_by_id = {case.case_id: case for case in manifest.cases}
    variants_by_scope: dict[str, list[RequestVariantRecord]] = {}
    for item in manifest.request_variants:
        variants_by_scope.setdefault(item.acceptance_scope, []).append(item)
        if item.acceptance_scope in {"primary_all_four", "historical_original", "subset_check"} and item.strategy != "grouped":
            _add(issues, item.case_id, "variant_reference_invalid", "request_variants", "Primary, historical-original, and subset variants must use grouped strategy.")
        if item.acceptance_scope in {"primary_all_four", "historical_original", "subset_check"} and (item.expected_outcome.http_status, item.expected_outcome.error_code) != (200, None):
            _add(issues, item.case_id, "variant_outcome_invalid", "request_variants.expected_outcome", "Clean primary, historical-original, and subset variants must expect HTTP 200 with null error_code.")

    for case in manifest.cases:
        scopes = [item.acceptance_scope for item in manifest.request_variants if item.case_id == case.case_id]
        if case.split == "historical_regression" and (scopes.count("historical_original") != 1 or scopes.count("primary_all_four") != 1):
            _add(issues, case.case_id, "variant_coverage_invalid", "request_variants", "Each historical meeting requires one historical-original and one primary all-four Grouped variant.")
        if case.split in {"development", "fresh_holdout"} and (scopes.count("primary_all_four") != 1):
            _add(issues, case.case_id, "variant_coverage_invalid", "request_variants", "Each new development and fresh holdout meeting requires one primary all-four Grouped variant.")

    for scenario in plan.development_scenarios:
        case = case_by_id.get(scenario.case_id)
        if case is None or case.split != "development":
            _add(issues, "dataset", "coverage_quota_failed", "coverage_plan.development_scenarios", f"Planned development scenario {scenario.case_id} must map to a development case.")
        elif not set(scenario.coverage_tags).issubset(case.coverage_tags):
            missing_tags = sorted(set(scenario.coverage_tags) - set(case.coverage_tags))
            _add(issues, case.case_id, "coverage_quota_failed", "cases.coverage_tags", f"Planned development scenario is missing approved tags: {', '.join(missing_tags)}.")

    issues.extend(validate_combined_pairs(
        manifest,
        request_by_variant,
        gold_by_variant,
        expected_pairs=plan.combined_development_pairs,
    ))

    subset_masks = [frozenset(item.requested_modules) for item in variants_by_scope.get("subset_check", [])]
    expected_subset_masks = {
        frozenset({"meeting_summary"}),
        frozenset({"action_items", "decision_log", "open_issues"}),
    }
    if len(subset_masks) != plan.subset_checks or set(subset_masks) != expected_subset_masks:
        _add(issues, "dataset", "variant_coverage_invalid", "request_variants", "Subset checks must contain exactly one Summary-only and one Group-A-only request.")

    try:
        from evaluation.loader import DATASET_DIR, load_dataset

        historical_dataset = load_dataset(DATASET_DIR)
    except (OSError, ValueError) as error:
        historical_dataset = None
        _add(issues, "dataset", "historical_reference_invalid", "cases", f"Could not validate the immutable historical dataset: {error}")
    if historical_dataset is None or not historical_dataset.valid:
        _add(issues, "dataset", "historical_reference_invalid", "cases", "The immutable 16-case historical dataset must validate before the LLM-05 freeze.")
    else:
        historical_by_id = {item.case_id: item for item in historical_dataset.cases}
        for case in manifest.cases:
            if case.split != "historical_regression":
                continue
            original = historical_by_id.get(case.historical_case_id or "")
            if original is None:
                _add(issues, case.case_id, "historical_reference_invalid", "historical_case_id", "Historical case ID does not exist in the immutable LLM-03.7 dataset.")
                continue
            if case.historical_split != original.split:
                _add(issues, case.case_id, "historical_reference_invalid", "historical_split", "Historical split does not match the immutable source manifest.")
            try:
                original_transcript_sha256 = hashlib.sha256((original.case_dir / "audio-transcript-v2.json").read_bytes()).hexdigest()
            except OSError as error:
                _add(issues, case.case_id, "historical_reference_invalid", "transcript_ref", f"Could not read original historical transcript: {error}")
                continue
            if case.transcript_sha256 != original_transcript_sha256:
                _add(issues, case.case_id, "historical_reference_invalid", "transcript_sha256", "Historical transcript digest must match the original immutable transcript bytes.")
            for variant in manifest.request_variants:
                if variant.case_id != case.case_id or variant.acceptance_scope != "historical_original":
                    continue
                try:
                    original_request_sha256 = hashlib.sha256((original.case_dir / "llm-request.json").read_bytes()).hexdigest()
                except OSError as error:
                    _add(issues, case.case_id, "historical_reference_invalid", "request_ref", f"Could not read original historical request: {error}")
                    continue
                if variant.request_sha256 != original_request_sha256:
                    _add(issues, case.case_id, "historical_reference_invalid", "request_sha256", "historical_original request digest must match the immutable original request bytes.")

    required_dimensions = set(plan.required_coverage_dimensions)
    observed_dimensions = {
        tag
        for item in manifest.cases
        if any(variant.case_id == item.case_id and variant.acceptance_scope == "primary_all_four" for variant in manifest.request_variants)
        for tag in item.coverage_tags
    }
    missing_dimensions = required_dimensions - observed_dimensions
    if missing_dimensions:
        _add(issues, "dataset", "coverage_quota_failed", "cases.coverage_tags", f"Frozen primary cases do not cover required dimensions: {', '.join(sorted(missing_dimensions))}.")
    return issues


def _field_value_types_are_valid(gold: GoldDocument, *, case_id: str, issues: list[ValidationIssue]) -> None:
    for module_name, gold_id, field_name, expectation in _field_expectations(gold):
        if expectation.kind != "value":
            continue
        path = f"modules.{module_name}.{gold_id}.fields.{field_name}.accepted_values"
        if field_name in {"priority", "blocker_severity"} and any(value not in ("High", "Medium", "Low") for value in expectation.accepted_values):
            _add(issues, case_id, "gold_invalid", path, f"{field_name} values must be High, Medium, or Low.")


def _validate_gold(
    gold: GoldDocument,
    request: ExtractionRequest,
    variant: RequestVariantRecord,
    case: CaseRecord,
    rubric: RubricDocument,
    manifest: PilotManifest,
    *,
    case_id: str,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if gold.case_id != case.case_id:
        _add(issues, case_id, "gold_invalid", "case_id", "Gold case_id does not match its manifest case.")
    if gold.request_variant_id != variant.variant_id:
        _add(issues, case_id, "gold_invalid", "request_variant_id", "Gold request_variant_id does not match its manifest variant.")
    if gold.transcript_sha256 != case.transcript_sha256:
        _add(issues, case_id, "gold_invalid", "transcript_sha256", "Gold transcript digest does not match the case transcript.")
    if request.extraction.requested_modules != variant.requested_modules:
        _add(issues, case_id, "module_mask_invalid", "requested_modules", "Request module mask does not match the manifest variant.")

    requested = set(variant.requested_modules)
    for module_name in ("meeting_summary", "action_items", "decision_log", "open_issues"):
        value = getattr(gold.modules, module_name)
        if (module_name in requested) != (value is not None):
            _add(issues, case_id, "module_mask_invalid", f"modules.{module_name}", "Requested active modules must be annotated; unrequested modules must be null.")

    try:
        gold_ids = _gold_ids(gold)
    except ValueError as error:
        gold_ids = set()
        _add(issues, case_id, "gold_invalid", "modules", str(error))
    known_segments = {segment.id for segment in request.transcript.segments}

    summary = gold.modules.meeting_summary
    if summary is not None:
        if len({fact.content for fact in summary.required_facts}) != len(summary.required_facts):
            _add(issues, case_id, "gold_invalid", "modules.meeting_summary.required_facts", "Required fact content must not be repeated.")
        if len({topic.content for topic in summary.key_topics}) != len(summary.key_topics):
            _add(issues, case_id, "gold_invalid", "modules.meeting_summary.key_topics", "Topic content must not be repeated.")
        for index, fact in enumerate(summary.required_facts):
            for alt_index, evidence in enumerate(fact.evidence_alternatives):
                _source_refs_known(evidence, known_segments, f"modules.meeting_summary.required_facts[{index}].evidence_alternatives[{alt_index}]", case_id, issues)
        for index, topic in enumerate(summary.key_topics):
            for alt_index, evidence in enumerate(topic.evidence_alternatives):
                _source_refs_known(evidence, known_segments, f"modules.meeting_summary.key_topics[{index}].evidence_alternatives[{alt_index}]", case_id, issues)
        for index, item in enumerate(summary.forbidden_facts):
            _source_refs_known(item.source_segment_ids, known_segments, f"modules.meeting_summary.forbidden_facts[{index}].source_segment_ids", case_id, issues)

    for module_name in ("action_items", "decision_log", "open_issues"):
        items = getattr(gold.modules, module_name)
        if items is None:
            continue
        for item_index, item in enumerate(items):
            base_path = f"modules.{module_name}[{item_index}]"
            for alt_index, evidence in enumerate(item.evidence_alternatives):
                _source_refs_known(evidence, known_segments, f"{base_path}.evidence_alternatives[{alt_index}]", case_id, issues)
            if module_name == "action_items" and item.temporal is not None:
                for alt_index, temporal in enumerate(item.temporal.alternatives):
                    for evidence_index, evidence in enumerate(temporal.evidence_alternatives):
                        _source_refs_known(evidence, known_segments, f"{base_path}.temporal.alternatives[{alt_index}].evidence_alternatives[{evidence_index}]", case_id, issues)
            for field_name, expectation in item.fields:
                for alt_index, evidence in enumerate(expectation.evidence_alternatives):
                    _source_refs_known(evidence, known_segments, f"{base_path}.fields.{field_name}.evidence_alternatives[{alt_index}]", case_id, issues)

    for index, item in enumerate(gold.forbidden_artifacts):
        _source_refs_known(item.source_segment_ids, known_segments, f"forbidden_artifacts[{index}].source_segment_ids", case_id, issues)
    _field_value_types_are_valid(gold, case_id=case_id, issues=issues)

    relationship_keys: set[tuple[str, str, str]] = set()
    for index, relation in enumerate(gold.expected_relationships):
        if relation.left_id not in gold_ids or relation.right_id not in gold_ids:
            _add(issues, case_id, "gold_invalid", f"expected_relationships[{index}]", "Relationship endpoint does not reference a positive gold identity.")
        pair = tuple(sorted((relation.left_id, relation.right_id)))
        identity = (relation.kind, pair[0], pair[1])
        if identity in relationship_keys:
            _add(issues, case_id, "gold_invalid", f"expected_relationships[{index}]", "Duplicate relationship identity.")
        relationship_keys.add(identity)

    actual_na: set[tuple[str, str, str, str]] = set()
    for module_name, gold_id, field_name, expectation in _field_expectations(gold):
        if expectation.kind == "not_applicable":
            actual_na.add((variant.variant_id, module_name, gold_id, field_name))

    permissions = {(item.variant_id, item.module, item.gold_id, item.field) for item in rubric.not_applicable_permissions}
    if actual_na != permissions.intersection({identity for identity in permissions if identity[0] == variant.variant_id}):
        _add(issues, case_id, "gold_invalid", "modules", "not_applicable expectations must exactly match explicit rubric permissions for this variant.")

    checks_by_scope: dict[tuple[str, str, str, str], list[CoverageCheck]] = {}
    for check in manifest.coverage_review.checks:
        if isinstance(check.scope, FieldCoverageScope):
            identity = (check.scope.variant_id, check.scope.module, check.scope.gold_id, check.scope.field)
            checks_by_scope.setdefault(identity, []).append(check)
            if identity[0] == variant.variant_id:
                known_gold = any(identity[2] == item.gold_id for item in getattr(gold.modules, identity[1]) or [])
                if not known_gold:
                    _add(issues, case_id, "coverage_reference_invalid", "coverage_review.checks", "Field coverage references an unknown gold artifact.")
    for identity in actual_na:
        matching = checks_by_scope.get(identity, [])
        if not any(check.status == "passed" and check.rationale.strip() for check in matching):
            _add(issues, case_id, "gold_invalid", "modules", "not_applicable expectation requires a passing field-level coverage check with a rationale.")

    return issues


def _candidate_claim_ids(candidate: FourModuleCandidate, requested: set[str]) -> set[str]:
    claim_ids: set[str] = set()
    if candidate.meeting_summary is not None:
        claim_ids.add("summary.overview")
        claim_ids.update(f"summary.key_topics[{index}]" for index in range(len(candidate.meeting_summary.key_topics)))
    if candidate.action_items is not None:
        if not candidate.action_items:
            claim_ids.add("actions.absence")
        for index, action in enumerate(candidate.action_items):
            prefix = f"actions[{index}]"
            claim_ids.add(f"{prefix}.task")
            for field_name in ("owner", "raw_due_expression", "priority", "context"):
                if getattr(action, field_name) is not None:
                    claim_ids.add(f"{prefix}.{field_name}")
                    if field_name == "raw_due_expression" and action.temporal_context_candidate is not None:
                        claim_ids.add(f"{prefix}.temporal_context")
    if candidate.decision_log is not None:
        if "decision_log" in requested and not candidate.decision_log:
            claim_ids.add("decisions.absence")
        for index, decision in enumerate(candidate.decision_log):
            prefix = f"decisions[{index}]"
            claim_ids.add(f"{prefix}.decision")
            claim_ids.add(f"{prefix}.active_state")
            for field_name in ("rationale", "alternatives_considered"):
                if getattr(decision, field_name) is not None:
                    claim_ids.add(f"{prefix}.{field_name}")
    if candidate.open_issues is not None:
        if "open_issues" in requested and not candidate.open_issues:
            claim_ids.add("issues.absence")
        for index, issue in enumerate(candidate.open_issues):
            prefix = f"issues[{index}]"
            claim_ids.add(f"{prefix}.issue_or_question")
            claim_ids.add(f"{prefix}.unresolved_state")
            for field_name in ("raised_by", "blocker_severity"):
                if getattr(issue, field_name) is not None:
                    claim_ids.add(f"{prefix}.{field_name}")
    return claim_ids


def _candidate_target_ids(candidate: FourModuleCandidate, requested: set[str]) -> set[str]:
    ids: set[str] = set()
    if candidate.meeting_summary is not None:
        ids.add("summary")
        ids.update(f"summary.key_topics[{index}]" for index in range(len(candidate.meeting_summary.key_topics)))
    if candidate.action_items is not None:
        ids.update(f"actions[{index}]" for index in range(len(candidate.action_items)))
    if candidate.decision_log is not None:
        if "decision_log" in requested and not candidate.decision_log:
            ids.add("decisions")
        ids.update(f"decisions[{index}]" for index in range(len(candidate.decision_log)))
    if candidate.open_issues is not None:
        if "open_issues" in requested and not candidate.open_issues:
            ids.add("issues")
        ids.update(f"issues[{index}]" for index in range(len(candidate.open_issues)))
    return ids


def validate_probe(
    probe: ProbeRecord,
    request: ExtractionRequest,
    candidate: FourModuleCandidate,
    *,
    probe_id: str,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    case_id = probe_id
    segment_ids = {segment.id for segment in request.transcript.segments}
    requested = set(request.extraction.requested_modules)
    for module_name in ("meeting_summary", "action_items", "decision_log", "open_issues"):
        if (getattr(candidate, module_name) is not None) != (module_name in requested):
            _add(issues, case_id, "probe_mask_invalid", f"candidate_snapshot.{module_name}", "Candidate module mask does not match its probe request.")

    candidate_sources: list[tuple[str, list[str]]] = []
    if candidate.meeting_summary is not None:
        candidate_sources.append(("meeting_summary", candidate.meeting_summary.source_segment_ids))
        candidate_sources.extend((f"meeting_summary.key_topics[{i}]", item.source_segment_ids) for i, item in enumerate(candidate.meeting_summary.key_topics))
    if candidate.action_items is not None:
        for index, item in enumerate(candidate.action_items):
            candidate_sources.append((f"actions[{index}]", item.source_segment_ids))
            candidate_sources.append((f"actions[{index}].temporal_source_segment_ids", item.temporal_source_segment_ids))
            if item.temporal_context_candidate is not None:
                candidate_sources.append((f"actions[{index}].temporal_context", item.temporal_context_candidate.source_segment_ids))
    if candidate.decision_log is not None:
        candidate_sources.extend((f"decisions[{i}]", item.source_segment_ids) for i, item in enumerate(candidate.decision_log))
    if candidate.open_issues is not None:
        candidate_sources.extend((f"issues[{i}]", item.source_segment_ids) for i, item in enumerate(candidate.open_issues))
    for path, ids in candidate_sources:
        _source_refs_known(ids, segment_ids, path, case_id, issues)

    claim_ids = _candidate_claim_ids(candidate, requested)
    submitted_claim_ids = {item.claim_id for item in probe.expected_claims}
    if submitted_claim_ids != claim_ids:
        _add(issues, case_id, "probe_claims_invalid", "expected_claims", "Probe labels must cover the exact Candidate-v3 claim inventory.")
    for index, claim in enumerate(probe.expected_claims):
        _source_refs_known(claim.source_segment_ids, segment_ids, f"expected_claims[{index}].source_segment_ids", case_id, issues)

    for index, relation in enumerate(probe.expected_relationships):
        if relation.left_id not in claim_ids or relation.right_id not in claim_ids:
            _add(issues, case_id, "probe_relationship_invalid", f"expected_relationships[{index}]", "Relationship endpoints must reference expected claims.")
    relation_ids = [(item.kind, *sorted((item.left_id, item.right_id))) for item in probe.expected_relationships]
    if len(relation_ids) != len(set(relation_ids)):
        _add(issues, case_id, "probe_relationship_invalid", "expected_relationships", "Duplicate unordered relationship identity.")

    targets = _candidate_target_ids(candidate, requested)
    publication = probe.expected_publication
    excluded_ids = {item.target_id for item in publication.excluded_targets}
    if not set(publication.retained_target_ids).issubset(targets) or not excluded_ids.issubset(targets):
        _add(issues, case_id, "probe_publication_invalid", "expected_publication", "Publication outcomes reference a target outside the candidate snapshot.")
    if set(publication.retained_target_ids) & excluded_ids:
        _add(issues, case_id, "probe_publication_invalid", "expected_publication", "A target cannot be both retained and excluded.")
    for index, item in enumerate(publication.expected_representatives):
        if item.suppressed_target_id not in targets or item.representative_target_id not in publication.retained_target_ids:
            _add(issues, case_id, "probe_publication_invalid", f"expected_publication.expected_representatives[{index}]", "Representative references must bind a candidate target and a retained target.")
    return issues


def validate_manifest_references(manifest: PilotManifest) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    case_by_id = {case.case_id: case for case in manifest.cases}
    variant_by_id = {variant.variant_id: variant for variant in manifest.request_variants}
    variants_by_case: dict[str, list[RequestVariantRecord]] = {}
    for variant in manifest.request_variants:
        case = case_by_id.get(variant.case_id)
        if case is None:
            _add(issues, "dataset", "variant_reference_invalid", "request_variants", f"Variant {variant.variant_id!r} references unknown case {variant.case_id!r}.")
            continue
        variants_by_case.setdefault(case.case_id, []).append(variant)
        if variant.acceptance_scope == "historical_original" and (case.split != "historical_regression" or variant.strategy != "grouped"):
            _add(issues, case.case_id, "variant_reference_invalid", "request_variants", "historical_original variants must be grouped historical_regression cases.")
        if variant.acceptance_scope == "combined_comparison" and case.split != "development":
            _add(issues, case.case_id, "variant_reference_invalid", "request_variants", "combined_comparison variants must use development cases.")
        if variant.acceptance_scope == "subset_check" and case.split != "development":
            _add(issues, case.case_id, "variant_reference_invalid", "request_variants", "subset_check variants must use development cases.")
    for case in manifest.cases:
        variants = variants_by_case.get(case.case_id, [])
        if not variants:
            _add(issues, case.case_id, "case_reference_invalid", "cases", "Every case must have at least one request variant.")
        elif not any((item.gold_ref, item.gold_sha256) == (case.gold_ref, case.gold_sha256) for item in variants):
            _add(issues, case.case_id, "case_reference_invalid", "gold_ref", "Case-level gold reference must be used by one of its variants.")
    historical_ids = [case.historical_case_id for case in manifest.cases if case.historical_case_id is not None]
    if len(historical_ids) != len(set(historical_ids)):
        _add(issues, "dataset", "duplicate_historical_case_id", "cases", "A historical case may only be referenced once.")

    scopes: set[tuple[Any, ...]] = set()
    for check in manifest.coverage_review.checks:
        if getattr(check.scope, "kind") == "aggregate":
            scope = ("aggregate", check.scope.measure, check.scope.split, check.scope.module)
        else:
            scope = ("field", check.scope.variant_id, check.scope.module, check.scope.gold_id, check.scope.field)
            variant = variant_by_id.get(check.scope.variant_id)
            if variant is None:
                _add(issues, "dataset", "coverage_reference_invalid", "coverage_review.checks", "Field coverage references an unknown variant.")
            elif check.scope.module not in variant.requested_modules:
                _add(issues, variant.case_id, "coverage_reference_invalid", "coverage_review.checks", "Field coverage module is not requested by its variant.")
        if scope in scopes:
            _add(issues, "dataset", "duplicate_coverage_scope", "coverage_review.checks", "Coverage check scopes must be unique.")
        scopes.add(scope)
    return issues
