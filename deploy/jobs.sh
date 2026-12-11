#!/bin/bash
# The Tel Aviv server's own scheduled jobs, so nothing depends on GitHub's scheduler:
#   jobs.sh install   write the systemd timers (update.sh runs this after every deploy)
#   jobs.sh merge     merge the crawl into the catalogue and publish it for the backend   (every 30 minutes)
#   jobs.sh monitor   run the automatic shopper and publish its report                     (hourly)
#   jobs.sh status    write a small status page
#   jobs.sh sample    one line of memory / load / backend speed every minute; after each crawl round,
#                     a round report and the next round's parallelism (see tune)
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
IL_LOG=/home/ec2-user/il_crawl.log
LOCAL_CATALOG_URL=http://127.0.0.1:8200/catalog/catalog.db.gz
MIN_FREE_MB=1000
# Limits follow the machine and rise by themselves when the instance is resized (2 GB -> 8 GB).
TOTAL_MB=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
if   [ "$TOTAL_MB" -ge 7000 ]; then CRAWL_MEMORY=3500M; MERGE_MEMORY=1500m; FRESH_MEMORY=2500m; FRESH_PARALLEL=16; FRESH_KONIMBO=2; FRESH_BATCH=24
elif [ "$TOTAL_MB" -ge 3500 ]; then CRAWL_MEMORY=1700M; MERGE_MEMORY=800m;  FRESH_MEMORY=400m; FRESH_PARALLEL=3; FRESH_KONIMBO=4; FRESH_BATCH=40
else                                CRAWL_MEMORY=900M;  MERGE_MEMORY=500m;  FRESH_MEMORY=250m; FRESH_PARALLEL=2; FRESH_KONIMBO=2; FRESH_BATCH=40; fi
GROCERY_DIR=$STATE/grocery   # mounted read-only into the backend as /grocery (GROCERY_DB=/grocery/grocery.db)
GROCERY_MEMORY=1200m
# FRESH_BATCH: the new-store lane takes only what it can finish in its 30-minute run. Every store of a batch is also
# skipped by the regular round while the run lasts; with 120 a batch, most were never started before the run was
# cut, so neither the lane nor the round crawled them (11 Dec).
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
  cat > /etc/systemd/system/nexus-fresh.service <<EOF
[Unit]
Description=Crawl newly registered or changed stores at once
After=docker.service

[Service]
Type=oneshot
ExecStart=$self fresh
TimeoutStartSec=4h
Nice=10
EOF
  cat > /etc/systemd/system/nexus-fresh.timer <<'EOF'
[Unit]
Description=Look for new stores every 10 minutes

[Timer]
OnBootSec=6min
OnUnitInactiveSec=10min

[Install]
WantedBy=timers.target
EOF
  cat > /etc/systemd/system/nexus-sample.service <<EOF
[Unit]
Description=Sample memory, load and backend speed; tune the crawl after each round

[Service]
Type=oneshot
ExecStart=$self sample
TimeoutStartSec=50
EOF
  cat > /etc/systemd/system/nexus-sample.timer <<'EOF'
[Unit]
Description=Sample the server every minute

[Timer]
OnBootSec=2min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
EOF
  cat > /etc/systemd/system/nexus-grocery.service <<EOF
[Unit]
Description=Load the supermarkets' official price files into the grocery database
After=docker.service network-online.target

[Service]
Type=oneshot
ExecStart=$self grocery
TimeoutStartSec=12h
Nice=15
EOF
  cat > /etc/systemd/system/nexus-grocery.timer <<'EOF'
[Unit]
Description=Grocery prices: full load at 04:30 Israel time, a refresh at 14:00

[Timer]
OnCalendar=*-*-* 02:30:00 UTC
OnCalendar=*-*-* 12:00:00 UTC
Persistent=false

[Install]
WantedBy=timers.target
EOF
  cat > /etc/systemd/system/nexus-fx.service <<EOF
[Unit]
Description=Take the Bank of Israel's representative exchange rates for the travel prices
After=network-online.target

[Service]
Type=oneshot
ExecStart=$self fx
TimeoutStartSec=900
EOF
  cat > /etc/systemd/system/nexus-fx.timer <<'EOF'
[Unit]
Description=Exchange rates once a day, after the Bank of Israel publishes (about 15:30 Israel time)

[Timer]
OnCalendar=*-*-* 14:10:00 UTC
Persistent=true

[Install]
WantedBy=timers.target
EOF
  cat > /etc/systemd/system/nexus-secupdate.service <<EOF
[Unit]
Description=Install operating-system security updates and a newer Caddy image
After=docker.service network-online.target

[Service]
Type=oneshot
ExecStart=$self secupdate
TimeoutStartSec=1800
Nice=10
EOF
  cat > /etc/systemd/system/nexus-secupdate.timer <<'EOF'
[Unit]
Description=Security updates every night (03:30 Israel time in winter)

[Timer]
OnCalendar=*-*-* 01:30:00 UTC
RandomizedDelaySec=10min
Persistent=true

[Install]
WantedBy=timers.target
EOF
  # The crawl round: ilcrawl.service runs crawl.sh from the deployed commit instead of ~/il_crawl.sh, with a
  # memory ceiling so a crawl can never starve the backend (the kernel stops the crawl, not the site).
  local image
  if image=$(live_image) && docker run --rm "$image" cat /app/deploy/crawl.sh > /opt/nexus/crawl.sh.new 2>/dev/null      && [ -s /opt/nexus/crawl.sh.new ] && bash -n /opt/nexus/crawl.sh.new; then
    chmod 755 /opt/nexus/crawl.sh.new && mv /opt/nexus/crawl.sh.new /opt/nexus/crawl.sh
    mkdir -p /etc/systemd/system/ilcrawl.service.d
    cat > /etc/systemd/system/ilcrawl.service.d/nexus.conf <<EOF
[Service]
ExecStart=
ExecStart=/opt/nexus/crawl.sh
MemoryMax=$CRAWL_MEMORY
MemorySwapMax=0
CPUWeight=20
TimeoutStartSec=infinity
EOF
    [ -s "$STATE/crawl.parallel" ] || echo 6 > "$STATE/crawl.parallel"
    [ -s "$STATE/crawl.konimbo" ] || echo 8 > "$STATE/crawl.konimbo"
    chmod 644 "$STATE/crawl.parallel" "$STATE/crawl.konimbo"
    # The next round starts 30 minutes after the previous one ENDS (never two at once: a oneshot service cannot
    # start while it runs, and crawl.sh also refuses). Replaces the fixed "every 4 hours at :10" calendar.
    mkdir -p /etc/systemd/system/ilcrawl.timer.d
    cat > /etc/systemd/system/ilcrawl.timer.d/nexus.conf <<'EOF'
[Timer]
OnCalendar=
OnBootSec=
OnUnitInactiveSec=
Persistent=false
OnBootSec=5min
OnUnitInactiveSec=30min
EOF
  else
    rm -f /opt/nexus/crawl.sh.new
  fi
  # The owner's tool for putting a secret on the server by hand (see deploy/OWNER_SECRETS.md).
  if image=$(live_image) && docker run --rm --network none "$image" cat /app/deploy/nexus-secret 2>/dev/null | tr -d '\r' > /usr/local/bin/nexus-secret.new \
     && [ -s /usr/local/bin/nexus-secret.new ] && bash -n /usr/local/bin/nexus-secret.new; then
    chmod 755 /usr/local/bin/nexus-secret.new && mv -f /usr/local/bin/nexus-secret.new /usr/local/bin/nexus-secret
  else
    rm -f /usr/local/bin/nexus-secret.new
  fi
  # The updater looks for a new commit 75 seconds after its last run ended (was 3 minutes).
  mkdir -p /etc/systemd/system/nexus-update.timer.d
  printf "[Timer]
