# LLM-05.1D — Grouped Extraction, Prompts & Source Preparation

## Executive Summary

05.1D provides an internal, offline-testable grouped extraction path for **Action Items and Meeting Summary**. It prepares the full request and all selected prompt resources, executes one or two ordered extraction generations, validates structural source references, and returns request-bound candidate snapshots, claims, dispositions and extraction metadata. This is source preparation, not semantic verification or a publishable response. The D-01–D-37 acceptance matrix below passes within these development capabilities; it is ready for independent final acceptance, not externally approved here.

## Scope

The explicit grouped factory is separate from historical composition. Decision Log, Open Issues, Follow-up Items and Timeline Events are unsupported in the current grouped development composition and are rejected before generation. V15, semantic verdicts, relationships, temporal safeguards, publication, HTTP exposure, live evaluation and production activation are outside this milestone. Schema support for additional keys is not an operational capability.

## Implementation History

The original pre-Batch-1 baseline is `b5d23c50a1f9f1a8059e67341d561e7860b3e5b5`, the parent of the first 05.1D implementation commit. It already contains the 05.1B/C profile and Candidate-v3 foundation.

| Unit | Actual commit | Scope |
|---|---|---|
| Batch 1 | `872f38129de51d02467b237cd317d249a68cef4f` | Planning and grouped prompts |
| Batch 1 remediation | `16407667d44089ba0f48b72f20c8ab2affda7364` | Preparation invariants and prompt policy |
| Batch 2 | `bec79352d7afb9afea23b2f27cac1075035dc187` | Source preparation, claims and hints |
| Batch 2 remediation | `b23ec9052aaa58d55a8be258ae89d8af3da7dde9` | Strict source-state invariants |
| Batch 3 | `c8dae92a7773e3d8c684ba929d7c3ad0b669ca7b` | Execution models, orchestration and composition |
| Batch 3 remediation | `f151e38c8ee056f1e984e8848cdeffd9d8c78598` | Parsed-candidate provenance and diagnostic consistency |
| Batch 4 | This report and two integration tests | Cross-batch acceptance and handoff; no application changes |

## Architecture

```mermaid
flowchart LR
    R[Original request] --> P[Snapshot and plan all resources]
    P --> A[If requested: render and generate A]
    A --> AS[Parse, bind original and source-validate A]
    AS --> H[Project unverified source-valid hints]
    P --> B[If requested: render and generate B]
    H --> B
    B --> BS[Parse, bind original and source-validate B]
    AS --> G[Aggregate candidates, claims and dispositions]
    BS --> G
    P --> G
    G --> X[GroupedExecutionResult: unverified extraction]
```

Edges for skipped stages do not imply execution. Stage metadata is finalized after its parse and source checks. Aggregation is only reached after all planned stages succeed. B receives the original complete transcript and, when A exists, hints derived from its source-valid candidates. The original parsed JSON is independently snapshotted before source validation and checked against the returned state; normalized snapshots do not replace the original.

## Implementation by Batch

- Batch 1: `GroupedExtractionPlan.prepare` snapshots the request, computes fixed masks and validates every planned `GroupedPromptBundle`; `GroupedPromptRenderer.render` uses the prepared resources and serializes untrusted data once.
- Batch 2: `GroupedSourceValidator.validate` and `SourceValidatedGroup.validate` preserve original/normalized candidates and original indexes. `project_group_a_hints` accepts only compatible source-valid A. `GroupedSourceAggregator.aggregate` constructs the six-key aggregate, typed supported-capability claims, targets and dispositions.
- Batch 3: `create_grouped_extraction_orchestrator` composes a separate internal pipeline with a validated configuration snapshot. `GroupedExtractionOrchestrator.run` executes the fixed sequence, manages deadlines and records finalized stage metadata. `GroupedExecutionResult.validate` enforces request, stage, model and aggregate consistency.
- Batch 4: checked actual source, assertions, history, historical factory and production guard; added targeted factory-composed tests for Group B model mismatch and Summary-only topic accounting. No concrete additional application defect was established.

## Requirement Traceability Matrix

