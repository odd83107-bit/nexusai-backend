"""Ricochet (rikushet.co.il) — outdoor, travel and soldiers' gear, clothing and footwear of many brands; Magento 2 with
the "Idus" theme, behind Cloudflare. Vertical: sports.

How the store works
- No agent API (`/.well-known/ucp`) and no WooCommerce Store API. Magento's `/graphql` is NOT used: the sites of
  this theme that were asked (Castro, Golf) refuse it with 403. robots.txt: no rules, only the sitemap address.
- Categories: the links of the home page menu (`/<department>` and `/<department>/<category>`). Only when the menu gives
  fewer than five links are the category entries of `/sitemap.xml` used instead (entries without pictures).
- Category pages are server-rendered, 24 products per page, next page in `<link rel="next">` (`?p=N`), the
  category's product count in `product_total_items` ("606 מוצרים").
- Each product tile (`<li id="product_category_<id>">`) carries: `data-product-sku`, `product_outofstock`,
  a `product_data='{sku, name, image, url}'` attribute and Magento's swatch `"jsonConfig"`: attributes (colour,
  size) with, per option, the simple products `stock` / `outofstock`, `index` (simple product -> its colour and
  size), `optionPrices`, `prices` and `images`.
- A tile is one colour of a style: the config lists the sibling colours too and marks the tile's own as `default`.
- Crawl order: two-level categories (`/women/pants`) first, then the departments (`/women`); a department is paged
  only when it states more products than its sub-categories gave. A sub-category whose first page holds nothing
  new is not paged (collections that repeat the catalogue).

Where each field comes from
- sku: `data-product-sku`; title: `product_data.name`; url: `product_data.url`;
  image: `jsonConfig.images` of the tile's colour, else `product_data.image`.
- price: lowest `optionPrices[..].finalPrice` of the tile's colour, else `jsonConfig.prices.finalPrice`, else the
  tile's `data-price-amount`; specs `list_price`: `oldPrice` when higher.
- brand: the tile's brand line (`product-category-brand`, e.g. בלנדסטון); empty when the tile has none.
- category: the breadcrumbs of the category page the product was first met on.
- specs `style_code`: the store's own item code (= sku; one code per style and colour — the store shows no
  manufacturer code in its listing); `colour`: label of the tile's colour option; `sizes_all` / `sizes_in_stock`:
  size options of that colour, in stock when their simple product is under `stock`; `gender`: the first breadcrumb
  or first address segment when it names one (נשים / גברים / ילדות / ילדים / תינוקות).
- in_stock: at least one size in stock (no sizes: `product_outofstock="false"`).
- attrs (what the search reads): colour + size as variants with stock per size and the price, `list` price, the
  gender as attribute `מגדר`, the brand; `sku` only where the store is the maker of what it sells (`OWN_CODES`).
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import AsyncIterator, Optional
from urllib.parse import quote, unquote

import httpx

from ..models import Product, apparel_attrs, clean_text

KEY = "rikushet"
NAME = "ריקושט"
BRAND = ""          # used when the tile itself names no brand; "" = the store sells several brands
BASE = "https://www.rikushet.co.il"
VERTICAL = "sports"
OWN_CODES = False       # True: the store is the maker, its item code is the style code
DELAY = 0.6
MAX_PAGES = 150          # 24 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
SKIP = re.compile(r"^(?:catalog|customer|checkout|mylist|pub|static|home$|magazine|terms|about-us|customer-service|accessibility|policy|privacy|deliveries|answer_for)")       # sitemap paths that are not fashion categories
GENDERS = {
    "נשים": "נשים", "גברים": "גברים", "ילדות": "ילדות", "בנות": "ילדות", "ילדים": "ילדים", "בנים": "ילדים",
    "תינוקות": "תינוקות", "בייבי": "תינוקות", "נוער": "נוער",
    "women": "נשים", "woman": "נשים", "men": "גברים", "man": "גברים", "girls": "ילדות", "boys": "ילדים",
    "kids": "ילדים", "baby": "תינוקות", "babies": "תינוקות", "teens": "נוער",
}
_URL_SAFE = "/:%?&=#+,;@!$'()*~"
_TILE = re.compile(r'(?=<li [^>]*id="product_category_\d+")')


class Blocked(Exception):
    pass


def _spec(value) -> str:
    return clean_text(str(value)).replace(";", ",") if value not in (None, "") else ""


def _amount(node) -> float:
    try:
        return float((node or {}).get("amount") or 0)
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _attr(tag: str, name: str) -> str:
    m = re.search(r'\b' + name + r'="([^"]*)"', tag)
    return html.unescape(m.group(1)) if m else ""


def breadcrumbs(page: str) -> list[str]:
    start = page.find('class="breadcrumbs"')
    if start < 0:
        return []
    block = page[start:page.find("</ul>", start)]
    names = [clean_text(x) for x in re.findall(r'itemprop="name"[^>]*>([^<]+)<', block)]
    return [n for n in names[1:] if n]


def next_page(page: str) -> str:
    m = re.search(r'<link\s+rel="next"\s+href="([^"]+)"', page)
    return html.unescape(m.group(1)) if m else ""


def total_items(page: str) -> int:
    """The category's product count as the page states it ("606 מוצרים"), 0 when absent."""
    m = re.search(r'class="product_total_items[^"]*">\s*([\d,]+)', page)
    return int(m.group(1).replace(",", "")) if m else 0


