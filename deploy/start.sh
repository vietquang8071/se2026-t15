#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset DOMAIN IMAGE_SHA COMPOSE_PROFILES
ENV_FILE=.env.production

dc() {
  docker compose --env-file "$ENV_FILE" -f compose.production.yaml -f compose.quick.yaml "$@"
}

quick() { dc --profile quick "$@"; }

if [[ ! -f $ENV_FILE || -L $ENV_FILE ]]; then
  echo "Expected a regular .env.production file in the checkout root." >&2
  exit 1
fi
chmod 600 "$ENV_FILE"
# Require unambiguous assignments before rewriting DOMAIN.
if ! awk '
  /^[[:space:]]*(export[[:space:]]+)?DOMAIN[[:space:]]*=/ { domains++ }
  /^[[:space:]]*(export[[:space:]]+)?IMAGE_SHA[[:space:]]*=/ { images++ }
  /^DOMAIN=/{ writable++ }
  /^IMAGE_SHA=[0-9a-f]+$/ && length($0) == length("IMAGE_SHA=") + 40 { valid++ }
  END { exit !(domains == 1 && writable && images == 1 && valid) }
' "$ENV_FILE"; then
  echo "Use one DOMAIN= line and one IMAGE_SHA= line with a full lowercase commit SHA." >&2
  exit 1
fi
quick config -q
dc config --format json | python3 deploy/check-llm-timeouts.py

cleanup() {
  local rc=$?
  if (( rc != 0 )); then
    quick stop cloudflared || echo "Failed to stop cloudflared. Check public access immediately." >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# A fresh container prevents discovery from reading a previous run's URL.
echo "Starting Quick Tunnel..."
quick up -d --no-deps --force-recreate cloudflared
for ((i=0; i<30; i++)); do
  host=$(quick logs --no-color cloudflared | awk '
    { for (i=1; i<=NF; i++)
        if ($i ~ /^https:\/\/[a-z0-9]([a-z0-9-]*[a-z0-9])?\.trycloudflare\.com$/ && length($i) <= 63 + length("https://.trycloudflare.com"))
          host=substr($i,9) }
    END { print host }')
  [[ -z $host ]] || break
  sleep 2
done
if [[ -z $host ]]; then
  echo "No Quick Tunnel HTTPS hostname found after 30 log checks." >&2
  exit 1
fi

sed -i "s/^DOMAIN=.*/DOMAIN=$host/" "$ENV_FILE"
grep -Fxq "DOMAIN=$host" "$ENV_FILE"
dc up -d --no-build --wait --wait-timeout 300
quick ps -a

echo "Waiting up to 600 seconds for public DNS, Web and API..."
if ! timeout -k 5 600 bash -c '
  status() {
    curl -q -sS --connect-timeout 5 --max-time 10 -o /dev/null -w "%{http_code}" "$1"
  }
  until web=$(status "$1/") && [[ $web == 200 ]] &&
        api=$(status "$1/api/meetings") && [[ $api == 401 ]]; do
    sleep 10
  done
' bash "https://$host"; then
  echo "Public checks failed for $host. Check DNS and routing in docs/deployment.md." >&2
  exit 1
fi
echo "Verified URL: https://$host"
