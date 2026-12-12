from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.candidates import FourModuleCandidate
from app.schemas.request import ExtractionRequest
from evaluation.loader import DATASET_DIR, DatasetLoadResult, load_versioned_dataset
from llm05_fixtures import create_dataset, refresh_digests, write_manifest
from evaluation.llm05_loader import LLM05DatasetLoadResult
from evaluation.llm05_schemas import HoldoutFreshnessLedger, HoldoutFreshnessRecord, PilotManifest, ProbeRecord, RequestVariantRecord
from evaluation.llm05_validation import resolve_dataset_path, validate_combined_pairs, validate_holdout_freshness, validate_probe


@pytest.fixture
def pilot_dataset(tmp_path: Path) -> Path:
    return create_dataset(tmp_path / "llm05-pilot-v1")


def _mutate_manifest(root: Path, mutate) -> None:
    manifest_path = root / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mutate(manifest)
    write_manifest(root, manifest)
    refresh_digests(root)


def _probe_claim(claim_id: str, source_segment_ids: list[str] | None = None) -> dict[str, object]:
    return {
        "claim_id": claim_id,
        "expected_status": "supported",
        "accepted_reasons": [],
        "reference_kind": None,
        "temporal_orientation": None,
        "source_segment_ids": source_segment_ids or [],
        "rationale": f"Independent fixture label for {claim_id}.",
    }


def _validate_probe_inventory(
    probe,
    *,
    requested_modules: list[str],
    candidate_data: dict[str, object],
    claim_specs: list[tuple[str, list[str]]],
    retained_target_ids: list[str],
):
    request_data = probe.request.model_dump(mode="json")
    request_data["extraction"]["requested_modules"] = requested_modules
    request = ExtractionRequest.model_validate(request_data)
    candidate = FourModuleCandidate.model_validate(candidate_data)
    record_data = probe.record.model_dump(mode="json")
    record_data["expected_claims"] = [_probe_claim(claim_id, evidence) for claim_id, evidence in claim_specs]
    record_data["expected_relationships"] = []
    record_data["expected_publication"] = {
        "outcome": "publishable",
        "retained_target_ids": retained_target_ids,
        "excluded_targets": [],
        "expected_representatives": [],
    }
    record = ProbeRecord.model_validate(record_data)
    return validate_probe(record, request, candidate, probe_id=record.probe_id)


def test_version_dispatch_loads_four_modules_and_genuine_absence(pilot_dataset: Path) -> None:
    result = load_versioned_dataset(pilot_dataset)

    assert isinstance(result, LLM05DatasetLoadResult)
    assert result.valid
    assert result.manifest.schema_version == "llm05-dataset-manifest-v1"
    full = result.variant("variant-1")
    assert full is not None
    assert full.gold.modules.meeting_summary is not None
    assert len(full.gold.modules.action_items) == 1
    assert len(full.gold.modules.decision_log) == 1
    assert len(full.gold.modules.open_issues) == 1
    assert full.gold.modules.follow_up_items is None
    assert full.gold.modules.timeline_events is None
    assert len(full.gold.modules.action_items[0].temporal.alternatives) == 2
    empty = result.variant("variant-2")
    assert empty is not None
    assert empty.gold.modules.action_items == []


def test_populated_probe_uses_canonical_decision_issue_inventory_and_targets(pilot_dataset: Path) -> None:
    result = load_versioned_dataset(pilot_dataset)

    assert result.valid
    probe = result.probes[0].record
    claim_ids = {item.claim_id for item in probe.expected_claims}
    assert {"decisions[0].decision", "decisions[0].active_state", "issues[0].issue_or_question", "issues[0].unresolved_state"} <= claim_ids
    assert not any(item.startswith(("decision_log[", "open_issues[")) for item in claim_ids)
    assert "decisions.absence" not in claim_ids
    assert "issues.absence" not in claim_ids
    assert {"decisions[0]", "issues[0]"} <= set(probe.expected_publication.retained_target_ids)


