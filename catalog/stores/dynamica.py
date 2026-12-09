"""Dynamica (dynamica.co.il) — Konimbo platform, server-rendered category pages, 12 products per page.

robots.txt disallows the search (`/*?q=`) and sorted listings (`order=`) and asks for `Crawl-delay: 10`,
so the catalogue is read from the six top-level menu categories with `?page=N`, ten seconds apart.
A top-level category lists the products of all its sub-categories. Each tile starts at
`<div id="item_id_<id>"` with the sub-category and brand in `data-category-title` / `data-brand-title`;
the price is in `<p class='price ...'>` (the struck-through `origin_price` is the old price) and the stock
state in `<span class="stock_state">`. The store is mostly phones, gadgets and gaming, with some appliances.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "dynamica"
NAME = "דינמיקה"
BASE = "https://www.dynamica.co.il"
# Top-level entries of the site menu; each one includes its sub-categories.
CATEGORIES = ["86372-electric", "86373-multimedia", "138191-tabletcom", "85551-watches", "127405-console",
              "85545-cellular"]
DELAY = 10.0             # robots.txt: Crawl-delay: 10
MAX_PAGES = 60           # 12 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def has_next(body: str) -> bool:
    return bool(re.search(r'<a[^>]+rel="next"', body))


def parse(body: str, category: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'(?=<div id="item_id_\d+")', body)[1:]:
        head = re.match(r'<div id="item_id_(\d+)"([^>]*)>', chunk)
        href = re.search(r"href='\s*(/items/[^'\s]+)", chunk)
        title = re.search(r"<h3 class='title[^']*'>(.*?)</h3>", chunk, re.DOTALL)
        price = re.search(r"<p class='price[^']*'>\s*(?:<span[^>]*>[^<]*</span>)?\s*([\d,]+(?:\.\d+)?)\s*₪", chunk)
        if not (head and href and title and price):
            continue
        value = float(price.group(1).replace(",", ""))
        name = clean_text(re.sub(r"<[^>]+>", " ", title.group(1)))
        if value <= 0 or not name:
            continue
        attrs = head.group(2)
        sub = re.search(r'data-category-title="([^"]*)"', attrs)
        brand = re.search(r'data-brand-title="([^"]*)"', attrs)
        code = re.search(r'data-item-code="([^"]*)"', attrs)
        image = re.search(r"<img class='img-responsive[^']*' src='([^']+)'", chunk)
        stock = re.search(r'class="stock_state[^"]*">\s*([^<]*?)\s*<', chunk)
        img = image.group(1) if image else ""
        if img.startswith("//"):
            img = "https:" + img
        elif img.startswith("/"):
            img = BASE + img
        sub_title = clean_text(sub.group(1)) if sub else ""
        out.append(Product(
            store=KEY, store_name=NAME, sku=head.group(1), title=name, price=value,
            url=BASE + quote(href.group(1), safe=_URL_SAFE),
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand=clean_text(brand.group(1)) if brand else "",
            category=sub_title or category, vertical="electronics",
            in_stock=not stock or stock.group(1) in ("", "in_stock"),
            specs=clean_text(code.group(1)) if code else "",
        ))
    return out


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, **kwargs)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    errors = 0
    seen: set[str] = set()
    for category in CATEGORIES:
        for number in range(1, MAX_PAGES + 1):
            r = await _fetch(client, f"{BASE}/{category}", params={"page": number} if number > 1 else None)
            await asyncio.sleep(DELAY)
            if r.status_code in (403, 429):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
                break
            errors = 0
            if r.status_code != 200:
                break
            products = parse(r.text, category.split("-", 1)[-1])
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            if not products or not has_next(r.text):
                break
