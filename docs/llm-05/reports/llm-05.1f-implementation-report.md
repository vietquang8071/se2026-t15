# LLM-05.1F — Summary and Action Publication

## Executive Summary

The locally implemented FOUR_MODULE development/test composition delivers Meeting Summary and Action Items through the existing extraction endpoint after grouped verification and deterministic publication safeguards. Other requested modules fail preflight. The default production composition remains TEMPORAL; selecting FOUR_MODULE through environment configuration does not activate it. This report records local offline acceptance evidence, not independent approval, live evaluation, or production activation.

Baseline: `01bdf5e96505489c669f32e149f1e6692ae14edd`, branch `feature/llm-05-foundation-implementation`. F-B1–F-B4 and this acceptance report remain uncommitted.

## Scope and Architecture

```text
Request -> grouped A/B extraction -> shared V15 verification
        -> mandatory qualification and Strict Absence
        -> optional, raw evidence and temporal safeguards
        -> conflict processing -> direct duplicate selection
        -> final dispositions and complete recomputation
        -> Contract v1 response -> existing HTTP completion notification
```

`create_grouped_extraction_service` composes the development/test service; `create_app` accepts it through existing dependency injection. `GroupedPublicationProcessor.process(verified)` yields a `GroupedValidatedExtraction`; `GroupedResponseBuilder.build` accepts that exact type and invokes its complete deterministic revalidation. No new endpoint, public schema, provider call, production activation or additional module is introduced.

## Acceptance Traceability

Paths below are relative to `apps/llm-service`. The cited tests use scripted providers, independent expected values and offline execution; they do not establish semantic accuracy of model-generated verdicts.

| Roadmap requirement | Implementation and evidence | Local assessment |
|---|---|---|
| Summary-only and Actions-only two generations; combined three | `services/grouped_extraction_service.py`, `services/factory.py`; `tests/integration/test_grouped_http.py::test_real_http_composition` | Covered |
| Supported masks only, six response slots and original request metadata | `services/grouped_planning.py`, `services/grouped_response_builder.py`; `test_all_unsupported_masks_rejected_without_generation`, `test_real_http_composition` | Covered; all 60 unsupported nonempty masks fail before generation |
| Mandatory overview, task and lifecycle | `services/grouped_publication.py`; `tests/integration/test_grouped_publication.py` | Covered, including unsupported overview and FC-D02 negated rejection |
| Source validation, original indexes and complete disposition accounting | `services/grouped_publication_models.py`, `grouped_final_publication.py`; `tests/integration/test_grouped_final_publication.py::test_complete_pipeline_has_exact_original_dispositions` | Covered; five final kinds and actual claim basis |
| Strict Absence and nonempty exhaustion | `grouped_publication.py`, `grouped_safeguards.py`; `test_supported_empty_actions`, `test_exhausted_actions_fail_and_do_not_notify` in `test_grouped_http.py` | Covered; no late absence is fabricated |
| Safe optional removal and material conditions | `grouped_safeguards.py`, `grouped_conflicts.py`; `tests/integration/test_grouped_safeguards.py`, `test_grouped_final_publication.py::test_final_task_preserves_material_condition_in_core` | Covered by deterministic tests; verifier semantic assessment is not proof |
| Own cited raw span and Action temporal policy | `raw_span_validation.py`, `grouped_temporal.py`; `tests/unit/services/test_raw_span_validation.py`, `test_grouped_http.py::test_friday_http_resolution` | Covered; Friday resolves to 2026-12-11 from 2026-12-07 anchor |
| FC-D01 grounded uncertain dependency and verifier-resource binding | `grouped_temporal.py::dependency_retention_authorized`, `app/prompts/v1_5/evidence_system.md`; `test_grouped_final_publication.py::test_final_uncertain_dependency_and_negated_task` | Covered under approved V15 semantic interpretation; no formal entailment guarantee |
| Conflict and temporal publication downgrade | `grouped_conflicts.py`; `test_grouped_conflicts.py::test_three_independent_dates_downgrade_from_original_snapshot`, `test_grouped_http.py::test_conflicting_temporal_results_are_downgraded_in_http` | Covered; independent results and own final sources preserved |
| Direct duplicates and representative provenance | `grouped_duplicates.py`; `test_grouped_duplicates.py`, `test_grouped_http.py::test_duplicate_uses_representative_own_sources` | Covered; no inferred transitive suppression or evidence union |
| Full recomputation and tamper rejection | `grouped_final_publication.py`, `grouped_response_builder.py`; `test_grouped_final_publication.py`, `test_grouped_http.py::test_builder_rejects_tampered_trusted_state` | Covered; mismatches map to INTERNAL_ERROR |
| Public ordering, IDs, timestamps and usage | `grouped_response_builder.py`; `test_action_sort_uses_numeric_own_start_then_original_index`, `test_missing_stage_usage_is_null` | Covered using own source start; missing verifier usage yields null aggregate |
| Deadline, cancellation, provider failures and notification | `grouped_extraction_service.py`, existing route; `test_grouped_http.py` timeout, cancellation, provider and notification cases | Covered; synchronous processing is checked after completion but cannot be preempted while running |
| Historical behavior and production guard | Existing historical suites and `test_environment_profile_does_not_enable_grouped_production` | Full offline regression below; no production activation |

