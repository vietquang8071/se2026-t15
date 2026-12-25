# Meeting Minutes Assistant

## Project Overview

Meeting Minutes Assistant turns a meeting recording into a timestamped transcript and editable minutes. Review who said what, correct the transcript, and check the generated minutes against the recording before sharing them.

For a sample without provider credentials, visit `/demo` once Web is running. The full workflow sends recordings and transcript data to external providers and may incur charges.

## Features

- Register with a pilot code, sign in, and search your own meetings.
- Upload one WAV, MP3, M4A, WebM, or MP4 video per meeting, up to **100 MB and 60 minutes**. In-browser recording is unavailable.
- Play the recording, identify speakers, and save transcript corrections as new revisions.
- Generate and edit a summary, action items, decision log, and open issues. Copy the summary or export minutes as Markdown.

Follow-up items and timeline events are planned beyond the MVP.

## System Architecture

```mermaid
flowchart LR
    Browser --> Web[Next.js Web]
    Web -->|HTTP| App[App API]
    App --> AppDB[(App PostgreSQL)]
    App -->|HTTP| Audio[Audio Service]
    Audio --> AudioDB[(Audio PostgreSQL)]
    Audio --> Files[Local media storage]
    Audio --> STT[AssemblyAI or OpenAI]
    App -->|HTTP| LLM[LLM Service]
    LLM --> OpenRouter
```

Web forwards API requests to the App API, which checks sessions and meeting ownership. Audio runs its own transcription worker. The App imports the transcript and its extraction worker sends a selected revision to the LLM Service. The App stores the resulting minutes. Both databases can share one PostgreSQL server locally.

## Prerequisites

- Node.js 22.18+ (24 recommended) and pnpm 11.1.1
- Docker with Compose v2 supporting `--wait`
- Python 3.12 and `uv`
- FFmpeg and FFprobe on `PATH`, plus curl and OpenSSL for the commands below
- An AssemblyAI or OpenAI account for transcription and OpenRouter access for extraction

Use Bash with Git installed. For a fresh local checkout run the following once.

```bash
git clone https://github.com/vietquang8071/se2026-t15.git
cd se2026-t15
node --version
pnpm --version
docker compose version
uv --version
ffmpeg -version
ffprobe -version
```

## Environment Configuration

Run shell commands from the repository root unless a step changes directories. Local services share the root `.env`. If it already exists, add only missing settings. When migrating from `apps/llm-service/.env`, preserve your existing `LLM_SERVICE_*` and `OPENROUTER_*` values.

```sh
umask 077
test -f .env || cat .env.example apps/llm-service/.env.example > .env
chmod 600 .env
openssl rand -hex 32
openssl rand -hex 32
```

In a private terminal, edit the root file with `${EDITOR:-vi} .env`. Use the first random value for Audio and the second for LLM authentication. Keep this file private. Never use provider keys as internal secrets.

### Root `.env`

Keep these template defaults for local development.

- Compose uses `POSTGRES_DB=meeting_minutes_dev`, `POSTGRES_USER=meeting_minutes`, `POSTGRES_PASSWORD=meeting_minutes`, and `POSTGRES_PORT=5432`. Keep `DATABASE_URL` pointing to `meeting_minutes_dev` and `AUDIO_DATABASE_URL` to `meeting_minutes_audio`. Update both URLs if you change credentials or ports.
- Web uses `API_ORIGIN=http://localhost:3001`. The API uses `API_PORT=3001`, `WEB_ORIGIN=http://localhost:3000`, `PILOT_REGISTRATION_CODE=local-pilot-code`, and `SESSION_TTL_SECONDS=604800`.
- Audio uses `AUDIO_HOST=127.0.0.1` and `AUDIO_PORT=3002`. The App connects via `APP_AUDIO_ORIGIN=http://127.0.0.1:3002`.

Fill in the blank settings before starting services.

- Set **both** `AUDIO_API_KEY` and `APP_AUDIO_API_KEY` to the first random value (minimum 24 characters).
- For `AUDIO_STT_PROVIDER=assemblyai`, set `ASSEMBLYAI_API_KEY`. To use OpenAI instead, set `AUDIO_STT_PROVIDER=openai` and `OPENAI_API_KEY`. Leave the unused key empty.
- Set `APP_LLM_ORIGIN=http://127.0.0.1:8000` and `APP_LLM_SERVICE_TOKEN` to the second random value. Leaving both blank disables extraction. Keep `APP_LLM_REQUESTED_MODULES` at its four-module default.

### LLM settings in the root `.env`

