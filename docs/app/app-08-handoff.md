# APP-08 extraction and minutes handoff

Baseline `f68bcccf39eaff97b0510ce119a9c654773c7c57` (PR #60). APP-08
lifecycle review follow-up started at `8c6c99ef0d48ba038a42cd83ad02667388aca1ec`.
APP-08 consumes the APP-07 pinned revision through
`ExtractionHandoffService.getPreparedRequest`. The existing processing job
ID is the Contract v1 request ID. Later transcript edits create new revisions
and leave an established extraction unchanged.
[APP-07 handoff](app-07-handoff.md), [LLM Contract v1](../llm/llm-service-contract.md).

## Processing and worker

| Event | Public processing state |
| --- | --- |
| Audio runs or APP-07 imports and validates the transcript | Existing transcription states, progress 0–59 |
| Pin is ready, execution is queued or claimed | `running / extraction / 60` |
| Extraction retry scheduled | `running / extraction / 60`, `error.code: EXTRACTION_RETRY_SCHEDULED`, `retryable: false` meaning no manual retry action |
| Permanent failure or exhausted extraction budget | `failed / extraction / 60`, sanitized error code |
| Validated minutes committed | `completed / extraction / 100` |
| No speech or terminal handoff error | Existing APP-07 terminal transcription outcome, no LLM request |

Set `APP_LLM_ORIGIN` and `APP_LLM_SERVICE_TOKEN` in App's backend environment.
Leave both empty for local App development without a running LLM Service. The
worker stays disabled in that case, and existing pins become eligible when
a configured instance starts. The token goes only to the fixed
`POST /v1/extractions` endpoint. Use HTTPS or a protected internal network
for service traffic. `APP_LLM_TIMEOUT_MS` defaults to 190000 and accepts 1
through 600000 milliseconds. The deadline covers both headers and reading
the response body. The client rejects redirects and bounds response bodies
to 4 MiB. Request transcript text is sent intact.

A configured App instance scans PostgreSQL at startup and waits 500 ms
between worker iterations, with one active execution per instance. It
discovers APP-07 pins without requiring a subsequent browser call.
APP-07 still observes Audio completion through the existing processing
requests. An unobserved Audio job needs a processing request to establish
the initial pin. Once it exists, closing the browser has no effect on
extraction. No browser request waits for LLM HTTP.

## Durable identity, retries and fencing

The additive migration adds `ExtractionExecution`. Its unique processing
job FK limits APP-08 to one initial execution per processing job. A second
unique index covers meeting ID, pinned revision ID, and a canonical key
of contract version, language and sorted module set. The separately stored
ordered module mask preserves exact request and response order.
The App defaults to Vietnamese Summary and Actions. Grouped 1+3 also supports Decisions and Open Issues. The [LLM-06 roadmap](../llm/report/llm-06/llm-06-implementation-roadmap.md#tích-hợp-và-production) tracks four-module staging and activation.

The execution snapshots contract version, ordered module mask, output
language and revision ID. The immutable processing job FK provides the
request ID. APP-07 rebuilds segment data from its immutable persisted pin
and meeting metadata from the existing create-only App data. The fixed
pilot timezone and participant ID mapping remain part of the v1 mapper.
Any future metadata editor or configurable mapping must preserve the original
context before altering these inputs. Snapshotting avoids a second copy of
the transcript.

Claims commit before HTTP. The worker locks the execution row and rechecks
eligibility after acquiring the lock, so concurrent workers cannot claim an
active lease. Attempts are durable fencing numbers,
independent of Audio and handoff recovery. The lease is HTTP timeout plus
30 seconds. Completion and failure both require the same attempt and an
unexpired lease. A stale response cannot overwrite any later state. The
worker stops scheduling and aborts its HTTP call on shutdown. An abandoned
claim becomes eligible at lease expiry, subject to budget. This supports
multiple App instances with synchronized clocks. PostgreSQL transactions
cover only state and persistence work.

Creation time measures queue wait. The first successful claim atomically
sets `firstClaimedAt` and opens the 15-minute dispatch and recovery window.
Unclaimed executions have no recovery deadline. Subsequent claims preserve
the timestamp and consume the same three-claim budget. An attempt must be
claimed and dispatched within the window. A valid response already in
flight can still publish after that window if its lease and source remain
valid. The follow-up migration leaves unclaimed rows at null and backfills
previously claimed rows from `createdAt`, retaining their original deadline
when the actual first claim is unknown. Existing attempts, artifacts and
states are preserved.

Eligible transient failures use exponential delay
with 50–100% jitter, capped locally at 30 seconds. A validated numeric or
HTTP-date `Retry-After` and contract `retry_after_seconds` can extend that
delay. The worker stops if the next allowed time falls outside its window.
Timeouts, connection failures and interrupted response streams may be
retried. Contract errors require the recognized code, matching HTTP status,
matching request ID or a permitted null, and explicit retry permission.
Rate limits also require a valid retry hint. A cooldown outside the recovery window yields `LLM_RETRY_WINDOW_EXCEEDED`. Invalid payloads,
authentication/configuration failures, unsupported capability, unsafe evidence,
malformed output and unknown HTTP errors are terminal. App exposes stable
codes and generic messages, with no upstream error body.

Known deterministic errors, including invalid pinned request context,
configuration and response contract, become terminal with sanitized codes.
For an unknown exception or database failure, the worker logs a generic
diagnostic and leaves the claim for lease-based recovery. It cannot safely
assume the database can persist a failure or that an interrupted commit
failed. A repeat consumes the existing budget, and a lease that cannot be
recovered ends as `EXTRACTION_ABANDONED`. This code does not attribute the
failure to Audio or the LLM provider. Shutdown uses the same abandoned
lease path. Transaction rollback leaves no partial minutes or completed
processing state.

The LLM is stateless. A provider can finish after App times out, and the
same request ID can cause another provider execution. The guarantees are
deduplicated logical jobs, bounded retries, and at most one committed result.

## Validation and persistence

Ajv validates the entire success response against the snapshot from the
LLM's Pydantic models. The offline drift test regenerates the snapshot
from those models. Pydantic emits nonstandard `gt: 0` annotations for Summary
duration and a retry delay. The snapshot generator translates both to the
equivalent JSON Schema `exclusiveMinimum` assertion. LLM runtime is untouched.

App checks request, meeting, revision, ordered mask, exact six slots,
review flags, temporal states, processing timestamps, unique artifact IDs
and Summary metadata. Evidence and temporal IDs must resolve to the pinned
request, their ordering must match source starts, and each timestamp must
match the projection from earliest source evidence. Participant names in
Summary must match request order. App leaves semantic support for named
owners, speakers and claims to the LLM evidence verifier. A source duration
that rounds to zero minutes cannot satisfy the current positive Summary
duration contract and will fail validation rather than publish invalid minutes.

A successful commit stores the validated response, safe processing metadata
and completion timestamp in execution JSONB and advances processing to 100
in the same transaction. The execution ID is the durable `minutes_id`;
artifact IDs inside modules retain their response-local meaning. JSONB keeps
the six-slot contract available for APP-14 export and gives APP-11 a source
for future search projection. Neither task is implemented here.

Enqueue and pre-enqueue reconciliation lock the same processing job row and
recheck that it is still a running, pinned handoff without an execution.
The worker locks the matching source attachment before deciding whether to
enqueue. A missing or expired source makes the processing row terminal with
`EXTRACTION_SOURCE_EXPIRED` and creates no execution. Repeating the scan leaves
that terminal job unchanged. If an execution already exists, its own claim
path owns the lifecycle. APP-07 terminal jobs and completed minutes are
outside the reconciliation set.

The worker rechecks the source after request preparation, before dispatch, and locks and rechecks it
during result publication, including its relation to the pinned revision.
The execution stores the source revision ID as provenance without a
transcript foreign key. Meeting and processing-job deletion cascade to
executions. APP-13 will need to clear the separate APP-07 pin before purging
its transcript row. The current processing stage projection depends on that
pin, so APP-13 must account for this when designing physical purge. Previously
committed minutes remain readable after source expiration.

## Minutes API and APP-10

Read `GET /api/meetings/{id}/minutes` through the existing same-origin App API
with a valid session. It returns the persisted Contract v1 success envelope
with additional `minutes_id` and `persisted_at` fields. Read requests never
call the LLM. Missing or unowned meetings return `404 MEETING_NOT_FOUND`.
Before extraction, while running, and after a failed extraction, owned
meetings without a valid result return `409 MINUTES_NOT_READY`. No session
returns `401 AUTH_REQUIRED`. For example:

```json
{
  "statusCode": 409,
  "code": "MINUTES_NOT_READY",
  "message": "Biên bản chưa sẵn sàng.",
  "errors": []
}
```

Use processing status for the failure or pending reason. Once complete, use
minutes' `transcript_revision_id` and `source_segment_ids` to open the exact
revision and seek the original media to the numeric segment start. The processing or transcript route can return 410 while minutes remain
readable. Check the minutes endpoint independently and show the source as
unavailable. Respect the distinction between requested empty lists and
unrequested null slots. APP-10 owns rendering and source navigation.

## Local verification

All tests use disposable PostgreSQL and synthetic HTTP services. Staging
still needs the authorized internal URL/token, effective request/ingress
timeouts and provider capacity checks. Four-module rollout needs staging compatibility evidence and separate
activation approval. Hosted CI has not been verified for this branch.

| Command | Exit | Results |
| --- | ---: | --- |
| `pnpm build`, `pnpm lint`, `pnpm typecheck` | 0 each | Four successful tasks per command |
| `pnpm --filter @meeting-minutes/database exec prisma validate --config prisma.config.ts` | 0 | App schema valid |
| `pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts` | 0 | Ten migrations on a fresh DB and one additive migration over the nine original APP-08 migrations in a separate DB |
| `docker exec -i app08-review-pg psql -v ON_ERROR_STOP=1 -U app08 -d app08_upgrade_test` | 0 | Seeded all execution states and verified recovery origin backfill, preserved attempts and completed JSON, unique constraints, claim indexes and meeting deletion cascade. |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 59 passed |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 passed |
| `pnpm --filter @meeting-minutes/web test` | 0 | 11 passed |
| `pnpm --filter @meeting-minutes/web test:e2e` | 1 → 0 | Initial setup could not find the API build output during a concurrent rebuild. Sequential rerun passed 6 Chromium tests. |
| `uv run --locked --extra test pytest -q tests/contract` | 0 | 114 LLM contract tests passed, including generated schema drift and response fixtures |
| `node ../api/test/emit-extraction-requests.mjs \| uv run --locked --extra test python -m tests.contract.validate_app_handoff` | 0 | Three generated requests accepted by Pydantic. Both LLM commands run from `apps/llm-service`. |
| `git diff --check` | 0 | No whitespace errors |

The existing App HTTP glob and LLM pytest job discover the new tests. App
regressions include fake service auth and streaming, permanent errors, bounded
retries, a retry after ambiguous timeout, long queue waits, stale enqueue,
lease recovery, transaction rollback and both stale commit orders. No live provider or staging credentials were used.
