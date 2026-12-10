"""Stores read from their own sitemap plus the product data embedded in each product page (schema.org JSON-LD).

For chains whose JSON interface refuses outside callers (403 on /graphql) but whose pages answer normally and
list every product in `sitemap.xml`. One request per product page, so it is slow on purpose: 0.8 s apart,
3,000 products take about 40 minutes. robots.txt is honoured (a disallowed URL is skipped). Pages without a
`Product` block (categories, articles) cost one request and are dropped. Three refusals in a row (403 / 429 /
challenge page) stop the crawl with `Blocked`, so the old rows are kept.

The price is `offers.price` (or `lowPrice`) in ILS — the VAT-included price the page shows the shopper.
Delivery is not part of it; each store file notes the terms seen on a product page.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import AsyncIterator, Iterator
from urllib.parse import unquote, urlsplit

import httpx

from ..models import Product, clean_text

DELAY = 0.8
MAX_ERRORS = 3
MAX_SITEMAPS = 60
MIN_PRICE = 3
SPECS_LENGTH = 500
_LD = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?([^<\]]+)", re.I)


class Blocked(Exception):
    pass


def _nodes(data) -> Iterator[dict]:
    if isinstance(data, list):
        for item in data:
            yield from _nodes(item)
    elif isinstance(data, dict):
        yield data
        yield from _nodes(data.get("@graph"))


def _is(node: dict, kind: str) -> bool:
    t = node.get("@type")
    return t == kind or (isinstance(t, list) and kind in t)


def read_page(body: str) -> tuple[dict | None, str]:
    """The page's schema.org Product (None when there is none) and its breadcrumb as 'a > b > c'."""
    product, crumbs = None, ""
    for raw in _LD.findall(body):
        try:
            data = json.loads(raw.strip(), strict=False)
        except ValueError:
            continue
        for node in _nodes(data):
            if _is(node, "Product") and product is None:
                product = node
            elif _is(node, "BreadcrumbList") and not crumbs:
                names = []
                for el in node.get("itemListElement") or []:
                    item = el.get("item") if isinstance(el, dict) else None
                    name = (el.get("name") if isinstance(el, dict) else None) or (item.get("name") if isinstance(item, dict) else None)
                    if name:
                        names.append(clean_text(str(name)))
                crumbs = " > ".join(names[1:-1] if len(names) > 2 else names[:1])    # without "home" and the product itself
    return product, crumbs


def _offer(product: dict) -> tuple[float, str, bool]:
    offers = product.get("offers")
    offer = offers[0] if isinstance(offers, list) and offers else offers if isinstance(offers, dict) else {}
    raw = offer.get("price") or offer.get("lowPrice") or 0
    try:
        price = float(str(raw).replace(",", ""))
    except ValueError:
        price = 0.0
    return price, str(offer.get("priceCurrency") or "ILS"), "OutOfStock" not in str(offer.get("availability") or "")


@dataclass(frozen=True)
class SitemapLdStore:
    KEY: str
    NAME: str
    base: str
    sitemap: str = "/sitemap.xml"
    skip: str = ""                # regex of sitemap URLs that are certainly not product pages
    only: str = ""                # regex a product URL must match (when the shop's product URLs have a clear shape)
    vertical: str = "furniture"

    def parse(self, body: str, url: str) -> Product | None:
        product, crumbs = read_page(body)
        if not product:
            return None
        title = clean_text(str(product.get("name") or ""))
        price, currency, in_stock = _offer(product)
        if not title or price < MIN_PRICE or currency != "ILS":
            return None
        image = product.get("image")
        if isinstance(image, list):
            image = image[0] if image else None
        if isinstance(image, dict):
            image = image.get("url")
        brand = product.get("brand")
        brand = brand.get("name") if isinstance(brand, dict) else brand if isinstance(brand, str) else ""
        specs = clean_text(re.sub(r"<[^>]+>", " ", str(product.get("description") or "")))
        sku = str(product.get("sku") or product.get("mpn") or product.get("productID") or urlsplit(url).path.strip("/"))
        return Product(
            store=self.KEY, store_name=self.NAME, sku=sku, title=title, price=price, url=url,
            image=image if isinstance(image, str) and image.startswith("http") else None,
            brand=clean_text(str(brand or "")), category=crumbs, vertical=self.vertical, in_stock=in_stock,
            specs=specs[:SPECS_LENGTH],
        )

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        from .konimbo import Robots       # the same robots.txt reader the Konimbo crawler uses
        robots = Robots()
        try:
            r = await client.get(self.base + "/robots.txt")
            if r.status_code == 200 and "<html" not in r.text[:500].lower():
                robots = Robots(r.text)
        except httpx.HTTPError:
            pass
        errors = 0

        async def fetch(url: str) -> str | None:
            nonlocal errors
            try:
                r = await client.get(url, timeout=40)
            except httpx.TransportError:
                r = None
            await asyncio.sleep(DELAY)
            if r is not None and r.status_code == 200 and "Attention Required" not in r.text[:600]:
                errors = 0
                return r.text
            if r is None or r.status_code in (403, 429, 503) or r.status_code == 200:
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{self.KEY}: repeated refusals, stopping at {url}")
            return None

        maps, pages, seen_maps = [self.sitemap if self.sitemap.startswith("http") else self.base + self.sitemap], [], set()
        while maps and len(seen_maps) < MAX_SITEMAPS:
            m = maps.pop(0)
            if m in seen_maps:
                continue
            seen_maps.add(m)
            body = await fetch(m)
            if body is None:
                if not pages and not maps:
                    raise RuntimeError(f"{self.KEY}: sitemap {m} unavailable")
                continue
            for loc in _LOC.findall(body):
                loc = loc.strip().replace("&amp;", "&")
                (maps if loc.split("?")[0].endswith((".xml", ".xml.gz")) else pages).append(loc)
        skip = re.compile(self.skip) if self.skip else None
        only = re.compile(self.only) if self.only else None
        seen: set[str] = set()
        for url in dict.fromkeys(pages):
            path = urlsplit(url).path
            if (skip and skip.search(url)) or (only and not only.search(unquote(url))) or path in ("", "/") or not robots.allowed(unquote(path)) or not robots.allowed(path):
                continue
            body = await fetch(url)
            p = self.parse(body, url) if body else None
            if p and p.sku not in seen:
                seen.add(p.sku)
                yield p
