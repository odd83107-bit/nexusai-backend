"""ורדינון (vardinon.co.il) — read from the site's own sitemap and the product data embedded in each page; see sitemap_ld.py.

Shared platform with Naaman (naamanp.co.il). Sitemap: about 1,400 URLs.
Purchase check 2026-12-10 (one product page): add-to-cart text present; free delivery above 299 ILS, free returns in branches.
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ..models import Product
from .extras import Extra
from .sitemap_ld import SitemapLdStore

KEY = "vardinon"
NAME = "ורדינון"
BASE = "https://www.vardinon.co.il"
_STORE = SitemapLdStore(KEY, NAME, BASE, sitemap="/sitemap_vardinon.xml", only=r"/\d{5,}$", url_category=True)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in Extra(_STORE).crawl(client):      # attrs.barcode; rows with a price range are left out
        yield p
