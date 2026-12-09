"""Samsung Israel (samsung.com/il) — the brand's own shop; two JSON services the site's pages call themselves.

1. Product finder: every listing page (`/il/tvs/all-tvs/` ...) carries a hidden `pfCategoryTypeCode` and calls
   `searchapi.samsung.com/v6/front/b2c/product/finder/newhybris?type=<code>&siteCode=il&start=N&num=M`.
   The answer lists product families, each with every model (colour / storage / screen size): model code,
   display name, page URL, image, chips and key specs — but no price for Israel.
2. Shop (SAP Hybris): `api.shop.samsung.com/tokocommercewebservices/v2/il/products?fields=SIMPLE_INFO&productCodes=A,B,...`
   gives price in ILS and stock per model code. Models the shop does not price are skipped (shown, not sold).

The listing pages are fixed in `LISTINGS` (path, Hebrew category, type code as fallback); the code is re-read
from the page on every crawl. Neither path is disallowed by the robots.txt of its host.
About 1,100 models, ~110 requests, 3-4 minutes.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "samsung"
NAME = "סמסונג ישראל"
BASE = "https://www.samsung.com"
MIN_PRICE = 20           # ILS; anything cheaper is a placeholder, not a price (two chargers are listed at 10 ILS (an add-on price); the cheapest real accessory is about 49)
FINDER = "https://searchapi.samsung.com/v6/front/b2c/product/finder/newhybris"
SHOP = "https://api.shop.samsung.com/tokocommercewebservices/v2/il/products"
DELAY = 0.8
FAMILIES_PER_PAGE = 20
PRICES_PER_CALL = 20
MAX_PAGES = 40
MAX_ERRORS = 3           # consecutive failed answers before the crawl gives up
LISTINGS = [
    ("/il/smartphones/all-smartphones/", "סמארטפונים", "01010000"),
    ("/il/tablets/all-tablets/", "טאבלטים", "01020000"),
    ("/il/watches/all-watches/", "שעונים חכמים", "01030000"),
    ("/il/audio-sound/all-audio-sound/", "אוזניות", "01040000"),
    ("/il/rings/all-rings/", "טבעות חכמות", "01090000"),
    ("/il/mobile-accessories/all-mobile-accessories/", "אביזרים לסלולר", "01050000"),
    ("/il/tvs/all-tvs/", "טלוויזיות", "04010000"),
    ("/il/tv-accessories/all-tv-accessories/", "אביזרים לטלוויזיה", "04030000"),
    ("/il/projectors/all-projectors/", "מקרנים", "04050000"),
    ("/il/audio-devices/all-audio-devices/", "מקרני קול ורמקולים", "05010000"),
    ("/il/monitors/all-monitors/", "מסכי מחשב", "07010000"),
    ("/il/refrigerators/all-refrigerators/", "מקררים", "08030000"),
    ("/il/washers-and-dryers/all-washers-and-dryers/", "מכונות כביסה ומייבשים", "08010000"),
    ("/il/dishwashers/all-dishwashers/", "מדיחי כלים", "08090000"),
    ("/il/cooking-appliances/ovens/", "תנורים וכיריים", "08080000"),
    ("/il/microwave-ovens/all-microwave-ovens/", "מיקרוגלים", "08110000"),
    ("/il/vacuum-cleaners/all-vacuum-cleaners/", "שואבי אבק", "08070000"),
    ("/il/air-conditioners/all-air-conditioners/", "מזגנים", "08050000"),
]
_TYPE_CODE = re.compile(r'id="pfCategoryTypeCode"\s+value="(\d{8})"')
_NOTE = re.compile(r"\((?:Samsung\.com only|Online Exclusive)\)", re.IGNORECASE)


class Blocked(Exception):
    pass


def _absolute(url: str | None) -> str | None:
    if not url:
        return None
    if url.startswith("//"):
        return "https:" + url
    return BASE + url if url.startswith("/") else url


def _title(model: dict) -> str:
    name = clean_text(_NOTE.sub(" ", model.get("displayName") or ""))
    parts = [name] if re.search(r"samsung|סמסונג", name, re.IGNORECASE) else ["Samsung", name]
    for chip in model.get("fmyChipList") or []:
        label = clean_text((chip or {}).get("fmyChipLocalName"))
        if label and label.replace(" ", "").lower() not in name.replace(" ", "").lower():
            parts.append(label)
    code = clean_text(model.get("modelCode"))
    if code and code.lower() not in name.lower():
        parts.append(code)
    return " ".join(parts)


def _specs(model: dict) -> str:
    out = []
    for item in model.get("keySummary") or []:
        if not isinstance(item, dict):
            continue
        if item.get("key") and item.get("value"):
            out.append(clean_text(f"{item['key']}: {item['value']} {item.get('unit') or ''}"))
        elif item.get("title"):
            out.append(clean_text(item["title"]))
    return " | ".join(out)[:500]


def parse(data: dict, category: str) -> tuple[list[dict], int]:
    """Models of one product-finder answer (without price) and the listing's number of families."""
    result = (((data or {}).get("response") or {}).get("resultData") or {})
    total = int((result.get("common") or {}).get("totalRecord") or 0)
    out: list[dict] = []
    for family in result.get("productList") or []:
        sub = clean_text(family.get("categorySubTypeName"))
        for model in family.get("modelList") or []:
            code = clean_text(model.get("modelCode"))
            page = model.get("originPdpUrl") or model.get("pdpUrl")
            if not code or not page or not model.get("displayName"):
                continue
            out.append({
                "sku": code, "title": _title(model), "url": _absolute(page),
                "image": _absolute(model.get("thumbUrl") or model.get("largeUrl")),
                "category": f"{category} > {sub}" if sub and sub != category else category,
                "specs": _specs(model),
            })
    return out, total


