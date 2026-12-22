# LLM-05.3.2 Implementation Report

## Consolidated LLM-05.3 exit assessment

The 05.3.1 report documents the Action temporal adapter, cross-module relationship safeguards, publication revalidation, and P1 conflicting-deadline correction. This increment completes 05.3E request-scoped diagnostics and the four-module scripted HTTP acceptance scenario, then corrects the findings from `c8ae189` and the final diagnostics findings from `e15ec0c`. The latest locked offline regression passed with 3,280 tests.

Canonical temporal evidence is now reconciled against the actual full-suite JUnit nodes. N09 Action is required and passed. N09 Follow-up and X13 remain deferred as required, so this report does not claim complete canonical temporal acceptance.

The combined 05.3 implementation is complete for the in-scope work, with N09 Follow-up and X13 applicability explicitly deferred and no claim of model semantic accuracy. TEMPORAL remains the production default. There was no Contract v1 change, live provider call, paid evaluation, production activation, or merge.

## Changes

### Temporal trace source ordering after `25395fe`

The trace validator compared normalized temporal evidence directly with the provider's original candidate order. A valid candidate listing transcript sources in reverse order could therefore cause an otherwise successful evaluation trace to be discarded. Validation now reconciles the original candidate with its bound raw-expression claim using the source validator's `(start, transcript order)` rule, then checks independent and publication provenance against that claim. The original candidate remains unchanged; missing, duplicate, foreign, substituted and incorrectly ordered evidence is rejected.

Diagnostics-enabled HTTP regression covers reverse source ordering for a normal exact date, conflict clearing and conflict downgrade. It checks original candidate order, canonical claim and resolution sources, sink delivery, enabled/disabled response equivalence and mutated provenance. These scripted cases do not measure model semantic accuracy.

### Final diagnostics corrections after `e15ec0c`

Temporal trace validation had assumed every resolution used only expression sources and that every snapshot retained the candidate's original temporal sources. This discarded valid traces when verified context contributed to an exact date or range, or when a deadline was safely cleared. Validation now checks the transcript-ordered union for resolved expressions using supported context, expression-only provenance for unresolved results, and the separate independent and publication states for conflicts and clearing. It does not recompute dates or rerun publication.

Candidate content captured before source validation previously had only a snapshot-local digest. A failed stage could therefore be paired with substituted content and a recomputed local digest. The generation stage now records a separate digest over the execution, plan, stage identity and parsed content immediately after parsing. The existing stage observation integrity covers it; snapshot validation reconciles it with the candidate. The existing source-validated candidate binding remains separate, and parsing failures have no candidate observation.

Diagnostics-enabled HTTP tests assert sink delivery for context-assisted exact dates and ranges, unresolved deadlines, missing and safely cleared deadlines, and conflict downgrades. They exercise invalid provenance and failed-stage candidate substitution with a recomputed local binding. These scripted tests establish diagnostic behavior, not model semantic accuracy.

### Pending temporal conflicts after `d895a67`

The previous diagnostic validator assumed every non-null raw expression had verified expression sources and required identical independent and conflict-stage Action targets. A safeguarded Action can instead hold an invalid raw span temporarily while its verified conflict relationships are pending. Conflict processing may clear that expression or reject the Action, so either assumption could discard a valid trace.

Independent temporal snapshots now capture the actual pending relationships from the safeguarded state without presenting candidate source references as verified temporal evidence. Validation binds them to the original Action and verified relationship inventory, supported raw claim, invalid own-source span, request and execution through the existing stage and publication bindings. A successful conflict stage must clear the pending expression or record rejection of that exact Action for invalid raw evidence; added or unexplained missing temporal targets are rejected. Partial failure traces retain the available independent state without fabricating a conflict outcome. This changes diagnostics only and does not rerun temporal or publication processing.

Diagnostics-enabled HTTP cases reuse the pending conflict fixtures for safe clearing, rejection alongside another publishable Action, and terminal failure. They assert sink delivery, compare enabled and disabled business responses allowing actual processing timestamps to differ, and exercise substituted pending relationships, unexplained target removal and invalid dispositions. Scripted verdicts do not establish model semantic accuracy.

### Stage telemetry

