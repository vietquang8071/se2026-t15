#!/usr/bin/env bash
# Exercise the real Compose parser with disposable settings. Mock all runtime calls.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/deploy"
cp deploy/{start.sh,stop.sh,check-llm-timeouts.py} "$tmp/deploy/"
cp compose.{production,quick}.yaml "$tmp/"
sed -e "s/^IMAGE_SHA=.*/IMAGE_SHA=$(printf '%040d' 1)/" \
    -e 's/^DOMAIN=.*/DOMAIN=pending.invalid/' -e 's/=$/=fixture/' .env.production.example > "$tmp/.env.production"
cd "$tmp"
compose_cli=$(command -v docker)
export compose_cli
export PATH="$tmp:$PATH"
cat > docker <<'MOCK'
#!/usr/bin/env bash
echo "$*" >> calls
case "$*" in
  *" config "*) exec env -i HOME="$HOME" PATH="$PATH" "$compose_cli" "$@" ;;
  *" logs "*) echo '| https://bad.trycloudflare.com.example |'
    if [[ $scenario != missing ]]; then echo '| https://demo.trycloudflare.com |'; fi ;;
  *" up "*"cloudflared") [[ $scenario != connector ]] ;;
  *" up "*) [[ $scenario != app ]] ;;
  *" stop cloudflared") [[ $scenario != stop ]] ;;
  *" stop -t 120"|*" ps -a") ;;
  *) exit 2 ;;
esac
MOCK
cat > curl <<'MOCK'
#!/usr/bin/env bash
echo "${!#}" >> probes
[[ $scenario != dns && $(wc -l < probes) -gt 1 ]] || exit 6
case "${!#}" in
  https://demo.trycloudflare.com/) echo 200 ;;
  https://demo.trycloudflare.com/api/meetings)
    if [[ $scenario == public_api ]]; then echo 200; else echo 401; fi ;;
  *) exit 2 ;;
esac
MOCK
cat > timeout <<'MOCK'
#!/usr/bin/env bash
[[ $1 == -k && $2 == 5 && $3 == 600 ]] || exit 2
shift 3
exec /usr/bin/timeout 2 "$@"
MOCK
printf '#!/usr/bin/env bash\nif [[ $scenario == dns || $scenario == public_api ]]; then exec /bin/sleep 0.1; fi\n' > sleep
chmod +x docker curl timeout sleep
export scenario
for scenario in success connector app missing dns public_api; do
  : > calls
  : > probes
  rc=0
  bash deploy/start.sh > output 2>&1 || rc=$?
  [[ $(grep -c ' up .*cloudflared$' calls) == 1 ]]
  if [[ $scenario == success ]]; then
    [[ $rc == 0 && $(wc -l < probes) == 3 ]]
    grep -Fxq 'Verified URL: https://demo.trycloudflare.com' output
    grep -Fxq 'DOMAIN=demo.trycloudflare.com' .env.production
  else
    [[ $rc != 0 && $(grep -c 'Verified URL' output) == 0 ]]
    grep -q ' stop cloudflared$' calls
    if [[ $scenario == dns ]]; then [[ $(wc -l < probes) -gt 1 ]]; fi
    if [[ $scenario == public_api ]]; then grep -q '/api/meetings$' probes; fi
  fi
done
for scenario in success stop; do
  : > calls
  rc=0
  bash deploy/stop.sh > output 2>&1 || rc=$?
  [[ $scenario == success && $rc == 0 || $scenario == stop && $rc != 0 ]]
  [[ $(wc -l < calls) == 3 ]]
  sed -n '1p' calls | grep -q ' stop cloudflared$'
  sed -n '2p' calls | grep -q ' stop -t 120$'
  sed -n '3p' calls | grep -q ' ps -a$'
done
: > calls
sed -i 's/^OPENROUTER_API_KEY=.*/OPENROUTER_API_KEY=/' .env.production
if bash deploy/start.sh > output 2>&1; then exit 1; fi
[[ $(grep -c ' up ' calls) == 0 ]]
echo 'DOMAIN=duplicate.invalid' >> .env.production
: > calls
if bash deploy/start.sh > output 2>&1; then exit 1; fi
[[ ! -s calls ]]
echo "Deployment script checks passed"
