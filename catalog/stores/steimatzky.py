"""Steimatzky (steimatzky.co.il) - the book chain's own shop; Magento, server-rendered category pages.

No public JSON. category_sitemap.xml lists ~1,000 category pages; the crawl reads the second-level ones
(`/ספרים/פרוזה`, `/משחקים/...`, `/english-books/...`), 40 tiles a page, `?p=N` for the next page and the total in
`toolbar-number`. Each tile carries a `product_data` JSON (Steimatzky's own SKU, name, image, URL), the author, a
stock flag (`product_outofstock`) and one price box per format. The price kept is the printed edition's
`finalPrice` ("מחיר מוצר" - what any shopper pays on the site); the separate "מועדון" price is a club price and is
ignored, and so is the digital (e-book) price. The site states its prices are not valid in the branches.

No ISBN is shown on the site: the identity is Steimatzky's 9-digit SKU, kept in `attrs.sku`; 13-digit EANs of
non-book items go into `attrs.barcode`. robots.txt disallows search and `?price=` filters, neither is read.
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

KEY = "steimatzky"
NAME = "סטימצקי"
BASE = "https://www.steimatzky.co.il"
DELAY = 1.0
PER_PAGE = 40
MAX_PAGES = 300
MAX_ERRORS = 3
SKIP = ("sale", "gift", "מבצע", "ספרים-דיגיטליים", "digital")
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def category_paths(sitemap: str) -> list[str]:
    out: dict[str, None] = {}
    for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap):
        path = unquote(loc).split("steimatzky.co.il", 1)[-1].strip("/")
        parts = path.split("/")
        if len(parts) == 2 and not any(s in path.lower() for s in SKIP):
            out[path] = None
    return list(out)


def total_count(body: str) -> int:
    nums = re.findall(r'toolbar-number">(\d+)<', body)
    return int(nums[-1]) if nums else 0


def _print_price(chunk: str) -> float:
    box = re.search(r'data-type="print" role="tabpanel">(.*?)(?:data-type="digital" role="tabpanel"|$)', chunk, re.S)
    part = box.group(1) if box else chunk
    m = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', part)
    return float(m.group(1)) if m else 0.0


def parse(body: str, category: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'class="product-mylist-actions mylist-wishlist"', body)[1:]:
        data = re.search(r"product_data='(\{.*?\})'", chunk)
        if not data:
            continue
        try:
            d = json.loads(html.unescape(data.group(1)))
        except ValueError:
            continue
        price = _print_price(chunk)
        title = clean_text(d.get("name") or "")
        sku = str(d.get("sku") or "")
        if price <= 0 or not title or not sku:
            continue
        author = re.search(r'class="author">.*?<a [^>]*>(.*?)</a>', chunk, re.S)
        writer = clean_text(html.unescape(author.group(1))) if author else ""
        facts = {"sku": sku}
        if gtin(sku) and len(sku) == 13:
            facts["barcode"] = sku
        if writer:
            facts["author"] = writer
        url = d.get("url") or f"{BASE}/{sku}"
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=price,
            url=quote(url, safe=_URL_SAFE),
            image=d.get("image") or None,
            brand="", category=category, vertical="books",
            in_stock='product_outofstock="true"' not in chunk.split("product-item-ratings", 1)[0],
            specs=writer,
            attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")),
        ))
    return out


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    try:
        return await client.get(url)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    r = await _get(client, BASE + "/category_sitemap.xml")
    r.raise_for_status()
    seen: set[str] = set()
    errors = 0
    for path in category_paths(r.text):
        category = path.replace("/", " > ").replace("-", " ")
        page = 1
        while page <= MAX_PAGES:
            await asyncio.sleep(DELAY)
            url = f"{BASE}/{quote(path, safe=_URL_SAFE)}" + (f"?p={page}" if page > 1 else "")
            resp = await _get(client, url)
            if resp.status_code in (403, 429) or "abuse.spd.co.il" in str(resp.url):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: {resp.status_code} x{errors}")
                break
            errors = 0
            if resp.status_code != 200:
                break
            items = parse(resp.text, category)
            for p in items:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            if not items or page * PER_PAGE >= total_count(resp.text):
                break
            page += 1
