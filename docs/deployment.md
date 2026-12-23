# DEP-01 · Single Ubuntu host

Use an amd64 Linux host with Docker Engine, BuildKit, Compose v2.24.4+
(including override tags), Bash, OpenSSL and curl. Run commands from the
checkout root as a trusted Docker operator. Choose one ingress mode.

- **Direct HTTPS** uses `compose.production.yaml`. Point DNS at the host,
  allow inbound TCP 80 and 443 and put Caddy directly on the edge. Caddy
  persists ACME material in its own volumes.
- **Quick Tunnel** also loads [compose.quick.yaml](../compose.quick.yaml).
  The override removes all published ports. Its optional `quick` profile
  enables cloudflared. No domain purchase, DNS setup, account, tunnel
  token or inbound firewall rule is needed. Use this mode for temporary
  demonstrations with synthetic data. Anyone with the URL can reach the
  sign-in page and Cloudflare terminates TLS.

Allow outbound DNS and HTTPS for GHCR, providers and certificates or
tunnel registration. Quick mode also needs outbound tunnel connectivity
on UDP or TCP 7844. Reserve 172.29.91.0/28 for the Caddy to API network
and 172.29.91.16/28 for Quick mode. If either overlaps a host route,
update its subnet, dynamic range, static IP and matching trusted /32
together. Protect host disks, Docker access, backups and logs.

## Release and credentials

The [publish workflow](../.github/workflows/publish-images.yml) must exist
on the default branch. A successful CI push run on main triggers checkout
of that run's full SHA, four amd64 builds and the isolated smoke test.
Only then does the job authenticate with GITHUB_TOKEN and push
ghcr.io/vietquang8071/se2026-t15-{web,api,audio,llm} with the full SHA.
Each push publishes only the `linux/amd64` manifest. The image index and
attached provenance attestations are omitted from GHCR.
There is no automatic deployment. Follow [release rules](../CONTRIBUTING.md).
Require trusted main changes and allow Actions package writes for this repo.
Existing GHCR packages may be private or public. Grant this repository
Actions write access to each package. Anyone can pull public images.
The workflow accepts HTTP 404 for new packages, which default to private.
It logs each package name, HTTP status and visibility, and stops before
pushing on unexpected statuses, invalid metadata or unsupported visibility.
It never changes visibility or deletes packages. Verify the intended
visibility in Packages settings after publishing.
A push can fail midway. Deploy only a complete, successful run and record
the image digests. Tags can be overwritten by reruns.

On the VM use a dedicated account with read access to all four packages,
a classic PAT with read:packages and a Docker credential helper. Use a clean
shell without exported settings overriding the env file.

```bash
set -euo pipefail
umask 077
read -rp 'GHCR account: ' gh_user
read -rsp 'GHCR read token: ' gh_pat
printf '\n'
printf '%s' "$gh_pat" | docker login ghcr.io -u "$gh_user" --password-stdin
unset gh_pat
test -f .env.production || cp .env.production.example .env.production
chmod 600 .env.production
${EDITOR:-vi} .env.production
```

For direct HTTPS set DOMAIN to the lowercase public hostname without
scheme, path or port. For Quick mode start with `DOMAIN=pending.invalid`.
Unset any exported DOMAIN so the env file takes effect.
Use the published 40-character IMAGE_SHA and the matching release checkout.
Generate five independent values with `openssl rand -hex 32`. Database
passwords are interpolated into URLs so keep them hex. Changing the file
alone does not rotate initialized PostgreSQL passwords. Coordinate database
role changes and client config during maintenance. Supply AssemblyAI and
OpenRouter credentials and an approved OpenRouter model. Quote literal
provider keys with single quotes in Compose env syntax. Only Audio and LLM
receive their respective provider keys. Keep the pilot code private.
Never commit the real file or share rendered Compose output.

## LLM configuration

