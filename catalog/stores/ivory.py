"""Ivory (ivory.co.il) — computers, phones, tablets, consoles, cameras. Server-rendered category pages.

robots.txt disallows only `/files/banners/` and `/catalog_compare.php`. There is no JSON feed and the
sitemap does not answer, so the catalogue is read from the category pages the home page menu links to:
`catalog.php?act=cat&id=<n>`, named aliases (`laptops.html`, `cellphones.html`) and bare slugs
(`digital_camera`). A category shows 60 tiles per page; page N+1 is `catalog.php?act=cat&id=<n>&pg=N`
(zero-based, the first page has no `pg`). A tile is a `catalogVertical_item` block: product id in
`data-product-id`, link in the `product-anchor`, title in the image's `title`, price in the first
`<span class="price ">` — or, for a product on sale, in the `is-sale-price` block's `<span class="price">`
(the `eilatprice` spans are the VAT-free Eilat prices and are ignored).

Category pages link sub-categories the menu does not list; those are followed too (`MAX_CATEGORIES`).
Categories overlap (brand pages such as `Lenovo_Laptop.html` repeat `laptops.html`), so page 1 of every
link is read first, then categories are walked from the largest down and one whose first page holds
nothing new is not paged. Pages are heavy (~1.2 MB before compression), hence the 0.5 s pause.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "ivory"
NAME = "אייבורי"
BASE = "https://www.ivory.co.il"
DELAY = 0.5
MAX_PAGES = 60           # 60 products per page
MAX_CATEGORIES = 900     # category links followed (home page menu + those found on the way)
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"
_NOT_CATEGORIES = re.compile(r"^(?:stores|sales|jobs|blog|index|ivory_store\w*|brand/.*|computer/.*)(?:\.html)?$", re.I)
_BRANDS = (
    "Apple Samsung Xiaomi Lenovo HP Dell Asus Acer MSI Gigabyte Microsoft Sony Nintendo LG Google Huawei Honor "
    "OnePlus Oppo Motorola Nokia Logitech Razer Corsair HyperX SteelSeries Kingston SanDisk Seagate Crucial "
    "Intel AMD Nvidia Canon Nikon Fujifilm Panasonic GoPro DJI Insta360 JBL Bose Sennheiser Anker Belkin "
    "TP-Link D-Link Netgear Ubiquiti Epson Brother BenQ AOC Philips Garmin Fitbit Amazfit Dyson Bosch Ninja "
    "Hisense TCL Toshiba Western WD Lexar Transcend Zotac Sapphire Palit Asrock Cooler Thermaltake Antec "
    "Deepcool Noctua Lian NZXT Keychron Redragon Glorious Elgato Rode Marshall Realme Poco Nothing Tecno "
    "Blackview Oukitel Ulefone Meta Valve Jabra Synology QNAP Zyxel Mikrotik Apollox Dreame Roborock"
).split()
_BRAND = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(b) for b in _BRANDS) + r")(?![A-Za-z0-9])", re.I)
_CANON = {b.lower(): b for b in _BRANDS}


class Blocked(Exception):
    pass


def category_links(page: str) -> list[str]:
    """Paths of every category a page links to, in page order, without repeats. Product pages (the tiles'
    own links, and long hyphenated slugs from banners) are left out."""
    products = set(re.findall(r'product-anchor[^"]*"\s+href="([^"]+)"', page))
    found: dict[str, None] = {}
    for href in re.findall(r'href="([^"#]+)"', page):
        if href in products:
            continue
        href = href.replace("&amp;", "&")
        href = re.sub(r"^https?://www\.ivory\.co\.il/+", "", href).lstrip("/")
        by_id = re.match(r"catalog\.php\?act=cat&id=(\d+)$", href)
        if by_id:
            found["catalog.php?act=cat&id=" + by_id.group(1)] = None
        elif (re.match(r"^[\w%\-]+(?:\.html)?$", href) and ".php" not in href and href.count("-") < 4
              and not _NOT_CATEGORIES.match(href)):
            found[href] = None
    return list(found)


def _brand(title: str) -> str:
    m = _BRAND.search(title)
    if not m:
        return ""
    name = _CANON.get(m.group(1).lower(), m.group(1))
    return {"Western": "Western Digital", "WD": "Western Digital", "Cooler": "Cooler Master",
            "Lian": "Lian Li"}.get(name, name)


def parse(body: str, fallback_category: str = "") -> tuple[list[Product], str, int]:
    """Products of one category page, the category's paging path (`catalog.php?act=cat&id=N`, "" when the
    page has no paging links) and its number of pages."""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    category = clean_text(re.sub(r"<[^>]+>", " ", heading.group(1))) if heading else ""
    category = category or fallback_category
    out: list[Product] = []
    for chunk in re.split(r'(?=<div class="[^"]*catalogVertical_item)', body)[1:]:
        anchor = re.search(r'data-product-id="(\d+)"\s+class="[^"]*product-anchor[^"]*"\s+href="([^"]+)"', chunk)
        title = re.search(r'<img[^>]+data-src="([^"]*)"[^>]*?\salt="[^"]*"\s+title="([^"]+)"', chunk)
        price = re.search(r'<span class="price\s*">\s*([\d,]+(?:\.\d+)?)\s*</span>', chunk)
        sale = re.search(r'is-sale-price(?:(?!eilat)[^>])*>.*?<span class="price">\s*([\d,]+(?:\.\d+)?)\s*</span>',
                         chunk, re.DOTALL)
        price = sale or price
        if not (anchor and title and price):
            continue
        value = float(price.group(1).replace(",", ""))
        name = clean_text(title.group(2))
        if value <= 0 or not name:
            continue
        href = anchor.group(2).replace("&amp;", "&")
        if not href.startswith("http"):
            href = BASE + "/" + href.lstrip("/")
        image = title.group(1)
        if image and not image.startswith("http"):
            image = BASE + "/" + image.lstrip("/")
        out.append(Product(
            store=KEY, store_name=NAME, sku=anchor.group(1), title=name, price=value,
            url=quote(href, safe=_URL_SAFE), image=quote(image, safe=_URL_SAFE) if image else None,
            brand=_brand(name), category=category, vertical="electronics", in_stock=True, specs="",
        ))
    paging = re.findall(r'catalog\.php\?act=cat&(?:amp;)?id=(\d+)&(?:amp;)?pg=(\d+)"', body)
    if not paging:
        return out, "", 1
    ids = [i for i, _ in paging]
    own = max(set(ids), key=ids.count)
    pages = max(int(n) for i, n in paging if i == own) + 1
    return out, "catalog.php?act=cat&id=" + own, pages


async def _fetch(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, timeout=60)


async def _get(client: httpx.AsyncClient, path: str, state: dict) -> httpx.Response | None:
    r = await _fetch(client, BASE + "/" + path)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return None
    state["errors"] = 0
    return r if r.status_code == 200 else None


async def _page(client: httpx.AsyncClient, path: str, state: dict) -> tuple[list[Product], str, int]:
    r = await _get(client, path, state)
    return parse(r.text) if r is not None else ([], "", 1)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await _fetch(client, BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    first: list[tuple[int, str, list[Product]]] = []
    paged: set[str] = set()
    queue = category_links(home.text)
    queued = set(queue)
    position = 0
    while position < len(queue) and position < MAX_CATEGORIES:
        path = queue[position]
        position += 1
        if path in paged:
            continue          # already read under its named alias
        r = await _get(client, path, state)
        if r is None:
            continue
        for link in category_links(r.text):       # sub-categories the home page menu does not list
            if link not in queued:
                queued.add(link)
                queue.append(link)
        products, paging_path, pages = parse(r.text)
        if not products or (paging_path and paging_path in paged):
            continue
        if paging_path:
            paged.add(paging_path)
        first.append((pages, paging_path, products))
    seen: set[str] = set()
    for pages, paging_path, products in sorted(first, key=lambda row: -row[0]):
        fresh = [p for p in products if p.sku not in seen]
        if not fresh:
            continue          # a brand page or sub-category of something already read
        for p in fresh:
            seen.add(p.sku)
            yield p
        if not paging_path:
            continue
        for number in range(1, min(pages, MAX_PAGES)):
            more, _, _ = await _page(client, f"{paging_path}&pg={number}", state)
            if not more:
                break
            for p in more:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
