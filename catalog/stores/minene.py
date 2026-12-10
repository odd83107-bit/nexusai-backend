"""Minene (minene.net) — baby and toddler chain, own label: clothing, bedding, bath, nursing, toys, stroller gear.

Magento 2 (Luma-style listing). `/graphql` answers category questions but fails on product queries (server error),
so it is used only for the category tree: `category(id:2){children{children{children}}}`. Per department in
`DEPARTMENTS`, the leaves of its "by category" branch (`<department>/<...category>/<leaf>`) are read; "by age",
"shop by" and sale collections are not (they repeat the same products). Then each department page is swept for
anything the leaves missed, and left at the first page that brings nothing new.

A listing page is `<path>?p=N&product_list_limit=36` (robots.txt forbids only `?dir`, `?limit=all`, `?mode`, `?SID`),
the next page is in `<link rel="next">`. A tile is one colour of a style: `<li class="... product-item ..."
data-product-id=<colour id>>` with the link, the image (`data-src`), the name (image `alt`), the price
(`data-price-amount` of type `finalPrice`: the price everyone pays, VAT included; club prices are not shown here),
the style code (`data-product-sku` of the add-to-cart form; no form = sold out) and the swatch config, from which
the tile's colour name is added to the title. Promotions applied in the basket ("2 ב-...") are not reflected.
About 9,000 colour tiles; ~450 requests at 0.8 s, 12-15 minutes.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "minene"
NAME = "מיננה"
BASE = "https://www.minene.net"
BRAND = "MINENE"
DEPARTMENTS = ("ביגוד", "נעליים", "טקסטיל ועיצוב החדר", "אמבטיה", "הנקה והאכלה", "משחקים ומזרני פעילות",
               "טיול ועגלה", "לקראת לידה", "מתנה ליולדת")
MIN_PRICE = 5            # ILS; anything cheaper is a placeholder, not a price (socks and pacifier clips cost ~10)
PAGE_SIZE = 36
MAX_PAGES = 120
DELAY = 0.8
MAX_ERRORS = 3

TREE_QUERY = "{category(id:2){children{id name url_path children{id name url_path children{id name url_path product_count}}}}}"
_TILE = re.compile(r'(?=<li class="item product product-item )')
_ID = re.compile(r'data-product-id="(\d+)"')
_LINK = re.compile(r'<a\s+href="(https://www\.minene\.net/[^"#]+)(?:#[^"]*)?"\s+class="product photo')
_IMAGE = re.compile(r'data-src="(https://www\.minene\.net/media/[^"]+)"[^>]*?alt="([^"]*)"')
_PRICE = re.compile(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"')
_FORM_SKU = re.compile(r'data-role="tocart-form"\s+data-product-sku="([^"]+)"')


class Blocked(Exception):
    pass


def leaves(tree: dict) -> list[tuple[str, str]]:
    """(url path, "department > leaf") of the "by category" leaves of the departments that are taken, then the
    department pages themselves for a last sweep."""
    out: list[tuple[str, str]] = []
    sweep: list[tuple[str, str]] = []
    for dep in (((tree or {}).get("data") or {}).get("category") or {}).get("children") or []:
        name = clean_text(dep.get("name"))
        if name not in DEPARTMENTS or not dep.get("url_path"):
            continue
        for group in dep.get("children") or []:
            if "category" not in (group.get("url_path") or "").split("/")[-1]:
                continue          # "by age", "shop by", highlights: the same products again
            for leaf in group.get("children") or []:
                if leaf.get("url_path") and leaf.get("product_count"):
                    out.append((leaf["url_path"], f"{name} > {clean_text(leaf.get('name'))}"))
        sweep.append((dep["url_path"], name))
    return out + sweep


def _colour(block: str, tile_id: str) -> str:
    m = re.search(r'"jsonConfig":\s*', block)
    if not m:
        return ""
    try:
        cfg = json.JSONDecoder().raw_decode(block, m.end())[0]
    except ValueError:
        return ""
    for attr in (cfg.get("attributes") or {}).values():
        if "color" not in str(attr.get("code")):
            continue
        for option in attr.get("options") or []:
            if tile_id in [str(x) for x in option.get("products") or []]:
                return clean_text(option.get("label"))
    return ""


def parse(page: str, category: str) -> list[Product]:
    out: list[Product] = []
    for block in _TILE.split(page)[1:]:
        tid = _ID.search(block)
        link = _LINK.search(block)
        image = _IMAGE.search(block)
        price = _PRICE.search(block)
        if not tid or not link or not image or not price:
            continue
        value = float(price.group(1))
        name = clean_text(html.unescape(image.group(2)))
        if value < MIN_PRICE or not name:
            continue
        form = _FORM_SKU.search(block)
        style = form.group(1) if form else link.group(1).rstrip("/").split("/")[-1]
        colour = _colour(block, tid.group(1))
        out.append(Product(
            store=KEY, store_name=NAME, sku=tid.group(1),
            title=f"{name} {colour}".strip() if colour and colour not in name else name,
            price=value, url=link.group(1), image=html.unescape(image.group(1)), brand=BRAND, category=category,
            vertical="baby", in_stock=bool(form), specs=f"style_code: {style}" + (f"; colour: {colour}" if colour else ""),
            attrs=apparel_attrs(sku=style, brand=BRAND, attr={"צבע": [colour]} if colour else None),
        ))
    return out


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}

    async def get(url: str) -> str:
        try:
            r = await client.get(url, timeout=60)
        except httpx.TransportError:
            await asyncio.sleep(15)
            return ""
        await asyncio.sleep(DELAY)
        if r.status_code in (403, 429):
            state["errors"] += 1
            if state["errors"] >= MAX_ERRORS:
                raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
            return ""
        state["errors"] = 0
        return r.text if r.status_code == 200 else ""

    try:
        r = await client.post(f"{BASE}/graphql", json={"query": TREE_QUERY}, headers={"Accept": "application/json"}, timeout=60)
        tree = r.json() if r.status_code == 200 else {}
    except (httpx.TransportError, ValueError):
        tree = {}
    await asyncio.sleep(DELAY)
    seen: set[str] = set()
    for path, category in leaves(tree):
        url = f"{BASE}/{path}?product_list_limit={PAGE_SIZE}"
        for _ in range(MAX_PAGES):
            page = await get(url)
            products = parse(page, category) if page else []
            fresh = [p for p in products if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            nxt = re.search(r'<link rel="next" href="([^"]+)"', page or "")
            if not products or not nxt or (not fresh and "/" not in path):
                break         # last page, or a department page that only repeats its leaves
            url = html.unescape(nxt.group(1))
            if "product_list_limit" not in url:
                url += f"&product_list_limit={PAGE_SIZE}"
