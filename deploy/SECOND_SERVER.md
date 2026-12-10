# A second small server for crawling — plan (nothing has been created)

Written 2026-12-10. Prices are from AWS's own price list for il-central-1
(`https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/il-central-1/index.json`, published
2026-12-09) and the public-IPv4 price from `https://aws.amazon.com/vpc/pricing/`. A month is 730 hours.

## Why

The Tel Aviv server (t3.small: 2 vCPU, 1.9 GB RAM, 8 GB disk) runs the backend, Caddy, the scraper service, the
crawl, the merge and the monitor. Two of its limits have shown up:

- **Disk**: 8 GB, now 90-94% used. When free space drops below the updater's gate (700 MB), deploys and merges
  stop and the catalogue stops refreshing.
- **Memory**: while a crawl round runs, only about 250-320 MB stay available next to the backend (300-430 MB),
  so the crawl cannot run many stores at once. The 20 big Konimbo shops need more.

## Cheaper first step (recommended before, or instead of, a second server)

Grow the existing disk from 8 GB to 20 GB. It is online (no stop, no downtime): console > EC2 > Volumes > select
the 8 GB volume > Modify volume > 20 GB; then on the server `sudo growpart /dev/nvme0n1 1 && sudo xfs_growfs /`.
Cost: 12 GB x $0.1056 = **+$1.27 per month**. This ends the disk emergency. It does not give more memory. The
AWS free plan allows only t3.micro and t3.small, so the instance itself cannot be made bigger.

## What a second server costs (official il-central-1 prices)

| Item | Price | Per month |
|---|---|---|
| t3.small, Linux (2 vCPU, 2 GiB) | $0.024 / hour | $17.52 |
| t3.micro, Linux (2 vCPU, 1 GiB) | $0.012 / hour | $8.76 |
| Public IPv4 address (needed for the crawl to reach the stores) | $0.005 / hour | $3.65 |
| gp3 disk, 20 GB | $0.1056 / GB-month | $2.11 |

- t3.small crawler: 17.52 + 3.65 + 2.11 = **about $23.3 per month**. t3.micro: about $14.5 (1 GB is too tight for
  Konimbo at scale; not recommended).
- The existing server costs about 17.52 + 3.65 + 0.84 = $22.0 per month. Both together: about **$45 per month**.
- The account has a $100 credit: that is **about 2.2 months** for both servers. After the credit the owner pays
  by card. This is the decision the owner is really making.
- An Elastic IP would cost the same $0.005/hour as the auto-assigned address, but the crawler does not need a fixed
  address (nothing connects to it from outside; the main server reaches it by private address).

## Design

```
 stores  <-- crawl ---  [crawler box]  --- merged catalogue file (private network) --->  [current box: backend]
                         crawl.sh, merge, fresh path, tuner                              Caddy, backend, scraper, monitor
```

**On the crawler box (new, t3.small, Amazon Linux 2023, 20 GB gp3):** Docker, the same repo image, `crawl.sh`
looping (next round 30 minutes after the previous one ends), the merge (`apply_merge`: merge.py rules, 24-hour
stale-store drop, the 60% guard), the new-store fast path, the sampler/tuner, and a tiny file server on port 8200
that serves `catalog/catalog.db.gz` and the status page. No backend, no Caddy, no domain, no certificate.

**On the current box (unchanged):** backend (two slots), Caddy and the sslip.io name, the scraper on port 8000
(live scraping routes for KSP/Ivory/Terminal X/Nike/Adidas that the backend calls), the monitor, the auto-update.
It no longer crawls or merges. `CATALOG_DATA_URL` in `/etc/nexus/backend.env` is set to
`http://<crawler private ip>:8200/catalog/catalog.db.gz`; `update.sh` already restarts the backend when that file
changes, and the backend's refresh keeps serving its last good catalogue whenever the download fails.

**Network:** both instances are in the same VPC and subnet, so they talk over private addresses. The existing
security group (`default`, sg-0342ecb61fad9d447) already has an "all traffic from itself" rule. If the new instance
uses the same group, **no new rule is needed** and port 8200 is never open to the internet. The group's public
rules (22, 80, 443, 8000) would also apply to the new box, but nothing listens on 80, 443 or 8000 there.
Port 22 stays for EC2 Instance Connect.

**Why a pull, not a push:** the backend box downloads the file; the crawler box holds no keys to the backend box,
and the backend box holds none for the crawler. Nothing secret is copied between them and no GitHub token is
needed anywhere. The crawler box needs only outbound internet.

**Side benefit / experiment:** a different public address may be treated differently by the stores that refuse the
current one (`electricshop`, `liorelectric`, `hashmalprice`, `sirius` give nothing to the current address). It may
or may not help; it is a free test once the box exists.

## What I build once the owner approves (about a day of work, all in `deploy/`)

1. A `role` file (`/etc/nexus/role` = `crawler` or `backend`) read by `setup.sh`, `update.sh` and `jobs.sh`:
   the crawler role builds the image but runs no backend or Caddy; it installs the crawl, merge, fresh, sample and
   file-server units only. `merge` reads the local crawl database directly instead of the scraper URL.
2. The backend role switches its merge timer off when `CATALOG_DATA_URL` points elsewhere.
3. The status page of the crawler box, fetched by the monitor, so a dead crawler shows up within the hour.

## Failure plan

- **Crawler box down or stuck:** the site keeps serving the last catalogue. The monitor reports "catalogue not
  updating" after 12 hours (it already does) and the crawler's status page shows its last round. Stores older than
  24 hours are dropped only by the merge, so while the crawler is down nothing is dropped; the monitor's
  `catalog_stale` fault is the alarm.
- **Crawler box rebooted:** timers and Docker are enabled at boot; the next round starts 5 minutes after boot.
- **Rollback:** unset `CATALOG_DATA_URL` on the backend box (it falls back to its own local merge) and re-enable
  its crawl timer; the old setup is untouched during the whole migration (the new box runs alongside for a few
  rounds first, with the backend still reading its own file).

## Steps for the owner in the AWS console (I cannot do these)

1. Sign in to the console, region **Israel (Tel Aviv) il-central-1**.
2. EC2 > Launch instance: name `nexus-crawler`; image **Amazon Linux 2023**; type **t3.small**; key pair: none
   needed (connect with EC2 Instance Connect); network: the **same VPC and subnet** as `i-012bf39ad467da420`;
   auto-assign public IP: **enable**; security group: **select existing > default** (sg-0342ecb61fad9d447);
   storage: **20 GiB gp3**. Launch.
3. Tell me the new instance id (or open the browser terminal for it: Connect > EC2 Instance Connect). I do the rest
   from the terminal: install, verify, run side by side, switch the backend, watch two rounds.
4. Optional, cheaper first: do the disk growth above on the current server right now.
5. Decide whether to continue paying after the $100 credit (about 2 months for both servers).
