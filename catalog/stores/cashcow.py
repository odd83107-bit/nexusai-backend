"""Stores built on CashCow (cashcow.co.il), read from the shop's own sitemap and product pages.

The sitemap is `<BASE>/crowlers/sitemap` (named in robots.txt); larger shops split it into `?page=N` parts, which the
top file lists. Product pages are the `/p/<name>` entries. One request per product page, `delay` seconds apart
(1 s by default; robots.txt is honoured), so 500 products take about 9 minutes.

Price: the page's sale offer (`offer-sale`, shown with the retail price struck through) when there is one, else its
retail offer (`offer-retail`), each read from `data-realprice`: the VAT-included price every shopper pays.
Not used: the club price (`club-price-cont`, shown to members only) and the "like / share to unlock" offers.
A page with a price of 0 or no retail offer is left out.
Stock: schema.org `availability` (InStock), else the page's out-of-stock button.
Category: the page's breadcrumb (schema.org ListItem names), without the home link.
attrs: sku (the shop's own id), barcode (when that id is a valid GTIN), and the manufacturer's
model when the title or page states one ("דגם X", or a Latin code with digits such as BES870/A).
A refusal waits Retry-After (at most 120 s, else 10 s); three refusals in a row (403 / 429) stop the crawl with an error, so the old rows are kept.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator
from urllib.parse import unquote, urlsplit

import httpx

from ..models import Product, clean_text

MAX_PAGES = 3000
MAX_REFUSALS = 3

_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
_NAME = re.compile(r'itemprop="name" content="([^"]+)"')
_SKU = re.compile(r'itemprop="sku" content="([^"]*)"')
_IMAGE = re.compile(r'og:image" content="([^"]+)"')
_SALE = re.compile(r'class="product-title offer-sale [\s\S]{0,600}?data-realprice="([\d.]+)"')
_RETAIL = re.compile(r'class="product-title offer-retail [\s\S]{0,600}?data-realprice="([\d.]+)"')
_AVAIL = re.compile(r'itemprop="availability" href="https?://schema\.org/(\w+)"')
_CRUMB = re.compile(r'itemprop="itemListElement"[\s\S]{0,600}?itemprop="name"[^>]*>\s*([^<]+?)\s*<')
_BRAND = re.compile(r'itemprop="brand"[^>]*content="([^"]+)"')
_MODEL_HE = re.compile(r'דגם[:\s]+([A-Za-z0-9][A-Za-z0-9\-/.]{2,30})')
_MODEL_CODE = re.compile(r'(?<![A-Za-z0-9])([A-Za-z]{1,6}[\- ]?\d{2,}[A-Za-z0-9\-/]*|\d{2,}[A-Za-z]{1,4}[A-Za-z0-9\-/]*)(?![A-Za-z0-9])')


def model_from(title: str, page: str = "") -> str:
    """The manufacturer's model: "דגם X" in the title or page, else the first Latin code with digits in the title."""
    m = _MODEL_HE.search(title) or _MODEL_HE.search(page)
    if m:
        return m.group(1).rstrip("./-")
    m = _MODEL_CODE.search(title)
    return m.group(1).rstrip("./-") if m and not re.fullmatch(r"\d+\s*(?:W|V|L|cm|mm|ml|GB|TB)?", m.group(1), re.I) else ""


class CashcowStore:
    def __init__(self, key: str, name: str, base: str, vertical: str, delay: float = 1.0):
        self.KEY, self.NAME, self.base, self.vertical, self.delay = key, name, base.rstrip("/"), vertical, delay

    async def _sitemap(self, client: httpx.AsyncClient) -> list[str]:
        r = await client.get(self.base + "/crowlers/sitemap")
        r.raise_for_status()
        locs = _LOC.findall(r.text)
        parts = [u for u in locs if "/crowlers/sitemap" in u]
        for u in parts:
            await asyncio.sleep(self.delay)
            locs += _LOC.findall((await client.get(html.unescape(u))).text)
        seen, out = set(), []
        for u in locs:
            u = html.unescape(u)
            if "/p/" in urlsplit(u).path and u not in seen:
                seen.add(u)
                out.append(u)
        return out[:MAX_PAGES]

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        from .konimbo import Robots
        robots = Robots()
        try:
            r = await client.get(self.base + "/robots.txt")
            if r.status_code == 200:
                robots = Robots(r.text)
        except httpx.HTTPError:
            pass
        urls = await self._sitemap(client)
        if not urls:
            raise RuntimeError(f"{self.KEY}: no product pages in the sitemap")
        refusals = 0
        for url in urls:
            path = urlsplit(url).path
            if not (robots.allowed(unquote(path)) and robots.allowed(path)):
                continue
            await asyncio.sleep(self.delay)
            try:
                r = await client.get(url)
            except httpx.HTTPError:
                continue
            if r.status_code in (403, 429):
                refusals += 1
                if refusals >= MAX_REFUSALS:
                    raise RuntimeError(f"{self.KEY}: repeated refusals, stopping at {url}")
                wait = r.headers.get("retry-after", "")
                await asyncio.sleep(min(float(wait), 120) if wait.isdigit() else 10)
                continue
            refusals = 0
            if r.status_code != 200:
                continue
            p = self.product(url, r.text)
            if p:
                yield p

    def product(self, url: str, page: str) -> Product | None:
        name, price = _NAME.search(page), _SALE.search(page) or _RETAIL.search(page)
        if not name or not price or float(price.group(1)) <= 0:
            return None
        title = clean_text(html.unescape(name.group(1)))
        sku = _SKU.search(page)
        sku = clean_text(sku.group(1)) if sku else ""
        image = _IMAGE.search(page)
        avail = _AVAIL.search(page)
        in_stock = avail.group(1) == "InStock" if avail else "out-of-qty-button" not in page
        crumbs = [clean_text(html.unescape(c)) for c in _CRUMB.findall(page)]
        crumbs = [c for c in crumbs if c and c != title and c not in ("ראשי", "דף הבית", "דף בית", "בית")]
        brand = _BRAND.search(page)
        model = model_from(title)
        from .extras import gtin
        facts = {k: v for k, v in (("sku", sku), ("barcode", gtin(sku)), ("model", model)) if v}
        return Product(
            store=self.KEY, store_name=self.NAME, sku=sku or urlsplit(url).path, title=title,
            price=float(price.group(1)), url=url, image=image.group(1) if image else None,
            brand=clean_text(html.unescape(brand.group(1))) if brand else "",
            category=" > ".join(crumbs), vertical=self.vertical, in_stock=in_stock,
            attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else "",
        )
