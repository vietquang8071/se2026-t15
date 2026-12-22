# APP-12 Meeting search and match navigation

The branch starts at `f8e8fb91ec76726d91c3dc66fa58b0f4e1185215`
on `origin/develop`. The implementation revision is the commit carrying
this handoff. Use `git rev-parse origin/feat/app-12` to resolve its SHA.

## Search and pagination

The existing home page keeps the create form and the history panel. The history
panel adds a Vietnamese search form, native date inputs, clear and reset buttons,
participant names, and localized match labels. React renders snippets as text.
The server owns Vietnamese accent matching, ranking, inclusion of date bounds,
and the result order. See the [APP-11 search contract](app-11-handoff.md).

Submitted `q`, `from`, and `to` live in the home URL. Draft edits are local to
the form. Browser Back and the workspace history link restore the submitted
scope. Filters validate calendar dates and their order. The query limit counts
Unicode code points after trimming. Playwright exercises both accented and
unaccented queries against PostgreSQL through App.

The Web client calls `GET /api/meetings` with `limit=20`, submitting the same
scope for every cursor. A scope change replaces the results component and
aborts its requests. One controller guards each in-flight page and fences late
responses. Appending deduplicates IDs in server order and stops at
`next_cursor: null`. A failed append keeps the loaded rows and retries the
same cursor. An initial failure offers retry and has its own state distinct
from empty history and a successful search with no results.

## Workspace destinations

| Search match                            | Destination                                                                                                                                                     |
| --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Title                                   | Standard meeting detail.                                                                                                                                        |
| Transcript                              | The exact requested revision, in read-only mode, with the matching segment selected by APP-10. The seek offset comes from that revision on the source timeline. |
| Summary                                 | The Summary module, including hits without an item ID.                                                                                                          |
| Action items, Decision log, Open issues | The persisted module and matching item. The item receives focus and a visible outline.                                                                          |

The minutes endpoint supplies the current persisted record. If its ID differs
from the search hit or its item is gone, the workspace identifies the change
and focuses the available module. When the module is missing, it displays the
available minutes. A missing meeting uses the existing localized detail state.
Production extraction still defaults to Summary and Action Items. The browser
suite extends the persisted offline fixture to exercise all four modules.

## Retention and ownership

The [APP-13 retention policy](app-13-handoff.md) governs source access on each
request. Search source availability is
a snapshot. Transcript match links carry revision and segment IDs only when the
snapshot reports a usable source. The workspace also requires its existing
[APP-10 attachment lifetime check](app-10-handoff.md) and a successful same-meeting revision and
segment lookup before requesting media. It uses APP-10 playback and seek with
the player paused on entry. A missing revision or segment offers the regular
meeting detail as a fallback.

Minutes match links open persisted content without a source fetch. The user may
follow evidence when the attachment is available and the match has no unavailable
evidence marker for that saved record. Expiry or confirmed loss leaves the
selected minutes readable and disables the source controls. An unavailable
source displays localized status, and delayed explicit revision requests are
aborted when the source is being revalidated or has been withdrawn. The App
checks ownership and revision scope even if users edit URL parameters.

## Validation

Node 24.19.0, pnpm 11.1.1, PostgreSQL 17.11 and FFmpeg 9.0.2. App migrations
applied to three fresh test databases. Playwright boots production Next.js and
the real App API with offline Audio and LLM endpoints. App–Audio integration
runs the real Audio service and uses a synthetic provider. Browser and unit
regressions are discovered by the existing CI commands. The browser search
fixture starts a fresh loopback auth bucket between spec files. The App HTTP
suite exercises the rate limit.

| Command                                                     | Result                             |
| ----------------------------------------------------------- | ---------------------------------- |
| `pnpm --filter @meeting-minutes/web test`                   | 25 passed.                         |
| `pnpm --filter @meeting-minutes/web test:e2e`               | 33 passed in production Chromium.  |
| `pnpm --filter @meeting-minutes/api test:http`              | 71 passed.                         |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 2 passed.                          |
| `pnpm lint`, `pnpm typecheck`, `pnpm build`                 | 4 successful workspace tasks each. |
| `git diff --check`                                          | Clean.                             |

All seven search regressions also passed in Chromium 159 with the Pixel 7
profile and in WebKit 27.2 with the iPhone 15 profile. Responsive tests assert the existing two-area layout at 768px and
1024px, a single column at 360px, and no horizontal overflow with long Vietnamese
results through reload, keyboard navigation and browser Back. Browser tests
hold real responses at deterministic barriers, including an explicit
revision response released after App confirms upstream source deletion.

## Limitations and staging acceptance

- Cursor pagination reflects the live dataset. Navigating back restores search
  terms and dates and can fetch fresh results from the first page.
- An undetected upstream loss can remain eligible until App observes a terminal
  response or reaches the local deadline. The historical minutes remain
  readable in either case.
- Repeat a long Vietnamese search, one-sided and equal date filters, cursor
  pagination, reload, and Back in Safari on iOS and Chrome on Android devices.
  Verify native date controls, visible focus and keyboard input where available.
- Under approved staging accounts, open a hit on a superseded revision, verify
  the paused seek lands on its source time, then repeat with expiry and
  confirmed early source loss. Verify the saved item remains readable without
  playback and a different account sees neither the meeting nor its source.

## Hosted CI correction

On reviewed SHA `aa86403a3dae6f8e2e5373dc36f694fc6298a281`,
[workflow 50730099123, job 156541785282](https://github.com/vietquang8071/se2026-t15/actions/runs/50730099123/job/156541785282)
reported 32 of 33 browser tests passing. The date-filter assertion expected one
meeting and saw two for the full assertion window. The hosted log contains the
count and failing line. The run published no artifacts with URL, DOM, or network
details.

A local probe against the reviewed production build and disposable PostgreSQL
held the React scheduler task queued by Next's `history.pushState` integration.
After the unaccented submit, the address bar already showed `/?q=duong+sat`.
The previous accented results still contained two links, so the old count
assertion passed. Both date inputs held `2028-02-29` before the barrier was
released. When the router committed the new scope, the form's React key changed
and both dates became blank. Clicking submit then left the address bar at
`/?q=duong+sat`. The real App returned `Đường sắt tháng ba` and
`Đường sắt <img src=x onerror=alert(1)>` for `q=duong sat&limit=20`.
There was no date-filtered request. The probe reproduced the same one-versus-two
assertion failure. An early count assertion exposed a production window for
losing edits during the form remount.

The form now stays mounted as a locally submitted URL reaches Next's router.
Edits made during that transition survive. External history changes still
restore the form from the URL. Search results remain keyed by the submitted
scope, so a scope change cancels old requests and resets pagination.

The browser regression holds the same scheduler task, checks that the old links
are still rendered under the new address, and fills both dates before releasing
the task. It then checks the actual unaccented response and the preserved dates.
The final submit must navigate to the URL with both date bounds and receive a
real App response containing only the leap-day meeting. The original count,
literal snippet, invalid range, and Back assertions remain.

The affected Playwright test passed 10 consecutive executions with
`pnpm --filter @meeting-minutes/web test:e2e --grep 'real title search' --repeat-each=10`.
The complete suite passed 33 of 33 with
`pnpm --filter @meeting-minutes/web test:e2e`. Both runs used production
Next.js and disposable PostgreSQL 17 with all App migrations. Web unit tests passed 25 of 25. Workspace lint,
typecheck, and build each completed four tasks successfully. `git diff --check`
reported no whitespace issues.
