# APP-07 transcript handoff

> This handoff records the pre-LLM-06 integration baseline. See the [current runtime and integration status](../llm/report/llm-06/llm-06-implementation-roadmap.md#tích-hợp-và-production).

Application imports Audio Transcript v2 on successful transcription, reuses
PR #54's immutable revisions, and establishes the input for APP-08.
Baseline `d8593fb4435dc9f9ae31f394f537a56be976f968` (PR #59).
Review follow-up starts from `65d104cb2f978927c8067117361f977d19fa987a`.
[Processing](../../apps/api/src/audio/processing.service.ts),
[handoff service](../../apps/api/src/extraction/extraction-handoff.service.ts),
[LLM Contract v1](../llm/llm-service-contract.md).

## Processing states

| Event | App processing response |
| --- | --- |
| Audio queued, running or failed | Existing `transcription` stage, scaled progress through 59 and existing Audio retry rules |
| Audio completed with valid speech | `running / extraction / 60`, `error: null`. The request is ready for APP-08. |
| Audio completed with no speech | `failed / transcription / 59` with `error.code: NO_SPEECH` and `retryable: false`. The empty revision remains readable. |
| Transcript not ready or temporarily unavailable | The failing request receives the original HTTP `409 TRANSCRIPT_NOT_READY` or `503 SERVICE_UNAVAILABLE`. During the cooldown, polling returns HTTP `503 SERVICE_UNAVAILABLE` with remaining `Retry-After` and skips the Audio GET. |
| Three recorded temporary handoff failures | The third failing request keeps its upstream-derived HTTP error. Subsequent status polls return HTTP 200 with `failed / transcription / 59`, `TRANSCRIPT_RECOVERY_EXHAUSTED`, and `retryable: false`. |
| Attachment expired or removed | HTTP `410 AUDIO_EXPIRED` or `404 AUDIO_NOT_FOUND` |
| Malformed or incompatible Audio transcript | The failure that commits returns HTTP `502 INVALID_AUDIO_TRANSCRIPT`. Later polls return HTTP 200 with `failed / transcription / 59`, `INVALID_AUDIO_TRANSCRIPT`, and `retryable: false`. No revision pin is made. |
| Unexpected database failure or invalid meeting context/configuration | Existing internal error semantics. The error does not spend the temporary recovery budget or mark the Audio transcript invalid. |

APP-10 should stop processing polls on the terminal job view, show the
specific failure (or empty transcript for `NO_SPEECH`), and omit the ASR
retry action. A client can read status once after an initial 502 to retrieve
the terminal job view. APP-08 owns advancing beyond `running/extraction/60`
and only publishes 100% after persisting valid minutes.

## Recovery and concurrency

Previously, each poll made another transcript GET whenever the completed Audio
job had no revision pin. The App now records temporary failures and the next
eligible poll time in `ProcessingJob.handoffFailures` and `handoffRetryAt`.
The cooldown is the greater of one second and Audio's supported numeric
`Retry-After`. Recovery is driven by a later App request. It neither starts
a background task nor dispatches ASR. The two additive columns separate
handoff recovery from the existing ASR attempt count and optimistic version.
Existing rows start with zero failures and no cooldown.

While an eligible poll window is open, concurrent transcript GETs can still
overlap. Version checks count at most one temporary failure per observed
version. Success and terminal failure both require a still-running, unpinned
job when updating it. A stale result returns the committed job view if it
loses the update. A late successful fetch can populate the existing lazy
transcript cache after a terminal failure, but cannot establish a pin or
make an extraction request available. The meeting row lock continues to
serialize successful pinning against edits. Database transactions open only
after the upstream read.

## Durable identity and consumption

`ProcessingJob.transcriptRevisionId` is a nullable foreign key. Existing
jobs upgrade with a null pin and establish it on the next processing call
after Audio completion. The foreign key checks existence. Pin selection is
scoped to meeting and source audio, and request retrieval rechecks both. A
composite same-meeting database constraint remains future hardening. An indexed
reference prevents directly deleting a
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

## Contract constraints

| Boundary | Contract and App comparison |
| --- | --- |
| Meeting and request identity | LLM opaque IDs require nonblank text and at most 128 code points. App generates CUIDs but DB text columns are not length-limited. The mapper validates meeting, job, revision, segment, and speaker IDs. Participant IDs are generated uniquely by position, so duplicate names remain legal. |
| Meeting context | The LLM requires a trimmed title of at most 200 code points, participant names of at most 200, a valid ISO civil date and an IANA timezone. Meeting creation limits names to 100 and already checks title and date. Mapper guards the values read from storage against the actual LLM limits, uses the UTC date component and supplies a fixed valid IANA timezone. |
| Transcript | Audio v2 validates finite source bounds, ordering, speaker membership and nonblank text. App edits preserve source timing and impose a 4,000-code-point limit on edited text. LLM itself has no segment-text length limit. Mapper checks finite positive duration, finite bounded timestamps, nondecreasing starts, unique segment IDs, contract language syntax, and valid speaker references. Overlaps and long source text pass unchanged. |
| Configuration | Public LLM v1 accepts six enum values. App intentionally allows its four MVP modules in the mapper, with nonempty unique masks and `vi` or `en`. The production handoff remains pinned to the TEMPORAL defaults. Fixtures exercise both the four-module shape and maximum valid Unicode field lengths. |

Transcript contract failures use `InvalidExtractionTranscript`. Invalid
stored meeting or request identity and invalid configuration use
`InvalidExtractionContext` and `InvalidExtractionConfiguration`,
respectively. The service maps only the transcript error to HTTP 502.
The contract check validates generated payloads with Pydantic, including
its model validators.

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
| `pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts` | 0 | Eight migrations on a fresh DB. On a separate DB, deployed the seven APP-07 migrations, seeded an existing pin and an unpinned completed job, then deployed the additive upgrade. `docker exec -i app07-review-pg psql -v ON_ERROR_STOP=1 -U review -d app07_upgrade_test` assertions confirmed preserved states and pin, zero initial failures, null cooldowns and rejection of an out-of-range counter. |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 39 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `pnpm --filter @meeting-minutes/web test` | 0 | 11 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 6 Chromium tests passed |
| `uv run --locked --extra test pytest -q tests/contract` | 0 | 112 LLM contract tests passed |
| `node ../api/test/emit-extraction-requests.mjs \| uv run --locked --extra test python -m tests.contract.validate_app_handoff` | 0 | Three generated requests accepted by Pydantic. Both LLM commands run from `apps/llm-service`. |
| `git diff --check` | 0 | No whitespace errors |

The review regression reproduced the stale running state and both race-order
failures before the fix. Barrier-based tests now cover both commit orders and
expiration during retrieval. The test advances the persisted cooldown directly
instead of sleeping. Hosted CI and staging acceptance remain open.
