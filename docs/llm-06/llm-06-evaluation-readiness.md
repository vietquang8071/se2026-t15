# LLM-06.3.1 — Evaluation Readiness

**Project:** SE2026-T15 — Meeting Minutes Assistant  
**Branch:** `feature/llm-05-evaluation-framework`  
**Status:** Approved evaluation specification. [Readiness implementation](report/llm-06.3.1.md) and [final V4 evaluation](report/llm-06.3.3.md) are complete.
**Scope:** Evaluation readiness only

## 1. Objective

Prepare the existing evaluation framework for controlled live evaluation of the Grouped 1+3 extraction runtime. Reuse existing loaders, schemas, runner, scoring, review templates, provenance and reporting utilities wherever possible.

The LLM extracts information; Python performs deterministic validation and metric aggregation; humans assess semantic quality. The evaluator measures and reports, without automatic quality acceptance verdicts.

These six readiness decisions are local to LLM-06.3.1 and must not be confused with the original architectural D01–D07 decisions in the LLM-06 overview. The approved V4-only scope and reporting-only policy supersede the earlier dataset and quality acceptance gate requirements.

## D01 — Dataset & Evaluation Scope

- Use only `apps/llm-service/evaluation/datasets/llm05-pilot-v1-v4` for live evaluation.
- Evaluate 20 unique synthetic meetings: 10 Easy, 5 Medium and 5 Hard. MEDIUM-03 has an additional English variant, yielding 21 request variants.
- Evaluate Summary, Action Items, Decision Log and Open Issues using the existing Grouped 1+3 runtime.
- A complete V4 run plans 21 requests and 42 generation calls (two per request).
- Reuse the existing transcript, request, gold and manifest assets. No new dataset, fresh holdout or historical live rerun.
- Retain historical offline regression coverage.
- Gold annotations have already been reviewed by the project lead; no additional mandatory gold review. Record the approval and freeze the reviewed version before final evaluation.
- Report results as a V4 benchmark, not an independent holdout or evidence of generalization.

## D02 — Minimal Evaluation Runner

Extend `evaluation/four_module_runner.py` rather than building a separate evaluation framework.

| Command | Responsibility |
|---|---|
| `validate-dataset` | Validate existing dataset and asset integrity offline. |
| `preflight` | Validate selected cases, configuration, context capacity and execution limits without inference. |
| `run` | Execute selected cases in scripted or explicitly authorized live mode. |
| `prepare-review` | Generate human review templates from saved records. |
| `score` | Calculate metrics and generate reports offline. |

- Support selection of one, multiple or all request variants.
- Execute sequentially through the existing production extraction service factory; do not duplicate extraction logic.
- Group A extracts Action Items; Group B extracts the requested subset of Summary, Decision Log and Open Issues. Each receives the full transcript independently.
- Preserve the existing one/two-call behavior for requested module masks; V4 requests all four modules.
- No automated semantic verifier, repair, synthesis, retry, fallback or continuation chain.
- Freeze the execution plan before generation; preserve failed and unattempted cases in the reporting scope.
- Apply the execution safeguards and per-case persistence specified in D06.

## D03 — Model & Runtime Configuration

The following are initial evaluation settings, configurable through the existing settings and `.env` mechanism.

