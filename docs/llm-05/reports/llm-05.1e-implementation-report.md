# LLM-05.1E — Shared Evidence Verification V1.5

## Executive Summary

The internal grouped pipeline performs one shared V15 verification after successful Summary and/or Action extraction. It validates structure and associations, retaining supported, uncertain and unsupported verdicts. This is not a publishable result or proof of model semantic accuracy. The deterministic acceptance evidence below is ready for independent review; external acceptance has not been granted.

## Scope

E-B1 implements strict V15 schemas, parsing and structural policies; E-B2 prepares prompts and compact contexts; E-B3 runs the shared internal verifier with execution provenance; E-B4 audits and tests these boundaries. Only Meeting Summary and Action Items are operational. Publication safeguards, response construction, HTTP integration, additional modules and live evaluation remain deferred to 05.1F and later milestones.

## Implementation History

Approved 05.1D baseline: `f64c73514f49ba508b542702e83cdd96ad855bd0`. E-B1, E-B2 and E-B3 were local units without separate commits. Reported runs were respectively 1,060 focused; 1,111 focused and 2,481 full; and 1,291 focused and 2,513 full. E-B4 audited the combined working tree and corrected post-validator extraction-metadata mutation; actual runs appear below.

## Architecture

```mermaid
flowchart LR
 R[Request] --> P[Extraction and V15 resource preflight]
 P --> A[Requested A then B extraction]
 A --> S[Strict parse and source validation]
 S --> C[Canonical claims and compact contexts]
 C --> V[One V15 generation]
 V --> Q[Strict parsing and structural validation]
 Q --> M[Bound execution metadata]
 M --> E[Internal verified envelope]
 E -.-> F[05.1F publication boundary]
```

## Implementation by Batch

- E-B1: `schemas/verification.py`, `parsing/verification.py`, `services/grouped_verification_models.py`.
- E-B2: `prompts/registry.py`, `prompts/grouped_evidence_renderer.py`, `prompts/v1_5/`.
- E-B3: `services/grouped_execution_models.py`, `grouped_orchestration.py`, `grouped_evidence.py`, `grouped_verification_orchestration.py`, `factory.py`, `evidence.py`.
- E-B4: regression and post-validation provenance check, this acceptance report.

## V15 Schema and Policy Contracts

`EvidenceVerificationOutputV15` requires nonempty checks and a relationships array. Checks require claim ID, status, reason and both nullable temporal fields; relationships require kind and both claim IDs. Parsing rejects duplicate keys, invalid constants and invalid structures. The global 36-pair status/reason matrix is followed by exact server-owned claim-family and lifecycle rules; applicable temporal expressions require both enums, including `unknown`, whereas other claims require null. Relationships resolve only against trusted claims, apply the finite duplicate, temporal and CR-01 conflict rules, then canonicalize endpoints and kind order. Structural validity does not establish semantic relationship applicability.

## Prompt and Context Contracts

`PromptRegistry.get_grouped_evidence('evidence-v1.5')` and `validate_grouped_evidence_bundle` prepare fixed resources before generation. `project_grouped_evidence` emits one context per expected target and canonical claims with their own source references. Existing empty Actions use the internal context `{ "actions": { "module": "action_items" } }`; this context does not itself prove absence. Rendering includes the complete original transcript and participant mapping, uses single-pass JSON, JSON object mode, temperature zero and the configured verifier cap (default 12,288). Context identifies meaning; transcript provides evidence.

## Execution and Reliability

The coordinator prepares verifier resources before extraction and passes one absolute deadline to sequential extraction and verification timeout scopes. A-only and B-only require two generations; A+B requires three. The same execution context binds all stage metadata; model identity is checked against actual results. The verifier requires the exact rendered-state type and independently compares the actual typed provider request to the request reconstructed from the pre-render extraction and resource snapshots. It rechecks input material after generation and verdict validation. A finalized observation binding covers stage identity, configuration, timestamps, usage and outcomes across extraction and verification; it detects inconsistent state, not malicious Python. Complete preflight compares fixed cross-stage settings and the shared orchestrator while allowing distinct output caps. Diagnostics keep actual stage prefixes where recording succeeds; if recording itself fails, an unavailable record cannot be claimed retained, and cancellation propagates. All-stage token usage is null if any executed stage has no usage; zero is retained. Synchronous validation is deadline-checked but cannot be preempted while running.

