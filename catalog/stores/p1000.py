"""P1000 (p1000.co.il) — online-only general shop; server-rendered category pages, no JSON.

P1000 sells far beyond technology, so only three departments of its top menu are taken (`DEPARTMENTS`):
"תקשורת וצילום" (phones, watches, audio, cameras), "מוצרי חשמל" and "מחשבים וציוד היקפי". Home and garden, sport /
camping / toys and fashion / pharma are left out.

The home page menu gives each department's groups and categories. A category page is
`/categories/category.aspx?categoryname=<name>&pnum=<page>` (30 products per page; robots.txt disallows only
the search page and `/shop/`). Each product is an `<li data-sku data-title>` block: link
`/sales/saledetails.aspx?productid=<id>`, brand logo `alt`, image, short spec lines, and one of two prices:

* "קנה עכשיו ב- 13,990"  - a fixed price, taken as is;
* "תן הצעה מעל ₪5,073"   - only the lowest offer the site accepts ("make an offer"), NOT a price. The product
  page still has a fixed buy-now price (`data-groupPrice`), so the page is opened for these products
  and that price is used; a product without it is skipped.

Order: every menu category (the product's category = department > group > category), then a sweep of each
department's own page for products no category listed. About 3,000 products; ~350 listing pages plus
one page per "make an offer" product: 36 minutes when measured, close to the 40-minute store limit of
`crawl.py` (raise `CRAWL_STORE_MINUTES` for it). To split a crawl, run with a
subset of `DEPARTMENTS`.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ..models import Product, clean_text

KEY = "p1000"
NAME = "P1000"
BASE = "https://www.p1000.co.il"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the cheapest real product costs about 30 ILS)
DEPARTMENTS = ("-smart_phones-", "-electric_appliances-", "-computers-")
DELAY = 0.7
MAX_PAGES = 120          # per category, 30 products per page
MAX_DETAILS = 3000       # product pages opened for a buy-now price
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up

_ITEM = re.compile(r"<li data-sku='(\d+)' data-title='[^']*'>(.*?)</li>", re.DOTALL)
_HREF = re.compile(r'href="(/sales/saledetails\.aspx\?productid=\d+)"\s+title="([^"]*)"')
_BRAND = re.compile(r"categoryResults_itemLogo\"><img src='[^']*' alt='([^']*)'")
_IMAGE = re.compile(r'<img src="(/media/products/[^"]+)"')
_SPECS = re.compile(r"<span>([^<]{2,120})</span>")
_BUY = re.compile(r"categoryResults_itemBuy'>[^<\d]*([\d,]+(?:\.\d+)?)")
_BID = re.compile(r"categoryResults_itemBid'")
_LAST_PAGE = re.compile(r"[?&]pnum=(\d+)")
_GROUP_PRICE = re.compile(r'data-groupPrice="([\d.]+)"')
_TOGGLE = re.compile(r'<a [^>]*class="headerMenu_toggle"[^>]*>')
_TOGGLE_NAME = re.compile(r'data-cat_name="([^"]+)"')
_TOGGLE_TITLE = re.compile(r'title="([^"]*)"')
_SECTION = re.compile(r'<div class="megaMenu_section"><strong>.*?<a [^>]*title="([^"]*)" href="[^"]*categoryname=([^"&]+)"[^>]*>.*?</strong>(.*?)(?=<div class="megaMenu_section">|\Z)', re.DOTALL)
_LEAF = re.compile(r'href="[^"]*categoryname=([^"&]+)"\s+title="([^"]*)"')


class Blocked(Exception):
    pass


def menu(home: str) -> list[tuple[str, str]]:
    """(category name in the URL, "department > group > category") for the departments that are taken, then
    the departments themselves as a last sweep."""
    out: dict[str, str] = {}
    tops = list(_TOGGLE.finditer(home))
    sweep: list[tuple[str, str]] = []
    for i, top in enumerate(tops):
        top_name = _TOGGLE_NAME.search(top.group(0))
        title = _TOGGLE_TITLE.search(top.group(0))
        if not top_name or top_name.group(1) not in DEPARTMENTS:
            continue
        department = clean_text(title.group(1)) if title else top_name.group(1).strip("-")
        block = home[top.end():tops[i + 1].start() if i + 1 < len(tops) else len(home)]
        for group_name, group_slug, body in _SECTION.findall(block):
            group = clean_text(group_name)
            leaves = _LEAF.findall(body)
            for slug, name in leaves:
                out.setdefault(slug, " > ".join(dict.fromkeys([department, group, clean_text(name)])))
            if not leaves:
                out.setdefault(group_slug, f"{department} > {group}")
        sweep.append((top_name.group(1), department))
    return list(out.items()) + sweep


def parse(body: str, category: str) -> tuple[list[Product], int]:
    """Products of one category page and the category's last page number.

    A product that only shows "make an offer above X" comes back with price 0.0: the caller must read its
    buy-now price from the product page (`buy_now_price`) or drop it.
    """
    out: list[Product] = []
    for sku, block in _ITEM.findall(body):
        href = _HREF.search(block)
        if not href:
            continue
        title = clean_text(href.group(2))
        buy = _BUY.search(block)
        if not title or not (buy or _BID.search(block)):
            continue
        brand = _BRAND.search(block)
        image = _IMAGE.search(block)
        text = block.split("categoryResults_textOverflow", 1)[-1].split("categoryResults_itemBottom", 1)[0]
        specs = [clean_text(s) for s in _SPECS.findall(text) if "סמן להשוואה" not in s]
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title,
            price=float(buy.group(1).replace(",", "")) if buy else 0.0,
            url=BASE + href.group(1), image=(BASE + image.group(1)) if image else None,
            brand=clean_text(brand.group(1)) if brand else "", category=category, vertical="electronics",
            in_stock=True, specs=" | ".join(s for s in specs if s)[:500],
        ))
    pages = [int(n) for n in _LAST_PAGE.findall(body.split('class="footer"')[0])]
    return out, max(pages or [1])


def buy_now_price(body: str) -> float:
    """The fixed buy-now price of a product page; 0.0 when the page has none."""
    m = _GROUP_PRICE.search(body)
    return float(m.group(1)) if m else 0.0


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0, "details": 0}

    async def get(url: str) -> str:
        try:
            r = await client.get(url)
        except httpx.TransportError:
            await asyncio.sleep(10)
            return ""
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429):
            state["errors"] += 1
            if state["errors"] >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
            return ""
        state["errors"] = 0
        return r.text if r.status_code == 200 else ""

    home = await get(BASE + "/")
    if not home:
        return
    seen: set[str] = set()
    for slug, category in menu(home):
        number, last = 1, 1
        while number <= min(last, MAX_PAGES):
            page = f"{BASE}/categories/category.aspx?categoryname={quote(slug, safe='')}"
            products, last_seen = parse(await get(page + (f"&pnum={number}" if number > 1 else "")), category)
            if not products:
                break
            last = max(last, last_seen)
            for p in products:
                if p.sku in seen:
                    continue
                seen.add(p.sku)
                if p.price <= 0:
                    if state["details"] >= MAX_DETAILS:
                        continue
                    state["details"] += 1
                    p.price = buy_now_price(await get(p.url))
                if p.price >= MIN_PRICE:
                    yield p
            number += 1
