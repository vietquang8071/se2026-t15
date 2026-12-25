# App audio integration

## APP-05 upload

Configure the App API with `APP_AUDIO_ORIGIN` and set `APP_AUDIO_API_KEY` to
the internal Audio Service key. `APP_AUDIO_TIMEOUT_MS` defaults to 120000
and accepts integers from 1 to 600000. Keep the key in the App server
environment.

The App checks the session and meeting owner before parsing an upload.
It counts multipart bytes and stages the file in a private temporary
directory. Each App process admits at most two staging operations and
holds the slots until it removes the staged files. This caps staged file
data at 200 MB per process. Admission is local to each replica.
The Audio Service still inspects the container, codec and
duration. The App removes the staging directory before finishing the request.

The `MeetingAudio` row reserves the meeting before the App calls Audio.
Its primary key prevents a second concurrent upload. App persists a unique
upload UUID before dispatch and sends it in `X-Audio-Upload-Id`. Audio
creates the asset under that ID. App attaches the ID and expiration from a
matching 201. An owner-authorized attachment read can also attach the asset
from matching Audio metadata. The write is conditional on the same reservation
still being unresolved.

A confirmed pre-creation rejection releases the reservation. Busy Audio still
maps to App 503 with the existing `Retry-After` and `upload_rejected` behavior.
A transport failure, missing metadata, or malformed response provides no proof
of rejection. App retains the reservation. The attachment read sends no
upload or deletion request. See the [operator runbook](app-audio-reconciliation-followup.md#operator-recovery).

Apply the App migrations and use the isolated test database setup in
the [repository README](../../README.md#run-app-api-http-integration-tests).
The `test:http` command discovers the upload test in the existing CI job.

## APP-06 processing

The `ProcessingJob` table stores the App job ID, Audio job ID, attempt
count, and pending dispatch condition. Start creates one row per meeting.
Repeated starts return that row. Polling reconciles it with Audio, including
after a restart or a lost POST response. An atomic version check wins
each App retry transition and prevents older poll snapshots from
overwriting newer persisted state.

Deploy the Audio version that advertises `process_preconditions` before
enabling App processing. The App sends `X-Audio-Process-If: new` for the
initial job and the observed failed attempt number for a retry. Audio
checks that condition under the same asset lock used to enqueue work.
Existing Audio clients can omit the header and keep their original behavior.

Queued, running and failed Audio jobs map to the equivalent App status.
Audio progress is scaled to 0–59. Provider unavailability and local
processing timeout permit retry while Audio has fewer than three attempts.
Other worker failures are permanent in the App. Audio completion is
persisted with the upstream ID. When Audio completes, App imports or reuses
the transcript and pins the latest revision at the handoff. Speech moves
processing to `running/extraction` at 60. An empty transcript moves to
`failed/transcription` at 59 with non-retryable `NO_SPEECH`. APP-08 owns
dispatch and persists valid minutes before completion at 100.
See [APP-07 handoff](app-07-handoff.md) and [APP-08 worker](app-08-handoff.md).

After an upstream transport error, GET may observe and persist an attempt
that Audio already accepted. An authenticated POST to the start endpoint
with a valid Origin can dispatch a pending intent that Audio has yet to
accept. It can resume an existing retry authorization. A new retry
authorization still requires the retry endpoint. Clients must repeat the
POST to recover an unsent intent because the App has no background
dispatcher. No database transaction spans an upstream request.

## APP-07 immutable transcript revisions

Migration `20261212150000_transcript_revisions` adds the `TranscriptRevision`
table to store versioned meeting transcripts in App PostgreSQL while keeping
the upstream Audio Service transcript immutable:

- `GET /api/meetings/{id}/transcript` imports and persists Revision 1 once from
  Audio (`GET /api/audio/{audioId}/transcript`) when ready, then serves the
  latest revision (or a specific historical revision when `?revision_id=...` is
  supplied).
- `GET /api/meetings/{id}/transcript/revisions` lists revision history metadata
  in ascending `revision_number` order.
- `POST /api/meetings/{id}/transcript/revisions` (JSON body with
  `speaker_renames`, `segment_edits`, and required `base_revision_id`) creates
  a new immutable revision under a `Meeting` row lock:
  - Supports splitting merged speakers by reassigning individual `segment_id`
    entries to an existing or newly introduced speaker ID (`speaker_name`) and
    making light text corrections before LLM extraction.
  - Preserves segment `id`, `start`, and `end` timestamps verbatim to protect
    source-timeline evidence grounding.
  - Missing or malformed base IDs return `400 VALIDATION_ERROR`. Rejects stale `base_revision_id` with `409 REVISION_CONFLICT`, unknown
    revisions with `404 TRANSCRIPT_NOT_FOUND`, and expired attachments with
    `410 AUDIO_EXPIRED`.

## APP-09 playback

The media route verifies session, meeting owner, attachment and expiration
before opening the original source. It forwards valid single ranges and
uses the upstream asset size for range errors. It streams the response
with backpressure and a private no-store cache policy. Closing the client
connection cancels the upstream body. A failure after response headers
terminates the stream. `APP_AUDIO_TIMEOUT_MS` bounds the wait for upstream
media headers. `APP_AUDIO_MEDIA_IDLE_TIMEOUT_MS` bounds each wait for the
next upstream bytes and defaults to 30000 milliseconds. It accepts
integers from 1 to 600000. The idle timer pauses while the App applies
backpressure. Playback has no absolute stream deadline. Audio's explicit
expiry and missing asset errors map to the corresponding App 410 and 404
responses for processing and media.

## Local verification and CI

Use Node.js 24, pnpm 11.1.1, FFmpeg, FFprobe, and an isolated PostgreSQL
database ending in `_test`. Set `DATABASE_URL` to that test database
and export `API_TEST_DATABASE_URL="$DATABASE_URL"`. The PostgreSQL role
needs permission to create a second database for the offline Audio worker.

```sh
pnpm install --frozen-lockfile
pnpm --filter @meeting-minutes/database exec prisma validate --config prisma.config.ts
pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts
pnpm --filter @meeting-minutes/database lint
pnpm --filter @meeting-minutes/database build
pnpm --filter @meeting-minutes/api lint
pnpm --filter @meeting-minutes/api typecheck
pnpm --filter @meeting-minutes/api build
pnpm --filter @meeting-minutes/api test:http
pnpm --filter @meeting-minutes/audio build
pnpm --filter @meeting-minutes/audio test:app-integration
```

Apply the complete App migration chain, including
`20261209090000_meeting_audio`, `20261209091000_processing_job` and
`20261212150000_transcript_revisions` and
`20261214120000_processing_transcript_handoff`. The cross-service suite creates an Audio
database with its own migrations and temporary storage, builds production
Next.js with the local API rewrite, and replaces the external ASR call
through the Audio Service's injectable provider. The suite compares the
SHA-256 of an 11 MiB WAV through the rewrite, the stored source and full
playback. It also verifies returned range bytes, Audio worker completion,
App job state, ownership and expiry. Run suites sequentially when sharing
the App test database.

Existing `ci-api` discovers the native Node unit and HTTP tests. The
`ci-app-integration` job provisions PostgreSQL and FFmpeg and runs the
cross-service suite with synthetic credentials.

## Live and staging acceptance

Start the independent Audio Service using its [local setup](../../apps/audio/README.md#chạy-local-từ-root-repo)
and a valid key for its selected provider. AssemblyAI STT 3.7 is the
default. Configure the App server's Audio origin and matching internal
key, apply the complete App migration chain, and follow the [App setup](../../README.md#quick-start--full-system).
Through the staging origin, use a disposable pilot account to upload a
consented or synthetic speech file, start one job and poll it through
the App API. Verify Audio finishes with valid transcript timestamps and
speaker segments, the App remains at the transcript handoff, and the
source and range responses match the original bytes. Verify a different
account cannot read the asset and that expiry denies playback.

AUD-01 handed off Transcript v2 and offline fixtures in PR #53. PR #54
added App revision persistence. Staging ingress, live App-to-Audio processing,
revision-to-LLM mapping, and persisted minutes still need acceptance. Browser
seek against transcript timestamps, including MP4 offsets, remains part of
AUD-03 and APP-10. See the [audited baseline](app-integration-reconciliation.md).

## Recorded local results

| Check | Command | Result |
| --- | --- | --- |
| App baseline on `4e605d5` | `pnpm --filter @meeting-minutes/api test:http` | 16 passed |
| App final | `pnpm --filter @meeting-minutes/api test:http` | 23 passed, including 4 unit and 3 new HTTP scenarios |
| Offline cross-service | `pnpm --filter @meeting-minutes/audio test:app-integration` | 1 passed |
| Audio helpers and exports | `pnpm --filter @meeting-minutes/audio test:audio` | 43 passed |
| Audio HTTP | `pnpm --filter @meeting-minutes/audio test:http` | 17 passed |
| Web unit | `pnpm --filter @meeting-minutes/web test` | 11 passed |
| Chromium workspace | `pnpm --filter @meeting-minutes/web test:e2e` | 6 passed |
| Workflow | `actionlint .github/workflows/ci.yml` | Passed locally |

Successful suites had zero failures and skips. The App schema validation,
migration deployment, database lint/build, App lint/typecheck/build,
Audio lint/typecheck/build, and Web lint/typecheck/production build also
passed. Chromium used `APP_E2E_DATABASE_URL="$DATABASE_URL"`. Audio
regression used `AUDIO_DATABASE_URL` with a PostgreSQL role that can
create its isolated database and `AUDIO_PDF_FONT` pointing to a font
installed locally. The initial Audio helper run failed PDF export tests
because the system lacked the default DejaVu font. The rerun used
`/usr/share/fonts/gnu-free/FreeSans.otf`. CI installs DejaVu via its
existing Audio job.

Hosted GitHub Actions has not run this branch. For live verification,
run `pnpm audio:db:deploy`, `pnpm audio:build`, and
`pnpm --filter @meeting-minutes/audio start` with a valid provider key
in the Audio environment. Start the App and Web via the repository's
`pnpm dev` workflow with the configured Audio origin and internal key.

## Pre-merge corrective review

| Backlog task | Corrective commits | Verified behavior |
| --- | --- | --- |
| APP-05 | `b7ebab8`, `eec3c0d`, `de42a7b` | Releases rejected uploads, retains ambiguous reservations and bounds temporary staging. |
| APP-06 | `3ae385d`, `de42a7b` | Polls without upstream dispatch, recovers pending intents through POST and maps asset expiry. |
| APP-09 | `de42a7b` | Separates media header and idle deadlines, propagates cancellation and maps missing or expired source media. |

- `b7ebab8` releases reservations for confirmed pre-creation rejection.
  The HTTP regression returns `UPLOAD_BUSY`, verifies App's 503 and
  `Retry-After`, checks the absence of a reservation, and uploads to the
  same meeting successfully. Ambiguous outcomes and compensation still
  have coverage.
- `3ae385d` confines upstream dispatch to authenticated POST operations.
  The HTTP regression persists pending start and retry intents, restarts the
  App for each, checks that repeated GET and a POST with an invalid Origin
  never dispatch upstream, then recovers each intent through a valid POST.
- `eec3c0d` holds two staging slots per App process through file cleanup.
  The HTTP regression holds two incomplete uploads open, checks that the
  third request cannot allocate staging space, and verifies slot recovery
  after client disconnect and malformed multipart input.
- `de42a7b` separates the media header deadline from the idle read timer
  and maps Audio access errors. The HTTP regressions cover a healthy body
  that lasts longer than the header deadline, a stalled body, cancellation,
  and Audio's 410 and 404 while the App still has an unexpired attachment.

The original App setup commands above were rerun. Prisma validation and
migration deployment succeeded, with no pending migration. Database lint
and build and App lint, typecheck and build passed. The full App HTTP command
reported 23 passed, zero failed and zero skipped. Audio schema validation,
lint, typecheck and build passed. With the same isolated Audio HTTP setup
and local FreeSans font as above, `pnpm --filter @meeting-minutes/audio
test:http` reported 17 passed, zero failed and zero skipped.

The staging limit is per App process. Ambiguous upload reservations still
require manual reconciliation. Recovery of an unsent processing intent
requires a client POST. Live ASR and staging acceptance remain pending.

The offline `pnpm --filter @meeting-minutes/audio test:app-integration`
rerun reported 1 passed, zero failed and zero skipped. Local
`actionlint .github/workflows/ci.yml` passed and the workflow stayed
unchanged.

### App error classification

| Audio response | App response | Client action |
| --- | --- | --- |
| 400 `INVALID_MULTIPART` | 502 `AUDIO_UPLOAD_REQUEST_INVALID` with `upload_rejected: true` | Upload reservation is released. Report the integration error to support. |
| 404 `JOB_NOT_FOUND` on job lookup | 502 `AUDIO_JOB_NOT_FOUND` | Stop automatic polling and processing mutations. Support checks the Audio job referenced by App. |
| Network failure or unclassified 5xx | 503 `SERVICE_UNAVAILABLE` | Read retries remain bounded. Upload stays reserved if its outcome is unknown. |

Local App 404 `JOB_NOT_FOUND` still means processing has never started.
Existing busy, conflict and expiry semantics remain in effect. App emits its
own messages and does not forward the upstream error body.

### Search and source retention

APP-11 reads App PostgreSQL only. Transcript search and search evidence
navigation require a current App attachment with matching Audio identity and
an expiry strictly after the search request's evaluation time. Retained
minutes remain searchable by their stored content, with the original
extraction revision retained for provenance and expired evidence marked
unavailable. Search makes no Audio requests and adds no transcript copies
or content indexes. See the [APP-13 handoff](app-11-handoff.md#app-13-handoff).

### App physical retention

App enforces the attachment deadline independently of Audio cleanup. An
asset-scoped `410 AUDIO_EXPIRED` or `404 AUDIO_NOT_FOUND` can confirm
early source loss. A job lookup requires corroborating asset metadata.
`MEDIA_NOT_FOUND`, transient failures and unresolved upload reservations
do not qualify. Confirmed source loss appears as expired in App attachment
status, and later source reads return 410. App removes corresponding
transcript revisions without deleting completed minutes, provenance IDs,
processing history or the original attachment deadline. See the
[retention lifecycle and operator policy](app-13-handoff.md).