Add missing entries from [the LLM template](apps/llm-service/.env.example). Set `LLM_SERVICE_TOKEN` to the same value as `APP_LLM_SERVICE_TOKEN` and supply `OPENROUTER_API_KEY`. Check that your account can access the configured `OPENROUTER_MODEL`. Model availability can change.

<a id="run-locally"></a>

## Quick Start — Full System

### Install dependencies and prepare both databases

Root Compose starts PostgreSQL 17 only. With the default settings it creates the App database on first initialization. Run `createdb` once for Audio. Skip that line if the database already exists.

```sh
pnpm install --frozen-lockfile
(cd apps/llm-service && uv sync --locked --extra test)
docker compose up -d --wait
docker compose exec -T postgres createdb -U meeting_minutes meeting_minutes_audio
pnpm db:generate
pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts
pnpm --filter @meeting-minutes/audio db:generate
pnpm audio:db:deploy
```

### Start services in separate terminals

Leave each command running. The workers start inside their respective NestJS processes.

**Terminal 1** starts Audio and its worker.

```sh
pnpm audio:dev
```

**Terminal 2** starts FastAPI.

```sh
cd apps/llm-service
uv run --locked --env-file ../../.env uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 3** starts Web and the App API, including the configured extraction worker.

```sh
pnpm dev
```

### Check readiness

From another terminal, confirm PostgreSQL accepts connections and each HTTP check succeeds.

```sh
docker compose exec -T postgres pg_isready -U meeting_minutes -d meeting_minutes_dev
curl -fsS http://127.0.0.1:3002/health
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://localhost:3001/health
curl -fsS -o /dev/null http://localhost:3000/sign-in
```

Open [Web](http://localhost:3000/) and use [Sign up](http://localhost:3000/sign-up) with the local Pilot Code from `.env` (default `local-pilot-code`). The App API listens on 3001, Audio on 3002 and LLM on 8000. Keep the development database port off untrusted networks.

Health checks do not verify provider credentials. If processing stalls, check the service logs, matching internal secrets, and service origins. Restart affected processes after editing environment files.

### Shut down localhost

Wait for active jobs to finish. Press Ctrl+C in each service terminal, then run from the checkout root.

```sh
docker compose down
```

This keeps both databases in the PostgreSQL volume. Adding `-v` deletes both. Keep local Audio storage too. To resume, run `docker compose up -d --wait` and repeat the three terminal commands.

## End-to-End Usage

1. [Register](http://localhost:3000/sign-up) with your pilot code or [sign in](http://localhost:3000/sign-in).
2. Create a meeting, confirm its date, and attach a recording now or from the meeting page. Keep the default review pause to check the transcript before extraction.
3. Track transcription on the meeting page. Once ready, play the recording and match speaker labels to names.
4. Save speaker names and correct transcript segments in the edit view. Saving creates a new revision.
5. Start extraction from the reviewed transcript. If you disabled the pause, extraction starts automatically after transcription.
6. Review all four sections against the transcript. Edit the generated minutes and save your changes.
7. Copy the summary or download the saved minutes as Markdown. To regenerate after transcript or speaker changes, save the new revision and choose re-extraction. Export any manual edits you want to keep first, since new minutes can replace them.

## Testing

Run workspace checks and offline service tests from the root after setup.

```sh
pnpm build
pnpm lint
pnpm typecheck
pnpm --filter @meeting-minutes/web test
pnpm --filter @meeting-minutes/audio test:audio
(cd apps/llm-service && uv run --locked --extra test pytest -q)
```

### Run App API HTTP integration tests

Use a disposable PostgreSQL database whose name ends in `_test`. The suite
writes and clears synthetic auth and meeting fixtures. With the default local
Compose credentials, create and migrate the database, then build and run the suite.

```sh
docker compose up -d --wait
docker compose exec -T postgres createdb -U meeting_minutes meeting_minutes_app_test
export API_TEST_DATABASE_URL='postgresql://meeting_minutes:meeting_minutes@localhost:5432/meeting_minutes_app_test?schema=public'
DATABASE_URL="$API_TEST_DATABASE_URL" pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts
pnpm --filter @meeting-minutes/database build
pnpm --filter @meeting-minutes/api build
pnpm --filter @meeting-minutes/api test:http
```

Run browser tests with the same disposable database after the HTTP suite.
Install FFmpeg and FFprobe to generate the browser’s playable test fixtures.
Use `pnpm --filter @meeting-minutes/web test` for Web unit tests.

```sh
pnpm --filter @meeting-minutes/web exec playwright install chromium
APP_E2E_DATABASE_URL="$API_TEST_DATABASE_URL" pnpm --filter @meeting-minutes/web test:e2e
```

See [Audio offline checks](docs/app/app-audio-integration.md#local-verification-and-ci)
and the [LLM offline setup](apps/llm-service/README.md#5-chạy-kiểm-thử) for
service-specific validation.

## Deployment

The development Compose file provisions only local PostgreSQL. See the [single-VM production runbook](docs/deployment.md) for GHCR images, direct HTTPS or optional Cloudflare Quick Tunnel routing, migrations, backups and rollback. Production rollout and live provider availability remain unverified.

- Build the Node workspaces with `pnpm build`. Configure Web's `API_ORIGIN` at build time. Supply each process only its required secrets in deployment.
- Apply committed migrations to separate App and Audio databases using the App `prisma migrate deploy` command above with the target `DATABASE_URL` and `pnpm audio:db:deploy` with the target `AUDIO_DATABASE_URL`.
- For the App API, set `NODE_ENV=production`, a private pilot code, an HTTPS `WEB_ORIGIN`, and `TRUSTED_PROXY_CIDRS`. Sanitize forwarding headers at ingress. See the [pilot configuration](docs/app/app-pilot-api.md#4-cấu-hình-local-và-staging).
- Keep Audio and LLM private. Run one Audio instance per database and storage directory. Mount persistent writable storage at `AUDIO_STORAGE_DIR` (local default `data/audio`).

### Quick Tunnel on an Ubuntu host

**Free Quick Tunnel URLs may fail DNS resolution, change after restart and have no guaranteed availability.** Use synthetic demo data. Anyone with the link can reach sign-in and Cloudflare terminates TLS. For a stable hostname use [direct HTTPS](docs/deployment.md#direct-https-startup-and-upgrades).

#### 1. Select a published release

After a successful push CI run on `main`, [Publish production images](.github/workflows/publish-images.yml) builds Web, API, Audio and LLM for linux/amd64, runs both isolated smoke tests and pushes full commit SHA tags to GHCR. A partial publish is possible. Choose a successful publish and record the **source CI commit** and four digests. Reruns can replace tags. Deployment and upgrades are manual.

Use a separate amd64 Ubuntu host with Git, Bash, Python 3, GNU coreutils, curl, OpenSSL, Docker Engine and Compose v2.24.4+. Allow outbound DNS, HTTPS and UDP or TCP 7844. Check [network ranges](docs/deployment.md) first. Quick mode publishes no host ports and needs no domain or Cloudflare account. Start in a clean shell with no exported application settings.

```bash
set -euo pipefail
git clone https://github.com/vietquang8071/se2026-t15.git minutes-production
cd minutes-production
read -rp 'Published source SHA: ' release
[[ $release =~ ^[0-9a-f]{40}$ ]]
git checkout --detach "$release"
test "$(git rev-parse HEAD)" = "$release"
test -f deploy/start.sh
test -f deploy/stop.sh
```

Use a release that includes both scripts. If either is missing, stop and select a compatible release.

#### 2. Authenticate and configure production

For private packages use an account with access to all four images, a classic PAT with `read:packages` and a Docker credential helper. Skip login if all four are public. Continue in the same shell.

```bash
read -rp 'GHCR account: ' gh_user
read -rsp 'GHCR read token: ' gh_pat
printf '\n'
printf '%s' "$gh_pat" | docker login ghcr.io -u "$gh_user" --password-stdin
unset gh_pat
```

On a fresh checkout only, create a private file and generate independent secrets directly into it.

```bash
umask 077
test ! -e .env.production
cp .env.production.example .env.production
sed -i "s/^IMAGE_SHA=.*/IMAGE_SHA=$release/;s/^DOMAIN=.*/DOMAIN=pending.invalid/" .env.production
for key in APP_DB_PASSWORD AUDIO_DB_PASSWORD PILOT_REGISTRATION_CODE AUDIO_API_KEY LLM_SERVICE_TOKEN; do
  value=$(openssl rand -hex 32)
  sed -i "s/^$key=.*/$key=$value/" .env.production
