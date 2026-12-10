"""Keter (keter.com/he-il) — the Israeli maker's own shop: garden furniture, storage sheds, boxes, laundry baskets
(brands Keter and Curver). Salesforce Commerce Cloud, server-rendered.

The "all products" listing has a grid endpoint that the page itself uses for "sort" and "show more":
`/he-il/search-update/?cgid=all-products&start=N&sz=120` (robots.txt only forbids URLs with four or more `&`).
Each tile is `<div class="c-product-tile" data-id=.. data-gtm-obj=..>`: the GTM object carries id, name, price,
brand and the store's category; the tile carries the link `/he-il/<name>-<id>.html`, the image and the sale
price (`price__item--sales` / `data-product-price`, the price everyone pays, VAT included; the struck-out list
price is not used). A tile without the "לקנייה" badge is not sold online and is skipped. ~120 products a page,
about 1,000 products, ~10 requests.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "keter"
NAME = "כתר"
BASE = "https://www.keter.com"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price
PAGE_SIZE = 120
MAX_PAGES = 40
DELAY = 1.0
MAX_ERRORS = 3

_TILE = re.compile(r'<div class="c-product-tile[^"]*" data-id="([^"]+)"\s+data-gtm-obj="([^"]*)"(.*?)(?=<div class="c-product-tile|\Z)', re.DOTALL)
_LINK = re.compile(r'<a href="(/he-il/[^"]+\.html)" class="product-tile__link"')
_PRICE = re.compile(r'price__item--sales">\s*<span class="price__value"[^>]*data-product-price="([\d.]+)"')
_IMAGE = re.compile(r'data-src="(https://assets\.keter\.com/[^"]+)"')
_BUYABLE = re.compile(r">\s*לקנייה\s*<")


class Blocked(Exception):
    pass


def parse(body: str) -> list[Product]:
    out: list[Product] = []
    for pid, gtm, block in _TILE.findall(body):
        link = _LINK.search(block)
        price = _PRICE.search(block)
        if not link or not price or not _BUYABLE.search(block):
            continue
        value = float(price.group(1))
        if value < MIN_PRICE:
            continue
        info: dict = {}
        try:
            layer = json.loads(html.unescape(gtm)).get("dataLayer") or []
            info = ((((layer[0] if layer else {}).get("ecommerce") or {}).get("click") or {}).get("products") or [{}])[0]
        except (ValueError, AttributeError, IndexError, TypeError):
            info = {}
        title = clean_text(info.get("name")) or clean_text(re.sub(r"<[^>]+>", " ", (re.search(
            r'product-tile__title"[^>]*>(.*?)</h2>', block, re.DOTALL) or [None, ""])[1]))
        if not title:
            continue
        brand = clean_text(info.get("brand")).title()
        image = _IMAGE.search(block)
        out.append(Product(
            store=KEY, store_name=NAME, sku=pid,
            title=title if brand.lower() in title.lower() else f"{title} {brand}".strip(),
            price=value, url=BASE + link.group(1), image=html.unescape(image.group(1)) if image else None,
            brand=brand, category=clean_text(info.get("category")), vertical="furniture", in_stock=True,
            attrs=apparel_attrs(sku=pid, brand=brand),
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    errors = 0
    for number in range(MAX_PAGES):
        try:
            r = await client.get(f"{BASE}/he-il/search-update/",
                                 params={"cgid": "all-products", "start": number * PAGE_SIZE, "sz": PAGE_SIZE}, timeout=60)
        except httpx.TransportError:
            r = None
        await asyncio.sleep(DELAY)
        if r is None or r.status_code in (403, 429) or r.status_code >= 500:
            errors += 1
            if errors >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated failed answers, stopping")
            continue
        errors = 0
        if r.status_code != 200 or "c-product-tile" not in r.text:
            break             # past the last page
        for p in parse(r.text):
            if p.sku not in seen:
                seen.add(p.sku)
                yield p
