# APP-07 transcript handoff

Application imports Audio Transcript v2 on successful transcription, reuses
PR #54's immutable revisions, and establishes the input for APP-08.
Baseline `d8593fb4435dc9f9ae31f394f537a56be976f968` (PR #59).
[Processing](../apps/api/src/audio/processing.service.ts),
[handoff service](../apps/api/src/extraction/extraction-handoff.service.ts),
[LLM Contract v1](llm/llm-service-contract.md).

## Processing states

| Event | App processing response |
| --- | --- |
| Audio queued, running or failed | Existing `transcription` stage, scaled progress through 59 and existing Audio retry rules |
| Audio completed with valid speech | `running / extraction / 60`, `error: null`. The request is ready for APP-08. |
| Audio completed with no speech | `failed / transcription / 59` with `error.code: NO_SPEECH` and `retryable: false`. The empty revision remains readable. |
| Transcript temporarily unavailable | HTTP `409 TRANSCRIPT_NOT_READY` or `503 SERVICE_UNAVAILABLE`. Poll again to recover the handoff without starting Audio again. |
| Attachment expired or removed | HTTP `410 AUDIO_EXPIRED` or `404 AUDIO_NOT_FOUND` |
| Malformed or incompatible Audio transcript | HTTP `502 INVALID_AUDIO_TRANSCRIPT`. No extraction request is available. Surface the error for investigation. |

APP-10 should stop polling on terminal `NO_SPEECH`, show the empty transcript
state and omit the retry action. APP-08 owns advancing beyond `running/extraction/60`
and only publishes 100% after persisting valid minutes.

## Durable identity and consumption

`ProcessingJob.transcriptRevisionId` is a nullable foreign key. Existing
jobs upgrade with a null pin and establish it on the next processing call
after Audio completion. An indexed reference prevents directly deleting a
pinned revision. Deleting the whole meeting still cascades. APP-13 must
coordinate retention cleanup with the reference.

The existing unique base-revision insert handles concurrent imports. Audio
HTTP finishes before the transaction that pins the latest available revision.
Pinning and transcript edits take the same Meeting row lock. A later edit
creates a new snapshot while the initial logical extraction retains its
original pin. `ProcessingJob.id` is the stable `request_id` for that initial
handoff. The request ID correlates retries and does not deduplicate LLM calls.

APP-08 can inject `ExtractionHandoffService` and call
`getPreparedRequest(ownerId, meetingId)`. It enforces ownership and active
attachment, returns a freshly mapped request from the pinned revision,
returns `null` for no speech, and throws `409 EXTRACTION_HANDOFF_NOT_READY`
if no pin is available. It performs no HTTP calls. APP-08 owns dispatch,
logical-job deduplication, retry execution, response validation and persistence.
Future re-extractions require their own logical identity and revision selection.
Meeting metadata is currently immutable through the pilot API. Any future
metadata edits or profile switching must preserve the request inputs of
already dispatched work.

## Representative request

```json
{
  "contract_version": "1.0",
  "request_id": "fixture-job",
  "meeting": {
    "id": "fixture-meeting",
    "title": "Họp triển khai",
    "anchor_date": "2026-12-09",
    "timezone": "Asia/Ho_Chi_Minh",
    "duration_seconds": 3.5,
    "participants": [
      { "id": "participant-1", "display_name": "Minh", "speaker_ids": [] }
    ]
  },
  "transcript": {
    "revision_id": "fixture-revision",
    "language": "vi",
    "segments": [
      { "id": "SEG-0001", "start": 0.25, "end": 2.5, "speaker_id": "speaker_1", "text": "Minh sẽ gửi bản nháp." },
      { "id": "SEG-0002", "start": 2.0, "end": 3.5, "speaker_id": null, "text": "Đồng ý." }
    ]
  },
  "extraction": {
    "output_language": "vi",
    "requested_modules": ["meeting_summary", "action_items"]
  }
}
```

The mapper preserves source timestamps, overlaps, text and IDs. MP4 offset is
already reflected in source timestamps. The stored civil date supplies the
anchor. Participant IDs are deterministic within the meeting's stored order,
and unconfirmed speaker links are empty. Audio `unknown` maps to `null`.
TEMPORAL is the runtime module mask. The offline contract check also validates
a four-module fixture without activating FOUR_MODULE.

## Revision edit conflicts

Send the displayed revision's `revision_id` as `base_revision_id` in every
revision POST. Missing, empty or malformed IDs return `400 VALIDATION_ERROR`
with field `base_revision_id`. A base outside the meeting or an unknown base
returns `404 TRANSCRIPT_NOT_FOUND` for authorized callers. A stale base in the
meeting returns `409 REVISION_CONFLICT`. APP-10 should retain unsaved edits,
reload the latest revision, show the conflict and let the user reconcile their
changes before submitting with the new base. Automatic replay can overwrite
another user's edit.

## Validation

Tests use synthetic fixtures, fake Audio and disposable PostgreSQL. The
existing App HTTP command discovers the mapper and revision tests.
The App–Audio test checks the database pin before any transcript read.
The existing CI LLM job validates the emitted requests with the authoritative
Pydantic model, including model validators.

| Command | Exit | Evidence |
| --- | ---: | --- |
| `pnpm build`, `pnpm lint`, `pnpm typecheck` | 0 each | Workspace checks |
| `pnpm --filter @meeting-minutes/database exec prisma validate --config prisma.config.ts` | 0 | App schema valid |
| `pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts` | 0 | Seven migrations on a fresh DB. On a separate DB, deployed six baseline migrations, seeded a completed job and revision, then deployed APP-07. SQL assertions confirmed both rows survived, the pin initialized to null, a referenced revision could not be deleted directly and meeting deletion cascaded. |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 28 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `pnpm --filter @meeting-minutes/web test` | 0 | 11 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 6 Chromium tests passed |
| `uv run --locked --extra test pytest -q tests/contract` | 0 | 112 LLM contract tests passed |
| `node ../api/test/emit-extraction-requests.mjs \| uv run --locked --extra test python -m tests.contract.validate_app_handoff` | 0 | Two generated requests accepted by Pydantic. Both LLM commands run from `apps/llm-service`. |
| `git diff --check` | 0 | No whitespace errors |

The pre-fix PostgreSQL checks reproduced the missing-base write and the
processing endpoint's failure to read a completed transcript. The first full
App suite run passed 27 and failed one existing parser fixture that omitted
the newly required field. The fixture now includes a valid base while testing
its original validation cases. Hosted CI and staging acceptance remain open.