## Requirement Traceability Matrix

Identifiers are local acceptance labels. File prefixes: S `apps/llm-service/app/schemas/verification.py` (tests: `tests/unit/schemas/test_verification_v15.py`); P `app/parsing/verification.py` (tests: `tests/unit/parsing/test_verification_parser_v15.py`); V `app/services/grouped_verification_models.py` (tests: `tests/unit/services/test_grouped_verification_v15.py`); R `app/prompts/registry.py` (tests: `tests/unit/prompts/test_evidence_registry_v15.py`); G `app/prompts/grouped_evidence_renderer.py` (tests: `tests/unit/prompts/test_grouped_evidence_renderer.py`); T `app/prompts/v1_5/`; O `app/services/grouped_verification_orchestration.py`; E `app/services/grouped_evidence.py`; M `app/services/grouped_execution_models.py`; H `app/services/evidence.py`; F `app/services/factory.py` (tests: `tests/unit/services/test_foundation_05_1b.py`); I tests `tests/integration/test_grouped_verification.py`; U tests `tests/unit/services/test_grouped_execution_models.py`; X tests `tests/unit/services/test_grouped_orchestration.py`. All paths following the initial prefix are relative to `apps/llm-service/`. These tests establish deterministic behavior, not semantic model quality.

| ID | Requirement | Contract | Implementation | Test | Evidence | Status |
|---|---|---|---|---|---|---|
| E-01 | Explicit V15 schema | TC-04.1 | `S:EvidenceVerificationOutputV15` | `S:test_v15_requires_both_roots_and_nullable_fields` | requires both roots | PASS |
| E-02 | Exact fields | TC-04.1 | `S:VerificationCheckV15` | `S:test_schema_rejects_invalid_payloads` | rejects missing and extra fields | PASS |
| E-03 | Strict types and enums | TC-04.1 | `S:VerificationRelationshipV15` | `S:test_schema_rejects_invalid_payloads` | rejects invalid values | PASS |
| E-04 | Duplicate JSON keys | TC-04.1 | `P:parse_evidence_v15` | `P:test_strict_json_rejects_duplicate_keys_and_hides_input` | rejects duplicates at nested levels | PASS |
| E-05 | Malformed and nonstandard JSON | TC-04.1 | `P:parse_evidence_v15` | `P:test_rejects_invalid_json_without_echo` | rejects malformed and nonstandard input | PASS |
| E-06 | Explicit version dispatch | TC-01.2 | `H:EvidenceVerifier` | `F:test_hybrid_profiles_rejected` | incompatible profiles rejected | PASS |
| E-07 | Eleven reasons | TC-04.3 | `S:VerificationCheckV15` | `S:test_global_status_reason_matrix` | enumerated reason combinations checked | PASS |
| E-08 | Global status/reason matrix | TC-04.4 | `S:VerificationCheckV15` | `S:test_global_status_reason_matrix` | all 36 pairs checked | PASS |
| E-09 | Claim-type compatibility | TC-04.5 | `V:_verdict_rule` | `V:test_current_claim_policy_all_status_reason_pairs` | current claim pairs exhaustively checked | PASS |
| E-10 | Lifecycle compatibility | TC-04.5; CR-06 | `V:_verdict_rule` | `V:test_future_lifecycle_pairs_are_exact` | exact pair policy checked | PASS |
| E-11 | Pending-at-end task instructions | TC-08.2; CR-06 | `T:evidence_system.md` | `R:test_semantic_instructions_cover_key_approved_rules` | prompt specifies final state | PASS |
| E-12 | Temporal metadata applicability | TC-04.6 | `V:_verdict_rule` | `V:test_non_temporal_claim_cannot_carry_temporal_metadata` | non-temporal metadata rejected | PASS |
| E-13 | Null versus unknown | TC-04.6 | `V:_verdict_rule` | `V:test_temporal_values_are_required_and_accepted` | applicable enums accepted | PASS |
| E-14 | Exact verdict coverage | TC-04.8 | `V:validate_v15_output` | `V:test_exact_coverage_for_each_supported_composition` | all requested claims required | PASS |
| E-15 | Missing, duplicate and unknown verdicts | TC-04.8 | `V:validate_v15_output` | `V:test_inventory_coverage_failures_are_invalid_output` | coverage violations rejected | PASS |
| E-16 | Canonical claim order | TC-03.8; CR-22 | `V:validate_v15_output` | `V:test_coverage_canonicalizes_checks_and_rejects_duplicates` | input order canonicalized | PASS |
| E-17 | Strict Absence | TC-04.5; TC-06 | `V:_verdict_rule` | `I:test_empty_actions_verification_preserves_absence` | complete coordinator preserves three absence verdicts | PASS |
| E-18 | Trusted endpoint binding | TC-05.1 | `V:_relationship_rule` | `V:test_wrong_relationship_and_unknown_inputs_do_not_leak_private_content` | unknown endpoints rejected | PASS |
| E-19 | Duplicate core pairs | TC-05.2 | `V:_relationship_rule` | `V:test_summary_topic_duplicate_uses_original_topic_ids` | topic original IDs validated | PASS |
| E-20 | Same temporal target | TC-05.2 | `V:_relationship_rule` | `V:test_invalid_relationships_fail_closed` | endpoint compatibility enforced | PASS |
| E-21 | CR-01 conflict allowlist | CR-01 | `V:_relationship_rule` | `V:test_full_conflict_family_allowlist_independent_fixture` | independent finite pair matrix | PASS |
| E-22 | Self and reversed duplicates | TC-05.3 | `V:_validate_content` | `V:test_invalid_relationships_fail_closed` | invalid pairs rejected | PASS |
| E-23 | Incompatible same-pair kinds | TC-05.3 | `V:_validate_content` | `V:test_invalid_relationships_fail_closed` | invalid combinations rejected | PASS |
| E-24 | Canonical relationship ordering | CR-22 | `V:validate_v15_output` | `V:test_relationship_order_is_canonical_and_no_transitive_inference` | permutations canonicalized | PASS |
| E-25 | No invented transitive edges | TC-05.3 | `V:validate_v15_output` | `V:test_duplicate_relationships_do_not_infer_transitive_edges` | only supplied edges returned | PASS |
| E-26 | No publication transformation | TC-05.4 | `V:validate_v15_output` | `I:test_relationships_and_unsupported_endpoint_remain_without_transformation` | non-supported endpoint retained | PASS |
| E-27 | V15 prompt resources | TC-01.2 | `R:PromptRegistry.get_grouped_evidence` | `R:test_v15_resources_are_prepared_without_extraction` | explicit version loaded | PASS |
| E-28 | Verifier preflight | TC-01.4 | `O:GroupedVerificationOrchestrator.run` | `I:test_missing_verifier_resources_fail_before_any_generation` | missing resource gives zero calls | PASS |
| E-29 | Pinned prepared resources | TC-01.4 | `G:GroupedEvidenceRenderer.render` | `G:test_render_uses_prepared_resource_without_reload` | render uses prepared bundle | PASS |
| E-30 | Compact target contexts | TC-03.7 | `G:project_grouped_evidence` | `G:test_claim_projection_does_not_expose_unrelated_context` | only expected target contexts | PASS |
| E-31 | Original indexes | TC-03.7 | `G:project_grouped_evidence` | `G:test_compact_contexts_preserve_indexes_and_claim_specific_evidence` | filtered indexes preserved | PASS |
| E-32 | Absence module binding | TC-03.7; §11.4 | `G:project_grouped_evidence` | `G:test_render_original_empty_actions_with_module_bound_context` | exact action module context | PASS |
| E-33 | Claim-specific evidence | TC-03.7 | `G:project_grouped_evidence` | `G:test_compact_contexts_preserve_indexes_and_claim_specific_evidence` | temporal evidence retained | PASS |
| E-34 | Transcript and participants | TC-03.7 | `G:_make_request` | `G:test_render_preserves_request_transcript_and_literal_injection` | request data round trip | PASS |
| E-35 | Context is not evidence | TC-03.7 | `T:evidence_system.md` | `R:test_semantic_instructions_cover_key_approved_rules` | prompt states grounding boundary | PASS |
| E-36 | Grounding and relationship instructions | TC-04; TC-05; TC-07 | `T:evidence_system.md` | `R:test_semantic_instructions_cover_key_approved_rules` | critical instructions present | PASS |
| E-37 | Single-pass serialization | TC-01.4 | `G:_make_request` | `G:test_render_preserves_request_transcript_and_literal_injection` | placeholder data remains literal | PASS |
| E-38 | Verifier configuration | TC-01.3 | `G:GroupedEvidenceRenderer.render` | `I:test_incompatible_complete_configuration_has_zero_calls` | preflight checks verifier and extraction fixed settings | PASS |
| E-39 | One mandatory verifier | TC-01.1 | `O:GroupedVerificationOrchestrator.run` | `I:test_complete_pipeline_executes_one_shared_verifier` | one verifier per request | PASS |
| E-40 | Two/three calls | TC-01.1 | `O:GroupedVerificationOrchestrator.run` | `I:test_complete_pipeline_executes_one_shared_verifier` | A/V, B/V and A/B/V counted | PASS |
| E-41 | Preflight before extraction | TC-01.4 | `O:GroupedVerificationOrchestrator.run` | `I:test_missing_verifier_resource_with_valid_extraction_resources` | valid extraction resources and missing V15 yield zero calls | PASS |
| E-42 | Extraction failure stops verifier | TC-01.1 | `O:GroupedVerificationOrchestrator.run` | `I:test_complete_pipeline_stops_after_extraction_failure` | A/B terminal failures stop verifier | PASS |
| E-43 | Strict provider result | TC-01.2 | `E:GroupedEvidenceVerifier._verify` | `I:test_verifier_failure_categories_are_terminal` | bad provider results fail | PASS |
| E-44 | Provider model consistency | TC-01.2 | `E:GroupedEvidenceVerifier._verify` | `I:test_verifier_failure_categories_are_terminal` | model mismatch fails | PASS |
| E-45 | Shared attempt | TC-01.2 | `M:RequestExecutionContext` | `I:test_complete_pipeline_executes_one_shared_verifier` | all records share identity | PASS |
| E-46 | Extraction to input binding | TC-03.7 | `E:GroupedEvidenceVerifier._verify` | `I:test_forged_renderer_cannot_send_different_prompt` | forged renderer cannot invoke verifier | PASS |
| E-47 | Parsed output provenance | TC-04.8 | `E:GroupedEvidenceVerifier._verify` | `I:test_validator_cannot_replace_parsed_verdict` | both verdict substitutions rejected | PASS |
| E-48 | Metadata output binding | TC-10.10; CR-20 | `E:GroupedEvidenceVerifiedExtraction.validate` | `I:test_validated_verdict_replacement_rejected`, `I:test_verification_metadata_usage_substitution_is_rejected` | alternate verdict and observation rejected | PASS |
| E-49 | Immutable envelope | TC-01.2 | `E:GroupedEvidenceVerifiedExtraction.validate` | `I:test_verified_usage_property_revalidates_nested_observations` | verified usage rejects mutated nested observations | PASS |
| E-50 | Cross-request/attempt isolation | TC-01.2 | `V:ValidatedV15Output.validate` | `V:test_changed_request_cannot_replace_bound_execution_even_with_same_attempt` | changed request rejected | PASS |
| E-51 | Shared deadline | TC-01.3 | `O:GroupedVerificationOrchestrator.run` | `I:test_deadline_exhausted_between_extraction_and_verification` | controlled deadline boundary retains extraction record | PASS |
| E-52 | Provider/request timeout distinction | TC-01.3 | `E:GroupedEvidenceVerifier.verify` | `I:test_verification_timeout_and_cancellation_keep_partial_records` | separate classifications checked | PASS |
| E-53 | External cancellation | TC-01.3 | `E:GroupedEvidenceVerifier._verify` | `I:test_diagnostic_record_failure_does_not_swallow_cancellation` | cancellation propagates | PASS |
| E-54 | Actual stage metadata | TC-10.10; CR-20 | `M:GenerationStageMetadata` | `U:test_final_observation_replacement_rejected` | observation substitution rejected | PASS |
| E-55 | Request diagnostics | TC-10.10 | `M:RequestStageDiagnostics` | `U:test_diagnostics_detect_in_place_usage_mutation` | collection read detects nested mutation | PASS |
| E-56 | All-stage usage | TC-01.3 | `E:GroupedEvidenceVerifiedExtraction.token_usage` | `I:test_three_stage_missing_b_and_zero_verifier_usage` | three-stage missing B yields null | PASS |
| E-57 | Missing versus zero usage | TC-01.3 | `E:GroupedEvidenceVerifiedExtraction.token_usage` | `I:test_three_stage_missing_b_and_zero_verifier_usage` | zero verification usage remains present | PASS |
| E-58 | No retry or repair | TC-01.1 | `E:GroupedEvidenceVerifier._verify` | `I:test_verifier_failure_categories_are_terminal` | terminal failure call count | PASS |
| E-59 | Concurrent isolation | TC-01.2 | `O:GroupedVerificationOrchestrator.run` | `I:test_concurrent_complete_executions_are_isolated` | independent request outcomes | PASS |
| E-60 | Privacy | TC-10.10 | `P:parse_evidence_v15` | `P:test_strict_json_rejects_duplicate_keys_and_hides_input` | raw input absent from errors | PASS |
| E-61 | Historical and extraction compatibility | TC-01.2 | `H:EvidenceVerifier` | `F:test_hybrid_profiles_rejected` | historical pair rules retained | PASS |
| E-62 | Production guard | TC-01.2 | `F:create_verified_extraction_service` | `F:test_registered_profile_is_not_available_for_composition` | production profile rejected | PASS |
| E-63 | No publication response | TC-06 | `E:GroupedEvidenceVerifiedExtraction` | `I:test_valid_unsupported_verdict_is_successful_and_no_publication_gate` | unsupported verdict retained internally | PASS |

