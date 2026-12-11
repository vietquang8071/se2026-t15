# LLM-05.2A-2 Implementation Report

**Branch:** `feature/llm-05-group-a`

**Baseline:** `fc5ca57fd90c6b44fff0e2d2e08e6c5593796983`

**Scope:** Decision Log publication through explicit FOUR_MODULE HTTP composition

**Status:** Implemented; targeted and affected offline validation passed. Full offline regression remains assigned to 05.2C.

## Delivery summary

The grouped pipeline now publishes source-valid Decisions through its existing mandatory, safeguard, conflict, duplicate, final recomputation, and Contract v1 response stages. The route accepts `decision_log` only when the injected service is the explicit `GroupedExtractionService` using `FOUR_MODULE_PROFILE`. `TEMPORAL` remains the production default; historical profiles, Open Issues, and deferred modules remain blocked.

Decision publication requires supported `.decision` and `.active_state` claims. A supported core with unsupported `active_state` is lifecycle-excluded only for the evidenced `superseded` and `not_qualified` reasons; other unsupported or uncertain mandatory states are rejected. The original list controls strict absence. Nonempty Decision lists that exhaust all candidates fail with `502 UNVERIFIED_EVIDENCE`.

Supported rationale and alternatives are retained. Uncertain and unsupported optional values are cleared only while the mandatory core remains supported and detectable unsafe removal is absent; ordered review reasons are derived from the existing enum. Conflict operations use the unchanged V15 relationship snapshot, clear only removable optional assertions, preserve original relationships and fail closed on mandatory-core conflicts. Duplicate selection remains direct-only and requires preservation of supported values and unresolved material uncertainty; no information or sources are merged.

Final state recomputation accounts for every original artifact target, uses both mandatory Decision claim IDs for retained dispositions, and uses direct core claim IDs for duplicate dispositions. Absence claim targets remain separate from artifact targets. Public `DEC-xxx` IDs are assigned after sorting by the earliest numeric timestamp among each retained Decision's own sources, then original candidate index. The response preserves normalized source provenance, null fields, review state, conditions, and scope in the existing schema.

## Publication safety remediation

The follow-up remediation addressed three review findings without changing the claim inventory, verifier schema, generation count, public contract, or profile capability:

- **P1-01 — optional-field removal (TC-07.2 S5; CR-03):** the safeguard now computes both optional-field removals for a Decision before checking retained text. A cleared assertion is unsafe when its text remains in that same Decision's core or another optional field that will remain. The full removal plan makes simultaneous clearing independent of field iteration order. Checks remain artifact-scoped so one Decision cannot authorize or invalidate another; existing duplicate processing continues to fail closed on mismatched unresolved information.
- **P1-02 — standalone core (TC-07.1; CR-03):** V15 now requires the mandatory choice itself to preserve material meaning, scope and essential conditions, and to remain complete and truthful after unverified rationale and alternatives are removed. Optional fields cannot supply an essential qualifier or narrow an otherwise materially broader or false core.
- **FC-D01 binding:** the verifier resource change refreshes the exact authorized bundle digest to `919cd4752bc0c833db4c3b0f6fee59dfdaa3ac583f327fab0ad1f71e6a8f0b57`. The FC-D01 instruction text, dependency-only eligibility checks, and stale or unauthorized resource rejection remain intact.
- **P3-01 — duplicate property:** removed the second identical `verified_empty_decisions` accessor from duplicate-selected state.

The deterministic S5 check uses exact text containment in retained fields; it does not attempt semantic or paraphrase matching. The strengthened V15 verdict still performs the semantic standalone assessment. No semantic parsing engine or safety claim was added.

## Contract traceability

