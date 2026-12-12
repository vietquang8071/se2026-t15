# LLM-05.4.2 Offline Acceptance Report

## Result and tested tree

Report date: 2026-12-13.

The requested offline regression and both dataset validators pass on the local worktree based on `98db11af95ef56b19e06263e3398e7c20d222eea` on `feature/llm-05-evaluation-framework`. The implementation diff SHA-256 (workflow, scorer, and affected tests) is `0e8e3533d6e67a430fc0aabfab80996e1ab4bf562e06bf3b2b2db66d31cc9df8`. The tree is uncommitted. The FOUR_MODULE scripted preflight runtime identity is `d51d2dd1d6a22bea1e41db1f01a8fe874f99c8c087e78b7c57cbd7e424b52a13`; no generation phase ran, so `evaluation_fingerprint` is null.

This records offline engineering evidence only. It does not establish model quality, live provider capability, D15 acceptance, holdout access, Combined safety acceptance, or production readiness. The approved provisional §11.4 boundaries remain in force.

## Corrections and coverage added

- Normal Grouped and Combined reporting now derives relationship review units from every emitted trace relationship, whether or not gold contains curated relationships and whether publication produced a response. A failed publication after verification keeps its trace-bound review inventory and can be scored offline.
- Relationship endpoints require reviewed mappings to gold identities. A curated positive emitted and reviewed as supported is a TP; a duplicate emission, curated negative, or unsupported emission is an FP; each unmatched curated positive is an FN. Aggregate reviewed-relation precision credits supported outside-set emissions and includes every reviewed emission in its denominator. Per-kind curated precision and all recall denominators remain gold-bound; outside-set emissions never become curated TPs or recall positives. Unresolved mappings are reported and fail precision closed. No all-pairs true negatives are added. Probe scoring is unchanged.
- The paired runner regression asserts the exact six Combined IDs, request and gold equivalence for each pair, six Grouped plus six Combined paired rows, and keeps `MEDIUM-03-grouped-en` in the 21-row Grouped evaluation and English report only.
- The fake-provider HTTP integration now iterates all 15 supported masks, asserts exact six-slot response masks and stage sequences, and sums 37 successful generations. It exhaustively rejects all 48 unsupported nonempty masks as `400 VALIDATION_ERROR` before any provider call. Empty and invalid module requests are separate checks.
- The existing `ci-llm` job now runs four-module dataset validation after historical dataset validation; no second workflow was added.

## Validation performed

Commands ran from `apps/llm-service` with the locked Python 3.12 environment.

| Command | Observed result |
|---|---|
| `uv sync --locked --extra test --python 3.12` | Passed; resolved 30 packages, checked 27. |
| `uv run --locked --extra test pytest -q tests/evaluation/test_four_module.py` | **20 passed in 33.04s** on the final implementation/test tree. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_http.py -k 'real_http_composition_for_all_supported_masks or deferred_module_masks_rejected_without_generation or empty_and_invalid_module_requests_are_rejected_without_generation'` | **4 passed, 65 deselected in 62.97s**. Includes all 15 + 48 masks and empty/invalid requests. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_http.py::test_real_http_composition_for_all_supported_masks` | **1 passed in 59.42s** on the final response-mask assertion, including both deferred null slots. |
| `uv run --locked --extra test pytest -q` | **3,296 passed in 636.35s** on the final tree. |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | Passed: **16 cases** (10 development, 6 historical holdout records). |
| `uv run --locked --extra test python -m evaluation.four_module_runner validate-dataset` | Passed: **21 V4 draft requests, 4 synthetic verifier probes**. |
| `uv run --locked --extra test python -m evaluation.four_module_runner preflight smoke` | Passed without generation; emitted the scripted runtime identity recorded above. |
| `git diff --check` | Passed before report creation; final report diff check follows. |

One final full-suite attempt found a missing local `request` binding in the strengthened paired-case test (3,295 passed, 1 failed). The binding was restored, the 20-test evaluation suite passed, and the subsequent full locked run passed all 3,296 tests. Earlier focused runs also caught and corrected pending-review handling and optional unused candidate mappings; the final evaluation suite covers those paths.

## D14 subset, paired, probe, and temporal results

