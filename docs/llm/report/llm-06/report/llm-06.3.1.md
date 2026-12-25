# LLM-06.3.1 — Evaluation Readiness

## Implemented

- Validated V4's 20 synthetic meetings and 21 request variants. The full plan has
  42 generations across Group A and Group B. The project lead's completed gold
  review is recorded from the approved D01/D05 specification. The reviewed gold
  is frozen at canonical SHA-256
  `fff843dbf75def1bfc8fe2543f1bfc1572e992c445055fb219e0ed087b376eb5`.
  [Approved decisions](../llm-06-evaluation-readiness.md)
- Added offline preflight and sequential scripted/live execution through the
  existing extraction service. Both paths share rendering and context checks.
  Evaluation defaults are DeepSeek V4.1 Flash via OpenRouter, temperature 0, low
  reasoning, 16384 output tokens per group, 180 seconds per provider call and a
  300-second extraction deadline. The extraction deadline can shorten a call.
  The adapter requests JSON, disables streaming and provider fallback, and
  makes one attempt per generation. The Backend continues to own its
  whole-request retry policy.
- Reused the baseline's external output directory, exclusive writes and
  pre-generation budget check. The frozen plan records settings, prompts,
  runtime/Git identity, asset and rubric hashes and ordered calls. Each durable
  case file embeds the response and binds to the plan and record hash. A safe
  stop preserves completed cases and records the remaining cases as
  `not_attempted`. Scoring also distinguishes missing files after interruption.
- Kept one-to-one human matching, evidence checks and optional adjudication.
  Reports show measured metrics and completeness. Observed failures contribute
  missed gold. Missing evidence leaves the semantic scope partial. The
  Vietnamese aggregate and the English MEDIUM-03 variant have separate semantic
  results, with technical and operational results across all planned variants.
  [Review rubric](../../../../../apps/llm-service/evaluation/rubrics/llm06-v4-review.md)

## Review remediation

| Finding | Resolution |
| --- | --- |
| F01 — Temporal scoring | The canonical matched-null path already scored correctly. The scorer now handles absent parent resolutions explicitly and applies status, dates, review flag and evidence checks only where the frozen alternative requires them. Regression tests use V4 gold to distinguish correct absence, a missed action and an unexpected deadline, and to check mandatory non-null resolution components. Gold and temporal policy needed no changes. |
| F02 — Frozen plan | Confirmed that execution previously trusted a supplied plan. Execution now verifies the plan fingerprint and recomputes offline preflight from effective settings, selected request/gold bindings, rendered groups, limits and provider evidence. Mismatches stop before opening the provider transport or creating the run directory. |
| F03 — Technical metrics | Confirmed that permitted fail-fast prefixes were credited as correct generation counts. Returned-response checks use only returned responses. Execution success, exact generation count and allowed group sequence use attempted requests, with explicit numerators and denominators. Failures retain error codes and truncation has a separate category. Invalid record shapes, invalid response contracts and broken provenance are rejected. Missing records remain visible in the planned scope. |
| F04 — Cost reporting | Reporting now shows the known subtotal, unknown generation charges and total-cost averages per attempted and successful request. Both averages include spend from failed attempts. They are unavailable when charges or records are missing. Unique planned meetings and request variants have separate counts. |
| F05 — Markdown reporting | Added tables for list extraction, semantic and temporal measures, grounding and safety, technical results, execution, latency, tokens, costs and failure categories. JSON retains per-variant diagnostics. Vietnamese and English semantic aggregates remain separate. |
| F06 — Prompt tests | Replaced v1.0/v1.2-only assertions with the current Grouped 1+3 prompt and candidate schema. Removed expectations for retired prompt layout, narrower module/context behavior and the dedicated decision template. Preserved regression checks for supported masks, unsupported capabilities, language, meeting and transcript serialization, literal transcript data, template validation, message shape and active grounded decisions. The runtime prompt assets needed no changes. |

## Offline validation

Run from `apps/llm-service` with the existing local Python 3.12 environment.

