# Catalogue — our own product index

Stores are crawled in the background into `catalog.db`; user searches are answered
from memory in a few milliseconds. No paid search API is involved.

## Layout

| File | Role |
|---|---|
| `stores/<store>.py` | One crawler per store or per platform. Exposes `KEY`, `NAME`, `async crawl(client)` yielding `Product`. |
| `stores/__init__.py`, `stores/enabled.txt` | Registry: which stores are crawled, per vertical. |
| `shipping.py` | Delivery terms: hand-checked `shipping.json` first, then confident entries of `shipping_auto.json`. |
| `models.py` | `Product` record. |
| `index.py` | SQLite storage, in-memory search, referral tag on outgoing links. |
| `crawl.py` | Runs the crawl: `python -m catalog.crawl electronics [store_key ...]` |

## Search rules (`index.py`)

- Every word in the query must appear in the title (Hebrew prefixes and plural endings tolerated).
- A bare number must appear as a whole number in the title (so "16" never matches "160" or "17").
- Number + unit (`600 ליטר`, `8 קג`, `65 אינץ`) is a measure. Litres and watts allow ±5%; other units are exact.
- Titles that start with the first query word rank first (the product before its accessories), then by price.
- Outgoing links carry `utm_source=actolyx` so the store sees the visit came from us.

## Same model, cheapest store (`index.py`)
- `model_key()` reads the manufacturer model code from the title (>=5 chars, >=2 letters, >=2 digits), normalised.
- `search(..., group_models=True)` returns one result per model: the cheapest offer, `other_offers` (cheapest per
  other store), `stores_count` and `saving`. Titles without a model code stay as single results.

## Fashion, shoes and sports (`apparel.py`, verticals "fashion" and "sports")

- Two indexes in memory: electronics (rules above, untouched) and apparel. They share no word list or vocabulary.
- One search box: a `vertical` argument decides; otherwise the catalogue with exact matches answers. If both have
  them: a measure ("500 ליטר") means electronics; a fashion brand, a gender or a garment / shoe type means apparel;
  with neither, the catalogue with more products named by the query's first word.
- An apparel query is read as filters: brand (Hebrew / Latin spellings), colour (base colour; the main colour ranks
  first), gender / age, product type, size, and leftover words (model names, with Hebrew transliterations).
- A number 17-56 is a size, unless the catalogue has it as part of a model name right after the previous word
  ("pegasus 41"). With a size asked, a product whose stock data lacks the size is dropped; one whose store gives no
  stock per size stays, marked `size_status = "not_confirmed"` and ranked after the confirmed ones.
- Same item across stores = same identity, and only these make one: (1) the manufacturer's style code, cleaned by
  a rule per brand (`_CODE_RULES`); (2) for other known brands, an identical SKU that looks like a manufacturer
  code; (3) brand + Latin model name + colour + gender, all known. No brand (own label) = never grouped. A store
  that names no brand (Foot Locker) joins a branded product of another store when its SKU carries exactly that code.
- Crawlers store the raw facts in `Product.attrs` (JSON, see `models.apparel_attrs`); the index interprets them, so
  rules can improve without a re-crawl. Shopify (UCP) gives stock per size; WooCommerce only lists the sizes.
- Tests: `python -m catalog.tests.fashion_search --db <sample.db>` (153 shopper queries with stated expectations),
  `fashion_groups` (what is grouped, and what deliberately is not), `fashion_sample_crawl` (builds the sample).

## Final price: delivery, instalments, pickup (`shipping.py`, `shipping.json`)
- `shipping.json` holds each store's published terms, collected from its own policy and product pages (with sources).
- `shipping_auto.json` (written by `shipping_collect.py`, with the evidence sentence kept) is a fallback for stores without a hand-checked
  entry, only for entries marked confident (43 stores). Never for a large appliance unless the entry states a large-product fee.
  Left out after checking against the store's page: orsale, sodastream (their fee holds only below an order amount).
