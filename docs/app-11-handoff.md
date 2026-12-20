# APP-11 PostgreSQL meeting search

The starting revision is `3fc3189a53e565cddc559199b2f2e7683755765e`,
the merge of PR #65 into develop. The final implementation is the revision
of `feat/app-11` carrying this handoff. Use `git rev-parse origin/feat/app-11`
to obtain its full SHA.

## Architecture and matching

The existing session guard authenticates the listing. A nonblank query runs
one parameterized PostgreSQL statement against owned meetings. Date and cursor
conditions constrain the existing meeting index. Lateral queries select one
effective transcript, one minutes record and at most one match per meeting
before the page limit. Only meeting metadata and the chosen match leave the
database. A blank query uses the existing history path with optional date
filters. Neither path calls Audio or LLM. Search uses any persisted four-module
results without changing production extraction configuration.

The additive `20261220030000_vietnamese_meeting_search` migration installs
two SQL functions. NFC makes composed and decomposed Vietnamese equivalent.
Whitespace recognized by ECMAScript is trimmed and collapsed to one space.
An explicit one-to-one mapping folds Vietnamese vowels and `đ`/`Đ`, and
ASCII letters are lowercased with the PostgreSQL `C` collation. This keeps
the match offset aligned with the original NFC spelling in the snippet.
In a disposable PostgreSQL trial, stock `unaccent` folded decomposed
Vietnamese but also expanded `Æ` into two characters. No extension or
extra privilege is required by the chosen mapping. The database must use UTF-8.

Match a contiguous literal substring using `strpos`. A query with multiple
words is one phrase in order. It can match across collapsed whitespace
and adjacent fields within one minutes item. It cannot span different
segments or items. Punctuation, including `%`, `_`, and backslash, is
literal. There is no stemming, fuzzy search, word reordering or general
Unicode transliteration. Non-Vietnamese letters outside ASCII can remain
case- and accent-sensitive.

Precedence is title, transcript, summary, action items, decision log, open
issues. Ties use stored segment or item order. Summary overview/title is
checked before key topics, whose topic and brief discussion are searchable.
Action items search task, owner, context, raw due expression and due date.
Decision log searches decision, rationale and alternatives. Open issues
search issue/question and raiser. Null and empty modules contribute nothing.

Snippets use NFC and collapsed whitespace, preserve accents and case, and
contain up to 238 code points of matching context plus at most two ellipses
for a maximum of 240. The first occurrence of the phrase is included.
Snippets are plain text and may contain literal markup characters.

## API contract

`GET /api/meetings?q=duong+sat&from=2028-02-01&to=2028-02-29&limit=20`

| Parameter | Behavior |
| --- | --- |
| `q` | Optional. Maximum 200 Unicode code points after trim, also bounded after normalization. Blank uses history and omits `match`. |
| `from`, `to` | Optional independently, inclusive calendar dates in `YYYY-MM-DD`. Compare the stored `anchor_date` without a timezone adjustment. |
| `limit` | Optional decimal integer from 1 to 20. Default 20. |
| `cursor` | Optional opaque token from the previous page. Send the same normalized search text and dates. |

The existing session cookie is required. Unauthenticated requests return
401. Invalid query, cursor, date range, duplicate or unsupported parameters
return 400 `VALIDATION_ERROR`. This endpoint sends no counts or match data
for other owners. The cursor provides a position only and confers no access.
Search and filtered-history cursors carry the query scope. Unfiltered history
keeps its original cursor format.

Items retain `id`, `title`, `anchor_date`, `participants`, `created_at`, and
`updated_at`. A search item adds this `match` object.

| Field | Type and meaning |
| --- | --- |
| `source` | `title`, `transcript`, `summary`, `action_items`, `decision_log` or `open_issues`. |
| `snippet` | Plain text, at most 240 Unicode code points. |
| `minutes_id` | Persisted extraction ID for a minutes hit, otherwise null. |
| `item_id` | Persisted artifact ID when the item has one, otherwise null. |
| `transcript_revision_id` | Effective revision for a transcript hit, pinned extraction revision for a minutes hit, null for title. |
| `segment_id`, `start_seconds` | Segment ID and number of seconds on the source timeline when navigable. Otherwise null. |
| `source_available` | True for a navigable segment. False for a minutes hit with evidence that cannot be opened. Null when no source navigation applies. |

Transcript hit example.

