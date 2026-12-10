"""Shomrat Hazorea (shw.co.il) — furniture chain on Magento 2, read from the site's own GraphQL endpoint.

Same route as Betili (see betili.py): `POST /graphql` with `products(search:"", pageSize, currentPage)`.
robots.txt disallows URLs with a query string (`/*?`); the POST has none. About 1,000 products, ~22 requests.
A product page is `<BASE>/<url_key>` (no suffix). Titles are long and carry dimensions, material and seats.
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ..models import Product
from .betili import MagentoGraphql
from .extras import Extra

KEY = "shw"
NAME = "שמרת הזורע"
BASE = "https://www.shw.co.il"
_STORE = MagentoGraphql(KEY, NAME, BASE)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    async for p in Extra(_STORE).crawl(client):
        yield p
