# LLM-05.2B Implementation Report

**Branch:** `feature/llm-05-group-a`

**Baseline:** `0a5aeb2`

**Scope:** Open Issues extraction through V15 verification, deterministic publication, Contract v1 response, and explicit FOUR_MODULE HTTP composition

**Status:** Implemented; targeted and affected offline validation passed. Full Group A integration acceptance and full offline regression remain assigned to 05.2C.

## Delivery summary

The grouped pipeline now extracts source-valid Open Issue candidates using the existing Candidate-v3 schema and Group A generation stage. It preserves original indexes and source-invalid dispositions, projects request/revision-bound canonical claims, and sends exact artifact contexts to the shared V15 verifier. The verifier instructions now cover unresolved status at meeting end, assignment versus resolution, proposed remedies, partial resolution, reopening, deferment, attribution, explicit severity, and module-bound absence. The exact FC-D01 verifier bundle authorization digest was refreshed with the V15 resource change to `bb469023cc73b6d02fec9f495a7ca1c98782fb3e8e98d38dd3bc38359d03bf42`; dependency-only retention and stale-resource rejection remain intact.

Publication requires supported `issue_or_question` and `unresolved_state`. Only unsupported lifecycle verdicts with compatible `resolved` or `not_qualified` reasons can receive `lifecycle_excluded`, and only when core content is supported. Original-empty `issues` requires supported `issues.absence`; an originally nonempty module that has no viable retained Issue fails with `UNVERIFIED_EVIDENCE`. Absence targets remain separate from original artifact accounting.

Supported `raised_by` and `blocker_severity` are preserved. Uncertain and unsupported values are cleared with the approved ordered review reasons; absent attribution receives `claim_uncertain`, while absent severity adds no review reason. Removal checks evaluate all planned removals together and reject an Issue if a cleared assertion remains in its core or another retained field. Conflict operations use the original relationship snapshot, clear only optional Issue fields, and fail closed on mandatory conflicts. Duplicate selection requires direct representative coverage, bound supported core claims, and preservation of supported information and material uncertainty. It never copies fields or merges source references.

Final publication recomputes original targets, exact mandatory basis IDs, dispositions, retained Issue state, and verified-empty state. Contract v1 responses use `ISS-xxx`, status `Unresolved`, each retained artifact's own source IDs and earliest numeric source timestamp, then original index for ordering. The HTTP route enables `open_issues` only for the completed grouped FOUR_MODULE service. Historical profiles and deferred modules remain blocked; `TEMPORAL` remains the production default.

## Contract traceability

| Contract / boundary | Implementation and evidence |
|---|---|
| D03; roadmap 05.2B | Group A instructions address unresolved questions/blockers, unresolved state at meeting end, assignment and proposed solutions, partial scope, reopening, deferment, and no last-statement-wins. Independent review annotations cover these cases. |
| TC-01–02; §11.4 | Internal planning and the extraction prompt registry enable `open_issues` in Group A while reusing Candidate-v3. Incomplete modules remain blocked at HTTP until the completed publication boundary. Existing compact context layout is reused with the exact module key for absence. |
| TC-03.2–03.8; CR-22 | Source validation records original Issue indexes, normalizes source references, and retains source-invalid target dispositions. Claims use canonical `issues[i]` identities, always include `.issue_or_question` and `.unresolved_state`, include non-null optional claims, and emit `issues.absence` only for an originally empty requested array. Claim request/revision binding and source-valid hint projection are retained. |
| TC-04; TC-07.1–07.3; CR-03 | V15 requires a self-contained core and supported unresolved state, enforces exact coverage and reason compatibility, and checks relationships against the existing allowlists. Optional attribution/severity mappings preserve supported values, clear only when safe, and use existing review reason ordering. No claims or generation calls were added. |
| TC-05; CR-05; CR-17 | Issue duplicate edges are core-to-core within the same module and different original targets. Representatives require direct edges and preserve supported optional information and uncertainty. Conflict operations are simultaneous over the immutable verified relationship snapshot; mandatory core conflicts fail closed. Action and Issue overlap remains independent. |
| TC-06.1–06.7 | Mandatory lifecycle gates distinguish rejection from evidenced exclusion. Strict absence is bound to the original empty list only. Exhausted originally nonempty Issues fail. Typed final state recomputes every original artifact disposition; retained, lifecycle, rejection, source-invalid, and duplicate basis IDs use the approved claims. Trusted-state tampering maps to `INTERNAL_ERROR`. |
| TC-06.8; Contract v1 | Existing `OpenIssue` schema is reused. Python assigns `Unresolved` and consecutive `ISS-xxx`; ordering is based on earliest own source timestamp and original index. Original provenance and null/empty semantics are checked against the request. |
| HTTP and compatibility | Fake-provider HTTP coverage includes Issue-only, Group A mixed, Summary/Issue mixed, and all-four requests; Group A-only uses two calls and requests spanning both generation groups use three. Deferred masks and historical Decision/Issue requests are rejected before generation. Existing timeout, metadata, notification, error mapping, Summary/Action behavior, and TEMPORAL defaults remain covered. |
| TC-10 evaluation independence | Added hand-authored Issue gold and forbidden-artifact review annotations with transcript-local source references. Existing independent probe inventory continues to distinguish canonical Issue claims, absence claims, artifact targets, and publication targets. No production predictions were used to derive the review labels. |