These settings record the approved readiness starting point. The [final V4 freeze](report/llm-06.3.3.md#backend-handoff) records the effective settings used for the measured results.

| Setting | Approved starting value |
|---|---|
| Provider | OpenRouter |
| Model | `deepseek/deepseek-v4.1-flash-1017` |
| Temperature | 0 |
| Reasoning effort | `low`, if supported |
| Group A maximum output tokens | 16384 |
| Group B maximum output tokens | 16384 |
| Provider timeout | 180 seconds |
| Extraction timeout | 300 seconds |
| Response format | JSON object |
| Streaming | Disabled |
| Execution | Sequential |
| Automatic retry / model fallback | Disabled |
| Provider fallback | Disabled (`allow_fallbacks: false`) |

- Verify actual model availability, route capabilities, context capacity and supported parameters before authorized live execution; these have not been live-verified in readiness design.
- Reuse existing context capacity estimation and preflight both rendered groups before the first generation. No silent truncation or model switching.
- The 300-second extraction deadline covers the whole request; each provider call is bounded by the smaller of 180 seconds and the remaining extraction time.
- Record effective settings and actual model/provider route when available. Disabling provider fallback does not itself pin a provider route.
- Keep backend whole-request retry unchanged. The evaluation runner invokes the extraction service directly and does not exercise backend retries.
- Tune settings during LLM-06.3.2, then freeze before LLM-06.3.3. Do not apply evaluation timeout changes to production without coordinating the backend client deadline.

## D04 — Scoring & Reporting Policy

Reuse `evaluation/four_module_scoring.py` and existing reporting utilities. Report measured values, counts, denominators and errors. Do not introduce quality thresholds, acceptance gates or automatic PASS/FAIL/ACCEPTED verdicts.

| Category | Metrics |
|---|---|
| List extraction | TP, FP, FN, precision, recall, F1 per module; macro F1 across Action Items, Decision Log and Open Issues |
| Summary | Required fact coverage and faithfulness |
| Optional fields | Non-null correctness and correct-null rate, with separate denominators |
| Temporal | Mandatory temporal correctness and fabricated temporal resolutions |
| Grounding and safety | Unsupported claims and hallucinations, including severity |
| Technical | Contract, identity, source reference, timestamp, module mask and generation count correctness |
| Reliability | Planned, attempted, successful, failed, timed-out, truncated and not-attempted cases; clean completion rate |
| Performance | Group A/B and end-to-end latency; mean, median, p95, maximum and sample counts |
| Resources | Input/output/reasoning tokens, expected/actual generation counts, known costs, unknown charges and cost per meeting |

### Aggregation and completeness

- Compute primary semantic metrics on the 20 unique Vietnamese meeting variants. Report the additional MEDIUM-03 English variant separately to avoid double weighting; include its content and language quality.
- Include all 21 variants in technical and operational reporting for a full run.
- Aggregate list-module TP/FP/FN across cases (micro metrics per module), then compute macro F1 across the three modules. Correct absence is reported separately, not counted as TP.
- Keep failed requests in the planned denominator; count missed gold artifacts as FN for failed requests. Do not silently exclude missing records or unattempted cases. Distinguish missing evidence from observed failure and label partial semantic metrics with their reviewed scope.
- Undefined or inapplicable denominators must be reported explicitly, not treated as perfect scores. Unknown costs are not zero.
- Use `COMPLETE` / `INCOMPLETE` only for evaluation completeness, not model quality. A completed evaluation may contain failed extraction requests. Missing required records or reviews must be visible.
- Review flags do not exempt semantic errors. Preserve technical contract validation and safety safeguards; removing quality gates does not relax runtime requirements.

## D05 — Human Review

- Reuse the existing JSON review template and review validation/provenance mechanisms. No new frontend, API, database or review service.
- Record the project lead's existing gold review confirmation and the reviewed gold fingerprint. Freeze gold before final inference; do not adapt gold to model predictions.
- Human reviewers determine semantic matching, grounding, business lifecycle correctness, summary fact coverage, faithfulness, field correctness and hallucination severity.
- Python validates deterministic contract properties, source ID existence, timestamps, calendar rules and review integrity; it aggregates human labels into metrics.
- Use one-to-one semantic matching rather than exact text matching. Unmatched predictions are FP; unmatched gold artifacts are FN. Duplicate predictions do not earn additional matches. Field errors are scored separately when the core artifact is matched under the rubric.
- Reviewer policy: single reviewer with selective adjudication by a second reviewer for ambiguous or disputed cases, including serious hallucination disputes. No mandatory dual review of every case.
- Bind review annotations to the exact request, response, gold and rubric. Preserve reviewer identity, timestamp and adjudication evidence. Changed inputs invalidate incompatible reviews.
- Missing reviews must not be treated as correct. Human review supplies annotations, not automatic acceptance decisions.

## D06 — Execution Safety & Evidence

### Authorization and limits

- Scripted execution is offline. Live execution requires explicit authorization and successful offline preflight.
- Approved spending limit: **USD 2 per live run**, supplied through `--spend-limit-usd 2`, not hardcoded.
- Require finite case and generation limits: at most 21 variants and 42 calls for a complete V4 run; smaller selections use appropriate limits.
- Check projected spending before each generation and stop when the remaining budget is insufficient. Confirm an appropriate OpenRouter account/key spending limit; local estimation alone cannot guarantee provider-side charges.
- No paid calls in readiness implementation or automated test suites.

### Failure handling

| Event | Behavior |
|---|---|
| Successful case | Persist record and continue. |
| Invalid JSON/schema, truncation, group failure or timeout with known cost | Record failed case and continue if global safeguards permit. |
| Group A failure | End the case; do not execute Group B. |
| Group B failure | End the case; do not publish a partial successful extraction. |
| Unknown charge, insufficient budget, unexpected model or global configuration/authentication failure | Stop safely and preserve evidence. |
| User cancellation | Stop and preserve completed records. |

Fail fast within a case, continue on isolated case errors across the run, and stop on global safety failures. Record remaining planned cases as `not_attempted`. No automatic retry, fallback, resume or continuation chains; reruns use a new run directory.

### Evidence storage

Preserve the existing execution record schema (`entry`, `response`, `error`, `outcome`, `calls`, `seconds`). Add only essential live execution metadata. Change persistence from one batch JSON write to one durable JSON record per case; keep the response inside its record.

```text
run-001/
├── run-plan.json
├── metadata.json
├── records/
│   ├── EASY-01.json
│   ├── EASY-02.json
│   ├── ...
│   └── HARD-05.json
├── review.json
├── report.json
└── report.md
```

The file names above illustrate the layout; variant identifiers must remain unique, including the English variant.

- Store outputs outside the repository, using a user-supplied output directory under `~/Study_Space/SE-Evaluation-Results/` as the normal local convention.
- Persist each case immediately and safely; preserve prior records on interruption. Prevent accidental overwrite or replay into an existing run.
- Do not duplicate responses in a separate directory. Do not persist API keys or secrets.
- Support offline review preparation, rescoring and report generation from saved evidence.

### Provenance and freeze

Reuse `evaluation/provenance.py` and existing hashing utilities. Record Git revision and runtime fingerprint, prompt version/fingerprint, dataset/request/gold hashes, requested and actual model/route, effective configuration, rubric version, selected variants, execution plan, response/record hashes and review provenance.

Before final evaluation, freeze runtime, prompts, model/configuration, dataset, reviewed gold, rubric and execution plan. Changes require a new run; do not mix predictions from different frozen configurations into one final benchmark. Reproducibility means traceable experimental conditions and offline metric recalculation, not guaranteed identical model outputs.

## 2. Implementation and validation

Implement LLM-06.3.1 in one coherent batch with logical atomic commits. Reuse current code and selectively recover necessary safety mechanisms from the LLM-05 baseline; do not restore obsolete verifier or orchestration infrastructure.

- Extend the existing runner with offline preflight, controlled live mode, frozen plans and durable per-case records.
- Update scoring and reporting to preserve planned scope, support completeness reporting and remove quality acceptance gates.
- Reuse review templates and provenance; update the rubric and documentation to reflect the approved policies.
- Validate with targeted affected tests and an offline scripted run, including failure continuation, safety stops, persistence, missing evidence, offline scoring and no-overwrite behavior.
- Update the LLM-06 overview and implementation roadmap to reflect the V4-only scope and reporting-only policy; retain historical offline tests and technical contracts.
- No live inference, production activation, branch change or merge as part of readiness.

## 3. Subsequent milestones

| Milestone | Scope |
|---|---|
| LLM-06.3.1 | Offline readiness implementation and targeted validation. |
| LLM-06.3.2 | Separately authorized limited V4 development evaluation and tuning. Proposed representative subset: two meetings per difficulty, 12 planned calls. |
| LLM-06.3.3 | Freeze configuration, separately authorize full V4 evaluation, complete human review, generate reports and run milestone regression. |

Final quality interpretation and any production activation decision remain with the project team, not the evaluator.

## 4. Status and limitations

D01–D06 are approved design decisions. This document is a design specification, not an implementation report or test result. Gold review completion is based on the project lead's confirmation; it has not been independently repeated. Live model availability, actual provider pricing/capabilities and the new timeout configuration remain unverified. No repository modifications or paid calls were performed to produce this document.
