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

Two places state delivery terms, and they differ in meaning:

- **The city listing** (`/{category}/משלוחים/{city}`): the fee, minimum and time **for the searched city**. This is what a shopper in that city pays. Its "free" is not reliable (a listing said free where the restaurant's page said ₪18).
- **The restaurant's own page**: one firm value ("₪18 משלוח") or a range over **all its delivery zones** ("₪3-22 משלוח", "₪1-90 מינימום", "1-100 דקות למשלוח"). The low end of such a range is a filler, not a price: read as data it produced "₪48" for a shawarma restaurant whose city fee is ₪22 (₪67 in total), and "משלוח ₪1, מינימום ₪1, 1–100 דק'" for one whose city listing says ₪22 / ₪90 / 60–90 minutes.

`search.delivery_terms` merges them in one fixed order of trust: a firm value on the page; else the city listing; else the page range, **shown as a range and never added up** ("משלוח 3–22 ₪, לפי המרחק", no total, sorted after every firm total). A minimum or a time whose low end is 0 or 1 is never shown. The same function runs for live rows and stored rows (the zone table keeps the city's fee, minimum and time), so two reads of one restaurant agree.

- `total` = dish + the fee above. Rows are sorted by it (ties by `total_max`) and the first row carries `cheapest: true`; the page prints that flag and never computes it. The searched city's own restaurants come before neighbouring towns' (`other_city`); priced rows before unpriced ones.
- The page's own terms are read right after a search in the background (`FOOD_TERMS_MODE=later`, default) on a budget of a third of the cap, and kept in cache and `food.db`.
- When the live read fails, stored menus answer, each dated "עודכן ב-…", with a note.
- "משלוח חינם" in the query is a filter (only pages that say free). An empty answer says why.
- A dish type with no Mishloha page (a `/פסטה/` page is a 404) uses the nearest category that exists (`CATEGORY_OF_TYPE`). An unknown dish word ("מלבי") is searched in the menus of the broad categories; if nothing matches the answer is "לא מצאנו מלבי ב…", never "try again in a minute". A cuisine ("אוכל סיני") prices the restaurant's cheapest whole main dish, never a side.
- Dish choice (`search.pick_dish`): the type must match; a stated size must be in the title; deal lines, sides, ingredients ("בצק פיצה") and single pieces are out; a whole dish comes before a half, a small one or pieces.
- **Open / closed:** `open_now` is True / False / None (None = unknown). A closed one (the listing says "סגורה, תפתח ב-…", or the hours say so) sorts after the open ones and never gets `cheapest`; when nothing is known to be open there is no label and a note says so. Hours (`Su 11:00-21:00`) are used when the listing is silent.
- **A dish far under the restaurant's minimum** (under 40% of it) is a single piece, never "the dish"; **a pickup-only dish** ("… באיסוף עצמי בלבד") is not a delivery result. **A named cuisine** ("אוכל סיני", תאילנדי, הודי, יפני, מקסיקני) needs dish names that fit it (`dishes.CUISINE_WORDS`), so a sushi bar does not answer for Chinese food.
- **An area** ("קריות", "גוש דן", "השרון", "המפרץ"; `dishes.REGIONS`) is searched town by town in parallel and merged into one list (`query.region`), with a note naming the towns.
- `other_city: true` marks a restaurant that sits in a neighbouring town of the searched city.

## Manners toward live sources

One hard cap for all shoppers together, 60 requests a minute (`FOOD_LIVE_PER_MINUTE`); a 15-minute in-memory cache of answers (at most 300, dropped on expiry); 8 s timeout; a 401 / 403 / 429 / challenge is "refused" and never retried around; off switches `FOOD_LIVE_MISHLOHA=0`, `FOOD_LIVE_WHITELABEL=0`, `FOOD_INGEST_CLICKEAT=0`.

## Files

- `db.py` — `food.db`: catalogue tables (`restaurants`, `zones`, `dishes`) for stored sources, `directory` for the index.
- `ingest.py` — daily refresh: `python -m food.ingest --chains` (about 27 pages for Oshi Oshi) and `python -m food.ingest --mishloha "פתח תקווה,תל אביב" --max-menus 100` (city pages, then only menus older than a day, 5 s apart; a refusal ends the run; dishes rewritten only when the menu changed). Menus read live for a shopper's search are kept the same way.
- `live.py` — the only door to live sources: cap, cache, counters. `sources/` — parsers (`mishloha`, `whitelabel`, `clickeat`).
- `query.py`, `dishes.py` — rules: dish type, size, cuisine, city, street, kosher, budget, delivery / pickup. No model call.
- `search.py` — merges stored and live rows into one list, one dish per restaurant, sorted by dish + delivery.
- `router.py` — `POST /food/search {"q": "...", "limit": 20}`, `GET /food/health`.
- `tests/` — 72 tests, fixtures only: `python -m unittest food.tests.test_food`. `fixtures/smoke_search.json` is the recorded answer of the real search "שניצל בפתח תקווה".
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
