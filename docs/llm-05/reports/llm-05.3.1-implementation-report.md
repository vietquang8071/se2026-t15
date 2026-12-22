# LLM-05.3.1 Implementation Report

## Result

Completed the requested 05.3A Action temporal adapter gap and added focused evidence for Action profile parity and the exact CR-01 family-pair cardinality. The merged 05.2 baseline already contained the four-module relationship, immutable conflict, duplicate, disposition, recomputation, and final-publication safeguards; those paths were reviewed and exercised without duplicating or weakening them.

One temporal gap was corrected: a source-grounded Action deadline marked `uncertain/conflicting_deadlines` was being cleared before the adapter could publish the contract-required unresolved result. Such a deadline is now retained only when its exact raw span matches its own cited transcript sources. The final temporal resolution remains unresolved, contains no date or context-source transfer, and keeps only the expression claim's own source IDs.

### P1 correction after `d56cbf3`

The initial retention change used raw-span matching as its only additional gate. That proves textual grounding, but not that the deadline belongs to the Action. V15 instructions now require positive own-source grounding, exact Action/target/scope/occurrence/temporal-role binding, full preservation of material conditions/qualifiers/negation, alternatives concerning the same Action deadline, uncertainty limited to temporal determination, and safe representation of the established commitment. Other-task dates, dependencies, unrelated events, ambiguous targets and omitted qualifiers must use another compatible V15 verdict.

Publication still treats those semantics as a verifier assessment; it adds no semantic substring heuristic. Retention additionally requires exact resource integrity, request/revision/target binding, a supported Action task, no conflicting relationship on the expression, and valid own-source raw-span matching. Conflicting-deadline retention accepts only the new exact V15 digest `3c733d05a759e55e3688d545d85b523a020b98e9f6e99617817ed235a3459662`. The original FC-D01 digest remains authorized; the new exact bundle is also authorized for FC-D01 because its approved instruction is preserved verbatim. Unapproved or stale resources and missing spans clear the optional expression and resolution; unsupported Action core claims fail through the existing mandatory boundary. The uncertainty branch never calls the calendar resolver.

## Contract traceability

| Contract area | Implementation and evidence |
|---|---|
| TC-07, TC-09.3/09.5; CR-04, CR-10, CR-18; FC-D01 | FOUR_MODULE continues to use Temporal Resolver v2 and the existing grammar, request/revision-bound verified claims and contexts, source-span checks, and per-target eligibility. The V15 instruction now specifies the same-Action semantics required for `uncertain/conflicting_deadlines`; dependency-only retention remains gated by the preserved FC-D01 digest and the compatible current digest. Conflict retention uses only the new exact resource digest. Prompt version and reason matrix remain `evidence-v1.5` and unchanged. Tests cover exact semantics text, resource mismatch, missing own-span, no calendar call, exact unresolved fields/provenance, and review order. |
| Action result parity | `test_action_temporal_http_matches_explicit_temporal_profile` compares independently specified public outcomes for exact ISO, anchored weekday, date range, insufficient context, unsupported ordering expression, negated qualifier, and N09 Action dependency-only input. `test_action_temporal_context_union_matches_explicit_temporal_profile` checks verified context completion and ordered provenance. Both use scripted verifier outcomes and hand-authored expected results; no expected date is computed from the resolver under test. |
| TC-05/06/07/09; CR-01 | The existing eight conflict families and pair validation were preserved. The new `test_cr01_conflict_matrix_has_exact_allowed_and_forbidden_pair_counts` asserts 8 families, 36 unordered pairs, 16 permitted pairs and 20 forbidden pairs; the existing parameterized `test_conflict_matrix` checks each pair. Existing tests continue to enforce distinct duplicate and same-temporal-target rules. |
| CR-17 conflict processing | Existing tests exercise immutable-snapshot conflict handling, input-order-independent outcomes, independent temporal results, safe downgrades, and fail-closed mandatory conflicts. See `test_grouped_conflicts.py`, including `test_conflicting_issue_raisers_are_both_cleared_from_immutable_snapshot`, `test_explicit_conflict_equal_dates_does_not_disappear`, and the temporal multi-edge cases. |
| Direct representatives and publication | Existing duplicate and final-publication suites cover conservative direct representatives, material/temporal semantics, own-source evidence, valid module overlap, original target dispositions, Strict Absence, deterministic recomputation, and validation before public response construction. See `test_grouped_duplicates.py` and `test_grouped_final_publication.py`, including tampering, dangling/wrong representative, revision substitution, and final temporal downgrade cases. |
| Errors and trusted state | The targeted suite also retains invalid relationship, unsafe conflict, mutated trusted state, source mismatch, and publication integrity coverage at the existing structured-output or internal-error boundaries. |

