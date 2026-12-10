"""WooCommerce stores — public Store API (JSON), 100 products per page, same shape on every site."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import AsyncIterator
from urllib.parse import unquote

import httpx

from ..models import Product, apparel_attrs, clean_text


@dataclass(frozen=True)
class WooStore:
    KEY: str
    NAME: str
    base: str
    vertical: str = "electronics"
    delay: float = 0.3      # seconds between pages; a store whose robots.txt asks for more gets it from "delay" in its entry

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        page = 1
        while True:
            r = await client.get(f"{self.base}/wp-json/wc/store/products", params={"per_page": 100, "page": page})
            if r.status_code != 200:
                note = f"{self.KEY}: HTTP {r.status_code} on page {page}: {r.text[:200]!r}"
                print(f"[woocommerce] {note}", flush=True)
                if page == 1:       # a store that answers nothing must not look like an empty one: the old rows are kept
                    raise RuntimeError(note)
                break
            try:
                items = r.json()
            except ValueError:
                note = f"{self.KEY}: HTTP 200 on page {page} but not JSON: {r.text[:200]!r}"
                print(f"[woocommerce] {note}", flush=True)
                if page == 1:
                    raise RuntimeError(note)
                break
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
                extra = {}
                if self.vertical != "electronics":           # electronics rows stay exactly as they were
                    extra["attrs"] = _apparel(it, prices, price)
                yield Product(
                    store=self.KEY, store_name=self.NAME, sku=str(it["id"]), title=title, price=price,
                    url=it["permalink"], image=images[0].get("src") if images else None,
                    brand=clean_text(brands[0].get("name")) if brands else "",
                    category=" > ".join(clean_text(c.get("name")) for c in it.get("categories") or []),
                    vertical=self.vertical, in_stock=bool(it.get("is_in_stock", True)), **extra,
                )
            if page >= int(r.headers.get("x-wp-totalpages", page)):
                break
            page += 1
            await asyncio.sleep(self.delay)


def _apparel(it: dict, prices: dict, price: float) -> str:
    """Sizes, colours, gender, SKU, tags and list price of a fashion / sports product, as the Store API lists them.
    The product list has no stock per size: the sizes are the ones the model comes in."""
    attributes = {}
    for a in it.get("attributes") or []:
        terms = [clean_text(t.get("name"))[:40] for t in a.get("terms") or []][:60]
        if a.get("name") and terms:
            attributes[clean_text(a["name"])[:30]] = terms
    try:
        regular = int(prices.get("regular_price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
    except (TypeError, ValueError):
        regular = 0
    tags = [clean_text(t.get("name")) for t in it.get("tags") or []]
    span = prices.get("price_range") or {}          # set when the variations cost differently: `price` is then a "from" price
    return apparel_attrs(
        range=[span.get("min_amount"), span.get("max_amount")] if span and span.get("min_amount") != span.get("max_amount") else None,
        sku=clean_text(it.get("sku"))[:60], handle=unquote(str(it.get("slug") or ""))[:120],
        brand=", ".join(clean_text(b.get("name")) for b in (it.get("brands") or [])[:3]),
        tags=[t for t in tags if 0 < len(t) <= 60][:40], list=regular if regular > price else None, attr=attributes,
    )


STORES = [
    WooStore("firstprice", "פירסט פרייס", "https://www.firstprice.co.il"),
    WooStore("shukhashmal", "שוק החשמל", "https://www.shukhashmal.co.il"),
    WooStore("bestelectric", "בסט אלקטריק", "https://www.best-electric.co.il"),
    WooStore("topdeal", "טופדיל", "https://www.topdeal.co.il"),
    WooStore("fujicom", "פוג'יקום", "https://www.fujicom.co.il"),
    WooStore("miele", "Miele", "https://www.miele.co.il"),
    WooStore("tadiran", "תדיראן", "https://www.tadiran-group.co.il"),
]
