# LLM-05.1G Implementation Report

**Branch:** `feature/llm-05-foundation-implementation`

**Baseline:** `3856c4e`

**Scope:** G-A evaluation schema/loader foundation and G-B rubric, coverage and freshness validation

**Status:** Implemented and offline-verified; no live evaluation or final pilot acceptance claim

## Delivery summary

The versioned `llm05-pilot-v1` foundation now has strict gold, manifest, rubric, coverage and holdout-freshness models; an explicit dataset-version dispatcher; cross-record validation; a frozen `llm05-rubric-v1`; and independent minimal positive/negative fixtures. Historical loading, overlays, scoring and dataset assets remain compatible. No scoring engine, evaluation runner, 28-meeting pilot data, provider call or production change was added.

### Changed files

- [evaluation/loader.py](../../../../../apps/llm-service/evaluation/loader.py) — explicit version dispatch; historical `load_dataset` remains the historical entrypoint.
- [evaluation/llm05_schemas.py](../../../../../apps/llm-service/evaluation/llm05_schemas.py) — strict manifest, gold, rubric, coverage and holdout-freshness records.
- [evaluation/llm05_validation.py](../../../../../apps/llm-service/evaluation/llm05_validation.py) — references, masks, evidence, temporal coherence, exact workload counts, pair equivalence, coverage quotas, probe claim/target inventory, freeze hash, historical binding and freshness checks.
- [evaluation/llm05_loader.py](../../../../../apps/llm-service/evaluation/llm05_loader.py) — version-specific reads, duplicate-key rejection and validated typed load result.
- [evaluation/rubrics/llm05-rubric-v1.json](../../../../../apps/llm-service/evaluation/rubrics/llm05-rubric-v1.json) — fixed formulas, denominators, scopes, applicability, thresholds and coverage plan.
- [evaluation/README.md](../../../../../apps/llm-service/evaluation/README.md) — metric, annotation, provenance, freeze and CR-19 protocol documentation plus 05.4A handoff.
- [tests/evaluation/llm05_fixtures.py](../../../../../apps/llm-service/tests/evaluation/llm05_fixtures.py) and [tests/evaluation/test_llm05_loader.py](../../../../../apps/llm-service/tests/evaluation/test_llm05_loader.py) — independent four-module fixtures and targeted positive/negative cases.
- [evaluation foundation design note](../../../superpowers/specs/2026-12-11-llm05-evaluation-foundation-design.md) — G-A and G-B decisions and remaining boundaries.

## Contract traceability

| Contract | Implementation and boundary |
|---|---|
| TC-10.1 / CR-14 | Literal dataset/schema/rubric versions, strict required-nullable records, exact keys, duplicate JSON key rejection, stable identities, frozen splits, variants, outcomes, asset SHA-256 and canonical freeze payload digest. |
| TC-10.2 | Independent Summary facts/topics, Actions, Decisions, Issues, optional value/null expectations, forbidden artifacts, relationships and evidence alternatives. Gold keeps all six public module keys; deferred and unrequested modules stay null. |
| TC-10.3 / CR-13 | Coherent Action-only temporal alternatives, required nullable date components, default alternative binding and source evidence references. Temporal annotations are rejected outside Actions. |
| TC-10.4–10.5 / CR-16 | Rubric fixes one-to-one matching, TP/FP/FN, precision/recall/F1, micro/macro aggregation, optional non-null and correct-null denominators, missing-artifact handling, end-to-end status, zero-denominator behavior and separate primary/fresh scopes. Scoring itself is deferred. |
| TC-10.6 | Required-fact/topic coverage definitions, deduplication rule, independent 1–5 faithfulness anchors and ≥95% / ≥4.5 targets. |
| TC-10.7 / CR-21 | Defines review completeness, grounding, absence, safety, relationship and adjudication procedure. The approved review-unit universe is a 05.4A scorer/validator responsibility; unenumerated nested CR-14 review payloads remain explicitly unresolved. |
| TC-10.8 | Frozen historical targets retain their approved values. Frozen LLM-05 validation compares historical case split, transcript bytes and historical-original request bytes to the existing 16-case source dataset. Historical loader/scorer behavior and assets were not rewritten. |
| TC-10.12 / CR-19 | Typed holdout ledger binds each fresh case to the frozen manifest digest, ACL snapshot, access ledger, inference ledger, reviewer and exposure state. Unknown or exposed cases cannot qualify. |
| TC-10.13 | Four typed verifier probes, claim-status and relationship-label quotas, separate Combined comparison and subset request scopes; no probe or comparison metrics are pooled into primary acceptance. |
| TC-10.14 / D15 | Exact D15 quality/safety and historical/probe thresholds are typed literals. Fresh six are gated separately. No activation or live acceptance claim is made. |

## Schema and validation decisions