## Test and Regression Evidence

E-B4 ran these commands from `apps/llm-service` without production credentials or live provider requests:

```bash
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q \
  tests/unit/prompts tests/unit/schemas/test_verification*.py tests/unit/parsing \
  tests/unit/services/test_grouped_*.py tests/unit/services/test_validation_models.py \
  tests/unit/services/test_evidence*.py tests/unit/services/test_foundation_05_1b.py \
  tests/unit/providers tests/integration/test_grouped_*.py \
  tests/integration/test_candidate_orchestration.py
# 1294 passed in 8.22s
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q
# 2516 passed in 16.87s
```

The following remediation runs were performed after the independent review; the E-B4 runs above remain historical evidence:

```bash
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q \
  tests/unit/prompts tests/unit/schemas/test_verification*.py tests/unit/parsing \
  tests/unit/services/test_grouped_*.py tests/unit/services/test_validation_models.py \
  tests/unit/services/test_evidence*.py tests/unit/services/test_foundation_05_1b.py \
  tests/unit/providers tests/integration/test_grouped_*.py \
  tests/integration/test_candidate_orchestration.py
# 1327 passed in 9.84s
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q
# 2549 passed in 18.33s
```

Offline scripted providers and mock transports cover A/V, B/V, A/B/V, error classifications, model mismatches, truncation, cancellation, request and provider timeouts, provenance mutation, usage and concurrency. Historical tests and production guards ran in the full suite. Prompt assertions test instructions only.

