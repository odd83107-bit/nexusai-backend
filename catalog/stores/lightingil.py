"""תאורה lighting.co.il (lighting.co.il) — read from the site's own sitemap and the product data embedded in each page; see sitemap_ld.py.

Magento; /graphql answers 403, pages answer normally. Sitemap: about 2,640 URLs.
Purchase check 2026-12-10 (one product page): add-to-cart text present. Delivery by order value: 69.9 ILS for 500-1,000,
99.9 ILS for 1,000-2,500, free above.
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ..models import Product
from .extras import Extra
from .sitemap_ld import SitemapLdStore

KEY = "lightingil"
NAME = "תאורה lighting.co.il"
BASE = "https://www.lighting.co.il"
_STORE = SitemapLdStore(KEY, NAME, BASE, sitemap="/sitemap.xml", only=r"/\d{6,}$", listing_categories=True)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in Extra(_STORE).crawl(client):      # attrs.barcode; rows with a price range are left out
        yield p
