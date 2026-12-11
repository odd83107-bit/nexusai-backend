"""Time2Buy (time2buy.co.il) — appliances, TVs, computers; the "live-shop" platform (ASP.NET), server-rendered.

robots.txt disallows /search/, the basket, sign-in and account pages; only the home page and the category pages are
read. The home page menu links every category as `/Category/0/<id>/0/0/<name>`; a category page lists all its
products at once (no paging): each tile has the name link `GeneralProductBoxNameLnk` to `/Product/<id>/<name>` and
the price in the element whose class ends in `BoxPrice` ("3,499&nbsp;₪", VAT included, the price any shopper pays).
About 40 category pages, one second apart. The product page has "הוסף לסל" (add to basket); it is never used.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "time2buy"
NAME = "טיים טו באי"
BASE = "https://www.time2buy.co.il"
DELAY = 1.0
MAX_ERRORS = 3

_CATEGORY = re.compile(r"""href=["'](?:https://www\.time2buy\.co\.il)?(/Category/0/(\d+)/0/0/[^"'#?]*)["']""")
_TILE = re.compile(r'<a href="(https://www\.time2buy\.co\.il/Product/(\d+)/[^"]+)" class="GeneralProductBoxNameLnk">([^<]+)</a>'
                   r'[\s\S]{0,700}?BoxPrice">\s*([\d,]+(?:\.\d+)?)&nbsp;₪')
_IMAGE = re.compile(r'<img src="(https://[^"]+/UploadImages/[^"]+)"[^>]*alt="([^"]*)"')


class Blocked(Exception):
    pass


def parse(body: str, category: str) -> list:
    """Products of one category page."""
    images = {clean_text(html.unescape(alt)): src for src, alt in _IMAGE.findall(body)}
    out = []
    for url, pid, name, price in _TILE.findall(body):
        title = clean_text(html.unescape(name))
        try:
            value = float(price.replace(",", ""))
        except ValueError:
            continue
        if not title or value <= 1:
            continue
        out.append(Product(
            store=KEY, store_name=NAME, sku=pid, title=title, price=value, url=url, image=images.get(title),
            brand="", category=category, vertical="electronics", in_stock=True,
            attrs=json.dumps({"sku": pid}, separators=(",", ":")),
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    errors = 0

    async def get(path: str):
        nonlocal errors
        await asyncio.sleep(DELAY)
        r = await client.get(BASE + path)
        if r.status_code in (403, 429):
            errors += 1
            if errors >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated HTTP {r.status_code}")
            return None
        errors = 0
        return r.text if r.status_code == 200 else None

    home = await get("/")
    if not home:
        raise RuntimeError(f"{KEY}: home page unavailable")
    categories = list(dict.fromkeys(path for path, _ in _CATEGORY.findall(home)))
    if not categories:
        raise RuntimeError(f"{KEY}: home page links no category")
    seen: set = set()
    for path in categories:
        body = await get(path)
        if not body:
            continue
        name = clean_text(html.unescape(path.rsplit("/", 1)[-1].replace("-", " ")))
        for product in parse(body, name):
            if product.sku not in seen:
                seen.add(product.sku)
                yield product