```json
{
  "items": [
    {
      "id": "cmh00000000000000000000001",
      "title": "Họp vận tải",
      "anchor_date": "2028-02-29",
      "participants": ["Minh"],
      "created_at": "2028-02-29T09:00:00.000Z",
      "updated_at": "2028-02-29T09:00:00.000Z",
      "match": {
        "source": "transcript",
        "snippet": "…Tiến độ Đường sắt phía Bắc…",
        "minutes_id": null,
        "item_id": null,
        "transcript_revision_id": "revision-2",
        "segment_id": "seg-18",
        "start_seconds": 42.25,
        "source_available": true
      }
    }
  ],
  "next_cursor": null
}
```

An expired evidence match still returns the minutes item and pinned revision.

```json
{
  "source": "action_items",
  "snippet": "Kiểm toán quý",
  "minutes_id": "minutes-1",
  "item_id": "ACT-001",
  "transcript_revision_id": "revision-1",
  "segment_id": null,
  "start_seconds": null,
  "source_available": false
}
```

Pagination sorts by `anchor_date DESC, id DESC` and asks PostgreSQL for
`limit + 1` distinct meeting rows after the cursor tuple. A cursor is returned
only if the extra row exists. An empty page is
`{"items":[],"next_cursor":null}`. Scope compares the normalized input
phrase with its original case and accents and the same inclusive dates.
Keeping the arguments unchanged is sufficient. This is keyset pagination,
not a snapshot across HTTP requests. Inserts, edits, expiry and deletion
between requests can change which records qualify.

## Revision, ownership and retention

The highest `revisionNumber` is the only transcript candidate. It must
reference the current attachment's Audio ID, and the attachment must have
a non-null ID and expiry strictly after the request's evaluation time.
If the latest revision fails the check, search does not fall back to earlier
revision text. An equal expiry is already expired.

Minutes search uses the same latest completed execution ordering as the
minutes endpoint. Its text remains searchable when the source expires.
Evidence is resolved against that execution's pinned revision and current
active Audio ID. The first referenced segment in that revision's transcript
order is used. If the revision, segment or verified App attachment is
unavailable, App keeps the pinned revision ID for provenance and withholds
the segment and timestamp. Evidence resolution never adds transcript text
to a minutes snippet. The source check describes App's persisted state at
evaluation time. Early upstream deletion or playback errors can still
make a source unavailable when opened.

The SQL ownership predicate is mandatory and applies to the outer meeting
row. All transcript, minutes and evidence lookups are constrained to that
same meeting. Title and minutes can match with no attachment. Reserved,
missing, expired or mismatched attachments provide no searchable transcript.

## APP-12 handoff

Submit the current query and date values. Reset cursor on change and append
only while the API returns a non-null `next_cursor`. Render snippets as text
and localize the `source` category. Use the empty envelope for a no-results
state independently of the history empty state.

For title hits, open the meeting. For minutes hits, use `minutes_id`,
`source` and `item_id` to select the saved module and item. Summary has
no item ID. Use the revision/segment pair only when `source_available`
is true. The existing APP-10 workspace uses a meeting/revision/segment
navigation target and resolves seek from that revision's source timeline.
APP-12 can pass the search target into that flow and implement URL wiring.
Handle 404/410 and disappearance between search and navigation, preserve
the readable minutes item, and show unavailable evidence without a seek action.

## APP-13 handoff

App stores transcript bodies and speaker metadata in immutable
`TranscriptRevision.segments` and `speakers`, including superseded
revisions. `ProcessingJob.transcriptRevisionId` references a revision via
a database foreign key. `ExtractionExecution.transcriptRevisionId` and the
revision/segment IDs in saved minutes JSON are provenance and do not store a
transcript body. Extraction request assembly reads the revision at runtime.
Audio owns its separate `AudioAsset.transcript` JSON, text-bearing
`AudioJob.checkpoints` and media lifecycle. Audio expiry cleanup removes
those separately from App revision cleanup. Export responses are generated
from stored data. Retained minutes may contain their own summaries or
source wording as ordinary minutes content.