def parse_prices(items: list) -> dict[str, tuple[float, bool]]:
    """Shop answer -> {model code: (price in ILS, in stock)}; unpriced models are left out."""
    out: dict[str, tuple[float, bool]] = {}
    for it in items if isinstance(items, list) else []:
        price = (it or {}).get("price") or {}
        value = price.get("value")
        if not it.get("code") or not value or float(value) < MIN_PRICE or price.get("currencyIso") != "ILS":
            continue
        stock = ((it.get("stock") or {}).get("stockLevelStatus") or "").lower()
        out[it["code"]] = (float(value), stock != "outofstock")
    return out


async def _get(client: httpx.AsyncClient, url: str, state: dict, **kwargs) -> httpx.Response | None:
    try:
        r = await client.get(url, **kwargs)
    except httpx.TransportError:
        r = None
    await asyncio.sleep(DELAY)
    if r is None or r.status_code in (403, 429) or r.status_code >= 500:
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated failed answers, stopping")
        return None
    state["errors"] = 0
    return r if r.status_code == 200 else None


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    seen: set[str] = set()
    done_codes: set[str] = set()
    for path, category, fallback in LISTINGS:
        page = await _get(client, BASE + path, state)
        found = _TYPE_CODE.search(page.text) if page is not None else None
        code = found.group(1) if found else fallback
        if code in done_codes:
            continue
        done_codes.add(code)
        models: list[dict] = []
        start = 1
        for _ in range(MAX_PAGES):
            r = await _get(client, FINDER, state, timeout=60, params={
                "type": code, "siteCode": "il", "start": start, "num": FAMILIES_PER_PAGE, "sort": "recommended",
                "onlyFilterInfoYN": "N", "keySummaryYN": "Y", "shopSiteCode": "il"})
            if r is None:
                break
            found_models, total = parse(r.json(), category)
            models += [m for m in found_models if m["sku"] not in seen]
            start += FAMILIES_PER_PAGE
            if start > total:
                break
        fresh = list({m["sku"]: m for m in models}.values())
        for i in range(0, len(fresh), PRICES_PER_CALL):
            batch = fresh[i:i + PRICES_PER_CALL]
            r = await _get(client, SHOP, state, headers={"Accept": "application/json"},
                           params={"fields": "SIMPLE_INFO", "productCodes": ",".join(m["sku"] for m in batch)})
            if r is None:
                continue
            prices = parse_prices(r.json())
            for m in batch:
                if m["sku"] in prices and m["sku"] not in seen:
                    seen.add(m["sku"])
                    price, in_stock = prices[m["sku"]]
                    yield Product(store=KEY, store_name=NAME, sku=m["sku"], title=m["title"], price=price,
                                  url=m["url"], image=m["image"], brand="Samsung", category=m["category"],
                                  vertical="electronics", in_stock=in_stock, specs=m["specs"])