| Coverage | Evidence |
|---|---|
| Supported masks | **15/15** fake-provider HTTP requests pass with the exact requested mask reflected in the six public response slots; **37** observed fake generations in total (8 masks × 2 and 7 masks × 3). |
| Unsupported masks | **48/48** nonempty public masks containing deferred modules return `400 VALIDATION_ERROR`; provider generation count is zero. Empty and invalid requests independently return `400 VALIDATION_ERROR`, also with zero calls. |
| V4 | Validator accepts all **21** supplemental draft request variants. Assets and rubric thresholds were not changed. This is not official D15 data. |
| Paired comparison | The plan contains exactly the approved six Grouped and six Combined IDs, with equivalent request and gold for each pair. `MEDIUM-03-grouped-en` remains in overall Grouped/English reporting and outside the pairs. The paired report retains unavailable latency as null. |
| Probes | Validator accepts **VP-01–VP-04**. Probe fixtures and their scoring remain independent of normal relationship labels and provider inputs. No live probe inference occurred. |
| Canonical temporal matrix | The 100 canonical IDs and existing 110-test-node mapping remain unchanged. The final full suite passed. The node mapping is documented in [the LLM-04.4 acceptance report](../../llm-04/llm-04.4-temporal-acceptance-report.md) and reconciled in [the LLM-05.3.2 report](llm-05.3.2-implementation-report.md). Applicable resolver, safeguard, HTTP, profile-parity, and historical cases are included in the full suite. **N09 Action due-date passed. N09 Follow-up and X13 remain deferred, not passed.** This is deterministic scripted/unit evidence, not semantic model acceptance. |

## T01–T12 evidence map

The final full suite includes the existing D14 families; new coverage extends those suites rather than adding a parallel test framework.

| Family | Exercised coverage and primary suite references |
|---|---|
| T01 Contract and fixtures | Public schemas/error envelope, evaluation loaders and both dataset validators; `tests/contract/`, `tests/evaluation/test_llm05_loader.py`. |
| T02 Profiles and composition | Explicit LEGACY/TEMPORAL/FOUR_MODULE boundaries and TEMPORAL default; `tests/unit/services/test_pipeline_profile_b3.py`, `test_foundation_05_1b.py`, `test_grouped_planning.py`. |
| T03 Prompt and candidate schemas | Strict Candidate-v3 masks, malformed JSON, prompt boundaries; `tests/unit/parsing/`, `tests/unit/schemas/`, `tests/integration/test_prompt_candidate_flow.py`. |
| T04 Group execution and masks | Exhaustive 15 supported / 48 unsupported HTTP masks; `tests/integration/test_grouped_http.py`. |
| T05 Business qualification | Summary, Actions, Decisions, Open Issues, lifecycle and material conditions; grouped safeguard and publication tests. |
| T06 Evidence and Strict Absence | Source identity, verifier statuses, absence and fail-closed publication; `test_grouped_verification_v15.py`, `test_grouped_safeguards.py`, `test_grouped_final_publication.py`. |
| T07 Temporal regression | Canonical mapping, Action temporal parity and historical TEMPORAL behavior; `test_temporal_resolver.py`, `test_temporal_acceptance_044.py`, `test_grouped_http.py`. |
| T08 Deduplication and conflicts | Curated and production duplicate/conflict handling; `test_grouped_duplicates.py`, `test_grouped_conflicts.py`, `test_four_module.py`. |
| T09 Failure injection | Partial failure, malformed output, timeout, cancellation and no retry; grouped HTTP, provider and orchestration tests. |
| T10 Security and provenance | Injection boundaries, trace/request binding, isolation and sanitized errors; grouped diagnostics, candidate projection/orchestration and runtime tests. |
| T11 Generation configuration | Effective provider request values, model/profile identity and usage observations; `test_openrouter.py`, `test_grouped_execution.py`, runner runtime identity tests. |
| T12 Quality and evaluation | Scoring denominators, relationships, review/adjudication, authorization, replay, partial runs, offline rescoring; `tests/evaluation/test_four_module.py` and runner tests. |

## G01–G09 acceptance records