Select the model and settings together in `.env.production`. The template
leaves the model blank for explicit approval. Its generation settings match
the [LLM-06.3.3 backend handoff](llm-06/report/llm-06.3.3.md#backend-handoff)
for `deepseek/deepseek-v4.1-flash-1017` with strict `json_schema`, reasoning
`none`, temperature 0, required parameters, 32,768 output tokens per group
and 524,288 context tokens. Confirm upstream routing, fallback and cost
controls separately. These settings alone do not reproduce the evaluation.
For a model with no reasoning override or confirmed context size, remove
the corresponding variable entirely. Empty strings fail validation.
Existing env files without the new keys retain the service defaults.

The reference allows 180 seconds per provider call within 300 seconds
shared by both sequential groups. The [API client](../apps/api/src/extraction/llm-client.ts)
now defaults to 315,000 ms, superseding the report's historical 190 seconds.
Keep headroom for transport and completion notification. The
[worker lease](../apps/api/src/extraction/extraction-execution.service.ts)
adds 30 seconds to the client timeout, giving 345 seconds here. Even the
600,000 ms client maximum gives a 630-second lease within the 900-second
recovery window from first claim. Later retries share that window.
Three full attempts are not guaranteed.

Before each startup or change, use the selected mode's `dc` function and
pipe the rendered configuration directly to the Python 3 check below.
Compose alone does not compare deadlines. Drain active extraction jobs
before changing settings. Apply changes with
`dc up -d --no-build --wait --wait-timeout 300 api llm` after validation.
This recreates changed containers using the existing images.

## Quick Tunnel startup

Use the same protected env file and GHCR login above. Always include the
override in Quick mode, even with the connector stopped. If switching from
direct mode, first run `docker compose --env-file .env.production -f compose.production.yaml down`
to remove existing port bindings. Keep the named volumes.

Define the following functions in Bash. The base function leaves the
connector profile inactive so maintenance and restores cannot start it.
The second function explicitly enables the connector.

```bash
dc() { docker compose --env-file .env.production -f compose.production.yaml -f compose.quick.yaml "$@"; }
quick() { dc --profile quick "$@"; }
unset DOMAIN
quick config -q
dc config --format json | python3 deploy/check-llm-timeouts.py
quick pull
quick up -d --no-deps cloudflared
quick logs --tail 40 cloudflared
```

Starting cloudflared requests a public URL. Wait for the new
`https://…trycloudflare.com` line. Repeat the logs command if needed.
A temporary origin error before the app starts is expected. Copy only the
exact hostname from this run. The following commands validate its format,
update the env file and start the app with the connector left running.

```bash
read -rp 'Current Quick hostname without https://: ' host
[[ "$host" =~ ^[a-z0-9-]+\.trycloudflare\.com$ ]] || exit 1
sed -i "s/^DOMAIN=.*/DOMAIN=$host/" .env.production
grep -Fxq "DOMAIN=$host" .env.production
dc up -d --no-build --wait --wait-timeout 300
quick ps -a
curl -fsS "https://$host/" -o /dev/null
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$host/api/meetings")" = 401
```

Caddy accepts only requests from the dedicated connector IP with the
configured Host, HTTPS forwarding indicator and Cloudflare visitor IP.
It replaces forwarded client addresses using
[CF-Connecting-IP](https://developers.cloudflare.com/fundamentals/reference/http-headers/).
The API trusts only Caddy, checks writes against the exact HTTPS origin
and issues Secure, HttpOnly, SameSite=Lax host-only cookies. No CORS
exception is needed. The Web client uses same-origin paths.

### Restarts, upgrades and moving hosts

- Stop public access with `quick stop cloudflared`. To remove the entire
  stack while retaining data use `quick down`. Use this before switching
  back to direct mode, then set the DNS hostname and use the direct commands.
- The connector deliberately has no automatic restart. After a host reboot,
  connector exit, or intentional URL rotation, run
  `quick up -d --no-deps --force-recreate cloudflared` and inspect
  `quick logs --tail 40 cloudflared`. Repeat the hostname and app startup
  block above. A new hostname recreates API and Caddy from existing images.
  A plain restart cannot apply changed environment values. Share the new URL
  and sign in again. Old hosts and stale write origins are rejected.
- For application upgrades keep the Quick definition of `dc`, stop the
  connector and follow the backup and upgrade sequence below. Reconnect
  only after verification. For another Ubuntu host, take a consistent backup,
  stop the old stack, securely transfer the dumps, media and settings, and
  check out the same release. Log in to GHCR on the new host. Set DOMAIN
  to pending.invalid, define the Quick functions, restore with `dc` into
  empty volumes, then start the connector and discover the new hostname.
  No DNS or application image change is required.

### Edge limits

[Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
do not support SSE and return 429 above 200 concurrent in-flight requests.
[Processing status](../apps/web/src/app/_components/meeting/use-processing.ts)
uses polling. Background transcription and extraction remain internal.
Cloudflare publishes a [100 MB upload limit on Free and Pro](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/)
and [general proxy timeouts](https://developers.cloudflare.com/fundamentals/reference/connection-limits/)
of 125 seconds for reads and 30 seconds for writes. These figures are
planning references, not guaranteed Quick Tunnel limits. The App accepts
100,000,000 file bytes and up to 101,000,000 multipart bytes. Multipart
overhead can push a valid file past an edge limit. Prefer files below
95 MB for demos. A 413 requires a smaller request. Slow uploads or long
synchronous operations may return 524. Check meeting and job state before
retrying. Use direct mode for reliable large uploads or long requests.

## Direct HTTPS startup and upgrades

For upgrades in either mode first pull the new images, drain uploads and jobs, stop writers
and take the backup below using the old release. Keep its SHA, manifests
and protected settings. Use the same project name and volume locations
across upgrades. Allow downtime and serialize operations.
The following commands are **direct mode only**.

```bash
dc() { docker compose --env-file .env.production -f compose.production.yaml "$@"; }
dc config -q
dc config --format json | python3 deploy/check-llm-timeouts.py
dc pull
dc up -d --wait --wait-timeout 300
dc ps -a
dc logs --tail 30 migrate-api migrate-audio
read -rp 'Public hostname: ' host
curl -fsS "https://$host/" -o /dev/null
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$host/api/meetings")" = 401
```

Each migration job waits for its own PostgreSQL server and applies committed
Prisma migrations once per invocation. Expect both to exit 0. Failure blocks
the dependent service. Inspect logs and migration history before retrying.
Never use reset, db push, or down -v on production. Keep one Audio instance
per database and media volume. Health probes do not call providers. Monitor
free space, failed jobs, health and certificate renewal. Docker restarts
exited long-running containers. An unhealthy process may need intervention,
especially Audio after loss of its database session lock. After database
recovery run `dc restart audio` and recheck health.

## Consistent backup

Run under Bash with the selected mode’s dc function and `set -euo pipefail`. Drain work
first. Use a protected encrypted backup mount outside the checkout. Keep
both PostgreSQL 17 dumps and the media archive together. Retain encrypted
copies off-host under the meeting retention policy and test restores.

```bash
umask 077
backup="/mnt/backups/minutes-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$backup"
dc stop -t 120 caddy web api audio llm
dc exec -T app-db pg_dump -U minutes -Fc minutes > "$backup/app.dump"
dc exec -T audio-db pg_dump -U audio -Fc audio > "$backup/audio.dump"
dc run --rm --no-deps -T audio tar -C /data/audio -cf - . > "$backup/media.tar"
dc exec -T app-db pg_restore -l < "$backup/app.dump" >/dev/null
dc exec -T audio-db pg_restore -l < "$backup/audio.dump" >/dev/null
tar -tf "$backup/media.tar" >/dev/null
(cd "$backup" && sha256sum app.dump audio.dump media.tar > SHA256SUMS)
```

Resume with the start commands unless continuing maintenance. Back up
settings and Caddy key material separately with restricted access or allow
certificate reissuance on recovery.

## Recovery and rollback

Restore into fresh empty volumes on an isolated replacement VM with the
matching version and settings. Keep ingress closed and prevent provider
traffic during drills. Set `backup` to the trusted restored backup directory.

```bash
(cd "$backup" && sha256sum -c SHA256SUMS)
dc pull
dc up -d --wait app-db audio-db
dc exec -T app-db pg_restore --exit-on-error --single-transaction -U minutes -d minutes < "$backup/app.dump"
dc exec -T audio-db pg_restore --exit-on-error --single-transaction -U audio -d audio < "$backup/audio.dump"
dc run --rm --no-deps -T audio tar -C /data/audio -xf - < "$backup/media.tar"
dc up -d --wait --wait-timeout 300
dc ps -a
```

Check migration status, known meeting ownership and media playback before
switching traffic. Restoring a snapshot loses later writes. Obtain approval
before replacing data. For a schema-compatible rollback, stop writers as
above, restore the previous checkout and settings including IMAGE_SHA,
then repeat start and verification. Prisma deploy does not reverse migrations.
If either schema or media layout is incompatible, keep traffic closed and
use a reviewed forward fix or recover the matching backup on a fresh VM.

## Local verification

Use the build commands in the publish workflow followed by
`bash deploy/smoke.sh`. Builds require registry access and Google Fonts.
The smoke test uses disposable volumes, fake keys, localhost TLS on
127.0.0.1 port 18443 and no provider requests. Run on a separate Docker host
from production because the proxy subnet is fixed. It checks migration
records, media and database persistence across recreation, service restarts,
Web, unauthorized API reads, origin rejection and secure cookie issuance.


For focused Quick mode verification run `bash deploy/smoke.sh quick` with
Python 3 and the same local images. This substitutes an HTTP test client
for cloudflared, checks zero host bindings, rotates two synthetic hostnames
with builds disabled and verifies proxy isolation, authentication, origin
checks and throttling identity. It never requests a public URL.