| Contract / boundary | Implementation and evidence |
|---|---|
| D02; roadmap 05.2A; §11.4 | Existing extraction/V15 instructions cover consensus, evidenced authority, finalized choices, same-scope supersession, negative choices, temporary scope, conditions, and non-decisions. Publication requires supported Decision core and active state; only compatible evidenced lifecycle reasons receive lifecycle exclusion. |
| TC-04.7; TC-07.1–07.3 | Decision rationale and alternatives retain supported values, clear uncertain/unsupported values only when safe, and contribute `claim_uncertain` / `evidence_unverified` in the existing reason order. The core is never rewritten; material conditions and scope remain within the verified Decision. |
| TC-05.8; CR-17 | Conflict operations derive a simultaneous clear plan from original relationships. Decision rationale/alternatives may be cleared; Decision core/lifecycle and incompatible Summary/Action relationships fail closed. Recalculation preserves the original relationship snapshot. |
| TC-05.5–05.6; CR-05; TC-07.6 | Decision duplicates require a direct core edge, direct coverage, request/revision-bound core claims, supported field preservation, and matching unresolved optional uncertainty. Ranking is deterministic only among safe representatives; no transitive inference, copying, or source merge. |
| TC-03.5; TC-06.3; TC-06.5–06.7 | Source-invalid and semantic dispositions preserve original indexes. `decisions.absence` remains outside original artifact targets. Only originally empty arrays can use supported absence; exhausted nonempty lists fail. Final publication fully recomputes typed state and rejects trusted-state tampering as `500 INTERNAL_ERROR`. |
| Contract v1; TC-06.8 | Existing `DecisionArtifact` and response envelope are reused. IDs are consecutive after filtering and deterministic own-source timestamp/index sorting; normalized provenance and null/empty semantics are validated against the request. |
| HTTP and compatibility | All seven nonempty Summary/Action/Decision masks run through the actual grouped HTTP composition with fake providers: single-group requests use two calls; requests spanning Group A and Group B use three. Unsupported modules and historical-profile Decision requests fail before provider generation. Existing Action/Summary composition, timeout, metadata, notification, and public error handling remain in the shared service path. |
| FC-D01 authorization | The follow-up prompt update refreshed the exact authorized resource digest to `919cd4752bc0c833db4c3b0f6fee59dfdaa3ac583f327fab0ad1f71e6a8f0b57`. Dependency-only retention checks, approved FC-D01 semantics and stale-resource rejection remain unchanged; positive and negative regression cases passed after the update. |
| Evaluation independence | Added hand-authored Decision gold and forbidden-artifact annotations for consensus, authority, proposals, supersession, uncertain lifecycle, negative choices, conditions, temporary scope, optional fields, distinct scopes, duplicates, conflicts, and strict absence. A test verifies source references and required coverage dimensions without consulting production predictions. Existing probe inventory tests still distinguish artifact, absence-claim, and publication targets. |

## Validation

Commands ran from `apps/llm-service` using the locked test extra and local/scripted providers only.