def test_requested_empty_decision_and_issue_arrays_have_absence_claims_and_targets(pilot_dataset: Path) -> None:
    result = load_versioned_dataset(pilot_dataset)
    assert result.valid
    probe = result.probes[0]

    issues = _validate_probe_inventory(
        probe,
        requested_modules=["decision_log", "open_issues"],
        candidate_data={"meeting_summary": None, "action_items": None, "decision_log": [], "open_issues": []},
        claim_specs=[("decisions.absence", []), ("issues.absence", [])],
        retained_target_ids=["decisions", "issues"],
    )

    assert not issues


@pytest.mark.parametrize(
    "decision_log,claim_ids,artifact_targets,absence_targets,probe_targets",
    [
        ([{"decision": "Use PostgreSQL", "rationale": "Meets storage needs", "alternatives_considered": "MariaDB", "source_segment_ids": ["seg-d1"]}],
         {"decisions[0].decision", "decisions[0].active_state", "decisions[0].rationale", "decisions[0].alternatives_considered"},
         {"decisions[0]"}, set(), {"decisions[0]"}),
        ([], {"decisions.absence"}, set(), {"decisions"}, {"decisions"}),
    ],
    ids=["populated", "strict-absence"],
)
def test_pipeline_decision_inventory_matches_independent_probe_inventory(
    decision_log, claim_ids, artifact_targets, absence_targets, probe_targets
) -> None:
    from app.schemas.candidates import GroupACandidate
    from app.services.grouped_aggregation import GroupedSourceAggregator
    from app.services.grouped_planning import GroupedExtractionPlan
    from app.services.grouped_source_validation import GroupedSourceValidator
    from evaluation.llm05_validation import _candidate_claim_ids, _candidate_target_ids

    request_data = json.loads((Path(__file__).parents[1] / "fixtures/requests/decision_only_request.json").read_text())
    request = ExtractionRequest.model_validate(request_data)
    plan = GroupedExtractionPlan.prepare(request)
    candidate_data = {"decision_log": decision_log, "open_issues": None, "action_items": None}
    candidate = GroupACandidate.model_validate(candidate_data)
    validated = GroupedSourceValidator().validate(plan, "group_a", candidate)
    state = GroupedSourceAggregator().aggregate(plan, validated, None)
    probe_candidate = FourModuleCandidate.model_validate({
        "meeting_summary": None,
        "action_items": None,
        "decision_log": decision_log,
        "open_issues": None,
    })

    assert {claim.claim_id for claim in state.claims} == claim_ids
    assert set(state.original_targets) == artifact_targets
    assert {claim.target_id for claim in state.claims if claim.claim_type == "absence"} == absence_targets
    assert claim_ids == _candidate_claim_ids(probe_candidate, {"decision_log"})
    assert probe_targets == _candidate_target_ids(probe_candidate, {"decision_log"})
    assert artifact_targets | absence_targets == probe_targets


def test_unrequested_decision_and_issue_modules_do_not_create_absence_inventory(pilot_dataset: Path) -> None:
    result = load_versioned_dataset(pilot_dataset)
    assert result.valid
    probe = result.probes[0]
    candidate_data = probe.candidate_snapshot.model_dump(mode="json")
    candidate_data.update(action_items=None, decision_log=None, open_issues=None)

    issues = _validate_probe_inventory(
        probe,
        requested_modules=["meeting_summary"],
        candidate_data=candidate_data,
        claim_specs=[("summary.overview", ["seg-001"])],
        retained_target_ids=["summary"],
    )

    assert not issues

    # Even an invalid non-null array for an unrequested module must not be
    # reinterpreted as genuine absence; the request mask still fails closed.
    candidate_data.update(decision_log=[], open_issues=[])
    issues = _validate_probe_inventory(
        probe,
        requested_modules=["meeting_summary"],
        candidate_data=candidate_data,
        claim_specs=[("summary.overview", ["seg-001"])],
        retained_target_ids=["summary", "decisions", "issues"],
    )
    codes = {issue.code for issue in issues}
    assert "probe_mask_invalid" in codes
    assert "probe_claims_invalid" not in codes
    assert "probe_publication_invalid" in codes


