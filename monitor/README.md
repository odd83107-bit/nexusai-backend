# monitor – the automatic shopper

Searches the live site the way customers do, every hour, and reports what is broken.

- **The report (Hebrew):** https://github.com/odd83107-bit/nexusai-backend/blob/monitor-data/monitor/reports/latest.md
- **Runs:** GitHub Actions → "Shopper monitor" (`.github/workflows/monitor.yml`), hourly and on demand.
  The job ends as failed when the status is "תקלה חמורה", so GitHub emails the owner.
- **Reports live on the `monitor-data` branch**, never on `main` (a push to `main` would redeploy the backend).

## Files

| File | What |
|---|---|
| `queries.json` | The searches and what a good answer is. Edit this when an expectation is wrong or a vertical goes live. |
| `shopper.py` | Runs the searches and the checks, writes the reports. Standard library + `httpx`. |
| `reports/latest.md` | The report in Hebrew (on `monitor-data`). |
| `reports/latest.json` | The same, machine-readable: every search, every link checked, every fault. |
| `reports/history.jsonl` | One summary line per run. |
| `reports/state.json` | What was failing last run – this is how a fault keeps the same identity run after run. |

## Running by hand

```
pip install httpx
python monitor/shopper.py                      # against the default backend
python monitor/shopper.py http://HOST:8000     # another backend; or set ACTOLYX_API
python monitor/shopper.py --limit 30 --out /tmp/try
```

The backend address is a setting: the `ACTOLYX_API` repository variable (Settings → Secrets and variables →
Actions → Variables) overrides the default in `shopper.py`. Change it when the backend moves.

## What is checked

1. **Each search in `queries.json`** – seconds, number of results, the product type in every one of the top
   results, no accessory or other product type in the lead, size in range, brand share, model code first.
2. **Every answer** – each card has title, price, store, image and link; prices parse; the "cheapest" pick is
   the cheapest of the picks and "premium" is not cheaper than the others; `comparison_text` agrees with
   `other_offers`; no product twice; no promo text or HTML entities in titles; no price far from the rest.
3. **About 30 store links per run** – one request per link, at most two per store, our `utm_` tags removed so
   the visit is not counted as a customer we sent. The page must load and show our price. A store that
   blocks automatic requests is counted as "blocked", not as a fault.
4. **The backend** – `/health`; `/catalog/stats` (a store that lost more than a third of its products, data
   older than 12 hours); `/monitor/searches` (real customer searches that failed, were slow or came back
   empty; the monitor's own searches are left out by their text).

## Rules worth knowing

- A fault is identified by its kind and its search (or store, or link), so it reads the same run after run and
  "failing since" is real.
- A fault seen for the first time is **transient** (a deploy window) and does not count; if it fails again in
  the next run it becomes a fault. A link that failed is re-checked in the next run.
- `expected_today: false` – the vertical is not live yet, or the product is not in the catalogue today.
  Failures there are listed as "not live yet". A rotating sample of 40 of them runs each hour.
  When a vertical goes live, set `expected_today` to `true`.
- Status "תקלה חמורה" only when: `/health` fails three times; a quarter of the searches fail or come back
  empty in one run; ten searches fail or are empty two runs in a row; the catalogue has not been crawled
  for 12 hours; real customers get errors; or three stores lost a third of their products.