| Check | Result |
| --- | --- |
| `.venv/bin/python -m evaluation.four_module_runner validate-dataset` | Validated 20 meetings, 21 variants and 42 planned generations. |
| `.venv/bin/python -m pytest -q tests/evaluation tests/unit/prompts tests/unit/providers tests/integration/test_draft_extraction.py tests/integration/test_large_input_timeout.py tests/contract` | 527 passed, including all 12 updated prompt cases, eight rejected frozen-plan mismatch cases, historical evaluator tests and Grouped 1+3 contract/runtime checks. |
| Full V4 scripted CLI run and offline score | Persisted 21/21 records and attempted 41/42 planned generations. Returned responses passed contract checks 19/19. Execution completed 19/21 requests. One injected structured-output failure and one truncation were reported. The report was `INCOMPLETE` with 19 pending reviews. |
| Partial and corrupted evidence | Tests distinguish missing records and unattempted cases from failed attempts, reject invalid observations even with a recomputed record hash, and preserve unknown charges in cost outputs. |
| `git diff --check` | Passed. |

Readiness checks are complete for separately authorized LLM-06.3.2 development
evaluation. Model availability, route capabilities, pricing and live timeout
behavior still need verification. No live inference, paid API calls or production
activation took place. The Backend retry suite and full milestone regression remain
scheduled for LLM-06.3.3.

## CLI usage

Commands run from `apps/llm-service`. For local runs, use a new directory under
`~/Study_Space/SE-Evaluation-Results/`. Each `--case` selects one request variant.
Omit selection for all 21 variants. Script JSON maps each selected variant ID
to an array of `ProviderResult` objects in Group A/B order.

```bash
run_dir=~/Study_Space/SE-Evaluation-Results/v4-scripted-001
.venv/bin/python -m evaluation.four_module_runner validate-dataset
.venv/bin/python -m evaluation.four_module_runner preflight --case EASY-01-grouped
.venv/bin/python -m evaluation.four_module_runner run "$run_dir" \
  --case EASY-01-grouped --script /tmp/scripts.json
.venv/bin/python -m evaluation.four_module_runner prepare-review "$run_dir"
.venv/bin/python -m evaluation.four_module_runner score "$run_dir"
.venv/bin/python -m evaluation.four_module_runner score "$run_dir" \
  --review "$run_dir/review.json" --output "${run_dir}-rescore"
```

Edit the generated `review.json` after preparation. The first score writes
`report.json` and `report.md` into the run directory. Use a new `--output`
directory to rescore after edits. Global stops write evidence and return a
nonzero exit status. Rerun into a fresh directory.

## Prerequisites for LLM-06.3.2

Obtain separate authorization for the selected variants and confirm an
OpenRouter account or key spending cap appropriate to the USD 2 run. Verify
the exact returned model ID, eligible route capabilities, context window,
output limits, JSON object mode, reasoning parameters, retention and pricing.
Provider fallback is disabled. Routing is not pinned, so use a conservative
per-generation USD bound that covers all eligible routes and all planned
prompt/output budgets, including reasoning where billed. The local bound
depends on that evidence and actual costs returned by the provider.

Set the key and verified `OPENROUTER_CONTEXT_CAPACITY_TOKENS` through the
environment or a private evaluation `--env-file`. Run `preflight` in default
scripted mode with that same env file and variant selection to inspect the
effective configuration and copy `configuration_sha256`. Prepare a private
provider evidence JSON with exactly three fields.

| Field | Value |
| --- | --- |
| `configuration_sha256` | Effective configuration hash from preflight |
| `reference` | Sanitized reference to the dated provider capability and pricing evidence |
| `max_generation_cost_usd` | Positive decimal upper bound for one generation, preferably a JSON string |

For live preflight supply `--mode live --env-file <path> --provider-evidence <path>`,
the selected variants, explicit `--max-cases` and `--max-generations`, and
`--spend-limit-usd 2`. For the proposed six-meeting subset the limits are six
cases and 12 generations. After approval, pass the same arguments to `run`
with a fresh output directory, `--authorize-live` and
`--confirm-account-spending-limit`. The runner repeats offline preflight before
generation. Record tuning decisions and freeze the final configuration for
LLM-06.3.3.