@pytest.mark.parametrize(
    "mutate",
    [
        lambda probe: next(item for item in probe["expected_claims"] if item["claim_id"] == "decisions[0].decision").update(claim_id="decision_log[0].decision"),
        lambda probe: probe["expected_claims"].__setitem__(slice(None), [item for item in probe["expected_claims"] if item["claim_id"] != "decisions[0].active_state"]),
        lambda probe: probe["expected_claims"].__setitem__(slice(None), [item for item in probe["expected_claims"] if item["claim_id"] != "issues[0].unresolved_state"]),
    ],
    ids=["noncanonical-decision-id", "missing-active-state", "missing-unresolved-state"],
)
def test_probe_rejects_incorrect_or_incomplete_decision_issue_claim_inventories(pilot_dataset: Path, mutate) -> None:
    _mutate_manifest(pilot_dataset, lambda manifest: mutate(manifest["probes"][0]))

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "probe_claims_invalid" for issue in result.issues)


@pytest.mark.parametrize(
    "old_target,canonical_target",
    [("decision_log[0]", "decisions[0]"), ("open_issues[0]", "issues[0]")],
)
def test_probe_rejects_noncanonical_decision_issue_target_ids(pilot_dataset: Path, old_target: str, canonical_target: str) -> None:
    def mutate(manifest):
        targets = manifest["probes"][0]["expected_publication"]["retained_target_ids"]
        targets[targets.index(canonical_target)] = old_target

    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "probe_publication_invalid" for issue in result.issues)


def test_version_dispatch_keeps_historical_result_and_count(pilot_dataset: Path) -> None:
    result = load_versioned_dataset(DATASET_DIR)

    assert isinstance(result, DatasetLoadResult)
    assert result.valid
    assert len(result.cases) == 16


def test_historical_meeting_can_have_a_separate_primary_all_four_variant(pilot_dataset: Path) -> None:
    def mutate(manifest):
        manifest["cases"][0].update(
            split="historical_regression",
            historical_case_id="case-001",
            historical_split="development",
        )

    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert result.valid
    assert result.variant("variant-1").record.acceptance_scope == "primary_all_four"


def test_duplicate_manifest_keys_are_rejected(pilot_dataset: Path) -> None:
    path = pilot_dataset / "dataset-manifest.json"
    path.write_text('{"schema_version":"llm05-dataset-manifest-v1","schema_version":"llm05-dataset-manifest-v1"}', encoding="utf-8")

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "manifest_invalid" for issue in result.issues)


def test_duplicate_nested_gold_keys_are_rejected(pilot_dataset: Path) -> None:
    gold_path = pilot_dataset / "cases/DEV-01/gold.json"
    gold_path.write_text('{"schema_version":"llm05-gold-v1","schema_version":"llm05-gold-v1"}', encoding="utf-8")

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "gold_invalid" and "Duplicate JSON object key" in issue.message for issue in result.issues)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda manifest: manifest.update(unexpected=True),
        lambda manifest: manifest.pop("freeze_record"),
        lambda manifest: manifest["coverage_review"]["checks"][0]["scope"].pop("split"),
    ],
    ids=["extra-manifest-key", "missing-required-nullable-key", "missing-scope-nullable-key"],
)
def test_manifest_schema_rejects_extra_and_missing_keys(pilot_dataset: Path, mutate) -> None:
    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "manifest_invalid" for issue in result.issues)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda gold: gold.update(unexpected=True),
        lambda gold: gold["modules"]["action_items"][0]["temporal"]["alternatives"][0].pop("raw_target"),
    ],
    ids=["extra-gold-key", "missing-required-nullable-key"],
)
def test_gold_schema_rejects_extra_and_missing_keys(pilot_dataset: Path, mutate) -> None:
    gold_path = pilot_dataset / "cases/DEV-01/gold.json"
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    mutate(gold)
    gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "gold_invalid" for issue in result.issues)