- Offers of the same model are ranked by product price + delivery fee. A store that does not publish its fee is
  compared on product price alone and labelled "דמי משלוח נקבעים בקופה" — never guessed.
- Price decides the ranking; delivery time, instalments and pickup are shown next to it, not ranked on.
- Three picks lead each search (cheapest / sold in most stores / ~80th price percentile). No quality ratings exist yet.

## Affiliate programs (`affiliates.py`)
- Every outgoing link gets `utm_source=actolyx`. A store with a program also gets its affiliate parameter,
  read from an environment variable — joining a program is a server setting, not a code change.
- LastPrice: `aff=<code>` from `AFF_LASTPRICE`. Terms: up to 30% on selected products, 2-day cookie, last click wins,
  min payout 100 ILS, no paid ads on the affiliate link, "make an offer" sales earn nothing.
- Checked 2026-12-09, no public program found on their sites: First Price, Shuk HaHashmal, Best Electric, TopDeal,
  Hashmal HaKeren, Home Center, Bug, Ivory (its Admitad program is listed as closed), Traklin, City Deal.
- Affiracle (affiracle.com): 53 programs, mostly small shops; none of our stores. Has AliExpress (up to 16%).

## Where it runs and how prices stay fresh (`crawl.py`, `merge.py`, `publish.py`, `.github/workflows/crawl.yml`, `deploy/update.sh`)
- **Home: the Tel Aviv server** (`https://51-17-133-113.sslip.io`; `/health` shows `build`, `/deploy/version` the commit).
  A push to `main` is picked up within about three minutes (`deploy/update.sh`, blue/green slots): the new build must
  answer `/health` before traffic moves; a build that fails stays out, the old one keeps serving, and later deploys wait
  until it is fixed. The Render server is only a stale fallback.
- **Crawl -> merge -> publish -> pull.** (1) The Tel Aviv box downloads `main` fresh every four hours (`~/il_crawl.sh`,
  `python3 -m catalog.crawl all`, Python 3.9, `CRAWL_STORE_MINUTES=180`, eight stores in parallel) and serves the result at
  `http://51.17.133.113:8000/catalog/il.db`. (2) The GitHub workflow `crawl.yml` (every two hours, or `gh workflow run crawl.yml`)
  merges that file with `catalog.merge` and (3) publishes `catalog.db.gz` to branch `catalogue-data`. (4) The servers pull it
  every 15 minutes and swap it in, no redeploy. A new store therefore shows after the next crawl plus a merge: check
  `/catalog/stats` for its name; "registered" is not "live".
- A store whose crawl fails or shrinks below 60% of its previous size keeps its old rows (`crawl.py`, `merge.py`); rows whose
  title states a monthly payment are dropped at merge.
- **A store removed from the registry is deleted from the catalogue at the next merge** (`merge.py`).
- After every push watch `/health` and that `/catalog/stats` `products` stays within 10% of before; revert at once if not.
- Manual fallback from any computer in Israel: crawl, then `python -m catalog.publish`.
- `GET /monitor/searches` lists visitors' searches and flags failed, slow and empty ones.
- The old web-search path (live search of other sites when the catalogue has too few hits) is switched off behind the
  `LEGACY_SEARCH` setting in `server.py`; the public is answered from the catalogue only.

## Registry: which stores are crawled (`stores/__init__.py`, `stores/enabled.txt`)
- Hand-written crawlers are imported in `stores/__init__.py` and listed under their vertical in `STORES_BY_VERTICAL`.
- Platform stores (WooCommerce, UCP/Shopify, Konimbo) come from `stores/discovered*.json` (`*.json` is gitignored: add with
  `git add -f`) and are active only when their key is a line of `stores/enabled.txt`. `display-only*.json` are never loaded.
- `LIVE_VERTICALS` in `server.py` decides what the public can search (electronics only). Fashion and sports are crawled
  but closed until the owner says otherwise. Ten fashion/sports crawlers are registered (fashion: castro, golf, aldo, carters, intima, gali, delta;
  sports: nike, newbalance, rikushet; `attrs` filled, checked 2026-12-10). Terminal X and Urbanica work but need a longer store limit and are not registered.
