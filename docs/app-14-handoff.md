# APP-14 Markdown export and Copy Summary

The implementation branch is `feat/app-14-markdown-export`. It starts at
`4e9d5fc299613fc512928af41ddb9c9abc39efe4` on `origin/develop`.
Resolve the implementation commit with
`git rev-parse origin/feat/app-14-markdown-export`.

## Export contract

`GET /api/meetings/{id}/minutes/export` uses the same authenticated, owner-scoped
completed-record read as `GET /api/meetings/{id}/minutes`. It returns HTTP 200
with a UTF-8 body, `Content-Type: text/markdown; charset=utf-8` and
`Cache-Control: private, no-store`. `Content-Disposition: attachment` provides
an ASCII `filename` and a percent-encoded UTF-8 `filename*`. The filename is a
bounded slug of the meeting title with a fixed `bien-ban` prefix and a `.md`
extension. The server filters control characters, path separators and header
delimiters out of the slug.

| Condition                                        | Response                              |
| ------------------------------------------------ | ------------------------------------- |
| Session missing, expired or revoked              | `401 AUTH_REQUIRED`                   |
| Meeting missing or owned by another account      | `404 MEETING_NOT_FOUND`               |
| Owned meeting without readable completed minutes | `409 MINUTES_NOT_READY`               |
| Unexpected failure                               | Existing sanitized App error envelope |

The route is documented in the [App pilot API agreement](app-pilot-api.md#5-xử-lý-nội-dung-và-tìm-kiếm).

## Markdown and retention

The formatter uses the stored meeting title, anchor date and participants with
the completed record ID, completion time and pinned revision. Static Vietnamese
headings and labeled bullets keep multiline content readable. It escapes
Markdown control characters and HTML delimiters, preserves multiline text and
indentation, and renders link-like tokens as inline code so Markdown linkifiers
keep them literal. Dates, ranges, raw temporal expressions and review indicators
come from Contract v1. Unresolved owners and dates get explicit Vietnamese
states. Absent optional fields are omitted.

Summary and Action Items work with the existing production configuration.
Decision Log and Open Issues use the same serializer when present in the
persisted module mask. Requested empty item lists display “Không có mục nào.”
Unrequested modules are omitted. Follow-up Items and Timeline Events are
outside this export.

The read path uses App storage. It works after APP-13 expires or physically
purges the source. Revision IDs, segment IDs and timestamps remain as plain
provenance without playback links. The response uses the stored minutes text
and leaves the underlying records intact.

## Workspace and clipboard

**Tải Markdown** fetches through the same-origin authenticated App proxy and
initiates a download from a Blob. It reports progress, retryable failure or
download initiation. The Blob URL is revoked after the browser has had time
to consume it. A request in flight disables duplicate downloads and is aborted
when the actions unmount. A 401 uses the workspace sign-in redirect.

**Sao chép tóm tắt** copies the persisted overview, topics and discussions as
plain text. It awaits the browser clipboard promise before announcing success.
Permission denial and unsupported environments expose a labeled, selectable
read-only text area containing exactly the attempted text. The action is
available when the stored Summary is present. Downloads and copying have
independent pending states and accessible feedback.

The controls wrap with the existing workspace button layout and remain
available on APP-12 minutes destinations and when evidence is unavailable.
The Chromium regression downloads the retained minutes at 360, 768 and
1024 px, verifies the viewport has no horizontal overflow, and observes no
media or transcript requests.

## Validation

Local validation uses disposable PostgreSQL 17, production Next.js, the real
App API and offline fixtures. Set `APP_E2E_DATABASE_URL` for Playwright and
`API_TEST_DATABASE_URL` for App HTTP and App–Audio integration. Formatter
tests are discovered by the existing
App HTTP test command. Web unit and Playwright cases use the existing CI commands.
A separate renderer check used markdown-it in CommonMark and GFM-like modes and Mistune
with its URL plugin. Literal HTML and URL-shaped strings produced no raw HTML
or active links in that fixture.

| Command                                                     | Result                                |
| ----------------------------------------------------------- | ------------------------------------- |
| `node --test apps/api/test/minutes-markdown.test.mjs`       | 5 passed.                             |
| `pnpm --filter @meeting-minutes/api test:http`              | 77 passed, including formatter tests. |
| `pnpm --filter @meeting-minutes/web test`                   | 28 passed.                            |
| `pnpm --filter @meeting-minutes/web test:e2e`               | 34 passed.                            |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 2 passed.                             |
| `pnpm lint`, `pnpm typecheck`, `pnpm build`                 | 4 successful workspace tasks each.    |
| `git diff --check`                                          | Clean.                                |

## Remaining APP-15 staging checks

- Verify the deployment proxy preserves the cache and attachment headers.
  Open the downloaded Vietnamese file in the team's Markdown viewers and
  check the filename on physical iOS and Android devices.
- Check clipboard permissions and the manual fallback over staging HTTPS.
  An initiated download gives the browser control over saving to disk.
- Use approved staged fixtures to verify owner isolation and export after
  actual retention cleanup. Exercise both the two-module default and a
  persisted four-module fixture.
