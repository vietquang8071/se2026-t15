#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
export DOMAIN=localhost IMAGE_SHA=local
export APP_DB_PASSWORD=fixture1 AUDIO_DB_PASSWORD=fixture2
export PILOT_REGISTRATION_CODE=fixture AUDIO_API_KEY=offline-only-fixture-123456789
export LLM_SERVICE_TOKEN=offline-only-fixture-123456789
export OPENROUTER_MODEL=fixture OPENROUTER_API_KEY=fixture ASSEMBLYAI_API_KEY=fixture
overrides=()
compose() {
  docker compose --env-file /dev/null -p "dep01-test-$$" -f compose.production.yaml -f deploy/smoke.yaml "${overrides[@]}" "$@"
}
trap 'compose down -v' EXIT
trap 'compose ps -a; compose logs --tail 15 migrate-api migrate-audio api audio web llm caddy' ERR
compose config --format json | python3 deploy/check-llm-timeouts.py
if [[ ${1:-} == quick ]]; then
  overrides=(-f compose.quick.yaml -f deploy/smoke.quick.yaml --profile quick)
  compose config --format json | python3 -c '
import json, sys
services = json.load(sys.stdin)["services"]
assert services["cloudflared"]["image"] == "dep01-web:local"
assert not any(service.get("ports") for service in services.values())'
  export DOMAIN=pending.invalid
  compose up -d --no-deps cloudflared
  connector=$(compose ps -q cloudflared)
  previous=$DOMAIN
  for DOMAIN in first.trycloudflare.com second.trycloudflare.com; do
    compose up --no-build -d --wait --wait-timeout 180
    test "$connector" = "$(compose ps -q cloudflared)"
    compose exec -T cloudflared node --input-type=module - "$DOMAIN" "$previous" < deploy/check-quick.mjs
    previous=$DOMAIN
  done
  compose exec -T web node --input-type=module - "$DOMAIN" < deploy/check-quick.mjs
  key=$(printf 'ip:192.0.2.11' | sha256sum | cut -d' ' -f1)
  compose exec -T app-db psql -U minutes -Atc "SELECT count(*) FROM \"AuthThrottle\" WHERE key='$key'" | grep -qx 1
  exit 0
fi
compose config -q
compose up -d --wait --wait-timeout 180
compose exec -T audio sh -ec 'ffmpeg -version >/dev/null; ffprobe -version >/dev/null; test -r "$AUDIO_PDF_FONT"; echo persisted >/data/audio/probe'
for db in app-db audio-db; do
  compose exec -T "$db" sh -ec 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -c "CREATE TABLE probe AS SELECT 42 AS value"'
done
compose down
compose up -d --wait --wait-timeout 180
compose exec -T audio grep -qx persisted /data/audio/probe
for db in app-db audio-db; do
  compose exec -T "$db" sh -ec 'psql -U "$POSTGRES_USER" -Atc "SELECT value FROM probe"' | grep -qx 42
  compose exec -T "$db" sh -ec 'psql -U "$POSTGRES_USER" -Atc "SELECT count(*) FROM _prisma_migrations WHERE finished_at IS NOT NULL"' | grep -Eq '^[1-9][0-9]*$'
done
compose restart api audio web llm
compose up -d --wait --wait-timeout 180
url=https://localhost:18443
curl -4kfsS "$url/" -o /dev/null
test "$(curl -4ksS -o /dev/null -w '%{http_code}' "$url/api/meetings")" = 401
test "$(curl -4ksS -o /dev/null -w '%{http_code}' -X POST "$url/api/meetings")" = 403
curl -4kfsS --connect-to localhost:443:127.0.0.1:18443 \
  -H 'Origin: https://localhost' --json '{"name":"Smoke","email":"smoke@example.test","password":"fixture-only","pilot_code":"fixture"}' \
  -D - -o /dev/null https://localhost/api/auth/register | grep -i '^set-cookie: mm_session=.*; Secure' >/dev/null