## Review and Remediation History

Earlier local E-B3 self-review reported fixes for incompatible execution modes sharing an ID, late verifier-budget detection, diagnostic preservation under corrupted source state and failed final-envelope construction. E-B4 reproduced a successful return after a faulty verdict validator mutated extraction usage. The verifier now revalidates and compares the independent extraction snapshot, prompt and provider configuration after that boundary; a focused regression reproduces the failure before the fix. Both unsupported-to-supported and supported-to-unsupported verdict substitutions, and removal of a returned relationship, are tested. No external independent review is claimed.

### Independent Review Remediation

Reviewed commit: `d155b65dcef27405aac19bd3059ae2bd2b2fe6c0`.

- **P1-01 — Resolved:** An injected renderer could return a duck-typed wrapper with forged request content and a copied binding. `GroupedEvidenceVerifier._verify` requires the exact render type, validates nested provider models and independently reconstructs and compares the actual request from pinned snapshots. `test_forged_renderer_cannot_send_different_prompt` and `test_untrusted_rendered_state_is_rejected_before_verifier` assert INTERNAL_ERROR and extraction-only diagnostic prefixes.
- **P2-01 — Resolved:** Final observations were not included in stage integrity. `GenerationStageMetadata` now stores a separate immutable observation binding, validated during construction and consumption. `test_final_observation_replacement_rejected`, `test_zero_usage_cannot_replace_missing_observation`, `test_diagnostics_detect_in_place_usage_mutation`, and `test_verification_metadata_usage_substitution_is_rejected` cover substitution and mutation. The existing association binding remains the provenance binding.
- **P2-02 — Resolved:** Independently valid stage configurations could disagree until after generation. `GroupedEvidenceVerifier.check_configuration` checks the shared orchestrator and fixed settings at complete preflight and subsequent verification boundaries. `test_incompatible_complete_configuration_has_zero_calls` covers timeout, policies, orchestrator, request timeout and budget mismatches. Different stage caps remain supported.
- **P2-03 — Resolved evidence gaps:** Complete coordinator tests `test_complete_pipeline_stops_after_extraction_failure`, `test_deadline_exhausted_between_extraction_and_verification`, `test_empty_actions_verification_preserves_absence`, `test_three_stage_missing_b_and_zero_verifier_usage` and `test_missing_verifier_resource_with_valid_extraction_resources` directly cover acceptance boundaries. These are test-evidence additions, not publication changes.