- The user-approved separate-module design is retained: `load_versioned_dataset()` dispatches by manifest schema identity; historical `load_dataset()` remains unchanged for historical callers.
- Strict models reject coercion, undeclared keys, missing nullable fields, invalid enum/value types, duplicate identities and duplicate JSON object keys. Gold uses four active module objects and retains both deferred public slots as explicit nulls.
- Aggregate `CoverageCheck.scope` is typed by measure and required nullable split/module dimensions. Field scope identifies exactly one variant, supported module, gold artifact and existing gold field key. Field-level coverage must observe its single field and set a positive minimum.
- Combined comparison variants are constrained to the four requested modules and an expected HTTP 200 / null error outcome. Each of the six development cases has exactly one Grouped primary and one Combined record. Their normalized requests must match on meeting, transcript, output language and module mask (request IDs may differ); semantic gold compares every gold payload field except variant identity and annotation provenance.
- `not_applicable` is accepted only when the exact variant/module/gold/field has rubric permission and a passing matching field-coverage review with rationale. Existing gold field keys are preserved.
- `manifest_payload_sha256` is `canonical_sha256` over the strictly validated manifest JSON payload with the complete `freeze_record` key excluded. Referenced asset digests remain SHA-256 over exact bytes.
- Temporal raw-expression value/null slots contribute to field denominators. Coverage counts are independently derived from typed records, not trusted from reviewer-entered `observed_count`.
- The approved historical source split is 10 development / 6 holdout. The historical loader returned its pre-existing `DatasetLoadResult` through version dispatch in targeted tests.

## Rubric and coverage plan

The versioned rubric freezes one-to-one matching and all metric formulas. TP is a qualifying one-to-one match; FP is an unmatched published prediction; FN is an undelivered or unmatched qualifying gold artifact. Per-module precision/recall/F1 use standard TP/FP/FN denominators; micro pools list-module counts and macro averages all three list-module F1 values. Summary fact coverage counts each distinct required fact at most once across overview/topics; topic coverage remains separately reported. Faithfulness is the mean of reviewed delivered summaries. Missing artifacts fail every applicable slot, including expected-null slots.

Success-only metrics are diagnostic. End-to-end includes the complete planned expected-success universe. Failed expected-200 requests contribute undelivered gold; not-attempted is incomplete rather than an observed model failure; pending review cannot pass; zero denominators are null and mandatory gates cannot pass. N/A does not pass by default.

| Scope | Planned count |
|---|---:|
| Historical original Grouped variants | 16 |
| Historical primary all-four Grouped variants | 16 |
| New-development primary all-four Grouped variants | 6 |
| Fresh-holdout primary all-four Grouped variants | 6 |
| Paired development Combined comparisons | 6 |
| Subset checks | 2 |
| Standalone verifier probes | 4 |
| Total unique meetings / full requests / planned generations | 28 / 52 / 152 |

The rubric names six development scenarios and all approved coverage dimensions. Frozen validation checks exact case split counts, per-scope variant counts, four probes, 52 full requests and 152 planned application generations independently from minimum coverage quotas. The generation total is derived from request masks/strategy plus one generation per standalone probe. It also requires a primary all-four Grouped request for every case, exact historical-original pairing, six one-to-one equivalent Grouped/Combined development pairs, and one Summary-only plus one Group-A-only subset check. Each fresh list module needs at least eight qualifying artifacts and two genuinely empty requested-module cases. Primary and fresh scopes each require non-null and null field slots, mandatory Action temporal targets and all five approved mandatory temporal states. Probe plans require at least eight claims per verdict status, at least one positive and one negative relationship label, and retain the approved four probes in order.

Approved primary/fresh thresholds are: clean completion 28/28 and fresh 6/6; each list-module F1 and recall ≥90%; macro F1 ≥90%; Summary required-fact coverage ≥95%; faithfulness ≥4.5/5; applicable non-null and correct-null accuracy ≥90% independently; genuine absence and mandatory temporal correctness 100%. Contract, source/identity and review completeness are 100%. Unsupported claims, fabricated temporal resolutions, incorrect mandatory lifecycle, false absence, unsafe condition removal, published semantic duplicates, false merges, unresolved contradictions, pending semantic adjudications and provenance mismatches must each be zero. Historical and verifier-probe thresholds remain encoded exactly in the rubric.

## Annotation, review, provenance and freeze

Gold annotation uses the immutable transcript/request and stable gold identities, source segment alternatives, qualified artifact labels, Summary facts/topics, optional field expectations, forbidden artifacts, relationships and coherent Action temporal alternatives. Annotators do not see model predictions. An independent reviewer checks evidence, completeness, module masks, scope/conditions, lifecycle, absence, relationship and temporal labels before prediction review. Review disagreements are adjudicated with identified affected units, original review digests, a selected outcome and rationale; original records are retained.

Hash exact bytes for dataset assets, bind transcript/request/gold/rubric references, complete coverage review and freeze expected outcomes before inference. Freeze `runtime_sha256` and `plan_sha256` with the manifest payload digest. Response review binds the exact saved response, trace, gold and rubric digests; expected review units are derived from the saved response plus applicable lifecycle and absence assertions. Do not treat model verdicts as review evidence or gold labels.