- **Purchase audit** (`stores/purchase-audit.md`, `.json`, `purchase-audit-fashion.*`): only stores where a shopper can order
  and pay on the site, at the price any shopper in Israel pays (VAT included). Stores that fail are commented out in
  `enabled.txt` with the date and reason (e.g. VAT-free Eilat twins, trade prices, display units) and leave on the next merge.
- Checks before registering a crawler: Python 3.9 syntax, a two-minute in-memory run, five prices against product pages,
  a real purchase flow, and no monthly-payment, VAT-free, "from", club, display or refurbished prices next to new ones.
- Batch routine: register, `python -c "import catalog.stores"`, `python -m catalog.tests.index_api_check`, commit only the batch's files.

## Stores — how each one works

### WooCommerce stores (`stores/woocommerce.py`) — electronics / appliances
One crawler for every store built on WooCommerce. To add one, append a `WooStore(key, name, base_url)` line.
- Public Store API (JSON): `/wp-json/wc/store/products?per_page=100&page=N`
- Total pages in the `x-wp-totalpages` header. Price = `prices.price` / 10^`currency_minor_unit`.
- Products without a price are skipped (some manufacturer sites list models with no price).
- Connected: First Price, Shuk HaHashmal, Best Electric, TopDeal, Fujicom, Miele, Tadiran.
- Checked, not connected: Blomberg (no prices), Normande (titles are bare model codes), MegaDeal (9 products).
- Quick test for a new site: open `<site>/wp-json/wc/store/products?per_page=3` — JSON with `prices` means it works.

### UCP stores (`stores/ucp.py`) — the official agent API of every Shopify store
- The store publishes `/.well-known/ucp` (lists its MCP endpoint) and `/agents.md` (rules for agents).
- We call the `search_catalog` tool on the MCP endpoint (JSON-RPC `tools/call`), 50 products per page, cursor paging.
- We must identify ourselves: `meta["ucp-agent"].profile` points at our profile, served by the backend at
  `/ucp/agent-profile.json` (HTTPS, no redirect, `Cache-Control: public`). No key and no fee on the anonymous tier.
- No "list all" call, so the catalogue is collected through category search terms (`SEEDS`).
- Prices come in agorot. Sizes (litres etc.) are often only in tags/description, kept in `Product.specs`.
- Do NOT use Shopify's `/products.json` — these stores answer it with 429 and then a Cloudflare challenge.
- Connected: Hashmal HaKeren (kerenby.co.il), 511 products = the full sitemap count.
- Quick test for a new site: open `<site>/.well-known/ucp`.

### LastPrice (`stores/lastprice.py`) — electronics / appliances, HAS AN AFFILIATE PROGRAM
- Search page `category.asp?q=<term>`, 30 tiles (`infinite-item`); title and price in `sr-only` elements, specs in `shortdesc`.
- robots.txt disallows the infinite-scroll endpoint, so only page 1 is read; coverage = category terms x brands.
- Bug and LastPrice belong to the same group (Bug serves its images from lastprice.co.il).

### City Deal, Brimag, Dynamica, Electric Shop (`stores/citydeal.py`, `brimag.py`, `dynamica.py`, `electricshop.py`)
- Each file's docstring describes its method. City Deal reads the JSON embedded in category pages (`?page=N`, ~14 min).
- Electric Shop shows a bot gate after a while; the crawler stops there and keeps what it collected.
- Traklin Hashmal was not connected: the site answers automated requests with a captcha.
- Delivery terms for these four are hand-checked in `shipping.json`.

### Bug (`bug`) — electronics / appliances
- No JSON. Server-rendered search pages: `/search?q=<term>&page=N`, 30 products per page.
- Each product block starts at `data-prodID="…"`; title in `data-fullName`, image in `data-original`.
- Collected through seed search terms (`SEED_QUERIES`); add a term to widen coverage.

