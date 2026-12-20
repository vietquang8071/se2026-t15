# APP-13 App source retention

Starting revision `603999efb9d294ffdb5cf159aa4f6935a456b767` on develop.
The implementation revision is the commit carrying this handoff on
`feat/app-13`. Use `git rev-parse origin/feat/app-13` for its full SHA.

## Baseline reproduction

With the real baseline App API and disposable PostgreSQL, a barrier held a
successful Audio transcript response until after the App deadline. The
in-flight request returned 200 and inserted one revision after expiry.
A later read returned 410 while the source row remained. The corrected
barrier test returns 410 and leaves zero revisions even when cleanup commits
before the Audio response is released.

## Data inventory and access policy

| Data | Retention behavior |
| --- | --- |
| `Meeting`, `MeetingAudio` | Retain metadata, Audio identity, 30/60-day duration, original expiry, confirmed-source-loss time and cleanup marker. |
| `TranscriptRevision` | App's physically stored source copy. Delete the current and superseded rows for the matching meeting and Audio identity, including segments, speaker names, warnings and revision metadata. |
| `ProcessingJob` | Keep history. Clear the FK to a purged revision. Fence active work and preserve terminal results and attempt counts. |
| `ExtractionExecution` | Keep completed response and pinned revision ID unchanged. Keep failed execution history. The pinned ID, segment IDs and timestamps are historical provenance. |
| APP-11 search | Computes results from existing App rows. There are no persisted search copies or content indexes to purge. |
| Audio media, transcript and checkpoints | Audio owns physical cleanup in its own storage and database. App cleanup does not call Audio or LLM. |

An active source requires the expected Audio ID, a non-null deadline strictly
after the request's evaluation time, and neither confirmed loss nor purge. At equality
App denies new media, transcript, revision history and edit requests, processing
start, poll and retry, and extraction preparation. Search excludes the source
text and withholds segment and seek timestamp from minutes matches. The minutes
endpoint still returns the original saved evidence as historical provenance.
The workspace disables its existing evidence controls when the source is
unavailable. APP-10's monotonic lifetime and late-response fencing remain the
browser enforcement mechanisms.

| Path | Boundary |
| --- | --- |
| Attachment status | Returns existing `expired` and `expires_in_ms: 0` for scheduled expiry or confirmed loss. The original `expires_at` is unchanged. |
| Media and Range | Verify before Audio and again before returning range metadata or bytes. The stream stops admitting new chunks at the deadline. Data already buffered or delivered cannot be recalled. |
| Latest and historical transcript | Verify before access and before returning the selected revision or revision list. Scope revision lookup to the same meeting and Audio ID. |
| Transcript import, edits and handoff | Verify under the attachment lock before writing. Import calls Audio before opening the write transaction. |
| Processing | Validate before enqueueing or retrying Audio work and before applying observations. A stale observation cannot move a cleaned job back into a runnable state. |
| Extraction and minutes | Claim, dispatch and publication each verify the source. The minutes read path remains independent of source availability. |
| Search | Uses the same deadline and confirmed-loss marker without consulting a provider. Titles and retained minutes remain eligible. |

## Physical cleanup and concurrency

Migration `20261220100000_app_source_retention` adds nullable
`sourceUnavailableAt` and `retentionPurgedAt` and a partial B-tree index for
pending attached rows. Existing deadlines and data are preserved. There are
no content indexes or duplicate searchable transcript fields.

The App schedules a startup pass and runs again 60 seconds after each pass.
A transaction locks up to 20 eligible attachment rows using
`FOR UPDATE SKIP LOCKED`. A row qualifies when it has an Audio ID and its
deadline has passed or the upstream terminal marker is set. It must lack a
purge marker. The transaction marks ready, waiting and running extraction
executions failed with `EXTRACTION_SOURCE_EXPIRED`, clears their lease,
updates active processing to a terminal error and clears the FK when it
points to a revision that will be removed. It deletes only revisions matching
both meeting and Audio ID, then records `retentionPurgedAt`. Completed minutes
and their scalar provenance IDs are untouched by these writes.

Import, edits, handoff, processing mutations and extraction transactions share
the attachment lock. Audio and LLM calls happen outside transactions. Before
import or edit, the deadline is checked under that lock. A late Audio response
cannot repopulate purged rows. An eligible extraction that loses its source
before claim becomes terminal without a new attempt. After claim, App checks
the source again before dispatch. An already in-flight LLM call may finish,
but a database check under lock and the existing lease/attempt predicates
prevent publication after expiry or cleanup. Completed execution payloads
remain readable after their source is deleted.

