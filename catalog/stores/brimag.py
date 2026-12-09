"""Brimag (brimag.co.il) — the importer of LG, Kenwood, Braun, De'Longhi; Magento, server-rendered category pages.

No public JSON. The home page menu links the product groups (`/מוצרים/<group>`); each group page lists 9
product tiles and names the next page in `<link rel="next">` (`?p=N`). A tile starts at
`<li id="product_category_<id>"` and carries the name, model code, brand, image, stock flag and the price in
`data-price-amount` (final price). robots.txt allows everything. About 435 products in all.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text

KEY = "brimag"
NAME = "ברימאג"
BASE = "https://www.brimag.co.il"
ROOT = "מוצרים"
DELAY = 0.6
MAX_PAGES = 80           # 9 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def group_links(home: str) -> list[str]:
    """Menu links of the form /מוצרים/<group> (one level under the products root)."""
    found: dict[str, None] = {}
    for href in re.findall(r'href="(?:https://www\.brimag\.co\.il)?/([^"#?]+)"', home):
        parts = unquote(href).strip("/").split("/")
        if len(parts) == 2 and parts[0] == ROOT:
            found["/".join(parts)] = None
    return list(found) or [ROOT]


def next_page(body: str) -> str | None:
    m = re.search(r'<link\s+rel="next"\s+href="([^"]+)"', body)
    return html.unescape(m.group(1)) if m else None


def parse(body: str, category: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'<li\s+id="product_category_\d+"', body)[1:]:
        sku = re.search(r'data-productid="(\d+)"', chunk)
        link = re.search(r'<a\s+href="([^"]+)"\s+class="action product_link"[^>]*?title="([^"]*)"', chunk, re.DOTALL)
        price = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', chunk)
        if not (sku and link and price):
            continue
        value = float(price.group(1))
        title = clean_text(link.group(2))
        if value <= 0 or not title:
            continue
        image = re.search(r'class="product-image-photo"\s+src="([^"]+)"', chunk)
        brand = re.search(r'product-brand">\s*<span[^>]*>([^<]*)</span>', chunk)
        model = re.search(r'product-model_name[^>]*>\s*([^<]*?)\s*</div>', chunk)
        short = re.search(r'product-short_description[^>]*>(.*?)</div>', chunk, re.DOTALL)
        specs = [clean_text(model.group(1)) if model else "",
                 clean_text(re.sub(r"<[^>]+>", " ", short.group(1))) if short else ""]
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=title, price=value,
            url=quote(unquote(html.unescape(link.group(1))), safe=_URL_SAFE),
            image=html.unescape(image.group(1)) if image else None,
            brand=clean_text(brand.group(1)) if brand else "", category=category, vertical="electronics",
            in_stock='product_outofstock="true"' not in chunk,
            specs=" | ".join(x for x in specs if x),
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    errors = 0
    home = await client.get(BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    seen: set[str] = set()
    for path in group_links(home.text):
        category = path.split("/")[-1].replace("-", " ")
        url: str | None = f"{BASE}/{quote(path)}"
        for _ in range(MAX_PAGES):
            r = await client.get(url)
            await asyncio.sleep(DELAY)
            if r.status_code in (403, 429):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
                break
            errors = 0
            if r.status_code != 200:
                break
            fresh = [p for p in parse(r.text, category) if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            url = next_page(r.text)
            if not url:
                break
            url = quote(unquote(url), safe=_URL_SAFE)
