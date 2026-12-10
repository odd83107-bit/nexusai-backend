"""Super-Pharm online (shop.super-pharm.co.il) — care, beauty, perfume, hygiene, baby care, health and contact lenses.

The electrics department is taken by `superpharm.py`; this file takes the pharma world. Since the owner's decision of
2026-12-10 the regulated classes (supplements, non-prescription medicines, medical devices, infant formula, treatment
products) are read too, each tagged `reg:<class>` in `specs`; prescription medicines, cannabis, sexual wellness and
mosquito repellents stay out. Which class is in or out is switched in `pharma_rules.ENABLED`, not here.

Route: the same server-rendered category pages as `superpharm.py` (SAP Hybris). robots.txt disallows `*?q=`,
`/cart` and `*/search`; none of them is used. A category page is a grid of 30 `<a class="item-box-link">` tiles,
`?page=N` pages through it (`<link rel="next">` names the next page).

Price rule (checked on product pages, see `pharma-discovery.md`):
  * `data-price` is the shelf price; `data-discountPrice`, when present, is the sale price the product page shows
    to every anonymous visitor (the page's schema.org offer carries it). The price used = discountPrice or price.
  * `data-lifeStylePrice` is the club (Lifestyle) price: never used as the price, kept only as `club:<price>` in `specs`.
  * a sale has an end date on the page ("המחיר בתוקף עד ..."); the end date is not read.
`attrs` (JSON, the convention of `extras.py`): `barcode` — the tile's `data-favorite-id` when it is a GTIN with a correct
check digit, `sku` — Super-Pharm's own product code, `reg` — the `pharma_rules` class ("ok", "supplement", "otc", ...).
Facts kept in `specs`: `reg:<class>` for regulated products, `ean:<barcode>` (the tile's `data-favorite-id`, which is
also the image file name `<barcode>.jpg` — the key that joins the same item across stores), `list:<shelf price>` when
a sale price is used, `club:<price>`, `seller:external` for marketplace items (`mp-...`; ordered and paid at
Super-Pharm), `size:<text>` — the size line the tile prints under the name (e.g. `70 מ"ל`); most titles do not carry
the size, so the index must read it from here.

Departments taken: /care, /cosmetics, /health, the care-type parts of /infants-and-toddlers, and contact lenses and
lens care from /optics. Left out whole: mosquito repellents, cannabis, sexual wellness, glasses and sunglasses, food,
home, toys, baby furniture / clothing / car seats and everything else.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text
from .extras import gtin
from .pharma_rules import allowed, classify, tag

KEY = "superpharm_care"
NAME = "סופר-פארם"
BASE = "https://shop.super-pharm.co.il"
DELAY = 1.5
MAX_PAGES = 300
MAX_ERRORS = 3
MIN_PRICE = 1.0

DEPARTMENTS = ["/care", "/cosmetics", "/infants-and-toddlers", "/health", "/optics"]
# category numbers left out (regulated or not the pharma world); the number is the last path part `/c/<number>`
SKIP_NUMBERS = {
    "15110000",   # care/mosquitoes-repellent (biocides: not decided)
    "30130000",   # health/cannabis
    "30210000",   # health/sexual wellness
    "65110000",   # optics/sunglasses
    "65100000",   # optics/glasses
    "25150000",   # car seats
    "25170000",   # trolleys and cases
    "25230000",   # furniture for babies
    "25160000",   # baby bedding
    "25190000",   # toys
    "25210000",   # baby clothing
    "25100000",   # baby safety
}

_LINK = re.compile(r'<a class="item-box-link"\s+href="([^"]+)"(.*?)(?=<a class="item-box-link"|<link rel="next"|\Z)', re.DOTALL)
_ATTR = re.compile(r'data-([A-Za-z-]+)="([^"]*)"')
_IMAGE = re.compile(r'<img\s[^>]*?src="(https?://[^"]+)"')
_SIZE = re.compile(r'class="description-wrap">\s*<span>\s*([^<]{1,40}?)\s*</span>')
_NEXT = re.compile(r'<link rel="next" href="[^"]*[?&]page=(\d+)"')


class Blocked(Exception):
    pass


def number_of(path: str) -> str:
    m = re.search(r"/c/(\d+)", path)
    return m.group(1) if m else ""


def category_links(body: str, under: str) -> list[str]:
    pattern = r'href="(%s/[^/"?#]+/c/\d+)"' % re.escape(under)
    return [p for p in dict.fromkeys(re.findall(pattern, body)) if number_of(p) not in SKIP_NUMBERS]


def _num(text: str) -> float:
    try:
        return float((text or "").replace(",", ""))
    except ValueError:
        return 0.0


def parse(body: str) -> tuple[list[Product], int, int]:
    """(products, next page number or 0, number of tiles skipped as regulated)."""
    out: list[Product] = []
    skipped = 0
    for href, block in _LINK.findall(body):
        attrs: dict[str, str] = {}
        for key, value in _ATTR.findall(block):
            attrs.setdefault(key.lower(), value)
        sku = attrs.get("id") or ""
        name = clean_text(html.unescape(attrs.get("name") or ""))
        shelf, sale, club = _num(attrs.get("price")), _num(attrs.get("discountprice")), _num(attrs.get("lifestyleprice"))
        price = sale if 0 < sale < shelf or (sale > 0 and not shelf) else shelf
        if not sku or not name or price < MIN_PRICE or not href.startswith("/"):
            continue
        brand = clean_text(html.unescape(attrs.get("brand") or ""))
        category = " > ".join(clean_text(x) for x in (attrs.get("category") or "").split("/") if x.strip())
        title = name if not brand or brand.lower() in name.lower() else f"{brand} {name}"
        kind = classify(title, category + " " + href)
        if not allowed(kind):
            skipped += 1
            continue
        notes = [tag(kind)] if tag(kind) else []
        ean = attrs.get("favorite-id") or ""
        facts = {"sku": sku, "reg": kind}
        code13 = gtin(ean) or gtin(ean.zfill(12)) or gtin(ean.zfill(13))     # a GTIN with a correct check digit only
        if code13:
            facts["barcode"] = code13
        if re.fullmatch(r"\d{8,14}", ean):
            notes.append("ean:" + ean)
        if sale and sale < shelf:
            notes.append("list:%g" % shelf)
        if club:
            notes.append("club:%g" % club)
        if sku.startswith("mp-"):
            notes.append("seller:external")
        size = _SIZE.search(block)
        if size and clean_text(html.unescape(size.group(1))):
            notes.append("size:" + clean_text(html.unescape(size.group(1))))
        image = _IMAGE.search(block)
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=price, url=BASE + href,
            image=image.group(1) if image else None, brand=brand, category=category, vertical="pharma",
            in_stock=attrs.get("oos") != "true", specs=" | ".join(notes), attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")),
        ))
    # a marketplace item has no category of its own: it gets the page's commonest one
    paths = [p.category for p in out if p.category]
    if paths:
        common = max(set(paths), key=paths.count)
        for p in out:
            if not p.category:
                p.category = common
    following = _NEXT.search(body)
    return out, int(following.group(1)) if following else 0, skipped


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}

    async def get(path: str, page: int = 0) -> str:
        try:
            r = await client.get(BASE + path, params={"page": page} if page else None, timeout=60)
        except httpx.TransportError:
            await asyncio.sleep(15)
            return ""
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429, 473) or "Link11 access denied" in r.text[:400]:
            state["errors"] += 1
            if state["errors"] >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated refusals (HTTP {r.status_code}), stopping")
            await asyncio.sleep(20)
            return ""
        state["errors"] = 0
        return r.text if r.status_code == 200 else ""

    home = await get("/")
    todo: list[str] = []
    for dept in DEPARTMENTS:
        todo += category_links(home, dept)
    seen: set[str] = set()
    visited: set[str] = set()
    while todo:
        path = todo.pop(0)
        if path in visited:
            continue
        visited.add(path)
        body = await get(path)
        products, following, _ = parse(body)
        if not products and "item-box-link" not in body:
            todo += category_links(body, path.rsplit("/c/", 1)[0])       # a landing page: read what is under it
            continue
        pages = 1
        while True:
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            if not following or pages >= MAX_PAGES:
                break
            body = await get(path, following)
            products, following, _ = parse(body)
            pages += 1
            if not body:
                break
