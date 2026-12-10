"""Sacara (sacara.co.il) — Israeli cosmetics chain: make-up, skin and body care, hair, nails, perfume, accessories.

Magento 2 with the "Idus" theme (the same theme as `golf.py`), behind Cloudflare. Plain GET requests of category
pages are answered; `POST /graphql` is refused with 403 and is not used. robots.txt disallows `/catalogsearch/` and the
`?price=` / `?color=` filters only; `?p=N` paging is allowed.

Route: the home page menu links every department (`/<department>`) and category (`/<department>/<category>`).
A category page is server-rendered, 15 products a page, the next page in `<link rel="next">` (`?p=N`), the count in
`product_total_items` ("217 מוצרים"). Categories are read first (they give the better category path), then the
departments for whatever was not met yet.

Each tile `<li id="product_category_<id>">` carries `data-product-sku`, `product_outofstock`, a
`product_data='{"sku","name","image","url"}'` attribute and the price box:
  finalPrice  the price the page shows to every visitor (label "מחיר מוצר")           -> Product.price
  costPrice   label "מחיר מדף", filled only when the product is on sale                 -> `list:<price>` in specs
A configurable product (several shades) whose shades do not all cost the same shows "נמוך כמו" (as low as): that is a
"from" price, so the product is skipped. The club (joined at the checkout) has no price on the tile and none is read.
Regulated items are left out through `pharma_rules.classify`. Jewellery and electric appliances are not read.

Lilit (lilit.co.il) and Kiko Milano Israel (kikocosmetics.co.il) run the same theme with the same tile; their
category pages parsed with this file's `parse` in a one-page check (24 tiles each) but no full run was made.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text
from .extras import gtin
from .pharma_rules import allowed, classify, tag

KEY = "sacara"
NAME = "סקארה"
BASE = "https://www.sacara.co.il"
DELAY = 1.5
MAX_PAGES = 60
MAX_ERRORS = 3
DEPARTMENTS = ("איפור", "טיפוח-פנים", "שיער", "ציפורניים", "בשמים", "אקססוריז", "life-style")
SKIP_PATHS = {"אקססוריז/תכשיטים", "life-style/מוצרי-חשמל", "שיער/מכשירי-שיער", "ציפורניים/מכשירים-למקצועיות-בציפורניים"}

_TILE = re.compile(r'(?=<li[^>]*\sid="product_category_\d+")')
_DATA = re.compile(r"product_data='([^']+)'")
_PRICE = re.compile(r'data-price-amount="([\d.]*)"\s+data-price-type="(\w+)"')
_OPTION = re.compile(r'"finalPrice":\{"amount":([\d.]+)')
_NEXT = re.compile(r'<link\s+rel="next"\s+href="([^"]+)"')
_CRUMBS = re.compile(r'class="breadcrumbs".*?</ul>', re.DOTALL)
_SHORT = re.compile(r'product-short_description[^>]*>\s*([^<]{1,200})<')
_UNIT = re.compile(r'product-price_per_unit_text(?! empty)[^>]*>\s*([^<]{1,80})<')


class Blocked(Exception):
    pass


def breadcrumbs(page: str) -> str:
    block = _CRUMBS.search(page)
    if not block:
        return ""
    parts = [clean_text(html.unescape(x)) for x in re.findall(r">([^<>]+)<", block.group(0))]
    out: list[str] = []
    for p in parts:
        if p and p != "ראשי" and (not out or out[-1] != p):
            out.append(p)
    return " > ".join(out)


def menu_paths(home: str, base: str = BASE) -> list[str]:
    """Category paths first, departments after them."""
    cats, depts = [], []
    for href in dict.fromkeys(re.findall(r'href="' + re.escape(base) + r'/([^"#?]+)"', home)):
        path = unquote(href).strip("/")
        parts = path.split("/")
        if parts[0] not in DEPARTMENTS or path in SKIP_PATHS or len(parts) > 2:
            continue
        (cats if len(parts) == 2 else depts).append(path)
    return cats + depts


def parse(page: str, key: str = KEY, name: str = NAME) -> tuple[list[Product], str, int]:
    """(products, address of the next page or "", tiles skipped as "from" price or regulated)."""
    category = breadcrumbs(page)
    out: list[Product] = []
    skipped = 0
    for tile in _TILE.split(page)[1:]:
        data = _DATA.search(tile)
        if not data:
            continue
        try:
            d = json.loads(html.unescape(data.group(1)))
        except ValueError:
            continue
        prices = {kind: float(amount) for amount, kind in _PRICE.findall(tile) if amount}
        price = prices.get("finalPrice", 0.0)
        title = clean_text(d.get("name"))
        sku = str(d.get("sku") or "")
        if not sku or not title or price <= 0 or not d.get("url"):
            continue
        if len({a for a in _OPTION.findall(tile)}) > 1:      # shades with different prices: the tile shows a "from" price
            skipped += 1
            continue
        kind = classify(title, category)
        if not allowed(kind):
            skipped += 1
            continue
        notes = [tag(kind)] if tag(kind) else []
        facts = {"sku": sku, "reg": kind}
        if gtin(sku):
            facts["barcode"] = gtin(sku)
        shelf = max(prices.get("costPrice", 0.0), prices.get("oldPrice", 0.0))
        if shelf > price:
            notes.append("list:%g" % shelf)
        unit = _UNIT.search(tile)
        if unit and clean_text(html.unescape(unit.group(1))):
            notes.append("unit:" + clean_text(html.unescape(unit.group(1))))
        short = _SHORT.search(tile)
        if short and clean_text(html.unescape(short.group(1))):
            notes.append(clean_text(html.unescape(short.group(1))))
        out.append(Product(
            store=key, store_name=name, sku=sku, title=title, price=price, url=d["url"], image=d.get("image") or None,
            brand="", category=category, vertical="pharma", in_stock='product_outofstock="true"' not in tile,
            specs=" | ".join(notes), attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")),
        ))
    following = _NEXT.search(page)
    return out, html.unescape(following.group(1)) if following else "", skipped


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}

    async def get(url: str) -> str:
        try:
            r = await client.get(url, timeout=60)
        except httpx.TransportError:
            await asyncio.sleep(15)
            return ""
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429, 503) or "Just a moment" in r.text[:2000]:
            state["errors"] += 1
            if state["errors"] >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated refusals (HTTP {r.status_code}), stopping")
            await asyncio.sleep(20)
            return ""
        state["errors"] = 0
        return r.text if r.status_code == 200 else ""

    seen: set[str] = set()
    for path in menu_paths(await get(BASE + "/")):
        url = f"{BASE}/{quote(path)}"
        pages = 0
        while url and pages < MAX_PAGES:
            products, url, _ = parse(await get(url))
            pages += 1
            fresh = [p for p in products if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            if not fresh and pages > 1 and "/" in path:        # a later category page that brings nothing new: leave it
                break
