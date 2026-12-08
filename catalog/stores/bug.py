"""Bug (bug.co.il) — server-rendered search pages, 30 product cubes per page, ?page=N."""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "bug"
NAME = "באג"
BASE = "https://www.bug.co.il"
# Bug has no public category feed, so the catalogue is collected through its own search.
SEED_QUERIES = ["מקרר", "מכונת כביסה"]
MAX_PAGES = 40


def parse(body: str, seed: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'(?=data-prodID="\d+"\s+data-statusid)', body)[1:]:
        chunk = chunk[:8000]
        sku = re.search(r'data-prodID="(\d+)"', chunk)
        name = re.search(r'data-fullName="([^"]+)"', chunk)
        href = re.search(r'<a href="(/[^"]+)" class="image', chunk)
        price = re.search(r'class="price">\s*<span>\s*([\d,]+(?:\.\d+)?)\s*₪', chunk)
        if not (sku and name and href and price):
            continue
        image = re.search(r'product-preview-image.*?data-original="([^"]+)"', chunk, re.DOTALL)
        brand = re.search(r'data-manufacturer="([^"]*)"', chunk)
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=clean_text(name.group(1)),
            price=float(price.group(1).replace(",", "")), url=BASE + quote(href.group(1), safe="/%"),
            image=image.group(1) if image else None, brand=clean_text(brand.group(1)) if brand else "",
            category=seed, vertical="electronics",
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    for seed in SEED_QUERIES:
        for page in range(1, MAX_PAGES + 1):
            r = await client.get(f"{BASE}/search", params={"q": seed, "page": page})
            if r.status_code != 200:
                break
            fresh = [p for p in parse(r.text, seed) if p.sku not in seen]
            if not fresh:
                break
            for p in fresh:
                seen.add(p.sku)
                yield p
            await asyncio.sleep(0.3)
