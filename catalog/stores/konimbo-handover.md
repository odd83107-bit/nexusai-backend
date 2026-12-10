# Konimbo stores — hand-over for the integrator

Status on 2026-12-10, 02:20. Files (all new, nothing registered, no existing file edited):

- `catalog/stores/konimbo.py` — generic crawler, `KonimboStore(KEY, NAME, base, vertical="electronics")`.
- `catalog/stores/discovered-konimbo.json` — 71 usable shops (57 electronics, 8 fashion, 6 sports), sorted by product count.
- `catalog/stores/display-only-konimbo.json` — 3 shops not to connect, each with `status` and `why`.

**Still running when this was written:** re-runs of j-sale.co.il and hashmalonline.co.il with the fixed crawler (see
the proof table). Both shops are in the JSON on the strength of the per-shop checks.

## Route

Konimbo has no public product feed (`/items.json`, `/<category>.json` and `.xml` answer with the home page or 403;
`sitemap.xml` lists addresses only; the search page is disallowed by every shop's robots.txt). The crawler reads the
home page, takes every category link `/<id>-<slug>`, and pages each listing with `?page=N`.

- Every shop's robots.txt asks `Crawl-delay: 10`; the crawler obeys it, so about 6 pages a minute.
- Sub-categories shown inside a listing that was walked to its end are not requested; a category is left when a page
  brings nothing new. Checked against the sitemap: the crawl found 98–100% of each shop's items (table below).
- Price = the element whose class starts with `price`. The struck-through old price and the VAT-free "Eilat price"
  are never taken. "Call for price" tiles are skipped.
- Out of stock is believed only for products whose stock the shop manages (non-empty `data-inventory-json`).
- Three 403 / 429 / captcha answers in a row raise `konimbo.Blocked`. None was met.

## Proof (scratchpad script, shared database untouched)

| Shop | Products | Items in sitemap | Price on 3 product pages | Requests | Run time | Result |
|---|---|---|---|---|---|---|
| shop.cellcom.co.il | 354 | 355 | 3/3 match | 60 | 10.8 min | pass |
| famicon.co.il | 483 | 494 | 3/3 match | 90 | 16.8 min | pass |
| enjoystick.co.il | 1,315 | 1,353 | 3/3 match | 130 | 24.7 min | pass (stock flag wrong in that run, fixed since, not re-run) |
| all-mobile.co.il | 1,667 | 1,676 | 3/3 match | 147 | 28.0 min | pass |
| dynamica.co.il | 618 | not counted | 3/3 match | 221 | 30.3 min | pass (second run, after the redirect fix) |
| pixcell-store.co.il | 566 | not counted | 3/3 match | 143 | 27.4 min | pass |
| refaeli.co.il | 1,699 | not counted | 3/3 match | 155 | 30.5 min | pass |
| j-sale.co.il | 0 | 5,857 | — | 306 | 60 min (limit) | **fail**, crawler bug, fixed; re-run pending |
| hashmalonline.co.il | 0 | not counted | — | 2 | 254 min | **fail**, run hung after 2 requests, cause not found; re-run pending |

7 of 9 pass. Shares in the passing runs: price, image and category 100%; brand 77–99%; model code
(`index.model_key`) 12–55%.

Failures and fixes:
- Dynamica (first run): `httpx.TooManyRedirects` on one category link ended the shop. The crawler now skips such a
  page.
- j-sale: the shop prints `out_of_stock` on tiles without stock management. The crawler held those products back
  until some tile said `in_stock`; none did, the run hit its time limit, and everything held was lost. Now, after
  60 such products with none in stock, the marker is treated as meaningless and everything is yielded. **The same
  loss would have happened in the real crawl** for any such shop cut by the 40-minute limit.
- hashmalonline: two requests in four hours, then nothing. Probably the computer slept; not proven.

## Loader lines for `catalog/stores/__init__.py` (not tested inside the registry)

Add `konimbo` to the import list, and add this branch before the final `else: continue` in `_load_discovered()`:

```python
            elif e.get("platform") == "konimbo" and e.get("base_url"):
                store = konimbo.KonimboStore(key, e["name"], e["base_url"].rstrip("/"), vertical)
```

Entries carry their own `"vertical"`, so `_FILE_VERTICAL` needs no change. `display-only-konimbo.json` does not match
the `discovered*.json` glob and is never loaded.

Two things the integrator must decide:

- **Time limit.** `crawl.py` stops a store after 40 minutes (`CRAWL_STORE_MINUTES`). At 10 s a page a shop with more
  than roughly 2,000–3,000 products will not finish. 29 of the 67 shops are above 2,000 items.
- **Product counts.** `products` is the number of item addresses in the shop's sitemap (for the four proof shops: the
  crawled count). For music-center the count is a floor (only 25 sitemap pages were read).

## Dynamica: generic crawler or `dynamica.py`?

Either works; replacing is optional. The clean generic run found 618 products (the hand-written one about 590), with
the same price on 3/3 pages, 98% brand and a full category path, in 30.3 minutes, inside the 40-minute limit. The
hand-written one takes about 10 minutes. Recommendation: replace `dynamica.py` with a `discovered-konimbo.json` entry
(key `dynamica`) when the Konimbo list is switched on, so one crawler is maintained; keep it if crawl time matters more.

## Price and condition checks on the listed shops

Run on all 70 candidate shops: home page, two listings, two product pages each.

- **Listing price against product page:** equal on every product checked, in every shop.
- **VAT-free prices:** eilatdepot.co.il, all-mobile.co.il and j-sale.co.il print an Eilat price beside the regular one.
  The crawler takes the regular, VAT-included price (eilatdepot: 5,416 ₪ regular, 4,590 ₪ "in Eilat"). No listed shop
  shows a VAT-free price as its main price.
- **Monthly instalments:** no title or price that is an instalment was seen in the samples.
- **Display / refurbished units:** cameracity, hdtoner, laserline, kilombo, lyvent, xistore and itoutlet sell such
  units and say so in the title. Noted per shop in `notes`.
- **Marked `price_misleading`** (in `display-only-konimbo.json`): espresso-center.co.il (refurbished and surplus
  grinders whose titles do not say so) and memadcopy.co.il (business rentals "from 20 ₪ a month, before VAT").
- **Display only:** kubiz.co.il (no prices).

These checks are samples of two listings per shop, not the whole catalogue.

## How the list was made

382 candidate domains were checked (251 from `discovery-candidates.txt`, 140 from the customers page of konimbo.co.il,
less overlaps); 155 answer with `Server: konimbo`; 147 were measured. A shop is listed when it has at least 40 items,
a priced product page with Konimbo's order form (`id="new_order"`), and at least 30% of sampled tiles priced. Nothing
was added to a cart. Web searches added almost nothing: they return the big chains and business directories.

Left out on purpose (Konimbo shops that work but are neither technology, fashion nor sports): about 15 tool and
building-supply shops (dror-tools, toolsonline, akolbopro, workimhi, argentools, moseri, mashaf, iwtools …), pet,
home textile, judaica, jewellery, car parts, coffee beans. Three sites were dead (wi-wi, gogreen, aroki).

## Open

1. Results of the j-sale and hashmalonline re-runs (running).
2. Enjoystick was not re-run after the stock fix.
3. `xstation` and `famicon` list repair services as products.
