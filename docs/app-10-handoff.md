# APP-10 — Meeting processing workspace

APP-10 starts from `a1164a468e915c98a8092701d29c78111c7aee25`, which includes
APP-07 (PR #60) and APP-08 (PR #61). The authenticated `/meetings/{id}` page
supports recording upload, processing, protected playback, immutable transcript
review and editing, and saved minutes with source links.

## App API integration

All browser requests use the Next.js same-origin rewrite. The API client
sends multipart `file` and `retention_days` (30 or 60) with the browser-generated
boundary, allows ten minutes for uploads and cancels in-flight reads when the
workspace changes. App and Audio remain authoritative for ingestion checks,
including the 100 MB and 60-minute limits.

- `GET /api/meetings/{id}/audio` reads the attachment reservation and reports
  `absent`, `reserved`, `attached` or `expired`. The latter two include
  `expires_at` and `retention_days`. Session and ownership checks apply.
  The projection uses the existing attachment row. Upload responses and the
  database schema retain their existing shape.
- Start, status and retry use the existing processing routes. A processing
  snapshot has `recovery_available: true` while App still has a pending
  authorized dispatch. Recovery calls the start endpoint explicitly. A new
  ASR retry uses the retry endpoint and requires the job's retryable flag.
- After a confirmed upload rejection, the form can accept a corrected file.
  After an ambiguous failure, the workspace reads the attachment state and
  offers a status check. Pending reservations remain guarded by the App API.
- Transcript reads, history and revision creation use the existing transcript
  routes. Persisted minutes load separately from source status.

See the [App pilot API contract](app-pilot-api.md) and
[App–Audio integration](app-audio-integration.md).

## Processing and recovery

| Server status and stage | Workspace behavior |
| --- | --- |
| Queued or running transcription | Displays server progress through 59% |
| Running extraction | Displays 60% and allows transcript review |
| Extraction retry scheduled | Keeps reading status while the worker owns the retry |
| Completed extraction | Displays 100% and refreshes the saved minutes |
| Failed transcription | Shows the outcome and exposes retry only when authorized |
| Failed extraction | Shows the failure and stops polling |

One status request runs at a time. The workspace cancels prior reads when a
mutation starts or the source view closes. A valid `Retry-After` header controls
the earliest next read, with bounded exponential backoff for transient failures.
After repeated read failures, the user can resume status checks. The first 502
for an invalid Audio transcript is reconciled with a status read. No-speech
shows an empty transcript and has no ASR retry.

## Revisions, evidence and retention

The transcript shows the current revision, speaker names and labels, warnings,
segment IDs and source timestamps in stored order. An edit submits field
changes against the displayed `base_revision_id`. On conflict the editor
retains the submitted draft, loads the latest revision, and lets the user
compare changes before choosing a new base and saving again.

Minutes retain their extraction revision after edits. The workspace flags
earlier source revisions and resolves each evidence segment against the
minutes' exact `transcript_revision_id`. The navigation target carries meeting,
revision and segment IDs. An explicit historical revision is shown read-only.

The media client reads the protected MIME type with a one-byte Range request,
then uses native audio or video controls. Evidence seeks to the segment's
numeric `start` on the original file after metadata is available. MP4 timestamps
already include the audio start offset. The player uses them directly.
Source expiry unmounts playback and clears transcript and draft data. Meeting
metadata and saved minutes remain available, with source buttons disabled.

The minutes panel renders populated and empty requested modules and omits
unrequested slots. TEMPORAL still requests Summary and Actions. The four-module
browser test validates a fixture and loads it through the App minutes read path.

## Local setup and CI

Follow the [repository setup](../README.md#run-app-api-http-integration-tests).
Build the shared database and App API, and migrate an isolated PostgreSQL database
ending in `_test`. Set `API_TEST_DATABASE_URL` for App and App–Audio integration,
and `APP_E2E_DATABASE_URL` for Playwright. Install Playwright Chromium, FFmpeg
and FFprobe. Run the suites sequentially when they share a database or build
output.

CI discovers the tests in the existing Web and App jobs. The browser suite runs
Next.js and the real App API and PostgreSQL with local fake HTTP upstreams.
FFmpeg generates playable fixtures. The existing App–Audio integration suite
exercises the real Audio service with a fake transcription provider.

## Local validation

The local suites used the disposable `meeting_minutes_app10_test` database.
All 10 App migrations applied successfully. Chromium was installed with
`pnpm --filter @meeting-minutes/web exec playwright install chromium`.

| Command | Exit | Result |
| --- | --- | --- |
| `pnpm lint` | 0 | Four workspace packages |
| `pnpm --filter @meeting-minutes/web test` | 0 | 19 passed |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 59 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 11 passed |
| `pnpm typecheck` | 0 | Four workspace packages |
| `pnpm build` | 0 | Four workspace packages |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `git diff --check` | 0 | No whitespace errors |

Earlier iterations encountered these setup and fixture failures:

- `pnpm lint` initially failed with exit 2 because the local installation
  lacked `eslint-plugin-import`. A frozen-lockfile install restored it.
- `pnpm --filter @meeting-minutes/web test` initially failed with exit 1
  because Node strip-only mode rejects TypeScript constructor parameter
  properties. The API error class now assigns the field explicitly.
- The first `pnpm --filter @meeting-minutes/web test:e2e` run ended with exit
  130 after a sign-up locator timed out. The locator now follows the existing
  pilot test.
- Three diagnostic runs of
  `pnpm --filter @meeting-minutes/web test:e2e --max-failures=1` each exited 1.
  The worker initially used a different temporary fixture filename, the exact
  revision label locator failed, and a buffered media reload did not force an
  expiry check. The test now shares the fixture path, selects the revision
  combobox by its accessible name, and checks active expiry through a new
  evidence read.
- The next full `pnpm --filter @meeting-minutes/web test:e2e` run exited 1
  with 10 passes. The cached-session test held metadata but missed the new
  workspace reads. Its fixture now holds all meeting resource reads during
  session validation and retains the original visibility assertions.
- One `pnpm typecheck` run exited 2 with TS7006 on the mocked fetch path.
  The test fixture now types that parameter.

## Remaining staging acceptance

Verify real Audio and LLM credentials and ingress configuration, a representative
near-limit upload, source retention behavior, and native playback on the pilot
browser and device matrix. Ambiguous reservations can require operator
reconciliation. The browser editor keeps drafts in memory for the open workspace.
