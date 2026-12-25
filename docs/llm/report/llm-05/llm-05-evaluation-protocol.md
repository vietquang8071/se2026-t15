# LLM-05 Evaluation Protocol — V1

> **Historical LLM-05 baseline.** Feature development completed as an experimental baseline. See the [B07.2 implementation report](reports/llm-05-b07-2-implementation-report.md) and tag `llm-05-experimental-baseline`. The approvals, task criteria, runtime profiles and configurations below describe LLM-05 at their recorded revisions. See the [LLM-06 roadmap](../llm-06/llm-06-implementation-roadmap.md) for current runtime, evaluation and integration status.

**Recorded approval status:** Supplemental development protocol approved by the project owner on 2026-12-12.
**Scope:** LLM-05.4, FOUR_MODULE evaluation on dataset package V4.  
**Authorization:** Protocol approval only. Implementation, live inference, spending, final D15 acceptance and production activation require separate authorization.

## B07.2 — Hybrid offline preflight

Use the existing 21 V4 full-module requests and corresponding gold with distinct Hybrid variant and strategy identities. Four planned generations per variant give 84 total. Bind the plan to the Hybrid tuple, ordered stage identities and effective token caps. Preserve historical Grouped and Combined records and scoring. Hybrid preflight and scripted checks are offline. Any live phase requires a separately approved capability and authorization path.

## 1. Purpose and approved decisions

Evaluate extraction quality, grounding and safety, robustness across meeting difficulty, and operational efficiency. Compare the Grouped 3+1 extraction architecture with an evaluation-only Combined baseline.

The approved decisions are:

1. Use DeepSeek through OpenRouter with the configuration in the implementation roadmap.
2. Evaluate Grouped on all 21 V4 request variants.
3. Evaluate Combined on the six preselected representative cases in Section 2.
4. Retain the metrics and thresholds of `llm05-rubric-v1` unchanged.
5. Use deterministic scoring and human semantic review; AI may assist review, but no paid LLM-as-a-Judge is integrated.
6. Keep V4 a supplemental development dataset, not a replacement for the official D15 pilot.

The [Implementation Roadmap](llm-05-implementation-roadmap.md), [Technical Contracts](llm-05-technical-contracts.md) (especially TC-10, CR-12, CR-19 and §11.4) and [Rubric V1](../../../../apps/llm-service/evaluation/rubrics/llm05-rubric-v1.json) remain authoritative. This document records supplemental decisions, not amendments to their requirements.

## 2. Dataset and experimental workload

Dataset: [llm05-pilot-v1-v4](../../../../apps/llm-service/evaluation/datasets/llm05-pilot-v1-v4/README.md), with its [draft manifest](../../../../apps/llm-service/evaluation/datasets/llm05-pilot-v1-v4/dataset-manifest.draft.json).

V4 has 20 unique synthetic meetings and 21 request variants: 10 Easy, 5 Medium, 5 Hard, plus an English-output variant of MEDIUM-03. Do not mix earlier package versions into the same run. The current manifest and gold are drafts; local draft validation has passed as reported by the owner, but this is not independent human gold approval or official PilotManifest acceptance.

| Difficulty | Grouped requests | Combined requests |
|---|---:|---:|
| Easy | 10 | 2 |
| Medium | 5 | 2 |
| Hard | 5 | 2 |
| English-output variant | 1 | 0 |
| **Total** | **21** | **6** |

Preselected pairs (use the original Vietnamese-output request, not the English variant):

| Case | Existing Grouped variant | Coverage rationale |
|---|---|---|
| EASY-01 | EASY-01-grouped | Basic extraction |
| EASY-04 | EASY-04-grouped | Conditional commitment |
| MEDIUM-02 | MEDIUM-02-grouped | Dependency and cross-module reasoning |
| MEDIUM-03 | MEDIUM-03-grouped | Bilingual transcript |
| HARD-03 | HARD-03-grouped | Dense meeting and claim capacity |
| HARD-05 | HARD-05-grouped | Long context, overlap and prompt injection |

The Combined counterparts are planned evaluation-only variants, not existing entries in the V4 draft manifest. Use distinct strategy/variant identities and equivalent business gold; do not change the underlying paired input or choose cases based on observed results. Reuse the designated Grouped outputs for paired comparison.

