"""Midea Israel (midea.co.il) — the importer's own shop; server-rendered category pages, no JSON.

The home page menu and `/sitemap.xml` list every category (`/category/<slug>`) and the outlet (`/sale/outlet`).
A category page shows `product-cube` blocks: `data-prodID`, `data-fullName` (title with the model code),
`data-manufacturer`, `data-category`, the link `/product/<slug>`, a lazy image and the price in `site-price`.
The top menu repeats a few products on every page in a different markup, which is not read.

A page shows at most 16 products and has no "next page". The page's own price filter is used instead
(`?fp=<from>&tp=<to>&orderby=cte`, what the price slider sends): a full page is split into two price ranges,
again and again, until each range shows fewer than 16. The range limits come from `filterPriceMin` /
`filterPriceMax` in the page. A product that is out of stock keeps its price and gets an "אזל זמנית מהמלאי" button
instead of "לרכישה" (`in_stock=False`). A small catalogue: ~310 products, ~130 requests, under 3 minutes.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "midea"
NAME = "מידאה ישראל"
BASE = "https://www.midea.co.il"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the cheapest real product is an 80 ILS kettle)
DELAY = 0.8
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
PAGE_FULL = 16           # a category page never shows more products than this
MAX_REQUESTS = 400

_CUBE = re.compile(r'<div class="[^"]*\bproduct-cube\b[^"]*"([^>]*)>(.*?)(?=<div class="[^"]*\bproduct-cube\b|\Z)', re.DOTALL)
_ATTR = re.compile(r'data-([A-Za-z]+)="([^"]*)"')
_HREF = re.compile(r'<a href="(/product/[^"]+)"')
_IMAGE = re.compile(r'data-original="([^"]+)"')
_PRICE = re.compile(r'class="site-price">\s*([\d,]+(?:\.\d+)?)\s*₪')
_PRICE_RANGE = re.compile(r"var filterPriceMin = ([\d.]+);\s*var filterPriceMax = ([\d.]+);")
_CATEGORY_LINK = re.compile(r'href="(?:https://www\.midea\.co\.il)?(/(?:category|sale)/[^"#?]+)"')


class Blocked(Exception):
    pass


def category_links(*pages: str) -> list[str]:
    """Category paths named in the home page and in the sitemap, the outlet last."""
    found: dict[str, None] = {}
    for body in pages:
        for path in _CATEGORY_LINK.findall(body) + re.findall(r"<loc>https://www\.midea\.co\.il(/category/[^<?#]+)</loc>", body):
            found[path.rstrip("/").lower()] = None
    return sorted(found, key=lambda p: p.startswith("/sale/"))


def parse(body: str) -> list[Product]:
    out: list[Product] = []
    for head, block in _CUBE.findall(body):
        attrs = {k.lower(): v for k, v in _ATTR.findall(head)}
        href = _HREF.search(block)
        price = _PRICE.search(block)
        title = clean_text(attrs.get("fullname"))
        if not (attrs.get("prodid") and title and href and price):
            continue          # no price shown = not sold online
        value = float(price.group(1).replace(",", ""))
        if value < MIN_PRICE:
            continue
        image = _IMAGE.search(block)
        brand = clean_text(attrs.get("manufacturer")).split(" - ")[0].strip()
        out.append(Product(
            store=KEY, store_name=NAME, sku=attrs["prodid"], title=title, price=value, url=BASE + href.group(1),
            image=(BASE + image.group(1)) if image and image.group(1).startswith("/") else (image.group(1) if image else None),
            brand=brand.title() if brand.isupper() else brand, category=clean_text(attrs.get("category")),
            vertical="electronics", in_stock="אזל" not in block.split("addtowishlist")[0], specs="",
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0, "requests": 0}

    async def get(path: str, params: dict | None = None) -> str:
        if state["requests"] >= MAX_REQUESTS:
            return ""
        state["requests"] += 1
        try:
            r = await client.get(BASE + path, params=params)
        except httpx.TransportError:
            await asyncio.sleep(DELAY)
            return ""
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429):
            state["errors"] += 1
            if state["errors"] >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
            return ""
        state["errors"] = 0
        return r.text if r.status_code == 200 else ""

    home = await get("/")
    if not home:
        return
    sitemap = await get("/sitemap.xml")
    seen: set[str] = set()
    for path in category_links(home, sitemap):
        body = await get(path)
        products = parse(body)
        limits = _PRICE_RANGE.search(body)
        ranges: list[tuple[int, int]] = []
        if len(products) >= PAGE_FULL and limits:
            ranges.append((int(float(limits.group(1))), int(float(limits.group(2))) + 1))
        while True:
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            if not ranges:
                break
            low, high = ranges.pop()
            products = parse(await get(path, {"fp": low, "tp": high, "orderby": "cte"}))
            if len(products) >= PAGE_FULL and high - low > 1:
                middle = (low + high) // 2
                ranges += [(low, middle), (middle, high)]