OnUnitInactiveSec=
OnBootSec=45
OnUnitInactiveSec=75
" > /etc/systemd/system/nexus-update.timer.d/nexus.conf
  # Housekeeping that is always safe: package-manager cache and old systemd journal.
  dnf clean all >/dev/null 2>&1; journalctl --vacuum-size=40M >/dev/null 2>&1
  systemctl daemon-reload
  systemctl enable --now nexus-merge.timer nexus-monitor.timer nexus-sample.timer nexus-fresh.timer nexus-secupdate.timer nexus-grocery.timer nexus-fx.timer >/dev/null 2>&1
  grep -q '^TRAVEL_FX_USD_ILS=' "$STATE/runtime.env" 2>/dev/null || fx
  [ -s "$PUB/public/category_report.txt" ] || systemctl start --no-block nexus-fx.service
  # The very first load does not wait for the night.
  [ -s "$GROCERY_DIR/grocery.db" ] || systemctl start --no-block nexus-grocery.service
  # Pictures and online prices once, without waiting for the night (their files are missing after they were added).
  [ -s "$GROCERY_DIR/grocery.db" ] && [ ! -s "$GROCERY_DIR/online.db" ] && ! systemctl is-active --quiet nexus-grocery-extras.service \
    && systemd-run --quiet --no-block --collect --unit=nexus-grocery-extras /opt/nexus/jobs.sh grocery_extras
  log "timers installed"
}

# The old scraper on port 8000 serves the whole crawl database and scrapes stores on request. Only this machine
# needs it (the merge reads it through 127.0.0.1), so anything arriving from outside is dropped. The rule is put
# back every minute (a reboot clears it). To open the port again: touch /var/lib/nexus/scraper.open
close_scraper_port() {
  command -v iptables >/dev/null 2>&1 || return 0
  if [ -f "$STATE/scraper.open" ]; then
    while iptables -D INPUT -p tcp --dport 8000 ! -i lo -j DROP 2>/dev/null; do :; done
    return 0
  fi
  iptables -C INPUT -p tcp --dport 8000 ! -i lo -j DROP 2>/dev/null || iptables -I INPUT -p tcp --dport 8000 ! -i lo -j DROP
}

# Nightly: the operating system's security updates, and Caddy's image when a newer one exists. Docker's own
# packages are left out on purpose: updating them restarts every container at once (both backend slots), so they
# are listed in the status page and installed at a chosen moment. A new kernel takes effect at the next reboot.
secupdate() {
  local before after
  dnf -y -q upgrade --security --releasever=latest --exclude='docker*' --exclude='containerd*' --exclude='runc*' > "$STATE/secupdate.out" 2>&1
  log "security updates: dnf ended with $?; $(tail -2 "$STATE/secupdate.out" | tr '\n' ' ' | cut -c1-200)"
  dnf clean all >/dev/null 2>&1
  before=$(docker inspect -f '{{.Image}}' nexus-caddy 2>/dev/null)
  docker pull -q caddy:2-alpine >/dev/null 2>&1
  after=$(docker image inspect -f '{{.Id}}' caddy:2-alpine 2>/dev/null)
  if [ -n "$before" ] && [ -n "$after" ] && [ "$before" != "$after" ]; then
    # Not during a deploy: wait for the updater's lock, replace the two Caddy containers, let the updater start them.
    ( flock -w 900 9 || exit 0; docker rm -f nexus-caddy nexus-files >/dev/null 2>&1 ) 9>/run/nexus-update.lock
    systemctl start nexus-update.service
    log "caddy image updated, containers recreated"
  fi
  date -u +%FT%TZ > "$STATE/secupdate.done"
}