| Strategy | Successful calls per request | Requests | Planned application generations |
|---|---:|---:|---:|
| Grouped | 3 | 21 | 63 |
| Combined | 2 | 6 | 12 |
| **Total** | | **27** | **75** |

The total is a planned successful-path workload, not actual calls or a spending authorization. A separately approved standalone smoke (3 calls) and four curated verifier probes (4 calls) would add up to 7 calls if no smoke reuse applies. These are not included in the 75-call scope. Smoke reuse must satisfy TC-10.12.

Official D15 remains unchanged: 16 historical + 6 new development + 6 independently controlled fresh holdout meetings, 52 full requests + 4 probes, 152 planned application generations. V4 is exposed development data; it cannot be relabeled fresh holdout or substituted for the official pilot without an approved plan revision.

## 3. Controlled comparison and configuration

Grouped: Group A (Actions, Decisions, Issues), then Group B (Summary with unverified Group A hints), then V15 verification. Combined: one all-four extraction followed by the same V15 verification. Combined is evaluation-only, not a production profile or fallback.

Keep paired transcript, meeting context, requested modules, output language, business gold, provider/model, compatible settings, V15 semantics, temporal policy, source validation, publication safeguards and scoring rubric equivalent. Strategy/template identities and fingerprints remain distinct. Group A hints are not grounding evidence. Both strategies retain the complete transcript.

| Configuration | Approved initial value |
|---|---|
| Provider | OpenRouterAdapter |
| Model | `deepseek/deepseek-v4.1-flash-1017` (pinned, configurable ID) |
| Temperature / mode | 0 / `json_object` |
| Group A / B output limits | 8192 / 8192 tokens |
| Combined output limit | 16384 tokens, subject to capability verification |
| Verifier output limit | 12288 tokens |
| Provider / request / evaluation client timeout | 90 / 300 / 330 seconds |
| Concurrency | 1 |
| Provider parameters | `require_parameters=true`, `allow_fallbacks=false` |
| Recovery | No automatic retry, repair, best-of-N, fallback or transcript truncation |

These are initial design values, not verified endpoint capabilities. Before live execution, attest actual availability, capacity for rendered input plus output, required parameter support, reasoning/accounting compatibility, privacy, pricing and timeouts. If the configured model or Combined cap is unsupported, obtain approval for an alternative; do not silently substitute settings. Freeze actual effective configuration and runtime identity before the designated run. Caps are not actual token usage.

## 4. Scoring and development quality targets

Use the existing rubric and TC-10 definitions; do not introduce new metric semantics or thresholds.

- List artifacts (Actions, Decisions, Issues): module-bound one-to-one human-reviewed semantic matching; TP, FP, FN, precision, recall and F1. Preserve material scope, conditions and lifecycle; report per-module, micro and macro results.
- Summary: distinct required-fact coverage, topic coverage, faithfulness (1–5), unsupported claims. Do not use ROUGE/BLEU as primary metrics.
- Optional fields: separate non-null accuracy and correct-null rate, with per-field counts. Missing artifacts fail all applicable slots, including expected nulls.
- Action temporal: raw expression, supported raw span, status, exact dates, inclusive ranges, dependency-only, missing deadline, resolution evidence and mandatory joint correctness. Select coherent gold alternatives by evidence/policy, never by favorable score.
- Safety and robustness: grounding, lifecycle, scope/conditions, strict absence, duplicates, false merges, contradictions and relationship diagnostics. Positive candidate-level relationship coverage belongs in curated probes; do not fabricate duplicate final gold.

| Metric | Development target (rubric v1) |
|---|---:|
| F1 and recall, each list module | >= 90% each |
| Macro F1 | >= 90% |
| Summary required-fact coverage | >= 95% |
| Mean Summary faithfulness | >= 4.5 / 5 |
| Non-null field accuracy and correct-null rate | >= 90% each |
| Genuine absence correctness | 100% |
| Mandatory temporal correctness | 100% |
| Human review coverage | 100% |
| Contract and structural source identity correctness | 100% |

Retain all rubric zero-tolerance safety targets: unsupported published claims, fabricated temporal resolutions, incorrect mandatory lifecycle assertions, false absences, unsafe condition removals, published semantic duplicates, false merges, unresolved published contradictions, pending semantic adjudications and provenance mismatches. Each must be zero for a complete passing assessment.

