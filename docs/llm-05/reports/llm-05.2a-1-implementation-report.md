# LLM-05.2A-1 Implementation Report

**Branch:** `feature/llm-05-group-a`

**Baseline:** `1e9c60195a8ff6442f53e70dca9e1f3b6917b67f`

**Scope:** Internal Decision extraction planning, source validation, canonical claim projection, and V15 verification only

**Status:** Implemented; targeted offline verification passed. Decision publication and Open Issues remain out of scope.

## Delivery summary

The grouped development pipeline now accepts the seven Summary/Action/Decision masks internally, extracts Decision candidates with the existing Candidate-v3 schema, validates and normalizes their sources, retains original indexes, creates the approved core/lifecycle/optional claim inventory and original-empty absence claim, and verifies the exact inventory with V15. Source-valid Decision hints are available to Group B. The HTTP route still rejects Decision requests because Decision publication is incomplete. The production profile/default, historical profiles, public response builder, and Action/Summary publication behavior were not activated or changed.

The evidence verifier now receives source-valid Decision contexts and module-bound absence context, understands Decision reason compatibility and Decision duplicate/conflict endpoints, and still validates exact check coverage and its existing resource digest binding. The independent evaluation probe inventory is cross-checked against the pipeline for populated and empty Decision candidates.

## Contract traceability

| Requirement | Implementation and evidence |
|---|---|
| D02; roadmap 05.2A | Decision prompt instructions cover finalized choices, evidenced authority or consensus, same-scope supersession, negative decisions, temporary scope, material conditions, and nullable rationale/alternatives. `tests/unit/prompts/test_decision_instructions.py` checks required guidance. |
| TC-01 / TC-02 | `GROUPED_DEVELOPMENT_MODULES` and Group A prompt registry include `decision_log`; Candidate-v3 schemas are reused. Tests cover each of the seven Summary/Action/Decision masks and keep deferred modules rejected. The route gate rejects Decision before service/provider execution. |
| TC-03.3–03.5, CR-22 | Source validation normalizes source IDs, records invalid original indexes/dispositions, and fails when a nonempty Decision list has no valid candidates. Aggregation binds request and transcript revision, preserves original target indexes, emits mandatory `.decision` and `.active_state`, non-null optional claims, and `decisions.absence` only for an originally empty requested array. Canonical propositions remain server-owned. |
| TC-03.7–03.8 | Compact V15 contexts include source-valid Decision artifacts and exact module-bound absence context. Existing one-to-one exact claim coverage remains enforced. Tests cover Decision-only/mixed requests, original indexes, null/empty masks, and context projection. |
| TC-04.2–04.5; applicable TC-05.1–05.3 | Decision reason compatibility follows business-content and qualification matrices, including `active_state + not_qualified` and rejection of incompatible lifecycle reasons. Duplicate endpoints are Decision core claims; conflict families include Decision core/lifecycle and optional narrative claims. Tests cover reason pairs and relationship constraints. |
| TC-04.8; FC-D01 | Trusted Decision index mutation is rejected as an internal invariant failure. The FC-D01 dependency-only semantics remain verbatim in the V15 resource. Resource-digest binding remains dynamic over the exact rendered prompt bundle; a regression test changes prompt text and confirms the binding changes. |
| §11.4 CR-22 | The contract requires exact module-key binding but leaves further module-level absence JSON shape unspecified. The implementation reuses the existing Action compact layout (`{"module":"decision_log"}`), adding no claims or new inference rule. |
| Independent evaluation inventory | `tests/evaluation/test_llm05_loader.py` compares pipeline Decision claim/target identities with the independent probe inventory for populated and strict-absence fixtures. |
| Production and historical boundaries | The route keeps Decision blocked with zero provider calls. Historical registry/profile and existing extraction/service regression suites pass; `TEMPORAL` remains the production default. No Decision response publication or Open Issues support was added. |