# Grocery prices (see grocery/README.md): every chain that publishes its price files openly, one chain after
# another, one connection, one second between requests (the ingest's own politeness). The work is done on a copy
# (grocery.new.db: files already loaded are skipped, so the midday run is a short refresh), checked, and swapped
# in with one rename; the backend sees the new file by its changed time. The previous database is kept.
grocery() {
  exec 5>/run/nexus-grocery.lock
  flock -n 5 || exit 0
  local image chains chain started=$(date +%s) t0 ok=0 failed="" before after
  image=$(live_image) || return 0
  mkdir -p "$GROCERY_DIR"; chmod 755 "$GROCERY_DIR"
  if [ "$(free_mb)" -lt 8000 ]; then log "only $(free_mb) MB disk free, grocery load skipped"; return 1; fi
  docker image inspect "$image" >/dev/null 2>&1 || return 0
  chains=$(docker run --rm --network none "$image" python -c 'from grocery.ingest import CHAINS; print(" ".join(CHAINS))' 2>/dev/null) \
    || { log "this version has no grocery package"; return 0; }
  rm -f "$GROCERY_DIR/grocery.new.db"*
  [ -s "$GROCERY_DIR/grocery.db" ] && cp "$GROCERY_DIR/grocery.db" "$GROCERY_DIR/grocery.new.db"
  : > "$GROCERY_DIR/ingest.out"
  log "grocery load started: $chains"
  local try loaded
  for chain in $chains; do
    t0=$(date +%s); loaded=""
    # One file that cannot be fetched ends the chain's run (the portals' download links expire). The run is
    # started again, up to 8 times: the file list is read afresh and files already loaded are skipped.
    for try in 1 2 3 4 5 6 7 8; do
      docker rm -f nexus-grocery-ingest >/dev/null 2>&1   # a chain that hangs is stopped after 4 hours
      if timeout 14400 docker run --rm --name nexus-grocery-ingest --network host --memory "$GROCERY_MEMORY" --memory-swap "$GROCERY_MEMORY" --cpus 1 --cpu-shares 128 \
           -e PYTHONIOENCODING=utf-8 -e PYTHONUNBUFFERED=1 -v "$GROCERY_DIR":/data "$image" \
           python grocery/ingest.py --chain "$chain" --branches 100000 --db /data/grocery.new.db >> "$GROCERY_DIR/ingest.out" 2>&1; then
        loaded=1; break
      fi
      log "grocery $chain: attempt $try stopped after $(( $(date +%s) - t0 ))s: $(tail -1 "$GROCERY_DIR/ingest.out" | cut -c1-110)"
      sleep 20
    done
    if [ -n "$loaded" ]; then
      ok=$(( ok + 1 ))
      log "grocery $chain: $(( $(date +%s) - t0 ))s in $try attempt(s) $(grep -a "^\[$chain\] {" "$GROCERY_DIR/ingest.out" | tail -1 | cut -c1-200)"
    else
      failed="$failed $chain"
      log "grocery $chain FAILED after $(( $(date +%s) - t0 ))s and 8 attempts"
    fi
  done
  if [ "$ok" -eq 0 ]; then log "grocery: no chain loaded, database left as it was"; rm -f "$GROCERY_DIR/grocery.new.db"*; return 1; fi
  docker run --rm --network none --memory "$GROCERY_MEMORY" --memory-swap "$GROCERY_MEMORY" --cpus 1 --cpu-shares 128 -v "$GROCERY_DIR":/data "$image" \
    python grocery/products.py --db /data/grocery.new.db > "$GROCERY_DIR/products.out" 2>&1 \
    || { log "grocery: product layer FAILED, database left as it was: $(tail -2 "$GROCERY_DIR/products.out" | tr '\n' ' ' | cut -c1-240)"; rm -f "$GROCERY_DIR/grocery.new.db"*; return 1; }
  # Street-level branch coordinates (free OpenStreetMap, 1 request/second, answers cached for good in $GROCERY_DIR/addr_cache.json,
  # so only new branches cost time).  Limited to 30 minutes per run; what is not done yet continues next run. Never fatal.
  for what in "" "--branches"; do
    timeout 1800 docker run --rm --network host --memory 300m --memory-swap 300m --cpus 1 --cpu-shares 128 -e PYTHONIOENCODING=utf-8 -v "$GROCERY_DIR":/data "$image" \
      python grocery/geocode.py /data/grocery.new.db $what >> "$GROCERY_DIR/geocode.out" 2>&1 || log "grocery: geocoding ${what:-cities} stopped early (continues next run)"
  done
  numbers() { python3 -c 'import sqlite3,sys
d = sqlite3.connect(sys.argv[1]); q = lambda s: d.execute(s).fetchone()[0]
print(q("SELECT COUNT(*) FROM branches WHERE prices_at IS NOT NULL"), q("SELECT COUNT(*) FROM prices"), q("SELECT COUNT(*) FROM products"))' "$1" 2>/dev/null || echo "0 0 0"; }
  python3 -c 'import sqlite3,sys; d = sqlite3.connect(sys.argv[1]); d.execute("PRAGMA wal_checkpoint(TRUNCATE)"); d.execute("PRAGMA journal_mode=DELETE"); d.close()' "$GROCERY_DIR/grocery.new.db" 2>/dev/null
  after=$(numbers "$GROCERY_DIR/grocery.new.db"); before="0 0 0"
  [ -s "$GROCERY_DIR/grocery.db" ] && before=$(numbers "$GROCERY_DIR/grocery.db")
  # Never swap in a database that lost more than 30% of its branches or price rows.
  if ! python3 -c 'import sys
b, a = [int(x) for x in sys.argv[1].split()], [int(x) for x in sys.argv[2].split()]
sys.exit(0 if a[1] > 0 and a[2] > 0 and a[0] >= b[0] * 0.7 and a[1] >= b[1] * 0.7 else 1)' "$before" "$after"; then
    log "grocery: REFUSED the new database (branches prices products: was $before, new $after); the old one keeps serving"
    mv -f "$GROCERY_DIR/grocery.new.db" "$GROCERY_DIR/grocery.refused.db"; return 1
  fi
  [ -s "$GROCERY_DIR/grocery.db" ] && cp -f "$GROCERY_DIR/grocery.db" "$GROCERY_DIR/grocery.prev.db"
  chmod 644 "$GROCERY_DIR/grocery.new.db" && mv -f "$GROCERY_DIR/grocery.new.db" "$GROCERY_DIR/grocery.db"
  rm -f "$GROCERY_DIR"/grocery.new.db-* "$GROCERY_DIR/grocery.refused.db"
  echo "$(date -u +%FT%TZ) branches/prices/products: $after; $(( ($(date +%s) - started) / 60 )) minutes; $(du -m "$GROCERY_DIR/grocery.db" | cut -f1) MB; chains ok $ok, failed:${failed:- none}" > "$STATE/grocery.done"
  log "grocery load done: $(cat "$STATE/grocery.done")"
  grocery_extras "$image"
}

# Pictures and online-shop prices (victory, tivtaam), after the price load or on their own (jobs.sh grocery_extras).
grocery_extras() {
  local image=${1:-}
  [ -n "$image" ] || image=$(live_image) || return 0
  mkdir -p "$GROCERY_DIR"
  [ -s "$GROCERY_DIR/grocery.db" ] || { log "grocery extras: no grocery.db yet"; return 0; }
  # Online prices: the code stops by itself on 401/403/429 and follows robots.txt; 10 minutes a chain.
  for chain in victory tivtaam; do
    timeout 900 docker run --rm --network host --memory 300m --memory-swap 300m --cpus 1 --cpu-shares 128 -e PYTHONIOENCODING=utf-8 -v "$GROCERY_DIR":/data "$image" \
      python grocery/online.py --out /data/online.db --chain $chain --minutes 10 >> "$GROCERY_DIR/online.out" 2>&1 \
      && log "grocery online $chain: $(tail -1 "$GROCERY_DIR/online.out" | cut -c1-200)" || log "grocery online $chain: stopped early (continues next run)"
  done
  chmod 644 "$GROCERY_DIR/online.db" 2>/dev/null
  # Product pictures from Open Food Facts (open data, CC BY-SA, credited in the answer): after the swap so it never delays prices.
  # One request every 2 seconds, most-sold barcodes first, at most 55 minutes a run; the cache (images.db) keeps what was found.
  timeout 3900 docker run --rm --network host --memory 300m --memory-swap 300m --cpus 1 --cpu-shares 128 -e PYTHONIOENCODING=utf-8 -v "$GROCERY_DIR":/data "$image" \
    python grocery/images.py --db /data/grocery.db --images /data/images.db --limit 1500 --minutes 55 >> "$GROCERY_DIR/images.out" 2>&1 \
    && log "grocery pictures: $(tail -1 "$GROCERY_DIR/images.out" | cut -c1-200)" || log "grocery pictures: run stopped early (continues next run)"
  chmod 644 "$GROCERY_DIR/images.db" 2>/dev/null
}

# A small page anyone may read (no key): https://<server>/data/public/summary.json. Round time, the new-store
# queue, and for every store its last result as a class only (saved N / blocked / error name), never page text.
public_summary() {
  mkdir -p "$PUB/public"
  python3 - "$PUB/status/rounds.log" "$STATE/pending.json" "$IL_LOG" "$WORK/fresh.out" "$STATE/fresh_running" \
            "$STATE/crawl.parallel" "$STATE/crawl.konimbo" "$STATE/grocery.done" "$FRESH_PARALLEL" "$FRESH_KONIMBO" \
            "$STATE/store_seen.json" > "$PUB/public/summary.json.tmp" 2>/dev/null <<'PY' && mv "$PUB/public/summary.json.tmp" "$PUB/public/summary.json"
import json, os, re, sys, time
rounds, pend_path, il_log, fresh_out, running_path, par, kon, groc, fpar, fkon, seen_path = sys.argv[1:12]
def text(p, tail=0):
    try:
        t = open(p, encoding="utf-8", errors="replace").read()
        return t[-tail:] if tail else t
    except OSError:
        return ""
def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}
fmt = lambda t: time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(t)) if t else None
def classify(msg):
    took = re.search(r" in (\d+)s\s*$", msg)
    secs = int(took.group(1)) if took else None
    m = re.match(r"saved (\d+)( \(partial)?", msg)
    if m:
        c = {"ok": True, "products": int(m.group(1)), "seconds": secs}
        if m.group(2):
            c["partial"] = True          # stopped by the per-store time limit: what it found is saved
        return c
    if msg.startswith("skipped"):
        return None
    err = re.search(r"stored, ([A-Za-z_.]+)", msg)
    code = re.search(r"HTTP (\d{3})", msg)
    kind = "blocked" if ("Blocked" in msg or "bot gate" in msg or "Just a moment" in msg or (code and code.group(1) in ("403", "429"))) \
        else (err.group(1) if err else ("found nothing" if "0 found" in msg else "partial" if "partial" in msg else "not saved"))
    return {"ok": False, "error": kind, "http": int(code.group(1)) if code else None, "seconds": secs,
            "kept_old": msg.startswith("KEPT OLD"),
            "message": re.sub(r" in \d+s\s*$", "", msg)[:200]}   # reason + HTTP + start of the body: challenge vs our bug
stores = {}
# When each store was last crawled and last saved: the logs carry no time per store, so an outcome is stamped when
# this summary first sees it (it runs every minute). A new outcome = a new log line, or the same line in a new
# round / new-store run. Kept in $STATE/store_seen.json across rounds.
seen = load(seen_path)
il_body = text(il_log, 600000)
starts = re.findall(r"^\[round\] start (\S+)", il_body, re.M)
fresh_run = ""   # fresh.out grows during a run (its time changes): a repeat of the exact line, seconds included, is rare
now = time.time()
for source, body, run in (("round", il_body, starts[-1] if starts else ""), ("new-store lane", text(fresh_out), fresh_run)):
    for key, msg in re.findall(r"^\[crawl\] ([a-z0-9_\-]+): (.*)$", body, re.M):
        c = classify(msg)
        if c:
            c["from"] = source
            stores[key] = c
            sig = "%s|%s|%s" % (source, run, msg)
            e = seen.setdefault(key, {})
            if e.get("sig") != sig:
                e["sig"] = sig
                e["crawled"] = now
                if c.get("ok"):
                    e["saved"] = now
                    e["prev"], e["count"] = e.get("count"), c["products"]
                    e["count_at"] = now
# Drops: a save that kept 30% fewer rows (or 500 fewer) than the store's previous save, and KEPT OLD lines (the new
# crawl found much less than is stored, so the old rows stay). Last 24 hours only.
drops = []
for key, c in stores.items():
    e = seen.get(key, {})
    if c.get("ok") and e.get("prev") and now - e.get("count_at", 0) < 86400:
        b, a = e["prev"], e["count"]
        if a < b * 0.7 or b - a >= 500:
            drops.append({"store": key, "before": b, "after": a, "kept_old": False, "partial": bool(c.get("partial")),
                          "at": fmt(e["count_at"])})
    elif c.get("kept_old") and now - e.get("crawled", 0) < 86400:
        m = re.search(r"(\d+) found vs (\d+) stored", c.get("message", ""))
        if m and int(m.group(2)) > 0:
            drops.append({"store": key, "before": int(m.group(2)), "after": int(m.group(1)), "kept_old": True,
                          "at": fmt(e.get("crawled"))})
drops.sort(key=lambda d: d["after"] - d["before"])
# The platform's own notes per store in this round, e.g. "[woocommerce] amigo: listing prices for 8911 products":
# shows whether the page-price mode ran. Last note per store, up to 160 characters.
notes = {}
for body in (il_body, text(fresh_out)):
    for plat, key, msg in re.findall(r"^\[(woocommerce|shopify|konimbo|cashcow|ucp)\] ([a-z0-9_\-]+): (.*)$", body, re.M):
        notes[key] = ("[%s] %s" % (plat, msg))[:160]
for key, c in stores.items():
    if key in notes:
        c["note"] = notes[key]
    e = seen.get(key, {})
    c["last_crawled_at"] = fmt(e.get("crawled"))
    c["last_saved_at"] = fmt(e.get("saved"))
try:
    json.dump(seen, open(seen_path + ".tmp", "w"))
    os.replace(seen_path + ".tmp", seen_path)
except OSError:
    pass
pending = load(pend_path)
untried = {k: v for k, v in pending.items() if not v.get("last_try")}
per = {}
for v in untried.values():
    per[v.get("vertical") or "?"] = per.get(v.get("vertical") or "?", 0) + 1
oldest = min(untried, key=lambda k: untried[k].get("since") or 0) if untried else None
last_round = [l for l in text(rounds).splitlines() if " round " in l][-3:]
out = {
    "written": fmt(time.time()),
    "regular_round": {"last": [l.split(" | search")[0][:200] for l in last_round],
                      "next_parallel": text(par).strip(), "next_konimbo": text(kon).strip()},
    "new_store_lane": {
        "at_once": int(fpar), "konimbo_at_once": int(fkon),
        "being_crawled_now": text(running_path).split(),
        "not_yet_crawled": len(untried), "by_vertical": per,
        "waiting_longest": {"store": oldest, "since": fmt(untried[oldest].get("since")),
                            "hours": round((time.time() - (untried[oldest].get("since") or time.time())) / 3600, 1)} if oldest else None,
        "waiting": {k: {"vertical": v.get("vertical"), "since": fmt(v.get("since"))} for k, v in sorted(untried.items())},
        "tried_and_gave_nothing": sorted(k for k, v in pending.items() if v.get("last_try")),
    },
    "grocery_last_load": text(groc).strip() or None,
    "heaviest": [{"store": k, "minutes": round(v["seconds"] / 60), "partial": bool(v.get("partial")), "saved": v.get("products"),
                  "lane": "slow" if v["seconds"] >= 2700 else "fast"}
                 for k, v in sorted(stores.items(), key=lambda kv: -(kv[1].get("seconds") or 0))[:30] if v.get("seconds")],
    "drops": drops,
    "stores": dict(sorted(stores.items())),
}
print(json.dumps(out, ensure_ascii=False, indent=1))
PY
}