def _variants(cfg: dict) -> list[dict]:
    """One entry per colour the tile stands for: `id`, `colour`, `sizes_all`, `sizes_in`, `price`, `list_price`, `image`.

    The swatch config lists every colour of the style, but each colour has a tile of its own and the config
    marks the tile's colour as `default`; only that one is read. Without a default every colour is returned.
    """
    attributes = cfg.get("attributes") or {}
    attributes = [a for a in (attributes.values() if isinstance(attributes, dict) else attributes) if isinstance(a, dict)]
    colour_attr = next((a for a in attributes if "color" in str(a.get("code"))), None)
    size_attr = next((a for a in attributes if a is not colour_attr), None)
    index = cfg.get("index") if isinstance(cfg.get("index"), dict) else {}
    option_prices = cfg.get("optionPrices") if isinstance(cfg.get("optionPrices"), dict) else {}
    images = cfg.get("images") if isinstance(cfg.get("images"), dict) else {}
    stock: set[str] = set()
    for a in attributes:
        for o in a.get("options") or []:
            products = o.get("products")
            if isinstance(products, dict):
                stock.update(str(x) for x in (products.get("stock") or []))

    def simples(option: dict) -> set[str]:
        products = option.get("products") or {}
        groups = products.values() if isinstance(products, dict) else [products]
        return {str(x) for group in groups if isinstance(group, list) for x in group}

    colours: list = [None]
    if colour_attr:
        colours = [o for o in colour_attr.get("options") or [] if isinstance(o, dict)]
        own = [o for o in colours if str(o.get("id")) == str(colour_attr.get("default") or "")]
        colours = own or colours or [None]
    out = []
    for c in colours:
        mine: Optional[set[str]] = None
        if c is not None:
            cid = str(c.get("id"))
            aid = str(colour_attr.get("id"))
            mine = {str(s) for s, attrs in index.items() if str((attrs or {}).get(aid)) == cid} or simples(c)
        sizes_all, sizes_in = [], []
        for o in (size_attr.get("options") or []) if size_attr else []:
            ids = simples(o) if mine is None else simples(o) & mine
            label = _spec(o.get("label"))
            if not ids or not label:
                continue
            sizes_all.append(label)
            if ids & stock:
                sizes_in.append(label)
        ids = mine if mine is not None else set(option_prices)
        finals = [_amount((option_prices.get(i) or {}).get("finalPrice")) for i in ids if i in option_prices]
        olds = [_amount((option_prices.get(i) or {}).get("oldPrice")) for i in ids if i in option_prices]
        finals = [x for x in finals if x > 0]
        image = ""
        for i in sorted(ids):
            pics = images.get(i)
            if isinstance(pics, list) and pics:
                image = pics[0] if isinstance(pics[0], str) else str((pics[0] or {}).get("img") or "")
                break
        out.append({
            "id": str(c.get("id")) if c is not None else "", "colour": _spec(c.get("label")) if c is not None else "",
            "sizes_all": sizes_all, "sizes_in": sizes_in,
            "price": min(finals) if finals else _amount((cfg.get("prices") or {}).get("finalPrice")),
            "list_price": max(olds) if olds else _amount((cfg.get("prices") or {}).get("oldPrice")),
            "image": image, "any_stock": bool(ids & stock) if ids else False,
        })
    return out