Shutdown cancels the timer and waits for the active batch before Prisma
disconnects. Failed transactions roll back the FK and deletion together.
The next pass retries the unmarked rows. A failed restart loses no eligibility.
App logs aggregate counts and the last attempted meeting ID on batch failure,
without logging transcript text, credentials or payloads. Normal physical delay is about 60 seconds plus batch
runtime. A backlog drains at up to 20 per pass per instance. Lock contention,
database errors, or a permanently invalid FK can delay a batch. Logical denial
does not wait for physical cleanup or for a running LLM call.

## Early upstream deletion

App records terminal loss when the configured Audio service returns the exact
`410 AUDIO_EXPIRED` or `404 AUDIO_NOT_FOUND` on a route scoped to the attached
Audio ID. A job lookup alone does not establish asset identity. For job-level
404/410, App performs an asset metadata check and records loss only if that check
confirms it. The first failing operation preserves the upstream error mapping.
Subsequent App requests use `expired` or `410 AUDIO_EXPIRED`, consistently with
local expiry. Recorded loss is conditional on the same Audio ID and is
irreversible in normal application flow.

Unclassified 404, `MEDIA_NOT_FOUND` (missing or temporarily unreadable file),
`JOB_NOT_FOUND`, 5xx, timeouts, disconnects and auth/configuration failures
do not mark the source for early purge. Reconciliation of uploads still
requires a matching affirmative Audio metadata response. App does not poll
Audio for every stored attachment. Silent upstream loss is recorded when a
source-dependent request observes it, and the ordinary App deadline still
applies. Reserved or missing attachments have no verified source deadline or
identity. They expose no source and receive no automatic destructive cleanup.
An operator must investigate stranded revisions with missing or mismatched
identity, permanent constraint failures, and unresolved upload reservations.
Use the [reconciliation runbook](app-audio-reconciliation-followup.md#operator-recovery).

## Issue #55 acceptance

| Criterion | Implementation evidence |
| --- | --- |
| Idempotent purge of expired revisions and search copies | Bounded attachment transaction deletes both revisions and leaves a durable purge marker. Concurrent and repeated cleanup tests verify a single deletion. APP-11 has no extra search copies. |
| Preserve metadata and minutes and disable expired links | App HTTP tests check unchanged payload and provenance, metadata after cleanup, and expired evidence with neither segment nor timestamp in search. Playwright exercises disabled evidence and retained minutes after reload. |
| Define early deletion and retry | Asset-scoped terminal evidence marks source loss while transient failures preserve the source. A forced PostgreSQL delete failure verifies rollback of the FK and restart recovery. |
| Test expired vs unexpired, ownership and retention | Disposable PostgreSQL tests cover 30/60 days, isolation, exact equality, search before and after deletion, an Audio response barrier, an edit waiting on a row lock, and extraction races. |
| Complete before real pilot retention begins | Staging acceptance remains pending. Keep the issue open until the rollout and staging checks have been verified. |

## Monday staging checklist

- Deploy the additive App migration before restarting App. Check that the
  cleanup worker starts without incoming requests and reports aggregate counts.
- Verify 30/60-day deadlines against Audio in UTC with disposable staging
  fixtures. Confirm media and Range, transcript, processing, search and
  evidence behavior at expiry while minutes and metadata still load.
- Use an approved staging source to verify confirmed upstream deletion and
  contrast it with a temporary provider or storage failure. Exercise restart
  recovery with a seeded expired attachment and measure the backlog delay.
- Verify retained provenance and cleanup counts across App and Audio, then
  record staging acceptance before closing issue #55.

## Local validation

Node 24.24.0 and pnpm 11.1.1 ran against disposable PostgreSQL 17
databases. App–Audio integration and Chromium used production Next.js
and offline upstreams. The PostgreSQL migration deployed all 13 App
migrations on fresh HTTP, browser and integration databases.

| Check | Result |
| --- | --- |
| New retention HTTP suite | 5 passed, including exact boundary, transaction rollback, startup recovery and concurrent cleanup |
| Complete App HTTP, including search and extraction worker barriers | 69 passed |
| Web unit tests | 20 passed |
| Complete Playwright suite | 23 passed |
| Real App–Audio integration | 2 passed, including lost-response upload recovery and duplicates |
| App Prisma schema validation, migration deploy and status | Passed |
| Workspace lint, typecheck and build | 4 successful workspace tasks each |
| Git diff check | Clean |

Existing CI discovers the new HTTP tests through its shared test command.
Audio production code did not change. Hosted CI and staging acceptance
remain pending.
