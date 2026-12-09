"""Bug (bug.co.il), full catalogue — server-rendered category pages, 30 product cubes per page, `?page=N`.

robots.txt disallows only `*/feed/`, `*/wp-admin/`, `*printprodtxt.asp?` and `*prodtxt.asp?`; none is used.
There is no JSON feed (the sitemap lists product URLs without prices), so the catalogue is read from the
category pages the home page menu links to: `/laptops/`, `/smartphones/`, `/consoles/`,
`/278-טלוויזיות`, … and the brand pages (`/apple/`, `/samsung/`). A category page carries the same cubes
as the search page: each starts at `data-prodID="…"` with `data-manufacturer` and `data-fullName`; the
link and image are in the `product-preview-image` anchor, the price in `<div class="price">`, a one-line
description in `<span class="c3">` (kept in `specs`). The page links every page number (`class="num"`).

Categories and brand pages overlap, so page 1 of every link is read first, then the department pages are
walked from the largest down, the brand pages (one manufacturer on the whole first page) after them, and
a page whose first page holds nothing new is not paged. The toy department (menu links
whose slug is Hebrew words only, and the toy and furniture brand pages in `_TOYS`) is left out: it is not
electronics. A menu path is requested exactly as written — `/laptops/` answers, `/laptops` is a 404. Pages are ~1.4 MB before compression.
"""
from __future__ import annotations

import asyncio
import html
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text

KEY = "bug"
NAME = "באג"
BASE = "https://www.bug.co.il"
DELAY = 0.5
MAX_PAGES = 120          # 30 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"
_SKIP = re.compile(
    r"^/(?:$|cart|support|bitol|jobs|about-us|contact|branches|tradein|search|terms|delivery|business|privacy|"
    r"clubtakanon|accessibility|mastercarddaytakanon|recycleproducts|yourbug|my-bug|llms\.txt|customerservice|"
    r"reset-password|compare-products|books|cdn-cgi|images|content|lib|page/|brand/|sale/|100-)", re.I)
_HEBREW_ONLY = re.compile(r"^/[֐-׿\-]+/?$")
_KEEP_HEBREW = ("/מכשירי-קשר",)
_TOYS = re.compile(r"^/(?:toys|foxmind|playmobil|playmager|cliptoys|smart-sketcher|giiker|myfirst|keisar)$")


class Blocked(Exception):
    pass


def category_links(home: str) -> list[str]:
    """Paths of the category and brand pages linked from the home page, in page order, without repeats."""
    found: dict[str, str] = {}
    for href in re.findall(r'href="([^"]+)"', home):
        href = html.unescape(href)
        href = re.sub(r"^https?://www\.bug\.co\.il", "", href)
        path = unquote(href.split("?")[0].split("#")[0])
        if not path.startswith("/") or _SKIP.match(path) or re.search(r"\.\w{2,5}$", path):
            continue
        if _HEBREW_ONLY.match(path) and path.rstrip("/") not in _KEEP_HEBREW:
            continue          # toys and games department
        key = path.rstrip("/").lower()
        if _TOYS.match(key):
            continue
        # the path is kept exactly as the menu writes it: "/laptops/" answers, "/laptops" is a 404
        if key not in found or (path.endswith("/") and not found[key].endswith("/")):
            found[key] = path
    return list(found.values())


def parse(body: str, fallback_category: str = "") -> tuple[list[Product], int]:
    """Products of one category page and the category's number of pages."""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    category = clean_text(re.sub(r"<[^>]+>", " ", heading.group(1))) if heading else ""
    category = re.sub(r"^קטלוג\s+", "", category) or fallback_category
    out: list[Product] = []
    for chunk in re.split(r'(?=data-prodID="\d+"\s+data-statusid)', body)[1:]:
        chunk = chunk[:9000]
        sku = re.search(r'data-prodID="(\d+)"', chunk)
        name = re.search(r'data-fullName="([^"]+)"', chunk)
        href = re.search(r'<a href="(/[^"]+)" class="image', chunk)
        price = re.search(r'class="price">\s*<span>\s*([\d,]+(?:\.\d+)?)\s*₪', chunk)
        if not (sku and name and href and price):
            continue
        value = float(price.group(1).replace(",", ""))
        title = clean_text(name.group(1))
        if value <= 0 or not title:
            continue
        image = re.search(r'product-preview-image.*?data-original="([^"]+)"', chunk, re.DOTALL)
        img = html.unescape(image.group(1)) if image else ""
        if img.startswith("//"):
            img = "https:" + img
        elif img.startswith("/"):
            img = BASE + img
        brand = re.search(r'data-manufacturer="([^"]*)"', chunk)
        blurb = re.search(r'<span class="c3">(.*?)</span>', chunk, re.DOTALL)
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=title, price=value,
            url=BASE + quote(html.unescape(href.group(1)), safe="/%"),
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand=clean_text(brand.group(1)) if brand else "", category=category, vertical="electronics",
            in_stock=True,
            specs=clean_text(re.sub(r"<[^>]+>", " ", blurb.group(1))).rstrip(". ") if blurb else "",
        ))
    numbers = [int(n) for n in re.findall(r'[?&](?:amp;)?page=(\d+)[^"]*"\s+class="num', body)]
    return out, max(numbers) if numbers else 1


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, timeout=60, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, timeout=60, **kwargs)


async def _page(client: httpx.AsyncClient, path: str, number: int, state: dict) -> tuple[list[Product], int]:
    params = {"page": number} if number > 1 else None
    r = await _fetch(client, BASE + quote(path), params=params)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return [], 1
    state["errors"] = 0
    if r.status_code != 200:
        return [], 1
    return parse(r.text, path.strip("/").replace("-", " "))


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await _fetch(client, BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    first: list[tuple[int, str, list[Product]]] = []
    for path in category_links(home.text):
        products, pages = await _page(client, path, 1, state)
        if products:
            first.append((pages, path, products))
    seen: set[str] = set()
    # department pages first (their heading is the product's category), brand pages after them
    for pages, path, products in sorted(first, key=lambda row: (len({p.brand for p in row[2]}) == 1, -row[0])):
        fresh = [p for p in products if p.sku not in seen]
        if not fresh:
            continue          # a brand page or sub-category of something already read
        for p in fresh:
            seen.add(p.sku)
            yield p
        for number in range(2, min(pages, MAX_PAGES) + 1):
            more, _ = await _page(client, path, number, state)
            if not more:
                break
            for p in more:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