def test_not_applicable_requires_rubric_permission_and_field_coverage(pilot_dataset: Path) -> None:
    rubric_path = pilot_dataset / "rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["not_applicable_permissions"] = []
    rubric_path.write_text(json.dumps(rubric, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any("not_applicable" in issue.message for issue in result.issues)


def test_rubric_rejects_unapproved_threshold_changes(pilot_dataset: Path) -> None:
    rubric_path = pilot_dataset / "rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["quality_thresholds"]["per_list_module_f1"] = 0.89
    rubric_path.write_text(json.dumps(rubric, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "rubric_invalid" for issue in result.issues)


@pytest.mark.parametrize(
    "requested_modules,expected_outcome",
    [
        (["action_items"], {"http_status": 200, "error_code": None}),
        (["meeting_summary", "action_items", "decision_log", "open_issues"], {"http_status": 502, "error_code": "PROVIDER_FAILURE"}),
    ],
    ids=["must-request-all-four", "must-expect-success"],
)
def test_combined_comparison_is_all_four_expected_success(requested_modules, expected_outcome) -> None:
    with pytest.raises(ValueError, match="combined_comparison"):
        RequestVariantRecord.model_validate({
            "variant_id": "combined-1",
            "case_id": "DEV-01",
            "strategy": "combined",
            "requested_modules": requested_modules,
            "request_ref": "request.json",
            "request_sha256": "a" * 64,
            "gold_ref": "gold.json",
            "gold_sha256": "b" * 64,
            "expected_outcome": expected_outcome,
            "acceptance_scope": "combined_comparison",
        })


def test_coverage_observed_counts_are_derived_from_loaded_records(pilot_dataset: Path) -> None:
    def mutate(manifest):
        manifest["coverage_review"]["checks"][0]["observed_count"] = 99

    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "coverage_count_mismatch" for issue in result.issues)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda manifest: manifest["coverage_review"]["checks"].pop(),
        lambda manifest: manifest["coverage_review"]["checks"][1].update(status="pending"),
        lambda manifest: manifest["coverage_review"]["checks"][1].update(required_minimum=0),
        lambda manifest: manifest["coverage_review"]["checks"][1]["scope"].update(variant_id="variant-2"),
        lambda manifest: manifest["coverage_review"]["checks"][1]["scope"].update(module="action_items"),
    ],
    ids=["missing-review", "pending-review", "zero-required-minimum", "wrong-variant", "wrong-module"],
)
def test_not_applicable_requires_matching_passing_field_coverage(pilot_dataset: Path, mutate) -> None:
    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code in {"gold_invalid", "coverage_reference_invalid", "coverage_minimum_invalid", "manifest_invalid"} for issue in result.issues)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda manifest: manifest["request_variants"][0].update(case_id="unknown-case"),
        lambda manifest: manifest["request_variants"][0]["requested_modules"].remove("open_issues"),
        lambda manifest: manifest["probes"][0]["expected_claims"][0]["source_segment_ids"].append("seg-unknown"),
        lambda manifest: manifest["probes"][3]["expected_relationships"][0].update(right_id="unknown.claim"),
        lambda manifest: manifest["coverage_review"]["checks"][1]["scope"].update(gold_id="unknown-gold"),
    ],
    ids=["variant-case-reference", "module-mask", "probe-evidence", "probe-relationship", "coverage-identity"],
)
def test_cross_record_and_evidence_references_are_checked(pilot_dataset: Path, mutate) -> None:
    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid


def test_non_historical_case_cannot_have_partial_historical_identity(pilot_dataset: Path) -> None:
    _mutate_manifest(pilot_dataset, lambda manifest: manifest["cases"][0].update(historical_case_id="HIST-01"))

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "manifest_invalid" for issue in result.issues)


def test_gold_relationships_cannot_reference_forbidden_records(pilot_dataset: Path) -> None:
    gold_path = pilot_dataset / "cases/DEV-01/gold.json"
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    gold["expected_relationships"] = [
        {
            "kind": "conflict",
            "left_id": "fact-db",
            "right_id": "forbid-1",
            "expected_present": False,
            "rationale": "The forbidden item is not a positive gold endpoint.",
        }
    ]
    gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "gold_invalid" and "endpoint" in issue.message for issue in result.issues)


