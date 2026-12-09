"""City Deal (citydeal.co.il) — Next.js site; every category page embeds its product list as JSON.

robots.txt disallows `/search` and `/api/`, so neither is used. The home page menu links every category
(`/category/<slug>`); a category page carries `"products":[...]` (24 per page: id, title, price, sku = model
code, brand, description, categories, inStock) plus `"total"` / `"totalPages"`, and `?page=N` pages through it.
The page is asked for the way the site's own client navigation does (header `RSC: 1`), which returns the same
data as text (~120 KB) instead of the full HTML (~700 KB). Plain HTML is parsed too, as a fallback.

Categories overlap (a sub-category repeats its parent), so page 1 of every category is read first, then the
categories are walked from the largest down and a category whose first page holds nothing new is not paged.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text

KEY = "citydeal"
NAME = "סיטי דיל"
BASE = "https://www.citydeal.co.il"
DELAY = 0.6
MAX_PAGES = 80           # 24 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
RSC_HEADERS = {"RSC": "1"}
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def category_links(home: str) -> list[str]:
    found: dict[str, None] = {}
    for href in re.findall(r'href="(?:https://www\.citydeal\.co\.il)?/category/([^"#?/]+)"', home):
        found[unquote(href)] = None
    return list(found)


def _payload(body: str) -> str:
    """The React payload as plain text: as is for an RSC answer, un-escaped from the script chunks for HTML."""
    if "self.__next_f.push" not in body:
        return body
    parts = []
    for chunk in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', body, re.DOTALL):
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except ValueError:
            continue
    return "".join(parts)


def parse(body: str, category: str) -> tuple[list[Product], int]:
    """Products of one category page and the category's number of pages (0 when not stated)."""
    text = _payload(body)
    out: list[Product] = []
    total_pages = 0
    decoder = json.JSONDecoder()
    for m in re.finditer(r'"products":\[', text):
        try:
            items, end = decoder.raw_decode(text, m.end() - 1)
        except ValueError:
            continue
        pages = re.match(r',"total":\d+,"page":\d+,"pageSize":\d+,"totalPages":(\d+)', text[end:end + 120])
        if not pages:
            continue          # a carousel ("recommended" etc.), not the category's own list
        total_pages = int(pages.group(1))
        for it in items:
            if not isinstance(it, dict):
                continue
            sku = str(it.get("id") or "")
            title = clean_text(it.get("title"))
            href = it.get("href") or ""
            price = re.search(r"[\d,]+(?:\.\d+)?", str(it.get("price") or ""))
            if not sku or not title or not href.startswith("/") or not price:
                continue
            value = float(price.group(0).replace(",", ""))
            if value <= 0:
                continue
            image = it.get("image") or ""
            cats = [clean_text(c) for c in it.get("categories") or [] if isinstance(c, str)]
            model = clean_text(it.get("sku"))
            description = clean_text(it.get("description"))
            out.append(Product(
                store=KEY, store_name=NAME, sku=sku, title=title, price=value,
                url=BASE + quote(href, safe=_URL_SAFE),
                image=quote(image, safe=_URL_SAFE) if image.startswith("http") else None,
                brand=clean_text(it.get("brandName")) if it.get("brandName") != "$undefined" else "",
                category=" > ".join(cats[:3]) or category, vertical="electronics",
                in_stock=it.get("inStock") is not False,
                specs=" | ".join(x for x in (model, description) if x and x != "$undefined"),
            ))
        break
    return out, total_pages


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, **kwargs)


async def _page(client: httpx.AsyncClient, slug: str, number: int, state: dict) -> tuple[list[Product], int]:
    params = {"page": number} if number > 1 else None
    r = await _fetch(client, f"{BASE}/category/{quote(slug)}", params=params, headers=RSC_HEADERS)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return [], 0
    state["errors"] = 0
    if r.status_code != 200:
        return [], 0
    return parse(r.text, slug.replace("-", " "))


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await _fetch(client, BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    first: list[tuple[int, str, list[Product]]] = []
    for slug in category_links(home.text):
        products, pages = await _page(client, slug, 1, state)
        if products:
            first.append((pages, slug, products))
    seen: set[str] = set()
    for pages, slug, products in sorted(first, key=lambda row: -row[0]):
        fresh = [p for p in products if p.sku not in seen]
        if not fresh:
            continue          # sub-category of something already read
        for p in fresh:
            seen.add(p.sku)
            yield p
        for number in range(2, min(pages, MAX_PAGES) + 1):
            more, _ = await _page(client, slug, number, state)
            if not more:
                break
            for p in more:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
