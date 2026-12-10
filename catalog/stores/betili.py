"""Betili (betili-shop.com) — furniture chain on Magento 2; the catalogue is read from the site's own GraphQL endpoint.

`POST /graphql` (no query string; robots.txt does not mention it) is what the storefront itself calls:
`products(search:"", pageSize, currentPage)` returns sku, name, final price in ILS (VAT included, the price the
product page shows), stock, image and the product's categories. A product page is `<BASE>/<url_key><url_suffix>`
(here `/<sku>.html`). About 5,600 products, ~120 requests at 0.8 s.

Purchase check (2026-12-10, page text of /501499.html): "הוסף לסל" present, none of the "branches only /
phone only / quote" phrases. Delivery is charged per item and shown on the product page (sofa: 400 ILS, assembly
included, 30 business days; mattress: 190 ILS, 21 business days) — it is not part of the price stored here.

`MagentoGraphql` is the whole crawler; another open Magento store needs only its constants (see shw.py).
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

PAGE_SIZE = 48
MAX_PAGES = 400
DELAY = 0.8
MAX_ERRORS = 3           # consecutive failed answers before the crawl gives up
MIN_PRICE = 3            # ILS; anything cheaper is a placeholder, not a price
SPECS_LENGTH = 500

QUERY = """{products(search:"",pageSize:%d,currentPage:%d){
total_count page_info{total_pages}
items{sku name url_key url_suffix stock_status short_description{html} small_image{url}
categories{name url_path level}
price_range{minimum_price{final_price{value currency}}}}}}"""


class Blocked(Exception):
    pass


def _category(categories: list) -> str:
    """The deepest category path of the product, as names joined by ' > '."""
    real = [c for c in categories or [] if isinstance(c, dict) and c.get("url_path")]
    if not real:
        return ""
    deepest = max(real, key=lambda c: c.get("level") or 0)
    path = deepest["url_path"]
    chain = sorted((c for c in real if path == c["url_path"] or path.startswith(c["url_path"] + "/")),
                   key=lambda c: c.get("level") or 0)
    return " > ".join(clean_text(c.get("name")) for c in chain)


@dataclass(frozen=True)
class MagentoGraphql:
    KEY: str
    NAME: str
    base: str
    vertical: str = "furniture"

    def parse(self, data: dict) -> tuple[list[Product], int]:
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
            if (not sku or not title or not it.get("url_key") or not price or float(price) < MIN_PRICE
                    or final.get("currency") not in (None, "ILS")):
                continue
            image = (it.get("small_image") or {}).get("url") or ""
            text = re.sub(r"<[^>]+>", " | ", (it.get("short_description") or {}).get("html") or "")
            specs = re.sub(r"(?:\s*\|\s*)+", " | ", clean_text(text)).strip(" |")
            out.append(Product(
                store=self.KEY, store_name=self.NAME, sku=sku, title=title, price=float(price),
                url=f"{self.base}/{it['url_key']}{it.get('url_suffix') or ''}",
                image=image if image.startswith("http") and "placeholder" not in image else None,
                brand="", category=_category(it.get("categories")), vertical=self.vertical,
                in_stock=it.get("stock_status") != "OUT_OF_STOCK", specs=specs[:SPECS_LENGTH],
            ))
        return out, pages

    async def _page(self, client: httpx.AsyncClient, number: int) -> httpx.Response | None:
        try:
            r = await client.post(f"{self.base}/graphql", json={"query": QUERY % (PAGE_SIZE, number)},
                                  headers={"Accept": "application/json"}, timeout=60)
        except httpx.TransportError:
            r = None
        await asyncio.sleep(DELAY)
        return r

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        seen: set[str] = set()
        errors = 0
        number, pages = 1, 1
        while number <= min(pages, MAX_PAGES):
            r = await self._page(client, number)
            if r is None or r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                errors += 1
                if errors >= MAX_ERRORS:      # a 403 / challenge is a refusal: stop, keep the old rows
                    raise Blocked(f"{self.KEY}: repeated failed answers on page {number}, stopping")
                await asyncio.sleep(10)
                continue          # same page again
            errors = 0
            products, pages = self.parse(r.json())
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            number += 1


KEY = "betili"
NAME = "ביתילי"
BASE = "https://www.betili-shop.com"
_STORE = MagentoGraphql(KEY, NAME, BASE)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in _STORE.crawl(client):
        yield p
