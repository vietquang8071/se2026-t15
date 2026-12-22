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
A pass selects up to 20 candidates. An attachment qualifies when it has an
Audio ID, has no purge marker and its deadline has passed or the upstream
terminal marker is set. Each candidate runs in its own transaction. That
transaction rechecks identity and eligibility under `FOR UPDATE SKIP LOCKED`.
A changed, purged or locked attachment is skipped. The transaction marks
ready, waiting and running extraction executions failed, clears their lease,
updates active processing to a terminal error and clears the FK to any
revision it will remove. It deletes only revisions matching both meeting
and Audio ID, then records `retentionPurgedAt`. Completed minutes and their
scalar provenance IDs are preserved.

Import, edits, handoff, processing mutations and extraction transactions share
the attachment lock. Audio and LLM calls happen outside transactions. Before
import or edit, the deadline is checked under that lock. A late Audio response
cannot repopulate purged rows. An eligible extraction that loses its source
before claim becomes terminal without a new attempt. After claim, App checks
the source again before dispatch. An already in-flight LLM call may finish,
but a database check under lock and the existing lease/attempt predicates
prevent publication after expiry or cleanup. Completed execution payloads
remain readable after their source is deleted.

Shutdown cancels the timer and waits for the active pass before Prisma
disconnects. A failed attachment transaction rolls back the FK and deletion
together while other candidates continue. The additive
`20261220110000_retention_retry_order` migration adds a nullable
`retentionLastFailedAt`. After rollback, App records the failure time in a
separate update scoped to the same attachment identity. Ordering uses the
later of the attachment's original eligibility time and its last failure
time, then meeting ID. This puts failed work behind older eligible work
while keeping it eligible, including after restart. Successful purge
clears the failure timestamp.

Normal physical delay is about 60 seconds plus pass runtime. A pass
attempts at most 20 candidates per instance. Concurrent passes can select
some of the same candidates, and lock contention can reduce work completed
in a pass. A database outage can prevent candidate selection or recording
retry order. The scheduler retries on the next pass. A permanent constraint
failure still requires operator repair of the affected attachment. Logical
denial stays independent of physical cleanup. App logs aggregate purge
counts and failed meeting IDs without transcript text, credentials or
payloads.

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
| Idempotent purge of expired revisions and search copies | Per-attachment transactions delete both revisions and leave a durable purge marker. Concurrent and repeated cleanup tests verify a single deletion, and targeted fault injection verifies that unrelated cleanup continues. APP-11 has no extra search copies. |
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

## Initial APP-13 local validation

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

## Failure isolation follow-up

Reviewed head `a913cdc195c8b1c5e8d3d6a28c00aa1a570beb54` aborted a batch
when a PostgreSQL trigger rejected deletion of one meeting's revision.
The corrected regression holds that fault across multiple passes and
verifies that 41 other attachments are cleaned across both owners.
The failed attachment retains its revisions, processing FK, and completed
minutes during the fault. Its recorded retry position stays unchanged
while older candidates fill the next pass. After the trigger is removed,
a later pass cleans it and preserves the minutes and pinned provenance.
A separate barrier between selection and locking verifies that an
attachment made unexpired after discovery is skipped.

| Follow-up validation | Result |
| --- | --- |
| Retention and extraction lifecycle suites | 22 passed |
| Complete App HTTP suite | 71 passed |
| Real App–Audio integration | 2 passed |
| Prisma schema validation and fresh migration deployment | Passed, including migration 14 |
| Workspace lint, typecheck and build | 4 successful tasks each |
| Git diff check | Clean |

The first full HTTP attempt overlapped a workspace rebuild and some test
processes could not open `dist/main.js`. The full rerun used a fresh database
after the rebuild completed.