Status is for the enabled Summary/Actions development scope, not for six-module production activation. TC references are in the [technical contracts](../llm-05-technical-contracts.md); roadmap references are in [05.1D](../llm-05-implementation-roadmap.md#051d--grouped-extraction-prompts--source-preparation). Abbreviations below name actual files relative to `apps/llm-service/`:

- Implementation: [plan](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_planning.py), [renderer](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/prompts/grouped_renderer.py), [registry](../../../../../apps/llm-service/app/prompts/registry.py), [source](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_source_validation.py), [aggregate](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_aggregation.py), [claims](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_claims.py), [execution](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_execution_models.py), [orchestrator](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_orchestration.py), [factory](../../../../../apps/llm-service/app/services/factory.py), [parser](../../../../../apps/llm-service/app/parsing/candidates.py).
- Tests: [P](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_planning.py), [R](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/prompts/test_grouped_renderer.py), [S](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_source_validation.py), [A](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_aggregation.py), [H](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_hints.py), [E](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_execution_models.py), [O](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_grouped_orchestration.py), [I](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/integration/test_grouped_execution.py), [IP](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/integration/test_grouped_source_preparation.py), [C](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/parsing/test_candidate_parser_v3.py), [F](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/tests/unit/services/test_foundation_05_1b.py). Test names are exact symbols in the linked files.

| ID and requirement | Contract | Implementation symbol | Test symbol and observed assertion | Status |
|---|---|---|---|---|
| D-01 SIX_MODULE profile binding | TC-01.1/01.2 | plan `GroupedExtractionPlan.prepare` | P `test_plan_rejects_tampered_stages_and_profile` rejects incompatible replacement | PASS |
| D-02 Fixed A/B intersections | TC-01.1 | plan `plan_group_masks` | P `test_planning_all_masks` asserts canonical masks | PASS |
| D-03 Summary/Actions only | TC-01.1, 05.1D | plan `GROUPED_DEVELOPMENT_MODULES` | P `test_summary_duration_and_supported_combinations` and `test_development_capability_rejects_unsupported_subsets` check supported combinations and reject the others | PASS |
| D-04 Unsupported before generation | TC-01.1 | plan `_check_request`; orchestrator `run` | O `test_every_unsupported_subset_fails_before_provider_call` checks all 60 unsupported nonempty subsets and zero calls | PASS |
| D-05 All planned resources preflight | TC-01.1/01.2 | plan `GroupedExtractionPlan.prepare` | O `test_missing_group_b_resource_is_zero_call`; P `test_prepared_bundles_survive_template_changes_and_do_not_reload` | PASS |
| D-06 A-only/B-only/both | TC-01.1 | orchestrator `run` | I `test_composed_execution` asserts calls and masks; `test_summary_only_topics_and_unrequested_actions_are_distinct` checks topic claims and null Actions | PASS |
| D-07 A before B | TC-01.1 | orchestrator `run` | I `test_composed_execution` asserts metadata order; IP `test_offline_preparation_sequence` projects A first | PASS |
| D-08 Terminal A stops B | TC-01.1/01.4 | orchestrator `_stage` | O `test_group_a_failures_are_recorded_and_stop` and `test_all_invalid_actions_stop_before_b_and_record_source_failure` assert one call | PASS |
| D-09 Complete transcript per stage | TC-01.1/01.3 | renderer `GroupedPromptRenderer.render` | R `test_transcript_and_participants_are_preserved_in_each_stage`; IP `test_offline_preparation_sequence` compares all segments | PASS |
| D-10 Modular prompt composition | 05.1D, TC-01.1 | registry `PromptRegistry.get_grouped`; renderer `render` | P `test_plan_checks_static_resources_for_all_stages`; R `test_incompatible_bundle_rejected` | PASS |
| D-11 Injection-like input as data | TC-01.3, 05.1D | renderer `render` | R `test_data_is_serialized_without_recursive_substitution` checks serialized attacker text and system separation | PASS |
| D-12 No recursive substitution | 05.1D | renderer `render` | R `test_data_is_serialized_without_recursive_substitution` uses literal template variables in input | PASS |
| D-13 Strict Candidate-v3 and masks | TC-02.5 | parser `parse_group_candidate` | C `test_duplicate_keys_rejected`, `test_incorrect_mask_rejected`, `test_invalid_group_a_shapes_or_masks` | PASS |
| D-14 Request-bound source validation | TC-01.2/02.5 | source `SourceValidatedGroup.validate` | S `test_rebinding_same_identity_with_changed_transcript_is_rejected` and `test_rebinding_different_request_identity_is_rejected` | PASS |
| D-15 Original/normalized isolation | TC-02.5 | source `original_candidate`, `source_valid_candidate` | S `test_actions_preserve_original_indexes_and_source_snapshot` and `test_mask_and_valid_copy_are_isolated` | PASS |
| D-16 Original indexes | TC-02.5/03.2 | source `_derive`; aggregate `_derive` | IP `test_offline_preparation_sequence` asserts actions 0 and 2 after filtering 1 | PASS |
| D-17 Source-invalid disposition accounting | TC-02.5/06.3/06.4 | source `_derive`; aggregate `_derive` | A `test_both_groups_inventory_and_original_indexes` asserts targets and dispositions | PASS |
| D-18 Invalid Summary overview fails | TC-02.5 | source `_derive` | O `test_source_validation_failure_recorded` asserts UNVERIFIED_EVIDENCE | PASS |
| D-19 All-invalid nonempty Actions fail | TC-02.5 | source `_derive` | O `test_all_invalid_actions_stop_before_b_and_record_source_failure` asserts error and one call | PASS |
| D-20 Strict Absence original empty | TC-03.5/02.5 | aggregate `_derive` | A `test_strict_absence_and_summary_only` and `test_filtered_topics_and_actions_never_create_absence` | PASS |
| D-21 Source-valid compact hints | TC-01.3 | renderer `project_group_a_hints` | IP `test_offline_preparation_sequence` compares exact hints and excluded artifact | PASS |
| D-22 No raw-hint provenance bypass | TC-01.3 | renderer `project_group_a_hints` | H `test_renderer_rejects_raw_and_tampered_source` | PASS |
| D-23 Typed inventory and evidence | TC-03.1–03.4 | claims `GroupedClaimIdentity`; aggregate `_derive` | A `test_both_groups_inventory_and_original_indexes` checks claim identities, content and source IDs; S `test_temporal_sources_normalize_independently_and_claims_retain_evidence` | PASS |
| D-24 Summary-before-Actions claims | TC-03.3/03.4 | aggregate `_derive` | A `test_claim_order_independent_of_request_order`; I `test_composed_execution` | PASS |
| D-25 Aggregate snapshot isolation | TC-01.2/02.5 | aggregate `GroupedSourceValidatedExtraction` | A `test_both_groups_inventory_and_original_indexes` mutates returned copy and rechecks | PASS |
| D-26 Parsed-provider candidate provenance | TC-01.2/02.5 | orchestrator `_stage` | O `test_source_validator_must_return_original_parsed_candidate` tests substitution, in-place mutation and both stages | PASS |
| D-27 Stage output caps | TC-01.4/10.10 | factory `create_grouped_extraction_orchestrator`; renderer `render` | I `test_openrouter_mock_transport_payload_matches_effective_metadata` and `test_composed_execution` | PASS |
| D-28 Configured/returned model | TC-01.4 | orchestrator `_stage`; execution `GenerationStageMetadata.validate` | O `test_group_a_failures_are_recorded_and_stop`; I `test_group_b_model_mismatch_keeps_a_success_and_b_failure` | PASS |
| D-29 Actual stage metadata/usage | TC-01.4/CR-20 | execution `GenerationStageMetadata`; orchestrator `_stage` | I `test_openrouter_mock_transport_payload_matches_effective_metadata`; O `test_group_b_failure_preserves_a_and_observed_usage` | PASS |
| D-30 All-or-null extraction usage | TC-01.4 | execution `GroupedExecutionResult.extraction_usage` | E `test_result_usage_and_order`, `test_incomplete_usage_is_unknown`, `test_missing_and_zero_usage_for_single_stage` | PASS |
| D-31 Provider vs total deadline | TC-01.4/10.10 | orchestrator `run`, `_stage`; provider `ProviderTimeoutBound.generate` | O `test_timeout_ownership`, `test_timeout_during_b_preserves_successful_a` | PASS |
| D-32 External cancellation | TC-01.4/CR-20 | orchestrator `_stage` | O `test_external_cancellation_keeps_partial_diagnostics`; I `test_diagnostic_record_failure_does_not_mask_external_cancellation` | PASS |
| D-33 Failed-stage diagnostics | TC-01.4/10.10/CR-20 | execution `RequestStageDiagnostics`; orchestrator `_stage` | E `test_diagnostics_revalidate_whole_collection`; I `test_openrouter_length_truncation_records_observed_finish_without_guessing_usage` | PASS |
| D-34 Request/attempt isolation | TC-01.2/10.10 | execution `RequestExecutionContext`, `RequestStageDiagnostics` | I `test_concurrent_attempts_have_independent_hints_and_records`, `test_concurrent_request_deadlines_are_independent` | PASS |
| D-35 No retry/repair/fallback | TC-01.1/01.4 | orchestrator `_stage`; execution `EffectiveGenerationSettings.validate` | O `test_group_a_failures_are_recorded_and_stop` asserts one invocation; I `test_openrouter_mock_transport_payload_matches_effective_metadata` asserts `allow_fallbacks=false` | PASS |
| D-36 Historical behavior preserved | TC-01.1, D12 | factory `create_candidate_orchestrator`, `create_verified_extraction_service` | F `test_explicit_selection_and_injection`, `test_factory_preserves_historical_subsets`; full offline regression below | PASS |
| D-37 Production SIX_MODULE blocked | TC-01.1, D12 | factory `create_verified_extraction_service` | F `test_registered_profile_is_not_available_for_composition`, `test_composition_never_generates` | PASS |

## Test and Regression Evidence

Executed from `apps/llm-service` during this acceptance, on `f151e38c8ee056f1e984e8848cdeffd9d8c78598` plus the two new integration tests:

```bash
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q \
  tests/unit/services/test_grouped_*.py tests/unit/prompts/test_grouped_*.py \
  tests/unit/services/test_validation_models.py tests/unit/services/test_foundation_05_1b.py \
  tests/unit/parsing/test_candidate_parser_v3.py tests/unit/schemas/test_candidates_v3.py \
  tests/unit/providers tests/integration/test_candidate_orchestration.py \
  tests/integration/test_grouped_*.py
# 732 passed in 3.24s

UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q
# 2017 passed in 12.14s
```

Previously reported after Batch 3 remediation: focused 730 and full offline 2015. Before the two tests were added, this acceptance also ran focused 730 in 3.34s and full offline 2015 in 12.40s; these are separate from the final runs above. Tests cover fake-provider A-only, B-only and both orderings, source filtering/index preservation, malformed JSON/masks, rate limits, truncation, deadline and cancellation, metadata mutation and concurrent attempt isolation. The full suite includes historical and HTTP compatibility tests. The OpenRouter integration uses `httpx.MockTransport` and fake credentials; no live provider or production credentials were used. These results are not evidence of production latency or model accuracy.

## Review and Remediation History

Batch 1 remediation strengthened prepared plan/resource invariants and prompt policies; Batch 2 remediation strengthened request, index, snapshot, binding and disposition checks. Their commit subjects and the existing tests establish the categories of work; this report does not reconstruct a finding-by-finding external review record not present in the repository.

Batch 3 remediation addressed the reported P1 substitution of a parsed provider candidate by an injected validator, plus three P2 gaps: diagnostic collection revalidation, impossible failed metadata observations and OpenRouter truncation finish reporting. It added targeted tests and preserved source normalization. Batch 4 added coverage for Group B model mismatch after A success and Summary-only topic claims with unrequested Actions; no additional application defect was established. This is a self-audit and does not assert external independent final approval.

## Security, Reliability and Limitations

Source checks establish source-reference validity and request/revision provenance; they do not establish that a statement is semantically supported. Snapshots and revalidation preserve original arrays, source order, indexes and candidate associations; binding digests support consistency checks, not cryptographic authentication against arbitrary Python code. Internal execution context references the request-bound plan, so callers must treat it as sensitive even though representations hide request/prompt/candidate content. Metadata contains no secrets, raw provider messages or responses. Diagnostics are request-attempt scoped and optional; failure to save a cancellation record emits a sanitized warning and cancellation still propagates.

Factory-owned validated settings snapshots isolate later caller mutations; custom providers remain trusted to honor their declared identity/policies and are checked on returned model identity. Per-provider timeout is nested under the shared monotonic request deadline; synchronous processing checks the deadline between steps but is not preempted mid-step. Provider HTTP 429 maps to public HTTP 503 `PROVIDER_RATE_LIMIT` through existing mappings.

Repeated aggregate/nested validation remains unoptimized: no performance evidence justifies weakening or changing it. Some timeout tests use short sleeps; no reproducible flakiness was observed in this run, but CI monitoring and event-driven replacements are appropriate if instability appears. Exact configured-versus-returned upstream model identifiers and endpoint capabilities are unverified; check them during the authorized 05.4 evaluation/activation gates, without alias normalization or live calls in this batch. Performance and timeout reliability should also be assessed during those gates.

## Handoff to LLM-05.1E

Current interfaces (see [factory](../../../../../apps/llm-service/app/services/factory.py), [orchestrator](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_orchestration.py) and [execution models](https://github.com/vietquang8071/se2026-t15/blob/1e9c60195a8ff6442f53e70dca9e1f3b6917b67f/apps/llm-service/app/services/grouped_execution_models.py)):

```python
def create_grouped_extraction_orchestrator(
    settings: Settings, *, provider: LLMProvider | None = None,
    provider_name: str | None = None, model_id: str | None = None,
    registry=None, renderer=None, source_validator=None, aggregator=None,
    require_parameters: bool | None = None, allow_fallbacks: bool | None = None,
) -> GroupedExtractionOrchestrator: ...

class GroupedExtractionOrchestrator:
    async def run(self, request, *, deadline=None, diagnostics_factory=None): ...
```

`run` returns a `GroupedExecutionResult`; its current signature has no return annotation.

`result.plan.request` returns the original request snapshot, including original `extraction.requested_modules` order and `transcript`; `result.plan.profile` is the approved tuple. `result.source_validated.original_candidate` and `.source_valid_candidate` provide reconstructed six-key aggregate views; `.claims`, `.original_targets`, `.source_segments` and `.dispositions` provide typed inventory, target accounting, source index and source-invalid outcomes. `.group_a`/`.group_b` expose the corresponding `SourceValidatedGroup` and its `action_indexes`/`topic_indexes` and defensive candidate views. Unrequested groups are `None`.

`GroupedExecutionResult` exposes `executed_groups`, `stage_metadata`, `provider`, `requested_model_id`, `returned_model_id`, `started_at`, `extraction_completed_at`, and derived `extraction_usage`. Each `ExecutedExtractionGroup` links `source_validated` and `metadata`; `GenerationStageMetadata` includes context, stage/mask/profile, provider/model, UTC interval, `UsageSnapshot | None`, `EffectiveGenerationSettings`, outcome, code and finite diagnostic categories. `RequestExecutionContext(plan)` has an attempt identity; `RequestStageDiagnostics(context).record(metadata)` and `.records` validate ordered extraction-stage records. `UsageSnapshot.from_provider` copies usage and `.to_provider()` reconstructs a view. Call `.validate()` on `GroupedExtractionPlan`, `SourceValidatedGroup`, `GroupedSourceValidatedExtraction`, `RequestExecutionContext`, `EffectiveGenerationSettings`, `UsageSnapshot`, `GenerationStageMetadata`, `ExecutedExtractionGroup` and `GroupedExecutionResult` at their applicable consumption boundaries; collector `record` and `records` revalidate their complete collection.

05.1E must preflight verifier resources **before** extraction in the complete pipeline, run exactly one shared mandatory Evidence V15 generation after all selected extraction groups, provide the complete transcript, exact claim inventory and TC-03.7 compact artifact context, then enforce strict verdict and relationship coverage. It must use consistent provider/model settings, the existing configured verifier cap (default 12,288), the original monotonic request deadline and the same execution-attempt identity. Current `GenerationStageMetadata` and `RequestStageDiagnostics` accept extraction stages only: extend their stage/mask/ordering and failure invariants for verification rather than presenting V15 support as already implemented. Final public usage must include every executed generation under all-or-null semantics. 05.1F must apply publication safeguards and must not publish before mandatory semantic verification and safeguards.

## Final Acceptance

D-01–D-37 pass within the supported Summary/Actions development boundary based on the listed code, independent expected assertions and offline runs. No in-scope blocking gap was identified by this self-audit. This is ready for independent final 05.1D acceptance; it is not a claim of external approval, V15 completion, production activation, semantic correctness or live endpoint compatibility.
