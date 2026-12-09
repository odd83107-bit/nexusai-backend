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
MEMORY=${NEXUS_MEMORY:-700m}
DRAIN_SECONDS=90
MIN_FREE_MB=1200

mkdir -p "$STATE" "$CADDY_DIR" "$STATE/caddy-data"
exec 9>/run/nexus-update.lock
flock -n 9 || exit 0

log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
port_of() { [ "$1" = blue ] && echo 8101 || echo 8102; }
healthy() { curl -fsS -m 5 "http://127.0.0.1:$1/health" 2>/dev/null | grep -q '"status":"ok"'; }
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
  cat > "$CADDY_DIR/Caddyfile.new" <<EOF
$1 {
	encode zstd gzip
	handle /deploy/version {
		header Access-Control-Allow-Origin *
		header Cache-Control no-store
		respond "$4 $5"
	}$status_block
	handle {
		# A request that arrives while the backend restarts waits for it instead of failing.
		reverse_proxy 127.0.0.1:$2 {
			lb_try_duration 25s
			lb_try_interval 500ms
		}
	}
}
EOF
  if ! cmp -s "$CADDY_DIR/Caddyfile.new" "$CADDY_DIR/Caddyfile"; then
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

run_backend() { # <colour> <sha>
  local port; port=$(port_of "$1")
  docker rm -f "nexus-$1" >/dev/null 2>&1
  docker run -d --name "nexus-$1" --restart unless-stopped --network host --init \
    --memory "$MEMORY" --memory-swap "$MEMORY" --log-opt max-size=10m --log-opt max-file=2 \
    --env-file "$ENV_FILE" -e PORT="$port" "nexus-backend:$2" \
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
fi

LATEST=$(curl -fsS -m 20 -H 'Accept: application/vnd.github.sha' "https://api.github.com/repos/$REPO/commits/main") || exit 0
[[ "$LATEST" =~ ^[0-9a-f]{40}$ ]] || exit 0
[ "$LATEST" = "$LIVE_SHA" ] && exit 0
[ -f "$STATE/failed" ] && [ "$(cat "$STATE/failed")" = "$LATEST" ] && exit 0

log "new commit $LATEST (running: ${LIVE_SHA:-nothing})"
if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then
  docker builder prune -af >/dev/null 2>&1
  if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then log "only $(free_mb) MB free on disk, not building"; exit 1; fi
fi

rm -rf "$SRC" && mkdir -p "$SRC"
if ! curl -fsSL -m 120 "https://codeload.github.com/$REPO/tar.gz/$LATEST" | tar xz -C "$SRC" --strip-components=1; then
  log "download of $LATEST failed"; exit 1
fi
STARTED=$(date +%s)
if ! docker build -q -t "nexus-backend:$LATEST" "$SRC" >> "$LOG" 2>&1; then
  log "BUILD FAILED for $LATEST, still running ${LIVE_SHA:-nothing}"
  echo "$LATEST" > "$STATE/failed"; exit 1
fi
log "built in $(( $(date +%s) - STARTED ))s, $(free_mb) MB free"

NEW_COLOUR=blue; [ "$LIVE_COLOUR" = blue ] && NEW_COLOUR=green
NEW_PORT=$(port_of "$NEW_COLOUR")
run_backend "$NEW_COLOUR" "$LATEST"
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

NOW=$(date -u +%FT%TZ)
OLD_PORT=""; [ -n "$LIVE_COLOUR" ] && OLD_PORT=$(port_of "$LIVE_COLOUR")
write_caddy "$HOST" "$NEW_PORT" "$OLD_PORT" "$LATEST" "$NOW"
ensure_caddy reload
ensure_caddy
echo "$NEW_COLOUR $LATEST $NOW" > "$STATE/live"
log "LIVE: $LATEST on $NEW_COLOUR (port $NEW_PORT)"

if [ -n "$LIVE_COLOUR" ]; then
  sleep "$DRAIN_SECONDS"
  write_caddy "$HOST" "$NEW_PORT" "" "$LATEST" "$NOW" && ensure_caddy reload
  docker rm -f "nexus-$LIVE_COLOUR" >/dev/null 2>&1
  log "old version on $LIVE_COLOUR stopped"
fi
docker image prune -af >/dev/null 2>&1
docker builder prune -f >/dev/null 2>&1

# The updater updates itself too, but only with a script that at least parses.
if [ -f "$SRC/deploy/update.sh" ] && bash -n "$SRC/deploy/update.sh" && ! cmp -s "$SRC/deploy/update.sh" /opt/nexus/update.sh; then
  install -m 755 "$SRC/deploy/update.sh" /opt/nexus/update.sh.new && mv /opt/nexus/update.sh.new /opt/nexus/update.sh
  log "updater replaced with the version from $LATEST"
fi
rm -rf "$SRC"
log "done, $(free_mb) MB free on disk"