## Implementation and Provenance

F-B1 records source-invalid, rejected and lifecycle-excluded dispositions and keeps later-eligible original targets separately. F-B2 preserves original candidate and verdict provenance while clearing authorized optional fields and deriving independent temporal results. FC-D01 binds the approved uncertain-dependency interpretation to the actual V15 verifier bundle; FC-D02 classifies unsupported negated tasks as rejected. F-B3 processes conflicts from an unchanged snapshot, selects direct-only duplicate representatives, materializes final dispositions and recomputes the complete publication state from the original verified envelope. F-B4 constructs Contract v1 after another revalidation, using final publication temporal results and actual stage observations.

The final state binds its resolver instance and implementation within the process. It rejects altered request, revision, attempt, candidates, observations, dispositions, mapping, sources and temporal results through validation and recomputation. Bindings detect inconsistent state and accidental mutation; they do not defend against arbitrary malicious Python execution. Existing historical response-builder behavior remains separate.

## Review and Limitations

Local review inspected the complete tracked and untracked 05.1F implementation, contracts, HTTP composition and relevant regression fixtures. No independent external review or live provider call is claimed. V15 is a semantic verifier rather than a formal proof: correlated extraction/verifier errors, implicit conditions, wrong-role favorable verdicts and prompt injection remain evaluation concerns. Duplicate and conflict behavior deliberately fails closed where preservation cannot be established. Defensive recomputation incurs repeated validation cost; offline test timings are not production latency measurements. The final state is process-local because it binds a resolver instance. The exceptional Action-negated lifecycle interpretation, N09 Follow-up and X13 remain deferred. Follow-up/Timeline, Decision/Open Issue runtime capabilities, live evaluation and production activation remain outside 05.1F; no 100/100 temporal acceptance is claimed.

## Review Remediation

The post-commit review found that grouped verification inspected verifier configuration and evidence resources before the later extraction plan rejected unsupported module masks. `preflight_grouped_request` now reuses the grouped planner's request snapshot and capability checks before either verifier check; unsupported capabilities map to `VALIDATION_ERROR`, with zero verifier-resource access and zero provider calls. A targeted integration regression forces verifier configuration to fail if inspected and counts evidence-resource/provider calls.

The Summary duplicate path previously returned unconditional `True` from its representative predicate. It now requires the direct relationship between the two exact original topic claims, supported verdicts, request/revision/target/type identity, and exact canonical topic/discussion content plus own source binding against the source-valid topic snapshot. The V15 instruction now requires a Summary duplicate assessment to preserve material facts, scope, qualification and conditions; its exact verifier-bundle integrity binding was updated so FC-D01 remains bound to the prepared resources. Different generated wording remains eligible only under that direct semantic attestation; the retained response uses the representative's own topic, discussion and sources. Tests cover preservation, different wording under a scripted attestation, and rejection of an unsupported endpoint. The verifier's semantic assessment remains non-formal.

Recomputation performance work is deferred to 05.3; this remediation did not change validation frequency or introduce caches.

## Offline Validation

Run from `apps/llm-service` without production credentials or live providers:

```bash
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m pytest -q
UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --extra test python -m evaluation.runner validate-dataset
```

F-B5 before remediation: **2,659 passed in 277.56 seconds**. Remediation targeted tests: **4 passed in 3.69 seconds**; affected verifier and duplicate integration files: **95 passed in 53.54 seconds**. After updating the verifier resource, the expanded affected verification/duplicate/safeguard/prompt suite passed: **150 passed in 71.96 seconds**. The final post-remediation full offline regression passed: **2,662 passed in 282.01 seconds**. One earlier full run overlapped the prompt/digest edit and reported two failures; the affected tests passed against the stable resource and the final full run passed. The dataset validator previously reported version 1.0.0 valid: 16 cases, comprising 10 development and 6 holdout cases; it was not rerun for this remediation. Dataset validation is not temporal acceptance or live evaluation.

F-B4 previously reported 18 grouped HTTP tests passing in 39.27 seconds and 2,215 focused tests passing in 287.17 seconds. The focused run preceded its last test-only additions; the later HTTP run included those additions. The focused regression was not repeated during F-B5 as requested.

## Handoff and Acceptance

The 05.1F deterministic implementation and full offline regression satisfy the local acceptance evidence above, subject to the limitations and independent review. This is not approval of the broader 05.1 exit criteria: 05.1G gold/rubric work is separate and has not been authorized in this task. Production remains TEMPORAL pending its separate acceptance and activation process.
