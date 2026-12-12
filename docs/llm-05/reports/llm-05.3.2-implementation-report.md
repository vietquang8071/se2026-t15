# LLM-05.3.2 Implementation Report

## Consolidated LLM-05.3 exit assessment

The 05.3.1 report documents the Action temporal adapter, cross-module relationship safeguards, publication revalidation, and P1 conflicting-deadline correction. This increment completes 05.3E request-scoped diagnostics and the four-module scripted HTTP acceptance scenario. The final locked offline regression passed. No unresolved regression was found.

Canonical temporal evidence is now reconciled against the actual full-suite JUnit nodes. N09 Action is required and passed. N09 Follow-up and X13 remain deferred as required, so this report does not claim complete canonical temporal acceptance.

The combined 05.3 implementation and offline validation are complete for the in-scope work. TEMPORAL remains the production default. There was no Contract v1 change, live provider call, paid evaluation, production activation, or merge.

## Changes

### Stage telemetry

`GenerationStageMetadata` now records a unique stage execution ID, effective generation settings, monotonic elapsed time, finish/failure categories, separately reported reasoning tokens, reported cost, upstream route, artifact/source-valid counts, verifier claim/relationship counts, and a SHA-256 digest of the actual rendered messages. The observation binding includes these fields and the execution/stage association.

OpenRouter measurements are captured only when actually returned. Missing or invalid optional reasoning, cost, and route observations remain null; an unrepresentably large cost is treated as unavailable. Existing required input/output usage validation is unchanged. Public Contract v1 token aggregation continues to expose only the historical input/output totals.

Started calls that fail retain only their observed fields and a failed stage record. Not-started stages are absent. A successful generation stage remains distinct from terminal request success.

### Request-scoped evaluation trace

Added typed `llm05-trace-v1` snapshots and injection through the explicit grouped-service composition boundary. Snapshot sections capture the execution plan, parsed original candidates, bound claim inventory, validated verdicts and relationships, independent and publication temporal outcomes, available publication dispositions, public target mapping, and terminal outcome.

Snapshots are disabled by default. Content capture requires a caller-owned sink and explicit `SyntheticEvaluationAuthorization`; each session binds its request, meeting, transcript revision, execution attempt, stage records, and response digest. A supplied runtime digest is retained; the generation identity is the existing request/prompt-plan integrity digest. Snapshot sink/notification failures do not change extraction results. No global collector, persistent audit store, public debug endpoint, raw production logging, secrets, malformed provider payloads, or chain-of-thought were added.

Failure snapshots retain only completed observations. Tests cover verifier provider failure, truncation, invalid candidate output, request timeout, cancellation, Strict Absence, and terminal categories for unsafe conflicts, unavailable representatives, and internal invariants. Failed traces do not invent verifier results, later stages, successful response digests, or complete publication dispositions.

Public topic mappings now identify their response locations (for example, `meeting_summary.key_topics[0]`) and map those locations to the original candidate target IDs. Successful trace validation rejects incomplete original-target disposition accounting and duplicate public or target mappings.

### Four-module HTTP scenario

Added a scripted Overview v11 scenario across `meeting_summary`, `action_items`, `decision_log`, and `open_issues`. It checks the grounded Friday Action deadline, unresolved API timeout issue, finalized text-windowing decision, and exclusion of the uncommitted release proposal. The six Contract v1 module slots remain present, with deferred Follow-up and Timeline slots null. It checks the three-call combined flow, original target dispositions, source IDs and timestamps, public ID-to-target mappings, and that Group A hints remain labeled unverified while Group B receives the complete transcript.

Existing HTTP mask tests exercise three calls when both generation groups are needed, two for either group alone, and zero for unsupported capability masks. The integration set also covers enabled/disabled response equivalence, concurrent request isolation, partial failure traces, and notification failure isolation. Exhaustive 63-mask acceptance remains in 05.4D.

## Contract traceability