`GenerationStageMetadata` now records a unique stage execution ID, effective generation settings, monotonic elapsed time, finish/failure categories, separately reported reasoning tokens, reported cost, upstream route, artifact/source-valid counts, verifier claim/relationship counts, and a SHA-256 digest of the actual rendered messages. The observation binding includes these fields and the execution/stage association.

OpenRouter measurements are captured only when actually returned. Missing or invalid token, reasoning, cost, model, and route observations remain null; valid zero values survive. Truncation and other applicable response-validation errors carry typed sanitized observations without response bodies or generated content. Existing required input/output usage validation is unchanged. Public Contract v1 token aggregation continues to expose only the historical input/output totals.

Started calls that fail retain only their observed fields and a failed stage record. Not-started stages are absent. A successful generation stage remains distinct from terminal request success.

### Request-scoped evaluation trace

Added typed `llm05-trace-v1` snapshots and injection through the explicit grouped-service composition boundary. Snapshot sections capture the execution plan, parsed original candidates, bound claim inventory, validated verdicts and relationships, independent and publication temporal outcomes, available publication dispositions, public target mapping, and terminal outcome.

Snapshots are disabled by default. Content capture requires a caller-owned sink and explicit `SyntheticEvaluationAuthorization`; each session binds its request, meeting, transcript revision, execution attempt, stage records, and response digest. A supplied runtime digest is retained; `generation_fingerprint` remains null until a future authorized composition supplies the complete TC-10.11 identity. Snapshot sink/notification failures do not change extraction results. No global collector, persistent audit store, public debug endpoint, raw production logging, secrets, malformed provider payloads, or chain-of-thought were added.

Failure snapshots retain only completed observations. Tests cover verifier provider failure, truncation, invalid candidate output, request timeout, cancellation, Strict Absence, and terminal categories for unsafe conflicts, unavailable representatives, and internal invariants. Failed traces do not invent verifier results, later stages, successful response digests, or complete publication dispositions.

Public topic mappings now identify their response locations (for example, `meeting_summary.key_topics[0]`) and map those locations to the original candidate target IDs. Candidate snapshots carry the actual stage ID and the existing request-plan/content binding; failed source-validation stages capture this content binding at observation time. Trace validation checks exact verifier claim coverage, verdict identity, relationship endpoint rules, effective stage masks/budgets, temporal provenance, disposition basis/representatives, and deterministic public target mapping against the captured originals and trusted publication integrity. Successful traces still require complete original-target disposition accounting.

The request/prompt-plan digest remains available internally through each stage's `plan_binding`. It is not used as `generation_fingerprint`.

### Corrective findings from `c8ae189`

| Finding | Root cause | Correction | Regression evidence |
|---|---|---|---|
| P1: provider-failure telemetry loss | OpenRouter raised on `finish_reason=length` before parsing usage/model/route, and `ProviderError` had no typed observation payload. Grouped exception handlers retained only the finish category. | Added sanitized typed `ProviderObservations`, captured before applicable envelope failures, and carried partial observations into failed extraction and verifier stage records. Truncated/malformed responses still fail with the same provider exception types and public error mapping; no response content is attached. | Mock HTTP through the actual `OpenRouterAdapter` covers extraction and verification truncation with valid, missing, zero, and malformed measurements, verifies no later generation/completion notification, and checks malformed-finish observations. |
| P2: evaluation snapshot binding gaps | Candidate snapshots carried content without invocation identity; trace validation mostly checked types/counts; claims, verdicts, relationships, plans, temporal results, dispositions, and public mapping could be structurally valid but substituted. | Bound candidate content to actual stage IDs and existing plan bindings, carried extraction/verifier integrity bindings into snapshots, reused V15 claim/relationship validators, and reconciled plans/publication projections with request-bound stages and trusted publication state. Partial traces remain partial. | Mutation and substitution tests cover valid-but-altered candidate content, failed-source candidate capture, missing/changed claims or verdicts, foreign relationship endpoints, plan budgets, temporal targets, disposition basis, public IDs, and another execution attempt. |
| P2: generation fingerprint mislabeled | `_build_trace` copied the prompt-plan integrity digest into the field defined by TC-10.11 for a complete generation identity. | Kept the plan digest in internal stage `plan_binding`; leave `generation_fingerprint` null until a future authorized composition provides the complete identity. No runtime identity or placeholder hash was introduced. | The authorized trace test supplies a runtime digest, asserts the generation fingerprint remains null, and verifies stage plan bindings remain available. A mutation test rejects a fabricated fingerprint. |

