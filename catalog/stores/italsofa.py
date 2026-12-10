"""איטלסופה (italsofa.co.il) — read from the site's own sitemap and the product data embedded in each page; see sitemap_ld.py.

Magento; /graphql answers 403, pages answer normally. Sitemap: about 2,270 URLs.
Purchase check 2026-12-10 (one product page): add-to-cart text present, phone purchase offered as an extra; free pickup
from the logistics centre, delivery charged per the shipping policy; three-year warranty.
Every colour of a product is its own page under one name (13 pages of "Audacia" at one price): `one_per_title` keeps one
row per name and leaves out a name whose pages show different prices (the corner "Audacia" at 15,364 / 18,340 / 20,363).
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ..models import Product
from .extras import Extra
from .sitemap_ld import SitemapLdStore

KEY = "italsofa"
NAME = "איטלסופה"
BASE = "https://www.italsofa.co.il"
_STORE = SitemapLdStore(KEY, NAME, BASE, sitemap="/sitemap.xml", only=r"^https?://[^/]+/(?=[a-z0-9]*\d)[a-z0-9]{12,}$", listing_categories=True, one_per_title=True)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in Extra(_STORE).crawl(client):      # attrs.barcode; rows with a price range are left out
        yield p
