#!/bin/bash
# Keeps the Tel Aviv server's backend on the latest commit of main. Run by nexus-update.timer every few minutes.
#
# Two slots, blue (port 8101) and green (port 8102), both bound to 127.0.0.1. A new commit is built and started
# in the free slot; only after its /health answers does Caddy switch to it, and the old slot stays up for a short
# drain so searches already in flight can still be polled. A build that fails its health check is thrown away,
# the old version keeps serving, and the commit is not retried.
#
# Every run also repairs the surroundings: Caddy running, the hostname matching the server's public address
# (<ip-with-dashes>.sslip.io), the live backend container running.
set -uo pipefail

REPO=odd83107-bit/nexusai-backend
STATE=/var/lib/nexus
CADDY_DIR=/etc/nexus/caddy
ENV_FILE=/etc/nexus/backend.env
LOG=/var/log/nexus-deploy.log
SRC=/opt/nexus/src
# Limits follow the machine: they rise by themselves when the instance is resized (t3.small 2 GB -> t3.large 8 GB).
TOTAL_MB=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
if   [ "$TOTAL_MB" -ge 7000 ]; then DEFAULT_MEMORY=3200m; KEEP_WARM=""   # search by photo (fashion model) needs ~0.6 GB more; no second warm copy of it
elif [ "$TOTAL_MB" -ge 3500 ]; then DEFAULT_MEMORY=1200m; KEEP_WARM=""
else                                DEFAULT_MEMORY=700m;  KEEP_WARM=""; fi
MEMORY=${NEXUS_MEMORY:-$DEFAULT_MEMORY}
DRAIN_SECONDS=45
# Per-address limit for search-like calls (guard.py); other calls get ten times as many.
RATE_LIMIT_PER_MIN=300
# bcrypt of the admin key (the key itself is not in the repository). Guards everything under /data/ except the catalogue.
ADMIN_HASH='$2b$12$XAqN6Xirr36uOxUfkql9R.ZmfCzJP1U6g58TIY//y1EEzSbbkiGK.'
MIN_FREE_MB=700   # a code-only build adds ~100 MB of layers (Chromium and pip layers are reused, see the Dockerfile)

mkdir -p "$STATE" "$CADDY_DIR" "$STATE/caddy-data"
exec 9>/run/nexus-update.lock
flock -n 9 || exit 0

log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
port_of() { [ "$1" = blue ] && echo 8101 || echo 8102; }
healthy() { curl -fsS -m 5 "http://127.0.0.1:$1/health" 2>/dev/null | grep -q '"status":"ok"'; }
products() { curl -fsS -m 5 "http://127.0.0.1:$1/catalog/stats" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["products"])' 2>/dev/null || echo 0; }
free_mb() { df -m --output=avail / | tail -1 | tr -d ' '; }

