"""Terminal X (terminalx.com) — multi-brand fashion; custom React front end over Magento, behind Akamai.

How the store works
- No agent API and no WooCommerce. Magento's own `/graphql` answers 403 to scripts and is NOT used.
- Every page embeds `window.__INITIAL_STATE__` (JSON). Its `layoutStoreData.navigationMenuData` is the menu:
  departments (women / men / kids ...) with their categories and each category's numeric id.
- The listing itself is the JSON the site's own category pages ask for when the shopper scrolls:
  `POST /a/listingSearch` with `{"listingSearchQuery": {"categoryId", "filter": {"category_id": {"eq"}},
  "currentPage", "sort": {"default": true}}}` -> `data.elasticSearch.items` (24 per page, fixed) with
  `total_count` and `page_info.total_pages`. robots.txt allows it (it disallows /catalogsearch/, /checkout/ ...).
- The listing never returns anything past the 10,000th result of one category, so the crawl walks the menu:
  a category with more than `WINDOW` products is replaced by its menu children. "All", "trending" and
  "collections" entries are skipped (they repeat the real categories). Products are de-duplicated by sku.
- One listing item = one colour of a style (each colour has its own sku and page), with its sizes as variants.

Where each field comes from (all from the listing item)
- sku: `sku` (e.g. K242200001); url: `https://www.terminalx.com/<sku lowercase>` (the site answers it directly).
- title: `name`, else the parent name inside the first variant, else the main image label (same text).
- price: `price_range.minimum_price.final_price.value`; `list_price` in specs = `regular_price.value` when higher.
- brand: `tx_labels.brand`, else `brand_url.name`.
- category: `tx_labels.div_top > div > type` (the store's own department / group / product type).
- specs `style_code`: `supplier_style` (the manufacturer's style number); `colour`: label of the `color`
  configurable option (what the product page shows); `colour_group`: `tx_labels.color_group` (the filter colour);
  `sizes_all`: labels of the `size` option in the store's order; `sizes_in_stock`: sizes whose variant has
  `stock_status2 == IN_STOCK`; `gender`: `tx_labels.div_top` (נשים / גברים / ילדים ...); `fabric`: `fabric`.
- in_stock: item `stock_status2 == IN_STOCK` and, when it has sizes, at least one size in stock.

Size of the job: about 75,000 products, ~3,300 requests of ~1 MB each (gzip), roughly 90-100 minutes.
To split it, call `crawl(client, departments=("women",))` etc. — `DEPARTMENTS` lists the parts.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import AsyncIterator, Iterable, Optional

import httpx

from ..models import Product, clean_text

KEY = "terminalx"
NAME = "טרמינל X"
BASE = "https://www.terminalx.com"
DELAY = 0.6
PAGE_SIZE = 24
WINDOW = 9900            # the listing stops at the 10,000th result of a category
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
DEPARTMENTS = ("women", "men", "kids", "baby", "sports")
_SKIP = re.compile(r"/(?:all|view-all|trending|collections?|lifestyle|brands|top-styles)(?:/|$)")


class Blocked(Exception):
    pass


def _state(html_text: str) -> dict:
    """The JSON of `window.__INITIAL_STATE__` (script tags inside it are written as `<"+"script`)."""
    marker = "window.__INITIAL_STATE__ = "
    start = html_text.find(marker)
    if start < 0:
        return {}
    start += len(marker)
    end = html_text.find("</script>", start)
    try:
        return json.JSONDecoder().raw_decode(html_text[start:end].replace('<"+"', "<"))[0]
    except ValueError:
        return {}


def menu(html_text: str) -> dict[str, list[dict]]:
    """department -> its menu categories (`id`, `to`, `children`), read from any page of the site."""
    nav = ((_state(html_text).get("layoutStoreData") or {}).get("navigationMenuData")) or []
    out: dict[str, list[dict]] = {}
    for node in nav:
        if not isinstance(node, dict):
            continue
        dep = str(node.get("to") or "").strip("/")
        if dep in DEPARTMENTS:
            out[dep] = [c for c in node.get("children") or [] if isinstance(c, dict)]
    return out


def _spec(value) -> str:
    return clean_text(str(value)).replace(";", ",") if value not in (None, "") else ""


def _amount(node) -> float:
    try:
        return float((node or {}).get("value") or 0)
    except (TypeError, ValueError):
        return 0.0


def parse(payload: dict) -> tuple[list[Product], int, int]:
    """Products of one `listingSearch` answer, the category's product count and its number of pages."""
    es = ((payload.get("data") or {}).get("elasticSearch")) or {}
    total = int(es.get("total_count") or 0)
    pages = int((es.get("page_info") or {}).get("total_pages") or 0)
    out: list[Product] = []
    for it in es.get("items") or []:
        if not isinstance(it, dict):
            continue
        sku = str(it.get("sku") or "")
        variants = [v for v in it.get("variants") or [] if isinstance(v, dict)]
        name = it.get("name")
        if not name and variants:
            parent = ((variants[0].get("product") or {}).get("parent_product") or {}).get("product") or {}
            name = parent.get("name")
        image = it.get("image") or it.get("small_image") or {}
        title = clean_text(name or image.get("label"))
        low = (it.get("price_range") or {}).get("minimum_price") or {}
        price = _amount(low.get("final_price"))
        if not sku or not title or price <= 0:
            continue
        regular = _amount(low.get("regular_price"))
        labels = it.get("tx_labels") or {}
        brand = clean_text(labels.get("brand") or (it.get("brand_url") or {}).get("name"))
        colour = ""
        sizes_all: list[str] = []
        for option in it.get("configurable_options") or []:
            values = [_spec(v.get("label")) for v in option.get("values") or [] if isinstance(v, dict)]
            if option.get("attribute_code") == "color":
                colour = "/".join(v for v in values if v)
            elif option.get("attribute_code") == "size":
                sizes_all = [v for v in values if v]
        available: set[str] = set()
        for v in variants:
            if (v.get("product") or {}).get("stock_status2") != "IN_STOCK":
                continue
            for a in v.get("attributes") or []:
                if a.get("code") == "size":
                    available.add(_spec(a.get("label")))
        sizes_in = [s for s in sizes_all if s in available]
        in_stock = it.get("stock_status2") == "IN_STOCK" and (bool(sizes_in) or not sizes_all)
        category = " > ".join(x for x in (clean_text(labels.get(k)) for k in ("div_top", "div", "type")) if x)
        specs = [
            ("brand", brand), ("style_code", _spec(it.get("supplier_style"))), ("colour", colour),
            ("sizes_in_stock", ",".join(sizes_in)), ("sizes_all", ",".join(sizes_all)),
            ("gender", _spec(labels.get("div_top"))),
            ("list_price", "%g" % regular if regular > price else ""),
            ("colour_group", _spec(labels.get("color_group"))), ("fabric", _spec(it.get("fabric"))),
        ]
        img = str(image.get("url") or "").split("?")[0]
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku, title=title, price=price,
            url=f"{BASE}/{sku.lower()}", image=img if img.startswith("http") else None,
            brand=brand, category=category, vertical="fashion", in_stock=in_stock,
            specs="; ".join(f"{k}: {v}" for k, v in specs if v),
        ))
    return out, total, pages


