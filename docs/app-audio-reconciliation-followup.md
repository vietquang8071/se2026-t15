# App–Audio reconciliation follow-up

Baseline `20a70881a9b290db830b1c6d81bfeef922810ac7` on `origin/develop`.
Tracks [#56](https://github.com/vietquang8071/se2026-t15/issues/56) and
[#57](https://github.com/vietquang8071/se2026-t15/issues/57).

## Reproduced findings

The baseline App HTTP tests ran against the real App API, disposable
PostgreSQL 17, and controlled Audio HTTP fixtures. The fixture dropped the
response after simulating a committed upload. App returned 503, the attachment
stayed `reserved`, and a repeat upload returned 409 without reaching Audio.
Both Audio 400 `INVALID_MULTIPART` and Audio 404 `JOB_NOT_FOUND` returned
App 503 `SERVICE_UNAVAILABLE`. The former already released the reservation.

Audio generated its ID after ingest. The only existing lookup took an Audio ID,
which App could only learn from the response. File names, retention and times
cannot identify a specific request. App now persists its upload UUID first
and asks Audio to use it as the asset ID. The existing metadata endpoint can
then verify creation. The header is optional for other Audio clients. The App
migration leaves existing rows intact and legacy reservations have a null
upload ID.

## Error mapping

| Audio outcome | App response | Retry behavior |
| --- | --- | --- |
| 400 `INVALID_MULTIPART` | 502 `AUDIO_UPLOAD_REQUEST_INVALID`, `upload_rejected: true` | Release reservation. The open workspace disables resubmission and displays a support message. |
| 404 `JOB_NOT_FOUND` on job lookup | 502 `AUDIO_JOB_NOT_FOUND` | Stop automatic polling and keep processing actions unavailable. App's own 404 `JOB_NOT_FOUND` still allows starting a new job. |
| Transport failure, unclassified 5xx, or invalid 201 | 503 `SERVICE_UNAVAILABLE` | Preserve upload reservation. Continue existing bounded handling for transient reads. |
| 429 `UPLOAD_BUSY` | 503 `SERVICE_UNAVAILABLE`, `upload_rejected: true` | Release reservation and preserve the valid `Retry-After` cooldown. |
| 409 `TRANSCRIPT_NOT_READY` and 410 `AUDIO_EXPIRED` | Existing codes and statuses | Existing status and expiry behavior. |
| Upload against existing reservation or attachment | 409 `AUDIO_ALREADY_ATTACHED` | Read attachment status. App sends no second POST to Audio. |

The App uses fixed messages without upstream bodies or credential details.

## Reservation state transitions

| Current state | Evidence | Result |
| --- | --- | --- |
| Absent | Owner upload passes App validation | Insert one row per meeting with a unique upload UUID and expected retention. |
| Reserved | Matching Audio 201 or owner attachment read obtains matching 200 metadata | Persist Audio ID and expiry. Repeated reads return the saved attachment. |
| Reserved | Documented pre-creation rejection of that POST | Delete only the unresolved row for that upload UUID. |
| Reserved | Timeout, failed lookup, missing or expired asset, mismatched metadata, or legacy reservation | Keep reserved. A later owner read can verify a previously in-flight creation. |
| Attached | Retention deadline reached | Report expired using the existing lifecycle. |

## Operator recovery

1. Verify the meeting and owner in the App database. Capture the unresolved
   `MeetingAudio` row's `meetingId`, `uploadId`, `retentionDays`, `createdAt`
   and `updatedAt` in the restricted incident record. Check that `audioId`
   and `expiresAt` are null.
2. For a correlated row, inspect Audio metadata using that exact ID via the
   authenticated internal route. For a matching live asset, have the owner
   reload or check the attachment. Verify the App row now records the same ID
   and expiry. No bytes are resent.
3. If the asset is expired or missing, inspect the Audio database, storage
   lifecycle and request audit evidence. A 404, 410, timeout or missing log
   alone cannot prove rejection. For legacy rows, require durable evidence
   tying the exact upload to an asset before considering repair. A similar
   file name or timestamp is insufficient.
4. For a proven rejection, quiesce upload traffic to the affected meeting and
   verify the original request is settled. With review and a database backup,
   lock the exact App row in a transaction. Reconfirm the captured UUID
   (or null legacy value), timestamps and null attachment fields. Delete
   only that row, verify exactly one affected row, commit, and let the owner
   initiate a new upload. Roll back on any mismatch.
5. For a proven creation that cannot be automatically linked, use a
   reviewed database repair only after checking the asset's identity,
   retention, expiry and that no meeting already references it. Update only
   the same locked unresolved row. Keep the reservation if identity or
   outcome is still unknown. Never replay the original upload.

## Local validation

The baseline and corrected focused runs used
`node --test --test-concurrency=1 test/audio-upload.test.mjs test/processing.test.mjs`
from `apps/api`. Both scenarios passed on each revision, asserting the
reported behavior on the baseline and the new behavior on the correction.

| Command | Result |
| --- | --- |
| `pnpm --filter @meeting-minutes/api test:http` | 60 passed |
| `pnpm --filter @meeting-minutes/web test` | 20 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 23 passed with production Next.js and Chromium |
| `pnpm --filter @meeting-minutes/audio test:audio` | 53 passed |
| `pnpm --filter @meeting-minutes/audio test:http` | 20 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 1 passed on a separate fresh App database |
| `pnpm lint`, `pnpm typecheck`, `pnpm build` | All four workspace tasks passed for each command |
| Prisma `validate` and migration deploy for App and Audio | Passed on disposable PostgreSQL 17 |
| `git diff --check` | Clean |

The Audio test rerun used DejaVu Sans through `AUDIO_PDF_FONT` after the
first run reported missing PDF font files. The first App–Audio integration
attempt reused the browser database and hit the signup rate limit. The
integration rerun used a freshly migrated database, matching CI isolation.
The existing HTTP, browser, and Audio CI commands discover the new tests.

## Remaining limitations

Audio metadata is an affirmative creation check. It does not persist a
negative outcome receipt. Crashes before dispatch, lost rejection responses,
legacy uploads and assets that expire before reconciliation may need manual
review. App does not treat an empty inventory as permission to clear state.
Roll out Audio header support before App sends the header. Mixed-version
deployments could return a different ID, which App classifies as ambiguous.

## PR #65 review follow-up

On reviewed head `97b2ce95f3698c13c314b4306b0cb37dcfaebb61`, a controlled
fault ran the real PostgreSQL insert and threw before returning its result.
The upload returned 500 and the Audio row existed, but reading its source
failed with `ENOENT`. The catch block had removed the directory despite
the successful insert.

Audio now inserts the row and renames the staged source within an explicit
transaction callback. A failure before the callback completes cannot have
committed and removes the directory created by that attempt. Once the
callback can return to the commit phase, an error preserves the source and
logs `audio_upload_commit_unknown` with its asset ID. Startup orphan cleanup
waits for unresolved inserts and rechecks for a committed row before deleting
the directory. Exclusive directory creation and the Audio primary key still
protect against duplicate IDs.

Audio metadata now verifies that it can open the source and that the source
is a nonempty regular file of the recorded size when size is available.
Missing or unusable media returns `MEDIA_NOT_FOUND`. App's existing
reconciliation keeps such a reservation unresolved. A readable source can
become unavailable after this check through expiry, deletion or storage
failure. The metadata check does not verify content hashes or guarantee
durability through storage loss.

The real App–Audio test drops the response in the Audio controller's
response path after the 201 data is available. It verifies the committed
asset count and App reservation, owner isolation, no attachment while the
source is temporarily missing, concurrent and repeated reconciliation,
byte-identical HTTP range playback, and duplicate upload rejection. The
test uses production Next.js, real services, disposable PostgreSQL 17,
and a synthetic transcription provider.

| Review validation | Result |
| --- | --- |
| Lost database acknowledgement on reviewed head | Failed with `ENOENT` after confirming one committed row |
| `pnpm --filter @meeting-minutes/audio test:http` | 23 passed, including lost commit acknowledgement, confirmed insert rejection, and startup cleanup racing an unresolved insert |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 2 passed, including the lost 201 subtest |
| `pnpm --filter @meeting-minutes/audio test:audio` | 53 passed |
| `pnpm --filter @meeting-minutes/api test:http` | 60 passed |
| `pnpm --filter @meeting-minutes/web test` | 20 passed |
| `pnpm lint`, `pnpm typecheck`, `pnpm build` | 4 successful workspace tasks each |
| `git diff --check` | Clean |

## Monday, December 21, 2026 integration and smoke tests

- Confirm with the Audio owner the header contract, deployment order, error
  codes, and the owner of incident recovery.
- Deploy Audio first and apply the App database migration before starting the
  updated App. Check health and an authenticated metadata lookup.
- Verify pilot signup, ownership isolation, a representative upload, native
  playback, transcript, minutes and retention in staging.
- Confirm busy cooldown, malformed upload support message and missing-job
  support message with controlled fixtures.
- Exercise the lost-response drill with approved staging fixtures, confirm
  one Audio asset, and rehearse the runbook with an unresolved reservation.
- Record staging evidence and obtain acceptance before closing the issues.

## APP-11 hosted integration follow-up

The real lost-response scenario exposed a second failure path. The Audio
disconnect still mapped to App 503 and reconciliation worked, but returning
409 for a known duplicate while the client was writing a large multipart
body could reset the downstream connection. App now discards a supported-size
duplicate request before returning the same 409 and never stages or sends
a second upload to Audio. The integration continues to require one
committed asset, a retained reservation, owner-only reconciliation,
readable source media, and duplicate rejection before and after attachment.
See the [APP-11 hosted CI follow-up](app-11-handoff.md#hosted-ci-follow-up-for-pr-66)
for diagnostics and validation.
