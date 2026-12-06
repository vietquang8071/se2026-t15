# Meeting Minutes Assistant

Turborepo monorepo for the Meeting Minutes Assistant MVP.

## Current input scope

Input is **file upload only**: WAV, MP3, M4A, WebM and MP4 video, up to
100 MB / 60 minutes. There is no in-browser recording feature. MP4 audio can be
extracted to a separate WAV while retaining the original file.

The independent audio service lives in `apps/audio` and runs on port 3002,
with its own database/storage/API key. It implements upload, durable jobs,
single-model OpenAI transcription + diarization, playback, exports (JSON/TXT/SRT/Markdown/Excel/PDF)
and 30/60-day cleanup of media and transcripts. App/LLM integration is separate.
See the [audio service setup](apps/audio/README.md),
[API contract](docs/audio-service-api.md) and [validation results](docs/audio-validation.md).

## Workspace

- `apps/web`: Next.js App Router frontend.
- `apps/api`: NestJS API with pilot sessions, owned meeting metadata, and `GET /health`.
- `apps/audio`: Independent NestJS audio API and worker with its own Prisma schema.
- `apps/llm-service`: FastAPI extraction contract and runtime; provider integration is pending.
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

## Common commands

```sh
pnpm dev            # Start both apps
pnpm build          # Build all workspace packages
pnpm lint           # Lint workspace packages
pnpm typecheck      # Type-check workspace packages
pnpm --filter @meeting-minutes/audio test:audio # Check audio inspection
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
