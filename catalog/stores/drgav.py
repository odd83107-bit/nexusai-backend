"""Dr. Gav (dr-gav.co.il) — read from the site's own sitemap and the product data embedded in each page; see sitemap_ld.py.

Magento; /graphql answers 403 (Cloudflare) to outside callers, pages answer normally. Sitemap: about 1,200 URLs.
Purchase check 2026-12-10 (one product page): add-to-cart text present, no "branches only / phone only" phrases; delivery to the home.
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ..models import Product
from .extras import Extra
from .sitemap_ld import SitemapLdStore

KEY = "drgav"
NAME = 'ד"ר גב'
BASE = "https://www.dr-gav.co.il"
_STORE = SitemapLdStore(KEY, NAME, BASE, sitemap="/sitemap.xml", only=r"/[^/]+/[0-9a-f]{8,}$", url_category=True)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in Extra(_STORE).crawl(client):      # attrs.barcode; rows with a price range are left out
        yield p