### Four-module HTTP scenario

Added a scripted Overview v11 scenario across `meeting_summary`, `action_items`, `decision_log`, and `open_issues`. It checks the grounded Friday Action deadline, unresolved API timeout issue, finalized text-windowing decision, and exclusion of the uncommitted release proposal. The six Contract v1 module slots remain present, with deferred Follow-up and Timeline slots null. It checks the three-call combined flow, original target dispositions, source IDs and timestamps, public ID-to-target mappings, and that Group A hints remain labeled unverified while Group B receives the complete transcript.

Existing HTTP mask tests exercise three calls when both generation groups are needed, two for either group alone, and zero for unsupported capability masks. The integration set also covers enabled/disabled response equivalence, concurrent request isolation, partial failure traces, and notification failure isolation. Exhaustive 63-mask acceptance remains in 05.4D.

## Contract traceability

| Contract | Evidence |
|---|---|
| TC-09; CR-17 | Diagnostic temporal snapshots preserve independent results and validate context source order, unresolved expression-only sources, safe clearing, and conflict downgrades. The HTTP tests assert an authorized sink receives the trace. |
| TC-10.10; CR-14; CR-20 | The stage observation integrity binds the parsed candidate to the request execution and stage before source validation, including failed-stage observations. Substitution with a recomputed snapshot-local binding is rejected. |
| TC-10.10, CR-14, CR-20 | Stage identity and configuration binding, actual-only measurements, prompt digest, sanitized failure categories, started-stage accounting, terminal outcome, response digest, and typed request-local snapshots. See `grouped_execution_models.py`, `grouped_orchestration.py`, `grouped_evidence.py`, and `grouped_diagnostics.py`. |
| TC-10.10 diagnostic authorization and isolation | Factory requires both an explicit synthetic authorization and a sink; default composition has no trace factory. Concurrency, sink failure, notification failure, and response equivalence are covered in `test_grouped_http.py`. |
| Partial failure behavior | Provider failure, timeout, cancellation, truncation, invalid output, Strict Absence, and internal publication errors preserve only available state. Existing error codes/statuses and fail-fast behavior remain in force. |
| Overview v11 §4, Contract v1 | `test_overview_v11_cross_module_http_acceptance_scenario` checks the all-four-module scripted flow, deferred slots, artifacts, provenance, call count, and trace disposition/mapping. Existing HTTP tests cover representative masks and unsupported requests. |
| 05.3A/05.3D carry-forward | The [05.3.1 report](llm-05.3.1-implementation-report.md) covers TC-07/09 Action temporal behavior, FC-D01 authorization, CR-01/CR-17 conflict behavior, conservative representatives, and publication revalidation. The full run below includes those temporal, safeguard, relationship, conflict, duplicate, and publication tests. |

No repeated publication validation was removed. Diagnostic hooks observe already-computed stage results and do not rerun validation or temporal resolution.

## Canonical temporal applicability

The 100 canonical IDs and their existing node references in [the canonical acceptance report](../../llm-04/llm-04.4-temporal-acceptance-report.md) are unchanged. Reconciliation against the final JUnit output matched all 100 IDs to 110 unique referenced test nodes; all 110 were present and passed. This test-node evidence does not establish model semantic accuracy or close the explicitly deferred applicability cases:

| Canonical IDs / subcase | Actual result and disposition |
|---|---|
| P01–P10, B01–B10 | All mapped nodes passed. |
| N01–N08, N10–N11 | All mapped nodes passed. |
| N09 Action | Required `test_matrix_safeguard_and_contract[N09-due]` passed; Action profile parity is also covered by 05.3.1 evidence. |
| N09 Follow-up | Deferred. The due-date node does not establish Follow-up publication behavior. |
| E01–E12 | All mapped nodes passed. |
| X01–X12, X14–X57 | All mapped nodes passed. |
| X13 | Deferred. Its generic unresolved-grammar resolver parameter ran and passed in the full suite, but that node does not close the Follow-up integration acceptance. |