def test_temporal_alternatives_must_be_coherent_and_action_only(pilot_dataset: Path) -> None:
    def mutate(gold):
        gold["modules"]["action_items"][0]["temporal"]["alternatives"][0]["start_date"] = "2026-11-10"

    gold_path = pilot_dataset / "cases/DEV-01/gold.json"
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    mutate(gold)
    gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "gold_invalid" for issue in result.issues)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda gold: gold["modules"].update(follow_up_items=[]),
        lambda gold: gold["modules"]["decision_log"][0].update(gold_id="gold-act-1"),
        lambda gold: gold["modules"]["action_items"][0]["evidence_alternatives"][0].__setitem__(0, "seg-unknown"),
        lambda gold: gold["modules"]["decision_log"][0].update(temporal={"mandatory": False, "default_alternative_index": 0, "alternatives": []}),
    ],
    ids=["deferred-slot-not-null", "duplicate-gold-identity", "unknown-gold-evidence", "temporal-on-decision"],
)
def test_gold_slots_identities_and_evidence_are_strict(pilot_dataset: Path, mutate) -> None:
    gold_path = pilot_dataset / "cases/DEV-01/gold.json"
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    mutate(gold)
    gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    _mutate_manifest(pilot_dataset, lambda manifest: None)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "gold_invalid" for issue in result.issues)


def test_coverage_counts_reject_boolean_integer(pilot_dataset: Path) -> None:
    def mutate(manifest):
        manifest["coverage_review"]["checks"][0]["required_minimum"] = True

    _mutate_manifest(pilot_dataset, mutate)

    result = load_versioned_dataset(pilot_dataset)

    assert not result.valid
    assert any(issue.code == "manifest_invalid" for issue in result.issues)


def test_frozen_manifest_digest_uses_canonical_payload_without_freeze_record(tmp_path: Path) -> None:
    root = create_dataset(tmp_path / "frozen", frozen=True)
    valid = load_versioned_dataset(root)
    assert not valid.valid
    assert any(issue.code == "coverage_review_incomplete" for issue in valid.issues)
    assert any(issue.code == "workload_count_mismatch" for issue in valid.issues)
    assert not any("manifest_payload_sha256" in issue.message for issue in valid.issues)

    manifest_path = root / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["coverage_review"]["checks"][0]["observed_count"] = 1
    write_manifest(root, manifest)
    invalid = load_versioned_dataset(root)

    assert not invalid.valid
    assert any("manifest_payload_sha256" in issue.message for issue in invalid.issues)


def test_frozen_coverage_binds_each_development_scenario_to_its_tags(tmp_path: Path) -> None:
    root = create_dataset(tmp_path / "frozen-scenario", frozen=True)

    _mutate_manifest(root, lambda manifest: manifest["cases"][0]["coverage_tags"].remove("language_vietnamese"))
    result = load_versioned_dataset(root)

    assert not result.valid
    assert any(
        issue.code == "coverage_quota_failed" and issue.case_id == "DEV-01" and "language_vietnamese" in issue.message
        for issue in result.issues
    )


def test_asset_digest_mismatch_and_unsafe_reference_fail(pilot_dataset: Path) -> None:
    transcript = pilot_dataset / "cases/DEV-01/transcript.json"
    transcript.write_text(transcript.read_text(encoding="utf-8") + " ", encoding="utf-8")
    digest_result = load_versioned_dataset(pilot_dataset)
    assert not digest_result.valid
    assert any("SHA-256" in issue.message for issue in digest_result.issues)

    def unsafe(manifest):
        manifest["request_variants"][0]["request_ref"] = "../outside.json"

    manifest_path = pilot_dataset / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    unsafe(manifest)
    write_manifest(pilot_dataset, manifest)
    path_result = load_versioned_dataset(pilot_dataset)
    assert not path_result.valid
    assert any("Parent paths" in issue.message for issue in path_result.issues)