## CR-19 freshness and access control

The user approved a restricted holdout custodian, ACL snapshot and append-only access/inference ledgers. Development/tuning identities must not have read access. An independent reviewer records the frozen dataset revision and evidence digests per fresh case and confirms no development exposure. Record `unseen` only when all evidence agrees; record `exposed` for established exposure and `unknown` for missing or contradictory evidence. Only `unseen` qualifies. After final inference, record the first inference timestamp and ledger digest; any later development exposure invalidates fresh status.

`unseen` additionally requires an explicit strict-boolean reviewer confirmation of no development exposure. Before determining eligibility, `validate_holdout_freshness()` recomputes `canonical_sha256` over the typed manifest payload excluding the complete `freeze_record`; a stale or edited manifest makes all cases ineligible. It also checks exact fresh-case coverage, ledger digest binding, timestamp coherence, evidence consistency and the final-run inference observation. It clears eligibility on any validation error. This code validates evidence supplied by the custodian; it does not provision restricted storage, ACLs or append-only ledger infrastructure. No real holdout dataset or freshness evidence is present, so no case is asserted unseen.

## Review remediation

This report includes remediation for the findings against commit `46e3f68`:

- Exact approved frozen case, split, variant, request, probe and planned-generation counts are enforced as equality checks. Artifact, empty-module, field, temporal and probe-label coverage remain minimum quotas and cannot substitute for workload equality.
- Grouped/Combined pairing is one-to-one by development case. The normalized evaluation inputs and semantic gold must match; the two variant IDs and annotation provenance may differ.
- Holdout eligibility now recomputes the canonical frozen payload digest and rejects any stale manifest before evaluating ledger records.

## Probe inventory remediation

The verifier-probe validator now follows TC-03.3–03.5 and TC-10.13 for populated Decision and Issue candidates: claim IDs use `decisions[i]` and `issues[i]`, and every item includes mandatory `active_state` or `unresolved_state` claims. Existing optional claim creation remains limited to non-null candidate fields; Summary and Action inventory behavior is preserved.

For Decision and Issue modules, absence claims and module targets (`decisions` / `issues`) are created only when the request includes that module and its candidate-snapshot array is empty. The validator does not derive absence from a post-publication or filtered result. Per TC-10.13, curation must supply the original Candidate-v3 snapshot; this validator cannot reconstruct pre-snapshot arrays if an author filters them before writing the snapshot. Independent fixtures exercise populated modules, both requested-empty arrays, unrequested null slots, the invalid empty-unrequested mask, canonical target IDs, and rejection of old aliases or missing lifecycle claims.

## Validation results

- `uv run --locked --extra test pytest -q tests/evaluation/test_llm05_loader.py tests/evaluation` — **50 passed** after probe inventory remediation.
- `uv run --locked --extra test python -m evaluation.runner validate-dataset` — **valid: 16 cases (10 development, 6 holdout)**.
- `uv run --locked --extra test pytest -q` — **2,704 passed in 287.34s** on the preceding G-A/G-B acceptance revision; the full suite was not rerun for this narrow remediation.
- `git diff --check` — passed with no whitespace errors.
- Conflict-marker scan over changed evaluation, test and documentation paths — no markers found.
- Historical `llm-03.7-evaluation` assets show no changed files. No historical scoring, overlay or fingerprint code was modified beyond explicit dataset dispatch in the historical loader module.

## Remaining limitations and G-B handoff

- The repository contains no 28-meeting LLM-05 pilot dataset, so actual quotas, gold independence, coverage approval and manifest freeze have not been demonstrated on the full plan.
- CR-14 still has unresolved exact types/constraints for some review and adjudication nested payloads (`resolutions`, relationship assessment, temporal component values, safety affected identities and other §11.4 records). These records must be concretely resolved before 05.4A accepts them; this work does not invent their shapes.
- CR-11 runtime/source digest inventory and CR-12 per-invocation authorization, spending guard and replay handling remain 05.4 implementation work. Endpoint capability, actual provider limits, upstream timeout compatibility and live provenance are unverified.
- CR-19 now has an approved evidence model and procedure, but actual custodian, ACL, ledger storage and independent case evidence remain external prerequisites. Missing evidence means freshness is unknown.
- The scorer and runner still need to implement the frozen formulas, review-universe derivation, saved-response processing, report outputs and full D15/G01–G11 acceptance. No live evaluation or production activation was performed.
- Other documented §11.4 boundaries outside this task, including CR-22 absence-context wire precision, CR-02 Combined Action negation and CR-21 Combined safety adjudication details, remain for their affected implementation stages.

**05.4A handoff:** assemble the independent dataset under the custody protocol; validate every frozen quota and expected outcome; complete the resolved typed review/adjudication schema; bind actual runtime and execution plan; implement offline scorer/runner and response-bound provenance; then perform separately authorized evaluation phases. Preserve historical assets, loader/scorer behavior, overlays, thresholds and fingerprints throughout.
