#!/bin/bash
# The Tel Aviv server's own scheduled jobs, so nothing depends on GitHub's scheduler:
#   jobs.sh install   write the systemd timers (update.sh runs this after every deploy)
#   jobs.sh merge     merge the crawl into the catalogue and publish it for the backend   (every 30 minutes)
#   jobs.sh monitor   run the automatic shopper and publish its report                     (hourly)
#   jobs.sh status    write a small status page
#
# Everything published lands in /var/lib/nexus/pub, served on 127.0.0.1:8200 and, through Caddy, at
#   https://<server>/data/catalog/catalog.db.gz        the merged catalogue (the backend reads the local address)
#   https://<server>/data/monitor/reports/latest.md    the shopper's report
#   https://<server>/data/status/status.txt            disk, memory, timers, last lines of the logs
# The merge and the shopper run inside the live backend's image, so they always use the deployed code.
# No GitHub token is involved: the server only reads from GitHub.
set -uo pipefail

REPO=odd83107-bit/nexusai-backend
STATE=/var/lib/nexus
PUB=$STATE/pub
WORK=$STATE/catalog
ENV_FILE=/etc/nexus/backend.env
LOG=/var/log/nexus-jobs.log
IL_DB=/home/ec2-user/il_catalog.db
IL_URL=http://127.0.0.1:8000/catalog/il.db
LOCAL_CATALOG_URL=http://127.0.0.1:8200/catalog/catalog.db.gz
MIN_FREE_MB=1000
MAX_ROW_AGE_HOURS=24   # a store whose newest row is older than this leaves the served catalogue

