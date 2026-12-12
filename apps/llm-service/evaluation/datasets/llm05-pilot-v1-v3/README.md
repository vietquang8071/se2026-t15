# LLM-05 supplemental dataset — package version 3

**Status: supplemental development drafts; not the approved D15 final pilot.** This package completes the requested 20 synthetic meeting cases: 10 Easy, 5 Medium, 5 Hard. The package version does not modify the existing `llm05-dataset-manifest-v1`, `llm05-gold-v1`, `llm05-rubric-v1`, or public request contract 1.0.

## Changes in v3

- Added HARD-01–05, each 20–30 minutes and 3,000–5,000 whitespace-separated tokens (the same word-count convention used in v1/v2; Vietnamese lexical segmentation is not performed).
- All 45 case assets from v2 are preserved byte-for-byte; no edits to the prior transcripts, requests, gold or corresponding manifest records. V2 remains unchanged.
- HARD-04 and HARD-05 have 12 and 14 intentional cross-speaker overlap events respectively. An event is a pair of distinct-speaker segments with a positive timestamp intersection. The interruption segment is shorter than the interrupted turn. All segment starts remain ordered, and every actual intersection is checked against the diagnostic sidecar `overlap-events.json`. The sidecar is not a production request or gold field.
- Recomputed descriptive coverage, asset digests and local validation results for all 20 cases.

## Hard cases

| Case | Minutes | Mapped participants | Whitespace words | Segments | Overlap events | Scenario |
|---|---:|---:|---:|---:|---:|---|
| HARD-01 | 24 | 5 | 3416 | 45 | 0 | Asynchronous CSV export, conditional commitment, unmapped owner, lifecycle correction, data access |
| HARD-02 | 26 | 6 | 3242 | 40 | 0 | Sensor deployment, year rollover, ambiguous date alternatives, offset range, device lifecycle |
| HARD-03 | 22 | 5 | 3245 | 40 | 0 | Returns workflow, leap day, scope and lifecycle, multiple tasks with same deadline |
| HARD-04 | 28 | 6 | 3110 | 48 | 12 | Appointment rehearsal, competing bookings, privacy and 12 overlapping interruptions |
| HARD-05 | 30 | 6 | 3224 | 51 | 14 | Library event, bilingual content, prompt injection and 14 overlapping interruptions |

HARD-01 contains five mapped participants and one unlabeled speech turn (`speaker_id: null`, `unknown` in the audio transcript); the unlabeled turn is not counted as a sixth verified participant. HARD-05 contains actual Vietnamese and English dialogue. As in v2, audio metadata remains `vi` to satisfy the existing audio validator, and mixed-language content is marked with the `language_mixed` coverage tag. All transcript text, times, participants and events are fictional and written for this evaluation. No real recordings, ASR, or acoustic mixtures were used; overlapping timestamps test downstream text/context handling only, not speech recognition or diarization quality.

## Files and installation

Each `cases/<case-id>/` contains `audio-transcript-v2.json`, `llm-request.json` (the input to LLM Service), and `gold.draft.json` (evaluation only). `dataset-manifest.draft.json` references all 60 case assets and their SHA-256. `coverage.csv` and `coverage-summary.json` are descriptive inventories, not approved coverage review. `validation-report.txt` lists local checks performed. `overlap-events.json` describes the simulated overlap pairs for inspection, never to be sent to the provider. `validate_drafts.py` is copied unchanged from v2 and uses the repository's actual schema and validators.

Extract the archive into `apps/llm-service/evaluation/datasets/`, keeping the `llm05-pilot-v1-v3/` directory. Use v3 instead of combining v1/v2/v3 in one run (duplicate case IDs). From `apps/llm-service`:

```bash
uv run --locked --extra test python evaluation/datasets/llm05-pilot-v1-v3/validate_drafts.py
```

This repository-based validation command has not been run in the generation environment. The script is an offline draft validator, not a final PilotManifest validator. Requests can be used for separately authorized development testing; do not send gold, coverage, overlap sidecar or manifest to the model. Twenty all-four Grouped requests would plan 60 generation invocations if all stages complete, not a spending authorization or claim of actual calls.

## Review and limits

The strict official `PilotManifest` requires four verifier probes and genuine approval metadata; the official D15 pilot has its own 16+6+6 meeting composition and 52-request/4-probe plan. This supplemental dataset deliberately uses `dataset-manifest.draft.json` and `gold.draft.json` with null reviewer/approval fields. No probes or fresh holdout are included. Do not rename draft assets or fabricate approval fields to bypass validation. Independently review all gold, scope and material conditions, optional fields, evidence, calendar alternatives and negative labels before approval. Recompute hashes if any labels change. These cases are not evidence of complete temporal canonical coverage, live quality, final acceptance or production readiness. In particular, the conditional commitment in HARD-01 is intentionally retained with its condition; reviewers should confirm the date expectation against the approved temporal contract before promotion.

## Methodological references (not imported content)

The meeting scenarios and annotations are original synthetic text. The following public resources were consulted for ideas about role-based meetings, multi-topic conversations and time-aligned speaker turns. No source transcript, audio, names or benchmark labels were copied or adapted verbatim.

- AMI Meeting Corpus: https://groups.inf.ed.ac.uk/ami/corpus/ — role-based meetings and meeting annotations.
- QMSum: https://aclanthology.org/2021.naacl-main.472/ — multi-topic meeting summarization and grounding in relevant spans.
- QMSum repository: https://github.com/Yale-LILY/QMSum

Schema source: repository `vietquang8071/se2026-t15`, `develop`, as inspected for the previous dataset versions: `apps/llm-service/evaluation/llm05_schemas.py`, `llm05_loader.py`, `llm05_validation.py`, `validation.py`, `rubrics/llm05-rubric-v1.json`, `app/schemas/request.py`, and `docs/llm/spec/temporal-resolution-v1.md`. No repository modification or live provider call was performed.
