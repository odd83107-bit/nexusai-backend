"""Nike Israel (nike.com/il) — brand site; Next.js, prices in ILS, English only.

How the store works
- No agent API, no WooCommerce. robots.txt allows the listing pages (`/il/w...`); it disallows only `*/w?q=`
  search, listings with five or more filters, `*/checkout/` and member pages — none of which are used.
- `https://www.nike.com/il/w` is the listing of everything sold in Israel. The page embeds `__NEXT_DATA__`;
  `props.pageProps.initialState.Wall` holds the first 24 product cards (`productGroupings`) and
  `pageData.next` — the address of the JSON the page itself asks for when the shopper scrolls:
  `https://api.nike.com/discover/product_wall/v1/marketplace/IL/language/en-GB/consumerChannelId/<id>?path=/il/w
  &queryType=PRODUCTS&anchor=<n>&count=24`. Each answer has `productGroupings` and `pages.next`; the crawl
  follows `next` until it is empty (about 190 requests of ~60 KB, 3-4 minutes, ~4,600 products).
- A card (`productGroupings[].products[]`) is one colourway of a style and has its own page and style code.

Where each field comes from (all from the card)
- sku: `productCode` (Nike's style-colour code, e.g. JA5911-320) — also specs `style_code`.
- title: `copy.title` + `copy.subTitle` ("Air Jordan 4 Retro 'Light Army' Men's Shoes").
- price: `prices.currentPrice` (currency must be ILS); specs `list_price`: `prices.initialPrice` when higher.
- url: `pdpUrl.url`; image: `colorwayImages.portraitURL` or `squarishURL`.
- brand: "Nike" (also for Jordan lines — the site is Nike's own and states no separate brand field).
- category: `productType` > `copy.subTitle` (e.g. "Footwear > Men's Shoes", "Apparel > Older Kids' Hoodie").
- specs `colour`: `displayColors.colorDescription`; `gender`: read from the words of `subTitle`
  (Men's -> גברים, Women's -> נשים, Kids' -> ילדים, Baby / Toddler -> תינוקות); `product_type`: `productType`.
- attrs (what the search reads): `sku` = `productCode`, `handle` = the page's name in its address, brand, `list`
  price, attributes `צבע` (colour description) and `מגדר` (gender).
- Sizes are NOT in the listing (only on each product page), so `sizes_all` / `sizes_in_stock` are absent and
  `in_stock` is True for every card the listing shows.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import AsyncIterator

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "nike"
NAME = "נייקי"
BRAND = "Nike"
BASE = "https://www.nike.com"
API = "https://api.nike.com"
START = BASE + "/il/w"
DELAY = 0.6
MAX_PAGES = 600          # 24 cards per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
API_HEADERS = {"nike-api-caller-id": "nike:dotcom:browse:wall.client:2.0", "Referer": BASE + "/"}
_GENDERS = (
    (r"\b(?:baby|babies|toddlers?|infants?)\b", "תינוקות"), (r"\bwomen'?s?\b", "נשים"), (r"\bmen'?s?\b", "גברים"),
    (r"\b(?:kids?'?|girls?'?|boys?'?)\b", "ילדים"), (r"\bunisex\b", "יוניסקס"),
)


class Blocked(Exception):
    pass


def _spec(value) -> str:
    return clean_text(str(value)).replace(";", ",") if value not in (None, "") else ""


def _gender(text: str) -> str:
    low = text.lower().replace("’", "'")
    for pattern, name in _GENDERS:
        if re.search(pattern, low):
            return name
    return ""


def wall(page: str) -> dict:
    """The `Wall` state embedded in a listing page ({} when absent)."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.DOTALL)
    if not m:
        return {}
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return {}
    return (((data.get("props") or {}).get("pageProps") or {}).get("initialState") or {}).get("Wall") or {}


def parse(payload: dict) -> tuple[list[Product], str]:
    """Products of one listing answer (the embedded `Wall` or an API answer) and the address of the next one."""
    pages = payload.get("pageData") or payload.get("pages") or {}
    out: list[Product] = []
    for group in payload.get("productGroupings") or []:
        for card in (group or {}).get("products") or []:
            if not isinstance(card, dict):
                continue
            code = str(card.get("productCode") or "")
            copy = card.get("copy") or {}
            name, line = clean_text(copy.get("title")), clean_text(copy.get("subTitle"))
            prices = card.get("prices") or {}
            url = str((card.get("pdpUrl") or {}).get("url") or "")
            try:
                price = float(prices.get("currentPrice") or 0)
                initial = float(prices.get("initialPrice") or 0)
            except (TypeError, ValueError):
                continue
            if not code or not name or price <= 0 or prices.get("currency") != "ILS" or not url.startswith("http"):
                continue
            images = card.get("colorwayImages") or {}
            image = str(images.get("portraitURL") or images.get("squarishURL") or "")
            specs = [
                ("brand", BRAND), ("style_code", code),
                ("colour", _spec((card.get("displayColors") or {}).get("colorDescription"))),
                ("gender", _gender(line)), ("list_price", "%g" % initial if initial > price else ""),
                ("product_type", _spec(card.get("productType")).lower()),
            ]
            out.append(Product(
                store=KEY, store_name=NAME, sku=code, title=clean_text(f"{name} {line}"), price=price, url=url,
                image=image if image.startswith("http") else None, brand=BRAND,
                category=" > ".join(x for x in (_spec(card.get("productType")).capitalize(), line) if x),
                vertical="sports", in_stock=True, specs="; ".join(f"{k}: {v}" for k, v in specs if v),
                attrs=apparel_attrs(
                    sku=code, handle=url.rstrip("/").split("/")[-2][:120] if url.count("/") > 5 else "", brand=BRAND,
                    list=initial if initial > price else None,
                    attr={k: [v] for k, v in (("צבע", specs[2][1]), ("מגדר", specs[3][1])) if v},
                ),
            ))
    return out, str(pages.get("next") or "")


async def _get(client: httpx.AsyncClient, url: str, state: dict, **kwargs):
    try:
        r = await client.get(url, timeout=60, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        r = await client.get(url, timeout=60, **kwargs)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return None
    state["errors"] = 0
    return r if r.status_code == 200 else None


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    first = await _get(client, START, state)
    if first is None:
        return
    products, following = parse(wall(first.text))
    seen: set[str] = set()
    for _ in range(MAX_PAGES):
        for p in products:
            if p.sku not in seen:
                seen.add(p.sku)
                yield p
        if not following.startswith("/discover/product_wall/"):
            break
        answer = await _get(client, API + following, state, headers=API_HEADERS)
        if answer is None:
            break
        try:
            products, following = parse(answer.json())
        except ValueError:
            break
