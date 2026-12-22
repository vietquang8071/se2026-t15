# LLM-06.3.3 — Final V4 Evaluation and Acceptance

## Outcome

LLM-06 evaluation is complete. The frozen run covered 20 meetings and 21
variants. All 42 planned generations completed. The finalized scorer returned
`COMPLETE` with zero errors, pending reviews, missing records, unattempted
variants, safety stops or forbidden cases. Completion records the measured
results and review coverage. The [evaluation contract](../llm-06-evaluation-readiness.md)
defines no automatic quality threshold or production approval.

The requester confirmed selective human acceptance of ADJ-01 through ADJ-10.
The final review records that confirmation in the case rationales and binds it
to the original AI-assisted review. The original AI reviewer identity and
timestamp remain attached to the unit assessments. Structured adjudication
requires two complete independent originals, so that field remains null.
The external run bundle `llm06.3.3-final-v4` preserves the original draft,
`review-finalized.json`, `adjudication-change-log.md` and `score-finalized/report.{json,md}`.

## Measured results

| Semantic measure | Vietnamese benchmark (20) | English MEDIUM-03 (1) |
| --- | --- | --- |
| Action Items | 77 TP, 0 FP, 0 FN, F1 100% | 3 TP, 0 FP, 0 FN, F1 100% |
| Decision Log | 32 TP, 18 FP, 1 FN, F1 77.11% | 2 TP, 0 FP, 0 FN, F1 100% |
| Open Issues | 33 TP, 10 FP, 0 FN, F1 86.84% | 1 TP, 0 FP, 0 FN, F1 100% |
| Macro F1 | 87.98% | 100% |
| Required summary facts | 145/178 (81.46%) | 6/7 (85.71%) |
| Summary faithfulness | 4.85/5 mean | 5/5 |
| Non-null correctness | 236/275 (85.82%) | 13/13 |
| Correct-null rate | 103/165 (62.42%) | 2/5 |
| Grounding | 886/902 (98.23%) | 37/37 |
| Mandatory temporal | 55/77 (71.43%) | 3/3 |
| Mandatory exact, range or status | 35/57 (61.40%) | 3/3 |
| Mandatory dependency or missing | 20/20 | No applicable units |
| Serious / other hallucinations | 0 / 1 | 0 / 0 |
| Fabricated temporal resolutions | 1 | 0 |
| English output language | Outside scope | 1/1 |

Vietnamese topic coverage was 91/100. Compared with the draft, Vietnamese
fact coverage fell from 146 to 145, topic coverage from 92 to 91, and
faithfulness from 4.90 to 4.85. MEDIUM-03 translated the inclusive “by Friday”
deadline as “trước thứ Sáu,” which excludes Friday on a strict reading. The
action itself resolves December 18 correctly. The separate English summary
retains “this Friday,” and its scores stayed the same. A different reading of
the Vietnamese wording would require explicit reviewer confirmation.

| Operational measure | All 21 variants |
| --- | --- |
| Contract, source identity, timestamp, module mask, success, generation count and sequence | 21/21 each |
| Generations, failures, timeouts and truncations | 42/42 generations, zero failures, timeouts or truncations |
| End-to-end latency | Mean 10.90 s, median 9.17 s, p95 20.51 s, max 22.27 s |
| Group A and B latency | Mean 3.81 s and 7.04 s |
| Tokens | 250,538 input, 61,999 output, zero reasoning |
| Actual cost | USD 0.0354586 total, about USD 0.0016885 per request, all 42 charges reported |

## Limitations and improvement opportunities

- Many unmatched decisions and issues are grounded statements assigned the
  wrong lifecycle or artifact type. Improve discrimination between decisions,
  status updates, dependency reminders and unresolved standalone issues.
  HARD-03 DEC-004 combined two gold decisions and earned one match and one FN.
- The temporal scorer requires the frozen raw span. Added words such as
  `hạn` or `Lịch` can fail that criterion while leaving the calendar result
  correct. Separate actual calendar misses in future remediation, including
  HARD-03 ACT-007 and ACT-008 and week ranges left unresolved in multiple cases.
- MEDIUM-04 ACT-004 published January 27–31, 2027 from a superseded phrase
  despite the later explicit December 22, 2026 deadline. It remains a
  fabricated temporal resolution. The internal budget review conveyed no
  payment or procurement authority, so the serious count stays zero.
  The unsupported Medium blocker rating on MEDIUM-04 ISS-001 is the separate
  other hallucination. Grounded extra context can still miss a frozen correct-null slot.
