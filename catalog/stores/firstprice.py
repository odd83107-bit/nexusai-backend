"""First Price (firstprice.co.il) — WooCommerce Store API, public JSON, 100 products per page."""
from __future__ import annotations

import asyncio
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "firstprice"
NAME = "פירסט פרייס"
API = "https://www.firstprice.co.il/wp-json/wc/store/products"


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    page = 1
    while True:
        r = await client.get(API, params={"per_page": 100, "page": page})
        if r.status_code != 200:
            break
        items = r.json()
        if not items:
            break
        for it in items:
            prices = it.get("prices") or {}
            try:
                price = int(prices.get("price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
            except (TypeError, ValueError):
                continue
            title = clean_text(it.get("name"))
            if not title or price <= 0 or not it.get("permalink"):
                continue
            images = it.get("images") or []
            brands = it.get("brands") or []
            yield Product(
                store=KEY, store_name=NAME, sku=str(it["id"]), title=title, price=price,
                url=it["permalink"], image=images[0].get("src") if images else None,
                brand=clean_text(brands[0].get("name")) if brands else "",
                category=" > ".join(clean_text(c.get("name")) for c in it.get("categories") or []),
                vertical="electronics", in_stock=bool(it.get("is_in_stock", True)),
            )
        if page >= int(r.headers.get("x-wp-totalpages", page)):
            break
        page += 1
        await asyncio.sleep(0.3)
