"""WooCommerce stores — public Store API (JSON), 100 products per page, same shape on every site."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text


@dataclass(frozen=True)
class WooStore:
    KEY: str
    NAME: str
    base: str
    vertical: str = "electronics"

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        page = 1
        while True:
            r = await client.get(f"{self.base}/wp-json/wc/store/products", params={"per_page": 100, "page": page})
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
                    store=self.KEY, store_name=self.NAME, sku=str(it["id"]), title=title, price=price,
                    url=it["permalink"], image=images[0].get("src") if images else None,
                    brand=clean_text(brands[0].get("name")) if brands else "",
                    category=" > ".join(clean_text(c.get("name")) for c in it.get("categories") or []),
                    vertical=self.vertical, in_stock=bool(it.get("is_in_stock", True)),
                )
            if page >= int(r.headers.get("x-wp-totalpages", page)):
                break
            page += 1
            await asyncio.sleep(0.3)


STORES = [
    WooStore("firstprice", "פירסט פרייס", "https://www.firstprice.co.il"),
    WooStore("shukhashmal", "שוק החשמל", "https://www.shukhashmal.co.il"),
    WooStore("bestelectric", "בסט אלקטריק", "https://www.best-electric.co.il"),
    WooStore("topdeal", "טופדיל", "https://www.topdeal.co.il"),
    WooStore("fujicom", "פוג'יקום", "https://www.fujicom.co.il"),
    WooStore("miele", "Miele", "https://www.miele.co.il"),
    WooStore("tadiran", "תדיראן", "https://www.tadiran-group.co.il"),
]
