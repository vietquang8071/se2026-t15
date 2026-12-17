# LLM-06.3.2 — Development Evaluation

## Outcome

The finalized development score is `COMPLETE` for six Vietnamese variants.
All six requests completed and used the planned 12 Grouped 1+3 generations.
The AI-assisted review remains the source of unit assessments. The human
reviewer accepted the disputed assessments without changes, as reported by the
requester. The finalized review records selective acceptance in the existing
case rationale fields and links to the original draft by SHA-256. The structured
`adjudication` field requires two distinct reviewers' complete original
reviews, so it remains null. The offline score is unchanged.

The external run directory `llm06.3.2-temporal-v1.6` contains
`review-finalized.json` and `score-finalized/report.{json,md}`. Original
records, run plan, and AI-assisted review are retained there.

## Development iterations

| Iteration | Observed result and decision |
| --- | --- |
| Development, JSON object, low reasoning | 5/6 completed. One `PROVIDER_FAILURE` motivated a no-reasoning comparison. |
| No reasoning, JSON object | 4/6 completed. Two `INVALID_STRUCTURED_OUTPUT` failures remained. |
| Diagnostic rerun | 1/2 completed. Evaluation records gained sanitized group, stage, exception, and validation details. |
| Failed-output capture | The single rerun failed structured validation. Opt-in capture retained only generation content for debugging. Captured output can contain transcript-derived text. |
| Prompt revision probe | The single JSON object rerun still failed structured validation. The archived plan retained the `extract-v1.4` label. |
| Strict JSON Schema smoke and development | Basic and full Group B probes succeeded through Relace with reasoning disabled. Full-schema smoke resolved the MEDIUM-02 missing-module failure. The six-case `extract-v1.5` run completed 6/6. The runtime generates closed group schemas from candidate-v4 and retains local validation. |
| Temporal remediation | `extract-v1.6` completed 6/6. Added finite expression forms and clarified extraction of dependency deadlines and cited calendar context. Existing calendar arithmetic and Contract v1 were retained. |

## Final measurements

| Measure | Result |
| --- | --- |
| Action items | 31 TP, 0 FP, 0 FN. F1 100%. |
| Decision log | 12 TP, 5 FP, 1 FN. F1 80.0%. |
| Open issues | 13 TP, 2 FP, 1 FN. F1 89.66%. |
| Macro F1 | 89.89% |
| Required fact coverage and summary faithfulness | 49/68 (72.06%) and 4.83/5 |
| Non-null correctness and correct-null rate | 95/110 (86.36%) and 40/68 (58.82%) |
| Grounding | 337/339 supported. Two uncertain units count as unsupported in the scorer. |
| Hallucinations and fabricated temporal resolutions | Zero recorded serious hallucinations, other hallucinations, or fabricated temporal resolutions. |
| Mandatory temporal | 21/31 (67.74%). Dependency or missing 8/8. Exact, range or status 13/23. |
| Technical and execution checks | 6/6 requests passed contract, source identity, timestamp, module-mask, generation-count and sequence checks. No failures, timeouts or truncation. |
| Latency | End-to-end mean 11.56 s, median 10.68 s, p95 18.12 s. Group A and B means 4.23 s and 7.29 s. |
| Usage and actual cost | 81,580 input, 21,370 output and zero reasoning tokens. USD 0.0122616 total, about USD 0.002044 per completed request. All 12 charges reported. |

## Remaining issues

- HARD-03 ACT-07 omitted the expected inclusive range February 28 through
  March 2, 2028. Its longer phrase starts with `hạn` and also misses the frozen
  raw alternative. ACT-08 retained `ngày 8` but failed to resolve March 8, 2028,
  despite the transcript's explicit calendar context.
- Several HARD-03 and HARD-05 outputs have correct calendar dates or endpoints
  but include leading words such as `hạn` or `Lịch` outside the frozen raw
  span. HARD-03 ACT-10 has a longer span and correctly leaves the impossible
  date unresolved. The existing scorer still requires exact frozen spans.
- HARD-03 DEC-004 and ISS-004 each merge two gold items. Each earns one match.
  The three EASY-06 decision lifecycle false positives are grounded statements,
  corrections or clarifications. The two uncertain grounding units concern the
  EASY-01 action context citation and HARD-05 overview deadline generalization.
- Same-deadline calendar context attribution depends on model extraction.
  Six development meetings establish neither full V4 coverage nor an English
  semantic score. The observed upstream route does not guarantee future routing.

## LLM-06.3.3 handoff

Use the selected development configuration as the freeze candidate. OpenRouter
served `deepseek/deepseek-v4.1-flash-1017` and reported Relace on all 12 calls.
Use strict `json_schema`, temperature 0, reasoning `none`, required parameters,
32,768 output tokens per group, context capacity 524,288, 180 s provider timeout
and 300 s request timeout. The recorded run disabled streaming, fallback and
retry. Its development cap was six cases, 12 calls, USD 3 total and USD 0.25
maximum per generation. Those limits apply to this archived plan.

| Development binding | Value |
| --- | --- |
| Runtime, prompt and candidates | `grouped-1+3-v1`, `extract-v1.6`, `candidate-v4` |
| Git SHA | `75ea84a41f4e246601dc1b24a6522f4d2e3d3309` |
| Runtime source SHA-256 | `f50c6f89cfd9eed5fd31910b2a91bfdd9c286dd15f7b88d6e7d85e8ce664ee75` |
| Prompt SHA-256 | `fe055163701c7d7b598f4aaf8f35fa369c30a77bbc0609872408bb633c318a91` |
| Configuration SHA-256 | `045e7f5e822d32be4b951badb50a17698b51f6c73470204e1ec34f25af6c7356` |
| Dataset manifest SHA-256 | `0ef8429c1b8332752a6765d9c8a1faffc60fdf52a31a7346a8c4a950fc4c8305` |
| Reviewed gold SHA-256 | `fff843dbf75def1bfc8fe2543f1bfc1572e992c445055fb219e0ed087b376eb5` |
| Rubric SHA-256 | `631ca65387e9f1249b6fcdc5f75174cf9b716234f4c479ce61f6211c7262b100` |
| Preflight SHA-256 | `9d9f3a85517c9772078838da0adefe8f3b6469d73bbd65c08794224e65cf7d18` |
| Run plan SHA-256 | `22a1e42954e5d19f66d4610a8f6fd033985e0be28f4255d71889f1b64b0938fb` |
| Finalized review SHA-256 | `35ab3ed969d35fa0019ee3c288e7a8abb09641a4f276f09dcd40f931d1f1cc06` |
| Finalized evaluation fingerprint | `951df46677e994a2b59d1a585503ed13f47489cde8f31b52d9ed006f12555244` |

The next milestone is a separately authorized freeze and final V4 run across
20 meetings, 21 variants and 42 planned calls. Freeze the final plan and its
own limits and provider evidence before execution. Score the English MEDIUM-03
variant separately and retain the approved N09 and X13 scope boundaries.
[Implementation roadmap](../llm-06-implementation-roadmap.md)
