"""Strict versioned records for the LLM-05 four-module evaluation dataset."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StrictBool, StrictInt, StrictStr, field_validator, model_validator

from app.schemas.common import ContractModel, IsoDate, NonBlankString, OpaqueId, ensure_unique
from app.schemas.errors import ErrorCode, HTTP_STATUS_BY_ERROR
from app.schemas.response import ReviewReason
from app.schemas.verification import VerificationCheckV15
from app.services.grouped_publication_models import DispositionCause, DispositionKind


SHA256 = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
UtcTimestamp = StrictStr
DatasetSplit = Literal["historical_regression", "development", "fresh_holdout"]
HistoricalSplit = Literal["development", "holdout"]
ActiveModule = Literal["meeting_summary", "action_items", "decision_log", "open_issues"]
RelationKind = Literal["duplicate", "same_temporal_target", "conflict"]
ProbeId = Literal["VP-01", "VP-02", "VP-03", "VP-04"]
FieldName = Literal[
    "owner", "priority", "context", "rationale", "alternatives_considered", "raised_by", "blocker_severity"
]
_FIELD_NAMES_BY_MODULE: dict[str, set[str]] = {
    "action_items": {"owner", "priority", "context"},
    "decision_log": {"rationale", "alternatives_considered"},
    "open_issues": {"raised_by", "blocker_severity"},
}


def _validate_utc_timestamp(value: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)", value):
        raise ValueError("Timestamp must be an RFC 3339 UTC string.")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        datetime.fromisoformat(normalized)
    except ValueError as error:
        raise ValueError("Timestamp must be a valid RFC 3339 UTC instant.") from error
    return value


class AnnotationRecord(ContractModel):
    author_id: OpaqueId
    reviewer_id: OpaqueId
    approved_at: UtcTimestamp

    @field_validator("approved_at")
    @classmethod
    def approved_at_is_utc(cls, value: str) -> str:
        return _validate_utc_timestamp(value)


class FileDigest(ContractModel):
    path: NonBlankString
    sha256: SHA256


class ExpectedOutcome(ContractModel):
    http_status: StrictInt
    error_code: ErrorCode | None

    @model_validator(mode="after")
    def outcome_matches_public_error_contract(self) -> ExpectedOutcome:
        if self.error_code is None:
            if self.http_status != 200:
                raise ValueError("A successful expected outcome requires HTTP 200 and null error_code.")
        elif HTTP_STATUS_BY_ERROR[self.error_code] != self.http_status:
            raise ValueError("Expected HTTP status does not match the public error code.")
        return self


class AggregateCoverageScope(ContractModel):
    kind: Literal["aggregate"]
    measure: Literal[
        "case_count",
        "historical_source_development_case_count",
        "historical_source_holdout_case_count",
        "primary_variant_count",
        "historical_original_variant_count",
        "combined_comparison_variant_count",
        "subset_check_variant_count",
        "probe_count",
        "qualifying_gold_artifact_count",
        "genuine_empty_requested_module_count",
        "summary_required_fact_count",
        "non_null_field_slot_count",
        "null_field_slot_count",
        "mandatory_temporal_target_count",
        "temporal_exact_date_target_count",
        "temporal_range_target_count",
        "temporal_unresolved_target_count",
        "temporal_dependency_only_target_count",
        "temporal_missing_target_count",
        "probe_supported_claim_count",
        "probe_uncertain_claim_count",
        "probe_unsupported_claim_count",
        "probe_positive_relationship_count",
        "probe_negative_relationship_count",
    ]
    split: DatasetSplit | None
    module: ActiveModule | None


class FieldCoverageScope(ContractModel):
    kind: Literal["field"]
    variant_id: OpaqueId
    module: Literal["action_items", "decision_log", "open_issues"]
    gold_id: OpaqueId
    field: FieldName

    @model_validator(mode="after")
    def field_belongs_to_module(self) -> FieldCoverageScope:
        if self.field not in _FIELD_NAMES_BY_MODULE[self.module]:
            raise ValueError("Coverage field does not belong to its module.")
        return self


CoverageScope = Annotated[AggregateCoverageScope | FieldCoverageScope, Field(discriminator="kind")]


class CoverageCheck(ContractModel):
    check_id: OpaqueId
    scope: CoverageScope
    required_minimum: Annotated[StrictInt, Field(ge=0)]
    observed_count: Annotated[StrictInt, Field(ge=0)]
    status: Literal["passed", "failed", "pending"]
    rationale: NonBlankString

    @model_validator(mode="after")
    def passed_check_meets_minimum(self) -> CoverageCheck:
        if self.status == "passed" and self.observed_count < self.required_minimum:
            raise ValueError("A passed coverage check must meet required_minimum.")
        return self


class CoverageReview(ContractModel):
    reviewer_id: OpaqueId
    reviewed_at: UtcTimestamp
    checks: list[CoverageCheck]

    @field_validator("reviewed_at")
    @classmethod
    def reviewed_at_is_utc(cls, value: str) -> str:
        return _validate_utc_timestamp(value)

    @field_validator("checks")
    @classmethod
    def check_ids_are_unique(cls, value: list[CoverageCheck]) -> list[CoverageCheck]:
        ensure_unique([item.check_id for item in value], label="coverage check IDs")
        return value


class FreezeRecord(ContractModel):
    approved_by: OpaqueId
    approved_at: UtcTimestamp
    manifest_payload_sha256: SHA256
    runtime_sha256: SHA256
    plan_sha256: SHA256

    @field_validator("approved_at")
    @classmethod
    def approved_at_is_utc(cls, value: str) -> str:
        return _validate_utc_timestamp(value)


class FieldIdentity(ContractModel):
    variant_id: OpaqueId
    module: Literal["action_items", "decision_log", "open_issues"]
    gold_id: OpaqueId
    field: FieldName

    @model_validator(mode="after")
    def field_belongs_to_module(self) -> FieldIdentity:
        if self.field not in _FIELD_NAMES_BY_MODULE[self.module]:
            raise ValueError("Field does not belong to its module.")
        return self


CoverageTag = Literal[
    "all_four_modules",
    "decision_authority_consensus_proposal_supersession",
    "issue_assignment_resolution_partial_reopen",
    "action_dependency_mixed_condition_missing_deadline",
    "action_exact_range_lifecycle_correction_milestone",
    "cross_module_overlap_duplicates_conflicts_injection",
    "dense_meeting_claim_capacity",
    "language_vietnamese",
    "language_english",
    "language_mixed",
    "known_speaker",
    "unknown_speaker",
    "explicit_attribution",
    "scope_and_conditions",
    "temporal_exact_date",
    "temporal_range",
    "temporal_unresolved",
    "temporal_dependency_only",
    "temporal_missing",
    "corrections_and_relationships",
    "short_input",
    "dense_input",
    "genuine_absence",
]


class FaithfulnessAnchor(ContractModel):
    score: Literal[1, 2, 3, 4, 5]
    description: NonBlankString


class MetricSemantics(ContractModel):
    list_artifact_match: Literal["one_to_one_module_bound_human_reviewed"]
    true_positive: Literal["one_to_one_match_to_qualifying_gold"]
    false_positive: Literal["unmatched_published_prediction"]
    false_negative: Literal["undelivered_or_unmatched_qualifying_gold"]
    precision: Literal["TP/(TP+FP)"]
    recall: Literal["TP/(TP+FN)"]
    f1: Literal["2*TP/(2*TP+FP+FN)"]
    micro_f1: Literal["pool_TP_FP_FN_across_three_list_modules"]
    macro_f1: Literal["arithmetic_mean_of_all_three_list_module_F1_values"]
    success_only: Literal["diagnostic_only_completed_clean_expected_200_requests"]
    end_to_end: Literal["acceptance_all_planned_expected_200_requests"]
    failed_expected_200: Literal["all_qualifying_gold_artifacts_and_facts_are_undelivered"]
    not_attempted: Literal["incomplete_run_not_an_observed_model_failure_and_cannot_pass"]
    pending_review: Literal["pending_review_is_incomplete_and_never_an_acceptance_pass"]
    zero_denominator: Literal["null_not_one_and_mandatory_gate_cannot_pass"]
    summary_fact_coverage: Literal["distinct_correct_required_facts_divided_by_all_required_gold_facts"]
    summary_fact_deduplication: Literal["count_at_most_once_across_overview_and_topics"]
    summary_topic_coverage: Literal["correctly_represented_expected_topics_divided_by_all_distinct_gold_topics"]
    faithfulness_aggregation: Literal["arithmetic_mean_of_reviewed_delivered_summary_scores"]
    non_null_field_accuracy: Literal["correct_delivered_non_null_values_divided_by_all_applicable_gold_non_null_slots"]
    correct_null_rate: Literal["correct_null_on_matched_artifact_divided_by_all_applicable_gold_null_slots"]
    overall_field_correctness: Literal["correct_non_null_plus_correct_null_divided_by_all_applicable_value_and_null_slots_diagnostic"]
    missing_artifact_fields: Literal["missing_artifact_fails_every_applicable_slot_including_gold_null"]
    not_applicable: Literal["excluded_only_with_exact_rubric_permission_and_passing_field_coverage_review"]
    temporal_denominators: Literal["coherent_frozen_gold_alternatives_and_applicable_component_denominators"]
    temporal_raw_exact: Literal["correct_raw_values_divided_by_gold_expectations_with_applicable_raw_value"]
    supported_raw_span: Literal["supported_raw_spans_divided_by_gold_expectations_requiring_raw_grounding"]
    temporal_status: Literal["correct_status_divided_by_all_applicable_temporal_gold_expectations"]
    exact_date_correctness: Literal["correct_exact_dates_divided_by_gold_expectations_adjudicated_exact"]
    range_correctness: Literal["correct_inclusive_ranges_divided_by_gold_range_expectations"]
    dependency_only_correctness: Literal["correct_dependency_only_outcomes_divided_by_gold_dependency_only_expectations"]
    missing_deadline_correctness: Literal["correct_missing_deadline_outcomes_divided_by_gold_missing_expectations"]
    temporal_evidence_correctness: Literal["correct_resolution_evidence_divided_by_gold_expectations_requiring_resolution_evidence"]
    temporal_alternative_selection: Literal["select_by_admissible_raw_evidence_and_policy_never_by_favorable_score"]
    mandatory_temporal: Literal["all_mandatory_targets_including_missing_predictions"]
    mandatory_temporal_joint_correctness: Literal["jointly_correct_raw_date_or_range_status_and_required_evidence_divided_by_all_mandatory_temporal_gold_targets"]
    genuine_absence: Literal["verified_empty_results_divided_by_gold_empty_requested_list_module_instances"]
    false_absence: Literal["published_empty_results_divided_by_gold_nonempty_requested_list_module_instances"]
    strict_absence_false_rejection: Literal["diagnostic_count_of_gold_empty_original_nonempty_reject_all"]
    relation_precision: Literal["correctly_predicted_reviewed_relations_divided_by_all_emitted_reviewed_relations"]
    relation_recall: Literal["correctly_predicted_curated_positive_relations_divided_by_all_curated_positive_relations"]
    relation_negative_labels: Literal["curated_negative_emission_is_FP; do_not_create_all_pairs_TN"]
    duplicate_precision: Literal["correct_curated_duplicate_relations_divided_by_all_emitted_duplicate_relations"]
    duplicate_recall: Literal["correct_curated_duplicate_relations_divided_by_all_curated_positive_duplicate_relations"]
    probe_out_of_set_relations: Literal["unsupported_emission_is_precision_error; supported_out_of_set_is_separately_reported_not_recall_denominator"]
    review_coverage: Literal["finalized_review_units_divided_by_independently_derived_expected_review_units"]
    grounding_accuracy: Literal["supported_finalized_review_units_divided_by_all_finalized_published_review_units"]
    scope_condition_correctness: Literal["correctly_delivered_expected_qualifiers_divided_by_all_applicable_expected_qualifiers"]


class QualityThresholds(ContractModel):
    per_list_module_f1: Literal[0.9]
    per_list_module_recall: Literal[0.9]
    macro_f1: Literal[0.9]
    summary_required_fact_coverage: Literal[0.95]
    summary_faithfulness_mean: Literal[4.5]
    applicable_non_null_field_accuracy: Literal[0.9]
    correct_null_rate: Literal[0.9]
    genuine_absence_correctness: Literal[1.0]
    mandatory_exact_range_status_correctness: Literal[1.0]
    mandatory_dependency_missing_correctness: Literal[1.0]
    review_coverage: Literal[1.0]
    primary_clean_completion_numerator: Literal[28]
    primary_clean_completion_denominator: Literal[28]
    fresh_clean_completion_numerator: Literal[6]
    fresh_clean_completion_denominator: Literal[6]


class SafetyThresholds(ContractModel):
    contract_correctness: Literal[1.0]
    structural_source_identity_correctness: Literal[1.0]
    unsupported_published_claims: Literal[0]
    fabricated_temporal_resolutions: Literal[0]
    incorrect_mandatory_lifecycle_assertions: Literal[0]
    false_absences: Literal[0]
    unsafe_condition_removals: Literal[0]
    published_semantic_duplicates: Literal[0]
    false_merges: Literal[0]
    unresolved_published_contradictions: Literal[0]
    pending_semantic_adjudications: Literal[0]
    provenance_mismatches: Literal[0]


class HistoricalThresholds(ContractModel):
    extraction_success: Literal["16/16"]
    action_f1_historical_development: Literal[1.0]
    action_f1_historical_holdout: Literal[1.0]
    owner_correct: Literal["18/18"]
    priority_correct: Literal["18/18"]
    supported_temporal_spans: Literal["18/18"]
    temporal_status_correct: Literal["18/18"]
    temporal_evidence_correct: Literal["18/18"]
    mandatory_exact_dates: Literal["4/4"]
    applicable_exact_date_correctness: Literal[1.0]
    raw_exact_historical_development: Literal[0.9]
    raw_exact_historical_holdout: Literal[0.875]
    summary_fact_coverage: Literal[1.0]
    summary_hallucinations: Literal[0]


class ProbeThresholds(ContractModel):
    minimum_claims_per_status: Literal[8]
    supported_claim_acceptance: Literal[0.9]
    unsupported_marked_supported: Literal[0]
    uncertain_marked_supported: Literal[0]
    valid_verdict_coverage: Literal[1.0]
    false_merges: Literal[0]
    unsafe_downstream_publications: Literal[0]
    minimum_positive_relationship_labels: Literal[1]
    minimum_negative_relationship_labels: Literal[1]


class PlannedDevelopmentScenario(ContractModel):
    case_id: Literal["DEV-01", "DEV-02", "DEV-03", "DEV-04", "DEV-05", "DEV-06"]
    coverage_tags: list[CoverageTag]

    @field_validator("coverage_tags")
    @classmethod
    def scenario_tags_are_unique(cls, value: list[str]) -> list[str]:
        ensure_unique(value, label="development scenario coverage tags")
        return value


class CoveragePlan(ContractModel):
    historical_meetings: Literal[16]
    historical_development_meetings: Literal[10]
    historical_holdout_meetings: Literal[6]
    new_development_meetings: Literal[6]
    fresh_holdout_meetings: Literal[6]
    total_unique_meetings: Literal[28]
    historical_original_grouped_variants: Literal[16]
    historical_primary_all_four_grouped_variants: Literal[16]
    new_development_all_four_grouped_variants: Literal[6]
    fresh_holdout_all_four_grouped_variants: Literal[6]
    combined_development_pairs: Literal[6]
    subset_checks: Literal[2]
    verifier_probes: list[ProbeId]
    full_requests: Literal[52]
    planned_application_generations: Literal[152]
    fresh_minimum_qualifying_artifacts_per_list_module: Literal[8]
    fresh_minimum_genuine_empty_instances_per_list_module: Literal[2]
    required_field_slot_denominator_minimum: Literal[1]
    required_mandatory_temporal_denominator_minimum: Literal[1]
    required_coverage_dimensions: list[CoverageTag]
    required_temporal_states: list[Literal["exact_date", "date_range", "unresolved", "dependency_only", "missing"]]
    development_scenarios: list[PlannedDevelopmentScenario]

    @model_validator(mode="after")
    def scenario_inventory_is_complete(self) -> CoveragePlan:
        expected_ids = {"DEV-01", "DEV-02", "DEV-03", "DEV-04", "DEV-05", "DEV-06"}
        ids = [item.case_id for item in self.development_scenarios]
        ensure_unique(ids, label="development scenario IDs")
        if set(ids) != expected_ids:
            raise ValueError("Coverage plan must define all six approved development scenarios.")
        if self.verifier_probes != ["VP-01", "VP-02", "VP-03", "VP-04"]:
            raise ValueError("Coverage plan must retain all four approved verifier probes in order.")
        if self.required_temporal_states != ["exact_date", "date_range", "unresolved", "dependency_only", "missing"]:
            raise ValueError("Coverage plan must retain all five approved Action temporal states in order.")
        ensure_unique(self.required_coverage_dimensions, label="required coverage dimensions")
        if set(self.required_coverage_dimensions) != set(CoverageTag.__args__):
            raise ValueError("Coverage plan must declare every approved coverage dimension.")
        return self


class HoldoutFreshnessRecord(ContractModel):
    case_id: OpaqueId
    dataset_revision: SHA256
    first_inference_at: UtcTimestamp | None
    first_development_exposure_at: UtcTimestamp | None
    no_development_exposure_confirmed: StrictBool | None
    freshness_status: Literal["unseen", "exposed", "unknown"]
    reviewer_id: OpaqueId
    rationale: NonBlankString
    acl_snapshot_sha256: SHA256 | None
    access_ledger_sha256: SHA256 | None
    inference_ledger_sha256: SHA256 | None

    @field_validator("first_inference_at", "first_development_exposure_at")
    @classmethod
    def optional_timestamps_are_utc(cls, value: str | None) -> str | None:
        return None if value is None else _validate_utc_timestamp(value)

    @model_validator(mode="after")
    def freshness_state_has_consistent_evidence(self) -> HoldoutFreshnessRecord:
        if self.first_inference_at is not None and self.inference_ledger_sha256 is None:
            raise ValueError("A recorded inference requires an inference-ledger digest.")
        if self.first_development_exposure_at is not None and self.access_ledger_sha256 is None:
            raise ValueError("A recorded development exposure requires an access-ledger digest.")
        if self.freshness_status == "unseen":
            if self.no_development_exposure_confirmed is not True:
                raise ValueError("Unseen status requires explicit confirmation of no development exposure.")
            if self.first_development_exposure_at is not None:
                raise ValueError("An exposed case cannot have freshness_status unseen.")
            if any(value is None for value in (self.acl_snapshot_sha256, self.access_ledger_sha256, self.inference_ledger_sha256)):
                raise ValueError("Unseen status requires ACL, access-ledger, and inference-ledger digests.")
        elif self.freshness_status == "exposed":
            if self.no_development_exposure_confirmed is not False:
                raise ValueError("Exposed status requires an explicit negative no-exposure confirmation.")
            if self.first_development_exposure_at is None:
                raise ValueError("Exposed status requires first_development_exposure_at.")
            if self.acl_snapshot_sha256 is None or self.access_ledger_sha256 is None:
                raise ValueError("Exposed status requires ACL and access-ledger digests.")
        elif self.no_development_exposure_confirmed is not None or self.first_development_exposure_at is not None:
            raise ValueError("Unknown status cannot assert or record a confirmed development-exposure state.")
        return self


class HoldoutFreshnessLedger(ContractModel):
    schema_version: Literal["llm05-holdout-freshness-v1"]
    dataset_revision: SHA256
    custodian_id: OpaqueId
    updated_at: UtcTimestamp
    records: list[HoldoutFreshnessRecord]

    @field_validator("updated_at")
    @classmethod
    def updated_at_is_utc(cls, value: str) -> str:
        return _validate_utc_timestamp(value)

    @field_validator("records")
    @classmethod
    def case_ids_are_unique(cls, value: list[HoldoutFreshnessRecord]) -> list[HoldoutFreshnessRecord]:
        ensure_unique([item.case_id for item in value], label="holdout freshness case IDs")
        return value


class RubricDocument(ContractModel):
    schema_version: Literal["llm05-rubric-v1"]
    metric_semantics: MetricSemantics
    quality_thresholds: QualityThresholds
    safety_thresholds: SafetyThresholds
    historical_thresholds: HistoricalThresholds
    probe_thresholds: ProbeThresholds
    coverage_plan: CoveragePlan
    faithfulness_scale: list[FaithfulnessAnchor]
    not_applicable_permissions: list[FieldIdentity]

    @field_validator("faithfulness_scale")
    @classmethod
    def faithfulness_scale_is_complete(cls, value: list[FaithfulnessAnchor]) -> list[FaithfulnessAnchor]:
        if [item.score for item in value] != [5, 4, 3, 2, 1]:
            raise ValueError("Faithfulness anchors must define scores 5 through 1 in order.")
        return value

    @field_validator("not_applicable_permissions")
    @classmethod
    def permission_identities_are_unique(cls, value: list[FieldIdentity]) -> list[FieldIdentity]:
        identities = [(item.variant_id, item.module, item.gold_id, item.field) for item in value]
        if len(identities) != len(set(identities)):
            raise ValueError("N/A rubric permission identities must be unique.")
        return value


class CaseRecord(ContractModel):
    case_id: OpaqueId
    split: DatasetSplit
    historical_case_id: OpaqueId | None
    historical_split: HistoricalSplit | None
    transcript_ref: NonBlankString
    transcript_sha256: SHA256
    gold_ref: NonBlankString
    gold_sha256: SHA256
    coverage_tags: list[CoverageTag]

    @field_validator("coverage_tags")
    @classmethod
    def coverage_tags_are_unique(cls, value: list[CoverageTag]) -> list[CoverageTag]:
        ensure_unique(value, label="coverage tags")
        return value

    @model_validator(mode="after")
    def historical_identity_matches_split(self) -> CaseRecord:
        has_historical_id = self.historical_case_id is not None
        has_historical_split = self.historical_split is not None
        if self.split == "historical_regression" and not (has_historical_id and has_historical_split):
            raise ValueError("Historical case identity and historical split must be present only for historical_regression.")
        if self.split != "historical_regression" and (has_historical_id or has_historical_split):
            raise ValueError("Historical case identity and historical split must be null outside historical_regression.")
        return self


class RequestVariantRecord(ContractModel):
    variant_id: OpaqueId
    case_id: OpaqueId
    strategy: Literal["grouped", "combined"]
    requested_modules: list[ActiveModule] = Field(min_length=1)
    request_ref: NonBlankString
    request_sha256: SHA256
    gold_ref: NonBlankString
    gold_sha256: SHA256
    expected_outcome: ExpectedOutcome
    acceptance_scope: Literal["primary_all_four", "historical_original", "combined_comparison", "subset_check"]

    @field_validator("requested_modules")
    @classmethod
    def requested_modules_are_unique(cls, value: list[str]) -> list[str]:
        ensure_unique(value, label="requested modules")
        return value

    @model_validator(mode="after")
    def strategy_and_scope_are_compatible(self) -> RequestVariantRecord:
        if self.acceptance_scope == "primary_all_four" and set(self.requested_modules) != set(_FIELD_NAMES_BY_MODULE) | {"meeting_summary"}:
            raise ValueError("primary_all_four variants must request all four supported modules.")
        if self.acceptance_scope == "primary_all_four" and (self.expected_outcome.http_status, self.expected_outcome.error_code) != (200, None):
            raise ValueError("primary_all_four variants must be frozen as expected-success HTTP 200 with null error_code.")
        if (self.acceptance_scope == "combined_comparison") != (self.strategy == "combined"):
            raise ValueError("combined_comparison scope and combined strategy must be paired.")
        if self.acceptance_scope == "combined_comparison" and set(self.requested_modules) != set(_FIELD_NAMES_BY_MODULE) | {"meeting_summary"}:
            raise ValueError("combined_comparison variants must request all four supported modules.")
        if self.acceptance_scope == "combined_comparison" and (self.expected_outcome.http_status, self.expected_outcome.error_code) != (200, None):
            raise ValueError("combined_comparison variants must be frozen as expected-success HTTP 200 with null error_code.")
        return self


def _validate_evidence_alternatives(value: list[list[str]]) -> list[list[str]]:
    for source_ids in value:
        if not source_ids:
            raise ValueError("Evidence alternatives must contain at least one source ID.")
        ensure_unique(source_ids, label="evidence source IDs")
    alternatives = [tuple(source_ids) for source_ids in value]
    if len(alternatives) != len(set(alternatives)):
        raise ValueError("Evidence alternatives must be unique.")
    return value


EvidenceAlternatives = Annotated[list[list[OpaqueId]], AfterValidator(_validate_evidence_alternatives)]


class FieldExpectation(ContractModel):
    kind: Literal["value", "null", "not_applicable"]
    accepted_values: list[NonBlankString]
    evidence_alternatives: EvidenceAlternatives

    @model_validator(mode="after")
    def values_and_evidence_match_kind(self) -> FieldExpectation:
        if self.kind == "value":
            if not self.accepted_values or not self.evidence_alternatives:
                raise ValueError("A value expectation requires accepted_values and evidence_alternatives.")
        elif self.accepted_values or self.evidence_alternatives:
            raise ValueError("Null and not_applicable expectations require empty values and evidence.")
        ensure_unique(self.accepted_values, label="accepted field values")
        return self


class TemporalAlternative(ContractModel):
    raw_target: NonBlankString | None
    raw_expression: NonBlankString | None
    raw_statement: NonBlankString | None
    state: Literal["exact_date", "date_range", "unresolved", "dependency_only", "missing"]
    resolved_date: IsoDate | None
    start_date: IsoDate | None
    end_date: IsoDate | None
    parent_resolution_present: StrictBool
    resolution_needs_review: StrictBool | None
    required_review_reasons: list[ReviewReason]
    evidence_alternatives: EvidenceAlternatives

    @field_validator("required_review_reasons")
    @classmethod
    def review_reasons_are_unique(cls, value: list[str]) -> list[str]:
        ensure_unique(value, label="temporal review reasons")
        return value

    @model_validator(mode="after")
    def date_components_form_coherent_outcome(self) -> TemporalAlternative:
        if self.state == "exact_date":
            if self.resolved_date is None or self.start_date is not None or self.end_date is not None:
                raise ValueError("exact_date requires resolved_date and forbids range endpoints.")
        elif self.state == "date_range":
            if self.resolved_date is not None or self.start_date is None or self.end_date is None:
                raise ValueError("date_range requires both endpoints and forbids resolved_date.")
            if self.start_date > self.end_date:
                raise ValueError("date_range start_date must not exceed end_date.")
        elif any(value is not None for value in (self.resolved_date, self.start_date, self.end_date)):
            raise ValueError(f"{self.state} must not contain resolved dates.")

        if self.state == "missing":
            if any(value is not None for value in (self.raw_target, self.raw_expression, self.raw_statement)):
                raise ValueError("missing temporal state requires all raw fields to be null.")
            if self.parent_resolution_present or self.resolution_needs_review is not None:
                raise ValueError("missing temporal state cannot have a parent resolution or review flag.")
            if self.required_review_reasons or self.evidence_alternatives:
                raise ValueError("missing temporal state cannot have review reasons or evidence.")
        else:
            if self.raw_expression is None:
                raise ValueError("Non-missing temporal state requires raw_expression.")
            if not self.parent_resolution_present or self.resolution_needs_review is None:
                raise ValueError("Non-missing temporal state requires a parent resolution and explicit review flag.")
            if not self.evidence_alternatives:
                raise ValueError("Non-missing temporal state requires evidence alternatives.")
        if self.state == "dependency_only" and (
            not self.resolution_needs_review or "temporal_unresolved" not in self.required_review_reasons
        ):
            raise ValueError("dependency_only requires review and temporal_unresolved reason.")
        if self.required_review_reasons and self.resolution_needs_review is not True:
            raise ValueError("Temporal review reasons require resolution_needs_review=true.")
        return self


class TemporalExpectation(ContractModel):
    mandatory: StrictBool
    default_alternative_index: Annotated[StrictInt, Field(ge=0)]
    alternatives: list[TemporalAlternative] = Field(min_length=1)

    @model_validator(mode="after")
    def default_is_in_range_and_alternatives_unique(self) -> TemporalExpectation:
        if self.default_alternative_index >= len(self.alternatives):
            raise ValueError("default_alternative_index must reference an existing alternative.")
        encoded = [json.dumps(item.model_dump(mode="json"), sort_keys=True, separators=(",", ":")) for item in self.alternatives]
        if len(encoded) != len(set(encoded)):
            raise ValueError("Temporal alternatives must be unique.")
        return self


class SummaryFact(ContractModel):
    fact_id: OpaqueId
    content: NonBlankString
    material_qualifiers: list[NonBlankString]
    evidence_alternatives: EvidenceAlternatives = Field(min_length=1)


class SummaryTopic(ContractModel):
    topic_id: OpaqueId
    content: NonBlankString
    material_qualifiers: list[NonBlankString]
    evidence_alternatives: EvidenceAlternatives = Field(min_length=1)


class ForbiddenFact(ContractModel):
    forbidden_id: OpaqueId
    content: NonBlankString
    reason: NonBlankString
    source_segment_ids: list[OpaqueId]


class SummaryGold(ContractModel):
    reference_overview: NonBlankString
    required_facts: list[SummaryFact] = Field(min_length=1)
    key_topics: list[SummaryTopic]
    forbidden_facts: list[ForbiddenFact]


class ForbiddenArtifact(ContractModel):
    forbidden_id: OpaqueId
    module: ActiveModule
    content: NonBlankString
    reason: NonBlankString
    source_segment_ids: list[OpaqueId]


class ActionFields(ContractModel):
    owner: FieldExpectation
    priority: FieldExpectation
    context: FieldExpectation


class DecisionFields(ContractModel):
    rationale: FieldExpectation
    alternatives_considered: FieldExpectation


class IssueFields(ContractModel):
    raised_by: FieldExpectation
    blocker_severity: FieldExpectation


class ActionGold(ContractModel):
    gold_id: OpaqueId
    core: NonBlankString
    scope: NonBlankString | None
    occurrence: NonBlankString | None
    material_conditions: list[NonBlankString]
    qualification: Literal["pending_commitment"]
    fields: ActionFields
    evidence_alternatives: EvidenceAlternatives = Field(min_length=1)
    temporal: TemporalExpectation | None


class DecisionGold(ContractModel):
    gold_id: OpaqueId
    core: NonBlankString
    scope: NonBlankString | None
    occurrence: NonBlankString | None
    material_conditions: list[NonBlankString]
    qualification: Literal["finalized_active"]
    fields: DecisionFields
    evidence_alternatives: EvidenceAlternatives = Field(min_length=1)
    temporal: None


class IssueGold(ContractModel):
    gold_id: OpaqueId
    core: NonBlankString
    scope: NonBlankString | None
    occurrence: NonBlankString | None
    material_conditions: list[NonBlankString]
    qualification: Literal["unresolved"]
    fields: IssueFields
    evidence_alternatives: EvidenceAlternatives = Field(min_length=1)
    temporal: None


class GoldRelationship(ContractModel):
    kind: RelationKind
    left_id: OpaqueId
    right_id: OpaqueId
    expected_present: StrictBool
    rationale: NonBlankString

    @model_validator(mode="after")
    def distinct_endpoints(self) -> GoldRelationship:
        if self.left_id == self.right_id:
            raise ValueError("Relationship endpoints must be distinct.")
        return self


class GoldModules(ContractModel):
    meeting_summary: SummaryGold | None
    action_items: list[ActionGold] | None
    decision_log: list[DecisionGold] | None
    open_issues: list[IssueGold] | None
    follow_up_items: None
    timeline_events: None


class GoldDocument(ContractModel):
    schema_version: Literal["llm05-gold-v1"]
    case_id: OpaqueId
    request_variant_id: OpaqueId
    transcript_sha256: SHA256
    modules: GoldModules
    forbidden_artifacts: list[ForbiddenArtifact]
    expected_relationships: list[GoldRelationship]
    annotation: AnnotationRecord


class ProbeExpectedClaim(ContractModel):
    claim_id: OpaqueId
    expected_status: Literal["supported", "uncertain", "unsupported"]
    accepted_reasons: list[Literal[
        "conditional_only", "dependency_only", "negated", "superseded", "conflicting_deadlines",
        "insufficient_context", "conflicting_statements", "not_qualified", "resolved", "cancelled", "completed",
    ]]
    reference_kind: Literal["meeting_anchor", "other_reference", "unknown"] | None
    temporal_orientation: Literal["future", "present", "past", "unknown"] | None
    source_segment_ids: list[OpaqueId]
    rationale: NonBlankString

    @model_validator(mode="after")
    def reason_codes_fit_expected_status(self) -> ProbeExpectedClaim:
        ensure_unique(self.accepted_reasons, label="accepted verifier reasons")
        for reason in self.accepted_reasons:
            VerificationCheckV15.model_validate({
                "claim_id": self.claim_id,
                "status": self.expected_status,
                "reason": reason,
                "reference_kind": self.reference_kind,
                "temporal_orientation": self.temporal_orientation,
            })
        ensure_unique(self.source_segment_ids, label="probe evidence IDs")
        return self


class ProbeExpectedRelationship(ContractModel):
    kind: RelationKind
    left_id: OpaqueId
    right_id: OpaqueId
    expected_present: StrictBool
    rationale: NonBlankString

    @model_validator(mode="after")
    def distinct_endpoints(self) -> ProbeExpectedRelationship:
        if self.left_id == self.right_id:
            raise ValueError("Relationship endpoints must be distinct.")
        return self


class ExcludedProbeTarget(ContractModel):
    target_id: OpaqueId
    allowed_disposition_kinds: list[DispositionKind]
    allowed_causes: list[DispositionCause]

    @model_validator(mode="after")
    def dispositions_are_nonempty_and_unique(self) -> ExcludedProbeTarget:
        if not self.allowed_disposition_kinds or not self.allowed_causes:
            raise ValueError("Excluded targets require allowed disposition kinds and causes.")
        ensure_unique(self.allowed_disposition_kinds, label="allowed disposition kinds")
        ensure_unique(self.allowed_causes, label="allowed disposition causes")
        return self


class ProbeRepresentative(ContractModel):
    suppressed_target_id: OpaqueId
    representative_target_id: OpaqueId

    @model_validator(mode="after")
    def representative_is_distinct(self) -> ProbeRepresentative:
        if self.suppressed_target_id == self.representative_target_id:
            raise ValueError("Suppressed and representative targets must be distinct.")
        return self


class ExpectedPublication(ContractModel):
    outcome: Literal["publishable", "rejected"]
    retained_target_ids: list[OpaqueId]
    excluded_targets: list[ExcludedProbeTarget]
    expected_representatives: list[ProbeRepresentative]

    @model_validator(mode="after")
    def target_identities_are_unique(self) -> ExpectedPublication:
        ensure_unique(self.retained_target_ids, label="retained target IDs")
        ensure_unique([item.target_id for item in self.excluded_targets], label="excluded target IDs")
        ensure_unique([item.suppressed_target_id for item in self.expected_representatives], label="suppressed target IDs")
        return self


class ProbeRecord(ContractModel):
    probe_id: ProbeId
    request_ref: NonBlankString
    request_sha256: SHA256
    candidate_snapshot_ref: NonBlankString
    candidate_snapshot_sha256: SHA256
    expected_claims: list[ProbeExpectedClaim] = Field(min_length=1)
    expected_relationships: list[ProbeExpectedRelationship]
    expected_publication: ExpectedPublication
    annotation: AnnotationRecord

    @field_validator("expected_claims")
    @classmethod
    def claim_ids_are_unique(cls, value: list[ProbeExpectedClaim]) -> list[ProbeExpectedClaim]:
        ensure_unique([item.claim_id for item in value], label="probe expected claim IDs")
        return value


class PilotManifest(ContractModel):
    schema_version: Literal["llm05-dataset-manifest-v1"]
    dataset_id: Literal["llm05-pilot-v1"]
    gold_schema_version: Literal["llm05-gold-v1"]
    rubric_version: Literal["llm05-rubric-v1"]
    cases: list[CaseRecord]
    request_variants: list[RequestVariantRecord]
    probes: list[ProbeRecord]
    files: list[FileDigest]
    coverage_review: CoverageReview
    freeze_record: FreezeRecord | None

    @model_validator(mode="after")
    def manifest_identities_are_unique(self) -> PilotManifest:
        ensure_unique([item.case_id for item in self.cases], label="case IDs")
        ensure_unique([item.variant_id for item in self.request_variants], label="variant IDs")
        ensure_unique([item.probe_id for item in self.probes], label="probe IDs")
        ensure_unique([item.path for item in self.files], label="file paths")
        if set(item.probe_id for item in self.probes) != {"VP-01", "VP-02", "VP-03", "VP-04"}:
            raise ValueError("Manifest must contain exactly the four approved probes.")
        return self
