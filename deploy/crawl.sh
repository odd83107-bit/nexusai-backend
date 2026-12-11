#!/bin/bash
# One crawl round on the Tel Aviv server. Started by ilcrawl.timer: jobs.sh points ilcrawl.service here with a
# systemd drop-in (/etc/systemd/system/ilcrawl.service.d/nexus.conf). ~/il_crawl.sh is left in place; removing
# the drop-in and running `systemctl daemon-reload` brings it back.
#
# Same work as ~/il_crawl.sh, plus:
#   - the number of stores crawled at once is read from /var/lib/nexus/crawl.parallel (jobs.sh tunes it);
#   - each store's duration is kept in ~/il_crawl_times.json, so the longest stores start first next round;
#   - "[round] start" / "[round] end" lines in ~/il_crawl.log, which jobs.sh uses to measure the round.
# A round that is still running when the timer fires again is left to finish: the new round is skipped.
set -u
H=/home/ec2-user
LOG=$H/il_crawl.log
REPO=odd83107-bit/nexusai-backend

if pgrep -f "python3 -m catalog.crawl" >/dev/null; then
  echo "[round] skipped $(date -u +%FT%TZ): the previous round is still running" >> "$LOG"
  exit 0
fi
K=$(cat /var/lib/nexus/crawl.konimbo 2>/dev/null)
[[ "$K" =~ ^[0-9]+$ ]] && [ "$K" -ge 1 ] && [ "$K" -le 30 ] || K=8
P=$(cat /var/lib/nexus/crawl.parallel 2>/dev/null)
[[ "$P" =~ ^[0-9]+$ ]] && [ "$P" -ge 1 ] && [ "$P" -le 40 ] || P=6

# Every third round is "full" (slow stores included); the others are "fast". The counter advances at the start, so a
# round that dies still counts. /var/lib/nexus/crawl.slowevery changes the 3 (0 = every round is full).
E=$(cat /var/lib/nexus/crawl.slowevery 2>/dev/null); [[ "$E" =~ ^[0-9]+$ ]] || E=3
N=$(cat /var/lib/nexus/crawl.roundno 2>/dev/null); [[ "$N" =~ ^[0-9]+$ ]] || N=1   # the round after this change is a fast one
echo $(( N + 1 )) > /var/lib/nexus/crawl.roundno
KIND=full; [ "$E" -gt 1 ] && [ $(( N % E )) -ne 0 ] && KIND=fast

cd "$H" || exit 1
rm -rf nexus.new && mkdir nexus.new \
  && curl -fsSL -m 180 "https://codeload.github.com/$REPO/tar.gz/refs/heads/main" | tar xz -C nexus.new --strip-components=1 \
  && rm -rf nexus && mv nexus.new nexus || { echo "[round] download failed $(date -u +%FT%TZ)" >> "$LOG"; exit 1; }

echo "[round] start $(date -u +%FT%TZ) parallel=$P konimbo=$K kind=$KIND" >> "$LOG"
cd "$H/nexus" && CATALOG_DB=$H/il_catalog.db CRAWL_PARALLEL=$P CRAWL_KONIMBO_PARALLEL=$K CRAWL_SLOW_PARALLEL=40 CRAWL_SLOW_EVERY=$E CRAWL_ROUND_NO=$N CRAWL_STORE_MINUTES=170 CRAWL_TIMES=$H/il_crawl_times.json \
  CRAWL_RUNNING_FILE=$H/il_crawl_running CRAWL_SKIP_FILE=/var/lib/nexus/fresh_running \
  PYTHONIOENCODING=utf-8 python3 -m catalog.crawl all >> "$LOG" 2>&1
echo "[round] end $(date -u +%FT%TZ) parallel=$P code=$?" >> "$LOG"
