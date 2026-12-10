# LLM Offline Evaluation

This tool validates the immutable synthetic dataset and scores saved `ExtractionResponse` Contract v1 JSON. It does not call HTTP endpoints, OpenRouter, or any model. Offline is the default and works without `LLM_SERVICE_TOKEN` or provider credentials.

Run commands from `apps/llm-service`.

Quang, the project owner, confirmed LLM-04 completion. The [v1 benchmark](../../../docs/llm-04/llm-04.5-temporal-evaluation-report.md) failed strict D19. [Remediation v2](../../../docs/llm-04/llm-04.5D-acceptance-remediation-report.md) met the applicable D19 criteria after approved post-hoc adjudication and offline rescoring of previously observed responses. There was no new independent live evaluation and the live sample contained no date-range cases. N09 Action subcase has historical passing evidence; N09 Follow-up subcase and X13 are deferred to Post-MVP. Preserve the canonical 100-case matrix; no new run or 100/100 claim.

The [approved four-module D15 design](../../../docs/llm-05/llm-05-overview.md#d15--evaluation-strategy), [TC-10/CR contracts](../../../docs/llm-05/llm-05-technical-contracts.md) and [LLM-05 roadmap](../../../docs/llm-05/llm-05-implementation-roadmap.md#8-llm-054--evaluation-acceptance--activation) were merged in [PR #48](https://github.com/vietquang8071/se2026-t15/pull/48). The separate four-module dataset, scorer and runner are pending implementation. Current commands below remain historical LLM-03/04 commands; no FOUR_MODULE command is available yet.

### Planned LLM-05 evaluation (not executed)

| Item | Approved plan |
|---|---:|
| Unique meetings | 28 |
| Historical / new development / fresh holdout | 16 / 6 / 6 |
| Full extraction requests | 52 |
| Standalone verifier probes | 4 |
| Planned generations | 152 |

The primary all-four run covers Summary/Actions/Decisions/Issues. Three list-module F1 and recall gates ≥90% each, macro F1 ≥90%, Summary coverage ≥95% and faithfulness ≥4.5/5, applicable non-null and correct-null accuracy ≥90% separately, genuine absence and mandatory temporal correctness 100%, clean completion 28/28 and fresh 6/6, zero applicable safety violations and no pending adjudication. The full exact D15/TC-10 gates and historical regression requirements remain authoritative. Deferred artifact gold/scoring excluded; six-key evaluation/public envelopes retain deferred keys null. Independent fresh holdout isolation and documented unseen status required; unknown or exposed does not qualify. Historical 16 original Summary/Actions requests retain historical-compatible scoring, not fresh holdout. Combined is evaluation-only, separate comparison/probe scopes; no automatic production fallback.

Offline plan: 15 supported masks (37 successful fake generations), 48 unsupported masks rejected preflight with zero provider calls; preserve canonical temporal 100 cases and require applicable Action/historical evidence. Separate runtime/generation/evaluation identities (CR-11), per-invocation spending authorization and budget guard (CR-12), review coverage and freshness (CR-19/21), evaluated runtime equivalence (CR-24). Initial settings remain D13/TC-10.9 (A/B output 8192 each, V15 12288; provider 90s, service 300s, evaluation client 330s; temperature 0). Unknown cost is not zero. No paid run, dataset creation, scoring, new artifact, activation, or spending authorization follows from this document. Actual endpoint capacity, external tuple identity, §11.4 residual precision gaps and G01–G11 evidence remain pending.

## Validate the dataset

```bash
uv run --locked --extra test python -m evaluation.runner validate-dataset
```

Validation checks the manifest and case split counts, the 3 required files per case, Pydantic `ExtractionRequest`, Audio Transcript v2 structure, Audio-to-LLM field preservation, and gold source/temporal consistency. Invalid data returns exit status `2` and prints case-specific findings. The validator never rewrites dataset files.

## Offline reports

Each response file must be named `<case-id>.json` and contain the saved public `ExtractionResponse` JSON body. Missing files are `not_evaluated`; invalid JSON, schema, or request relationship are failures and are never interpreted as empty extraction output.

Run an offline dry run with no saved responses:

```bash
uv run --locked --extra test python -m evaluation.runner run \
  --output-dir /tmp/llm03.7-dry-run
```

Evaluate one case:

```bash
uv run --locked --extra test python -m evaluation.runner run \
  --responses-dir /path/to/saved-responses \
  --case case-001 \
  --output-dir /tmp/llm03.7-case-001
```

Evaluate the development split:

```bash
uv run --locked --extra test python -m evaluation.runner run \
  --responses-dir /path/to/saved-responses \
  --split development \
  --output-dir /tmp/llm03.7-development
```

Evaluate the holdout split using previously saved responses:

```bash
uv run --locked --extra test python -m evaluation.runner run \
  --responses-dir /path/to/saved-responses \
  --split holdout \
  --output-dir /tmp/llm03.7-holdout
```

Every run writes `report.json` and `report.md` into its output directory. Keep output outside `evaluation/datasets/llm-03.7-evaluation/`. Exit status `0` means the dataset was valid and no provided response failed validation; status `1` indicates one or more response failures; status `2` indicates an invalid dataset; status `3` indicates rejected live authorization or review input.

Exit-code precedence is deterministic: live mode is rejected with `3` before dataset loading; otherwise dataset failure returns `2`; invalid review input returns `3` before a report is written; response validation failures return `1` after a report is written; successful offline evaluation returns `0`. A review attached to an unknown case, a case without a valid saved response, or a response claim that does not exist is invalid input. A valid but incomplete review is accepted and remains pending/partial.

## Human review annotations

Automatic Action Item matches use only deterministic exact task normalization. A paraphrase or competing unmatched prediction/gold pair remains `needs_manual_review`; it does not affect finalized precision/recall/F1 until a reviewer decides the pair. Use explicit decisions in an optional JSON review file:

```json
{
  "cases": {
    "case-001": {
      "action_matches": [
        {
          "prediction_id": "ACT-001",
          "gold_id": "GOLD-ACT-001",
          "decision": "match",
          "reviewer": "reviewer-a"
        }
      ],
      "summary_review": {
        "faithfulness": 4,
        "required_fact_coverage": 0.8,
        "conciseness_actionability": 4,
        "semantic_source_grounding": 0.75,
        "hallucination_count": 1,
        "hallucinations": ["Nêu thêm một mốc thời gian không có trong transcript."],
        "reviewer": "reviewer-a",
        "reviewer_scores": [],
        "adjudication": null
      },
      "semantic_grounding": {
        "reviewer": "reviewer-a",
        "claims": [
          {"claim_id": "actions[0].task", "verdict": "supported"},
          {"claim_id": "summary.overview", "verdict": "unsupported"}
        ]
      }
    }
  }
}
```

For a confirmed non-match, use `"decision": "not_match"`; it allows that prediction and gold action to be counted separately as FP and FN. Match decisions are enforced one-to-one. Summary scores are accepted only in the rubric ranges; reviewer and adjudication records are preserved. A review file is data, never a prompt to a model.

Semantic grounding IDs are generated from the **saved public response**, after production filtering: `summary.overview`, `summary.key_topics[0]`, `actions[0].task`, and non-null fields such as `actions[0].owner`, `actions[0].raw_due_expression`, `actions[0].priority`, and `actions[0].context`. Action indexes follow the public `modules.action_items` order and do not reuse internal candidate indexes. Null optional fields do not create claims. An empty requested `action_items` array has the explicit `actions.absence` claim so a reviewer can verify that no qualifying commitment was omitted. The resolved `due_date` is scored as a deterministic temporal attribute; source claim review follows the production verifier's raw-expression claim identity.

Semantic review status is `pending_review` when no claim has been reviewed, `partial_review` when at least one required claim remains pending, and `reviewed` only when every expected claim in that response has a valid verdict. Reports retain expected/reviewed/pending counts and coverage. Partial reviews may expose `provisional_accuracy`; final `accuracy` remains null until all expected claims are reviewed. Across cases, the aggregate accuracy also remains null while any evaluated claim is pending. A valid partial review does not fail the CLI.

## Metrics and interpretation

- Contract parsing and request relationship checks reuse `ExtractionResponse` and `validate_response_for_request`; evaluation also checks response timestamps against the cited source segment start.
- Structural grounding means IDs exist, the lists are unique/ordered, temporal sources are valid subsets, and timestamp derivation is consistent. It does **not** assert that the source text semantically supports a claim.
- Semantic source grounding and Summary quality remain `pending_review` until the review file contains human annotations.
- Exact normalized task text can establish a deterministic match; non-exact Vietnamese paraphrases require review. If a match decision is unresolved, action precision, recall, and F1 remain null.
- Correct empty-action cases are reported separately and do not add true positives. Undefined precision/recall/F1 are null.
- Owner, raw deadline, resolved date, temporal status and priority are scored only for matched actions. Null-owner/deadline/priority rates use their own denominators.
- Gold raw deadline expressions are compared verbatim except harmless edge punctuation. Relative Vietnamese dates remain unresolved under LLM-03; full relative-date resolution belongs to LLM-04.
- Model/provider, prompt versions, latency and token usage are reported when present in the saved response. HTTP status and attempt count are unavailable for bare response JSON. Estimated and billed costs remain unavailable because this runner does not invent prices or infer zero cost from missing usage.
- The 16 synthetic cases are a small diagnostic dataset; development and holdout are always labeled separately. Human labels remain a dependency for semantic quality results.

## LLM-04.5A offline infrastructure and LLM-04.5B runbook

`evaluation.runner` remains offline by default and keeps its historical-compatible metrics. The `llm-04-temporal-v1` profile adds the frozen temporal expectation overlay and temporal metrics. `evaluation.deepseek_runner` is a separate, explicitly authorized path to the authenticated loopback service; it never calls the provider directly. LLM-04.5A implemented the infrastructure. LLM-04.5B completed live execution and review, and LLM-04.5C documented the results; strict D19 acceptance did not pass. See the [final evaluation report](../../../docs/llm-04/llm-04.5-temporal-evaluation-report.md).

The immutable LLM-03.7 dataset, gold, requests, transcripts, rubric, and prior reports are not changed. Live outputs must use these separate directories:

```bash
OUTPUT_DIR="$HOME/Study_Space/SE-Evaluation-Results/llm04.5"
HOLDOUT_DIR="$HOME/Study_Space/SE-Evaluation-Results/llm04.5-holdout"
```

### 1. Check model availability and configuration

The evaluated model was `deepseek/deepseek-v4.1-flash-1017`. LLM-04.5B completed; before any separately authorized future run, verify current model and route availability. Do not infer availability from local preflight.

Use the historical configuration when confirmed by its metadata: `OPENROUTER_STRUCTURED_OUTPUT_MODE=json_object`, `OPENROUTER_MAX_OUTPUT_TOKENS=8192`, `OPENROUTER_REQUIRE_PARAMETERS=true`, temperature `0` if the historical run used it, `LLM_SERVICE_PROVIDER_TIMEOUT_SECONDS=60`, and `LLM_SERVICE_REQUEST_TIMEOUT_SECONDS=180`. Configure `OPENROUTER_MODEL` to the exact model above, plus `LLM_SERVICE_TOKEN` and `OPENROUTER_API_KEY`, in a local `.env`. Keep secrets out of output and source control. The runner records token usage when returned; provider route and billed cost may remain unavailable and are recorded as `null`, not zero. A USD spending limit is not required; each live split still requires its own explicit authorization.

### 2. Freeze a clean runtime revision

Commit the runtime and evaluation code intended for the run, record its Git SHA, and ensure the worktree is clean. Do not edit or switch the runtime while a run is in progress. The evaluation launcher fingerprints the actual service revision, source/build identity, runtime configuration and `PipelineProfile`; it checks the service's authenticated identity endpoint before live requests and rejects mismatch. A runner SHA alone does not establish which revision the server serves.

### 3. Start the local evaluation runtime

From `apps/llm-service`, in terminal 1:

```bash
uv run --locked --env-file .env python -m evaluation.runtime --host 127.0.0.1 --port 8000
```

The launcher binds only to loopback, builds the existing app with the configured `PipelineProfile`, and requires a clean source tree. Start it from the frozen revision and keep this process running for the evaluation.

### 4. Run offline preflight

In terminal 2, from `apps/llm-service`:

```bash
uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner preflight
uv run --locked --extra test python -m evaluation.runner validate-dataset
```

These checks validate local settings, dataset and endpoint configuration without a provider call. Preflight does not verify current model availability and does not replace the live runner's actual runtime identity check.

### 5. Run case-001 smoke and complete human review

Run only after the exact model, runtime revision, configuration and smoke authorization have been reviewed. From `apps/llm-service`:

```bash
uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner smoke --authorize-smoke --max-cases 1 --output-dir "$OUTPUT_DIR"
```

Only case-001 is eligible. The run sends the case request to the authenticated local service, not the gold, expectation overlay, or review annotations. Execution is sequential, has bounded timeouts, makes no automatic retries, and stops after the first failed request. Output files are exclusive; use a new empty directory for a separate run. The planned development run must use this same directory so it can reuse this approved smoke once. The initial technical success is not semantic approval.

Review `reviews/review-template-smoke.json` against the saved response and gold using the evaluation rubric. Complete the response-bound review and `reviews/smoke-approval.json` yourself; the tool never supplies human verdicts. Approval must bind the response SHA-256, review SHA-256, runtime identity, generation fingerprint and evaluation configuration. Then run the offline gate:

```bash
uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner verify-smoke-review --output-dir "$OUTPUT_DIR"
```

Do not proceed if the review is pending, incomplete, stale, rejected, or fails the LLM-04 temporal quality gate.

### 6. Run the 10-case development split

Use the same output directory so the verified case-001 smoke can be reused once. Development requires its own authorization and rejects a smoke from another runtime/configuration:

```bash
uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner development --authorize-development --max-cases 10 --output-dir "$OUTPUT_DIR"
```

The runner limits this split to cases 001–010 and reuses only the approved LLM-04.5 case-001 response with matching fingerprints and digest. It does not reuse historical LLM-03 predictions.

### 7. Freeze development results

Keep the saved responses, per-case metadata, run metadata, review templates, approvals and reports together under `$OUTPUT_DIR`. Do not overwrite or mix another implementation revision into this directory. Review annotations must remain bound to each saved response hash. Preserve the generation and evaluation fingerprints when archiving or copying results.

### 8. Run the six-case historical holdout

After development results are frozen and the holdout run is separately authorized, use the dedicated holdout directory:

```bash
uv run --locked --extra test --env-file .env python -m evaluation.deepseek_runner holdout --authorize-holdout --max-cases 6 --output-dir "$HOLDOUT_DIR"
```

The runner limits holdout to cases 011–016. Keep its outputs separate from development and do not inspect or tune against holdout predictions before the development configuration is frozen.

### 9. Offline scoring and comparison

After saving predictions, score them without provider calls. The temporal overlay is read from `evaluation/expectations/llm-04-temporal-v1.json`; historical metrics remain available with the default `historical` profile. To produce the LLM-04 temporal profile for development:

```bash
uv run --locked --extra test python -m evaluation.runner run \
  --responses-dir "$OUTPUT_DIR/responses" \
  --split development \
  --evaluation-profile llm-04-temporal-v1 \
  --expectations evaluation/expectations/llm-04-temporal-v1.json \
  --provenance-dir "$OUTPUT_DIR/metadata" \
  --output-dir "$OUTPUT_DIR/reports/offline-development"
```

For holdout, use `--responses-dir "$HOLDOUT_DIR/responses"`, `--split holdout`, `--provenance-dir "$HOLDOUT_DIR/metadata"`, and output under `$HOLDOUT_DIR/reports/offline-holdout`. Add `--reviews <path>` only when the completed review file is bound to the exact response hashes and rubric identity; without a complete human review, semantic metrics remain pending. Compare historical-compatible task, owner, priority, summary and grounding metrics alongside raw deadline text, supported-span, exact-date, status, range, unresolved, review-state and evidence metrics. Do not combine development and holdout denominators or treat missing cost data as zero.

Before joint acceptance, validate both complete saved splits and their runtime identity offline:

```bash
uv run --locked --extra test python -m evaluation.runner validate-acceptance-provenance --development-dir "$OUTPUT_DIR" --holdout-dir "$HOLDOUT_DIR"
```

This checks provenance only; it does not replace human review or the D19 quality targets in the report. A pending semantic resolution is not a safety pass. Historical response rescoring can proceed without sidecars, with provenance explicitly unavailable; its outputs are not strict LLM-04.5 acceptance evidence.

For LLM-04.5D post-hoc remediation, use `--evaluation-profile llm-04-temporal-v2` with saved responses, response-bound adjudicated reviews and a new output directory. V2 accepts only the approved case-006 span and case-008 confirmation evidence in the versioned overlay. It has a separate evaluation fingerprint; original generation provenance remains unchanged. Quang approved the AI-assisted adjudication; the [remediation report](../../../docs/llm-04/llm-04.5D-acceptance-remediation-report.md) records results and limits.

The v1 profile compares every supplied overlay, including custom files and in-memory values, with the frozen v1 baseline after verifying its SHA-256. Changes require a new expectation version. Evaluation fingerprint schema `llm-04.5a-evaluation-v2` binds every selected case to its response SHA-256 or missing status, in addition to scorer, expectation, rubric and review identity. Earlier evaluation fingerprints use schema v1 and remain historical records; generation fingerprints are unchanged.

When action matching needs review, ambiguous actions are neither confirmed missing deadlines nor confirmed unmatched predictions. Matching-dependent temporal ratios have `status: pending_review` and a null final value, with the known numerator, denominator and provisional value reported separately; this pending status also propagates across cases. Counts describe confirmed outcomes, while structural safety checks still run on ambiguous predictions. `unresolved_null_correctness` passes only when both the expectation and prediction are unresolved and all date fields are null. The other status-dependent metrics retain their applicability when an expected exact date or range is predicted with a different status. `review_annotations_status` is complete only when matching, semantic review and Summary review are complete. Offline scorer versions are `llm-04-temporal-scorer-v4` for v1 and `llm-04-temporal-scorer-v5` for v2. The earlier scorer identity in the frozen live-run configuration is preserved to validate original generation provenance.

### Adjudication state and review migration

The `llm-04.5d-review-v2` review schema adds an explicit `adjudication` object with `status` (`pending` or `approved`), `reviewer`, `reason`, and `content_sha256`. The content digest is `canonical_sha256` of the whole review object excluding `adjudication`; it binds the response hashes, reviewer identity, rubric and annotations. An approved record requires a nonempty matching reviewer and reason. Approval is a recorded assertion, not a digital signature. A complete annotation and a human approval are separate states. Legacy `llm-04.5a-review-v1` remains supported; its annotations alone are **pending** for temporal remediation v2, and smoke approval continues to use its existing workflow.

When migrating an already approved review, copy the original to a new file, preserve `cases`, response hashes and rubric, set `schema_version` to `llm-04.5d-review-v2`, and construct `adjudication` after calculating `canonical_sha256` on the resulting object without the `adjudication` field. Record `status: approved`, the actual approving `reviewer`, and a `reason` identifying the existing approval; retain the original file and record its SHA-256 in a separate migration record. Use `pending` with null reviewer and reason if approval is absent. The evaluator validates the review content digest and each saved response hash. The approved Quang reviews were migrated into a new validation directory without re-scoring their annotations or changing generation metadata.

The detailed implementation, offline validation results, limitations and exact runbook are recorded in [LLM-04.5A evaluation infrastructure report](../../../docs/llm-04/llm-04.5A-evaluation-infrastructure-report.md). The older LLM-03.7.2 evaluation report remains a historical record; its spending-limit instructions and output locations are not the LLM-04.5B procedure.
