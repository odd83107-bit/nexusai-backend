"""A&A Computers (1pc.co.il) — computers, components, laptops, phones, gaming. Server-rendered catalogue.

robots.txt explicitly allows `/web/` for every bot and disallows the account, cart, checkout, wishlist and
admin paths; only `/web/cat/<id>` and `/web/catalog` are read (GET; the cart forms on the cards are never
submitted). The home page menu lists the top-level categories (`<li class="cat-item" data-category="44">`);
a category page includes its sub-categories and shows 24 cards per page, `?page=N`, with the last page
number in the paging links. A card is `<article class="pcard" data-product-id="…">`: link `/web/item/<id>`,
brand in `pcard-brand`, title in `pcard-name`, price in `<span class="price num">₪1234</span>`, the
manufacturer part number in `data-sku` (kept in `specs`), stock line in `pcard-stock`.

After the categories, `/web/catalog` (the whole catalogue, newest first) is walked only if the categories
brought under 98% of the total that page states — products that sit in no menu category.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "onepc"
NAME = "א&א מחשבים"
BASE = "https://1pc.co.il"
DELAY = 0.5
MAX_PAGES = 500          # 24 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
FILL_BELOW = 0.98        # walk /web/catalog only when the categories brought less than this share of the total
SALE_CATEGORY = "661"    # "מבצעים": repeats products of the other categories, read last


class Blocked(Exception):
    pass


def categories(home: str) -> list[tuple[str, str]]:
    """(id, name) of the top-level menu categories, in menu order, the sale category last."""
    found: dict[str, str] = {}
    for cat, name in re.findall(r'<li class="cat-item[^"]*"\s+data-category="(\d+)"[^>]*>\s*<a href="/web/cat/\d+"[^>]*>([^<]+)</a>', home):
        found.setdefault(cat, clean_text(name))
    return sorted(found.items(), key=lambda row: row[0] == SALE_CATEGORY)


def parse(body: str, category: str = "") -> tuple[list[Product], int, int]:
    """Products of one listing page, the listing's number of pages and its stated product total (0 = not stated)."""
    out: list[Product] = []
    for chunk in re.split(r'(?=<article class="pcard")', body)[1:]:
        sku = re.search(r'<article class="pcard"\s+data-product-id="(\d+)"', chunk)
        name = re.search(r'<strong class="pcard-name">(.*?)</strong>', chunk, re.DOTALL)
        price = re.search(r'<span class="price num"[^>]*>\s*₪\s*([\d,]+(?:\.\d+)?)', chunk)
        if not (sku and name and price):
            continue
        value = float(price.group(1).replace(",", ""))
        title = clean_text(re.sub(r"<[^>]+>", " ", name.group(1)))
        if value <= 0 or not title:
            continue
        image = re.search(r'<img class="thumb"\s+src="([^"]+)"', chunk)
        img = html.unescape(image.group(1)) if image else ""
        if img.startswith("/"):
            img = BASE + img
        brand = re.search(r'<span class="[^"]*pcard-brand[^"]*">([^<]*)</span>', chunk)
        part = re.search(r'data-sku="([^"]*)"', chunk)
        stock = re.search(r'<span class="pcard-stock([^"]*)"', chunk)
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=title, price=value,
            url=f"{BASE}/web/item/{sku.group(1)}", image=img if img.startswith("http") else None,
            brand=clean_text(brand.group(1)) if brand else "", category=category, vertical="electronics",
            in_stock=bool(stock) and "is-out" not in stock.group(1) and "is-none" not in stock.group(1),
            specs=clean_text(part.group(1)) if part else "",
        ))
    numbers = [int(n) for n in re.findall(r'href="[^"]*[?&](?:amp;)?page=(\d+)', body)]
    total = re.search(r"([\d,]+)\s*מוצרים", body)
    return out, max(numbers) if numbers else 1, int(total.group(1).replace(",", "")) if total else 0


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, **kwargs)


async def _page(client: httpx.AsyncClient, path: str, number: int, category: str, state: dict) -> tuple[list[Product], int, int]:
    r = await _fetch(client, BASE + path, params={"page": number} if number > 1 else None)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return [], 1, 0
    state["errors"] = 0
    if r.status_code != 200:
        return [], 1, 0
    return parse(r.text, category)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await _fetch(client, BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    seen: set[str] = set()
    listings = [(f"/web/cat/{cat}", name) for cat, name in categories(home.text)] + [("/web/catalog", "")]
    for path, name in listings:
        products, pages, total = await _page(client, path, 1, name, state)
        if path == "/web/catalog" and total and len(seen) >= total * FILL_BELOW:
            break             # the categories already brought (nearly) everything
        number = 1
        while products:
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            number += 1
            if number > min(pages, MAX_PAGES):
                break
            products, _, _ = await _page(client, path, number, name, state)
