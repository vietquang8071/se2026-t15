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
  [Review rubric](../../../apps/llm-service/evaluation/rubrics/llm06-v4-review.md)

## Offline validation

Run from `apps/llm-service` with the existing local Python 3.12 environment.

| Check | Result |
| --- | --- |
| `.venv/bin/python -m evaluation.four_module_runner validate-dataset` | Validated 20 meetings, 21 variants and 42 planned generations. |
| `.venv/bin/python -m pytest -q tests/evaluation tests/integration/test_draft_extraction.py tests/integration/test_large_input_timeout.py tests/unit/providers tests/contract` | 502 passed. Includes historical evaluator tests, request/response contracts and Grouped 1+3 runtime checks. |
| Full V4 scripted CLI run | Persisted 21/21 records. 19 completed, 2 injected failures, 1 truncated case, and 41 of 42 planned generations attempted. The report was `INCOMPLETE` with 19 pending reviews. |
| Scripted CLI and offline mock transport | Covered successful extraction, Group A/B fail-fast, continuation, budget/charge/model/authentication/cancellation stops, immediate persistence, collision prevention, tampered and missing evidence, review binding, English review and offline rescoring. |
| `tests/unit/prompts` on the working copy and a separate archive of the starting `HEAD` | The same 12 tests failed in both. They still reference removed prompt v1.0/v1.2 assets or behavior. |
| `git diff --check` | Passed. |

The Backend was outside the changed code and its runtime retry suite was deferred
with the full milestone regression to LLM-06.3.3. No live inference, paid API
calls or production activation took place. Model availability, route
capabilities, billing and the live timeout settings still need verification.
The V4 sample measures a synthetic benchmark.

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
