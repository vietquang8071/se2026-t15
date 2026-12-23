#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset DOMAIN IMAGE_SHA COMPOSE_PROFILES
ENV_FILE=.env.production

dc() {
  docker compose --env-file "$ENV_FILE" -f compose.production.yaml -f compose.quick.yaml "$@"
}

quick() { dc --profile quick "$@"; }

echo "Stopping Quick Tunnel..."
rc=0
quick stop cloudflared || rc=$?

echo "Stopping production services..."
dc stop -t 120 || rc=$?
quick ps -a || rc=$?
if (( rc != 0 )); then
  echo "Shutdown incomplete. Verify connector and service status." >&2
  exit "$rc"
fi
echo "Production services stopped. Named volumes preserved."
