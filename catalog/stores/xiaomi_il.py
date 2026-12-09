"""Xiaomi Israel (mi-il.co.il) — the official importer's store: phones, tablets, TVs, vacuums, watches.

robots.txt disallows `/search`, `/cart` and every URL with a query string (`/*?`), so no paging or filter
parameter is used. `/all-products` lists the whole catalogue (~330 products) on one page, which is all the
crawl reads. The site runs on the same platform as Bug: each product cube starts at `data-prodID="…"` with
`data-manufacturer`, `data-category` and `data-fullName`; link `/product/<slug>`, image in `data-original`,
price in `<span class="site-price">` (a struck-out `old-price`, when present, is ignored).
"""
from __future__ import annotations

import html
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "xiaomi_il"
NAME = "שיאומי ישראל"
BASE = "https://www.mi-il.co.il"
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


def parse(body: str) -> list[Product]:
    out: list[Product] = []
    seen: set[str] = set()
    for chunk in re.split(r'(?=data-prodID="\d+"\s+data-statusid)', body)[1:]:
        chunk = chunk[:6000]
        sku = re.search(r'data-prodID="(\d+)"', chunk)
        name = re.search(r'data-fullName="([^"]+)"', chunk)
        href = re.search(r'<a href="(/product/[^"?#]+)"', chunk)
        price = re.search(r'class="site-price">\s*([\d,]+(?:\.\d+)?)\s*₪', chunk)
        if not (sku and name and href and price) or sku.group(1) in seen:
            continue
        value = float(price.group(1).replace(",", ""))
        title = clean_text(name.group(1))
        if value <= 0 or not title:
            continue
        seen.add(sku.group(1))
        image = re.search(r'data-original="([^"]+)"', chunk)
        img = html.unescape(image.group(1)) if image else ""
        if img.startswith("/"):
            img = BASE + img
        brand = re.search(r'data-manufacturer="([^"]*)"', chunk)
        category = re.search(r'data-category="([^"]*)"', chunk)
        maker = clean_text(brand.group(1)) if brand else ""
        if maker and maker.lower() not in title.lower() and not re.search(r"redmi|xiaomi|poco|שיאומי", title, re.I):
            title = f"{maker.title() if maker.isupper() and len(maker) > 4 else maker} {title}"
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=title, price=value,
            url=BASE + quote(html.unescape(href.group(1)), safe="/%"),
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand=maker, category=clean_text(category.group(1)) if category else "", vertical="electronics",
            in_stock=True, specs="",
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    r = await client.get(BASE + "/all-products", timeout=60)
    if r.status_code != 200:
        return
    for p in parse(r.text):
        yield p
