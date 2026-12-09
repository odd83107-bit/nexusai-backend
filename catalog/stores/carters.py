"""Carter's / OshKosh Israel (cartersoshkosh.co.il) — baby and children's clothing; Magento 2 with the Hyva theme.

How the store works
- No agent API (`/.well-known/ucp`), no WooCommerce Store API. robots.txt has no rules, only the sitemap address.
- The home page menu links every category (`/<department>` and `/<department>/<category>`, Hebrew addresses).
- Category pages are server-rendered. `?p=N` pages through a category; the crawl stops a category when a
  page brings no product it has not already seen there.
- Each product is a `<form class="... product-item product_addtocart_form ...">` holding: the hidden input
  `product` (the store's product id), the product link, the picture, the name (`product-item-link`), the prices
  (`data-price-amount` with `data-price-type="finalPrice"` / `"oldPrice"`) and, for products with sizes, a script
  `initConfigurableOptions('<id>', {...})` — Magento's swatch config: the `size` attribute with its options and,
  per option, the simple products that can be bought.
- The Skip Hop department (toys, bags, gear) and gift cards are skipped — not clothing.
- A product page is one design (the colour is part of the name); the store has no separate colour attribute.

Where each field comes from
- sku: the hidden `product` input; title: `product-item-link`; url: the tile's link; image: the tile's `<img src>`.
- price: `data-price-amount` of `finalPrice`; specs `list_price`: `oldPrice` when higher.
- brand: empty — the site sells Carter's and OshKosh and the listing does not say which one a product is.
- category: the breadcrumbs of the category page the product was first met on.
- specs `style_code`: the item code that opens the product address (`62002465-13-...` -> 62002465-13);
  `sizes_all`: labels of the size options; `sizes_in_stock`: the options that list at least one simple product
  (when no option lists any, the store is not publishing stock and every size is reported);
  `gender`: from the first breadcrumb (בנות -> ילדות, בנים -> ילדים, בייבי / תינוקות -> תינוקות).
  There is no `colour` key: the colour is only a word in the title.
- attrs (what the search reads): `handle` (the page's name in its address), `list` price, sizes as variants with
  stock per size (option `מידה`), gender as attribute `מגדר`. No sku (the code is the importer's), no brand.
- in_stock: True (the store hides products that cannot be bought), False only when sizes exist and none is offered.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "carters"
NAME = "קרטר'ס"
BASE = "https://www.cartersoshkosh.co.il"
DELAY = 0.6
MAX_PAGES = 40
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
SKIP = re.compile(r"^(?:checkout|customer|privacy|store-locator|media|static|catalogsearch|wishlist|sales|contact|terms)")
NOT_FASHION = ("סקיפ הופ", "גיפט קארד")      # first breadcrumb of departments that are toys / gear / vouchers
_URL_SAFE = "/:%?&=#+,;@!$'()*~"
_TILE = re.compile(r"(?=<form[^>]*product_addtocart_form)")


class Blocked(Exception):
    pass


def _spec(value) -> str:
    return clean_text(str(value)).replace(";", ",") if value not in (None, "") else ""


def breadcrumbs(page: str) -> list[str]:
    nav = re.search(r"<nav[^>]*breadcrumb.*?</nav>", page, re.DOTALL)
    if not nav:
        return []
    text = html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", nav.group(0))))
    return [n for n in (clean_text(x) for x in text.split(">")) if n][1:]


def _gender(name: str) -> str:
    if "בייבי" in name or "תינוק" in name:
        return "תינוקות"
    if "ילדות" in name or "בנות" in name:
        return "ילדות"
    if "ילדים" in name or "בנים" in name:
        return "ילדים"
    return ""


def parse(page: str) -> list[Product]:
    """Products of one category page."""
    crumbs = breadcrumbs(page)
    if crumbs and crumbs[0] in NOT_FASHION:
        return []
    gender = _gender(crumbs[0]) if crumbs else ""
    out: list[Product] = []
    for tile in _TILE.split(page)[1:]:
        pid = re.search(r'<input type="hidden" name="product" value="(\d+)"', tile)
        link = re.search(r'<a href="([^"]+)"[^>]*product-item-photo', tile)
        name = re.search(r'class="product-item-link[^"]*"[^>]*>\s*([^<]+)', tile)
        final = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', tile)
        if not pid or not link or not name or not final:
            continue
        price = float(final.group(1))
        title = clean_text(name.group(1))
        url = html.unescape(link.group(1))
        if price <= 0 or not title or not url.startswith("http"):
            continue
        old = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="oldPrice"', tile)
        before = float(old.group(1)) if old else 0.0
        picture = re.search(r'<img[^>]*product-image-photo[^>]* src="([^"]+)"', tile)
        image = html.unescape(picture.group(1)) if picture else ""
        code = re.match(r"(\d{5,}(?:-\d+)?)-", unquote(url).rsplit("/", 1)[-1])
        sizes_all: list[str] = []
        sizes_in: list[str] = []
        m = re.search(r"initConfigurableOptions\(\s*'\d+',\s*", tile)
        if m:
            try:
                cfg = json.JSONDecoder().raw_decode(tile, m.end())[0]
            except ValueError:
                cfg = {}
            attributes = cfg.get("attributes") or {}
            attributes = attributes.values() if isinstance(attributes, dict) else attributes
            for a in attributes:
                if not isinstance(a, dict) or "size" not in str(a.get("code")):
                    continue
                for o in a.get("options") or []:
                    label = _spec(o.get("label"))
                    if not label:
                        continue
                    sizes_all.append(label)
                    if o.get("products"):
                        sizes_in.append(label)
        specs = [
            ("style_code", code.group(1) if code else ""), ("sizes_in_stock", ",".join(sizes_in)),
            ("sizes_all", ",".join(sizes_all)), ("gender", gender),
            ("list_price", "%g" % before if before > price else ""),
        ]
        out.append(Product(
            store=KEY, store_name=NAME, sku=pid.group(1), title=title, price=price,
            url=quote(unquote(url), safe=_URL_SAFE),
            image=quote(unquote(image), safe=_URL_SAFE) if image.startswith("http") else None,
            brand="", category=" > ".join(crumbs), vertical="fashion",
            in_stock=bool(sizes_in) or not sizes_all,
            specs="; ".join(f"{k}: {v}" for k, v in specs if v),
            attrs=apparel_attrs(
                handle=unquote(url).rsplit("/", 1)[-1][:120], list=before if before > price else None,
                on=["מידה"] if sizes_all else None,
                v=[[[size], 1 if size in sizes_in else 0, price] for size in sizes_all][:80],
                attr={"מגדר": [gender]} if gender else None,
            ),
        ))
    return out


def menu_paths(home: str) -> list[str]:
    """Category paths linked from the home page (one or two segments), sub-categories first."""
    found: dict[str, None] = {}
    for href in re.findall(r'href="(?:' + re.escape(BASE) + r')?/([^"#?]+)"', home):
        path = unquote(html.unescape(href)).strip("/")
        if not path or path.count("/") > 1 or re.search(r"\.\w{2,5}$", path) or SKIP.search(path):
            continue
        if re.match(r"\d{5,}", path):
            continue          # a product link
        found[path] = None
    return [p for p in found if p.count("/") == 1] + [p for p in found if p.count("/") == 0]


async def _get(client: httpx.AsyncClient, url: str, state: dict) -> str:
    """Body of a page, "" when it is missing; raises Blocked after repeated 403/429."""
    try:
        r = await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        try:
            r = await client.get(url, timeout=60)
        except httpx.TransportError:
            state["errors"] += 1          # the page is skipped; three failures in a row end the crawl
            if state["errors"] >= MAX_ERRORS:
                raise
            return ""
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return ""
    state["errors"] = 0
    return r.text if r.status_code == 200 else ""


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    seen: set[str] = set()
    for path in menu_paths(await _get(client, BASE + "/", state)):
        here: set[str] = set()
        for number in range(1, MAX_PAGES + 1):
            url = f"{BASE}/{quote(path)}" + (f"?p={number}" if number > 1 else "")
            page = await _get(client, url, state)
            products = parse(page) if page else []
            new_here = [p for p in products if p.sku not in here]
            if not new_here:
                break
            here.update(p.sku for p in new_here)
            fresh = [p for p in new_here if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            if number == 1 and not fresh:
                break             # a category that repeats products already read
