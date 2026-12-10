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

## Price, photo, and where a price comes from

- **Price:** a stored menu costs no request; missing ones are read at search time, up to 30, five at a time, within 10 seconds. If Mishloha's catalogue server gives no menu, the price is read from the restaurant's own ordering page (`order.plweb.online/wl/{id}` — every Mishloha restaurant has one; the row then says "אתר המסעדה" and links there). A restaurant still without a price gets `price_missing: true` and is always sorted after every priced result.
- **Photo:** `image` is the dish photo where the source publishes one, else the restaurant's photo or logo. Only the URL is kept; the file is never copied. Mishloha's empty placeholder is treated as no photo.
- Measured on 2026-12-10, first search in each city with nothing stored (burger Haifa, pizza Jerusalem, sushi Tel Aviv, schnitzel Petah Tikva, shawarma Be'er Sheva): 122 results, 120 with a price (98%), 121 with a photo (99%; 115 a dish photo), 3–8 seconds each.

## Delivery fee, minimum and time: where they come from

The marketplace listing card is not reliable for the fee (it showed "משלוח חינם" for a restaurant whose own page says ₪18 and a ₪75 minimum). So:

- Fee, minimum and time are read from the restaurant's own ordering page (`order.plweb.online/wl/{id}`): "₪18 משלוח", "₪12-18 משלוח", "₪70-140 מינימום", "30-55 דקות למשלוח".
- **One total decides the order and the label:** `total` = dish + the lower end of the fee. Rows are sorted by it (ties by `total_max`), and the first row carries `cheapest: true`; the page prints that flag and never computes it. A range is printed as a range (`fee_text` "משלוח 0–32 ₪", `total_from: true`, `total_max`); a range that starts at 0 is never "free". Many pages print such ranges (the fee depends on distance).
- The minimum can be a range too ("₪60-100 מינימום" → `min_text` "מינימום 60–100 ₪"); a dish under the lower minimum carries `min_note` "מתחת למינימום ההזמנה (₪60)".
- "משלוח חינם" in the query is a filter: only restaurants whose own page says free. An empty answer always says why in `notes`.
- A whole dish is chosen before a half portion, a small one or single pieces (`dishes.LESSER`).
- `other_city: true` marks a restaurant that sits in a neighbouring town of the searched city.
- Listing fee only (page not read yet): a lower bound, "משלוח מ-10 ₪". Listing "free" only: fee unknown, `total` null, row sorted after every full total.
- These pages are slow (1–4 MB), so by default (`FOOD_TERMS_MODE=later`) a search prices dishes from the fast catalogue server and the own pages are read right after it in the background, one every 2 seconds, and kept (cache; `food.db` when stored). The daily ingest reads them directly. `FOOD_TERMS_MODE=now` reads them inside the search (20–50 s).
- A restaurant whose own city is far from the searched city is dropped even if the listing shows it (`dishes.NEIGHBOURS`).
- Dish choice (`search.pick_dish`): type must match; a stated size must be in the title, otherwise the restaurant is not a result; deal lines ("… ב 24.1 ₪", "1+1") and sides are out; a dish named after the type beats one only filed in its category; anything under half the restaurant's usual price for that dish is treated as a side or a single piece.

## Manners toward live sources

One hard cap for all shoppers together, 60 requests a minute (`FOOD_LIVE_PER_MINUTE`); a 15-minute in-memory cache of answers (at most 300, dropped on expiry); 8 s timeout; a 401 / 403 / 429 / challenge is "refused" and never retried around; off switches `FOOD_LIVE_MISHLOHA=0`, `FOOD_LIVE_WHITELABEL=0`, `FOOD_INGEST_CLICKEAT=0`.

## Files

- `db.py` — `food.db`: catalogue tables (`restaurants`, `zones`, `dishes`) for stored sources, `directory` for the index.
- `ingest.py` — daily refresh: `python -m food.ingest --chains` (about 27 pages for Oshi Oshi) and `python -m food.ingest --mishloha "פתח תקווה,תל אביב" --max-menus 100` (city pages, then only menus older than a day, 5 s apart; a refusal ends the run; dishes rewritten only when the menu changed). Menus read live for a shopper's search are kept the same way.
- `live.py` — the only door to live sources: cap, cache, counters. `sources/` — parsers (`mishloha`, `whitelabel`, `clickeat`).
- `query.py`, `dishes.py` — rules: dish type, size, cuisine, city, street, kosher, budget, delivery / pickup. No model call.
- `search.py` — merges stored and live rows into one list, one dish per restaurant, sorted by dish + delivery.
- `router.py` — `POST /food/search {"q": "...", "limit": 20}`, `GET /food/health`.
- `tests/` — 53 tests, fixtures only: `python -m unittest food.tests.test_food`. `fixtures/smoke_search.json` is the recorded answer of the real search "שניצל בפתח תקווה".
- `smoke.py` — manual check against the real sources: `python -m food.smoke "שניצל בפתח תקווה"`

Wire-up (integrator): `from food.router import router as food_router; app.include_router(food_router)`. Cron on the server: both ingest commands once a day.

## Honest limits

- **A city is required.** Without one the search asks nobody and says so.
- **Stored catalogue today is one chain.** No other open ordering site with terms that allow it was found yet; each new one is a parser plus a line in `STORED_SOURCES`.
- Oshi Oshi is stored as one restaurant with its delivery cities; prices are the base menu prices (the site also has per-branch overrides for add-ons, not read).
- If Mishloha cannot be reached, the index still lists known restaurants with links, without prices, and says so.
- **Address:** no open source takes a street from outside. Fee and minimum are per city; the answer says so and says the street was not sent.
- **Stored menus cost no request; up to 30 more are read live per search.** Restaurants beyond that are listed after them with fee and link but no dish price, and a note says how many. A second search for the same city and dish within 15 minutes costs nothing.
- The cap of 60 requests a minute is our own choice (the terms forbid only "unreasonable load"); about four fresh searches a minute are fully priced.
- **The cheapest row is sometimes a side dish** filed under the main category (a garlic bread under "pizzas"). The rules drop the common ones; it is not solved.
- **No new ordering vendor was connected in this round.** Checked on 2026-12-10: Pizza Hut and Sushi Bar (WooCommerce) do not expose the store API (404); McDonald's ordering site and Domino's load their menus inside the app only; Tabit Order, Beecomm and Atmos likewise; Foodbox refuses (403).
- **Same dish** = dish type + size word in the title. Delivery time is rarely on the card. Add-ons and deals are not priced.
- The chain branch fee and minimum are the ones printed on the branch page.

## Environment

`FOOD_DB`, `FOOD_LIVE_MISHLOHA`, `FOOD_LIVE_WHITELABEL`, `FOOD_INGEST_CLICKEAT` (`0` = off), `FOOD_LIVE_PER_MINUTE` (60), `FOOD_LIVE_CACHE_SECONDS` (900), `FOOD_LIVE_MENUS_PER_SEARCH` (30), `FOOD_PARALLEL_READS` (5), `FOOD_SEARCH_SECONDS` (10), `FOOD_LIVE_TIMEOUT` (8), `FOOD_INGEST_PAUSE` (5), `FOOD_USER_AGENT` (generic, no contact detail).

## Server (t3.small)

`food.db` is under 1 MB today (one chain, ~2,000 dishes; the index grows by a row per restaurant seen, a few hundred KB at most). Daily job: ~27 requests, 3 minutes, one page in memory at a time. A fresh live search takes 3–8 seconds; a cached one is instant. The cap is per process: one worker, or divide `FOOD_LIVE_PER_MINUTE` by the number of workers.
