# LLM-04.5A — Offline Evaluation Infrastructure Report

**Status:** A1–A4 completed on `feature/llm-04-evaluation`. This delivers offline evaluation infrastructure only. LLM-04.5B live evaluation and LLM-04.5C follow-up remain pending; LLM-04 is not complete.

**Base:** `develop` / `origin/develop` at `68c6b25079b7bc9e4359df1f08d49c3c261d73c7`. PR #41 merged LLM-04.4 at this revision. Public Contract v1 and production extraction/temporal behavior are unchanged.

## Approved decisions D16–D20

| Decision | Recorded handling |
|---|---|
| D16 | Version-aware fingerprint binds actual pipeline profile, implementation revision/source identity and runtime configuration while preserving public Contract v1. |
| D17 | Added the evaluation-only temporal expectation overlay. Historical dataset, gold, requests, transcripts, rubric and reports remain unchanged. |
| D18 | Supported alternative raw spans are accepted only when present in the cited transcript, support the same task, and preserve qualifiers, conditions and negation. No production temporal grammar was expanded. |
| D19 | Acceptance requires 16/16 successful extractions, 100% Contract and structural evidence validity, zero fabricated resolutions and unsupported published claims, complete human review, case-008 live pass, all 4 mandatory exact dates correct, and no quality regression versus the historical baseline. Development Action F1 target is 100%; historical holdout F1 must be at least 94.12%; owner/priority accuracy is 100%; raw exact-match must not regress by split; Summary hallucinations must be zero. |
| D20 | A monetary spending limit is not required. Legacy budget flags remain optional; omitting them records an authorized limit of `null` and account-level limit confirmation of `null`. No provider or account restriction is bypassed. |

## Implementation

### A1 — Version-aware provenance

`evaluation/provenance.py` creates canonical JSON identities and SHA-256 digests. Generation fingerprints bind the fingerprint schema version, dataset ID/version/content digest, case ID, split, request hash, model/provider and non-secret runtime configuration, pipeline profile versions, and actual runtime Git/source identity. Secrets and `.env` contents are excluded.

The expected default profile is extraction `extract-v1.1`, candidate `candidate-v2`, evidence `evidence-v1.4`, verdict `v1.4`, and temporal policy `v2`. The actual service profile is read from the running pipeline and included in runtime identity validation.

The runtime launcher in `evaluation/runtime.py` reuses `create_app()` and the resolved `PipelineProfile`. At startup it requires a clean source tree and exposes the actual runtime identity on an authenticated, schema-hidden loopback endpoint. The runner verifies actual versus expected identity before sending requests, validates fresh responses, and rejects missing or mismatched provenance. It does not infer the server revision from the runner revision.

Evaluation fingerprints are separate from generation fingerprints. They bind the saved prediction hash to scorer version, expectation overlay, evaluation profile, rubric identity, and response-bound review identity. This permits offline rescoring without model calls while making stale review annotations detectable.

Live runs require an explicit output directory and use exclusive writes. A new run cannot reuse LLM-03 predictions or mix implementation revisions. The sole permitted reuse is the same-directory case-001 LLM-04.5 smoke, after matching generation fingerprint, actual runtime identity, response SHA-256, metadata and approval checks. Historical responses remain readable for offline scoring with their historical provenance; historical artifacts were not edited.

### A2 — Frozen temporal expectations and scoring

`apps/llm-service/evaluation/expectations/llm-04-temporal-v1.json` covers all 18 gold Action Items, keyed by `(case_id, gold_id)`. Expectations were derived from the source requests, transcripts and approved temporal specification; `TemporalResolver` was not used to create expected answers. Validation checks dataset identity, completeness, uniqueness, transcript span presence, evidence membership and temporal state/date consistency.

The frozen distribution is **4 `exact_date`, 14 `unresolved`, 0 `date_range`**. Required exact dates are case-002/GOLD-ACT-001 = 2026-11-20; case-002/GOLD-ACT-002 = 2026-11-23; case-007/GOLD-ACT-001 = 2026-11-23; case-008/GOLD-ACT-001 = 2026-12-15.

Approved alternative spans are case-008 `vào 2026-12-15` → 2026-12-15; case-011/GOLD-ACT-003 `thứ Tư tuần sau` → 2026-12-02; case-013 `ngày 3 tháng 12 năm 2026` → 2026-12-03; case-016/GOLD-ACT-002 `thứ Sáu` → 2026-12-04. The overlay preserves supported raw expressions and source references. Qualifiers such as `trước`, `khoảng`, conditions and negation are not stripped to manufacture exact dates.

The explicit `llm-04-temporal-v1` scoring profile adds raw exact-match, supported-span, exact-date, temporal status, range endpoints, unresolved/null, `needs_review`, review reasons, temporal evidence, fabricated/unsupported resolution and missing-deadline metrics. Existing Action Precision/Recall/F1, owner, priority, Summary and semantic grounding metrics remain available. Structural grounding, semantic grounding and temporal derivation are distinct. Missing expected actions remain in temporal denominators, unmatched predictions are checked for unsupported deadlines, alternative spans do not count as temporal errors, and metrics with no applicable cases are `N/A`. Human semantic verdicts are not generated. Review annotations are rejected when not bound to the saved response hash.

Historical-compatible scoring remains the default and can rescore historical LLM-03 predictions offline with the overlay. No historical report was rewritten.

### A3 — Authorization and execution safety