log() { echo "$(date -u +%FT%TZ) [$JOB] $*" >> "$LOG"; }
free_mb() { df -m --output=avail / | tail -1 | tr -d ' '; }
count() { python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(*) FROM products").fetchone()[0])' "$1" 2>/dev/null || echo 0; }
live_image() {
  local colour sha at
  read -r colour sha at < "$STATE/live" || return 1
  docker image inspect "nexus-backend:$sha" >/dev/null 2>&1 || return 1
  echo "nexus-backend:$sha"
}

install_timers() {
  local self=/opt/nexus/jobs.sh
  cat > /etc/systemd/system/nexus-merge.service <<EOF
[Unit]
Description=Merge the crawl into the catalogue and publish it
After=docker.service

[Service]
Type=oneshot
ExecStart=$self merge
TimeoutStartSec=1500
Nice=10
EOF
  cat > /etc/systemd/system/nexus-merge.timer <<'EOF'
[Unit]
Description=Refresh the catalogue every 30 minutes

[Timer]
OnBootSec=4min
OnUnitInactiveSec=30min

[Install]
WantedBy=timers.target
EOF
  cat > /etc/systemd/system/nexus-monitor.service <<EOF
[Unit]
Description=The automatic shopper: search the live site like a customer
After=docker.service

[Service]
Type=oneshot
ExecStart=$self monitor
TimeoutStartSec=900
Nice=10
EOF
  cat > /etc/systemd/system/nexus-monitor.timer <<'EOF'
[Unit]
Description=Run the automatic shopper every hour

[Timer]
OnCalendar=*:17
Persistent=true

[Install]
WantedBy=timers.target
EOF
  systemctl daemon-reload
  systemctl enable --now nexus-merge.timer nexus-monitor.timer >/dev/null 2>&1
  log "timers installed"
}

status() {
  mkdir -p "$PUB/status"
  {
    echo "written $(date -u +%FT%TZ)"
    echo "live $(cat "$STATE/live" 2>/dev/null)"
    echo "last merge $(cat "$STATE/merge.done" 2>/dev/null)"
    echo "catalogue file $(stat -c '%s bytes, %y' "$PUB/catalog/catalog.db.gz" 2>/dev/null)"
    echo "crawl db $(stat -c '%s bytes, %y' "$IL_DB" 2>/dev/null); crawls running: $(pgrep -fc catalog.crawl)"
    echo; df -m / ; echo; free -m
    echo; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' 2>/dev/null
    echo; du -sm /var/lib/docker "$STATE" 2>/dev/null
    echo; systemctl list-timers --no-pager 2>/dev/null | grep -E 'NEXT|nexus|ilcrawl'
    echo; echo "== jobs log"; tail -40 "$LOG" 2>/dev/null
    echo; echo "== deploy log"; grep -E '^20[0-9-]+T' /var/log/nexus-deploy.log 2>/dev/null | tail -15
    echo; echo "== crawl log (start and end lines)"; grep -aiE 'start|finish|done|total|elapsed|crawl took' /home/ec2-user/il_crawl.log 2>/dev/null | tail -12
    echo; echo "== stores not saved in the last crawl rounds"; grep -a 'KEPT OLD\|partial' /home/ec2-user/il_crawl.log 2>/dev/null | tail -25 | cut -c1-200
    echo; echo "== newest row per store, oldest first (served catalogue)"
    python3 - "$WORK/catalog.db" <<'PY' 2>&1 | head -12
import sqlite3, sys, time
for s, n, m in sqlite3.connect(sys.argv[1]).execute("SELECT store, COUNT(*), MAX(updated_at) FROM products GROUP BY store ORDER BY MAX(updated_at) LIMIT 12"):
    print("%-22s %7d rows  newest %5.1fh old" % (s, n, (time.time() - m) / 3600))
PY
    echo; echo "== crawl log (tail)"; tail -8 /home/ec2-user/il_crawl.log 2>/dev/null | cut -c1-200
  } > "$PUB/status/status.txt.tmp" 2>&1
  mv "$PUB/status/status.txt.tmp" "$PUB/status/status.txt"
}

merge() {
  exec 8>/run/nexus-merge.lock
  flock -n 8 || exit 0
  mkdir -p "$WORK" "$PUB/catalog"
  local image key before after il_count started
  image=$(live_image) || { log "no live backend image yet"; return 1; }
  # Work only when the crawl wrote something new or the code (the list of active stores) changed.
  key="$(stat -c %Y "$IL_DB" 2>/dev/null) $image"
  if [ "$key" = "$(cat "$STATE/merge.key" 2>/dev/null)" ] && [ -s "$PUB/catalog/catalog.db.gz" ]; then
    return 0
  fi
  if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then log "only $(free_mb) MB free on disk, not merging"; return 1; fi
  started=$(date +%s)

  # First run: start from the catalogue the backend serves today, so no store loses its rows.
  if [ ! -s "$WORK/catalog.db" ]; then
    if curl -fsSL -m 300 "https://raw.githubusercontent.com/$REPO/catalogue-data/catalog/catalog.db.gz" | gunzip > "$WORK/catalog.db.tmp" \
       && [ "$(count "$WORK/catalog.db.tmp")" -gt 0 ]; then
      mv "$WORK/catalog.db.tmp" "$WORK/catalog.db"
      log "started from the published catalogue: $(count "$WORK/catalog.db") products"
    else
      rm -f "$WORK/catalog.db.tmp"; log "could not fetch the published catalogue to start from"; return 1
    fi
  fi

  # The same copy of the crawl database GitHub used to download, taken through the scraper service.
  if ! curl -fsS -m 300 -o "$WORK/il.db" "$IL_URL"; then rm -f "$WORK/il.db"; log "could not read the crawl database"; return 1; fi
  il_count=$(count "$WORK/il.db")
  if [ "$il_count" -eq 0 ]; then rm -f "$WORK/il.db"; log "crawl database is empty or unreadable, nothing merged"; return 1; fi

  before=$(count "$WORK/catalog.db")
  cp "$WORK/catalog.db" "$WORK/next.db"
  if ! docker run --rm --network none --memory 500m --memory-swap 500m -v "$WORK":/data -e CATALOG_DB=/data/next.db \
        "$image" python -m catalog.merge /data/il.db > "$WORK/merge.out" 2>&1; then
    log "MERGE FAILED, catalogue left as it was: $(tail -3 "$WORK/merge.out" | tr '\n' ' ' | cut -c1-300)"
    rm -f "$WORK/next.db" "$WORK/il.db"; return 1
  fi
  # merge.py keeps a store's old rows when its crawl fails or comes back small: right for one round,
  # wrong for a day. A store that has not been refreshed for MAX_ROW_AGE_HOURS leaves the catalogue
  # (the shopper then reports it as a store that lost its products).
  python3 - "$WORK/next.db" "$MAX_ROW_AGE_HOURS" > "$WORK/stale.out" 2>&1 <<'PY'
import sqlite3, sys, time
con = sqlite3.connect(sys.argv[1]); limit = time.time() - float(sys.argv[2]) * 3600
stale = con.execute("SELECT store, COUNT(*), MAX(updated_at) FROM products GROUP BY store HAVING MAX(updated_at) < ?", (limit,)).fetchall()
with con:
    for store, n, newest in stale:
        con.execute("DELETE FROM products WHERE store = ?", (store,))
        print("%s %d rows, newest %.0fh old" % (store, n, (time.time() - newest) / 3600))
con.execute("VACUUM") if stale else None
PY
  [ -s "$WORK/stale.out" ] && log "DROPPED STALE STORES (no fresh rows for ${MAX_ROW_AGE_HOURS}h): $(tr '
' ';' < "$WORK/stale.out")"
  after=$(count "$WORK/next.db")
  if [ "$after" -lt $(( before * 6 / 10 )) ]; then
    log "REJECTED: merged catalogue has $after products, the current one $before"
    rm -f "$WORK/next.db" "$WORK/il.db"; return 1
  fi
  gzip -6 -c "$WORK/next.db" > "$PUB/catalog/catalog.db.gz.tmp" || { log "gzip failed"; rm -f "$PUB/catalog/catalog.db.gz.tmp" "$WORK/next.db" "$WORK/il.db"; return 1; }
  mv "$WORK/next.db" "$WORK/catalog.db"
  mv "$PUB/catalog/catalog.db.gz.tmp" "$PUB/catalog/catalog.db.gz"
  rm -f "$WORK/il.db"
  echo "$key" > "$STATE/merge.key"
  echo "$(date -u +%FT%TZ) $after products" > "$STATE/merge.done"
  log "merged: $before -> $after products (crawl db $il_count), $(grep -c 'KEPT OLD' "$WORK/merge.out") stores kept old, $(grep -c 'REMOVED' "$WORK/merge.out") removed, $(( $(date +%s) - started ))s, $(free_mb) MB free"

  # From the first published file on, the backend reads the catalogue from this server (update.sh restarts it).
  if ! grep -q '^CATALOG_DATA_URL=' "$ENV_FILE"; then
    echo "CATALOG_DATA_URL=$LOCAL_CATALOG_URL" >> "$ENV_FILE"
    log "backend now told to read the catalogue from $LOCAL_CATALOG_URL"
  fi
}

monitor() {
  exec 7>/run/nexus-monitor.lock
  flock -n 7 || exit 0
  local image out=$PUB/monitor/reports code f
  image=$(live_image) || { log "no live backend image yet"; return 1; }
  mkdir -p "$out"
  # First run: continue from the reports GitHub published, so faults keep their history.
  if [ ! -s "$out/state.json" ]; then
    for f in state.json history.jsonl; do
      curl -fsSL -m 60 -o "$out/$f" "https://raw.githubusercontent.com/$REPO/monitor-data/monitor/reports/$f" || rm -f "$out/$f"
    done
  fi
  # Which backend to shop at: ACTOLYX_API in /etc/nexus/monitor.env when set, otherwise the default in shopper.py.
  local api=()
  [ -s /etc/nexus/monitor.env ] && api=(--env-file /etc/nexus/monitor.env)
  docker run --rm --network host --memory 300m --memory-swap 300m -v "$out":/app/monitor/reports "${api[@]}" \
    "$image" python monitor/shopper.py > "$STATE/monitor.out" 2>&1
  code=$?
  log "shopper ended with code $code: $(tail -1 "$STATE/monitor.out" | cut -c1-200)"
  return 0
}

JOB=${1:-}
case "$JOB" in
  install) install_timers ;;
  merge)   merge; status ;;
  monitor) monitor; status ;;
  status)  status ;;
  *) echo "usage: jobs.sh install|merge|monitor|status"; exit 2 ;;
esac