Repeated validation/recomputation was reviewed. The repeated checks guard distinct transitions from verified inputs through conflict/duplicate transformations to final public state, including nested mutable state. No safely removable redundant pass was established, so integrity checks were left intact.

## Canonical temporal matrix applicability

The canonical 100 case IDs and their existing test-node trace remain documented in `docs/llm-04/llm-04.4-temporal-acceptance-report.md`; no IDs or applicability were changed. The targeted command below reran the resolver matrix cases, temporal safeguard/HTTP cases, and the 05.3 Action parity cases. It is targeted evidence, not a fresh execution of every test node in the 100-case mapping and not a claim of 100/100 acceptance. The existing acceptance report records 98 historical passes and two deferred cases.

N09 Action is required and was exercised by the existing `test_matrix_resolver_cases[N09]` and `test_matrix_safeguard_and_contract[N09-due]` nodes, as well as the new Action profile-parity dependency-only case. The N09 Follow-up subcase and X13 remain explicitly deferred; generic resolver handling of the shared phrase does not close their Follow-up integration requirements.

## Validation

All commands ran in the locked offline environment from `apps/llm-service` with the repository's existing environment and cached dependencies.

Focused regressions:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q \
  tests/integration/test_grouped_safeguards.py::test_uncertain_conflicting_deadline_is_retained_as_unresolved \
  tests/integration/test_grouped_safeguards.py::test_uncertain_conflicting_deadline_without_own_raw_span_is_cleared \
  tests/unit/services/test_four_module_policy.py::test_cr01_conflict_matrix_has_exact_allowed_and_forbidden_pair_counts \
  tests/integration/test_grouped_http.py::test_action_temporal_http_matches_explicit_temporal_profile \
  tests/integration/test_grouped_http.py::test_action_temporal_context_union_matches_explicit_temporal_profile
```

Result at `d56cbf3`, before the P1 correction: **12 passed in 42.25s**.

Affected temporal, safeguard, relationship, conflict, duplicate, publication, and HTTP integration set:

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q \
  tests/unit/services/test_temporal_resolver.py \
  tests/unit/services/test_temporal_safeguards_v2.py \
  tests/unit/services/test_grouped_verification_v15.py \
  tests/unit/services/test_four_module_policy.py \
  tests/integration/test_temporal_acceptance_044.py \
  tests/integration/test_grouped_safeguards.py \
  tests/integration/test_grouped_conflicts.py \
  tests/integration/test_grouped_duplicates.py \
  tests/integration/test_grouped_publication.py \
  tests/integration/test_grouped_final_publication.py \
  tests/integration/test_grouped_response_builder.py \
  tests/integration/test_grouped_http.py
```

Result at `d56cbf3`, before the P1 correction: **1,349 passed in 396.32s**. This is not the validation result for the P1 correction below.

### P1 correction targeted validation

```text
env UV_CACHE_DIR=/tmp/llm-uv-cache uv run --locked --offline --extra test python -m pytest -q \
  tests/unit/prompts/test_evidence_registry_v15.py \
  tests/unit/prompts/test_grouped_evidence_renderer.py \
  tests/unit/services/test_grouped_verification_v15.py \
  tests/unit/services/test_temporal_safeguards_v2.py \
  tests/integration/test_grouped_safeguards.py \
  tests/integration/test_temporal_acceptance_044.py \
  tests/integration/test_grouped_http.py::test_action_temporal_http_matches_explicit_temporal_profile \
  tests/integration/test_grouped_http.py::test_action_temporal_context_union_matches_explicit_temporal_profile \
  tests/integration/test_grouped_http.py::test_conflicting_temporal_results_are_downgraded_in_http
```

Result: **948 passed in 89.05s**. The prompt assertions are verifier-instruction tests. Publication cases use scripted verdicts to test safe routing, not model semantic accuracy. The suite includes existing dependency-only, supported deadline, context, and explicit TEMPORAL regressions. `git diff --check` is run for this correction before commit.

## Limitations and remaining work

- Tests use deterministic fixtures and scripted provider/verifier responses; the verifier-instruction assertions establish prompt content, not that a live model reliably follows it. They do not establish model semantic quality or live-provider behavior.
- Full regression and milestone acceptance remain deferred to LLM-05.3.2. No paid evaluation, live call, activation, Contract v1 change, grammar change, or production-default change was made. TEMPORAL remains the production default.
- N09 Follow-up and X13 remain deferred as required. This report does not claim canonical 100-case fresh acceptance.