Smoke, development and holdout each require their own explicit authorization. Smoke is restricted to case-001; development is limited to 10 development cases; holdout is limited to 6 holdout cases. Requests run sequentially with bounded timeouts, no automatic retries, and stop-on-first-failure behavior through the authenticated loopback HTTP service. Gold, expectations and review annotations are never sent to the model. Token usage is recorded when returned; unknown estimated or billed cost remains `null`.

The technical smoke is not approval. Development is blocked until the case-001 response has a complete human review and explicit approval bound to response SHA-256, review SHA-256, runtime identity, generation fingerprint and evaluation configuration. The gate uses the new temporal expectations. Human review remains external and was not performed in this infrastructure milestone.

### A4 — Documentation and offline verification

The LLM-04.5B sequence and commands are documented in [evaluation/README.md](../../../../apps/llm-service/evaluation/README.md). Current temporal specification, architecture, test matrix and pilot backlog now record that LLM-04.4 merged via PR #41, while LLM-04.5A is on this feature branch and LLM-04.5B/C remain pending. Historical LLM-04.4 reports were left unchanged.

## Offline validation results

Commands ran from `apps/llm-service` unless noted:

| Command | Result |
|---|---|
| `uv run --locked --extra test pytest tests/evaluation -q` | 184 passed in 3.80s |
| `uv run --locked --extra test pytest tests/contract -q` | 112 passed in 0.21s |
| `uv run --locked --extra test pytest tests/unit/services/test_temporal_resolver.py -q` | 160 passed in 0.20s |
| `uv run --locked --extra test pytest -q` | 1340 passed in 7.11s |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | Valid: dataset 1.0.0, 16 cases (10 development, 6 holdout) |
| `uv run --locked --extra test python -m evaluation.runner run --evaluation-profile llm-04-temporal-v1 --output-dir /tmp/llm045a-offline-dry-run` | Offline report JSON and Markdown written successfully |
| `uv run --locked --extra test pytest tests/evaluation/test_deepseek_runner.py::test_valid_contract_response_is_saved_and_provider_payload_is_unchanged -q` | 1 passed in 0.22s; mocked HTTP transport |
| `git diff --check` | Passed after documentation edits |
| Relative links and Markdown table dividers | Valid in 6 changed Markdown files |
| `python3 -m json.tool apps/llm-service/evaluation/expectations/llm-04-temporal-v1.json` | Passed |

The full suite was run against this branch and includes the historical-compatible evaluation tests. The develop baseline recorded 1312 passed; the branch full suite reports 1340 passed after adding evaluation coverage. These counts are test-suite totals, not independently recomputed benchmark scores. No DeepSeek/OpenRouter call was made; the HTTP end-to-end test uses a mock transport. No live smoke, development, holdout, billing check, or real server/model availability check was run.

## Findings and limitations

- No P0/P1 findings were found during the implementation self-review and offline checks.
- The exact model `deepseek/deepseek-v4.1-flash-1017` availability and route support are unconfirmed. Verify them before LLM-04.5B.
- Review quality and smoke approval require a human; the infrastructure cannot create or attest semantic verdicts.
- Provider route and billed cost may not be exposed by the service contract; those fields remain unavailable (`null`).
- A clean, frozen runtime revision is required for the runtime identity endpoint. This report does not certify a deployment revision or alter any production endpoint.

## Exact LLM-04.5B execution sequence

Prerequisite: verify model availability/configuration, prepare local `.env` without exposing secrets, commit and record the intended clean runtime SHA, then start the loopback evaluation runtime. Use outputs outside the repository:

- Development/smoke: `~/Study_Space/SE-Evaluation-Results/llm04.5`
- Holdout: `~/Study_Space/SE-Evaluation-Results/llm04.5-holdout`

From `apps/llm-service`, with the runtime started from the frozen clean revision:

1. Run offline preflight and dataset validation:

   ```bash
   uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner preflight
   uv run --locked --extra test python -m evaluation.runner validate-dataset
   ```

2. After separate smoke authorization, run case-001:

   ```bash
   uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner smoke --authorize-smoke --max-cases 1 --output-dir "$OUTPUT_DIR"
   ```

3. Complete the human review and explicit response-bound approval in `$OUTPUT_DIR/reviews/`, then verify offline:

   ```bash
   uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner verify-smoke-review --output-dir "$OUTPUT_DIR"
   ```

4. After separate development authorization, run 10 development cases in the same output directory so only the approved case-001 smoke can be reused:

   ```bash
   uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner development --authorize-development --max-cases 10 --output-dir "$OUTPUT_DIR"
   ```

5. Freeze development responses and metadata. After separate holdout authorization, run the six historical holdout cases in the dedicated directory:

   ```bash
   uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner holdout --authorize-holdout --max-cases 6 --output-dir "$HOLDOUT_DIR"
   ```

6. Score each directory offline using `evaluation.runner run`, `--evaluation-profile llm-04-temporal-v1`, the frozen expectation JSON, the matching `responses/` and `metadata/` directories, and a new reports directory. Keep development and holdout reports separate. Pass `--reviews` only for completed annotations bound to exact saved response hashes. Compare historical-compatible and temporal metrics without changing the frozen development configuration.

The exact scoring command and configuration details are maintained in the linked [LLM-04.5B runbook](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/README.md#9-offline-scoring-and-comparison). No command above was executed as live inference during LLM-04.5A.
