#!/bin/bash
# One-time setup of the backend on the Tel Aviv server (Amazon Linux 2023). Safe to run again.
#   sudo bash setup.sh [<render api key> <render service id>]
# With the two arguments, the backend's environment variables are copied from the Render service into
# /etc/nexus/backend.env (root-only). Without them the existing file is kept.
# Leaves alone: the scraper service on port 8000, the crawl script and its timer, ~/il_catalog.db.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

command -v docker >/dev/null || dnf install -y -q docker
systemctl enable --now docker

mkdir -p /etc/nexus/caddy /opt/nexus /var/lib/nexus
chmod 700 /etc/nexus

if [ -n "${1:-}" ] && [ -n "${2:-}" ]; then
  umask 077
  curl -fsS -m 30 -H "Authorization: Bearer $1" "https://api.render.com/v1/services/$2/env-vars?limit=100" \
    | python3 -c '
import json, sys
skip = {"PORT", "ISRAEL_SCRAPER_URL"}   # set here: local port per slot, and the scraper is on this same machine
for item in json.load(sys.stdin):
    var = item.get("envVar", item)
    if var["key"] not in skip:
        print("%s=%s" % (var["key"], var["value"]))
print("ISRAEL_SCRAPER_URL=http://127.0.0.1:8000")
' > /etc/nexus/backend.env
  echo "env file written: $(wc -l < /etc/nexus/backend.env) variables"
fi
[ -s /etc/nexus/backend.env ] || { echo "missing /etc/nexus/backend.env"; exit 1; }
chmod 600 /etc/nexus/backend.env

install -m 755 "$HERE/update.sh" /opt/nexus/update.sh

cat > /etc/systemd/system/nexus-update.service <<'EOF'
[Unit]
Description=Bring the backend to the latest commit of main
After=docker.service network-online.target
Requires=docker.service

[Service]
Type=oneshot
ExecStart=/opt/nexus/update.sh
TimeoutStartSec=1800
EOF
cat > /etc/systemd/system/nexus-update.timer <<'EOF'
[Unit]
Description=Check GitHub for a new backend version every 3 minutes

[Timer]
OnBootSec=45
OnUnitInactiveSec=180

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now nexus-update.timer
echo "setup done; first build starts now: tail -f /var/log/nexus-deploy.log"
systemctl start --no-block nexus-update.service