## Validation

Commands ran from `apps/llm-service` with the locked test extra and scripted/local fixtures only:

| Command scope | Result |
|---|---|
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_verification.py tests/unit/services/test_grouped_verification_v15.py tests/unit/prompts/test_grouped_evidence_renderer.py tests/unit/services/test_grouped_evidence.py tests/evaluation/test_llm05_loader.py` | 704 passed |
| `uv run --locked --extra test pytest -q tests/unit/prompts/test_decision_instructions.py tests/unit/prompts/test_grouped_renderer.py tests/unit/prompts/test_grouped_evidence_renderer.py tests/unit/services/test_grouped_planning.py tests/unit/services/test_grouped_source_validation.py tests/unit/services/test_grouped_aggregation.py tests/unit/services/test_grouped_orchestration.py tests/unit/services/test_grouped_evidence.py tests/integration/test_grouped_http.py tests/integration/test_grouped_execution.py tests/integration/test_grouped_verification.py tests/evaluation/test_llm05_loader.py` | 342 passed |
| `uv run --locked --extra test pytest -q tests/unit/prompts/test_registry.py tests/unit/prompts/test_grouped_registry.py tests/unit/prompts/test_evidence_registry_v15.py tests/unit/services/test_preflight.py tests/integration/test_prompt_candidate_flow.py tests/integration/test_verified_extraction_service.py tests/integration/test_extraction_pipeline_boundary.py` | 130 passed |
| `git diff --check` | Passed with no whitespace errors |

Full offline regression is deferred to 05.2C as requested. No live provider call, paid evaluation, production activation, or benchmark was run.

## Commit record

The implementation is recorded in nine granular Conventional Commits. The report's own commit SHA is included in the delivery message because a commit cannot embed its own hash without rewriting history.

| Step | Commit | SHA |
|---:|---|---|
| 1 | `feat(llm): add Decision extraction instructions` | `7400495b63e3f10009f1da44d84cc7002bc751fd` |
| 2 | `feat(llm): plan internal Decision extraction` | `90f87083cea5b845e73a771cb024c2f4677ab4fd` |
| 3 | `feat(llm): validate Decision sources and indexes` | `e5461394a905f1aa24df5850f6a0d6bf93db4b74` |
| 4 | `feat(llm): aggregate canonical Decision claims` | `ef2a87e396d31b9cd705cb50a098a6f1e4164121` |
| 5 | `feat(llm): project source-valid Decision hints` | `153da2c6d0746d9278a6abe906f3e2f81464fb4b` |
| 6 | `feat(llm): verify Decision claims with V15` | `6e12eaa0197b1cbf2dc585f6d41d8aa4fbca5525` |
| 7 | `feat(llm): block incomplete Decision HTTP requests` | `dfd6c9ced2d6b11aa00b440b1d8123a63412ffad` |
| 8 | `test(llm): align Decision probe inventory` | `6bca251fca2a669f213351e07a793f764ef77af5` |
| 9 | `test(llm): cover Decision extraction and verification` | `3a769d6786ed8058a7b9a96c0931ee85973b18e9` |
| 10 | `docs(llm): report LLM-05.2A-1 implementation` | Report commit SHA is shown in the delivery message. |

## Limitations and 05.2A-2 handoff

- Decision is internal to the grouped extraction/verifier path; the HTTP boundary rejects it and no Decision artifact can be published through this change.
- 05.2A-2 must implement reviewed Decision publication: mandatory lifecycle gating, safe optional-field handling, filtering/dispositions, deterministic public `DEC-xxx` IDs and sorting, and fail-closed handling when all originally nonempty Decisions are excluded.
- Open Issues, production activation, live provider behavior, and the full 05.2C offline regression are not part of this batch.
- V15 remains a semantic model verifier, not a formal entailment proof. Scripted-provider tests establish deterministic contract handling, not real-provider accuracy or omission recall.