public_host() {
  local token ip
  token=$(curl -fsS -m 3 -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60') || return 1
  ip=$(curl -fsS -m 3 -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/public-ipv4) || return 1
  echo "${ip//./-}.sslip.io"
}

# write_caddy <host> <live port> <old port or ""> <sha> <deployed at>
write_caddy() {
  local status_block=""
  if [ -n "$3" ]; then
    # While the old slot drains, a search the new slot does not know is looked up in the old one.
    status_block="
	handle /amazon/status/* {
		reverse_proxy 127.0.0.1:$2 {
			lb_try_duration 25s
			lb_try_interval 500ms
			@unknown status 404
			handle_response @unknown {
				reverse_proxy 127.0.0.1:$3
			}
		}
	}"
  fi
  # On a large machine the previous version stays running as a warm spare: if the live slot stops answering,
  # Caddy sends visitors to it until the live one is back.
  local warm warm_upstream="" warm_policy=""
  warm=$(cat "$STATE/warm" 2>/dev/null)
  if [[ "$warm" =~ ^810[12]$ ]] && [ "$warm" != "$2" ] && [ -z "$3" ]; then
    warm_upstream=" 127.0.0.1:$warm"
    warm_policy="
			lb_policy first
			fail_duration 10s"
  fi
  cat > "$CADDY_DIR/Caddyfile.new" <<EOF
{
	servers {
		timeouts {
			read_header 10s
			read_body 60s
			idle 2m
		}
	}
}
$1 {
	encode zstd gzip
	# The largest thing a visitor sends is a photo for image search.
	request_body {
		max_size 12MB
	}
	header -Server
	handle /deploy/version {
		header Access-Control-Allow-Origin *
		header Cache-Control no-store
		respond "$4 $5"
	}
	# Files this server publishes itself. The merged catalogue is public (other backends load it);
	# the status page, the shopper's report and the rest need the admin key (user "admin").
	handle /data/catalog/* {
		header Access-Control-Allow-Origin *
		uri strip_prefix /data
		reverse_proxy 127.0.0.1:8200
	}
	# A summary without anything sensitive (round time, new-store queue, each store's last result): no key.
	handle /data/public/* {
		header Access-Control-Allow-Origin *
		header Cache-Control no-store
		uri strip_prefix /data
		reverse_proxy 127.0.0.1:8200
	}
	handle /data/* {
		basic_auth {
			admin $ADMIN_HASH
		}
		header Cache-Control no-store
		uri strip_prefix /data
		reverse_proxy 127.0.0.1:8200
	}$status_block
	handle {
		# A request that arrives while the backend restarts waits for it instead of failing.
		reverse_proxy 127.0.0.1:$2$warm_upstream {$warm_policy
			lb_try_duration 25s
			lb_try_interval 500ms
		}
	}
}
EOF
  if ! cmp -s "$CADDY_DIR/Caddyfile.new" "$CADDY_DIR/Caddyfile"; then
    # A configuration Caddy rejects is never installed: the site keeps running on the previous one.
    if [ "$(docker inspect -f '{{.State.Running}}' nexus-caddy 2>/dev/null)" = true ]        && ! docker exec nexus-caddy caddy validate --config /etc/caddy/Caddyfile.new --adapter caddyfile >/dev/null 2>&1; then
      log "new Caddyfile REJECTED by caddy validate, keeping the current one"
      mv "$CADDY_DIR/Caddyfile.new" "$CADDY_DIR/Caddyfile.rejected"
      return 1
    fi
    mv "$CADDY_DIR/Caddyfile.new" "$CADDY_DIR/Caddyfile"
    return 0
  fi
  rm -f "$CADDY_DIR/Caddyfile.new"
  return 1
}

ensure_caddy() { # $1 = "reload" when the Caddyfile changed
  if [ "$(docker inspect -f '{{.State.Running}}' nexus-caddy 2>/dev/null)" != true ]; then
    docker rm -f nexus-caddy >/dev/null 2>&1
    docker run -d --name nexus-caddy --restart unless-stopped --network host --memory 128m \
      --log-opt max-size=5m --log-opt max-file=2 \
      -v "$CADDY_DIR":/etc/caddy -v "$STATE/caddy-data":/data caddy:2-alpine >/dev/null \
      && log "caddy started" || log "caddy FAILED to start"
  elif [ "${1:-}" = reload ]; then
    docker exec nexus-caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 \
      && log "caddy reloaded" || { docker restart nexus-caddy >/dev/null; log "caddy restarted (reload failed)"; }
  fi
}

ensure_files() { # the small local file server behind /data/ (see jobs.sh)
  mkdir -p "$STATE/pub"
  [ "$(docker inspect -f '{{.State.Running}}' nexus-files 2>/dev/null)" = true ] && return 0
  docker rm -f nexus-files >/dev/null 2>&1
  docker run -d --name nexus-files --restart unless-stopped --network host --memory 64m     --log-opt max-size=2m --log-opt max-file=1 -v "$STATE/pub":/srv:ro caddy:2-alpine     caddy file-server --root /srv --listen 127.0.0.1:8200 >/dev/null     && log "file server started" || log "file server FAILED to start"
}

ensure_jobs() { # <sha>: the merge and monitor timers always run the jobs.sh of the deployed commit
  [ "$(cat "$STATE/jobs.sha" 2>/dev/null)" = "$1" ] && return 0
  if docker run --rm "nexus-backend:$1" cat /app/deploy/jobs.sh > /opt/nexus/jobs.sh.new 2>/dev/null      && [ -s /opt/nexus/jobs.sh.new ] && bash -n /opt/nexus/jobs.sh.new; then
    chmod 755 /opt/nexus/jobs.sh.new && mv /opt/nexus/jobs.sh.new /opt/nexus/jobs.sh
    /opt/nexus/jobs.sh install && log "jobs.sh installed from $1"
  else
    rm -f /opt/nexus/jobs.sh.new
  fi
  echo "$1" > "$STATE/jobs.sha"
}

run_backend() { # <colour> <sha>
  local port; port=$(port_of "$1")
  mkdir -p "$STATE/grocery"   # the grocery price database, written by jobs.sh grocery
  # Settings that are not secret travel with the code (deploy/public.env, only NAME=value lines are taken);
  # runtime.env holds values the server refreshes itself (exchange rates, jobs.sh fx). The root-only file wins.
  docker run --rm --network none "nexus-backend:$2" cat /app/deploy/public.env 2>/dev/null | tr -d '\r' \
    | grep -E '^[A-Z][A-Z0-9_]*=' > "$STATE/public.env.new"; mv -f "$STATE/public.env.new" "$STATE/public.env"
  [ -f "$STATE/runtime.env" ] || : > "$STATE/runtime.env"
  mkdir -p "$STATE/image_cache"   # the photo model (372 MB) is downloaded once, not at every deploy
  docker rm -f "nexus-$1" >/dev/null 2>&1
  docker run -d --name "nexus-$1" --restart unless-stopped --network host --init \
    --cpu-shares "${3:-4096}" --memory "$MEMORY" --memory-swap "$MEMORY" --log-opt max-size=10m --log-opt max-file=2 \
    --cap-drop ALL --security-opt no-new-privileges \
    -v "$STATE/grocery":/grocery:ro -e GROCERY_DB=/grocery/grocery.db \
    -v "$STATE/image_cache":/image_cache -e IMAGE_SEARCH_CACHE=/image_cache -e GIT_SHA="$2" \
    --env-file "$STATE/public.env" --env-file "$STATE/runtime.env" --env-file "$ENV_FILE" -e PORT="$port" -e RATE_LIMIT_PER_MIN="$RATE_LIMIT_PER_MIN" "nexus-backend:$2" \
    python -m uvicorn server:app --host 127.0.0.1 --port "$port" >/dev/null
}

LIVE_COLOUR=""; LIVE_SHA=""; LIVE_AT=""
[ -f "$STATE/live" ] && read -r LIVE_COLOUR LIVE_SHA LIVE_AT < "$STATE/live"

HOST=$(public_host) || { log "cannot read the public address"; exit 1; }

# Repair: live container gone (not merely restarting) -> start it again from its image.
if [ -n "$LIVE_COLOUR" ] && ! docker inspect "nexus-$LIVE_COLOUR" >/dev/null 2>&1; then
  log "live container nexus-$LIVE_COLOUR missing, starting it again"
  run_backend "$LIVE_COLOUR" "$LIVE_SHA"
fi
if [ -n "$LIVE_COLOUR" ]; then
  write_caddy "$HOST" "$(port_of "$LIVE_COLOUR")" "" "$LIVE_SHA" "$LIVE_AT" && { log "hostname is $HOST"; ensure_caddy reload; }
  ensure_caddy
  ensure_files
  ensure_jobs "$LIVE_SHA"
fi

# A change in the backend's environment file restarts the backend through the same two-slot switch.
[ -f "$STATE/runtime.env" ] || : > "$STATE/runtime.env"
ENV_SUM=$(cat "$ENV_FILE" "$STATE/runtime.env" | md5sum | cut -d' ' -f1)
[ -f "$STATE/env.sum" ] || echo "$ENV_SUM" > "$STATE/env.sum"
ENV_CHANGED=""; [ "$ENV_SUM" != "$(cat "$STATE/env.sum")" ] && ENV_CHANGED=1

LATEST=$(curl -fsS -m 20 -H 'Accept: application/vnd.github.sha' "https://api.github.com/repos/$REPO/commits/main") || exit 0
[[ "$LATEST" =~ ^[0-9a-f]{40}$ ]] || exit 0
[ "$LATEST" = "$LIVE_SHA" ] && [ -z "$ENV_CHANGED" ] && exit 0
[ -f "$STATE/failed" ] && [ "$(cat "$STATE/failed")" = "$LATEST" ] && exit 0

if [ "$LATEST" = "$LIVE_SHA" ]; then log "environment file changed, restarting $LATEST"; else log "new commit $LATEST (running: ${LIVE_SHA:-nothing})"; fi
if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then
  # Free what is safe to free before giving up: build cache, images no container uses, stopped containers,
  # package-manager cache and old journal.
  docker builder prune -af >/dev/null 2>&1
  docker container prune -f >/dev/null 2>&1
  docker image prune -af >/dev/null 2>&1
  dnf clean all >/dev/null 2>&1; journalctl --vacuum-size=40M >/dev/null 2>&1
  if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then log "only $(free_mb) MB free on disk, not building"; exit 1; fi
  log "freed disk before building: $(free_mb) MB free"
fi

rm -rf "$SRC" && mkdir -p "$SRC"
if docker image inspect "nexus-backend:$LATEST" >/dev/null 2>&1; then
  :   # same commit, already built
elif ! curl -fsSL -m 120 "https://codeload.github.com/$REPO/tar.gz/$LATEST" | tar xz -C "$SRC" --strip-components=1; then
  log "download of $LATEST failed"; exit 1
fi
STARTED=$(date +%s)
if docker image inspect "nexus-backend:$LATEST" >/dev/null 2>&1; then
  :
elif ! docker build -q -t "nexus-backend:$LATEST" "$SRC" >> "$LOG" 2>&1; then
  log "BUILD FAILED for $LATEST, still running ${LIVE_SHA:-nothing}; $(free_mb) MB free"
  docker builder prune -af >/dev/null 2>&1; docker image prune -f >/dev/null 2>&1   # what a half-built image left behind
  echo "$LATEST" > "$STATE/failed"; exit 1
fi
log "built in $(( $(date +%s) - STARTED ))s, $(free_mb) MB free"

NEW_COLOUR=blue; [ "$LIVE_COLOUR" = blue ] && NEW_COLOUR=green
rm -f "$STATE/warm"   # the spare slot, if any, is the one the new version is about to use
NEW_PORT=$(port_of "$NEW_COLOUR")
# The new version loads its catalogue at a low CPU weight, so the live one keeps answering shoppers meanwhile
# (11 Dec: searches of 25-58 s while a deploy, the crawl round and the grocery refresh shared two cores).
run_backend "$NEW_COLOUR" "$LATEST" 512
OK=""
for _ in $(seq 1 60); do
  sleep 3
  if healthy "$NEW_PORT"; then OK=1; break; fi
done
if [ -z "$OK" ]; then
  log "HEALTH CHECK FAILED for $LATEST, still running ${LIVE_SHA:-nothing}. Last lines of its log:"
  docker logs --tail 15 "nexus-$NEW_COLOUR" >> "$LOG" 2>&1
  docker rm -f "nexus-$NEW_COLOUR" >/dev/null 2>&1
  docker rmi "nexus-backend:$LATEST" >/dev/null 2>&1
  echo "$LATEST" > "$STATE/failed"; exit 1
fi

OLD_PORT=""; [ -n "$LIVE_COLOUR" ] && OLD_PORT=$(port_of "$LIVE_COLOUR")
# A fresh backend starts on the small catalogue bundled in the image and loads the full one a little later.
# Visitors are switched over only once it holds about as many products as the version it replaces.
if [ -n "$OLD_PORT" ]; then
  # The new version must hold at least 80% of what the live one serves. When the live one holds nothing
  # (it is broken), any loaded catalogue is better: wait for one, and switch anyway at the end.
  LIVE_N=$(products "$OLD_PORT")
  WANT=$(( LIVE_N * 8 / 10 )); [ "$WANT" -lt 1 ] && WANT=1
  # 780,000 products load in about 5-6 minutes on two busy cores; the wait is 12 minutes.
  for _ in $(seq 1 144); do
    [ "$(products "$NEW_PORT")" -ge "$WANT" ] && break
    sleep 5
  done
  HAVE=$(products "$NEW_PORT")
  if [ "$HAVE" -lt "$WANT" ] && [ "$LIVE_N" -gt 0 ]; then
    # Never hand visitors a version that holds a fraction of the catalogue: the old one keeps serving.
    log "CATALOGUE NOT LOADED in $LATEST after 12 minutes ($HAVE products, the running version has $(products "$OLD_PORT")); still running $LIVE_SHA"
    docker logs --tail 15 "nexus-$NEW_COLOUR" >> "$LOG" 2>&1
    docker rm -f "nexus-$NEW_COLOUR" >/dev/null 2>&1
    echo "$LATEST" > "$STATE/failed"; exit 1
  fi
  log "catalogue in the new version: $HAVE products (the running version has $(products "$OLD_PORT"))"
fi
NOW=$(date -u +%FT%TZ)
write_caddy "$HOST" "$NEW_PORT" "$OLD_PORT" "$LATEST" "$NOW"
ensure_caddy reload
ensure_caddy
echo "$NEW_COLOUR $LATEST $NOW" > "$STATE/live"
echo "$ENV_SUM" > "$STATE/env.sum"
log "LIVE: $LATEST on $NEW_COLOUR (port $NEW_PORT)"
docker update --cpu-shares 4096 "nexus-$NEW_COLOUR" >/dev/null 2>&1 || log "could not raise the CPU weight of nexus-$NEW_COLOUR"

if [ -n "$LIVE_COLOUR" ]; then
  sleep "$DRAIN_SECONDS"
  if [ -n "$KEEP_WARM" ]; then
    echo "$OLD_PORT" > "$STATE/warm"
    log "old version on $LIVE_COLOUR kept running as a warm spare"
  else
    docker rm -f "nexus-$LIVE_COLOUR" >/dev/null 2>&1
    log "old version on $LIVE_COLOUR stopped"
  fi
  write_caddy "$HOST" "$NEW_PORT" "" "$LATEST" "$NOW" && ensure_caddy reload
fi
# The disk is 50 GB now: the previous images stay two days (a roll-back needs no rebuild) and the build cache a
# week (builds reuse the pip and Chromium layers). Below 5 GB free everything unused goes, as before.
if [ "$(free_mb)" -lt 5000 ]; then
  docker image prune -af >/dev/null 2>&1; docker builder prune -af >/dev/null 2>&1
else
  docker image prune -af --filter until=48h >/dev/null 2>&1; docker builder prune -af --filter until=168h >/dev/null 2>&1
fi
ensure_files
ensure_jobs "$LATEST"

# The updater updates itself too, but only with a script that at least parses.
if [ -f "$SRC/deploy/update.sh" ] && bash -n "$SRC/deploy/update.sh" && ! cmp -s "$SRC/deploy/update.sh" /opt/nexus/update.sh; then
  install -m 755 "$SRC/deploy/update.sh" /opt/nexus/update.sh.new && mv /opt/nexus/update.sh.new /opt/nexus/update.sh
  log "updater replaced with the version from $LATEST"
fi
rm -rf "$SRC"
log "done, $(free_mb) MB free on disk"
