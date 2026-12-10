"""Nespresso Israel (nespresso.com/il/he) — the brand's own shop; Magento 2, read through its GraphQL endpoint.

robots.txt disallows `/il/*?*` (any query string) and the raw catalogue paths; `POST /il/he/graphql` carries
no query string and is what the storefront calls. One query lists the catalogue (~140 products).
Only coffee machines ("מכונות", path `machines`) and accessories such as milk frothers and cups ("אביזרים",
path `original`) are taken. Capsules, the points shop (`points-catalog`) and business products (`b2b`, prices
without VAT) are left out. A product page is `/il/he/<url_key>`. A machine that comes in several colours is listed once per colour
(the "configurable" parent that only offers the choice is skipped). About 45 products, 2 requests.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "nespresso"
NAME = "נספרסו"
BASE = "https://www.nespresso.com/il/he"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the cheapest real accessory costs about 40 ILS)
DEPARTMENTS = ("machines", "original")       # url_path roots that are taken
PAGE_SIZE = 100
MAX_PAGES = 10
DELAY = 0.8

QUERY = """{products(filter:{price:{from:"1"}},pageSize:%d,currentPage:%d){
total_count page_info{total_pages}
items{__typename sku name url_key stock_status short_description{html} small_image{url}
categories{name url_path level}
price_range{minimum_price{final_price{value currency}}}}}}"""


def _category(categories: list) -> str:
    """The deepest category path inside the taken departments, as names joined by ' > '; '' when outside them."""
    inside = [c for c in categories or [] if isinstance(c, dict)
              and (c.get("url_path") or "").split("/")[0] in DEPARTMENTS]
    if not inside:
        return ""
    # A machine's last level is a page named after the model itself; the category stops one level above it.
    inside = [c for c in inside if (c.get("level") or 0) <= 3]
    if not inside:
        return ""
    deepest = max(inside, key=lambda c: c.get("level") or 0)
    path = deepest.get("url_path") or ""
    chain = sorted((c for c in inside if path == c.get("url_path") or path.startswith((c.get("url_path") or "~") + "/")),
                   key=lambda c: c.get("level") or 0)
    names = [clean_text(c.get("name")) for c in chain]
    return " > ".join(n for i, n in enumerate(names) if i == 0 or n != names[i - 1])


def parse(data: dict) -> tuple[list[Product], int]:
    """Machines and accessories of one GraphQL answer, and the catalogue's number of pages."""
    block = ((data or {}).get("data") or {}).get("products") or {}
    pages = int((block.get("page_info") or {}).get("total_pages") or 0)
    out: list[Product] = []
    for it in block.get("items") or []:
        if not isinstance(it, dict) or it.get("__typename") == "ConfigurableProduct":
            continue          # a colour chooser; each colour is listed as a product of its own
        category = _category(it.get("categories"))
        sku = str(it.get("sku") or "")
        title = clean_text(it.get("name"))
        final = (((it.get("price_range") or {}).get("minimum_price") or {}).get("final_price") or {})
        price = final.get("value")
        if not category or not sku or not title or not it.get("url_key") or not price or float(price) < MIN_PRICE or final.get("currency") != "ILS":
            continue
        image = (it.get("small_image") or {}).get("url") or ""
        text = re.sub(r"<[^>]+>", " | ", (it.get("short_description") or {}).get("html") or "")
        specs = re.sub(r"(?:\s*\|\s*)+", " | ", clean_text(text)).strip(" |")
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku,
            title=title if re.search(r"nespresso|נספרסו", title, re.IGNORECASE) else f"{title} Nespresso",
            price=float(price), url=f"{BASE}/{it['url_key']}",
            image=image if image.startswith("http") and "placeholder" not in image else None,
            brand="Nespresso", category=category, vertical="electronics",
            in_stock=it.get("stock_status") != "OUT_OF_STOCK", specs=specs[:500],
        ))
    return out, pages


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    number, pages = 1, 1
    while number <= min(pages, MAX_PAGES):
        try:
            r = await client.post(f"{BASE}/graphql", json={"query": QUERY % (PAGE_SIZE, number)},
                                  headers={"Accept": "application/json"}, timeout=60)
        except httpx.TransportError:
            return
        await asyncio.sleep(DELAY)
        if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
            return
        products, pages = parse(r.json())
        for p in products:
            if p.sku not in seen:
                seen.add(p.sku)
                yield p
        number += 1