def _attrs(code: str, brand: str, v: dict, price: float, list_price: float, gender: str) -> str:
    """The raw facts for `Product.attrs`: colour and sizes as variants with stock, list price, gender."""
    names = [n for n, has in (("צבע", v["colour"]), ("מידה", v["sizes_all"])) if has]
    rows = []
    for size in v["sizes_all"] or [""]:
        labels = [x for x in (v["colour"], size) if x]
        if labels:
            rows.append([labels, 1 if (size in v["sizes_in"] if size else v["any_stock"]) else 0, price])
    return apparel_attrs(
        sku=code, brand=brand, list=list_price if list_price > price else None, on=names, v=rows[:80],
        attr={"מגדר": [gender]} if gender else None,
    )


def parse(page: str) -> list[Product]:
    """Products of one category page."""
    crumbs = breadcrumbs(page)
    out: list[Product] = []
    for tile in _TILE.split(page)[1:]:
        form = re.search(r'<form [^>]*data-product-sku="[^"]*"[^>]*>', tile)
        data = re.search(r"product_data='([^']*)'", tile)
        if not form or not data:
            continue
        try:
            info = json.loads(html.unescape(data.group(1)))
        except ValueError:
            continue
        sku = _attr(form.group(0), "data-product-sku") or str(info.get("sku") or "")
        title = clean_text(info.get("name"))
        url = str(info.get("url") or "")
        if not sku or not title or not url.startswith("http"):
            continue
        first = unquote(url[len(BASE):].strip("/").split("/")[0]).lower()
        gender = GENDERS.get(crumbs[0] if crumbs else "", "") or GENDERS.get(first, "")
        named = re.search(r'class="product-category-brand[^"]*"[^>]*>\s*([^<]+?)\s*<', tile)
        brand = clean_text(named.group(1)) if named else BRAND
        variants = []
        m = re.search(r'"jsonConfig":\s*', tile)
        if m:
            try:
                variants = _variants(json.JSONDecoder().raw_decode(tile, m.end())[0])
            except ValueError:
                variants = []
        tile_price = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', tile)
        tile_old = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="oldPrice"', tile)
        sold_out = _attr(form.group(0), "product_outofstock") == "true"
        if not variants:
            variants = [{"id": "", "colour": "", "sizes_all": [], "sizes_in": [], "price": 0.0,
                         "list_price": 0.0, "image": "", "any_stock": not sold_out}]
        for v in variants:
            price = v["price"] or (float(tile_price.group(1)) if tile_price else 0.0)
            if price <= 0:
                continue
            list_price = v["list_price"] or (float(tile_old.group(1)) if tile_old else 0.0)
            brand_name, list_price_value = brand, list_price
            image = v["image"] or str(info.get("image") or "")
            specs = [
                ("brand", brand), ("style_code", _spec(sku)), ("colour", v["colour"]),
                ("sizes_in_stock", ",".join(v["sizes_in"])), ("sizes_all", ",".join(v["sizes_all"])),
                ("gender", gender), ("list_price", "%g" % list_price if list_price > price else ""),
            ]
            out.append(Product(
                store=KEY, store_name=NAME, sku=sku if len(variants) == 1 else f"{sku}-{v['id']}", title=title,
                price=price, url=quote(unquote(url), safe=_URL_SAFE),
                image=quote(unquote(image), safe=_URL_SAFE) if image.startswith("http") else None,
                brand=brand, category=" > ".join(crumbs), vertical=VERTICAL,
                in_stock=(bool(v["sizes_in"]) if v["sizes_all"] else v["any_stock"]) and not sold_out,
                specs="; ".join(f"{k}: {x}" for k, x in specs if x),
                attrs=_attrs(sku if OWN_CODES else "", brand_name, v, price, list_price_value, gender),
            ))
    return out


def _why(state: dict, what: str, answer: dict = None) -> str:
    """Says why a crawl found nothing: what the shop last sent (HTTP status, size, first bytes), for the sync summary."""
    a = answer or state.get("last") or {"status": None, "size": 0, "head": ""}
    return f"{KEY}: {what}; HTTP {a['status']}, {a['size']} bytes, starts {a['head']!r}"


