# LLM-05 four-module scope alignment

## Scope and ancestry

This aligns the existing 05.1B–E grouped foundation to the four-module design. It does not implement publication, HTTP, Decisions, Issues, Follow-up or Timeline execution. The target universe is Summary, Actions, Decisions and Issues; the current development capability is Summary and Actions. Public Contract v1 retains six slots. Historical 05.1D/E reports record the previous six-module foundation and are not evidence that it satisfied this revised scope.

Implementation baseline: `28979aebbd455f9615e72d1f861aecfec9d35428`. Integrated develop: `b4d364e32785e7c4c6de77a95c778a8bb00ce08b`. Synchronization merge: `87efc0064d71bcebce5fc8888c87ede32db659de`; develop is an ancestor. The merge is separate from the alignment changes.

## Identity and activation

The grouped tuple remains `extract-v1.2 / candidate-v3 / evidence-v1.5 / v1.5 / v2`. Repository inspection covered the evaluation dataset manifest, evaluation sources and tests, local tracked evaluation artifacts, relevant configuration and 05.1D/E reports. No incompatible saved grouped identity was found in those inspected sources; the earlier reports describe offline fake-provider runs and do not establish the absence of external artifacts. External artifacts were not independently accessible. The user confirmed that they checked external artifacts within their scope and approved retaining the tuple on 2026-12-10; this is user-provided approval, not an independent inspection. Historical identities and settings are preserved. TEMPORAL remains the production default, and grouped composition remains unavailable through the production factory.

## Changes and safeguards

`pipeline_profile.py`, `factory.py`, and `config.py` register FOUR_MODULE and the `four_module` selector, while keeping explicit historical profiles. `candidates.py` fixes Group A at three fields, Group B at `meeting_summary`, and constructs a four-field aggregate; deferred request modules cannot silently disappear during aggregation. The two deferred internal candidate types were removed; public models remain. Planning keeps the two-module development preflight and fixed ordered masks. The extraction prompts describe the retained modules and one-key Group B, without automatically turning deferred artifacts into Actions. Existing complete transcript, eligible unverified hints and source-validation behavior remain.

The V15 rules retain the eleven reason codes and supported Action, Decision and Issue policies, narrow conflict compatibility to the eight approved families and sixteen pairs, reject deferred endpoints and limit temporal metadata to Action due expressions. Compact verifier contexts remain unchanged, including the previously reviewed Action absence context `{ "actions": { "module": "action_items" } }`. Existing provider-request comparisons, candidate and verdict snapshots, binding, immutable validated state, observation checks, shared execution attempt and deadline, cancellation, diagnostics, model checks and all-or-null usage were retained and exercised by existing offline regressions.

## Acceptance traceability

PASS below means the stated local offline behavior was checked, not semantic quality, final G04 acceptance, live-provider operation or production readiness. Paths for tests are relative to `apps/llm-service/tests/` and implementation paths to `apps/llm-service/app/`.