## Validation

Commands ran from `apps/llm-service` with the locked test extra and fake/scripted providers only.

| Command / scope | Result |
|---|---|
| `uv run --locked --extra test pytest -q tests/unit/services/test_grouped_planning.py tests/unit/prompts/test_grouped_registry.py tests/unit/services/test_grouped_source_validation.py tests/integration/test_grouped_source_preparation.py tests/unit/services/test_grouped_aggregation.py tests/unit/prompts/test_grouped_renderer.py tests/unit/prompts/test_grouped_evidence_renderer.py tests/unit/services/test_grouped_execution_models.py` | **274 passed**. Covers internal masks, prompt registry, source indexes/normalization, aggregation, hints, and compact contexts. |
| `uv run --locked --extra test pytest -q tests/unit/services/test_grouped_verification_v15.py tests/integration/test_grouped_verification.py` | **810 passed**. Covers canonical identities, exact V15 coverage, reason matrix, Issue relationships, and verification execution. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_publication.py` | **54 passed**. Includes mandatory Issue lifecycle disposition, strict original-empty absence, and exhausted nonempty failure. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_safeguards.py` | **58 passed**. Includes Issue attribution/severity mapping, safe and unsafe removal, simultaneous clearing, and FC-D01 safeguards. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_conflicts.py` | **39 passed**. Includes Issue optional conflict clearing, mandatory conflict failure, and Action/Issue overlap. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_duplicates.py` | **49 passed**. Includes direct Issue representative coverage, supported information and uncertainty preservation, source-time tie-breaking, and fail-closed behavior. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_final_publication.py` | **45 passed**. Includes original-index dispositions, exact Issue basis claims, empty-state tracking, and trusted-state tampering. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_response_builder.py` | **6 passed**. Includes deterministic `ISS-xxx` ordering, public status, nulls, provenance, and empty Issue output. |
| `uv run --locked --extra test pytest -q tests/integration/test_grouped_http.py` | **29 passed**. Covers successful representative masks, exact provider-call counts, deferred-module preflight, historical profiles, timeouts, and notification/error boundaries. |
| `uv run --locked --extra test pytest -q tests/evaluation/test_llm05_loader.py tests/evaluation/test_issue_publication_review_fixture.py tests/evaluation/test_decision_publication_review_fixture.py` | **54 passed**. Includes source-valid independent Issue annotations and the canonical independent Issue/Decision probe inventory. |
| FC-D01 focused regression selection in `tests/integration/test_grouped_safeguards.py` | **3 passed** after prompt resource update: authorized digest positive check, dependency retention, and stale verifier resource rejection. |
| `git diff --check` | Passed during implementation commits; no whitespace errors. |

Full Group A integration acceptance, full offline regression, and exhaustive 15-supported/48-unsupported mask acceptance were not run, as assigned to 05.2C and 05.4D. No live provider calls, paid evaluation, or production activation were performed.

## Commit record

Each implementation commit includes its directly associated tests. The report is committed separately; its own SHA is provided in the delivery message.

