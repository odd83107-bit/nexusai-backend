"""Castro (castro.com) — own-brand fashion for the family; Magento 2 with the "Idus" theme, behind Cloudflare.

How the store works
- No agent API, no WooCommerce; `/graphql` answers 403 to scripts and is NOT used.
  robots.txt allows everything except `/catalogsearch/result/?q=`.
- `category_category_sitemap.xml` lists every category; `product_product_sitemap.xml` lists every product page
  with its canonical address (`/<department>/<category>/<sub>/<url_key>`).
- Category pages are server-rendered, 24 products per page, next page in `<link rel="next">` (`?p=N`).
  Department pages (`/נשים`, `/גברים` ...) are landing pages without products; their children hold the lists.
- Each product tile (`<li id="product_category_<id>">`) carries: `data-product-sku`, `product_outofstock`,
  the product's `url_key`, a `product_data='{sku, name, image, url}'` attribute and Magento's swatch
  `"jsonConfig"`: attributes (colour, size) with, per option, the simple products `stock` / `outofstock`,
  `index` (simple product -> its colour and size), `optionPrices`, `prices` and `images`.
- A tile is one colour of a style (sku = style code + colour code): the config lists the sibling colours too
  and marks the tile's own as `default`; only that colour is read.

Where each field comes from
- sku: `data-product-sku`; title: `product_data.name`; image: `product_data.image` (per colour: `jsonConfig.images`).
- price: `jsonConfig.prices.finalPrice` (per colour: lowest `optionPrices[..].finalPrice`), else the tile's
  `data-price-amount`; specs `list_price`: `oldPrice` when higher.
- url and category: the product sitemap entry whose last segment equals the tile's `url_key` (canonical address,
  category = its path); when the sitemap does not know the product: the tile's own link and the page breadcrumbs.
- brand: always "CASTRO" (own brand; the site states no other).
- specs `style_code`: the last token of `url_key` when the sku starts with it (e.g. 6110769);
  `colour`: label of the colour option; `sizes_all` / `sizes_in_stock`: size options of that colour, in stock
  when their simple product is under `stock`; `gender`: the department (נשים / גברים / ילדות / ילדים / תינוקות).
- in_stock: at least one size in stock (no sizes: `product_outofstock="false"`).
- attrs (what the search reads): colour + size as variants with stock per size and the price, `list` price, the
  gender as attribute `מגדר`, brand, `sku` = the tile's sku (style + colour code).

The home department (בית) is skipped — not fashion (also when its products show up in a sale category).
About 2,600 products, ~6 minutes.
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

KEY = "castro"
NAME = "קסטרו"
BRAND = "CASTRO"
BASE = "https://www.castro.com"
DELAY = 0.6
MAX_PAGES = 120          # 24 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
SKIP_DEPARTMENTS = ("בית", "catalog", "shopping-il", "children")
GENDERS = {"נשים": "נשים", "גברים": "גברים", "ילדות": "ילדות", "ילדים": "ילדים", "תינוקות": "תינוקות"}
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


def parse(page: str, sitemap: Optional[dict] = None) -> list[Product]:
    """Products of one category page. `sitemap` maps url_key -> canonical product address."""
    sitemap = sitemap or {}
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
        key_tag = re.search(r'<input [^>]*name="product"[^>]*url_key="([^"]*)"', tile)
        url_key = html.unescape(key_tag.group(1)) if key_tag else ""
        url = sitemap.get(url_key) or str(info.get("url") or "")
        if not sku or not title or not url.startswith("http"):
            continue
        path = [unquote(x).replace("-", " ") for x in url[len(BASE):].strip("/").split("/")[:-1]]
        if url_key in sitemap and path:
            if path[0] in SKIP_DEPARTMENTS:
                continue          # home goods met inside a sale category
            category, gender = " > ".join(path), GENDERS.get(path[0], "")
        else:
            lead = crumbs[0].split(" ")[0] if crumbs else ""
            if lead in SKIP_DEPARTMENTS:
                continue
            category, gender = " > ".join(crumbs), GENDERS.get(lead, "")
        tail = url_key.rsplit("-", 1)[-1]
        style = tail.upper() if re.fullmatch(r"[0-9A-Za-z]{5,10}", tail) and sku.lower().startswith(tail.lower()) else ""
        variants = []
        m = re.search(r'"jsonConfig":\s*', tile)
        if m:
            try:
                variants = _variants(json.JSONDecoder().raw_decode(tile, m.end())[0])
            except ValueError:
                variants = []
        tile_price = re.search(r'data-price-amount="([\d.]+)"\s+data-price-type="finalPrice"', tile)
        sold_out = _attr(form.group(0), "product_outofstock") == "true"
        if not variants:
            variants = [{"id": "", "colour": "", "sizes_all": [], "sizes_in": [], "price": 0.0,
                         "list_price": 0.0, "image": "", "any_stock": not sold_out}]
        for v in variants:
            price = v["price"] or (float(tile_price.group(1)) if tile_price else 0.0)
            if price <= 0:
                continue
            brand_name, list_price_value = BRAND, v["list_price"]
            image = v["image"] or str(info.get("image") or "")
            specs = [
                ("brand", BRAND), ("style_code", style), ("colour", v["colour"]),
                ("sizes_in_stock", ",".join(v["sizes_in"])), ("sizes_all", ",".join(v["sizes_all"])),
                ("gender", gender), ("list_price", "%g" % v["list_price"] if v["list_price"] > price else ""),
            ]
            out.append(Product(
                store=KEY, store_name=NAME, sku=sku if len(variants) == 1 else f"{sku}-{v['id']}", title=title,
                price=price, url=quote(unquote(url), safe=_URL_SAFE),
                image=quote(unquote(image), safe=_URL_SAFE) if image.startswith("http") else None,
                brand=BRAND, category=category, vertical="fashion",
                in_stock=(bool(v["sizes_in"]) if v["sizes_all"] else v["any_stock"]) and not sold_out,
                specs="; ".join(f"{k}: {x}" for k, x in specs if x),
                attrs=_attrs(sku, brand_name, v, price, list_price_value, gender),
            ))
    return out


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


def _locs(xml: str) -> list[str]:
    return [unquote(html.unescape(x)) for x in re.findall(r"<loc>([^<]+)</loc>", xml)]


def category_paths(xml: str) -> list[str]:
    """Category paths of the category sitemap, fashion departments only, sub-categories before departments."""
    paths = []
    for loc in _locs(xml):
        path = loc[len(BASE):].strip("/")
        if path and path.split("/")[0] not in SKIP_DEPARTMENTS and not path.endswith("/בית"):
            paths.append(path)
    paths.sort(key=lambda p: (0 if p.count("/") == 1 else 1 if p.count("/") == 0 else 2))
    return paths


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0}
    sitemap: dict[str, str] = {}
    for loc in _locs(await _get(client, BASE + "/product_product_sitemap.xml", state)):
        sitemap[loc.rstrip("/").rsplit("/", 1)[-1]] = loc
    paths = category_paths(await _get(client, BASE + "/category_category_sitemap.xml", state))
    known = set(paths)
    queue = [p for p in paths if p.count("/") <= 1]       # deeper levels only under a parent without products
    seen: set[str] = set()
    visited: set[str] = set()
    while queue:
        path = queue.pop(0)
        if path in visited:
            continue
        visited.add(path)
        url = f"{BASE}/{quote(path)}"
        for number in range(1, MAX_PAGES + 1):
            page = await _get(client, url, state)
            products = parse(page, sitemap) if page else []
            if not products:
                if number == 1 and page:      # a landing page: read its children instead
                    queue.extend(p for p in known if p.startswith(path + "/") and p.count("/") == path.count("/") + 1)
                break
            fresh = [p for p in products if p.sku not in seen]
            for p in fresh:
                seen.add(p.sku)
                yield p
            url = next_page(page)
            if not url or (number == 1 and not fresh and path.count("/") >= 1):
                break             # a collection that repeats products already read
