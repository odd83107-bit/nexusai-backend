"""LastPrice (lastprice.co.il) — server-rendered search, 30 tiles per query. Has an official affiliate program.

robots.txt disallows the infinite-scroll endpoint (MoreProducts), so only the first page of each
search is read and coverage comes from many search terms (category x brand).
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text
from .ucp import SEEDS

KEY = "lastprice"
NAME = "לאסט פרייס"
BASE = "https://www.lastprice.co.il"
BIG_CATEGORIES = ["מקרר", "מכונת כביסה", "מייבש כביסה", "מדיח כלים", "תנור בנוי", "טלוויזיה", "מזגן", "שואב אבק"]
BRANDS = ["Samsung", "LG", "Bosch", "Sharp", "Haier", "Hisense", "TCL", "Electrolux", "AEG", "Beko", "Midea",
          "Siemens", "Whirlpool", "Candy", "Tadiran", "Electra", "Tornado", "Sony", "Xiaomi", "Dyson"]


def parse(body: str, seed: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'class="[^"]* infinite-item"', body)[1:]:
        head = re.search(r'id="tile-title(\d+)"[^>]*>(.*?)</h3>\s*<span class="sr-only">\s*מחיר\s*₪\s*([\d,]+(?:\.\d+)?)', chunk, re.DOTALL)
        href = re.search(r'class="prodLink"\s+href="([^"]+)"', chunk)
        if not (head and href):
            continue
        image = re.search(r'<img class="prodimg[^"]*"\s+src="([^"]+)"', chunk)
        specs = re.search(r'class="shortdesc">(.*?)</div>', chunk, re.DOTALL)
        img = image.group(1) if image else None
        out.append(Product(
            store=KEY, store_name=NAME, sku=head.group(1), title=clean_text(head.group(2)),
            price=float(head.group(3).replace(",", "")), url=href.group(1),
            image=(BASE + img) if img and img.startswith("/") else img, brand="", category=seed,
            vertical="electronics",
            specs=clean_text(re.sub(r"<[^>]+>", " | ", specs.group(1))) if specs else "",
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    seen: set[str] = set()
    queries = SEEDS["electronics"] + [f"{c} {b}" for c in BIG_CATEGORIES for b in BRANDS]
    for query in queries:
        r = await client.get(f"{BASE}/category.asp", params={"q": query})
        if r.status_code == 200:
            for p in parse(r.text, query.split()[0]):
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
        await asyncio.sleep(0.4)