| Commit | SHA |
|---|---|
| `feat(llm): instruct and plan open issues extraction` | `bbacca15bd4834e71157edc211147d9b748aabee` |
| `feat(llm): validate open issue sources and indexes` | `3ca66dac994017c6427e538c67491ce6d5e58eb2` |
| `feat(llm): aggregate canonical issue claims and hints` | `04f8efee48f557366a668d4708c7cc1f7509fdef` |
| `feat(llm): verify open issue claims with v15` | `02fb6ffa4b355f4e8873e45ee1392818e88c4631` |
| `feat(llm): gate open issue lifecycle and absence` | `5b00601370d49572937850d7c56006aee1ef9304` |
| `feat(llm): safeguard open issue optional fields` | `f558ccf9c5f4f88fd1a3aacf2ab7aaa3e2e6e2b6` |
| `feat(llm): process open issue conflicts safely` | `3b9b31d66904aabe06a0b3b4a93b52ea4263f37f` |
| `feat(llm): select safe open issue representatives` | `76a97e68559fd9d1790a07049eba4f4abec5e860` |
| `feat(llm): account for open issues in final publication` | `2d236ef81c824718ee4e61d88108d60871bd0a85` |
| `feat(llm): build open issue contract responses` | `c9417918382c3821434604c01c13ce3256a5e800` |
| `feat(llm): enable open issues in four module http` | `b47bb42d0d71c4686716d54ca7c915c8150613b7` |
| `test(llm): add independent open issue review annotations` | `92ffa3d12e988ad81b954744c0fc801fd7c10f6b` |

## Limitations and 05.2C handoff

- V15 provides semantic verification, not a formal proof of entailment. The scripted-provider tests verify contract processing, deterministic safety gates, provenance, and failure mappings; they do not measure live-provider accuracy or omission recall.
- The safe optional-removal check uses the existing deterministic text-retention checks plus V15 semantic core verification. It does not introduce a semantic parsing engine or attempt paraphrase matching.
- 05.2C should run full Group A integration acceptance and full offline regression, including cross-module extraction/publication, the full independent evaluation workflow, historical profile regression, and all previously deferred acceptance checks.
- Exhaustive 15-supported/48-unsupported HTTP mask acceptance remains assigned to 05.4D. This batch tests Issue-only, representative mixed masks, all-four composition, and selected deferred-module preflight cases.
- No Open Issues pilot evaluation, deferred-module implementation, live provider use, production activation, or change to the TEMPORAL production default is included.

## V15 Contract Alignment Remediation

**Review baseline:** `b1ea91c` (`LLM-05.2B` delivery)

The review found that the V15 prose combined the `R/I` and `P/S` dimensions and omitted approved CR-01 pairs, although the existing Python relationship validator already enforced the exact eight-family, 16-pair allowlist. The prompt now names each family independently, lists exactly the approved symmetric pairs, and explicitly forbids owner/raiser (`R-I`) and priority/severity (`P-S`) conflicts. The validator and relationship semantics were left unchanged.

The Issue `unresolved_state` reason instructions now allow `conditional_only` for `unsupported`, as approved by TC-04.5. The existing Python reason validator already accepted this pair; no reason matrix, claim inventory, lifecycle disposition, or public schema changed.

Each verifier-resource commit also updated `_FC_D01_BUNDLE_INTEGRITY` to the digest of that exact V15 bundle. Dependency-only retention, exact resource authorization, stale-resource rejection, and temporal review behavior remain unchanged. An independent prompt-contract regression test asserts the full family membership and pair matrix, the 20 forbidden pairs including both cross-dimension exclusions, and the Issue qualification reason text.

### Remediation commits

| Change | Commit |
|---|---|
| V15 conflict family alignment and exact FC-D01 digest | `76c8893e468eb9518a41208e3d85b44dc3004580` |
| Issue reason compatibility and exact FC-D01 digest | `ea9fa29cab0fc5ee5034ee12147ab024f7d85ca8` |
| Independent V15 prompt-contract regression coverage | `d58fe558ea3f33680f39abd2a98c7f779e3d8f12` |

### Remediation validation

| Command | Result |
|---|---|
| `uv run --locked --extra test pytest -q tests/unit/prompts/test_grouped_evidence_renderer.py tests/unit/services/test_grouped_verification_v15.py tests/integration/test_grouped_conflicts.py tests/integration/test_grouped_publication.py tests/integration/test_grouped_safeguards.py` | **926 passed** in 78.49s. Includes exact prompt matrix checks, V15 reason/relationship validation, conflict and mandatory publication behavior, FC-D01 digest match, authorized dependency retention, and stale-resource rejection. |
| `git diff --check` | Passed. |

No live providers, A-2 changes beyond this prompt alignment, Open Issues expansion, or production activation were performed. Full offline regression remains deferred to 05.2C.
