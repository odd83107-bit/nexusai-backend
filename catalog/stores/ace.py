"""ACE (ace.co.il) — Magento 2 store; the catalogue is read from the site's own GraphQL endpoint.

ACE sells far beyond technology (furniture, garden, car, tools, toys), so only three departments are taken:
"מוצרי חשמל וטלוויזיות" (category id 791), "מחשבים, סלולר ושמע" (1922) and "מזגנים ומוצרי אקלים" (1073).

robots.txt disallows `/catalog/`, `/catalogsearch/` and every URL with a query string (`/*?`), so category
pages cannot be paged through. `POST /graphql` (no query string) is what the storefront itself calls:
`products(filter:{category_id:{eq:ID}}, pageSize, currentPage)` returns sku, name, final price in ILS, stock,
image, the product's categories and its attributes (`product_brand_new` = brand). A product page is
`https://www.ace.co.il/<url_key>` (the url key is the SKU). About 5,000 products, ~110 requests.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "ace"
NAME = "אייס"
BASE = "https://www.ace.co.il"
MIN_PRICE = 3           # ILS; anything cheaper is a placeholder, not a price (real small parts (connectors, sockets, batteries) start at about 4 ILS)
DEPARTMENTS = {791: "appliances-tvs", 1922: "computers-cellular-audio", 1073: "air-conditioners-climate-products"}
PAGE_SIZE = 48
MAX_PAGES = 150
DELAY = 0.8
MAX_ERRORS = 3           # consecutive failed answers before the crawl gives up
SPECS_LENGTH = 500

QUERY = """{products(filter:{category_id:{eq:"%d"}},pageSize:%d,currentPage:%d,sort:{position:ASC}){
total_count page_info{total_pages}
items{sku name url_key stock_status short_description{html} small_image{url}
categories{name url_path level}
price_range{minimum_price{final_price{value currency}}}
custom_attributesV2{items{code ... on AttributeSelectedOptions{selected_options{label}}}}}}}"""


class Blocked(Exception):
    pass


def _category(categories: list, root: str) -> str:
    """The deepest category path of the product inside its department, as names joined by ' > '."""
    inside = [c for c in categories or [] if isinstance(c, dict) and (c.get("url_path") or "").startswith(root)]
    if not inside:
        return ""
    deepest = max(inside, key=lambda c: c.get("level") or 0)
    path = deepest.get("url_path") or ""
    chain = sorted((c for c in inside if path.startswith(c.get("url_path") or "~")), key=lambda c: c.get("level") or 0)
    return " > ".join(clean_text(c.get("name")) for c in chain)


def parse(data: dict, root: str) -> tuple[list[Product], int]:
    """Products of one GraphQL answer and the department's number of pages."""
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
            if isinstance(attr, dict) and attr.get("code") == "product_brand_new" and attr.get("selected_options"):
                brand = clean_text(attr["selected_options"][0].get("label"))
        image = (it.get("small_image") or {}).get("url") or ""
        text = re.sub(r"<[^>]+>", " | ", (it.get("short_description") or {}).get("html") or "")
        specs = re.sub(r"(?:\s*\|\s*)+", " | ", clean_text(text)).strip(" |")
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=float(price),
            url=f"{BASE}/{it['url_key']}", image=image if image.startswith("http") and "placeholder" not in image else None,
            brand=brand, category=_category(it.get("categories"), root), vertical="electronics",
            in_stock=it.get("stock_status") != "OUT_OF_STOCK", specs=specs[:SPECS_LENGTH],
        ))
    return out, pages


async def _page(client: httpx.AsyncClient, category_id: int, number: int) -> httpx.Response | None:
    try:
        r = await client.post(f"{BASE}/graphql", json={"query": QUERY % (category_id, PAGE_SIZE, number)},
                              headers={"Accept": "application/json"}, timeout=60)
    except httpx.TransportError:
        r = None
    await asyncio.sleep(DELAY)
    return r


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    errors = 0
    for category_id, root in DEPARTMENTS.items():
        number, pages = 1, 1
        while number <= min(pages, MAX_PAGES):
            r = await _page(client, category_id, number)
            if r is None or r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated failed answers, stopping")
                await asyncio.sleep(10)
                continue          # same page again
            errors = 0
            products, pages = parse(r.json(), root)
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            number += 1