# Once a day (with the exchange rates): every store's verticals, row count and first-level categories, from the
# full merged catalogue, at https://<server>/data/public/category_report.txt (no key). Replaced only when changed.
catreport() {
  local image
  image=$(live_image) || return 0
  [ -s "$WORK/catalog.db" ] || return 0
  mkdir -p "$PUB/public"
  if docker run --rm --network none --cpu-shares 128 --memory 600m --memory-swap 600m -v "$WORK":/data:ro \
       -e CATALOG_DB=/data/catalog.db -e PYTHONIOENCODING=utf-8 "$image" python -m catalog.category_report 200 \
       > "$PUB/public/category_report.txt.tmp" 2>/dev/null && [ -s "$PUB/public/category_report.txt.tmp" ]; then
    if cmp -s "$PUB/public/category_report.txt.tmp" "$PUB/public/category_report.txt"; then
      rm -f "$PUB/public/category_report.txt.tmp"
    else
      mv -f "$PUB/public/category_report.txt.tmp" "$PUB/public/category_report.txt"
      log "category report refreshed: $(wc -l < "$PUB/public/category_report.txt") lines"
    fi
  else
    rm -f "$PUB/public/category_report.txt.tmp"; log "category report not produced"
  fi
}

# The Bank of Israel's representative rates (public API, no key) for showing foreign flight prices in shekels:
# TRAVEL_FX_USD_ILS and TRAVEL_FX_EUR_ILS in /var/lib/nexus/runtime.env. The updater restarts the backend through
# the two-slot switch when the file changes. A missing or implausible answer leaves yesterday's rate in place.
fx() {
  local cur rate out=""
  for cur in USD EUR; do
    rate=$(curl -fsS -m 20 "https://boi.org.il/PublicApi/GetExchangeRate?key=$cur" 2>/dev/null \
      | python3 -c 'import json,sys; r = float(json.load(sys.stdin)["currentExchangeRate"]); print("%.4f" % r if 2 < r < 8 else "")' 2>/dev/null)
    [ -n "$rate" ] || { log "exchange rate for $cur not available, keeping the previous value"; return 0; }
    out="${out}TRAVEL_FX_${cur}_ILS=$rate"$'\n'
  done
  if [ "$out" != "$(cat "$STATE/runtime.env" 2>/dev/null)"$'\n' ]; then
    printf '%s' "$out" > "$STATE/runtime.env.tmp" && mv -f "$STATE/runtime.env.tmp" "$STATE/runtime.env"
    log "exchange rates (Bank of Israel): $(tr '\n' ' ' < "$STATE/runtime.env")"
  fi
}

# One line a minute: time, memory used / available (MB), load, crawls running, backend search ms, products.
sample() {
  local colour sha at port t0 ms n
  mkdir -p "$PUB/status"
  read -r colour sha at < "$STATE/live" 2>/dev/null
  port=8101; [ "${colour:-}" = green ] && port=8102
  t0=$(date +%s%N)
  curl -fsS -m 10 -o /dev/null "http://127.0.0.1:$port/catalog/search?q=%D7%9E%D7%A7%D7%A8%D7%A8" && ms=$(( ($(date +%s%N) - t0) / 1000000 )) || ms=-1
  n=$(curl -fsS -m 5 "http://127.0.0.1:$port/catalog/stats" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["products"])' 2>/dev/null || echo -1)
  echo "$(date +%s) $(date -u +%FT%TZ) $(free -m | awk 'NR==2{print $3, $7}') $(cut -d' ' -f1 /proc/loadavg) $(pgrep -fc 'python3 -m catalog.crawl') $ms $n" >> "$PUB/status/metrics.log"
  tail -6000 "$PUB/status/metrics.log" > "$PUB/status/metrics.log.tmp" && mv "$PUB/status/metrics.log.tmp" "$PUB/status/metrics.log"
  tune
  close_scraper_port
  round_step
  fresh_cap
  probe
}

