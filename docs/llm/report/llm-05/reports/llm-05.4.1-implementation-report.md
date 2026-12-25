# LLM-05.4.1 implementation report

## Corrective implementation

Paired reports now select the six exact Grouped and Combined variant IDs. The English variant remains in the overall and English-specific Grouped reports. Paired latency reports include Combined-minus-Grouped mean, p50 and p95, with null when a pair is incomplete or a measurement is unavailable.

Grouped and Combined relationship diagnostics now compare curated positive and negative gold relationships against reviewed claim-to-gold mappings from the saved claim inventory. Mappings include suppressed candidates. Unresolved mappings are reported separately, and curated positives without a matching emitted relation count as false negatives. Speech overlap uses timestamp intersections between distinct known speakers. V4 classifies HARD-04 and HARD-05 in that slice, independently of cross-module overlap and duplicate/conflict tags.

The command `.venv/bin/python -m pytest -q tests/evaluation/test_four_module.py tests/evaluation/test_matching.py tests/evaluation/test_llm05_loader.py`, run from `apps/llm-service`, passed 79 tests in 33.53 seconds. A previous run exposed an assertion indexing error in the new test and passed 78 tests. The assertion was corrected before the passing run. No V4 assets or rubric thresholds were changed.

Human reviewers must complete the newly introduced candidate mappings before relationship metrics can be finalized. Their semantic accuracy requires independent review. The full regression remains assigned to 05.4D. Live execution, holdout custody and acceptance remain subject to the existing approvals described below.

Work was performed on `feature/llm-05-evaluation-framework` over `fa037694469b67a30c482c9f7485edf61518fedd`. The scope is offline engineering for 05.4A–C. Results below describe synthetic contracts and control flow. They provide no measurement of model quality, endpoint capacity or real charges.

## Implemented scope