| Command / scope | Result |
|---|---|
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_publication.py tests/integration/test_grouped_safeguards.py tests/integration/test_grouped_conflicts.py tests/integration/test_grouped_duplicates.py tests/integration/test_grouped_final_publication.py tests/integration/test_grouped_response_builder.py tests/integration/test_grouped_http.py tests/integration/test_grouped_source_preparation.py tests/integration/test_grouped_verification.py tests/integration/test_temporal_runtime_b4.py tests/integration/test_temporal_acceptance_044.py tests/unit/services/test_grouped_source_validation.py tests/unit/services/test_grouped_aggregation.py tests/unit/services/test_grouped_verification_v15.py tests/unit/services/test_grouped_temporal_eligibility.py tests/unit/services/test_temporal_safeguards.py tests/unit/services/test_temporal_safeguards_v2.py tests/evaluation/test_llm05_loader.py tests/evaluation/test_decision_publication_review_fixture.py` | **1,140 passed** in 345.02s. Includes FC-D01 authorized-digest positive and stale-resource negative cases, publication, relationship, duplicate, temporal, HTTP, and evaluation checks. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_http.py` | **24 passed**; all seven supported masks, unsupported masks, historical Decision boundary, timeouts, metadata and notification behavior. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_response_builder.py` | **3 passed**; deterministic sorting, optional review/null values, and verified empty Decision output. |
| `uv run --locked --extra test pytest -q tests/evaluation/test_decision_publication_review_fixture.py tests/evaluation/test_llm05_loader.py` | **53 passed**; independent annotations and existing evaluation inventory consistency. |
| `git diff --check fc5ca57..HEAD` | Passed with no whitespace errors. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_safeguards.py tests/integration/test_grouped_conflicts.py tests/integration/test_grouped_verification.py tests/integration/test_grouped_publication.py tests/integration/test_grouped_final_publication.py tests/integration/test_grouped_duplicates.py tests/integration/test_grouped_http.py tests/unit/prompts/test_grouped_evidence_renderer.py` (after remediation) | **322 passed** in 336.98s. Covers the new removal/standalone fixtures, existing duplicate and conflict safeguards, publication recomputation, actual HTTP masks, and FC-D01 positive/negative authorization. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_safeguards.py tests/integration/test_grouped_duplicates.py` (after artifact-scope correction) | **94 passed** in 73.09s. Confirms simultaneous clearing, retained optional-field checks, and the existing uncertain-duplicate fail-closed contract. |
| First combined remediation run | **322 passed, 1 failed**: the new overlap check initially crossed Decision artifact boundaries and let a duplicate candidate bypass the existing fail-closed gate. The check was narrowed to fields within the same Decision, covered by the follow-up commit below; the final combined run passed. |
| `git diff --check` (remediation changes) | Passed with no whitespace errors. |

No live provider calls, paid evaluation, production activation, Open Issues implementation, or full offline regression were run. Full offline regression is deferred to 05.2C as requested.

## Commit record

Each implementation commit includes its directly associated tests where applicable. The report is committed separately; its own commit SHA is provided in the delivery message.

| Commit | SHA |
|---|---|
| `feat(llm): gate decision publication lifecycle` | `1b3de8a61d42e73351da9f70b920cff29b37b27c` |
| `feat(llm): safeguard decision optional fields` | `8358bb23c94db50d3194326e1cbcb554f0e82e0c` |
| `feat(llm): resolve decision conflicts conservatively` | `f7a782627f922c7915d5dc2528bb3bbdf0d9bdf0` |
| `feat(llm): preserve decision information in deduplication` | `433eed294b614f4abc145c739f938f394ef8d6a4` |
| `feat(llm): account for decision publication state` | `bb93e0b1ad05208914a12148957f93ba5b08b9ec` |
| `feat(llm): build contract decision log response` | `6f990ffbd1abc4ab999ed8eea171d7c5a2145c1a` |
| `feat(llm): gate decision http capability by profile` | `85ec10cd85aae7ca9d5d111d6ef4eab51e21197d` |
| `test(llm): add independent decision publication annotations` | `1ebfcd4ba9a54165b4c288ba7ab1695d37a0f1dc` |
| `fix(llm): prevent surviving unsupported decision assertions` | `cf30e6c4100814ec24c02ad84f3677ade150b7ae` |
| `fix(llm): enforce standalone decision core verification` | `e918f3c753f3da45550c367ce9c5409100d97dbb` |
| `refactor(llm): remove duplicate decision state property` | `69402a6fc17a9c7b85e2857798a3d3506d670cd2` |
| `fix(llm): scope decision removal checks per artifact` | `a7a0a53415d670d2e3b3b2f040e2ec5b380fc9fe` |

The standalone-core prompt change and FC-D01 digest refresh share one commit because the authorization must match the exact verifier resource at every buildable revision.

## Limitations and 05.2B handoff

- V15 is a semantic verifier, not a formal entailment proof. Scripted-provider tests establish contract processing and trusted-state behavior, not live-provider accuracy or omission recall.
- Open Issues remains blocked for this batch. 05.2B should add its independently approved `.issue_or_question` / `.unresolved_state` mandatory gates, lifecycle disposition and strict absence, then extend the existing source/disposition/final-state path with `raised_by` and `blocker_severity` safety under the approved contracts. Preserve TC-03.5 absence-target separation, CR-17 snapshot handling, direct representative rules, historical compatibility, and the profile-gated HTTP boundary.
- 05.2C owns the full offline regression. No production activation or deferred-module capability is implied by this grouped development path.