# What a store's site answers to THIS server (not to an office PC): for each key in deploy/probe_stores.txt, the
# robots.txt and home page with the crawler's browser headers, over IPv4 and over IPv6. Runs when the list changes
# and otherwise once an hour; one request per URL, 2 seconds apart. Read-only; nothing is retried or worked around.
probe() {
  local image list sum
  image=$(live_image) || return 0
  list=$(docker run --rm --network none "$image" cat /app/deploy/probe_stores.txt 2>/dev/null | tr -d '\r' | grep -v '^#' | grep .) || return 0
  sum=$(md5sum <<< "$list" | cut -d' ' -f1)
  if [ "$sum" = "$(cat "$STATE/probe.sum" 2>/dev/null)" ] && [ -n "$(find "$PUB/public/probe.txt" -mmin -60 2>/dev/null)" ]; then return 0; fi
  [ "${1:-}" = run ] || {
    # The minute sampler is a short systemd job that kills what it leaves behind: the probe runs as its own unit.
    systemctl is-active --quiet nexus-probe.service || systemd-run --quiet --no-block --collect --unit=nexus-probe /opt/nexus/jobs.sh probe
    return 0
  }
  mkdir -p "$PUB/public"
  ( exec 7>/run/nexus-probe.lock; flock -n 7 || exit 0
    docker run --rm --network none "$image" python -c '
import sys
from catalog.stores import STORES_BY_VERTICAL
want = sys.argv[1:]
seen = {}
for stores in STORES_BY_VERTICAL.values():
    for s in stores:
        inner = getattr(s, "inner", s)
        base = getattr(inner, "base", "") or getattr(inner, "BASE", "") or getattr(type(inner), "BASE", "")
        if not base:
            import importlib
            try:
                base = getattr(importlib.import_module(type(inner).__module__), "BASE", "")
            except Exception:
                base = ""
        seen.setdefault(s.KEY, base)
i = 0
while i < len(want):          # "key" alone, or "key https://..." for a store that is not (or no longer) enabled
    k = want[i]
    if i + 1 < len(want) and want[i + 1].startswith("http"):
        print(k, want[i + 1]); i += 2
    else:
        print(k, seen.get(k) or "-"); i += 1
' $list > "$STATE/probe.targets" 2>/dev/null
    UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    {
      echo "# written $(date -u +%FT%TZ) from this server; columns: key, family, path, http code, bytes, seconds, remote address, notes"
      while read -r key base; do
        [ "$base" = "-" ] && { echo "$key  (not in the registry of the live version)"; continue; }
        base=${base%/}
        host=${base#*://}; host=${host%%/*}
        echo "$key  dns  $(getent ahostsv4 "$host" 2>/dev/null | awk '{print $1}' | sort -u | tr '
' ' ')"
        for fam in 4 6; do
          for path in /robots.txt /; do
            : > "$STATE/probe.body"; : > "$STATE/probe.head"
            out=$(curl -s -$fam -m 25 -o "$STATE/probe.body" -D "$STATE/probe.head" -w '%{http_code} %{size_download} %{time_total} %{remote_ip}' \
                  -A "$UA" -H 'Accept: text/html,application/json,*/*' -H 'Accept-Language: he-IL,he;q=0.9,en;q=0.8' \
                  "$base$path" 2>&1 | tail -1 | tr -d "
"; echo " curl-exit=${PIPESTATUS[0]}")
            note=$(python3 - "$STATE/probe.body" "$STATE/probe.head" <<'PY' 2>/dev/null
import re, sys
b = open(sys.argv[1], "rb").read()[:400000].decode("utf-8", "replace")
h = open(sys.argv[2], "rb").read().decode("latin-1", "replace").lower()
n = []
t = re.search(r"<title[^>]*>(.*?)</title>", b, re.S | re.I)
if t: n.append("title=" + re.sub(r"\s+", " ", t.group(1)).strip()[:60])
for word, test in (("cloudflare", "cf-ray" in h or "cloudflare" in h), ("challenge", "just a moment" in b.lower() or "cf-chl" in b or "captcha" in b.lower()),
                   ("konimbo-items", 'id="item_id_' in b), ("redirect=" + (re.search(r"^location: *(\S+)", h, re.M).group(1)[:80] if re.search(r"^location: *(\S+)", h, re.M) else ""), "location:" in h)):
    if test: n.append(word)
print(" ".join(n))
PY
)
            echo "$key  v$fam  $path  $out  $note"
            sleep 2
          done
        done
      done < "$STATE/probe.targets"
    } > "$PUB/public/probe.txt.tmp" 2>&1 && mv -f "$PUB/public/probe.txt.tmp" "$PUB/public/probe.txt"
    rm -f "$STATE/probe.body" "$STATE/probe.head"
    echo "$sum" > "$STATE/probe.sum"
  )
}

# A run of the new-store lane is stopped after 30 minutes: what finished is merged, and the queue is read again,
# so stores registered meanwhile (a whole new vertical, say) never wait hours behind a few slow shops. A store
# that was cut off is crawled by the regular round, which has the long time limit.
fresh_cap() {
  local pid age
  pid=$(pgrep -f 'CATALOG_DB=/data/fresh.db' | head -1)
  [ -n "$pid" ] || return 0
  age=$(ps -o etimes= -p "$pid" 2>/dev/null | tr -d ' ')
  [ "${age:-0}" -gt 1800 ] || return 0
  # The crawl is the only container whose command is "catalog.crawl all ..." (the regular round runs on the host).
  # It is killed by container id: a signal to the docker client is not enough, Python as process 1 ignores it.
  local ids
  ids=$(docker ps --no-trunc --format '{{.ID}} {{.Command}}' 2>/dev/null | grep 'catalog.crawl all' | cut -d' ' -f1)
  [ -n "$ids" ] || return 0
  docker kill $ids >/dev/null 2>&1 && log "new-store run stopped after $(( age / 60 )) minutes; the queue is read again"
}

# A one-time step in the regular round's parallelism, decided by hand after a measured round. When ROUND_STEP
# changes, the two limits are set to its values for the next round; a round that is running finishes on the limits
# it started with. After that the tuner moves the general limit as before.
ROUND_STEP="2026-12-11a 20 4"
round_step() {
  [ "$TOTAL_MB" -ge 7000 ] || return 0
  [ "$(cat "$STATE/round.step" 2>/dev/null)" = "$ROUND_STEP" ] && return 0
  local id p k cur
  read -r id p k <<< "$ROUND_STEP"
  echo "$p" > "$STATE/crawl.parallel"; echo "$k" > "$STATE/crawl.konimbo"
  echo "$ROUND_STEP" > "$STATE/round.step"
  log "regular round limits set for the next round: parallel=$(cat "$STATE/crawl.parallel") konimbo=$(cat "$STATE/crawl.konimbo")"
}

# After a crawl round ends: report it and choose the next round's parallelism, one step at a time.
# Up (6 -> 10 -> 16 -> 24) while memory and the site stayed comfortable; down when either did not.
tune() {
  local end start p k ends starts dur report next nextk kind
  end=$(grep -a '^\[round\] end ' "$IL_LOG" 2>/dev/null | tail -1) || return 0
  [ -n "$end" ] && [ "$end" != "$(cat "$STATE/round.last" 2>/dev/null)" ] || return 0
  echo "$end" > "$STATE/round.last"
  start=$(grep -a '^\[round\] start ' "$IL_LOG" | tail -1)
  p=$(sed -n 's/.*parallel=\([0-9]*\).*/\1/p' <<< "$start")
  k=$(sed -n 's/.*konimbo=\([0-9]*\).*/\1/p' <<< "$start"); [ -n "$k" ] || k=8
  kind=$(sed -n 's/.* kind=\([a-z]*\).*/\1/p' <<< "$start"); [ -n "$kind" ] || kind=full
  starts=$(date -d "$(cut -d' ' -f3 <<< "$start")" +%s 2>/dev/null) || return 0
  ends=$(date -d "$(cut -d' ' -f3 <<< "$end")" +%s 2>/dev/null) || return 0
  dur=$(( ends - starts ))
  report=$(python3 - "$PUB/status/metrics.log" "$starts" "$ends" "$p" "$dur" /home/ec2-user/il_crawl_times.json "$k" "$kind" <<'PY'
import json, sys
path, a, b, p, dur, times, k, kind = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], int(sys.argv[7]), sys.argv[8]
rows = [l.split() for l in open(path) if l.strip()]
rows = [r for r in rows if len(r) >= 8 and a <= int(r[0]) <= b]
avail = min((int(r[3]) for r in rows), default=-1)
used = max((int(r[2]) for r in rows), default=-1)
load = max((float(r[4]) for r in rows), default=-1)
ms = sorted(int(r[6]) for r in rows if int(r[6]) >= 0)
p90 = ms[int(len(ms) * 0.9)] if ms else -1
fails = sum(1 for r in rows if int(r[6]) < 0)
low = min((int(r[7]) for r in rows if int(r[7]) >= 0), default=-1)
ladder = [6, 10, 16, 20, 24, 32]
i = max([k for k, v in enumerate(ladder) if v <= p] or [0])
# Konimbo shops share one platform: with 16 at once (plus the new-store lane) it answered 403/captcha to five
# shops in the round of 10 Dec. That is the stores' limit, not ours, so this lane stays at 8 and is not tuned up.
# 11 Dec: from this server Konimbo answers a 1,648-byte "go to the requested page" page (200 or 403) to 25 shops it serves
# normally elsewhere: a block on our address. The lane goes to 4 (new-store lane 2) and is never tuned up.
kl = [4]
j = max([n for n, v in enumerate(kl) if v <= k] or [0])
# The machine has two cores: a load that stays near 4 is the ceiling, above 6 the site starts to feel it.
if avail >= 0 and (avail < 200 or p90 > 1500 or fails > 2 or load > 6):
    nxt, nk = ladder[max(i - 1, 0)], kl[max(j - 1, 0)]
elif avail >= 350 and 0 <= p90 <= 1000 and fails == 0 and load < 4:
    # both lanes go up one step while memory, search speed and load all have room
    nxt, nk = ladder[min(i + 1, len(ladder) - 1)], kl[min(j + 1, len(kl) - 1)]
else:
    nxt, nk = p, k
if kind == "full" and nxt > p:
    nxt, nk = p, k      # the limits go up only on the fast rounds, the common case
try:
    t = json.load(open(times))
except Exception:
    t = {}
longest = sorted(t.items(), key=lambda x: -x[1])[:8]
work = "%d stores, %.1f store-hours of crawling" % (len(t), sum(t.values()) / 3600)
print(nxt)
print(nk)
print("round parallel=%d konimbo=%d kind=%s took %.1fh | samples %d | min available %d MB, max used %d MB, max load %.1f | search p90 %d ms, failed %d | fewest products %d | %s | longest: %s | next parallel=%d konimbo=%d" % (
    p, k, kind, dur / 3600, len(rows), avail, used, load, p90, fails, low, work, ", ".join("%s %.1fh" % (n, v / 3600) for n, v in longest), nxt, nk))
PY
) || return 0
  next=$(sed -n 1p <<< "$report"); nextk=$(sed -n 2p <<< "$report")
  [[ "$next" =~ ^[0-9]+$ ]] && echo "$next" > "$STATE/crawl.parallel"
  [[ "$nextk" =~ ^[0-9]+$ ]] && echo "$nextk" > "$STATE/crawl.konimbo"
  echo "$(date -u +%FT%TZ) $(tail -1 <<< "$report")" >> "$PUB/status/rounds.log"
  log "$(tail -1 <<< "$report")"
}

status() {
  mkdir -p "$PUB/status"
  {
    echo "written $(date -u +%FT%TZ)"
    echo "live $(cat "$STATE/live" 2>/dev/null)"
    echo "last merge $(cat "$STATE/merge.done" 2>/dev/null)"
    echo "catalogue file $(stat -c '%s bytes, %y' "$PUB/catalog/catalog.db.gz" 2>/dev/null)"
    echo "crawl db $(stat -c '%s bytes, %y' "$IL_DB" 2>/dev/null); crawls running: $(pgrep -fc catalog.crawl)"
    echo "limits for this machine (${TOTAL_MB} MB): crawl $CRAWL_MEMORY, merge $MERGE_MEMORY, new-store path $FRESH_MEMORY, $FRESH_PARALLEL stores at once + $FRESH_KONIMBO Konimbo shops, up to $FRESH_BATCH a run; konimbo next round: $(cat "$STATE/crawl.konimbo" 2>/dev/null); warm spare port: $(cat "$STATE/warm" 2>/dev/null)"
    echo "crawl MemoryMax in effect: $(systemctl show ilcrawl.service -p MemoryMax --value 2>/dev/null); uptime: $(uptime -s 2>/dev/null)"
    echo; df -m / ; echo; free -m
    echo; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' 2>/dev/null
    echo; du -sm /var/lib/docker "$STATE" 2>/dev/null
    echo; systemctl list-timers --no-pager 2>/dev/null | grep -E 'NEXT|nexus|ilcrawl'
    echo "crawl parallel next round: $(cat "$STATE/crawl.parallel" 2>/dev/null); crawl unit: $(systemctl show ilcrawl.service -p ExecStart --value 2>/dev/null | grep -o 'path=[^ ;]*' | head -1)"
    echo "crawl timer: $(systemctl cat ilcrawl.timer 2>/dev/null | grep -E '^On|^Persistent' | tr '
' ' ')"
    echo "new stores waiting: $(cat "$PUB/status/queue.txt" 2>/dev/null)"
    echo "new stores being crawled on their own now: $(tr '\n' ' ' < "$STATE/fresh_running" 2>/dev/null)"
    echo "exchange rates: $(tr '\n' ' ' < "$STATE/runtime.env" 2>/dev/null)"
    echo; echo "== grocery"
    echo "last load: $(cat "$STATE/grocery.done" 2>/dev/null)"
    echo "running now: $(systemctl is-active nexus-grocery.service 2>/dev/null); files so far: $(grep -ac 'gz=' "$GROCERY_DIR/ingest.out" 2>/dev/null); $(ls -la "$GROCERY_DIR" 2>/dev/null | grep -a 'grocery\.' | awk '{print $9"="int($5/1048576)"MB"}' | tr '\n' ' ')"
    echo "last lines: $(tail -2 "$GROCERY_DIR/ingest.out" 2>/dev/null | cut -c1-160 | tr '\n' '|')"
    echo; echo "== security"
    echo "listening sockets: $(ss -Hltn 2>/dev/null | awk '{print $4}' | sort -u | tr '\n' ' ')"
    echo "port 8000 closed to the outside (firewall rules): $(iptables -S INPUT 2>/dev/null | grep -c 'dport 8000')"
    echo "sshd: $(sshd -T 2>/dev/null | grep -E '^(passwordauthentication|permitrootlogin|pubkeyauthentication|kbdinteractiveauthentication) ' | tr '\n' ';')"
    echo "ssh keys on file: $(for f in /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys; do [ -f "$f" ] && echo "$f=$(grep -c . "$f")"; done | tr '\n' ' ')"
    echo "env file: $(stat -c '%a %U' "$ENV_FILE" 2>/dev/null); /etc/nexus: $(stat -c '%a %U' /etc/nexus 2>/dev/null); $(wc -l < "$ENV_FILE" 2>/dev/null) variables"
    echo "security updates waiting: $(dnf -q -C updateinfo list --security 2>/dev/null | grep -c .); last nightly run: $(cat "$STATE/secupdate.done" 2>/dev/null)"
    echo "kernel running $(uname -r); newest installed: $(rpm -q kernel --last 2>/dev/null | head -1 | cut -d' ' -f1)"
    echo "backend runs with: $(docker inspect -f 'user={{.Config.User}} capdrop={{.HostConfig.CapDrop}} {{.HostConfig.SecurityOpt}}' "nexus-$(cut -d' ' -f1 "$STATE/live" 2>/dev/null)" 2>/dev/null)"
    echo; echo "== crawl rounds"; tail -8 "$PUB/status/rounds.log" 2>/dev/null
    echo; echo "== disk: biggest folders (MB)"; du -xm --max-depth=3 / 2>/dev/null | sort -rn | sed -n 2,22p
    echo; echo "== docker"; docker system df 2>/dev/null; docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' 2>/dev/null | cut -c1-80
    echo; echo "== jobs log"; tail -40 "$LOG" 2>/dev/null
    echo; echo "== deploy log"; grep -E '^20[0-9-]+T' /var/log/nexus-deploy.log 2>/dev/null | tail -15
    echo; echo "== crawl log (start and end lines)"; grep -aiE 'start|finish|done|total|elapsed|crawl took' /home/ec2-user/il_crawl.log 2>/dev/null | tail -12
    echo; echo "== stores not saved in the last crawl rounds"; grep -a 'KEPT OLD\|partial' /home/ec2-user/il_crawl.log 2>/dev/null | tail -25 | cut -c1-200
    public_summary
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

# apply_merge <crawl db file in $WORK> <label>: merge it into the catalogue with catalog.merge (run in the live
# image), drop stores that have had no fresh rows for a day, refuse a result that lost 40%, publish atomically.
# The caller holds the merge lock and has set $image.
apply_merge() {
  local before after started=$(date +%s)
  # Never during a deploy: a merge, and the catalogue reload it causes in the running slots, compete with the new
  # slot's catalogue load for the two cores; on 11 Dec three deploys missed their load limit that way. Wait for it.
  ( flock -w 1200 9 || true ) 9>/run/nexus-update.lock
  before=$(count "$WORK/catalog.db")
  cp "$WORK/catalog.db" "$WORK/next.db"
  if ! docker run --rm --network none --cpu-shares 256 --memory "$MERGE_MEMORY" --memory-swap "$MERGE_MEMORY" -v "$WORK":/data -e CATALOG_DB=/data/next.db \
        "$image" python -m catalog.merge /data/$1 > "$WORK/merge.out" 2>&1; then
    log "MERGE FAILED, catalogue left as it was: $(tail -3 "$WORK/merge.out" | tr '\n' ' ' | cut -c1-300)"
    rm -f "$WORK/next.db" "$WORK/$1"; return 1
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
    rm -f "$WORK/next.db" "$WORK/$1"; return 1
  fi
  gzip -6 -c "$WORK/next.db" > "$PUB/catalog/catalog.db.gz.tmp" || { log "gzip failed"; rm -f "$PUB/catalog/catalog.db.gz.tmp" "$WORK/next.db" "$WORK/$1"; return 1; }
  # Roll-back copies: the three catalogues published before this one stay in $WORK/history (not served).
  # To go back: copy one over $PUB/catalog/catalog.db.gz and gunzip it over $WORK/catalog.db.
  if [ -s "$PUB/catalog/catalog.db.gz" ]; then
    mkdir -p "$WORK/history"
    cp -p "$PUB/catalog/catalog.db.gz" "$WORK/history/catalog-$(date -u -r "$PUB/catalog/catalog.db.gz" +%Y%m%dT%H%MZ).db.gz"
    ls -1t "$WORK/history"/catalog-*.db.gz 2>/dev/null | tail -n +4 | xargs -r rm -f
  fi
  mv "$WORK/next.db" "$WORK/catalog.db"
  mv "$PUB/catalog/catalog.db.gz.tmp" "$PUB/catalog/catalog.db.gz"
  rm -f "$WORK/$1"
  echo "$(date -u +%FT%TZ) $after products" > "$STATE/merge.done"
  log "merged: $before -> $after products ($2), $(grep -c 'KEPT OLD' "$WORK/merge.out") stores kept old, $(grep -c 'REMOVED' "$WORK/merge.out") removed, $(( $(date +%s) - started ))s, $(free_mb) MB free"
}

merge() {
  exec 8>/run/nexus-merge.lock
  flock -n 8 || exit 0
  mkdir -p "$WORK" "$PUB/catalog"
  local image key il_count
  image=$(live_image) || { log "no live backend image yet"; return 1; }
  # Work only when the crawl wrote something new or the code (the list of active stores) changed.
  key="$(stat -c %Y "$IL_DB" 2>/dev/null) $image"
  if [ "$key" = "$(cat "$STATE/merge.key" 2>/dev/null)" ] && [ -s "$PUB/catalog/catalog.db.gz" ]; then
    return 0
  fi
  if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then log "only $(free_mb) MB free on disk, not merging"; return 1; fi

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

  apply_merge il.db "crawl db $il_count" || return 1
  echo "$key" > "$STATE/merge.key"

  # From the first published file on, the backend reads the catalogue from this server (update.sh restarts it).
  if ! grep -q '^CATALOG_DATA_URL=' "$ENV_FILE"; then
    echo "CATALOG_DATA_URL=$LOCAL_CATALOG_URL" >> "$ENV_FILE"
    log "backend now told to read the catalogue from $LOCAL_CATALOG_URL"
  fi
}

# record_results <keys>: write each finished store's crawl result into the pending list; prints the WooCommerce
# stores that gave nothing ("key base-url"), for the probe.
record_results() {
  python3 - "$STATE/pending.json" "$WORK/fresh.out" "$STATE/registry.jsonl" "$@" <<'PY'
import json, re, sys, time
pend_path, out_path, reg_path, keys = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
pending = json.load(open(pend_path))
reg = {json.loads(l)["key"]: json.loads(l) for l in open(reg_path) if l.strip()}
out = open(out_path, encoding="utf-8", errors="replace").read()
for k in keys:
    m = re.findall(r"\[crawl\] " + re.escape(k) + r": (.*)", out)
    p = pending.setdefault(k, {"since": time.time(), "why": "?"})
    if not m:
        continue                      # still being crawled
    p["last_try"] = time.time()
    p["result"] = m[-1][:200]
    if reg.get(k, {}).get("woo") and "0 found" in p["result"]:
        print(k, reg[k]["base"])
json.dump(pending, open(pend_path, "w"))
PY
}

# The fast path for new stores: every 10 minutes, compare the deployed store registry with the catalogue.
# A registered store with no rows yet, or whose own crawler file changed, is crawled at once on its own
# (same crawler, same politeness, same time limit) and merged as soon as it finishes. It never crawls a store
# the regular round is crawling at that moment, and the regular round skips the stores it is crawling.
# /data/status/pending.json lists the stores waiting for their first crawl, since when, and what happened.
fresh() {
  exec 6>/run/nexus-fresh.lock
  flock -n 6 || exit 0
  local image keys avail
  image=$(live_image) || return 0
  mkdir -p "$WORK" "$PUB/status"
  docker run --rm --network none "$image" python -c '
import hashlib, json, sys
from catalog.stores import STORES_BY_VERTICAL
seen = set()
for vertical, stores in STORES_BY_VERTICAL.items():
    for s in stores:
        if s.KEY in seen:
            continue
        seen.add(s.KEY)
        path = getattr(s, "__file__", None)
        h = hashlib.md5(open(path, "rb").read() if path else repr(s).encode()).hexdigest()
        base = getattr(s, "base", "") or getattr(s, "BASE", "") or ""
        print(json.dumps({"key": s.KEY, "vertical": vertical, "hash": h, "base": base,
                          "woo": type(s).__name__ == "WooStore"}))
' > "$STATE/registry.jsonl" 2>/dev/null || { log "could not read the store registry"; return 1; }
  keys=$(python3 - "$STATE/registry.jsonl" "$WORK/catalog.db" "$STATE/pending.json" "$STATE/store_hashes.json" \
           /home/ec2-user/il_crawl_running "$FRESH_BATCH" /home/ec2-user/il_crawl_times.json <<'PY'
import json, os, sqlite3, sys, time
reg_path, cat, pend_path, hash_path, running_path = sys.argv[1:6]
batch = int(sys.argv[6])
times_path = sys.argv[7]
reg = [json.loads(l) for l in open(reg_path) if l.strip()]
have = {}
try:
    # Read-only, and wait if a merge is writing: on 11 Dec a read during a merge came back empty, every live store
    # then looked new, and about 250 long-live stores were crawled again in the new-store lane.
    con = sqlite3.connect("file:%s?mode=ro" % cat, uri=True, timeout=120)
    have = dict(con.execute("SELECT store, COUNT(*) FROM products GROUP BY store").fetchall())
    con.close()
except Exception:
    have = {}
if len(have) < 50:
    sys.exit(0)          # the catalogue could not be read properly: decide nothing this time
def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}
pending, hashes, times = load(pend_path), load(hash_path), load(times_path)
try:
    running = {l.strip() for l in open(running_path) if l.strip()}
except OSError:
    running = set()
now = time.time()
todo = []
for r in reg:
    k = r["key"]
    changed = k in hashes and hashes[k] != r["hash"]
    if have.get(k):
        if changed:
            pending.setdefault(k, {"since": now, "why": "crawler changed"})
        else:
            pending.pop(k, None)
    else:
        pending.setdefault(k, {"since": now, "why": "no products yet"})
    hashes[k] = r["hash"]
    # A live store whose last crawl took 45 minutes or more belongs to the regular full round: under this lane's
    # 28-minute limit it saved fewer rows than it had (gardencenter, sipurpashut, ybook on 11 Dec, -11k products).
    # A live store whose crawler changed waits for the regular round too: a changed crawler may now take longer
    # (michlol moving to per-product price pages, about 70 minutes) and this lane would save it short.
    if have.get(k) and (changed or times.get(k, 0) >= 45 * 60):
        pending.pop(k, None)
        continue
    p = pending.get(k)
    if not p or k in running:
        continue
    # a store that came back empty is tried again after 6 hours, not every 10 minutes
    if p.get("last_try") and now - p["last_try"] < 6 * 3600 and not changed:
        continue
    todo.append(k)
# Every vertical moves: one store from each in turn (electronics, fashion, pharma, games, furniture ...).
# Inside a vertical, stores launched least often go first, then the ones waiting longest.
vertical = {r["key"]: r["vertical"] for r in reg}
lanes = {}
for k in sorted(todo, key=lambda k: (pending[k].get("starts", 0), pending[k].get("since", now))):
    lanes.setdefault(vertical.get(k, "?"), []).append(k)
todo = []
while any(lanes.values()):
    for v in list(lanes):
        if lanes[v]:
            todo.append(lanes[v].pop(0))
todo = todo[:batch]
for k in pending:
    pending[k]["vertical"] = vertical.get(k, "?")
for k in todo:
    pending[k]["starts"] = pending[k].get("starts", 0) + 1
for k in list(pending):
    if k not in {r["key"] for r in reg}:
        pending.pop(k)
json.dump(pending, open(pend_path, "w"))
json.dump(hashes, open(hash_path, "w"))
print(" ".join(todo))
PY
)
  publish_pending
  [ -n "$keys" ] || return 0
  avail=$(free -m | awk 'NR==2{print $7}')
  if [ "$avail" -lt 300 ]; then log "new stores waiting ($keys), only ${avail} MB memory available, later"; return 0; fi
  if [ "$(free_mb)" -lt "$MIN_FREE_MB" ]; then log "new stores waiting, only $(free_mb) MB disk free"; return 0; fi
  log "crawling now, on their own: $keys"
  exec 8>/run/nexus-merge.lock
  rm -f "$WORK/fresh.db"
  printf '%s\n' $keys > "$STATE/fresh_running"; chmod 644 "$STATE/fresh_running"
  docker run --rm --network host --cpu-shares 128 --memory "$FRESH_MEMORY" --memory-swap "$FRESH_MEMORY" -v "$WORK":/data \
    -e CATALOG_DB=/data/fresh.db -e CRAWL_PARALLEL="$FRESH_PARALLEL" -e CRAWL_KONIMBO_PARALLEL="$FRESH_KONIMBO" -e CRAWL_STORE_MINUTES=28 \
    -e CRAWL_SKIP_FILE=/regular/il_crawl_running -e PYTHONIOENCODING=utf-8 \
    -v /home/ec2-user:/regular:ro \
    "$image" python -m catalog.crawl all $keys > "$WORK/fresh.out" 2>&1 &
  # While the crawl runs (general stores FRESH_PARALLEL at a time, Konimbo shops in their own lane), it is checked
  # every minute: as soon as another store has finished, what is finished so far is merged and published. Merges
  # are at least 10 minutes apart, because each one makes the backend load the whole catalogue again.
  local crawl_pid=$! merged_stores=0 now_stores last_merge=0
  while kill -0 "$crawl_pid" 2>/dev/null; do
    sleep 60
    [ $(( $(date +%s) - last_merge )) -ge 600 ] || continue
    now_stores=$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(DISTINCT store) FROM products").fetchone()[0])' "$WORK/fresh.db" 2>/dev/null || echo 0)
    [ "$now_stores" -gt "$merged_stores" ] || continue
    python3 -c 'import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close()' "$WORK/fresh.db" "$WORK/fresh_part.db" 2>/dev/null || continue
    if flock -w 600 8; then
      image=$(live_image) && apply_merge fresh_part.db "new stores so far: $now_stores finished" && merged_stores=$now_stores
      last_merge=$(date +%s)
      flock -u 8
    fi
    rm -f "$WORK/fresh_part.db"
    record_results $keys > /dev/null
    publish_pending
  done
  wait "$crawl_pid"
  : > "$STATE/fresh_running"
  record_results $keys > "$WORK/fresh.probe"
  # A WooCommerce store that gave nothing: record what this server's address actually receives from it.
  local k base code
  while read -r k base; do
    [ -n "$k" ] || continue
    code=$(curl -s -m 30 -o /dev/null -w '%{http_code} %{size_download}B %{time_total}s' \
      -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36" \
      "$base/wp-json/wc/store/products?per_page=1" 2>&1)
    python3 -c 'import json,sys; p=json.load(open(sys.argv[1])); p[sys.argv[2]]["from_this_server"]=sys.argv[3]; json.dump(p,open(sys.argv[1],"w"))' \
      "$STATE/pending.json" "$k" "Store API answers: $code"
    log "$k gives nothing to this server; its Store API answers: $code"
  done < "$WORK/fresh.probe"
  if [ "$(count "$WORK/fresh.db")" -gt 0 ]; then
    flock -w 1500 8 || { log "merge lock busy, new stores merged with the next round"; return 0; }
    # The crawl above can take an hour: merge with the code that is live NOW, so a store switched off
    # meanwhile is not brought back by the older registry this run started with.
    image=$(live_image) || { log "no live image for the merge"; return 1; }
    apply_merge fresh.db "new stores: $keys"
    flock -u 8
  else
    rm -f "$WORK/fresh.db"; log "new stores gave no products: $keys"
  fi
  publish_pending
}

publish_pending() {
  python3 - "$STATE/pending.json" "$PUB/status/queue.txt" "$STATE/fresh_running" > "$PUB/status/pending.json.tmp" <<'PY' && mv "$PUB/status/pending.json.tmp" "$PUB/status/pending.json"
import json, sys, time
try:
    p = json.load(open(sys.argv[1]))
except Exception:
    p = {}
fmt = lambda t: time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(t)) if t else None
try:
    running = {l.strip() for l in open(sys.argv[3]) if l.strip()}
except OSError:
    running = set()
# The queue in one line: stores never tried yet, the one waiting longest, how many per vertical.
untried = {k: v for k, v in p.items() if not v.get("last_try")}
per = {}
for v in untried.values():
    per[v.get("vertical", "?")] = per.get(v.get("vertical", "?"), 0) + 1
line = "%d not yet crawled (%d of them being crawled now), %d tried and gave nothing" % (
    len(untried), len(running & set(untried)), len(p) - len(untried))
if untried:
    k = min(untried, key=lambda k: untried[k].get("since") or 0)
    line += "; waiting longest: %s, %.1f hours; by vertical: %s" % (
        k, (time.time() - (untried[k].get("since") or time.time())) / 3600,
        ", ".join("%s %d" % kv for kv in sorted(per.items())))
open(sys.argv[2], "w").write(line + "\n")
print(json.dumps({k: {"since": fmt(v.get("since")), "why": v.get("why"), "vertical": v.get("vertical"), "last_try": fmt(v.get("last_try")),
                      "result": v.get("result"), "from_this_server": v.get("from_this_server")}
                  for k, v in sorted(p.items())}, ensure_ascii=False, indent=1))
PY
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
  sample)  sample; [ $(( 10#$(date +%M) % 5 )) -eq 0 ] && status ;;   # the status page is never older than 5 minutes
  fresh)   fresh; status ;;
  secupdate) secupdate; status ;;
  grocery) grocery; status ;;
  grocery_extras) grocery_extras ;;
  probe) probe run ;;
  fx) fx; catreport ;;
  *) echo "usage: jobs.sh install|merge|monitor|status"; exit 2 ;;
esac
