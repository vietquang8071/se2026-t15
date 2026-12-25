# LLM-05.1G Evaluation Foundation and Rubric Design

## Intent

Add versioned `llm05-pilot-v1` manifest, gold validation, rubric, coverage plan,
and holdout freshness validation so later four-module evaluation can use
independently authored Summary, Action, Decision, and Open Issue annotations.
Keep the existing `llm-03.7-evaluation` loader, overlays, scoring, and
fingerprints compatible.

## Goals and boundaries

- Strict typed manifest, gold, temporal alternatives, annotation, variant, probe,
  coverage, and freeze records with duplicate-key rejection.
- Validate module masks, six gold module slots, evidence IDs, cross-record IDs,
  references, and SHA-256 integrity.
- Add only small independent synthetic fixtures and positive/negative tests.
- Do not add the 28-meeting dataset, scoring engine, runner, provider calls, or
  production changes.

## Approaches

1. Extend historical `loader.py` and `validation.py` in place. This minimizes
   files but puts two incompatible dataset contracts in the same validation path.
2. Add isolated LLM-05 schema/validation modules and a small explicit version
   dispatcher in `loader.py`. Reuse the existing `ExtractionRequest`,
   `ValidationIssue`, and canonical hashing helper while leaving historical
   loading behavior unchanged. **Selected by the user.**
3. Add a standalone LLM-05-only loader without version dispatch. This would not
   meet the requirement for explicit version dispatch.

## Design decisions

- Use strict Pydantic models following `ContractModel` (`extra="forbid"`, strict
  values, required nullable fields).
- Dispatch using the versioned manifest identity; keep the historical
  `load_dataset` path and its expected counts intact.
- Hash referenced assets from their exact bytes. Compute a manifest freeze
  digest over the validated manifest JSON payload without the entire
  `freeze_record` key, using the existing `canonical_sha256` helper.
- Gold retains all six module keys. Requested Summary is an object, requested
  list modules are arrays (including `[]` for genuine absence), unrequested and
  deferred modules are null. Temporal records are allowed only for Actions.
- Fixture labels are handwritten independently of production resolvers,
  verifiers, and predictions.

## Resolved contract details

- Model `CoverageCheck.scope` as a strict discriminated union: aggregate scope
  (required nullable split and module dimensions) or exact field scope
  (`variant_id`, supported `module`, `gold_id`, and `field`). A
  `not_applicable` expectation must match explicit permission in the versioned
  rubric and a passing coverage check with the same field identity and a
  nonblank rationale. Keep gold field expectation keys exactly `kind`,
  `accepted_values`, and `evidence_alternatives`.
- Compute `manifest_payload_sha256` with the existing `canonical_sha256` helper
  over the validated manifest JSON payload, excluding the entire
  `freeze_record` key. Asset digests remain exact-byte SHA-256 values.

The G-A schema stage did not define review/adjudication payloads beyond the
approved `AnnotationRecord`; unenumerated CR-14 review identities and
adjudication payload details remain a 05.4A acceptance boundary. G-B adds a
typed CR-19 freshness ledger and validator, but this does not provision the
custodian, restricted storage, ACL, or append-only external ledgers. A valid
loader result alone does not assert unseen status or final acceptance.

## G-B rubric, coverage and freshness decisions

- Store the versioned `llm05-rubric-v1` at
  `apps/llm-service/evaluation/rubrics/llm05-rubric-v1.json`. Model formulas,
  threshold tables, coverage plan, faithfulness anchors, and N/A permissions
  with strict typed records and literal approved values. No scoring engine is
  added.
- Freeze the approved workload: 28 unique meetings, 52 full requests, four
  standalone probes, and 152 planned application generations. Distinguish 16
  historical original requests, 16 historical primary all-four variants, six
  new-development primary variants, six fresh-holdout primary variants, six
  paired development Combined variants, and two subset checks.
- Derive aggregate coverage counts from loaded gold/manifest records. Enforce
  per-list-module fresh quotas of eight qualifying artifacts and two genuine
  empty requested-module instances, nonzero field/temporal denominators, probe
  status and relation-label quotas, all approved coverage dimensions, and the
  six named development scenario tag sets before freeze.
- Freeze Combined comparison variants as four-module expected-success requests;
  keep them separate from primary and historical scopes.
- Keep success-only diagnostics separate from end-to-end acceptance. Failed
  expected-success cases contribute undelivered gold; not-attempted and pending
  review cannot pass; zero denominators are null; N/A requires exact rubric
  permission and a passing exact field coverage check.
- Implement the approved CR-19 mechanism: a restricted holdout custodian,
  recorded ACL snapshot digest, append-only access and inference ledger
  digests, and independent reviewer confirmation that development has not seen
  the case. `unseen` requires complete evidence and an explicit strict-boolean
  no-exposure confirmation; `exposed` records known access, and
  missing/contradictory evidence is `unknown`. Unknown and exposed cases never
  qualify as fresh. No holdout content is added to the repository.
- Keep D15 numerical thresholds unchanged. Historical, primary, fresh,
  Combined, subset and probe scopes remain distinct. The full 28-case dataset,
  review payload parser, scoring engine, runner, and live evaluation are
  deferred.

## Implementation files

- `apps/llm-service/evaluation/llm05_schemas.py`: strict new record models.
- `apps/llm-service/evaluation/llm05_validation.py`: cross-record, mask,
  evidence, temporal, safe-path, and digest validation.
- `apps/llm-service/evaluation/llm05_loader.py`: version-specific reads and
  typed load result.
- `apps/llm-service/evaluation/loader.py`: explicit dispatch while preserving
  historical entrypoint behavior.
- `apps/llm-service/tests/evaluation/`: independent minimal fixtures and
  focused positive/negative coverage.

## Acceptance

The new fixture passes strict loading. Mutations for duplicate JSON keys,
unknown fields, wrong types, missing nullable keys, duplicate identities,
unknown references, invalid evidence, module-mask violations, temporal
incoherence, unsafe paths, and digest mismatches fail with structured issues.
The original 16-case dataset still loads and its overlays and historical
expectations are unchanged.
