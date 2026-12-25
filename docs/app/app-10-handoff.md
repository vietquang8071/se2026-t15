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

Follow the [repository setup](../../README.md#run-app-api-http-integration-tests).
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

## Corrective review

Reviewed commit `d9a05a8e2162cd607cfae7fcec02deb691b4e424`. The four initial
Playwright regressions ran against the reviewed implementation with the real App
API, disposable PostgreSQL and controlled fake upstreams.
`pnpm --filter @meeting-minutes/web test:e2e --grep corrective` exited 1
with four failures.

| Finding | Reproduction on the reviewed commit | Correction and coverage |
| --- | --- | --- |
| P2 · Upload recovery | Audio returned `UPLOAD_BUSY`. The App returned 503 and the attachment read was `absent`, but the browser upload button remained disabled after the cooldown. | An additive rejection marker distinguishes a confirmed pre-creation 503. The browser reads the attachment, preserves the chosen file and retention, and enables an explicit retry after a confirmed rejection, `absent` and any cooldown. Regression tests cover temporary rejection, preserved selections, one asset after explicit retry, a retained ambiguous reservation, an ambiguous absent read, and a committed upload with a lost response. |
| P2 · Latest revision | After opening R1 as historical and creating R2 through the API, selecting **Mới nhất** displayed cached R1. | Explicit latest navigation fetches through App and refreshes history. The cache accepts only newer observations. Tests cover a delayed R1 after R2, a failed latest read, preservation of an open R1 editor draft, and pinned evidence that still opens R1. |
| P2 · Retained minutes | After an initial `MINUTES_NOT_READY`, the test let the worker persist minutes then expired the source before the browser saw processing completion. Minutes remained unavailable in the page. | Manual refresh is available after a not-ready response. Completion and confirmed source loss independently trigger a minutes read, and an existing result stays visible during revalidation. The test verifies automatic recovery after expiry, disabled evidence controls, visible metadata, one extraction call and one processing mutation. |
| P3 · Client clock | The fixture advanced browser time by 48 hours. The App still reported `attached`, but the browser removed playback. | The App projects the remaining source lifetime in `expires_in_ms`. The browser uses a monotonic deadline to schedule a single revalidation and also checks on focus or resume. If the deadline passes while App is unavailable, the source view is temporarily hidden. Server-confirmed loss clears source state and aborts any outstanding attachment read. Tests cover skew, temporary unavailability, bounded revalidation, and an older successful response delivered after confirmation. |

`POST /api/meetings/{id}/audio` keeps its error status and code. A confirmed
pre-creation 503 includes `upload_rejected: true`. If Audio supplies a valid
`Retry-After` in seconds or as an HTTP date, App forwards the delay in seconds.
`GET /api/meetings/{id}/audio` now includes `expires_in_ms` for attached and
expired sources. Both changes are additive. The database, reservation checks,
and public minutes and transcript contracts retain their existing shapes.
See the [App pilot API contract](app-pilot-api.md).

Corrective validation used the existing disposable `meeting_minutes_app10_test`
database and browser fixtures. Existing CI jobs discover the new cases.

| Command | Exit | Result |
| --- | --- | --- |
| `pnpm build` | 0 | Four workspace packages |
| `pnpm lint` | 0 | Four workspace packages |
| `pnpm typecheck` | 0 | Four workspace packages |
| `pnpm --filter @meeting-minutes/web test` | 0 | 20 passed |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 59 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 19 passed, including 8 corrective scenarios |
| `git diff --check` | 0 | Clean |

The first development typecheck exited 2 because the attachment refresh promise
inferred `void` in its error branch. The branch now explicitly returns
`undefined`. The first corrected browser run passed its seven scenarios.

An unresolved upload reservation can still require operator reconciliation.
When a lost response leaves the outcome ambiguous, the status-check action
remains available even if the App has yet to see a reservation. If the source
cannot be verified at the server-derived deadline, source access resumes on a
successful status check. Persisted minutes and metadata remain readable.

## Corrective review round 2

Reviewed commit `b3cc3d304d7caf15bb3638268f414139fa97eac3`. The baseline
command `pnpm --filter @meeting-minutes/web test:e2e --grep 'round 2'` exited 1
with two failures against the real App API, disposable PostgreSQL and the
existing fake upstreams.

| Scenario | Baseline evidence | Correction and regression coverage |
| --- | --- | --- |
| A · Delayed active response | A Playwright DOM observer recorded visible transcript content and enabled evidence controls after an attached response crossed its adjusted deadline. | A missing or exhausted lifetime keeps source access provisional. The browser test advances the monotonic clock, releases the delayed response, and checks DOM changes through the verification interval for playback, transcript and evidence exposure. A fresh active read restores access and preserves the editor draft. An authoritative expired read clears the transcript and draft and keeps minutes and meeting metadata available. |
| B · Verification fails after upload | App returned 201 and persisted one active asset. A subsequent attachment read returned 503, and the browser rendered one audio element with no verified lifetime. | A successful upload switches to attachment verification. Source access begins only after the attachment read supplies a positive remaining lifetime. The browser test restores the real endpoint through the verification retry and asserts a single upload request and a single asset. |

Positive server-derived lifetimes schedule the next deadline check. If a
response arrives with an exhausted lifetime, an explicit status check or the
existing resume events can initiate a fresh read. This keeps verification
from looping on zero-lifetime responses. Authoritative source loss still
aborts any outstanding attachment read and removes source content. The
upload and attachment response contracts are unchanged.

The two focused regressions passed after the fix. The full checks use
`meeting_minutes_app10_test`. Existing CI jobs discover both browser cases.

| Command | Exit | Result |
| --- | --- | --- |
| `pnpm build` | 0 | Four workspace packages |
| `pnpm lint` | 0 | Four workspace packages |
| `pnpm typecheck` | 0 | Four workspace packages |
| `pnpm --filter @meeting-minutes/web test` | 0 | 20 passed |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 59 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 21 passed, including both round 2 scenarios |
| `git diff --check` | 0 | Clean |

If attachment verification stays unavailable, a committed recording stays
provisional until a successful read. Meeting metadata and saved minutes remain
available during that period.

## PR #62 hosted CI layout correction

Hosted run [49536265158](https://github.com/vietquang8071/se2026-t15/actions/runs/49536265158/job/152513237737)
failed one of 21 browser tests at baseline `6242228c166010c737386bff96789596186c446d`.
The document overflow assertion failed after reloading the meeting detail at
360px. The local reproduction used the Playwright production `next build` and
`next start` configuration, Headless Chromium 159.0.8154.6 (the hosted build),
the real App API, and a disposable PostgreSQL 17 database with all ten App
migrations applied.

With default Arch Linux fonts the original test passed locally, but the upload
card's implicit grid column measured 303.59px in a 294px content area. The long
title already inherited `overflow-wrap: anywhere`. Its heading spanned x=33–327
with matching `scrollWidth` and `clientWidth` of 294px. The workspace grid itself
fit its 328px box. The nested upload grid's auto track minimum came from the
upload section's native file picker. The picker's existing `max-width: 100%`
resolved against the expanded track.

A temporary browser-only `font: 22px monospace` override on the file input
increased its intrinsic width and reproduced the original document assertion
failure. This isolated font metrics using the same Chromium binary. The hosted
runner used Ubuntu 24.04 and its exact font metrics were unavailable.

| 360px measurement | Stressed baseline | Stressed fix |
| --- | ---: | ---: |
| Upload card border box | x=16–344 | x=16–344 |
| Upload card `scrollWidth` / `clientWidth` | 485 / 326 | 326 / 326 |
| Upload card grid track | 468.59px | 294px |
| Native file input border box | x=33–501.59 | x=33–327 |
| Page `scrollWidth` | 502px | 360px |

The workspace card grid now uses `minmax(0, 1fr)` for its single column. The
track fits the card content box and the existing input maximum can constrain
the picker. The post-reload browser test checks document overflow and picker
containment at 360, 768, and 1024px. With the temporary font override, the
corrected page scroll widths matched all three viewport widths.

Validation used Node 24.19.0 and pnpm 11.1.1. The browser commands ran with
`CI=true` and `APP_E2E_DATABASE_URL` pointing at the disposable `app10_test`
database.

| Command | Result |
| --- | --- |
| `pnpm --filter @meeting-minutes/web test:e2e --grep 'pilot signup, persisted' --repeat-each=5` | 5 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 21 passed |
| `pnpm --filter @meeting-minutes/web test` | 20 passed |
| `pnpm lint` | 4 successful workspace tasks |
| `pnpm typecheck` | 4 successful workspace tasks |
| `pnpm build` | 4 successful workspace tasks |
| `git diff --check` | Clean |

A read-only `git merge-tree --write-tree HEAD origin/develop` check against
`832c907c3c7e688f8f84a265325ac24790780365` found no conflicts. The branch
was tested at its own revision.

## Remaining staging acceptance

Verify real Audio and LLM credentials and ingress configuration, a representative
near-limit upload, source retention behavior, and native playback on the pilot
browser and device matrix. Ambiguous reservations can require operator
reconciliation. The browser editor keeps drafts in memory for the open workspace.
