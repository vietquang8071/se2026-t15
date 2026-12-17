# Meeting Minutes Assistant

Turborepo monorepo for the Meeting Minutes Assistant MVP.

## Current input scope

Input is **file upload only**: WAV, MP3, M4A, WebM and MP4 video, up to
100 MB / 60 minutes. There is no in-browser recording feature. MP4 audio can be
extracted to a separate WAV while retaining the original file.

The independent audio service lives in `apps/audio` and runs on port 3002,
with its own database/storage/API key. It implements upload, durable jobs,
transcription and diarization with AssemblyAI STT 3.7 by default, playback,
transcript exports (JSON/TXT/SRT/Markdown/Excel/PDF), and 30/60-day cleanup.
Select OpenAI explicitly with `AUDIO_STT_PROVIDER=openai`. Configure only the
selected provider's credential on the Audio server.
See the [audio service setup](apps/audio/README.md),
[API contract](docs/audio-service-api.md) and [validation results](docs/audio-validation.md).

## Workspace

- `apps/web`: Next.js App Router frontend.
- `apps/api`: NestJS API with pilot sessions, owned meetings, Audio upload and transcription job control, protected media, immutable transcript revisions, and `GET /health`.
- `apps/audio`: Independent NestJS audio API and worker with its own Prisma schema.
- `apps/llm-service`: Independent FastAPI extraction with OpenRouter integration. Grouped 1+3 supports Summary, Action Items, Decision Log and Open Issues. The App requests Summary and Action Items by default. Four-module staging integration and production activation are pending. [LLM-06 roadmap](docs/llm-06/llm-06-implementation-roadmap.md) Follow-up Items and Timeline Events are Post-MVP and retain their Contract v1 slots.
- `packages/database`: Prisma schema, PostgreSQL adapter, and shared client factory.
- `docker-compose.yml`: local PostgreSQL service and persistent volume.
- `docs/`: product description and feature breakdown.

## Requirements

Node.js 22.18 or newer (24 LTS recommended), pnpm 11, and Docker Compose.

Audio inspection additionally needs `ffmpeg` and `ffprobe` available on `PATH`.
The audio helper and App integration responsibilities are documented in
[Audio ingestion](docs/audio-ingestion.md).

## Run locally

```sh
cp .env.example .env
pnpm install
docker compose up -d
pnpm db:generate
pnpm db:migrate
pnpm dev
```

The web app runs at `http://localhost:3000`; the API runs at `http://localhost:3001` and exposes `GET /health`. The apps load configuration from the root `.env` file; set `API_PORT` and the Web server’s `API_ORIGIN` together to change the API port. Docker Compose starts PostgreSQL only so both apps can use local hot reload.

The API supports pilot registration, login, session lookup, logout, and
authenticated meeting creation, listing, and detail. Use the
synthetic `PILOT_REGISTRATION_CODE` from `.env.example` for local testing.
Set `NODE_ENV=staging` or `NODE_ENV=production` in deployed environments. Use a
separate secret, a canonical HTTPS `WEB_ORIGIN`, and trusted proxy IP addresses
or CIDRs. The ingress must sanitize forwarding
headers. See the [App pilot API contract](docs/app-pilot-api.md#4-cấu-hình-local-và-staging).

Open `/sign-up` to register with the pilot code or `/sign-in` to start a session.
The workspace lists meetings for the signed-in account and links to saved
metadata at `/meetings/{id}`. The sample audio and minutes screens are at
`/demo`. See the [frontend README](apps/web/README.md) for build configuration
and browser tests.

The signed-in workspace currently handles meeting metadata. Upload, processing,
transcript revision, and playback endpoints are available through the App API.
The App API can generate and expose persisted minutes with the internal LLM worker configured. The source-linked workspace is planned. See [APP-08 setup and minutes API](docs/app-08-handoff.md).
See the [integration baseline](docs/app-integration-reconciliation.md) and
[App–Audio setup](docs/app-audio-integration.md) for current capabilities and test evidence.

## Common commands

```sh
pnpm dev            # Start both apps
pnpm build          # Build all workspace packages
pnpm lint           # Lint workspace packages
pnpm typecheck      # Type-check workspace packages
pnpm --filter @meeting-minutes/audio test:audio # Run offline Audio unit and contract tests
pnpm db:generate    # Regenerate Prisma Client
pnpm db:migrate     # Apply/create a development migration
pnpm db:studio      # Open Prisma Studio
docker compose down # Stop PostgreSQL; keep its data volume
```

To reset the local database, run `docker compose down -v` and then apply migrations again. This removes the PostgreSQL data volume.

## Run App API HTTP integration tests

Use a disposable PostgreSQL database whose name ends in `_test`. The suite
writes and clears synthetic auth and meeting fixtures. With the default local
Compose credentials, create and migrate the database, then build and run the suite.

```sh
docker compose up -d
docker compose exec -T postgres createdb -U meeting_minutes meeting_minutes_app_test
export API_TEST_DATABASE_URL='postgresql://meeting_minutes:meeting_minutes@localhost:5432/meeting_minutes_app_test?schema=public'
DATABASE_URL="$API_TEST_DATABASE_URL" pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts
pnpm --filter @meeting-minutes/database build
pnpm --filter @meeting-minutes/api build
pnpm --filter @meeting-minutes/api test:http
```

Run browser tests with the same disposable database after the HTTP suite.
Use `pnpm --filter @meeting-minutes/web test` for Web unit tests.

```sh
pnpm --filter @meeting-minutes/web exec playwright install chromium
APP_E2E_DATABASE_URL="$API_TEST_DATABASE_URL" pnpm --filter @meeting-minutes/web test:e2e
```

See [Audio offline checks](docs/app-audio-integration.md#local-verification-and-ci)
and the [LLM offline setup](apps/llm-service/README.md#5-chạy-kiểm-thử) for
service-specific validation.

## Run the independent audio service

See [apps/audio/README.md](apps/audio/README.md) for database/key setup,
Docker Compose, test commands and the file-processing client. App is not required.

```sh
pnpm audio:db:deploy
pnpm audio:build
pnpm --filter @meeting-minutes/audio start
# In another terminal:
pnpm audio:file /path/to/meeting.mp4 artifacts/private/audio-result 30
```