def test_resolver_allows_only_the_immutable_historical_sibling(tmp_path: Path) -> None:
    dataset_root = tmp_path / "datasets" / "llm05-pilot-v1"
    historical_file = tmp_path / "datasets" / "llm-03.7-evaluation" / "cases" / "HIST-01" / "gold.json"
    historical_file.parent.mkdir(parents=True)
    historical_file.write_text("{}", encoding="utf-8")

    assert resolve_dataset_path(dataset_root, "../llm-03.7-evaluation/cases/HIST-01/gold.json") == historical_file
    with pytest.raises(ValueError, match="Parent paths"):
        resolve_dataset_path(dataset_root, "../outside.json")


def _combined_pair_fixture(pilot_dataset: Path):
    dataset = load_versioned_dataset(pilot_dataset)
    grouped = dataset.variant("variant-1")
    assert grouped is not None
    combined_record = grouped.record.model_copy(update={
        "variant_id": "combined-1",
        "strategy": "combined",
        "acceptance_scope": "combined_comparison",
    })
    combined_request = grouped.request.model_copy(update={"request_id": "combined-request"})
    combined_gold = grouped.gold.model_copy(update={"request_variant_id": "combined-1"})
    manifest = dataset.manifest.model_copy(update={"request_variants": [grouped.record, combined_record]})
    requests = {grouped.record.variant_id: grouped.request, combined_record.variant_id: combined_request}
    gold = {grouped.record.variant_id: grouped.gold, combined_record.variant_id: combined_gold}
    return manifest, grouped, combined_record, requests, gold


def test_combined_pair_requires_equivalent_inputs_and_semantic_gold(pilot_dataset: Path) -> None:
    manifest, grouped, combined_record, requests, gold = _combined_pair_fixture(pilot_dataset)
    assert validate_combined_pairs(manifest, requests, gold, expected_pairs=1) == []

    changed_request = requests[combined_record.variant_id].model_copy(update={
        "meeting": requests[combined_record.variant_id].meeting.model_copy(update={"title": "Different meeting"})
    })
    issues = validate_combined_pairs(
        manifest,
        {**requests, combined_record.variant_id: changed_request},
        gold,
        expected_pairs=1,
    )
    assert any(issue.code == "variant_input_mismatch" for issue in issues)

    combined_gold = gold[combined_record.variant_id]
    changed_action = combined_gold.modules.action_items[0].model_copy(update={"core": "Different action"})
    changed_modules = combined_gold.modules.model_copy(update={"action_items": [changed_action]})
    changed_gold = combined_gold.model_copy(update={"modules": changed_modules})
    issues = validate_combined_pairs(
        manifest,
        requests,
        {**gold, combined_record.variant_id: changed_gold},
        expected_pairs=1,
    )
    assert any(issue.code == "variant_gold_mismatch" for issue in issues)


def test_combined_pair_is_one_to_one_per_development_case(pilot_dataset: Path) -> None:
    manifest, grouped, combined_record, requests, gold = _combined_pair_fixture(pilot_dataset)
    duplicate = combined_record.model_copy(update={"variant_id": "combined-2"})
    manifest = manifest.model_copy(update={"request_variants": [grouped.record, combined_record, duplicate]})

    issues = validate_combined_pairs(manifest, requests, gold, expected_pairs=1)

    assert any(issue.code == "variant_pairing_invalid" for issue in issues)


def _freshness_fixture_manifest(tmp_path: Path) -> PilotManifest:
    root = create_dataset(tmp_path / "freshness", frozen=True)
    manifest_path = root / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["cases"][1]["split"] = "fresh_holdout"
    write_manifest(root, manifest)
    refresh_digests(root)
    return PilotManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))