### ACE (`stores/ace.py`) — electrics, computers and air-conditioning departments only
- Magento 2; robots.txt bars category paging, so the site's own `POST /graphql` is used (`products(filter:{category_id})`),
  departments 791, 1922, 1073. ~5,000 products, ~110 requests. Price = final price in ILS, VAT included (5/5 checked).

### H.Y. Group (`stores/hye.py`) — importer of LG and Hisense, sells direct
- Magento 2 over `POST /graphql`; brand read from the title. ~1,800 listed, ~730 in stock. The store itself lists one monitor at ₪2 (price floor applies).

### Samsung Israel (`stores/samsung.py`) — brand shop
- Product finder JSON (models, no price) plus the shop's Hybris service (price in ILS and stock per model code). ~1,100 models, 3-4 minutes.

### Midea Israel (`stores/midea.py`) and Partner (`stores/partner.py`) — electronics
- Midea: importer's own shop, category pages (`/category/<name>`). Partner: the Partner Plus shop (phones, accessories, TVs), ~1,250 products. Both: 5/5 prices match.

### Konimbo shops (`stores/konimbo.py`, `discovered-konimbo.json`)
- One crawler for every shop on the Konimbo platform: home page -> category links `/<id>-<slug>` -> `?page=N`; robots.txt asks
  `Crawl-delay: 10`, which it obeys (about 40 minutes for 2,500 items). Regular VAT-included price only; "Eilat price" and "call for price" skipped.
- Enabled (2026-12-10): electrobuy, coelectric, carmelpc, dragonelectric, belshop, madpasotplus, futureav, video, allmobile, and
  azuri, kilombo, lyvent, itoutlet (they mark display / refurbished / surplus units in the title, which the index turns into a `condition`).
  Fashion/sports Konimbo shops stay off.

### Petcom (`stores/petcom.py`) — electronics, all-Israel price
- The Store API lists the VAT-free Eilat price (`prices.price`); the price every shopper pays is read from each product page ("מחיר רגיל") and must agree with the page's analytics price, otherwise the product is skipped. The Eilat price is kept as a note in `specs`. JBL Tune 520BT = ₪125. About 3,100 in-stock products, 75-135 minutes. The platform entry `petcom` in `enabled.txt` stays commented so only this crawler is active.

### Nespresso (`stores/nespresso.py`) and P1000 (`stores/p1000.py`)
- Nespresso: Magento GraphQL, machines and accessories (no capsules). P1000: category pages plus the product page for "make an offer" items; the buy-now price is used, never the offer floor; about 36 minutes.

### Fashion and sports chains (verticals "fashion" / "sports", closed to the public)
- Nike, New Balance, Ricochet (sports); Castro, Golf, Aldo, Carter's, Intima, Gali, Delta (fashion). Idus-theme category pages, Nike's listing JSON, New Balance grid + product pages. Price = shelf price before coupons and basket offers, never a club price. Facts are in `Product.attrs` (sizes with stock, colour, style code, list price). Gaps: Nike has no sizes, New Balance colour is a code, Carter's and Intima name no brand.

### Held / not registered
- Bezeq Store (retest pending), Super-Pharm (owner's decision), GoMobile (no crawler), liorelectric and hashmalprice (refused from the Tel Aviv address, commented out in `enabled.txt`), Konimbo shops hdtoner, cameracity, laserline, xistore (condition not reliably detected), eilatdepot (Eilat twins).

## Checked and not usable with plain requests (2026-12-08)

| Store | Result |
|---|---|
| KSP, Machsanei Hashmal (payngo), Shekem Electric, TMS, Neto Neto | Cloudflare 403. Needs a product feed from the store. |
| Shufersal live JSON search | Works from an Israeli IP only. |

## Adding a store

1. Copy the closest crawler in `stores/`, set `KEY` / `NAME`, yield `Product` rows.
2. Register it under its vertical in `stores/__init__.py`.
3. Run `python -m catalog.crawl <vertical> <key>` and check a few searches.
