"""Bezeq Store (bstore.bezeq.co.il) — Bezeq's electronics shop; every category page embeds its product list as JSON.

robots.txt allows everything. `/sitemap.xml` lists the category pages (`/<department>/<category>`, e.g.
`/electrical/freezer`) next to product pages (`/<department>/<number>`), brand pages and the blog. A category
page carries `var jsonResponse = JSON.parse("...")` with `categoryInfo` (department and category names) and
the whole `productList` (no paging): `makat` (the store's catalogue number, used as SKU), `productId` (the
number in the product URL), `mainTitle` + `title` (kind of product + brand and model), `price.productPrice`
in ILS, `categoryImage`, `brand`, `galleryShortDescription` (short specs) and `IsOutOfStackInd`.
A product page is `/<department>/<productId>?productMakat=<makat>` (the makat picks the colour / storage variant the price belongs to; the title does not name the variant). Only category pages are read (~250 requests of ~330 KB,
about 6 minutes); product pages are never opened. The shop sells devices outright, with no plan attached.

A product appears on several pages (its category, brand lists, "sales", "new"), and the category it names
itself (`CategoryLinkName`) is often one of the sale pages. So all pages are read before anything is yielded,
and a product gets the Hebrew name of the smallest non-promotional page of its own department that lists it. Departments outside technology and home electrics are left
out (`SKIP_DEPARTMENTS`: leisure / luggage / e-bikes, furniture and home, garden).
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "bezeqstore"
NAME = "בזק סטור"
BASE = "https://bstore.bezeq.co.il"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the cheapest real product is a 14.90 ILS cleaning kit)
DELAY = 0.8
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
MAX_PAGES = 600
SKIP_DEPARTMENTS = ("recreation", "home_living", "outdoor")
PROMO_WORDS = ("sale", "new", "homework", "outlet", "presale", "popular", "gift", "school", "black", "deal")
SKIP_SECTIONS = ("brand", "blog", "branches", "pages", "popular", "product", "home")

_LOC = re.compile(r"<loc>\s*https://bstore\.bezeq\.co\.il/([A-Za-z0-9_\-]+)/([A-Za-z0-9_\-]+)\s*</loc>")
_JSON = re.compile(r'var jsonResponse = JSON\.parse\("((?:[^"\\]|\\.)*)"\)')


class Blocked(Exception):
    pass


def category_paths(sitemap: str) -> list[str]:
    """`/<department>/<category>` pages of the sitemap (product pages end in a number and are left out)."""
    found: dict[str, None] = {}
    for section, name in _LOC.findall(sitemap):
        if section.lower() not in SKIP_SECTIONS and not name.isdigit():
            found[f"/{section}/{name}"] = None
    return list(found)


def parse(body: str, path: str) -> tuple[list[Product], str]:
    """Products of one category page and the page's Hebrew category name.

    A product's `category` is the page's name here; `crawl` picks the best page once every page was read.
    """
    m = _JSON.search(body)
    if not m:
        return [], ""
    try:
        data = json.loads(json.loads('"' + m.group(1) + '"'))
    except ValueError:
        return [], ""
    info = data.get("categoryInfo") or {}
    category = " > ".join(x for x in (clean_text(info.get("Name")), clean_text(info.get("SubCategoryName"))) if x)
    department = path.strip("/").split("/")[0]
    out: list[Product] = []
    for it in data.get("productList") or []:
        if not isinstance(it, dict):
            continue
        price = (it.get("price") or {}).get("productPrice")
        title = clean_text(f"{it.get('mainTitle') or ''} {it.get('title') or ''}")
        if not it.get("makat") or not it.get("productId") or not title or not price or float(price) < MIN_PRICE:
            continue
        own = (it.get("CategoryLinkName") or "").strip("/ ").lower()
        section = own.split("/")[0] or department
        if section in SKIP_DEPARTMENTS:
            continue
        image = it.get("categoryImage") or it.get("mainImage") or ""
        specs = " | ".join(clean_text(line) for line in (it.get("galleryShortDescription") or "").splitlines() if line.strip())
        out.append(Product(
            store=KEY, store_name=NAME, sku=str(it["makat"]), title=title, price=float(price),
            url=f"{BASE}/{section}/{it['productId']}?productMakat={it['makat']}",
            image=(BASE + image) if image.startswith("/") else (image or None),
            brand=clean_text(it.get("brand")), category=category,
            vertical="electronics", in_stock=not it.get("IsOutOfStackInd"), specs=specs[:500],
        ))
    return out, category


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    sitemap = await client.get(BASE + "/sitemap.xml")
    await asyncio.sleep(DELAY)
    if sitemap.status_code != 200:
        return
    found: dict[str, Product] = {}
    best: dict[str, tuple] = {}          # sku -> rank of the page its category was taken from (lower is better)
    errors = 0
    for path in category_paths(sitemap.text)[:MAX_PAGES]:
        try:
            r = await client.get(BASE + path)
        except httpx.TransportError:
            await asyncio.sleep(10)
            continue
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429):
            errors += 1
            if errors >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
            continue
        errors = 0
        if r.status_code != 200:
            continue
        products, name = parse(r.text, path)
        department, _, slug = path.strip("/").lower().partition("/")
        promo = any(word in slug for word in PROMO_WORDS)
        for p in products:
            own_department = p.url[len(BASE) + 1:].split("/")[0]
            rank = (promo, own_department != department, len(products))
            if p.sku not in found or rank < best[p.sku]:
                found[p.sku] = p
                best[p.sku] = rank
    for p in found.values():
        yield p
