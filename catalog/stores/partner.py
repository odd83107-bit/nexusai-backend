"""Partner Store (partnerplus.partner.co.il; store.partner.co.il redirects there) — the operator's equipment shop.

Magento 2 behind a PWA front: every page is an empty shell and the data comes from `POST /graphql`, which
robots.txt allows. One query pages through the whole catalogue: `products(filter:{price:{from:"1"}})` returns
sku, name, final price in ILS (the outright price; plans are sold elsewhere on partner.co.il), stock, image,
categories and attributes (`brand`). A product page is `/<url_key>`. Phones are "configurable" products whose
variants are colours at one price; storage size is part of the product name. Refurbished devices sit in the
"מכשירים מחודשים" category. About 1,250 products, ~30 requests, 1-2 minutes.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "partner"
NAME = "פרטנר"
BASE = "https://partnerplus.partner.co.il"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the cheapest real product is a 29 ILS accessory)
PAGE_SIZE = 48
MAX_PAGES = 100
DELAY = 0.8
MAX_ERRORS = 3           # consecutive failed answers before the crawl gives up
SPECS_LENGTH = 500
BRAND_STORES = ("applestore", "samsungstore")       # shop-in-shop pages; a regular category is preferred

QUERY = """{products(filter:{price:{from:"1"}},pageSize:%d,currentPage:%d){
total_count page_info{total_pages}
items{sku name url_key stock_status short_description{html} small_image{url}
categories{name url_path level}
price_range{minimum_price{final_price{value currency}}}
custom_attributesV2{items{code ... on AttributeSelectedOptions{selected_options{label}}}}}}}"""


class Blocked(Exception):
    pass


def _category(categories: list) -> str:
    """The product's deepest category path as names joined by ' > ', a regular category before a brand store."""
    known = [c for c in categories or [] if isinstance(c, dict) and c.get("url_path")]
    if not known:
        return ""
    deepest = max(known, key=lambda c: (not c["url_path"].startswith(BRAND_STORES), c.get("level") or 0))
    path = deepest["url_path"]
    chain = sorted((c for c in known if path == c["url_path"] or path.startswith(c["url_path"] + "/")),
                   key=lambda c: c.get("level") or 0)
    return " > ".join(clean_text(c.get("name")) for c in chain)


def parse(data: dict) -> tuple[list[Product], int]:
    """Products of one GraphQL answer and the catalogue's number of pages."""
    block = ((data or {}).get("data") or {}).get("products") or {}
    pages = int((block.get("page_info") or {}).get("total_pages") or 0)
    out: list[Product] = []
    for it in block.get("items") or []:
        if not isinstance(it, dict):
            continue
        sku = str(it.get("sku") or "")
        title = clean_text(it.get("name"))
        final = (((it.get("price_range") or {}).get("minimum_price") or {}).get("final_price") or {})
        price = final.get("value")
        if not sku or not title or not it.get("url_key") or not price or float(price) < MIN_PRICE or final.get("currency") not in (None, "ILS"):
            continue
        brand = ""
        for attr in ((it.get("custom_attributesV2") or {}).get("items") or []):
            if isinstance(attr, dict) and attr.get("code") == "brand" and attr.get("selected_options"):
                brand = clean_text(attr["selected_options"][0].get("label"))
        image = (it.get("small_image") or {}).get("url") or ""
        text = re.sub(r"<[^>]+>", " | ", (it.get("short_description") or {}).get("html") or "")
        specs = re.sub(r"(?:\s*\|\s*)+", " | ", clean_text(text)).strip(" |")
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=float(price),
            url=f"{BASE}/{it['url_key']}", image=image if image.startswith("http") and "placeholder" not in image else None,
            brand=brand, category=_category(it.get("categories")), vertical="electronics",
            in_stock=it.get("stock_status") != "OUT_OF_STOCK", specs=specs[:SPECS_LENGTH],
        ))
    return out, pages


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    errors = 0
    number, pages = 1, 1
    while number <= min(pages, MAX_PAGES):
        try:
            r = await client.post(f"{BASE}/graphql", json={"query": QUERY % (PAGE_SIZE, number)},
                                  headers={"Accept": "application/json"}, timeout=60)
        except httpx.TransportError:
            r = None
        await asyncio.sleep(DELAY)
        if r is None or r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
            errors += 1
            if errors >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated failed answers, stopping")
            await asyncio.sleep(10)
            continue          # same page again
        errors = 0
        products, pages = parse(r.json())
        for p in products:
            if p.sku not in seen:
                seen.add(p.sku)
                yield p
        number += 1