The records follow TC-10 acceptance fields. Every row has scope `D14/offline`; `runtime_sha256` is the scripted preflight identity above; `evaluation_fingerprint`, `reviewer_id`, and `reviewed_at` are null because there was no evaluation run or independent gate approval. G09 is supported by successful GitHub Actions run [#83, “CI”](https://github.com/vietquang8071/se2026-t15/actions/runs/49003981180), which ran against commit `242a8870caea06772b3f4bc67c553dafa02e766d`.

| Gate | Status | Expected | Observed / evidence refs | Notes |
|---|---|---|---|---|
| G01 Contract | passed | Public Contract v1, six slots, four supported and two deferred-null modules; error envelope unchanged. | Full locked suite; `tests/contract/`; `tests/integration/test_grouped_http.py::test_real_http_composition_for_all_supported_masks`. | No public contract change. |
| G02 Historical | passed | Explicit LEGACY and TEMPORAL compatibility; TEMPORAL remains production default. | Full locked suite; `tests/unit/services/test_pipeline_profile_b3.py`; `tests/unit/services/test_foundation_05_1b.py`; `tests/integration/test_verified_extraction_service.py`. | No profile activation or default change. |
| G03 Business | passed | Supported Summary, Actions, Decisions, and Open Issues paths retain qualification, lifecycle, absence, and publication behavior. | Full locked suite; grouped HTTP, safeguards, verification, duplicates/conflicts, and final-publication tests. | Fake/scripted providers establish deterministic behavior only. |
| G04 Module subsets | passed | 15 supported masks / 37 calls; 48 deferred masks rejected before provider invocation. | Focused HTTP run: 4 passed; exhaustive mask node; `tests/unit/services/test_grouped_planning.py`. | Empty and invalid inputs checked separately. |
| G05 Temporal | passed | Preserve 100 canonical cases; all applicable cases pass; N09 Follow-up and X13 deferred. | Full locked suite; canonical 100-to-110 node mapping in the linked LLM-04.4 and LLM-05.3.2 reports. | N09 Action due-date passed. Follow-up/X13 are not passed or reclassified. |
| G06 Evidence | passed | Mandatory fields/core, lifecycle, strict absence, relationships, and publication safety. | Full locked suite; grouped V15, safeguards, source validation, duplicates/conflicts, and final-publication tests; four-module relationship regressions. | No quality thresholds or dataset labels changed. |
| G07 Security / provenance | passed | Injection boundaries, identity binding, recomputation, isolation, cancellation, timeout, and sanitized failures. | Full locked suite; grouped diagnostics/HTTP, candidate projection/orchestration, prompt injection, and runtime contract tests. | Tests are offline and do not claim universal network isolation. |
| G08 Version / configuration | passed | Explicit profile/runtime identity, effective request configuration, usage observations, and fingerprints. | Full locked suite; `tests/unit/providers/test_openrouter.py`; `tests/integration/test_grouped_execution.py`; FOUR_MODULE preflight runtime hash. | Provider/model capability and billing controls remain unverified live. |
| G09 CI | passed | Full locked offline tests, both dataset validations, and required CI checks. | Local `pytest -q` passed 3,296; historical validator passed 16 cases; four-module validator passed 21 requests/4 probes; run [#83, “CI”](https://github.com/vietquang8071/se2026-t15/actions/runs/49003981180) completed successfully on this commit; `ci-app-integration`, `ci-web`, `ci-api`, `ci-audio`, and `ci-llm` all succeeded. | Workflow-dispatch run on exact tested commit. |

## Remaining boundaries and next action

- The official D15 obligations remain open: reviewed/frozen pilot gold and splits, 28 clean cases, fresh six-case holdout under approved custody, complete human review/adjudication, and the required live evaluation. V4 remains supplemental development data and does not substitute for official D15.
- §11.4 review encoding, runtime inventory, and replay protections remain provisional for scripted offline use. Live authorization, billing policy, fresh holdout custody, cross-run replay controls, and Combined safety acceptance remain blocked for owner approval.
- G10 live evaluation and G11 deployment/activation are pending. No live inference, API spending, fresh holdout access, or production activation occurred.
- Next: obtain owner approvals before any live or official acceptance work. Do not change the TEMPORAL production default before all required evidence and separate activation approval.