async def _listing(client: httpx.AsyncClient, category_id, page: int, state: dict) -> tuple[list[Product], int, int]:
    body = {
        "listingSearchQuery": {
            "categoryId": str(category_id), "filter": {"category_id": {"eq": str(category_id)}},
            "currentPage": page, "sort": {"default": True}, "includeAggregations": False,
        },
        "listingSearchOptions": {"myBagSkus": []},
    }
    try:
        r = await client.post(BASE + "/a/listingSearch", json=body, timeout=60)
    except httpx.TransportError:
        await asyncio.sleep(30)
        r = await client.post(BASE + "/a/listingSearch", json=body, timeout=60)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return [], 0, 0
    state["errors"] = 0
    if r.status_code != 200:
        return [], 0, 0
    try:
        return parse(r.json())
    except ValueError:
        return [], 0, 0


async def crawl(client: httpx.AsyncClient, departments: Optional[Iterable[str]] = None) -> AsyncIterator[Product]:
    state = {"errors": 0}
    home = await client.get(BASE + "/women", timeout=60)
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    tree = menu(home.text)
    wanted = [d for d in (departments or DEPARTMENTS) if d in tree]
    seen: set[str] = set()
    visited: set[str] = set()
    for dep in wanted:
        queue = [n for n in tree[dep] if not _SKIP.search(str(n.get("to") or ""))]
        while queue:
            node = queue.pop(0)
            cid = str(node.get("id") or "")
            if not cid or cid in visited:
                continue
            visited.add(cid)
            products, total, pages = await _listing(client, cid, 1, state)
            children = [c for c in node.get("children") or []
                        if isinstance(c, dict) and not _SKIP.search(str(c.get("to") or ""))]
            if total > WINDOW and children:
                queue = children + queue        # too big for the listing window: read its parts instead
                continue
            page = 1
            while products:
                for p in products:
                    if p.sku not in seen:
                        seen.add(p.sku)
                        yield p
                page += 1
                if page > min(pages, WINDOW // PAGE_SIZE + 1):
                    break
                products, _, _ = await _listing(client, cid, page, state)
