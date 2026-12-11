"""Eyal Peretz electrical appliances (eyalhashmal.co.il) — a CashCow shop (cdn.cashcow.co.il), server-rendered.

No product feed. Route: the shop's own sitemap (`/crowlers/sitemap`, linked from robots.txt) lists every category
as `/c/<name>`; each category listing shows 24 product tiles a page and is paged with `?frompage=1&page=N`. A tile
is `<div class="product cc-prod-id ..." id="<id>" data-permalink=.. data-name=..>` and carries the link
`/p/<permalink>`, the image and `price_new` (the price everyone pays, VAT included; `price_old` is the struck-out
price and is not used). A category is left as soon as a page brings no product not already seen, so parent
categories that repeat their children cost one page. About 3,000 products, a few hundred requests, 1 s apart.

Checked 11.12.2026 on product pages: price as on the tile, "הוספה לעגלה" / "קנו עכשיו", no club price, no Eilat
price; payment online, home delivery or pickup in Rishon LeZion. The maker's model code is in the title
(QE77S95H, VB9014WH): the index reads it from there.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text

KEY = "eyalhashmal"
NAME = "אייל פרץ מוצרי חשמל"
BASE = "https://www.eyalhashmal.co.il"
VERTICAL = "electronics"
MIN_PRICE = 10            # ILS; cheaper is a placeholder
DELAY = 1.0               # seconds between requests (robots.txt asks for no delay; we keep one anyway)
MAX_PAGES = 60            # pages per category
MAX_SITEMAP_PAGES = 60
MAX_ERRORS = 3

_TILE_SPLIT = re.compile(r'<div class="product cc-prod-id')
_ID = re.compile(r'\bid="(\d+)"')
_NAME = re.compile(r'data-name="([^"]+)"')
_LINK = re.compile(r'href="(https://www\.eyalhashmal\.co\.il/p/[^"]+)"')
_PRICE = re.compile(r'class="price_new low-price[^"]*"[^>]*>([\s\S]{0,300}?)</h3>')
_AMOUNT = re.compile(r"([\d,]+(?:\.\d+)?)")
_IMAGE = re.compile(r'<img[^>]+src="(https://cdn\.cashcow\.co\.il/[^"]+)"')
_OUT = re.compile(r"אזל(?:ה)? מהמלאי|out-of-stock|outofstock", re.IGNORECASE)
_LOC = re.compile(r"<loc>([^<]+)</loc>")


class Blocked(Exception):
    pass


def parse(body: str, category: str = "") -> list[Product]:
    out: list[Product] = []
    for block in _TILE_SPLIT.split(body)[1:]:
        block = block[:12000]
        pid, name, link, price = _ID.search(block), _NAME.search(block), _LINK.search(block), _PRICE.search(block)
        if not pid or not name or not link or not price:
            continue
        amount = _AMOUNT.search(html.unescape(re.sub(r"<[^>]+>", " ", price.group(1))))
        if not amount:
            continue
        value = float(amount.group(1).replace(",", ""))
        if value < MIN_PRICE:
            continue
        title = clean_text(html.unescape(name.group(1)).replace("⁦", "").replace("⁩", "").replace("‏", ""))
        image = _IMAGE.search(block)
        out.append(Product(
            store=KEY, store_name=NAME, sku=pid.group(1), title=title, price=value,
            url=quote(unquote(link.group(1)), safe=":/?=&%"), image=image.group(1) if image else None,
            brand="", category=category, vertical=VERTICAL, in_stock=not _OUT.search(block),
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    errors = 0

    async def fetch(url: str) -> str | None:
        nonlocal errors
        try:
            r = await client.get(url, timeout=40)
        except httpx.TransportError:
            r = None
        await asyncio.sleep(DELAY)
        if r is not None and r.status_code == 200:
            errors = 0
            return r.text
        errors += 1
        if errors >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated refusals, stopping at {url}")
        return None

    index = await fetch(BASE + "/crowlers/sitemap")
    if not index:
        raise RuntimeError(f"{KEY}: sitemap unavailable")
    maps = [u for u in _LOC.findall(index) if "sitemap" in u][:MAX_SITEMAP_PAGES] or [BASE + "/crowlers/sitemap"]
    categories: list[str] = []
    for m in maps:
        body = index if m == BASE + "/crowlers/sitemap" else await fetch(m.replace("&amp;", "&"))
        for loc in _LOC.findall(body or ""):
            if "/c/" in loc and loc not in categories:
                categories.append(loc.replace("&amp;", "&"))

    seen: set[str] = set()
    for cat in categories:
        name = clean_text(unquote(cat.rsplit("/c/", 1)[-1]).replace("_", " "))
        name = re.sub(r"\s+[A-Z0-9]{5}(?:\s+[A-Z0-9]{5})*$", "", name)
        for page in range(1, MAX_PAGES + 1):
            body = await fetch(cat if page == 1 else f"{cat}?frompage=1&page={page}")
            if not body:
                break
            fresh = [p for p in parse(body, name) if p.sku not in seen]
            if not fresh:
                break
            for p in fresh:
                seen.add(p.sku)
                yield p
