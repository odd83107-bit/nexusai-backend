"""Tzomet Sfarim (booknet.co.il) - the book chain's own shop; server-rendered category pages.

No public JSON. sitemap.xml (one file, ~18 MB) lists ~72,000 product pages and the ~210 category pages
(`/קטגוריות/<name>-<id>`). A category page lists 30 product tiles, `?&page=N` for the next pages, and says how
many products it holds ("N מוצרים נמצאו"). A tile (`<div class="products product-cube" data-prodID=...>`) carries
the name, the publisher (`data-manufacturer`), the author line, the image, the price actually charged in `<ins>`
(the struck-out list price is in `<del>`) and an "add to cart" button. The product URL and the image file name end
in the item's code: a 13-digit EAN/ISBN for imported books and non-book items (kept in `attrs.barcode` when the
check digit is right), but Tzomet's own 10-12 digit catalogue number for most Hebrew books (kept only in
`attrs.sku`). The ISBN of Hebrew books is not shown anywhere on the site.

robots.txt allows everything but cart, checkout, account, tag, author and search pages; none of those is read.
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

KEY = "tzomet"
NAME = "צומת ספרים"
BASE = "https://www.booknet.co.il"
DELAY = 1.0
PER_PAGE = 30
MAX_PAGES = 400
MAX_ERRORS = 3
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def category_links(sitemap: str) -> list[str]:
    out: dict[str, None] = {}
    for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap):
        path = unquote(loc).split("booknet.co.il", 1)[-1]
        if path.startswith("/קטגוריות/"):
            out[path] = None
    return list(out)


def total_count(body: str) -> int:
    m = re.search(r"(\d[\d,]*)\s*מוצרים נמצאו", body)
    return int(m.group(1).replace(",", "")) if m else 0


def _price(chunk: str) -> float:
    m = re.search(r"<ins>\s*([\d,]+(?:\.\d+)?)\s*₪", chunk)
    return float(m.group(1).replace(",", "")) if m else 0.0


def parse(body: str, category: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'<div class="products product-cube', body)[1:]:
        pid = re.search(r'data-prodID="(\d+)"', chunk)
        link = re.search(r'<a\s+href="(/[^"]+)"', chunk)
        title = re.search(r'<h3 class="productTitle">(.*?)</h3>', chunk, re.S)
        if not (pid and link and title):
            continue
        price = _price(chunk)
        name = clean_text(html.unescape(title.group(1)))
        if price <= 0 or not name:
            continue
        path = unquote(html.unescape(link.group(1)))
        img = re.search(r'data-original="([^"]+)"', chunk)
        brand = re.search(r'data-manufacturer="([^"]*)"', chunk)
        author = re.search(r'product-author">(.*?)</div>', chunk, re.S)
        tail = re.search(r"-(\d{8,14})$", path)
        facts = {"sku": tail.group(1)} if tail else {}
        code = gtin(tail.group(1)) if tail and len(tail.group(1)) == 13 else ""
        if code:
            facts["barcode"] = code
        writer = clean_text(html.unescape(re.sub(r"<[^>]+>", " ", author.group(1)))) if author else ""
        if writer:
            facts["author"] = writer
        out.append(Product(
            store=KEY, store_name=NAME, sku=pid.group(1), title=name, price=price,
            url=BASE + quote(path, safe=_URL_SAFE),
            image=img.group(1) if img else None,
            brand=clean_text(html.unescape(brand.group(1))) if brand else "",
            category=category, vertical="books",
            in_stock="addToCart(" in chunk,
            specs=writer,
            attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else "",
        ))
    return out


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    try:
        return await client.get(url)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    r = await _get(client, BASE + "/sitemap.xml")
    r.raise_for_status()
    cats = category_links(r.text)
    seen: set[str] = set()
    errors = 0
    for path in cats:
        category = path.split("/", 2)[2].rsplit("-", 1)[0].replace("-", " ")
        page = 1
        while page <= MAX_PAGES:
            await asyncio.sleep(DELAY)
            url = BASE + quote(path, safe=_URL_SAFE) + (f"?&page={page}" if page > 1 else "")
            resp = await _get(client, url)
            if resp.status_code in (403, 429):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: {resp.status_code} x{errors}")
                break
            errors = 0
            if resp.status_code != 200:
                break
            items = parse(resp.text, category)
            fresh = [p for p in items if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            if not items or page * PER_PAGE >= total_count(resp.text):
                break
            page += 1
