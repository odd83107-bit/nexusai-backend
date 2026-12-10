# food/ — one food catalogue, two ways of reading it

Self-contained package (Python 3.9+, standard library only; FastAPI only for `router.py`).

**Owner's decision, 2026-12-10:** Mishloha menus are stored too. Section 9.7 forbids "איסוף שיטתי של מידע לצורך הקמת מאגרי מידע עצמאיים או מתחרים"; the owner reads this as aimed at building a rival or resold database, which is not our purpose (we display and send buyers to Mishloha). Mishloha may read it otherwise: the consent message still goes out, and `FOOD_STORE_MISHLOHA=0` returns Mishloha to index + live only (then delete its rows: `DELETE FROM dishes WHERE restaurant_id LIKE 'mishloha:%'`, same for `zones`, `restaurants`).

**For the shopper it is one catalogue.** "שניצל בפתח תקווה" returns dishes with price, restaurant, delivery fee and minimum, cheapest total first, whichever source they come from. Only the storage differs: where a source's terms do not forbid collection, its menu is kept in `food.db` and refreshed daily (the row says "עודכן ב-<date>"); where the terms forbid building a database (Mishloha), we keep only an index of restaurants — name, city, cuisine, kashrut, link — and read dishes and prices at the moment of the search (the row says "נבדק לפני X דקות"). The page looks the same either way.

## Where each source ended up, and why

| Source | Kept in `food.db` | Read live | Why |
|---|---|---|---|
| Oshi Oshi (click-eat system, `delivery.oshioshi.co.il`) | Menu, prices, delivery fee and minimum per city | — | robots.txt: `User-agent: *` / `Disallow:` (empty). Terms (popup on the site): one clause on rights — "כל מידע … כל התכנים … וכל זכויות הקניין הרוחני הקשורות בהם … הינם רכושה של החברה" — and no clause on copying, automated reading, commercial use or databases. Prices are shown as facts with a link to the chain's own site, as with stores |
| Mishloha marketplace | Menus and prices (kept up to a day), cities served with fee and minimum, plus the index | A menu not stored yet or older than a day; the city page on every search (fee, minimum, open / closed) | Terms 9.7 allow "איתור, אינדוקס, הצגה, ציטוט וסיכום … והפניית משתמשים לאתר" and forbid "איסוף שיטתי של מידע לצורך הקמת מאגרי מידע עצמאיים או מתחרים … אלא אם ניתן לכך היתר מפורש" |
| Chains on Mishloha's ordering system (Burger King, American Pizza) | Nothing | Branch list + the one branch page, when a shopper names the chain and a city | Same robots.txt as Mishloha; no terms of its own found, so Mishloha's are applied. Not confirmed with Mishloha |
| Wolt, 10bis | — | — | Terms forbid collection; cooperation emails only |
| Tabit Order, Beecomm, Atmos, sites behind 403 / challenge | — | — | Menu only inside the ordering flow, or refused |

The index is filled only from city pages already read for shoppers' searches — never by a crawl. It holds no dish, price or fee (a test checks the columns), and `db.save_catalogue` refuses any source outside `STORED_SOURCES`.

Mishloha robots.txt (same file on www.mishloha.co.il, order.plweb.online, order.burgerking.co.il): `Allow: /`, `Disallow: *?changes=*`, `Disallow: /mobile/`, `Content-Signal: search=yes, ai-input=yes, ai-train=no`.

## Manners toward live sources

One hard cap for all shoppers together, 60 requests a minute (`FOOD_LIVE_PER_MINUTE`); a 15-minute in-memory cache of answers (at most 300, dropped on expiry); 8 s timeout; a 401 / 403 / 429 / challenge is "refused" and never retried around; off switches `FOOD_LIVE_MISHLOHA=0`, `FOOD_LIVE_WHITELABEL=0`, `FOOD_INGEST_CLICKEAT=0`.

## Files

- `db.py` — `food.db`: catalogue tables (`restaurants`, `zones`, `dishes`) for stored sources, `directory` for the index.
- `ingest.py` — daily refresh: `python -m food.ingest --chains` (about 27 pages for Oshi Oshi) and `python -m food.ingest --mishloha "פתח תקווה,תל אביב" --max-menus 100` (city pages, then only menus older than a day, 5 s apart; a refusal ends the run; dishes rewritten only when the menu changed). Menus read live for a shopper's search are kept the same way.
- `live.py` — the only door to live sources: cap, cache, counters. `sources/` — parsers (`mishloha`, `whitelabel`, `clickeat`).
- `query.py`, `dishes.py` — rules: dish type, size, cuisine, city, street, kosher, budget, delivery / pickup. No model call.
- `search.py` — merges stored and live rows into one list, one dish per restaurant, sorted by dish + delivery.
- `router.py` — `POST /food/search {"q": "...", "limit": 20}`, `GET /food/health`.
- `tests/` — 33 tests, fixtures only: `python -m unittest food.tests.test_food`. `fixtures/smoke_search.json` is the recorded answer of the real search "שניצל בפתח תקווה".
- `smoke.py` — manual check against the real sources: `python -m food.smoke "שניצל בפתח תקווה"`

Wire-up (integrator): `from food.router import router as food_router; app.include_router(food_router)`. Cron on the server: both ingest commands once a day.

## Honest limits

- **A city is required.** Without one the search asks nobody and says so.
- **Stored catalogue today is one chain.** No other open ordering site with terms that allow it was found yet; each new one is a parser plus a line in `STORED_SOURCES`.
- Oshi Oshi is stored as one restaurant with its delivery cities; prices are the base menu prices (the site also has per-branch overrides for add-ons, not read).
- If Mishloha cannot be reached, the index still lists known restaurants with links, without prices, and says so.
- **Address:** no open source takes a street from outside. Fee and minimum are per city; the answer says so and says the street was not sent.
- **Stored menus cost no request; up to 15 more are read live per search.** Restaurants beyond that are listed after them with fee and link but no dish price, and a note says how many. A second search for the same city and dish within 15 minutes costs nothing.
- The cap of 60 requests a minute is our own choice (the terms forbid only "unreasonable load"); about four fresh searches a minute are fully priced.
- **Same dish** = dish type + size word in the title. Delivery time is rarely on the card. Add-ons and deals are not priced.
- The chain branch fee and minimum are the ones printed on the branch page.

## Environment

`FOOD_DB`, `FOOD_LIVE_MISHLOHA`, `FOOD_LIVE_WHITELABEL`, `FOOD_INGEST_CLICKEAT` (`0` = off), `FOOD_LIVE_PER_MINUTE` (60), `FOOD_LIVE_CACHE_SECONDS` (900), `FOOD_LIVE_MENUS_PER_SEARCH` (15), `FOOD_LIVE_TIMEOUT` (8), `FOOD_INGEST_PAUSE` (5), `FOOD_USER_AGENT` (generic, no contact detail).

## Server (t3.small)

`food.db` is under 1 MB today (one chain, ~2,000 dishes; the index grows by a row per restaurant seen, a few hundred KB at most). Daily job: ~27 requests, 3 minutes, one page in memory at a time. A fresh live search takes 3–8 seconds; a cached one is instant. The cap is per process: one worker, or divide `FOOD_LIVE_PER_MINUTE` by the number of workers.