async def _get(client: httpx.AsyncClient, url: str, state: dict) -> str:
    """Body of a page, "" when it is missing; raises Blocked after repeated 403/429. What the shop sent is kept in
    `state["last"]` (HTTP status, size, first ~160 characters) so that an empty crawl can say why."""
    try:
        r = await client.get(url, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        try:
            r = await client.get(url, timeout=60)
        except httpx.TransportError as exc:
            state["last"] = {"status": None, "size": 0, "head": f"{type(exc).__name__}: {exc}"[:160]}
            state["errors"] += 1          # the page is skipped; three failures in a row end the crawl
            if state["errors"] >= MAX_ERRORS:
                raise
            return ""
    await asyncio.sleep(DELAY)
    state["last"] = {"status": r.status_code, "size": len(r.text), "head": " ".join(r.text[:300].split())[:160]}
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(_why(state, f"repeated HTTP {r.status_code}, stopping"))
        return ""
    state["errors"] = 0
    return r.text if r.status_code == 200 else ""


def category_paths(xml: str) -> list[str]:
    """Paths of the sitemap entries that are not products (a product entry carries its pictures)."""
    paths = []
    for block in re.findall(r"<url>(.*?)</url>", xml, re.DOTALL):
        loc = re.search(r"<loc>([^<]+)</loc>", block)
        if not loc or "<image:" in block:
            continue
        address = unquote(html.unescape(loc.group(1)))
        path = address[len(BASE):].strip("/")
        if address.startswith(BASE + "/") and path and "?" not in path and not SKIP.search(path):
            paths.append(path)
    return paths


def menu_paths(home: str) -> list[str]:
    """Category paths linked from the home page menu (one or two segments, no files)."""
    paths = []
    for href in re.findall(r'href="' + re.escape(BASE) + r'/([^"#?]+)"', home):
        path = unquote(html.unescape(href)).strip("/")
        if not path or path.count("/") > 1 or re.search(r"\.\w{2,5}$", path) or SKIP.search(path):
            continue
        if re.match(r"(?:mylist|privacy|home)(?:/|$)", path) or re.search(r"\d{4}|\d{2}[_-]\d{2}", path.split("/")[-1]):
            continue          # account / info pages, and product links (their last segment is an item code)
        paths.append(path)
    return paths


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0, "last": None, "first": None}
    paths = menu_paths(await _get(client, BASE + "/", state))
    state["home"] = state["last"]
    if len(paths) < 5:                     # no usable menu: fall back to the sitemap's category entries
        xml = await _get(client, BASE + "/sitemap.xml", state)
        parts = [x for x in re.findall(r"<loc>([^<]+)</loc>", xml) if "<sitemapindex" in xml]
        paths.extend([] if parts else category_paths(xml))
        for part in parts:
            paths.extend(category_paths(await _get(client, html.unescape(part), state)))
    known = list(dict.fromkeys(paths))
    # sub-categories first (they give the precise category name), then the departments for whatever is left
    queue = [p for p in known if p.count("/") == 1] + [p for p in known if p.count("/") == 0]
    if not queue:                          # a challenge or holding page answers 200 but links no category
        raise RuntimeError(_why(state, "home page links no category", state["home"]))
    parents = {p.split("/")[0] for p in known if "/" in p}
    seen: set[str] = set()
    under: dict[str, set[str]] = {}        # department -> skus met in its sub-categories
    visited: set[str] = set()
    while queue:
        path = queue.pop(0)
        if path in visited:
            continue
        visited.add(path)
        department = path.split("/")[0]
        url = f"{BASE}/{quote(path)}"
        for number in range(1, MAX_PAGES + 1):
            page = await _get(client, url, state)
            if state["first"] is None:
                state["first"] = state["last"]          # the first listing page, for the message below
            products = parse(page) if page else []
            if not products:
                if number == 1 and page and path.count("/") == 1 and not total_items(page):
                    queue.extend(p for p in known if p.startswith(path + "/") and p.count("/") == 2)
                break
            fresh = [p for p in products if p.sku not in seen]
            if path.count("/") >= 1:
                under.setdefault(department, set()).update(p.sku for p in products)
            for p in fresh:
                seen.add(p.sku)
                yield p
            url = next_page(page)
            if not url:
                break
            if number == 1 and path.count("/") == 0 and 0 < total_items(page) <= len(under.get(department, ())):
                break             # the department's sub-categories already gave every product it lists
            if number == 1 and not fresh and (path.count("/") >= 1 or path not in parents):
                break             # a collection that repeats products already read
    if not seen:                           # an empty crawl must say why, never look like a shop without products
        raise RuntimeError(_why(state, "no product tiles on the first listing page", state["first"]))