- V4 is a known synthetic benchmark. One English variant, one observed route,
  and a small sample do not establish broad multilingual quality or a
  production SLA. N09 Action remains in scope. N09 Follow-up and X13 remain deferred.

## Backend handoff

- The evaluated freeze uses `grouped-1+3-v1`, `extract-v1.6`, `candidate-v4`,
  OpenRouter `deepseek/deepseek-v4.1-flash-1017`, strict `json_schema`,
  temperature 0, reasoning `none`, required parameters, 32,768 output tokens
  per group and 524,288 context capacity. All 42 calls reported upstream Relace.
  The run disabled streaming, fallback and retry, and used a USD 2 run cap.
  Reconfirm routing and provider constraints before any separately approved activation.
- Use [Contract v1](../../llm/llm-service-contract.md) via internal authenticated
  `POST /v1/extractions`. Pin the transcript revision and preserve source IDs,
  timestamps, meeting anchor and timezone. Distinguish unrequested modules
  from requested empty lists and preserve nullable fields and review reasons.
  Validate the response before persistence. Keep job ownership, deduplication
  and retry policy in Backend. Reuse the logical request ID on allowed retries
  and respect `retryable` and `Retry-After`.
- Evaluation used a 180 s provider timeout and 300 s total request timeout.
  The existing defaults are 60 s provider, 180 s request and 190 s App client.
  The current App client would time out before a 300 s service request.
  Coordinate the client deadline with headroom beyond the LLM deadline,
  gateway timeouts and worker lease/recovery budgets before any deployment
  change. The total LLM request budget spans both sequential groups.
- Present all results as AI-generated drafts. Provide citation navigation,
  editing, save and export in Application Human Review Level 2. A false
  `needs_review` flag conveys no approval. Exercise the full flow from audio
  through review and export before product rollout.

## Verification and retention

The offline scorer reproduced the finalized JSON and Markdown byte-for-byte
from the archived plan, records and review. It checked frozen assets, run
bindings and review completeness. Current runtime and prompt fingerprints
matched the plan. The full offline suite ran once from `apps/llm-service`
with `.venv/bin/python -B -m pytest -q -p no:cacheprovider` and passed
833 tests in 7.63 seconds.

| Fingerprint | Value |
| --- | --- |
| Run Git SHA | `0f4c958a5918c95edb4c6ee24cc43425cba8dd4a` |
| Runtime source SHA-256 | `f50c6f89cfd9eed5fd31910b2a91bfdd9c286dd15f7b88d6e7d85e8ce664ee75` |
| Prompt SHA-256 | `fe055163701c7d7b598f4aaf8f35fa369c30a77bbc0609872408bb633c318a91` |
| Frozen dataset manifest SHA-256 | `0ef8429c1b8332752a6765d9c8a1faffc60fdf52a31a7346a8c4a950fc4c8305` |
| Reviewed gold SHA-256 | `fff843dbf75def1bfc8fe2543f1bfc1572e992c445055fb219e0ed087b376eb5` |
| Rubric SHA-256 | `631ca65387e9f1249b6fcdc5f75174cf9b716234f4c479ce61f6211c7262b100` |
| Preflight SHA-256 | `56ea1086de0e19b93db4f792091aea8dd0e79eb442449e9823e443fc804575e8` |
| Canonical run plan SHA-256 | `35e47e3a4668a6de6ae21ccbdafb52f3c48e07ed69ed10e499a7fce466e6ad06` |
| Original AI-assisted review file SHA-256 | `ddd89f14c5aeabcdeea2e07213c1c7e358b7a156d19c6435ce6c5d66af43be7c` |
| Finalized review file SHA-256 | `6dd36b0622e4da2c127b1636a9b64ccd4440725d6ec3aaf8835fe9d4c000cb9b` |
| Canonical scorer review SHA-256 | `5946dad9bbe0802770bd8ede9c592764f9c83dd2bac3ed65f392100890235392` |
| Final evaluation fingerprint | `40c721f8a27e550c8e9323d6fe6880ce1f9bac078504d67ce69fdede60286b68` |

The minimal repository record is this report and the roadmap update. If machine
consumption is required, consider a separate reviewed aggregate-only JSON
export with these fingerprints. Keep the plan, metadata, execution records,
original and finalized reviews, change log and official reports together in
the restricted run bundle for offline replay. Exclude credentials, provider
payloads and diagnostics, transcript or prediction copies, transient previews
and duplicate generated reports from repository retention.
