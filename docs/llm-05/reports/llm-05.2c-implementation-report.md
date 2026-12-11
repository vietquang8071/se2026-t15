# LLM-05.2C Implementation Report

**Branch:** `feature/llm-05-group-a`

**Baseline:** `dc55cbe`

**Scope:** Group A qualification acceptance, integrated masks, mixed publication coverage, and offline milestone regression

**Final test remediation baseline:** `24fee422`

## Outcome

The 05.2C acceptance gaps were test and fixture coverage gaps; the existing lifecycle gates, grouped processors, and HTTP capability boundary passed once the stale tests were aligned with the current profile contract. No production code, schema, prompt resource, or capability default changed.

The final full offline suite passed. Technical acceptance is verified. Independent annotation review remains pending human approval for one Decision authority case; no approval is claimed.

## Contract traceability

| Contract / requirement | Implementation and evidence |
|---|---|
| D01, D07, TC-05–06; shared multi-label artifacts | Added integration coverage showing independently qualified Issue+Action, Issue+Decision, and Action+Decision+Issue artifacts remain separate, including mixed artifacts that share evidence. Assignment and a selected remedy do not resolve the Issue or create an unaccepted Decision in the independent fixture. |
| TC-08.2–08.4; CR-06; FC-D02 | Existing V15 lifecycle instructions and disposition mapping were retained. Acceptance fixtures cover pending commitments, proposals, completion before/during the meeting, cancellation, reassignment, partial completion, deferment, conditional commitments, and uncertain final state. Publication tests cover `not_qualified`, `completed`, `cancelled`, `superseded`, and the FC-D02 `negated` rejection path; uncertain task verdicts cannot keep an originally nonempty module publishable. Historical profile code and gold data were not changed. |
| Group A execution composition | The actual HTTP composition now tests all seven nonempty Action/Decision/Issue masks. Every Group A-only request makes exactly two provider calls in `group_a` then verification order and makes no Group B call. Summary-only remains Group B plus verification (two calls); requests spanning both groups use Group A, Group B, then verification (three calls). |
| TC-03.5, TC-06.3–06.7; strict absence | Mixed publication tests cover populated and original-empty Group A modules, and prove unrequested modules create neither absence claims nor artifact targets. HTTP tests exercise uncertain and unsupported absence for each Group A module, plus exhausted nonempty modules, in mixed FOUR_MODULE requests. Each returns `502 UNVERIFIED_EVIDENCE`, omits partial module output, and sends no completion notification. |
| TC-05/06; mixed publication safety | Added all-Group-A final recomputation coverage for original target identity, source-invalid/rejected/lifecycle dispositions, exact mandatory basis IDs, and retained targets. Mixed response construction checks consecutive module IDs and each artifact's own source IDs and timestamp. Existing conflict, duplicate, optional-removal, tampering, and FC-D01 safeguards remain unchanged and are exercised by the full suite. |
| Historical profile and capability boundaries | Updated older HTTP test inputs that used the six-module schema fixture to request only Summary and Actions through the historical TEMPORAL profile. Their response fixtures now advertise that same mask and set unrequested module slots to null through a small projection helper. Canonical six-module JSON fixtures and contract-schema tests remain unchanged. Restored all 63 nonempty mask classifications at grouped orchestration preflight: 15 supported plans and 48 deferred requests rejected before provider calls. This is not exhaustive HTTP acceptance; exhaustive HTTP mask acceptance remains assigned to 05.4D. Existing tests continue to reject historical Decision/Issue requests and deferred modules before generation. |
| TC-10 independent evaluation | Added `tests/evaluation/fixtures/group_a_publication_review.json`, with transcript-derived Action lifecycle and cross-module annotations explicitly marked `pending_human_review`. No production predictions were used as annotation inputs. Existing Decision and Issue review fixtures were read against their transcript text. |

## Final test-correctness remediation

The follow-up at baseline `24fee422` corrected test fixture masks only; production code, schemas, and runtime behavior did not change. Runtime, completion-notification, pairwise, and large-input timeout requests use the supported historical Summary+Action mask. Runtime, notification, and pairwise fake responses are projected to that request mask, preserving the requested artifacts and nulling unrequested module slots. The canonical six-module request and response JSON fixtures remain unchanged.

Grouped orchestration preflight again classifies every nonempty subset of the six public modules. The test verifies 15 supported four-module plans and that all 48 deferred masks fail with `VALIDATION_ERROR` before any provider call. It does not add exhaustive HTTP acceptance.

The delegated-authority Decision annotation remains pending human adjudication, and independent approval of the Group A review fixture remains pending. No review or approval is inferred from test results.

## Annotation review status

The existing Issue fixture was reviewed against its transcript spans; no correction is proposed. The existing Decision fixture has one unresolved annotation:

| Case | Finding | Proposal | Status |
|---|---|---|---|
| `evidenced-delegated-authority` | `seg-001` delegates staging-vendor authority to Lan. `seg-002` says “I decide” but carries no speaker identity or participant mapping, so the fixture does not establish that the speaker is Lan or otherwise authorized. | If transcript speaker metadata identifies Lan, include that identity binding in the review case. If it does not, reclassify the candidate as non-publishable rather than positive Decision gold. | Pending human adjudication; existing Decision annotation left unchanged. |

The new Group A fixture is also pending independent human review. No reviewer identity, adjudication, or approval was fabricated. Do not use these annotations as approved pilot gold until reviewed.

## Validation

Commands ran in `apps/llm-service` with fake/scripted providers only; no live provider calls were made.

| Validation | Result |
|---|---|
| Focused Group A HTTP mask additions | **2 passed** in 7.38s. |
| Focused mixed absence/exhaustion HTTP cases | **9 passed** in 3.72s. |
| Mixed absence and unrequested publication accounting | **4 passed** in 1.16s. |
| Mixed final disposition recomputation | **1 passed** in 4.82s. |
| Cross-module independent overlap | **3 passed** in 2.09s. |
| Mixed response IDs and own-source provenance | **1 passed** in 4.15s. |
| Decision, Issue, and new Group A review-fixture structural checks | **3 passed** in 0.03s. |
| Action lifecycle publication gates | **15 passed** in 2.80s. |
| Historical HTTP, completion-notification, body-limit, and representative deferred-mask compatibility selection | **103 passed** in 1.80s. |
| Final test-correctness remediation selection (`test_runtime.py`, `test_completion_notification.py`, `test_pairwise_completion_notification.py`, `test_large_input_timeout.py`, `test_grouped_orchestration.py`) | First run: **99 passed, 1 failed** in 2.15s because the mask iterator passed a tuple where the request schema requires a list; the fixture builder was corrected. Rerun: **100 passed** in 2.03s. This covers notification, timeout, privacy, concurrency, error handling, and the 15/48 orchestration preflight classification. |
| Final `git diff --check` after test remediation | Passed. |
| Initial full regression, before correcting stale test capabilities | **3,182 passed, 28 failed** in 421.66s. The failures were legacy HTTP tests sending deferred modules through the historical TEMPORAL profile and an outdated exhaustive grouped-mask expectation; no production behavior was changed to accommodate them. |
| Final `uv run --locked --extra test pytest -q` | **3,213 passed** in 409.56s. |
| `git diff --check dc55cbe..HEAD` | Passed. |

## Commit record

| Change | Commit |
|---|---|
| Mixed Group A mandatory, empty, and unrequested publication gates | `cae37eab1f747626c32bc477521e35a442f11ffa` |
| All Group A HTTP masks and mixed terminal-failure boundaries | `b46fb70d6d378e3246a02edc3161adc8c731be5a` |
| Independent Action/Decision/Issue overlap | `0377fb78aed79dbf3f4f31f1eede9f608ce7e6c5` |
| Mixed Group A original-target dispositions and bases | `d0c6c314c24a311b2fd4ac1f75267e5de38d3ece` |
| Mixed response IDs and own-source provenance | `6beabadb9e6ffca7b7e580af84b78de00b10f2fe` |
| Independent Action lifecycle and cross-module review fixtures | `ed7e7a8c8486bbb7ce41848404c06df138933c07` |
| Historical HTTP tests use supported Summary/Action masks | `b8cda9e49b8b04c02dd73fc880f2d88392567cc4` |
| Prior representative deferred-mask checks (superseded by exhaustive orchestration preflight below) | `8c4095199a3d6820aedbe6f19288e0d7224487f1` |
| Historical HTTP request/response mask projection | `39d4b693d586d1c27b291a493c20a6c1319b2d0b` |
| Exhaustive grouped deferred-capability preflight classification | `e2c98ec800f2266aca36a54734e0a0f4abe3c4f2` |

The report is committed separately; its SHA is provided in the delivery message.

## Exit status and limitations

- Group A mask, lifecycle, mixed publication, strict absence, cross-module overlap, historical-profile, and full offline regression checks passed.
- Human review is still needed for the delegated-authority Decision annotation and the new independent Group A fixture. This is the remaining acceptance limitation; no human approval is implied by the passing tests.
- V15 remains semantic verification, not formal entailment. No live-provider accuracy evaluation or paid evaluation was run.
- Exhaustive 15-supported/48-unsupported mask acceptance, 05.4 pilot evaluation, and production activation remain out of scope. TEMPORAL remains the production default.
- 05.3 handoff: proceed with the approved Action temporal consolidation and cross-module relationship/diagnostic work, preserving the 05.2C provenance, lifecycle and independent-overlap fixtures. Follow-up and Timeline remain deferred.
