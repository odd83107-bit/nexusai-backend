"""H.Y. Group (hye.co.il) — the importer of LG and Hisense sells direct; Magento 2, read through its GraphQL endpoint.

robots.txt disallows `/catalog/` and every URL with a query string (`/*?`), so category pages cannot be paged.
`POST /graphql` (no query string) is what the storefront itself calls. The top-level categories are listed with
`categories(filters:{parent_id:{eq:"2"}})` and each one is paged with `products(filter:{category_id:...})`:
sku (the barcode), name, final price in ILS, stock, image, categories. `custom_attributesV2` answers with a
server error on this site and there is no brand field, so the brand is read from the title (`BRANDS`, or the name after "מבית").
A product page is `https://www.hye.co.il/<url_key>.html`. About 1,100 products, ~30 requests.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "hye"
NAME = "קבוצת ח.י"
BASE = "https://www.hye.co.il"
MIN_PRICE = 10           # ILS; anything cheaper is a placeholder, not a price (the store lists a 24-inch monitor at 2 ILS; nothing real here costs under 10)
ROOT_CATEGORY = 2
PAGE_SIZE = 48
MAX_PAGES = 60
DELAY = 0.8
MAX_ERRORS = 3           # consecutive failed answers before the crawl gives up
SPECS_LENGTH = 500
# Latin name -> spellings found in titles. Order matters only for display.
BRANDS = {
    "LG": ("LG", "אל ג'י"), "Hisense": ("HISENSE", "הייסנס"), "Lenco": ("LENCO", "לנקו"), "Crystal": ("CRYSTAL", "קריסטל"),
    "Garmin": ("GARMIN", "גרמין"), "Normande": ("NORMANDE", "נורמנדה"), "Gorenje": ("GORENJE", "גורניה"),
    "Asko": ("ASKO",), "Dreame": ("DREAME", "דרימי"), "Hoover": ("HOOVER", "הובר"), "Candy": ("CANDY", "קנדי"),
    "Haier": ("HAIER", "האייר"), "Aiper": ("AIPER",), "Roborock": ("ROBOROCK", "רובורוק"), "Sauter": ("SAUTER", "סאוטר"),
    "SanDisk": ("SANDISK",), "Amazfit": ("AMAZFIT",), "MOVA": ("MOVA",), "Nokia": ("NOKIA", "נוקיה"),
    "Galvamet": ("GALVAMET",), "Kaspersky": ("KASPERSKY",), "Philips": ("PHILIPS", "פיליפס"),
    "Samsung": ("SAMSUNG", "סמסונג"), "Apple": ("APPLE", "אפל"), "Xiaomi": ("XIAOMI", "שיאומי"),
}
_BRAND_RE = re.compile(r"(?<![A-Za-zא-ת])(%s)(?![A-Za-zא-ת])" % "|".join(
    re.escape(s) for names in BRANDS.values() for s in names), re.IGNORECASE)
_BRAND_OF = {s.lower(): latin for latin, names in BRANDS.items() for s in names}

CATEGORIES_QUERY = '{categories(filters:{parent_id:{eq:"%d"}}){items{id name url_path product_count}}}'
QUERY = """{products(filter:{category_id:{eq:"%d"}},pageSize:%d,currentPage:%d,sort:{position:ASC}){
total_count page_info{total_pages}
items{sku name url_key url_suffix stock_status short_description{html} small_image{url}
categories{name url_path level}
price_range{minimum_price{final_price{value currency}}}}}}"""


class Blocked(Exception):
    pass


_HOUSE_RE = re.compile(r"מבית\s+([A-Za-z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*)?)")


def brand_of(title: str) -> str:
    """A known brand named in the title, else the Latin name after "מבית" ("... מבית Seagate דגם ...")."""
    m = _BRAND_RE.search(title)
    if m:
        return _BRAND_OF[m.group(1).lower()]
    m = _HOUSE_RE.search(title)
    return m.group(1) if m else ""

def _category(categories: list, root: str) -> str:
    """The deepest category path of the product inside its department, as names joined by ' > '."""
    inside = [c for c in categories or [] if isinstance(c, dict) and (c.get("url_path") or "").startswith(root)]
    if not inside:
        return ""
    deepest = max(inside, key=lambda c: c.get("level") or 0)
    path = deepest.get("url_path") or ""
    chain = sorted((c for c in inside if path.startswith(c.get("url_path") or "~")), key=lambda c: c.get("level") or 0)
    return " > ".join(clean_text(c.get("name")) for c in chain)


def parse(data: dict, root: str) -> tuple[list[Product], int]:
    """Products of one GraphQL answer and the category's number of pages."""
    block = ((data or {}).get("data") or {}).get("products") or {}
    pages = int((block.get("page_info") or {}).get("total_pages") or 0)
    out: list[Product] = []
    for it in block.get("items") or []:
        if not isinstance(it, dict):
            continue
        sku = str(it.get("sku") or "")
        title = clean_text(it.get("name"))
        final = (((it.get("price_range") or {}).get("minimum_price") or {}).get("final_price") or {})
        price = final.get("value")
        if not sku or not title or not it.get("url_key") or not price or float(price) < MIN_PRICE or final.get("currency") not in (None, "ILS"):
            continue
        image = (it.get("small_image") or {}).get("url") or ""
        text = re.sub(r"<[^>]+>", " | ", (it.get("short_description") or {}).get("html") or "")
        specs = re.sub(r"(?:\s*\|\s*)+", " | ", clean_text(text)).strip(" |")
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=float(price),
            url=f"{BASE}/{it['url_key']}{it.get('url_suffix') or ''}",
            image=image.split("?")[0] if image.startswith("http") and "placeholder" not in image else None,
            brand=brand_of(title), category=_category(it.get("categories"), root), vertical="electronics",
            in_stock=it.get("stock_status") != "OUT_OF_STOCK", specs=specs[:SPECS_LENGTH],
        ))
    return out, pages


async def _post(client: httpx.AsyncClient, query: str) -> httpx.Response | None:
    try:
        r = await client.post(f"{BASE}/graphql", json={"query": query}, headers={"Accept": "application/json"}, timeout=60)
    except httpx.TransportError:
        r = None
    await asyncio.sleep(DELAY)
    return r


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    r = await _post(client, CATEGORIES_QUERY % ROOT_CATEGORY)
    if r is None or r.status_code != 200:
        return
    tops = (((r.json().get("data") or {}).get("categories") or {}).get("items") or [])
    # Real departments first, so a product's category is its department and not "outlet" or a sale page.
    tops.sort(key=lambda c: ("outlet" in (c.get("url_path") or ""), -(c.get("product_count") or 0)))
    seen: set[str] = set()
    errors = 0
    for top in tops:
        if not top.get("product_count"):
            continue
        number, pages = 1, 1
        while number <= min(pages, MAX_PAGES):
            r = await _post(client, QUERY % (top["id"], PAGE_SIZE, number))
            if r is None or r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated failed answers, stopping")
                await asyncio.sleep(10)
                continue          # same page again
            errors = 0
            products, pages = parse(r.json(), top.get("url_path") or "")
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            number += 1