| Contract | Evidence |
|---|---|
| TC-10.10, CR-14, CR-20 | Stage identity and configuration binding, actual-only measurements, prompt digest, sanitized failure categories, started-stage accounting, terminal outcome, response digest, and typed request-local snapshots. See `grouped_execution_models.py`, `grouped_orchestration.py`, `grouped_evidence.py`, and `grouped_diagnostics.py`. |
| TC-10.10 diagnostic authorization and isolation | Factory requires both an explicit synthetic authorization and a sink; default composition has no trace factory. Concurrency, sink failure, notification failure, and response equivalence are covered in `test_grouped_http.py`. |
| Partial failure behavior | Provider failure, timeout, cancellation, truncation, invalid output, Strict Absence, and internal publication errors preserve only available state. Existing error codes/statuses and fail-fast behavior remain in force. |
| Overview v11 §4, Contract v1 | `test_overview_v11_cross_module_http_acceptance_scenario` checks the all-four-module scripted flow, deferred slots, artifacts, provenance, call count, and trace disposition/mapping. Existing HTTP tests cover representative masks and unsupported requests. |
| 05.3A/05.3D carry-forward | The [05.3.1 report](llm-05.3.1-implementation-report.md) covers TC-07/09 Action temporal behavior, FC-D01 authorization, CR-01/CR-17 conflict behavior, conservative representatives, and publication revalidation. The full run below includes those temporal, safeguard, relationship, conflict, duplicate, and publication tests. |

No repeated publication validation was removed. Diagnostic hooks observe already-computed stage results and do not rerun validation or temporal resolution.

## Canonical temporal applicability

The 100 canonical IDs and their existing node references in [the canonical acceptance report](../../llm-04/llm-04.4-temporal-acceptance-report.md) are unchanged. A JUnit reconciliation found all 100 listed row nodes in the full-suite output, and each selected node reported passed. That node-level result does not close the explicitly deferred applicability cases:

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

The affected targeted rerun covered grouped HTTP diagnostics, stage metadata, provider parsing, the Overview v11 scenario, and timeout/cancellation compatibility:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q \
  tests/integration/test_grouped_http.py::test_partial_verification_failure_keeps_only_observed_trace_sections \
  tests/integration/test_grouped_http.py::test_truncated_provider_observations_are_kept_in_failed_stage_trace \
  tests/integration/test_grouped_http.py::test_invalid_candidate_output_records_failed_stage_without_candidate_snapshot \
  tests/integration/test_grouped_http.py::test_request_timeout_and_cancellation_are_recorded_without_fake_stages \
  tests/integration/test_grouped_http.py::test_service_timeout_during_publication \
  tests/integration/test_grouped_http.py::test_cancellation_propagates \
  tests/integration/test_grouped_http.py::test_overview_v11_cross_module_http_acceptance_scenario \
  tests/integration/test_grouped_http.py::test_authorized_evaluation_trace_is_typed_request_bound_and_response_equivalent \
  tests/unit/providers/test_openrouter.py::test_unrepresentably_large_reported_cost_remains_unavailable
```

Result: **9 passed in 32.43s**. An earlier expanded affected run exposed timeout-category and diagnostics-disabled call-signature issues; both were corrected before this rerun and the final full regression.

Final full locked offline regression, run once with JUnit output:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q --junitxml=/tmp/llm-05.3.2-junit.xml
```

Result: **3,261 passed in 527.50s**. JUnit contained 3,261 test nodes; all 100 selected canonical mapping nodes were present and passed. The explicit N09 Follow-up and X13 dispositions above remain deferred.

`git diff --check` passed after the implementation changes and was rerun after this report was added.

## Limitations and remaining 05.4 work

- The optional runtime SHA is caller-supplied and null unless supplied; this increment does not compute a full runtime/environment fingerprint. The generation fingerprint binds the current request/prompt execution plan, not the complete 05.4 provenance manifest or freeze record.
- Diagnostics are in-memory and best-effort. This does not implement the evaluation runner, selection/reuse workflow, freeze process, persistent trace store, or a production observability system.
- The HTTP mask tests are representative; exhaustive 63-mask acceptance is deferred to 05.4D.
- N09 Follow-up and X13 remain deferred. Scripted acceptance does not measure live model semantic reliability. No live calls, paid evaluation, retries, repair flow, production activation, new temporal grammar, or deferred modules were introduced.
