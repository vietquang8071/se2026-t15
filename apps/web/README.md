# Meeting Minutes frontend

Next.js App Router frontend for the Meeting Minutes Assistant MVP.

## Run locally

Follow the [repository setup](../../README.md#quick-start--full-system) to start
PostgreSQL, apply migrations and run Web with the App API. Open
`http://localhost:3000/sign-up` and register with the local
`PILOT_REGISTRATION_CODE` from the root `.env`. Use `/sign-in` to log back in.

The workspace uses a light-default Studio layout (with dark mode toggle) and
reads your session and meeting history from the API. From `/`, you can create a
meeting and optionally drop an audio/video file in one step (pausing after
transcription by default so you can rename speakers or edit transcript lines
before running AI extraction). Open a meeting at `/meetings/{id}` to play the
source recording, switch between View and Edit transcript tabs, trigger or
re-run 4-module extraction on the latest revision, filter/collapse/edit and
save minutes (with `409 MINUTES_CONFLICT` protection), export Markdown, and
navigate from evidence chips directly to the source recording. Production
processing uses the internal services configured in the App API. See the
[APP-10 handoff](../../docs/app/app-10-handoff.md) and
[integration audit report](../../docs/integration-audit-and-issues.md) for
recovery, evidence revision behavior, and retention. The `/demo` route displays
sample data without requiring sign-in.

## API connection

Web sends browser requests to relative `/api/...` URLs. The Next.js server
rewrites these requests to `API_ORIGIN` and defaults to
`http://localhost:3001`. Set `WEB_ORIGIN` on the API to the browser-facing
origin, including the port. See the
[App pilot API contract](../../docs/app/app-pilot-api.md#4-cấu-hình-local-và-staging).

The dev script loads the root `.env`. For a production build, export
`API_ORIGIN` in the build environment before running `pnpm build` or
`pnpm --filter @meeting-minutes/web build`. Next.js records the rewrite target
in the build output. Rebuild Web whenever that target changes.

## Checks

From the repository root:

```sh
pnpm --filter @meeting-minutes/web test
pnpm --filter @meeting-minutes/web typecheck
pnpm --filter @meeting-minutes/web lint
pnpm --filter @meeting-minutes/web build
```

Use an isolated PostgreSQL database ending in `_test` for browser tests.
Follow the [API integration test setup](../../README.md#run-app-api-http-integration-tests)
to apply migrations and build the database and API packages. Then set
`APP_E2E_DATABASE_URL` to the test database URL and run:

```sh
pnpm --filter @meeting-minutes/web exec playwright install chromium
pnpm --filter @meeting-minutes/web test:e2e
```

FFmpeg and FFprobe must be available on `PATH`. Playwright builds and starts
Web and runs the compiled API with local fake Audio and LLM HTTP services.
The browser seeks real WAV and MP4 fixtures through the App media proxy. The
servers use local ports 3100 and 3101. Override them with `APP_E2E_WEB_PORT` and `APP_E2E_API_PORT` when
needed. The fixture resets synthetic browser accounts, their meetings and
the loopback throttle bucket before each run. Run the API HTTP suite and the
browser suite sequentially if they share a test database. CI runs both suites
against its PostgreSQL service.
