"""New Balance Israel (newbalance.co.il) — brand site; Salesforce Commerce Cloud (SFCC), Hebrew, prices in ILS.

How the store works
- No agent API, no WooCommerce. robots.txt allows everything (`Disallow:` is empty).
- The grid the category pages load with their "עוד תוצאות" button is plain HTML:
  `/on/demandware.store/Sites-newbalance-Site/iw_IL/Search-UpdateGrid?cgid=root&start=<n>&sz=48`.
  `cgid=root` is the whole catalogue (about 770 tiles, 16 requests); an answer without tiles ends the list.
- A tile (`<div class="product" data-pid="...">`) is one colour of a model. It carries `data-gtmdata`
  (`id` = model code, `name`, `category`, `price`), the product link (with `dwvar_<id>_color=<n>` when the model
  has several colours), the picture, a gender line (`pdp-link-category`) and the price block
  (`sales` = price now, `strike-through list` = price before the discount).
- Sizes are only on the product page, so each product page is read once (about 770 more requests):
  the size selector is a list of `<label for="size...-<n>" class="swatchable-radio [disabled]">` whose text is
  the EU size; `disabled` = not available. The active colour button gives New Balance's colour code.
  Whole crawl: ~15-20 minutes. `READ_PRODUCT_PAGES = False` skips the second step (no sizes, 20 seconds).

Where each field comes from
- sku: the tile's `data-pid` (e.g. MELPS2DF-12); title: `data-gtmdata.name`; url: the tile link;
  image: the tile picture (`data-lazy`), without the resize parameters.
- price: `sales` value of the tile; specs `list_price`: `strike-through` value when higher.
- brand: "New Balance". category: gender line > `data-gtmdata.category` (e.g. "גברים > ריפוד ניטרלי").
- specs `style_code`: `data-gtmdata.id` (New Balance's model code, e.g. MELPS2DF, U9060ORB);
  `colour_code`: `data-displayvalue` of the active colour button on the product page (e.g. 4NL) — the site
  shows no colour name, so there is no `colour`; `sizes_all` / `sizes_in_stock`: the size labels of the product
  page (EU sizes for shoes), in stock when not `disabled`; `gender`: the tile's gender line
  (נשים / גברים / יוניסקס / ילדים ...).
- attrs (what the search reads): `sku` = the model code, `handle`, brand, `list` price, sizes as variants with stock
  per size (option `מידה`), gender as attribute `מגדר`. No colour (the site gives only a code).
- in_stock: at least one size available; True when the product page has no size selector or was not read.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator
from urllib.parse import urljoin

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "newbalance"
NAME = "ניו באלאנס"
BRAND = "New Balance"
BASE = "https://www.newbalance.co.il"
GRID = BASE + "/on/demandware.store/Sites-newbalance-Site/iw_IL/Search-UpdateGrid?cgid=root&start={start}&sz={size}"
PAGE_SIZE = 48
MAX_TILES = 6000
DELAY = 0.6
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
READ_PRODUCT_PAGES = True


class Blocked(Exception):
    pass


def _spec(value) -> str:
    return clean_text(str(value)).replace(";", ",") if value not in (None, "") else ""


def _price(block: str, marker: str) -> float:
    m = re.search(marker + r'[^>]*>\s*<span class="value" content="([\d.]+)"', block)
    return float(m.group(1)) if m else 0.0


def parse(grid: str) -> list[Product]:
    """Products of one grid answer (sizes are added later by `sizes`)."""
    out: list[Product] = []
    for tile in grid.split('<div class="product" data-pid="')[1:]:
        pid = html.unescape(tile.split('"', 1)[0])
        raw = re.search(r'data-gtmdata="([^"]*)"', tile)
        link = re.search(r'<a href="([^"]+)"', tile)
        if not pid or not raw or not link:
            continue
        try:
            info = json.loads(html.unescape(raw.group(1)))
        except ValueError:
            continue
        title = clean_text(info.get("name"))
        price = _price(tile, r'class="sales"')
        if not title or price <= 0:
            continue
        before = _price(tile, r'class="strike-through list"')
        picture = re.search(r'data-lazy="([^"]+)"', tile) or re.search(r'<img[^>]* src="([^"]+)"', tile)
        image = html.unescape(picture.group(1)).split("?")[0] if picture else ""
        line = re.search(r'class="pdp-link-category">([^<]*)<', tile)
        gender = clean_text(line.group(1)) if line else ""
        specs = [
            ("brand", BRAND), ("style_code", _spec(info.get("id"))), ("gender", _spec(gender)),
            ("list_price", "%g" % before if before > price else ""),
        ]
        product = Product(
            store=KEY, store_name=NAME, sku=pid, title=title, price=price,
            url=urljoin(BASE, html.unescape(link.group(1))), image=image if image.startswith("http") else None,
            brand=BRAND, category=" > ".join(x for x in (gender, clean_text(info.get("category"))) if x),
            vertical="sports", in_stock=True, specs="; ".join(f"{k}: {v}" for k, v in specs if v),
        )
        product.attrs = _attrs(product, [], [])
        out.append(product)
    return out


def sizes(page: str) -> tuple[str, list[str], list[str]]:
    """Colour code, all sizes and the sizes in stock, read from a product page."""
    active = re.search(r'class="color-attribute active[^"]*"[^>]*data-displayvalue="([^"]*)"', page)
    every: list[str] = []
    available: list[str] = []
    for m in re.finditer(r'<label for="size[^"]*"\s+class="([^"]*)"', page):
        text = re.search(r"<input[^>]*>\s*([^<]*)<", page[m.end():m.end() + 1500], re.DOTALL)
        label = _spec(text.group(1)) if text else ""
        if not label or label in every:
            continue
        every.append(label)
        if "disabled" not in m.group(1).split():
            available.append(label)
    return (_spec(html.unescape(active.group(1))) if active else ""), every, available


def _with_sizes(product: Product, page: str) -> Product:
    code, every, available = sizes(page)
    parts = [x for x in product.specs.split("; ") if x]
    extra = [("colour_code", code), ("sizes_in_stock", ",".join(available)), ("sizes_all", ",".join(every))]
    cut = next((i for i, x in enumerate(parts) if x.startswith(("gender:", "list_price:"))), len(parts))
    parts[cut:cut] = [f"{k}: {v}" for k, v in extra if v]
    product.specs = "; ".join(parts)
    if every:
        product.in_stock = bool(available)
    product.attrs = _attrs(product, every, available)
    return product


def _attrs(product: Product, every: list, available: list) -> str:
    """The raw facts for `Product.attrs`: model code, sizes as variants with stock, list price, gender."""
    facts = dict(x.split(": ", 1) for x in product.specs.split("; ") if ": " in x)
    try:
        before = float(facts.get("list_price") or 0)
    except ValueError:
        before = 0.0
    return apparel_attrs(
        sku=facts.get("style_code"), handle=product.url.split("?")[0].rsplit("/", 1)[-1].replace(".html", "")[:120], brand=BRAND,
        list=before if before > product.price else None, on=["מידה"] if every else None,
        v=[[[size], 1 if size in available else 0, product.price] for size in every][:80],
        attr={"מגדר": [facts["gender"]]} if facts.get("gender") else None,
    )


async def _get(client: httpx.AsyncClient, url: str, state: dict) -> str:
    """Body of a page, "" when it is missing; raises Blocked after repeated 403/429."""
    try:
        r = await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        try:
            r = await client.get(url, timeout=60)
        except httpx.TransportError:
            state["errors"] += 1          # the page is skipped; three failures in a row end the crawl
            if state["errors"] >= MAX_ERRORS:
                raise
            return ""
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return ""
    state["errors"] = 0
    return r.text if r.status_code == 200 else ""


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    seen: set[str] = set()
    for start in range(0, MAX_TILES, PAGE_SIZE):
        products = parse(await _get(client, GRID.format(start=start, size=PAGE_SIZE), state))
        if not products:
            break
        for p in products:
            if p.sku in seen:
                continue
            seen.add(p.sku)
            if READ_PRODUCT_PAGES:
                page = await _get(client, p.url, state)
                if page:
                    p = _with_sizes(p, page)
            yield p
