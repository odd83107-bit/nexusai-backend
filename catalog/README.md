# Catalogue — our own product index

Stores are crawled in the background into `catalog.db`; user searches are answered
from memory in a few milliseconds. No paid search API is involved.

## Layout

| File | Role |
|---|---|
| `stores/<store>.py` | One crawler per store or per platform. Exposes `KEY`, `NAME`, `async crawl(client)` yielding `Product`. |
| `stores/__init__.py` | `STORES_BY_VERTICAL` — which stores belong to which vertical. |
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

## Keeping prices fresh (`crawl.py`, `refresh.py`, `publish.py`, `.github/workflows/crawl.yml`)
- GitHub Actions crawls four times a day and force-pushes `catalog.db` to the `catalogue-data` branch.
- The running server downloads that file every 15 minutes and swaps it in — no redeploy, no downtime.
- A store whose crawl fails or shrinks below 60% of its previous size keeps its old rows.
- First Price, Fujicom and LastPrice refuse GitHub's (foreign) servers. The Tel Aviv EC2 box crawls them four times
  a day (`~/il_crawl.sh`, systemd timer `ilcrawl.timer`, 45 minutes before each GitHub run; log `~/il_crawl.log`) and
  serves the result at `http://51.17.133.113:8000/catalog/il.db`; the GitHub run pulls it in with `catalog.merge`.
  The box downloads the code fresh from GitHub on every run and holds no credentials.
- Manual fallback from any computer in Israel: crawl, then `python -m catalog.publish`.
- `GET /monitor/searches` on the backend lists visitors' searches and flags failed, slow and empty ones.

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
- Delivery terms for these four are not in `shipping.json` yet.

### Bug (`bug`) — electronics / appliances
- No JSON. Server-rendered search pages: `/search?q=<term>&page=N`, 30 products per page.
- Each product block starts at `data-prodID="…"`; title in `data-fullName`, image in `data-original`.
- Collected through seed search terms (`SEED_QUERIES`); add a term to widen coverage.

## Checked and not usable with plain requests (2026-12-08)

| Store | Result |
|---|---|
| KSP, Machsanei Hashmal (payngo), Shekem Electric, TMS, Neto Neto | Cloudflare 403. Needs a product feed from the store. |
| Ivory | Answers, but carries almost no large appliances. Candidate for the computers vertical. |
| City Deal, Ace, Brimag, Dynamica, Azuri | Answer with prices in HTML. Not yet written. |
| Shufersal live JSON search | Works from an Israeli IP only. |

## Adding a store

1. Copy the closest crawler in `stores/`, set `KEY` / `NAME`, yield `Product` rows.
2. Register it under its vertical in `stores/__init__.py`.
3. Run `python -m catalog.crawl <vertical> <key>` and check a few searches.
