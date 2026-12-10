# A second small server for crawling — plan (nothing has been created)

Written 2026-12-10. Prices are from AWS's own price list for il-central-1
(`https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/il-central-1/index.json`, published
2026-12-09) and the public-IPv4 price from `https://aws.amazon.com/vpc/pricing/`. A month is 730 hours.

## Where things stand (2026-12-10)

The disk problem is solved: the volume was grown from 8 to 50 GiB on 2026-12-10 (43 GB free). What is left is
**memory**. Measured on the t3.small (1.9 GB) while a crawl round runs at 6 stores in parallel:

- memory available: 250-460 MB (lowest sample 248 MB); the backend holds 300-430 MB, the crawl up to ~600 MB;
- CPU load: 0.2-1.4 on 2 vCPU, so the processor is not the limit;
- local search time during the crawl: 20-150 ms per request, so the site itself is not slowed yet.

So more stores in parallel (the 20 large Konimbo shops) and more backend capacity for many users both need RAM.

## Two options compared (official il-central-1 prices, 730 hours a month)

| | A. Second t3.small, crawling only | B. One larger box for everything |
|---|---|---|
| Added cost per month | **+$23.3** (instance 17.52 + public IPv4 3.65 + 20 GB disk 2.11) | t3.medium 4 GB: **+$17.5** (34.97 - 17.52); t3a.medium 4 GB: **+$13.8** (31.32); t4g.medium 4 GB (ARM): **+$10.7** (28.18) |
| Total per month (with the 50 GB disk, $5.28, and the address, $3.65) | about $49.7 | about $43.9 / $40.3 / $37.1 |
| Memory gained | +2 GB for the crawl; the backend gets back ~600 MB | +2 GB shared by backend and crawl |
| Helps the crawl | yes | yes |
| Helps many users at once | a little (the backend is alone on its box) | yes: room for a second backend worker and a bigger catalogue |
| Work needed | about a day of code (roles, file pull over the private network), a migration, two machines to watch | none in code. t3.medium / t3a.medium: stop, change type, start (about 2-5 minutes of downtime; address and disk stay). t4g is ARM: a new instance and a reinstall, untested with this image |
| AWS free-plan limit | allowed (t3.small) | **not allowed**: the free plan offers only t3.micro and t3.small. Needs the account moved to the paid plan first (owner's decision; check in Billing what happens to the remaining credit) |

**What the measurements support: B.** The one scarce resource is memory, on one machine; a 4 GB instance fixes it
for both the crawl and the site, costs less than a second server, and adds no moving parts. A splits the work
across two machines to solve the same shortage and helps visitors only indirectly. Choose A only if the account
must stay on the free plan. Neither option fits "+$10" exactly: the closest are t4g.medium (+$10.7, but a
migration to ARM) and t3a.medium (+$13.8, a type change in place). My pick: **t3a.medium, changed in place**.

The $100 credit lasts about 2.5 months at $40 a month, about 2 months at $50.

## What a second server costs (official il-central-1 prices)

| Item | Price | Per month |
|---|---|---|
| t3.small, Linux (2 vCPU, 2 GiB) | $0.024 / hour | $17.52 |
| t3.micro, Linux (2 vCPU, 1 GiB) | $0.012 / hour | $8.76 |
| Public IPv4 address (needed for the crawl to reach the stores) | $0.005 / hour | $3.65 |
| gp3 disk, 20 GB | $0.1056 / GB-month | $2.11 |

- t3.small crawler: 17.52 + 3.65 + 2.11 = **about $23.3 per month**. t3.micro: about $14.5 (1 GB is too tight for
  Konimbo at scale; not recommended).
- The existing server costs 17.52 + 3.65 + 5.28 (50 GB disk) = $26.5 per month. Both together: about **$50 per month**.
- The account has a $100 credit: **about 2 months** for both servers. After the credit the owner pays by card.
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
4. Decide whether to continue paying after the $100 credit (about 2 months for both servers).

## Steps for option B instead (larger instance, in place)

1. Billing: move the account to the paid plan if the console refuses the type (the free plan allows only t3.micro
   and t3.small); check there what happens to the remaining credit.
2. EC2 > Instances > `i-012bf39ad467da420` > Instance state > **Stop**. Wait for "stopped".
3. Actions > Instance settings > **Change instance type** > `t3a.medium` (or `t3.medium`) > Apply.
4. Instance state > **Start**. The Elastic IP, the disk and everything on it stay. Docker, the backend, Caddy and
   all timers start by themselves at boot; the site is back in 2-5 minutes (the backend loads the catalogue first).
5. Tell me: I raise the backend's memory limit and the crawl's parallelism and watch a full round.
