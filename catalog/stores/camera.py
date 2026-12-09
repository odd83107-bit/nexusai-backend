"""Camera (camera.co.il) — cameras, lenses, lighting, tripods, drones. Server-rendered category lists.

robots.txt holds no Disallow rule (only Cloudflare's content-signals preamble). The left menu of the home
page links every category as `?go=products&action=list&ties_ids=<id>`; a list shows 50 products per page
and `&page_id=N` (zero-based) pages through it — the page links every page number. A product is a
`<div class="product ">` block: id and category in `product_id="…" tie_id="…"` of the buttons row, title
in `<a class="title">`, price in `<div class="price "><small>₪</small>1,234</div>` (absent when the store
shows no price — skipped), brand in the `manufacturer` image's `alt`, availability ("זמין") and the
store's part number in the `properties` rows.

A parent category repeats its sub-categories, so page 1 of every category is read first, then they are
walked from the largest down and one whose first page holds nothing new is not paged.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "camera"
NAME = "קמרה"
BASE = "https://camera.co.il"
LIST = BASE + "/heb/?go=products&action=list&ties_ids={tie}"
DELAY = 0.6
MAX_PAGES = 60           # 50 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def category_ids(home: str) -> list[str]:
    """Category ids (`ties_ids`) of the home page menu, in page order, without repeats."""
    found: dict[str, None] = {}
    for tie in re.findall(r'go=products&(?:amp;)?action=list&(?:amp;)?(?:source=\w+&(?:amp;)?)?ties_ids=(\d+)', home):
        found[tie] = None
    return list(found)


def parse(body: str, fallback_category: str = "") -> tuple[list[Product], int]:
    """Products of one list page and the category's number of pages."""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    category = clean_text(re.sub(r"<[^>]+>", " ", heading.group(1))) if heading else ""
    category = category or fallback_category
    out: list[Product] = []
    for chunk in re.split(r'(?=<div class="product\s*">)', body)[1:]:
        chunk = chunk[:9000]
        sku = re.search(r'class="buttons command_buttons"\s+product_id="(\d+)"', chunk)
        title = re.search(r'<a class="title"\s+href="[^"]*">(.*?)</a>', chunk, re.DOTALL)
        price = re.search(r'<div class="price\s*">\s*<small>\s*₪\s*</small>\s*([\d,]+(?:\.\d+)?)', chunk)
        if not (sku and title and price):
            continue
        value = float(price.group(1).replace(",", ""))
        name = clean_text(re.sub(r"<[^>]+>", " ", title.group(1)))
        if value <= 0 or not name:
            continue
        image = re.search(r'<div class="image"><img[^>]*?data-src="([^"]+)"', chunk)
        img = html.unescape(image.group(1)) if image else ""
        if img.startswith("/"):
            img = BASE + img
        brand = re.search(r'<div class="manufacturer"><img[^>]*?alt="([^"]*)"', chunk)
        stock = re.search(r'<div class="col">זמינות</div>\s*<div class="col[^"]*">(.*?)</div>', chunk, re.DOTALL)
        stock_text = clean_text(re.sub(r"<[^>]+>", " ", stock.group(1))) if stock else ""
        part = re.search(r'<div class="col part_number">\s*([^<]+?)\s*</div>', chunk)
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=name, price=value,
            url=f"{BASE}/heb/?go=products&action=view&product_id={sku.group(1)}",
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand=clean_text(brand.group(1)) if brand else "", category=category, vertical="electronics",
            in_stock=(stock_text == "זמין") if stock_text else True,
            specs=clean_text(part.group(1)) if part else "",
        ))
    numbers = [int(n) for n in re.findall(r"[?&](?:amp;)?page_id=(\d+)", body)]
    return out, (max(numbers) + 1) if numbers else 1


async def _fetch(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, timeout=60)


async def _page(client: httpx.AsyncClient, tie: str, number: int, state: dict) -> tuple[list[Product], int]:
    url = LIST.format(tie=tie) + (f"&page_id={number}" if number else "")
    r = await _fetch(client, url)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return [], 1
    state["errors"] = 0
    if r.status_code != 200:
        return [], 1
    return parse(r.text)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await _fetch(client, BASE + "/heb/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    first: list[tuple[int, str, list[Product]]] = []
    for tie in category_ids(home.text):
        products, pages = await _page(client, tie, 0, state)
        if products:
            first.append((pages, tie, products))
    seen: set[str] = set()
    for pages, tie, products in sorted(first, key=lambda row: -row[0]):
        if all(p.sku in seen for p in products):
            continue          # sub-category of something already read
        for p in products:
            if p.sku not in seen:         # a list can show the same product twice
                seen.add(p.sku)
                yield p
        for number in range(1, min(pages, MAX_PAGES)):
            more, _ = await _page(client, tie, number, state)
            if not more:
                break
            for p in more:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