done
unset value
${EDITOR:-vi} .env.production
```

Fill `ASSEMBLYAI_API_KEY`, `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`. Match model parameters and timeouts to the [approved settings](docs/deployment.md#llm-configuration). Keep secrets and rendered Compose output private. Preserve existing credentials on upgrades. Changing database passwords in this file alone cannot update initialized databases.

#### 3. Pull, start and register

```bash
unset DOMAIN IMAGE_SHA COMPOSE_PROFILES
dc() { docker compose --env-file .env.production -f compose.production.yaml -f compose.quick.yaml "$@"; }
quick() { dc --profile quick "$@"; }
quick config -q
dc config --format json | python3 deploy/check-llm-timeouts.py
quick pull
bash deploy/start.sh
```

Startup discovers the hostname, updates DOMAIN, runs both migration services and waits for health. Allow up to 600 more seconds for public DNS and HTTPS. Leave the same connector running during retries. For NXDOMAIN or timeout see [DNS troubleshooting](docs/deployment.md#dns-and-startup-failures).

Open the printed **Verified URL**, choose Sign up (`/sign-up`) and enter your name, email, password and the Pilot Code from `PILOT_REGISTRATION_CODE`. Share the code privately with invited users only. Existing users can sign in at `/sign-in`. Processing real recordings may incur provider charges.

#### 4. Stop, restart or move

Drain jobs and run the following from the production checkout.

```bash
bash deploy/stop.sh
```

Run `bash deploy/start.sh` to resume after shutdown or reboot. Share the new verified URL and sign in again. Shutdown preserves the databases, media and Caddy volumes. Never run `down -v` on this project.

For upgrades prepare a separate checkout of the next published SHA, reuse protected settings with the new IMAGE_SHA and pull before downtime. Stop ingress, drain work and [back up both databases and media](docs/deployment.md#consistent-backup) before stopping the old stack. Start only the new release. For host migration transfer the backup and protected settings securely, [restore the same release](docs/deployment.md#recovery-and-rollback) into empty volumes with ingress closed, then start a fresh tunnel. Follow the [maintenance sequence](docs/deployment.md#restarts-upgrades-and-moving-hosts) for verification and rollback.

## Project Structure

- `apps/web/` — Next.js meeting workspace and demo
- `apps/api/` — NestJS authentication, meeting management, and extraction worker
- `apps/audio/` — NestJS media API, worker, and separate Prisma schema
- `apps/llm-service/` — FastAPI extraction, validation, and evaluation
- `packages/database/` — App Prisma client, schema, and migrations
- `docs/` — contracts, integration handoffs, and roadmap

## Documentation

- [Product description](docs/product-description.md) · [Features](docs/feature-overview.md) · [Meeting API](docs/api-contract.md)
- [Frontend](apps/web/README.md) · [App–Audio integration](docs/app/app-audio-integration.md) · [Transcript handoff](docs/app/app-07-handoff.md) · [Extraction worker](docs/app/app-08-handoff.md) · [Processing workspace](docs/app/app-10-handoff.md) · [Markdown export](docs/app/app-14-handoff.md)
- [Standalone Audio setup and file client](apps/audio/README.md) · [Audio ingestion](docs/audio/audio-ingestion.md) · [Audio API](docs/audio/audio-service-api.md) · [Validation results](docs/audio/audio-validation.md)
- [LLM setup](apps/llm-service/README.md) · [LLM contract](docs/llm/llm-service-contract.md) · [LLM roadmap](docs/llm/report/llm-06/llm-06-implementation-roadmap.md) · [Integration audit](docs/integration-audit-and-issues.md)

### Verification Evidence

The [evidence index](docs/evidence/README.md) separates the original reports on `main` (`bf656ec`) from the offline recording review on `develop` (`eae3e21`).

- [WER sample](docs/evidence/wer-sample.md) — Vietnamese transcription accuracy on VietMed dialogue.
- [Noisy-audio cases](docs/evidence/noisy-audio-cases.md) — noise, clipping, silence and invalid files.
- [Edit audit](docs/evidence/edit-audit.md) — transcript revisions and conflicting minutes edits.
- [Timeout / retry tests](docs/evidence/timeout-retry-tests.md) — timeout limits, bounded retries and recovery.
- [No Secret Recording](docs/evidence/no-secret-recording.md) — no microphone access, hidden or background recording, or automatic audio collection found in the reviewed Web source. Users submit existing files.

## Contributors

<!-- prettier-ignore -->
| Student ID | Full Name | Primary Responsibility | Key Contributions |
|---|---|---|---|
| 23001919 | Nguyễn Việt Quang | LLM architecture and deployment | Designed extraction contracts, implemented evidence and date validation, built offline evaluations, added minutes editing across API and Web, and automated deployment. |
| 23001921 | Nguyễn Hồng Quân | Web and App API integration | Built authentication and meeting workspaces, integrated protected uploads, playback and extraction jobs, implemented search and retention, and added browser and API tests. |
| 23001922 | Nguyễn Huy Sơn | Audio Service and transcription | Integrated AssemblyAI and speaker attribution, added transcript revisions, redesigned the Web review and editing flow, benchmarked audio quality and documented verification results. |