Search creates no copies, generated columns or content indexes. It reads
App rows at request time, excluding expired source text and navigation
references even while revision JSONB remains physically present.
[#55](https://github.com/vietquang8071/se2026-t15/issues/55) still requires
idempotent physical cleanup of all expired App revisions, a plan for clearing
or handling ProcessingJob foreign-key references, early Audio deletion and
cleanup retry policy. Preserve meeting metadata, persisted minutes and their
provenance IDs. Verify pending extraction and cleanup races in APP-13.

## Query plan observations

On disposable PostgreSQL 17, seeded 10,000 meetings with 200 owned by the
search account, 200 revisions with 40 segments each, and 120 four-module
minutes records. Ran `EXPLAIN (ANALYZE, BUFFERS)` on the actual parameterized
query after `ANALYZE`. A mixed query and a query with dates plus cursor
both scanned the owner/date/ID index backward. The filtered plan had owner,
inclusive dates and the keyset tuple in its index condition. It inspected
36 owned meetings and produced 21 rows including lookahead in 16.6ms.
The mixed query inspected 27 owned meetings in 15.0ms. In the transcript-only
seed, the query inspected 77 owned meetings in 110.7ms. These are local
observations on synthetic data. Rare terms and large owned transcripts
can require more JSONB expansion. Existing unique and relational indexes
suffice for the pilot workload tested. The migration adds no search index.

## Local validation

| Check | Result |
| --- | --- |
| PostgreSQL search HTTP tests | 4 passed, including an exact expiry-boundary query and full/final-page cases |
| Complete App HTTP integration suite | 64 passed, including the new search tests |
| Web unit tests | 20 passed |
| Production Chromium Playwright suite | 23 passed |
| App–Audio integration | 2 passed, including lost-response reconciliation |
| App Prisma schema validation and migration deploy | Passed on fresh disposable PostgreSQL 17 databases |
| Workspace lint, typecheck and build | 4 successful workspace tasks each |
| `git diff --check` | Clean |

The existing `ci-api` HTTP command discovers the new search test file.
The browser, HTTP and App–Audio runs used disposable databases and offline
fixtures. This branch is ready for independent review and hosted CI on PR
creation. No APP-12 interface or APP-13 physical purge is implemented.

## Hosted CI follow-up for PR #66

[Run 50571140280, job 156043113031](https://github.com/vietquang8071/se2026-t15/actions/runs/50571140280/job/156043113031)
failed in the lost-response App–Audio integration subtest on
`c8ba4ced73d90c3d70e4acfef72f669b91346a25`. The other four jobs passed.
The hosted stack reported Undici's request-body write and did not name
the exact request within the subtest.

Labeled local requests on Node 24.24.0, pnpm 11.1.1, PostgreSQL 17.12
and production Next.js 16.4.6 reproduced `ECONNRESET` on the duplicate
multipart POST after successful reconciliation and media playback.
The initial POST had already received App's 503, its reservation was
still present, and Audio had dropped the committed 201 as intended.
Using a freshly constructed multipart body and `Connection: close` on
duplicate requests reproduced a proxy 500 with `EPIPE` on the duplicate
POST while the reservation was unresolved. Bypassing Next for duplicates
still reproduced `EPIPE` on the direct App request with connection close.
Neither FormData reuse nor a stale pooled connection is required for the
failure. With a fresh multipart body and connection close, the develop
baseline `3fc3189a53e565cddc559199b2f2e7683755765e` reproduced a reset on
the duplicate POST while reserved. The baseline's first run with the
original body and connection settings passed. An Ubuntu 24.04 container
with the hosted FFmpeg version also reproduced the baseline failure with
a freshly serialized multipart body and a Node HTTP client configured
with `agent: false`. The client confirmed a fresh socket and received
a proxy 500. Next logged `EPIPE` forwarding the reserved duplicate.

App previously rejected a known duplicate immediately after its ownership
and reservation check. The response could race an in-flight multipart
write. Through Next that race could also interrupt the proxy's write to
App. The correction delays the existing 409 for an owned duplicate until
App has consumed a supported-size request body. The body is discarded
without multipart parsing, disk staging, or a second Audio request. The
existing upload byte limit bounds the drain. The integration fixture
keeps the real 11 MiB duplicate requests and the actual upstream
disconnect. The fault now asserts that Audio received the request in
full and has sent no response headers before destroying the 201 response.
Each recovery request identifies its phase and reports only a sanitized
transport code and fixture counters.

The original hosted log cannot distinguish the two duplicate requests.
The local reproduction covered both. Incomplete or oversized duplicate
requests can still close before a complete 409 exchange. The bounded drain
covers supported-size duplicate uploads, and the change leaves unrelated
early error paths and APP-11 search behavior alone.

| Follow-up validation | Result |
| --- | --- |
| App HTTP integration, including APP-11 search | 64 passed |
| Web unit tests | 20 passed |
| Production Chromium Playwright suite | 23 passed |
| Workspace lint, typecheck and build | 4 successful workspace tasks each |
| Git diff check | Clean |
| Full App–Audio integration on fresh disposable databases | 10 consecutive Linux runs passed, 0 failures |
| Additional Ubuntu 24.04 container run on a fresh database | 1 passed, 0 failures |

Each corrected run built and started production Next.js and exercised both
real services with a synthetic provider. Each used a new App database and
a separate Audio database. The Ubuntu container used FFmpeg 6.1.1 and host
Linux networking. It matched the hosted user-space versions without
replicating the hosted runner kernel or load.
