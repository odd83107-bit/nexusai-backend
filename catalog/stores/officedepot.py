"""Office Depot (officedepot.co.il) — national chain; laptops, tablets, phones, printers, gaming, monitors.

Magento 2, no public JSON. robots.txt sets `Crawl-delay: 5` and disallows URLs with a query string except a
lone page number (`Allow: /*?p=*`, `Disallow: /*?p=*&`), plus `/checkout/`, `/customer/`, `/review/`; so
only the department pages and their `?p=N` pages are read, five seconds apart. Only the technology
departments are crawled (`DEPARTMENTS`) — pens, paper and school bags are not electronics. A department
includes its sub-categories; 45 tiles per page, the next page in `<link rel="next">`.

A tile is `<li class="product-item">`: title and link in `product-item-link`, the store's catalogue number in
`product-sku` (our `sku`), price in `data-price-amount` of the `data-price-type="finalPrice"` element (the
`oldPrice` one is the price before a sale; the Eilat price is ignored), image in `product-image-photo`.
A tile without the add-to-cart form cannot be bought online and is reported as out of stock.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "officedepot"
NAME = "אופיס דיפו"
BASE = "https://www.officedepot.co.il"
DEPARTMENTS = ["computers-tablets", "smartphones-and-accessories", "slvlr", "gaming", "pc-monitors",
               "computer-accessories", "printers-scanners", "ink-and-toners", "mvcri-hwml-26"]
DELAY = 5.0              # Crawl-delay in robots.txt
MAX_PAGES = 60           # 45 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def parse(body: str, fallback_category: str = "") -> tuple[list[Product], str]:
    """Products of one department page and the URL of its next page ("" on the last one)."""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    category = clean_text(re.sub(r"<[^>]+>", " ", heading.group(1))) if heading else ""
    category = category or fallback_category
    out: list[Product] = []
    for chunk in re.split(r'(?=<li class="[^"]*product-item\b)', body)[1:]:
        link = re.search(r'<a\s[^>]*?href="([^"]+)"[^>]*>(.*?)</a>',
                         chunk[max(chunk.find("product-item-name"), 0):], re.DOTALL)
        sku = re.search(r'<span class="product-sku">\s*([^<]+?)\s*</span>', chunk)
        price = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', chunk)
        if not (link and sku and price):
            continue
        value = float(price.group(1))
        title = clean_text(re.sub(r"<[^>]+>", " ", link.group(2)))
        if value <= 0 or not title:
            continue
        image = re.search(r'<img[^>]*?class="product-image-photo"\s+src="([^"]+)"', chunk)
        img = html.unescape(image.group(1)) if image else ""
        out.append(Product(
            store=KEY, store_name=NAME, sku=clean_text(sku.group(1)), title=title, price=value,
            url=quote(html.unescape(link.group(1)), safe=_URL_SAFE),
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand="", category=category, vertical="electronics",
            in_stock='data-role="tocart-form"' in chunk, specs="",
        ))
    following = re.search(r'<link rel="next" href="([^"]+)"', body)
    return out, html.unescape(following.group(1)) if following else ""


async def _fetch(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, timeout=60)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    errors = 0
    for department in DEPARTMENTS:
        url = f"{BASE}/{department}"
        for _ in range(MAX_PAGES):
            r = await _fetch(client, url)
            await asyncio.sleep(DELAY)
            if r.status_code in (403, 429):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
                break
            errors = 0
            if r.status_code != 200:
                break
            products, url = parse(r.text, department)
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            if not products or not re.match(r"^https://www\.officedepot\.co\.il/[^?]+\?p=\d+$", url):
                break         # last page, or a next link robots.txt does not allow