| ID | Requirement | Evidence | Status |
|---|---|---|---|
| SA-01 | Develop integrated | Merge ancestry checked with `git merge-base --is-ancestor` | PASS |
| SA-02 | Profile and identity | `services/pipeline_profile.py`; `unit/services/test_foundation_05_1b.py`; identity evidence and user confirmation above | PASS with stated external-evidence limit |
| SA-03 | Historical profiles/default | `services/factory.py`, `core/config.py`; `unit/services/test_foundation_05_1b.py`, evaluation tests | PASS |
| SA-04 | Group A three fields | `schemas/candidates.py`; `unit/schemas/test_four_module_scope.py`, `unit/parsing/test_candidate_parser_v3.py` | PASS |
| SA-05 | Group B one field | same schema; `unit/schemas/test_four_module_scope.py` | PASS |
| SA-06 | Four-field aggregate | `aggregate_group_candidates`; `unit/schemas/test_candidates_v3.py`, `unit/parsing/test_candidate_parser_v3.py` | PASS |
| SA-07 | Six public slots | `schemas/response.py`; `contract/test_schema_generation.py`, `contract/test_response_models.py` | PASS |
| SA-08 | Deferred null keys rejected | `GroupBCandidate`; `unit/schemas/test_four_module_scope.py` | PASS |
| SA-09 | Two capabilities | `services/grouped_planning.py`; `unit/services/test_grouped_orchestration.py::test_group_selection_and_budgets` | PASS |
| SA-10 | Unsupported masks zero-call | `services/grouped_planning.py`; `unit/services/test_grouped_orchestration.py::test_every_unsupported_subset_fails_before_provider_call` (48 deferred, 12 pending, 3 supported) | PASS |
| SA-11 | Extraction prompts | `prompts/extract_v1_2/`; `unit/services/test_grouped_orchestration.py::test_group_b_hints_only_contain_source_valid_actions_and_complete_transcript` | PASS |
| SA-12 | Original/source-valid accounting | `services/grouped_source_validation.py`, `services/grouped_aggregation.py`; `unit/services/test_grouped_aggregation.py::test_filtered_topics_and_actions_never_create_absence` | PASS |
| SA-13 | Claim provenance | `services/grouped_aggregation.py`, `services/grouped_claims.py`; `unit/services/test_grouped_aggregation.py::test_both_groups_inventory_and_original_indexes` | PASS |
| SA-14 | V15 reasons | `services/grouped_verification_models.py`; `unit/services/test_grouped_verification_v15.py::test_current_claim_policy_all_status_reason_pairs`, `test_future_lifecycle_pairs_are_exact` | PASS |
| SA-15 | Eight families, sixteen pairs | `services/grouped_verification_models.py`; `unit/services/test_four_module_policy.py::test_conflict_matrix` (36 unordered pairs) | PASS |
| SA-16 | Deferred endpoints rejected | same policy; `unit/services/test_four_module_policy.py::test_removed_endpoint_families_rejected` | PASS |
| SA-17 | Action-only temporal metadata | `_verdict_rule`; `unit/services/test_grouped_verification_v15.py::test_temporal_values_are_required_and_accepted`, `test_non_temporal_claim_cannot_carry_temporal_metadata` | PASS |
| SA-18 | Compact context/transcript | `prompts/grouped_evidence_renderer.py`; `unit/prompts/test_grouped_evidence_renderer.py::test_render_preserves_request_transcript_and_literal_injection`, `test_render_original_empty_actions_with_module_bound_context` | PASS |
| SA-19 | Shared verifier and integrity | `services/grouped_verification_models.py`, grouped coordinator; `integration/test_grouped_execution.py::test_composed_execution`, verifier provenance regression tests | PASS |
| SA-20 | Shared deadline/diagnostics | `services/grouped_orchestration.py`; `unit/services/test_grouped_orchestration.py::test_timeout_ownership`, `test_external_cancellation_keeps_partial_diagnostics` | PASS |
| SA-21 | Historical temporal/evaluation | `evaluation/`, historical profiles; full suite and dataset validation below | PASS for offline historical tests only |
| SA-22 | Full regression and dataset | Results below | PASS |
| SA-23 | Production guard | `services/factory.py`; `unit/services/test_foundation_05_1b.py::test_registered_profile_is_not_available_for_composition` | PASS |
| SA-24 | Publication and future modules deferred | `services/grouped_planning.py`; zero-call capability test above | PASS for current capability boundary |

## Validation and test changes

From `apps/llm-service`, with `UV_CACHE_DIR=/tmp/llm-uv-cache` and `uv run --locked --extra test`:

- Focused `python -m pytest -q tests/unit/prompts tests/unit/schemas tests/unit/parsing tests/unit/services tests/unit/providers tests/integration`: **2,078 passed in 12.24s**.
- Full `python -m pytest -q`: **2,422 passed in 17.81s** after final test cleanup (previous run 18.71s), versus the post-merge pre-alignment baseline of 2,549. The count reflects replacing 63 six-module candidate masks with 15 four-module masks, reducing Group B mask parametrizations, removing tests for deleted internal deferred candidate types, and replacing old conflict-family parametrizations with the independent four-module matrix; new scope and policy tests were added. Counts alone do not prove coverage.
- `python -m evaluation.runner validate-dataset`: **Dataset 1.0.0 valid: 16 cases (10 development, 6 holdout)**.

Public six-slot fixtures and historical datasets remain intact. Nested mutation and duplicate-key tests were adapted to Action/Summary, retaining their checks. The existing fake-provider coordinator, source substitution, rendered-request, parsed-verdict, relationship, observation, deadlines, cancellation and usage regressions remain. No live provider call or paid evaluation was made. No new evaluation dataset was created; N09 Follow-up and X13 remain deferred and are not claimed as passed.

## Residual precision and handoff

TC §11.4 leaves the exact absence-context wire shape beyond the compact layout unresolved. The Action shape above is the reviewed 05.1E baseline; Decision/Issue absence context shapes require owner review before implementing those boundaries. Other §11.4 evaluation, freshness, spending, deployment and semantic-quality gaps remain. The combined Action `negated` publication boundary remains assigned to 05.1F. Next, 05.1F should consume the validated grouped output and implement only its approved publication safeguards, fail closed where safety cannot be established, and resolve that `negated` ambiguity with the owner as required. Decisions/Issues runtime extraction remains 05.2A/B; production activation remains gated.