The mapping reports executed test nodes, not model semantic accuracy. HTTP acceptance uses scripted providers/verdicts; prompt assertions establish instruction content only. No result here claims that an actual model reliably follows the semantic instructions.

## Validation

All Python checks ran from `apps/llm-service` in the locked offline environment.

For the temporal source-ordering correction, the new HTTP regression passed **3 cases in 49.02s**. The affected diagnostics, temporal context, HTTP, conflict and final-publication tests then ran:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q tests/unit/services/test_grouped_diagnostics.py tests/unit/services/test_temporal_context.py tests/integration/test_grouped_http.py tests/integration/test_grouped_conflicts.py tests/integration/test_grouped_final_publication.py
```

Result: **206 passed in 523.27s**. No new full regression was run for this correction. The full 3,280-test run and canonical mapping below are historical evidence from `d895a67`; N09 Follow-up and X13 remain deferred.

For the pending temporal correction, the three new diagnostics-enabled HTTP scenarios passed (**3 passed in 18.38s**). The affected HTTP, conflict, final-publication and diagnostics suites then ran together:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q tests/integration/test_grouped_http.py tests/integration/test_grouped_conflicts.py tests/integration/test_grouped_final_publication.py tests/unit/services/test_grouped_diagnostics.py
```

Result: **173 passed in 381.85s**. No new full regression was run for this diagnostics-only correction; the 3,280-test full run and canonical mapping below are evidence from `d895a67`. N09 Follow-up and X13 remain deferred, and the scripted tests do not establish live model semantic accuracy.

For the final diagnostics corrections, the affected diagnostics, HTTP and stage-model run passed **174 tests in 174.77s** before the final review-invariant additions. The focused temporal and candidate cases passed **14 tests in 66.38s** after those additions. An earlier full run was interrupted before completion to include the review-invariant additions. The final full run was:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q --junitxml=/tmp/llm-05.3.2-final-diagnostics.xml
```

It completed with **3,280 passed in 510.04s**. Reconciliation of the 100 canonical rows against this JUnit matched 110 referenced test nodes with none missing; N09 Action's `test_matrix_safeguard_and_contract[N09-due]` passed. N09 Follow-up and X13 applicability remain deferred. `git diff --check` was run after the report update.

The following results describe the preceding corrective batch at `e15ec0c`:

The affected targeted run covered provider observations, trace binding, grouped HTTP, verifier, and stage metadata tests:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q \
  tests/unit/providers/test_openrouter.py \
  tests/unit/services/test_grouped_execution_models.py \
  tests/unit/services/test_grouped_diagnostics.py \
  tests/integration/test_grouped_http.py \
  tests/integration/test_grouped_verification.py
```

Result: **309 passed in 200.71s**. The updated legacy truncation assertion was also run separately: **1 passed in 0.32s**.

The first full run produced **3,276 passed and one failure** because an older test still expected model/token observations to be null on truncation. The test was updated to assert the available provider observations, and its isolated rerun passed. The final full locked offline regression then completed with JUnit output:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q --junitxml=/tmp/llm-05.3.2-p1-p2-junit.xml
```

Final result: **3,277 passed in 565.56s**. JUnit contained 3,277 test nodes. The 100 canonical ID mappings referenced 110 unique JUnit nodes; all were present and passed. N09 Action was explicitly required and passed at `test_matrix_safeguard_and_contract[N09-due]`. N09 Follow-up remains deferred, and the generic X13 resolver node ran and passed but does not establish Follow-up applicability; X13 remains deferred.

`git diff --check` passed for that corrective batch.

## Limitations and remaining 05.4 work

- The optional runtime SHA is caller-supplied and null unless supplied. `generation_fingerprint` remains null because this composition does not provide the full TC-10.11 identity; 05.4 runtime identity, freeze, runner, and reuse work remains deferred.
- Diagnostics are in-memory and best-effort. This does not implement the evaluation runner, selection/reuse workflow, freeze process, persistent trace store, or a production observability system.
- The HTTP mask tests are representative; exhaustive 63-mask acceptance is deferred to 05.4D.
- N09 Follow-up and X13 remain deferred. Scripted acceptance does not measure live model semantic reliability. No live calls, paid evaluation, retries, repair flow, production activation, new temporal grammar, or deferred modules were introduced.
