# LLM Offline Evaluation

Offline commands validate the immutable synthetic dataset and score saved `ExtractionResponse` Contract v1 JSON without HTTP, OpenRouter, or model calls. FOUR_MODULE also has a separate live mode requiring an exact frozen plan, operator authorization, capability evidence, and OpenRouter credentials. Offline remains the default.

Run commands from `apps/llm-service`.

Quang, the project owner, confirmed LLM-04 completion. The [v1 benchmark](../../../docs/llm-04/llm-04.5-temporal-evaluation-report.md) failed strict D19. [Remediation v2](../../../docs/llm-04/llm-04.5D-acceptance-remediation-report.md) met the applicable D19 criteria after approved post-hoc adjudication and offline rescoring of previously observed responses. There was no new independent live evaluation and the live sample contained no date-range cases. N09 Action subcase has historical passing evidence; N09 Follow-up subcase and X13 are deferred to Post-MVP. Preserve the canonical 100-case matrix; no new run or 100/100 claim.

The [approved four-module D15 design](../../../docs/llm-05/llm-05-overview.md#d15--evaluation-strategy), [TC-10/CR contracts](../../../docs/llm-05/llm-05-technical-contracts.md) and [LLM-05 roadmap](../../../docs/llm-05/llm-05-implementation-roadmap.md#8-llm-054--evaluation-acceptance--activation) were merged in [PR #48](https://github.com/vietquang8071/se2026-t15/pull/48). The versioned schema, loader, rubric, and coverage/freshness validation are implemented in LLM-05.1G. The official 28-meeting pilot remains pending. Historical evaluation uses its separate TEMPORAL runtime.

### LLM-05.4.1 scripted FOUR_MODULE evaluation

Run from `apps/llm-service` with the locked test environment. This command only consumes local synthetic provider scripts. No credential, network adapter, fresh holdout path, paid judge, acceptance switch or production route is available. V4 remains draft development data. The [protocol](../../../docs/llm-05/llm-05-evaluation-protocol.md) defines the workload.

```bash
python -m evaluation.four_module_runner validate-dataset
python -m evaluation.four_module_runner preflight paired
python -m evaluation.four_module_runner run paired /tmp/llm05 /tmp/auth.json /tmp/scripts.json
python -m evaluation.four_module_runner prepare-review /tmp/llm05/ID /tmp/template.json
python -m evaluation.four_module_runner score /tmp/llm05/ID /tmp/review.json /tmp/scores.json
python -m evaluation.four_module_runner report /tmp/llm05/ID /tmp/review.json /tmp/report.json
```

Use a fresh private directory outside the repository. Replace `ID` with the authorization ID. The commands refuse existing destinations. Available phases are `smoke` (EASY-01 Grouped), `grouped` (21), `combined` (six), `paired` (all 27 with the six designated Grouped observations reused in the comparison), and `probes` (VP-01–04). Use `paired` for comparison. Standalone runs cannot be joined by picking outcomes after scoring. Preflight emits a plan without consuming authorization.

**Offline inputs**

- The operator supplies an external authorization JSON object. Copy `plan_sha256`, `runtime_sha256`, `freeze.phase` and `freeze.planned_variant_ids` into same-named top-level fields. Include a unique `authorization_id` (letters, digits, underscore or hyphen), `authorized_by`, UTC `authorized_at`, positive integer `max_cases` and `max_generations`, finite positive simulated `spend_limit_usd` and `stage_bound_usd`, `account_limit_confirmed=true`, `scripted_only=true` and `hard_cap_enforced_by_runner=false`. These flags exercise a synthetic ledger only. They confer no live permission.
- Scripts map every planned ID in order to an array of [ProviderResult](../app/providers/models.py) JSON objects. Use the model ID in preflight, a JSON string in `content`, `finish_reason` and available simulated usage and cost. Grouped consumes A, B, V15. Combined consumes a four-key candidate and V15. Probes consume V15 alone. An exhausted script simulates a timeout. Unknown cost stops further generation. See [offline examples](../tests/evaluation/test_four_module.py). To run those examples without creating operator files use `python -m pytest -q tests/evaluation/test_four_module.py`.
- Each authorized directory contains the freeze, authorization, per-variant records and a digest index. Keep the originals and the external review files. An interrupted directory without its final index is incomplete and cannot be scored. A consumed authorization remains consumed even after a failed run.

**Human review**

Copy the template to a new file. Use the original transcript, matching draft gold and saved response and trace. Preserve all keys and digest fields. Supply an actual reviewer ID, UTC RFC 3339 timestamp and rationale. Exact proposals require human confirmation. For each list, fill `pairs` with prediction_id/gold_id objects, partition remaining IDs into the two unmatched lists and supply the reviewer ID and rationale. Field and temporal rows bind to the matched prediction ID or null. Use correct, incorrect or missing for applicable components. Choose a single frozen alternative by admissible raw evidence and policy using TC-10.3 and TC-10.7 selection bases. Use missing_prediction_default for absent items.

Review each published unit as supported, uncertain or unsupported with source IDs and rationale. Review each fact and topic as covered, missing or incorrect, citing evidence or topic indexes. Give delivered Summary faithfulness an integer from 1 to 5 and a rationale. Complete the absence categories from TC-10.7 with evidence and rationale. Qualifier booleans indicate preservation, forbidden booleans indicate occurrence and relationship booleans indicate support. Record safety findings under their categories with finding_id, category, affected_ids, evidence_segment_ids and rationale. Set safety_reviewed only after checking every category. Keep adjudication null unless resolving disagreement. Include originals, original_review_sha256s in order, adjudicator_id, adjudicated_at and resolutions describing affected units, selection and rationale. Preserve the original files.

When gold contains relationships, review each claim in `candidate_gold_mappings` against the original candidate and trace, including suppressed candidates. Supply the corresponding module-bound gold ID or null, with a rationale. Unresolved mappings remain separate from supported out-of-set relations and cannot satisfy a curated positive.

Both score and report recompute the same deterministic JSON from stored evidence. A missing review or null reviewed_at leaves results pending. Ratios with no denominator are null. Inspect counts, completion and pending review before interpreting metrics. An incomplete phase cannot support a passing assessment. The [implementation report](../../../docs/llm-05/reports/llm-05.4.1-implementation-report.md) records provisional choices and limits.

### LLM-05.4.3B live evaluation readiness

SP-01–06 replace mandatory tokenizer, framing and per-stage byte bounds with automatically persisted provider metadata and operational evidence. Advertised metadata is not proof of endpoint behavior. Live evaluation remains sequential, explicitly authorized, without retry or fallback, and keeps complete inputs. Unknown incurred cost, exceeded cost bound or insufficient budget stops further calls. The runner cannot impose a provider billing hard cap.

Explicit provider truncation fails the current request without retry or partial publication. Grouped, Combined and probe phases may continue to the next authorized case only after a completed transport with known cost and the expected model; runtime, capability, cost-bound, spending and invocation guards remain in force. Unknown failures and incomplete transport stop the phase.

Use a clean committed revision, a restricted evaluation account, and private paths outside the repository. Configure the approved model, JSON mode, temperature, caps and 120/420-second provider/request timeouts in an external environment file. The frozen evaluation client deadline is 450 seconds. Preflight does not generate content:

For the next separately authorized smoke after the Group A reasoning truncation, set `OPENROUTER_REASONING_EFFORT=low` in that private environment. The optional setting defaults to unset, preserving provider behavior. When configured, the adapter sends `reasoning.effort`; the effective value is bound to runtime and generation identities and saved per invocation. Metadata must advertise reasoning support. A changed setting requires a new runtime, evidence, plan and authorization; do not reuse the consumed smoke authorization. `low` does not guarantee completion or quality.

```bash
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner preflight smoke --mode live --model-endpoints /private/model-endpoints.json
```

Configure stage caps with `OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS`, `OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS`, `OPENROUTER_COMBINED_MAX_OUTPUT_TOKENS` and `OPENROUTER_VERIFIER_MAX_OUTPUT_TOKENS` (defaults 8192, 8192, 16384 and 12288). Caps must be positive integers. A change requires new capability evidence and phase authorization: the frozen runtime, generation fingerprints and authorization bind the effective values, which are checked before each generation.

`--model-endpoints` accepts the OpenRouter endpoint metadata snapshot, including all potential routes and pricing overrides. Preflight checks the model, advertised context/output capacity and parameter support, and calculates a conservative per-generation bound from the largest advertised context, output budget and route prices. It reports the bound, runtime and plan hashes and capability evidence digest. This estimate depends on current route/pricing metadata; it cannot guarantee provider charges, identify actual routes, or independently verify privacy, account policy, reasoning charges, BYOK restrictions, or upstream timeout behavior. An operator must verify these before authorizing a phase. Incompatible capacity, missing/invalid prices or unknown account restrictions block use; do not fabricate evidence.

Prepare a separate authorization per phase with the preflight hashes and exact IDs. The account and privacy references must point to independently verified current evidence, including all eligible routes, current prices and overrides, reasoning billing, account remaining limit and whether BYOK charges are covered or disabled. The runner validates the fields and binding but does not authenticate the referenced evidence. This example uses placeholders, not approval:

```json
{
  "authorization_id": "<unique-id>", "authorized_by": "<operator>", "authorized_at": "<UTC timestamp>",
  "phase": "smoke", "planned_variant_ids": ["EASY-01-grouped"],
  "runtime_sha256": "<preflight runtime hash>", "plan_sha256": "<preflight plan hash>",
  "max_cases": 1, "max_generations": 3, "spend_limit_usd": 0.0, "stage_bound_usd": 0.0,
  "account_limit_confirmed": true, "account_limit_remaining_usd": 0.0,
  "account_evidence_ref": "<verified account and billing scope evidence>",
  "privacy_evidence_ref": "<verified account and provider privacy evidence>",
  "billing_scope_confirmed": true, "hard_cap_enforced_by_runner": false,
  "execution_mode": "live", "scripted_only": null,
  "capability_evidence_sha256": "<preflight evidence hash>",
  "live_policy_approval_ref": "<owner approval reference>"
}
```

The zero amounts are invalid placeholders. The spend limit cannot exceed the verified remaining account allowance; `stage_bound_usd` must cover the metadata-derived bound. Keep current evidence and authorization outside Git. Before execution, rerun the same preflight with `--authorization /private/smoke-auth.json`. A separate owner authorization is required for live smoke:

```bash
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner run smoke /private/results /private/smoke-auth.json --mode live --model-endpoints /private/model-endpoints.json
uv run --locked --extra test python -m evaluation.four_module_runner prepare-review /private/results/<authorization-id> /private/review.json
uv run --locked --extra test python -m evaluation.four_module_runner score /private/results/<authorization-id> /private/review.json /private/score.json
uv run --locked --extra test python -m evaluation.four_module_runner report /private/results/<authorization-id> /private/review.json /private/report.json
```

The same metadata binding applies to `grouped`, `paired`, `combined`, and `probes`; the runner has no fresh holdout phase. Live records persist the exact metadata bytes, derived evidence, authorization, responses, partial traces and digest index outside the repository. Offline restore validates the saved evidence; earlier attestation-based records retain their original validation. The local exclusive replay ledger is durable on one designated host/account and is not a distributed quota. Official acceptance, CR-19 holdout custody and CR-21 Combined safety review remain separate.

To continue an incomplete phase, pass `--resume-from /private/results/<previous-authorization-id>` to both `preflight` and `run`, and create a fresh authorization from that preflight. Only the parent's original `not_attempted` variants are planned, in order; attempted failures and completions remain unchanged in aggregate `prepare-review`, `score` and `report` output. Repeat from the newest continuation folder if needed. A parent can be continued only once on the designated replay-ledger host. Keep the entire chain and its paths intact. Exact runtime, phase and inputs must match; historical runs from a different revision or timeout configuration cannot be continued or combined. Past unknown charges remain unknown; the operator must verify sufficient remaining account budget for the fresh authorization. The current invocation still stops when its own cost is unknown.

### LLM-05.1G versioned foundation and rubric

`evaluation.loader.load_versioned_dataset()` dispatches `llm05-dataset-manifest-v1` to the isolated LLM-05 loader and historical manifests to the unchanged LLM-03.7 loader. The four-module records use strict Pydantic models, exact six-slot gold masks, duplicate-key rejection, cross-record references and exact-byte SHA-256 for assets. `CoverageCheck.scope` is either aggregate (`kind`, required nullable `split` and `module`) or field-level (`kind`, `variant_id`, supported `module`, `gold_id`, `field`). A `not_applicable` gold field requires an exact permission in `rubric.json` plus a passing matching field coverage check with a positive minimum and rationale; the gold field keys remain unchanged. A non-null freeze record binds the canonical validated manifest payload with `canonical_sha256`, excluding the entire `freeze_record` key. Independent fixtures in `tests/evaluation/` do not derive labels from production resolvers, verifiers, or predictions. The 28-meeting pilot, scorer and runner are not part of 05.1G.

Relative references are confined to the dataset directory, except for explicit `../llm-03.7-evaluation/...` immutable historical assets. Frozen manifests must match the exact approved case, request, probe and generation counts; minimum artifact/field/temporal/probe quotas are checked separately. They must preserve the named DEV scenarios and tags, bind each Combined case one-to-one to a Grouped request with equivalent inputs and semantic gold, and retain original historical transcript/request digests. Loader validity confirms structure and integrity; final acceptance also needs the separately reviewed CR-19 custody ledger and run evidence.

### Rubric and acceptance boundaries

The versioned [llm05-rubric-v1.json](rubrics/llm05-rubric-v1.json) freezes formulas, denominators, applicability, coverage, and approved D15 thresholds. List artifacts use one-to-one module-bound, human-reviewed matching: TP is a matched qualifying gold artifact, FP is an unmatched published artifact, and FN is an undelivered or unmatched qualifying gold artifact. Precision, recall and F1 use the standard TP/FP/FN formulas; micro pools counts across Actions, Decisions and Issues, while macro is the arithmetic mean of all three module F1 values. A zero denominator is null and cannot pass a mandatory gate.

Success-only metrics are diagnostic. End-to-end metrics include every planned expected-success request: failed requests leave their qualifying gold artifacts/facts undelivered; not-attempted requests are incomplete, not observed model failures, and the plan cannot pass. Pending review is incomplete. N/A can be excluded only for an exact rubric permission bound to variant, module, gold artifact and field, with a passing field coverage review.

Summary fact coverage is distinct correctly represented required facts divided by all required facts, counted at most once across overview and topics. Topic coverage is reported separately. Faithfulness uses the mean of completed human scores from 1–5. Optional non-null accuracy and correct-null rate have independent denominators and independent ≥90% gates; overall slot correctness is diagnostic. Missing artifacts fail all applicable slots, including null slots. Temporal component metrics use coherent frozen alternatives and their applicable denominators; mandatory joint correctness includes every mandatory target, including missing predictions. Genuine absence is correct verified empty output divided by gold-empty requested list modules; false absence and strict-absence false rejection are reported separately. Relationship and duplicate precision/recall use curated positive and negative labels; do not manufacture true negatives from all possible pairs. Review completeness uses the independently derived expected review universe; finalized coverage must be 100%, with zero safety violations and pending adjudications.

Apply primary quality and safety thresholds to the 28 primary all-four cases and to the fresh six separately. Historical-original requests, Combined comparisons, subset checks and verifier probes keep separate scopes. Exact D15 thresholds, historical targets, probe targets and the versioned faithfulness anchors are in the rubric JSON; implementation does not change them.

### Coverage plan (not an assembled dataset)

| Item | Approved plan |
|---|---:|
| Unique meetings | 28 |
| Historical / new development / fresh holdout | 16 / 6 / 6 |
| Full extraction requests | 52 |
| Standalone verifier probes | 4 |
| Planned generations | 152 |

The 52 requests comprise 16 historical-original Grouped, 16 historical primary all-four Grouped, 6 new-development primary all-four Grouped, 6 fresh-holdout primary all-four Grouped, 6 paired development Combined comparisons, and 2 subset checks. The four standalone verifier probes are separate from those requests. The six named development scenarios and mandatory coverage dimensions are frozen in the rubric. Fresh holdout requires at least 8 qualifying gold artifacts and at least 2 genuine-empty requested-module instances for each list module, plus applicable field and mandatory temporal denominators. Historical source meetings retain the 10/6 development/holdout split. Deferred artifact gold is excluded; six-key evaluation/public envelopes retain deferred keys null.

| Acceptance target | Approved threshold |
|---|---:|
| Primary clean completion | 28/28 |
| Fresh clean completion, separately | 6/6 |
| F1 and recall per list module; macro F1 | ≥90% each |
| Summary required-fact coverage; faithfulness mean | ≥95%; ≥4.5/5 |
| Applicable non-null accuracy; correct-null rate | ≥90% each |
| Genuine absence; mandatory temporal correctness | 100% each |
| Human review coverage; contract/source identity correctness | 100% each |
| Unsupported claims, fabricated temporal, lifecycle, false absence, unsafe condition removal, semantic duplicates, false merges, unresolved contradiction, pending adjudication, provenance mismatch | 0 |

Historical-original requests retain the approved historical thresholds (16/16 successful, Action F1 100% on source development and holdout, owner/priority and supported temporal targets 18/18, mandatory exact dates 4/4, applicable exact dates 100%, raw exact 90%/87.5%, Summary fact coverage 100%, hallucinations 0). The four verifier probes retain their per-status, verdict, relationship and false-merge thresholds in the rubric. Combined is evaluation-only and separately reviewed; no automatic production fallback.

### Annotation, review, provenance and freeze procedure

1. An annotator reads the immutable transcript and request, records stable gold IDs, evidence segment alternatives, required Summary facts/topics, optional value/null expectations, forbidden artifacts, relationships and Action-only temporal alternatives without seeing model predictions. Every source reference must resolve to the versioned transcript. The annotator records authorship and approval metadata.
2. An independent reviewer checks completeness, source support, lifecycle, scope/conditions, absence, temporal coherence, module masks and duplicate/relationship labels before any prediction review. Disagreements go to an identified adjudicator with affected IDs, original review digests, selected outcome and rationale; retain original annotations and reviews.
3. Hash exact bytes for all dataset assets and bind the rubric, requests, transcript and gold through manifest references. Freeze expected outcomes and coverage review before inference. The manifest payload digest uses `canonical_sha256` after strict validation and excludes the complete `freeze_record`; the freeze record separately binds runtime and execution-plan digests. A post-freeze correction requires a new version and retained original evidence.
4. Human response review is tied to exact response, trace, gold and rubric digests. Derive the expected review universe from saved output and applicable lifecycle/absence assertions; every expected unit must be finalized. Do not use V15 verdicts as human review, gold labels, or a substitute for source grounding.

### CR-19 fresh-holdout custody and access protocol

Keep holdout transcript/request/gold assets in restricted storage. A named holdout custodian controls access; development and tuning identities have no read access. Before freeze, an independent reviewer records the frozen manifest revision, custodian identity, ACL snapshot digest, append-only access-ledger digest and append-only inference-ledger digest for each case, then confirms from those records that there was no development exposure. Record `unseen` only when all evidence supports it; record `exposed` when development exposure is evidenced and `unknown` when evidence is missing or contradictory. Neither exposed nor unknown qualifies as fresh.

The separate `llm05-holdout-freshness-v1` ledger is digest-bound to the frozen manifest. Before eligibility, `validate_holdout_freshness` recomputes the canonical manifest payload digest and rejects stale freeze records; it also requires exact fresh-case coverage and matching revisions. After final inference it requires the first inference timestamp and inference-ledger digest. `unseen` requires an explicit strict-boolean confirmation of no development exposure, plus ACL, access-ledger and inference-ledger digests; `exposed` and `unknown` require consistent non-affirming states. Update the append-only ledger for first inference and subsequent exposure. Access or inference that makes cases available to development invalidates their fresh status. The typed validator enforces evidence consistency; it does not create an ACL, custodian process or ledger storage. No holdout content or unseen claim is included in this repository.

### 05.4A handoff

05.4A must assemble the independently authored 28-case dataset under the restricted holdout procedure, complete every approved coverage review before freeze, resolve remaining CR-14 review/adjudication nested payload precision before accepting those records, bind actual runtime/plan and response provenance, and implement scorer/runner acceptance without changing historical schemas, overlays, thresholds or fingerprints. Live evaluation still requires separate authorization; no G-A/G-B validation here is live acceptance evidence.

Offline plan: 15 supported masks (37 successful fake generations), 48 unsupported masks rejected preflight with zero provider calls; preserve canonical temporal 100 cases and require applicable Action/historical evidence. Separate runtime/generation/evaluation identities (CR-11), per-invocation spending authorization and budget guard (CR-12), review coverage and freshness (CR-19/21), evaluated runtime equivalence (CR-24). Initial settings remain D13/TC-10.9 (A/B output 8192 each, V15 12288; provider 90s, service 300s, evaluation client 330s; temperature 0). Unknown cost is not zero. No paid run, scoring, new pilot artifacts, activation, or spending authorization follows from this document. Actual endpoint capacity, external tuple identity, CR-14 review payload boundaries, §11.4 implementation details and G01–G11 evidence remain pending.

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

### Hybrid 1+2+1 evaluation

Run `uv run --locked --extra test python -m evaluation.four_module_runner preflight hybrid`
from the LLM service directory. The plan reuses the 21 V4 request and gold pairs
under `hybrid-1-2-1-v1` and budgets 84 generations. It binds the ordered stage identities,
profile, stage caps and input hashes. A scripted run requires authorization for the
Hybrid freeze and uses the same per-stage allowance and replay checks as the other phases.
Historical Grouped and Combined plans and scoring remain available under their existing identities.

For live readiness, use the same OpenRouter configuration and external evidence described
above. Run preflight against the Hybrid phase from the LLM service directory.

```bash
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner preflight hybrid --mode live --model-endpoints /private/model-endpoints.json
```

The initial live authorization must cover all 21 ordered Hybrid variants and all 84
planned generations. Use the Hybrid preflight hashes and variant IDs, set `phase` to
`hybrid`, and use a fresh authorization ID and the live policy, privacy, and account
evidence fields described above. Use `max_cases` of 21 and `max_generations` of 84
to authorize exactly this plan. The metadata must cover the largest Hybrid stage budget.
The same cost and replay checks apply to each generation. A continuation requires a
fresh authorization covering its entire remaining plan.

Recheck readiness by adding `--authorization /private/hybrid-auth.json` to preflight.
Once the preflight is ready and live execution is separately authorized, the live command
uses the existing evaluation runner.

```bash
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner run hybrid /private/results /private/hybrid-auth.json --mode live --model-endpoints /private/model-endpoints.json
```

The explicit development service accepts `profile=HYBRID_PROFILE` and the four
`OPENROUTER_HYBRID_*_MAX_OUTPUT_TOKENS` settings in [the environment example](../.env.example).
Each defaults to 32,768. The offline CLI uses those default caps for its scripted plan.
The live CLI fingerprints the Hybrid caps from its effective environment settings.