- [Draft data](../../../../../apps/llm-service/evaluation/four_module_data.py) loads V4 through the existing record, request, transcript, rubric and gold validators. Annotation approval remains null. Asset bytes, transcript consistency and the 21-variant inventory are checked. The official loader, historical overlays, V4 files and frozen rubric are unchanged.
- [Scoring](../../../../../apps/llm-service/evaluation/four_module_scoring.py) derives review units from public content, including unmatched items, lifecycle, absence and temporal claims. Normalized exact matches remain proposals. A reviewer partitions each list separately. Python computes pooled and per-module counts, macro F1, facts, topics, faithfulness, value and null slots, temporal categories, grounding and safety diagnostics. The original `match_actions()` remains unchanged.
- Failed deliveries retain gold denominators. Unattempted requests are tracked separately. Incomplete scopes suppress aggregate quality metrics. The report separates success-only, difficulty, variant, risk, strategy and fixed paired results. Risk slices use manifest tags, presence of forbidden annotations and lifecycle-bearing gold. They overlap. Paired differences are Combined minus Grouped. Six pairs cannot establish general superiority.
- [Runtime](https://github.com/vietquang8071/se2026-t15/blob/98db11af95ef56b19e06263e3398e7c20d222eea/apps/llm-service/evaluation/four_module_runtime.py) explicitly composes FOUR_MODULE with a scripted provider. Combined renders the shared instructions and transcript once, checks a strict four-key root and parses each group through Candidate-v3. The shared verifier and publication path accepts a separate internal evaluation origin. Combined has one extraction and one verifier. Probes have only a verifier and cannot construct a public response. The grouped trace and Combined share public target mapping. Production remains TEMPORAL. No public selector, endpoint or Contract v1 field was added.
- [Runner](../../../../../apps/llm-service/evaluation/four_module_runner.py) freezes ordered work, reserves generation allowance, checks runtime and simulated limits at invocation, and stores authorization, execution, response, trace and digest material externally. It distinguishes transport from stage completion. Unknown charges block the next invocation. There is no retry, fallback, best-of-N or paid judging. Offline restore validates the saved runtime binding and request/response identities, masks, source references and timestamps.
- [Verifier fixtures](https://github.com/vietquang8071/se2026-t15/blob/98db11af95ef56b19e06263e3398e7c20d222eea/apps/llm-service/evaluation/four_module_probes.py) specify independent synthetic labels for 38 claims across VP-01–04, with 21 supported, 8 uncertain and 9 unsupported. VP-04 includes positive and negative duplicate, same-target and conflict labels. Test scripts exercise unsupported acceptance as well as the labeled path. The latter rejects VP-01–03 and publishes VP-04 internally. These outcomes describe the scripted fixtures only.

## Usage and evidence

Run from `apps/llm-service`. See [evaluation usage](../../../../../apps/llm-service/evaluation/README.md) for script format, authorization, review and adjudication. Use external private paths and a fresh authorization ID for each synthetic phase.

```bash
.venv/bin/python -m evaluation.four_module_runner validate-dataset
.venv/bin/python -m evaluation.four_module_runner preflight paired
.venv/bin/python -m evaluation.four_module_runner run paired /tmp/llm05 /tmp/auth.json /tmp/scripts.json
.venv/bin/python -m evaluation.four_module_runner prepare-review /tmp/llm05/ID /tmp/template.json
.venv/bin/python -m evaluation.four_module_runner score /tmp/llm05/ID /tmp/review.json /tmp/scores.json
.venv/bin/python -m evaluation.four_module_runner report /tmp/llm05/ID /tmp/review.json /tmp/report.json
```

Validation returned 21 draft requests and four synthetic probes. The plan builder returned the following counts.

| Phase | Requests or probes | Planned generations |
| --- | ---: | ---: |
| smoke | 1 | 3 |
| grouped | 21 | 63 |
| combined | 6 | 12 |
| paired | 27 | 75 |
| probes | 4 | 4 |

The paired phase uses the designated Vietnamese Grouped entries from the same run. MEDIUM-03 English remains a separate Grouped variant. The command sequence above illustrates usage. The tests ran selected successful scripts and an insufficient-reservation paired CLI phase. No complete 75-generation benchmark or human assessment was performed.

### Checks performed

Commands below used the local Python 3.12 environment. Runs overlap and counts must not be summed.

```bash
.venv/bin/python -m pytest -q tests/evaluation/test_{llm05_loader,matching,runtime_identity,scoring,temporal_scoring}.py tests/integration/test_grouped_{verification,final_publication,response_builder}.py
.venv/bin/python -m pytest -q tests/unit/services/test_grouped_diagnostics.py tests/integration/test_grouped_http.py::test_environment_profile_does_not_enable_grouped_production tests/integration/test_grouped_http.py::test_pending_invalid_raw_trace_and_business_equivalence
.venv/bin/python -m pytest -q tests/evaluation/test_{four_module,llm05_loader,matching,runtime_identity,scoring,temporal_scoring}.py tests/unit/services/test_grouped_diagnostics.py
```

The first run passed 211 tests during implementation. The second passed 14 after extracting the shared target mapping. The final targeted run passed 126 tests in 33.81 seconds, including the 17 new framework tests. The full regression is reserved for 05.4D.

## Provisional decisions and limits

The owner approved provisional encoding, runtime digest inventory and replay mechanics for offline fake or scripted use only. The [technical contracts §11.4](../llm-05-technical-contracts.md#114-residual-precision-gaps--explicitly-not-new-approved-policy) still govern live and acceptance decisions.

- **CR-11** uses an in-process identity with Git SHA and cleanliness, source and prompt digests, lockfile, Python and selected dependency versions, the actual five-field profile and scripted settings. Generation binds the request, strategy, stages and curated input independently of gold. Evaluation binds stored records, review and scoring material. No authenticated loopback identity or live freeze is claimed. Local hashes detect changed files against the retained index. They do not authenticate an operator who can replace the whole archive.
- **CR-12** uses sequential execution and exclusive authorization markers under `/tmp/llm05-scripted-<uid>`. The ledger is host-local and temporary. Removing it defeats replay detection. An interrupted folder without an index is quarantined from scoring. Synthetic costs exercise conservative stop behavior. Actual account controls, in-flight billing, cancellation and durable cross-host replay require owner approval and live-specific validation. The runner cannot enforce a hard billing cap.
- **CR-14 and CR-21** use keyed review collections, explicit reviewer decisions and recorded disagreement resolutions. No inferred human approval is granted. Preserve original files for audit. Changes to frozen dataset bytes prevent ordinary restore. A future approved gold migration requires a separately reviewed mapping and retained original provenance. Same-run paired reuse is supported. Cross-run reuse, a Combined safety ruling and official acceptance remain disabled.
- **CR-19** has no fresh data access path here. The official pilot still requires the 16 historical meetings and their all-four variants, six new development meetings, six independently held fresh meetings, coverage checks, reviewed gold, four approved probe records, two subset checks and official freeze. V4 and these code fixtures cannot discharge those obligations.

## Handoff to 05.4D

Proceed to the full offline regression and adversarial acceptance matrix in 05.4D. Include review disagreements, independent probe and date oracles, incomplete trace and authorization scenarios and all requested module subsets. Resolve the live gates above, endpoint capabilities, model and cap support, timeouts and privacy before considering any paid phase. There was no live inference, API spending, fresh holdout access, production activation, commit or push.