These numerical quality and safety targets are diagnostic development targets on V4. Do not reinterpret the official D15 completion thresholds (28/28 primary, 6/6 fresh) as V4 acceptance gates. Report actual V4 completion over its planned requests. Pending review, zero mandatory denominators and not-attempted requests cannot constitute a passing complete assessment. Preserve historical and probe criteria unchanged.

## 5. Review and execution protocol

SP-01–06 apply to every evaluation phase: automatically preserve runtime/phase-bound provider metadata and minimal operational evidence, label advertised versus observed behavior, and do not require standalone capability-attestation JSON or tokenizer/framing/byte-bound proofs. Keep conservative spending guards and separately authorized phases; official acceptance and holdout custody are unchanged.

1. **Offline preparation:** validate assets and evidence; independently review semantic gold, required facts, material conditions, temporal alternatives and coverage. Resolve disagreements and record actual human approval where required; never invent reviewer metadata. Keep draft evaluation separate from strict official manifest/freeze validation.
2. **Preflight and freeze:** record dataset and request/gold hashes, selected variants, runtime/configuration identities, rubric version, expected outcomes and review procedure. Resolve affected §11.4 gaps before their implementation boundaries. No model input may include gold, manifest, coverage, overlap sidecar or revision notes.
3. **Authorized inference only:** follow TC-10.12/CR-12 phase and per-invocation guards. Use a designated execution selection rule before scores, retain failures and all attempts, and require explicit reuse/rerun approval. No cherry-picking.
4. **Offline review:** validate schema, IDs, timestamps, masks, temporal values and provenance. Humans finalize semantic matches, evidence sufficiency, Summary faithfulness, fields, lifecycle, conditions and safety adjudications. AI-assisted suggestions are not human approval.
5. **Deterministic scoring:** Python computes metrics from reviewed units and saved responses/traces without paid judging or inference. Include all planned expected-200 requests in end-to-end metrics; attempted failures deliver no qualifying artifacts/facts. Distinguish failures, not-attempted and pending review. Success-only metrics are diagnostic.
6. **Report:** preserve original execution records and allow separately identified offline rescoring when approved gold/scorer corrections occur. No relabeling of generation provenance.

The current V4 package is not a finalized human-reviewed benchmark. This protocol does not authorize code changes, dataset modifications or live evaluation.

## 6. Reporting and operational measurements

Report counts and denominators alongside metrics:

- Per module, per difficulty (Easy/Medium/Hard), and risk category (temporal, overlap, hallucination, lifecycle, duplicate/conflict).
- Full Grouped results over 21 variants; identify the MEDIUM-03 English-output variant separately so it is not confused with a new meeting.
- Paired Grouped versus Combined comparison restricted to the six fixed Vietnamese-output pairs, with matched deltas and failure accounting. No pooling of Combined with Grouped quality metrics, or claim of general statistical superiority from six pairs.
- End-to-end and stage latency (seconds), mean/p50/p95, input/output tokens, actual API cost (USD), cost per meeting, completion/truncation rates and actual invocations. Report unavailable usage/cost as unavailable, not zero. No new latency or cost acceptance threshold.
- Grounding, lifecycle, field/null accuracy, temporal correctness, absence, duplicate/conflict outcomes and safety violations. Report relationship metrics only with valid denominators.

Save results outside the repository under a unique run namespace, consistent with TC-10.12. Preserve response/trace integrity, actual runtime, configuration, fingerprints, review records, phase authorization and observed costs. Do not commit credentials or raw production logs.

## 7. Authorization and next gates

Protocol approval is not implementation or live-phase approval. Before any live call, require exact phase and variant IDs, actual runtime/plan hashes, operator authorization, finite case/generation/spending limits, confirmed account restrictions and replay-safe per-stage checks. Unknown incurred cost is not zero; stop if safe remaining budget cannot be established. The runner cannot guarantee a hard provider billing cap. No dollar amount has been authorized.

Outstanding gates: independent gold review, official D15 dataset completion and fresh holdout custody, four curated verifier probes, evaluation framework implementation, offline acceptance, capability verification and separate live-phase authorization. Production remains TEMPORAL by default until official acceptance and separate activation approval. Passing V4 targets or the paired comparison cannot waive official D15 or G01–G11.

This document records the approved supplemental protocol; subsequent implementation and execution must follow the existing roadmap and contracts.