The first three code-level regressions failed on the reviewed baseline and passed with the fixes. Self-review did not use external reviewers or subagents.

## Security and Limitations

Source validation and structural verdict validation are not guarantees of semantic correctness; extractor and verifier errors may be correlated. JSON boundaries and prompt instructions reduce injection exposure but cannot guarantee model compliance. Defensive bindings detect inconsistent trusted state, not arbitrary malicious Python code. Sensitive content is omitted from diagnostic representations and sanitized errors; provider requests still contain sensitive data. Caller settings are defensively snapshotted, while injected providers remain trusted dependencies. Diagnostic recording failure can prevent retention of a record. Repeated deterministic validation may cost time; no production latency measurements justify optimization. Live upstream endpoint and returned-model compatibility and model quality remain unverified.

## Handoff to LLM-05.1F

```python
coordinator = create_grouped_verification_orchestrator(
    settings, provider=None, provider_name=None, model_id=None, registry=None,
    require_parameters=None, allow_fallbacks=None,
)
verified = await coordinator.run(request, deadline=deadline, diagnostics_factory=diagnostics_factory)
# Lower-level internal interface:
verified = await verifier.verify(extraction, bundle, deadline=deadline, diagnostics=diagnostics)
```

`GroupedEvidenceVerifiedExtraction(extraction, validated_output, verification_metadata, bundle, verification_completed_at)` validates at construction and through `.validate()`. Its `extraction` is `GroupedExecutionResult`; `extraction.plan.request` supplies the original request, module order and transcript, while `extraction.source_validated` supplies `original_candidate`, `source_valid_candidate`, `claims`, `original_targets`, `source_segments`, `dispositions`, and group index mappings. `verified.verdicts`, `.relationships`, `.stage_metadata`, `.token_usage`, `.started_at` and `.verification_completed_at` provide validated results and actual execution observations. `ValidatedV15Output.validate()`, `GroupedExecutionResult.validate()`, `GenerationStageMetadata.validate()` (including observation integrity), `RequestExecutionContext.validate()` and `RequestStageDiagnostics.records` are consumption boundaries; `UsageSnapshot` is immutable and supports provider conversion. Diagnostics factories must construct `RequestStageDiagnostics(context)` for the same attempt.

05.1F must retain the original absolute deadline through all remaining work; verification completion is not public-response completion. It must implement mandatory overview and task/lifecycle gates, optional-field and Strict Absence decisions, material-condition and raw-span safeguards, temporal eligibility/resolution and context evidence binding, semantic relationship applicability, deduplication and conflict handling, complete original-target dispositions, immutable publishable state, public IDs/sources/timestamps and processing metadata, six-key response construction, HTTP integration and existing notification behavior. None is supplied by this envelope.

## Final Acceptance

E-01–E-63 are assessed PASS for their in-scope deterministic behavior in the matrix, subject to the stated semantic and live-integration limitations. Independent review findings have been addressed and validated locally. The milestone is ready for independent re-review, not externally approved or production activated.
