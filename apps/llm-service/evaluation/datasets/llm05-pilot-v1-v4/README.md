# LLM-05 supplemental dataset — package version 4

**Status: supplemental development drafts, NOT official D15 pilot.** 20 unique synthetic meetings (10 Easy / 5 Medium / 5 Hard), 21 request variants (20 Vietnamese output + 1 English output for MEDIUM-03). V4 supersedes V3; do not combine them in a run. 63 planned Grouped generation invocations if all variants complete; no authorization or actual inference implied.

## V4 changes

- Rephrased evaluator-directed dialogue and answer-count recaps; retained meaningful business confirmations and adversarial input examples. Some didactic wording remains; naturalness is not independently certified.
- Corrected material scope and supporting evidence, including CSV retention origin and rehearsal-only appointment decisions/actions. Split compound summary facts into independent propositions where justified.
- Added a dense HARD-03 follow-up discussion with six commitments, two decisions and two issues; 13/5/5 final list artifacts. New unknown-speaker turns and null expectations are intentionally annotated without inventing identities. Added invalid date, explicit range, contextual date, end-of-month and end-of-next-month cases; added coherent raw alternatives and negative deadline labels.
- Varied segment durations and preserved 12 HARD-04 and 14 HARD-05 cross-speaker overlap pairs; some interruptions now correct a condition or deadline. All timings are synthetic, not ASR/acoustic ground truth.
- Added MEDIUM-03 English-output variant with translated semantic gold; raw expressions, evidence IDs, speaker names and date values remain unchanged. English-only input not introduced because the current AudioTranscriptV2 validator requires `vi`.
- Existing 20 case IDs and original segment IDs preserved; HARD-03 adds SEG-0041–0054 before its closing turn. Timestamps, transcripts, annotations, references and hashes revised. Descriptive coverage counts unique cases only, not the extra English variant.
- Positive candidate-level relationship labels are deferred to curated verifier probes; no duplicate final gold is fabricated. Negative relationship labels retained. Official 28-meeting D15 pilot, four curated probes, holdout custody and review approvals are separate outstanding scope.

## Files and usage

Each `cases/<case-id>/` contains `audio-transcript-v2.json`, `llm-request.json` and `gold.draft.json`. MEDIUM-03 also includes `llm-request-en.json` and `gold-en.draft.json`. Only extraction requests are service inputs; no gold, revision notes, manifest, coverage or overlap metadata may enter prompts. `dataset-manifest.draft.json` references assets and exact SHA-256 digests. `coverage.csv` and `coverage-summary.json` are descriptive, not official coverage review. `revision-notes.json` records transcript rewrites and remaining gaps. Keep raw draft review metadata null until real approval.

Extract into `apps/llm-service/evaluation/datasets/` and run from `apps/llm-service`:

```bash
uv run --locked --extra test python evaluation/datasets/llm05-pilot-v1-v4/validate_drafts.py
```

This is the preserved V3 repository-based draft validator, which processes all variants. It was not run in the V4 creation environment; see validation-report.txt for independent checks performed. Do not rename draft files or bypass strict PilotManifest validation. Do not merge or activate production on the basis of this package. No live model call was performed.

Schema references: repository `vietquang8071/se2026-t15`, `develop`, LLM-05 Technical Contracts TC-07/TC-10; existing `llm05_schemas.py`, `llm05_loader.py`, `llm05_validation.py`, `validation.py`, and approved rubric. The V3 transcript themes are original synthetic text; AMI and QMSum were methodological references only. Independent human semantic review remains required before using this draft for formal quality acceptance.