def _freshness_ledger(manifest: PilotManifest, *, status: str = "unseen", inferred: bool = False) -> HoldoutFreshnessLedger:
    revision = manifest.freeze_record.manifest_payload_sha256
    first_inference = "2026-12-12T00:00:00Z" if inferred else None
    return HoldoutFreshnessLedger.model_validate({
        "schema_version": "llm05-holdout-freshness-v1",
        "dataset_revision": revision,
        "custodian_id": "holdout-custodian",
        "updated_at": "2026-12-12T00:01:00Z",
        "records": [{
            "case_id": "DEV-02",
            "dataset_revision": revision,
            "first_inference_at": first_inference,
            "first_development_exposure_at": "2026-12-13T00:00:00Z" if status == "exposed" else None,
            "no_development_exposure_confirmed": {"unseen": True, "exposed": False, "unknown": None}[status],
            "freshness_status": status,
            "reviewer_id": "independent-reviewer",
            "rationale": "Custodian ACL and append-only access/inference ledger reviewed.",
            "acl_snapshot_sha256": "a" * 64 if status != "unknown" else None,
            "access_ledger_sha256": "b" * 64 if status != "unknown" else None,
            "inference_ledger_sha256": "c" * 64 if inferred or status == "unseen" else None,
        }],
    })


def test_holdout_freshness_requires_digest_bound_review_and_first_inference(tmp_path: Path) -> None:
    manifest = _freshness_fixture_manifest(tmp_path)
    before_run = validate_holdout_freshness(manifest, _freshness_ledger(manifest), after_inference=False)
    assert before_run.valid
    assert before_run.eligible_case_ids == frozenset({"DEV-02"})

    drifted_manifest = manifest.model_copy(deep=True)
    drifted_manifest.cases[0].coverage_tags.append("genuine_absence")
    stale_freeze = validate_holdout_freshness(
        drifted_manifest,
        _freshness_ledger(manifest),
        after_inference=False,
    )
    assert not stale_freeze.valid
    assert not stale_freeze.eligible_case_ids
    assert any(issue.code == "freshness_invalid" and "manifest_payload_sha256" in issue.path for issue in stale_freeze.issues)

    mismatched_ledger_data = _freshness_ledger(manifest).model_dump(mode="json")
    mismatched_ledger_data["dataset_revision"] = "e" * 64
    mismatched = validate_holdout_freshness(
        manifest,
        HoldoutFreshnessLedger.model_validate(mismatched_ledger_data),
        after_inference=False,
    )
    assert not mismatched.valid
    assert not mismatched.eligible_case_ids

    missing_inference = validate_holdout_freshness(manifest, _freshness_ledger(manifest), after_inference=True)
    assert not missing_inference.valid
    assert not missing_inference.eligible_case_ids

    after_run = validate_holdout_freshness(manifest, _freshness_ledger(manifest, inferred=True), after_inference=True)
    assert after_run.valid
    assert after_run.eligible_case_ids == frozenset({"DEV-02"})


def test_unknown_or_exposed_holdout_never_qualifies(tmp_path: Path) -> None:
    manifest = _freshness_fixture_manifest(tmp_path)
    unknown = validate_holdout_freshness(manifest, _freshness_ledger(manifest, status="unknown"), after_inference=True)
    assert unknown.valid
    assert not unknown.eligible_case_ids

    exposed = validate_holdout_freshness(manifest, _freshness_ledger(manifest, status="exposed", inferred=True), after_inference=True)
    assert exposed.valid
    assert not exposed.eligible_case_ids


def test_unseen_holdout_without_custody_evidence_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unseen status requires"):
        HoldoutFreshnessRecord.model_validate({
            "case_id": "DEV-02",
            "dataset_revision": "d" * 64,
            "first_inference_at": None,
            "first_development_exposure_at": None,
            "no_development_exposure_confirmed": True,
            "freshness_status": "unseen",
            "reviewer_id": "independent-reviewer",
            "rationale": "No usable evidence.",
            "acl_snapshot_sha256": None,
            "access_ledger_sha256": None,
            "inference_ledger_sha256": None,
        })

    with pytest.raises(ValueError, match="explicit confirmation"):
        HoldoutFreshnessRecord.model_validate({
            "case_id": "DEV-02",
            "dataset_revision": "d" * 64,
            "first_inference_at": None,
            "first_development_exposure_at": None,
            "no_development_exposure_confirmed": False,
            "freshness_status": "unseen",
            "reviewer_id": "independent-reviewer",
            "rationale": "Custodian records disagree.",
            "acl_snapshot_sha256": "a" * 64,
            "access_ledger_sha256": "b" * 64,
            "inference_ledger_sha256": "c" * 64,
        })
