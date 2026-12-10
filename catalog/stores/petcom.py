"""Petcom (petcom.co.il) — Eilat electronics and appliance chain, WooCommerce. Sells to all of Israel.

The Store API (`/wp-json/wc/store/products`) lists the catalogue, but its `prices.price` is the VAT-free
price for customers who collect in Eilat. The price every other shopper pays is only on the product page,
so each product costs one page request:

- the analytics payload `"name":"view_item" … "items":[{"item_id":"<id>", … "price":"125"}]` carries the
  all-Israel price ("מחיר רגיל");
- the markup shows the same price in the element whose class ends with `price-with-tax` inside the
  page's `in-single` block (two templates are in use: `<ul class="products in-single">` and
  `<div class="buy in-single">`); a struck-out `<del>` amount comes first when the product is on sale,
  the current one last. The element whose class ends with `price-with-no-tax` holds the Eilat price,
  which is the Store API's `prices.price`.

Both sources must be present and agree, otherwise the product is skipped; when fewer than 30% of the
product pages read give such a price the crawl raises `LayoutChanged` instead of returning an empty store.
Amounts are read from the element's text, so extra attributes on the tags do not matter. The price is never computed:
most products are "Eilat price x 1.18", but televisions, monitors and projectors are outside the Eilat
VAT exemption (second schedule of the Eilat free trade zone law) and cost the same everywhere — for
example the TCL 98C7K — and the Store API does not say which products those are.

A hidden product's permalink redirects to its category page; such products are dropped. Only products the
API reports in stock are read (about 3,100 of 10,350), which keeps a full run inside the time limit.
The Eilat price goes into `specs` as "מחיר לאוספים באילת: ₪X". Delivery fees are set at checkout.

To keep runs short, a product's page is read only when it is new, when its Store API (Eilat) price differs
from the Eilat price stored last time, or on a rotating 1-in-20 recheck; otherwise last run's page price is
kept (read from this store's rows in the catalogue). Both prices move together, so an unchanged Eilat price
means an unchanged all-Israel price. Category listing pages were checked as a cheaper source and dropped:
the brand "store" categories render their first page without the product list.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator

import httpx

from ..models import Product, clean_text

KEY = "petcom"
NAME = "פטקום"
BASE = "https://www.petcom.co.il"
API = BASE + "/wp-json/wc/store/products"
DELAY = 0.6              # seconds between requests
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
MAX_PAGES = 150          # 100 products per API page

MIN_KEPT = 0.3           # below this share of readable product pages the page layout has changed: raise
CHECK_AFTER = 100        # product pages read before the share is first checked
MARKER = "pcprice"       # written in specs of every row this crawler saves; rows without it are never reused
RECHECK_EVERY = 20       # every 20th known product has its page read again even when its price has not moved

_SHEKEL = r'(?:₪|&#0*8362;?|&#[xX]0*20[aA]{2};?|&shekel;)'
_NUM = r'(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)'
_PRICED = re.compile(r'%s\s*%s|%s\s*%s' % (_SHEKEL, _NUM, _NUM, _SHEKEL))


class Blocked(Exception):
    pass


class LayoutChanged(Exception):
    """Almost no product page gave a certain price — raised so an empty result is not taken for an empty store."""


def _class(token: str) -> str:
    """Regex for a class attribute, in either quote style, that holds `token` as one of its classes."""
    return r'class\s*=\s*(["\'])(?:[^"\']*\s)?' + re.escape(token) + r'(?:\s[^"\']*)?\1'


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def amounts(fragment: str) -> list[float]:
    """Shekel amounts of an HTML fragment in page order, whatever tags and attributes wrap them.

    Comments, hidden elements and tags are removed first, so `<span class="…currencySymbol" dir="auto">&#8362;</span>565`
    reads as "₪565"; the sign may stand before or after the number, with or without thousands separators.
    """
    text = re.sub(r"<!--.*?-->", " ", fragment, flags=re.DOTALL)
    text = re.sub(r'<(\w+)\b[^>]*display\s*:\s*none[^>]*>.*?</\1\s*>', " ", text, flags=re.DOTALL)   # hidden copies
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    return [_number(before or after) for before, after in _PRICED.findall(text)]


def page_prices(body: str, sku: str) -> tuple[float | None, float | None, bool]:
    """(analytics price, price-with-tax price, page shows an Eilat price) of a product page."""
    analytics = re.search(r'"item_id"\s*:\s*"?%s"?\s*,[^{}]*?"price"\s*:\s*"?(\d+(?:\.\d+)?)' % re.escape(sku), body)
    anchor = re.search(_class("in-single"), body)
    block = body[anchor.start():anchor.start() + 15000] if anchor else ""
    with_tax = re.search(_class("price-with-tax"), block)
    no_tax = re.search(_class("price-with-no-tax"), block)
    regular = None
    if with_tax:
        end = no_tax.start() if no_tax and no_tax.start() > with_tax.start() else with_tax.start() + 4000
        found = amounts(block[with_tax.start():end])
        if found:
            regular = found[-1]
    return (float(analytics.group(1)) if analytics else None), regular, bool(no_tax)


def build(item: dict, body: str) -> Product | None:
    """A Product from one Store API item and its product page, or None when the page price is not certain."""
    sku = str(item.get("id") or "")
    title = clean_text(item.get("name"))
    if not sku or not title or not item.get("permalink"):
        return None
    analytics, regular, has_eilat = page_prices(body, sku)
    if analytics is None or regular is None or abs(analytics - regular) > 0.5 or regular <= 0:
        return None
    prices = item.get("prices") or {}
    try:
        eilat = int(prices.get("price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
    except (TypeError, ValueError):
        eilat = 0
    images = item.get("images") or []
    brands = item.get("brands") or []
    note = f"מחיר לאוספים באילת: ₪{eilat:,.0f}" if has_eilat and 0 < eilat < regular else ""
    return Product(
        store=KEY, store_name=NAME, sku=sku, title=title, price=regular, url=item["permalink"],
        image=images[0].get("src") if images else None,
        brand=clean_text(brands[0].get("name")) if brands else "",
        category=" > ".join(clean_text(c.get("name")) for c in item.get("categories") or []),
        vertical="electronics", in_stock=bool(item.get("is_in_stock", True)), specs=_specs(note),
    )


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, timeout=60, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, timeout=60, **kwargs)


async def _get(client: httpx.AsyncClient, url: str, state: dict, **kwargs) -> httpx.Response | None:
    """One polite request; None for an answer that cannot be used. Raises Blocked on repeated 403 / 429."""
    r = await _fetch(client, url, **kwargs)
    await asyncio.sleep(DELAY)
    if r.status_code in (403, 429):
        state["errors"] += 1
        if state["errors"] >= MAX_ERRORS:
            raise Blocked(f"{KEY}: repeated HTTP {r.status_code}, stopping")
        return None
    state["errors"] = 0
    return r if r.status_code == 200 else None


async def product(client: httpx.AsyncClient, item: dict, state: dict) -> Product | None:
    """Read one product's page. None when it is hidden (redirects to a category) or its price is not certain."""
    r = await _get(client, item["permalink"], state)
    if r is None or "/product/" not in str(r.url):
        return None
    state["read"] = state.get("read", 0) + 1
    found = build(item, r.text)
    if found:
        state["kept"] = state.get("kept", 0) + 1
    return found


def _check(state: dict, final: bool = False) -> None:
    """Raise when too few of the product pages read gave a certain price (the page layout has changed)."""
    read, kept = state.get("read", 0), state.get("kept", 0)
    due = read >= 20 if final else (read >= CHECK_AFTER and read % CHECK_AFTER == 0)
    if due and kept < MIN_KEPT * read:
        raise LayoutChanged(f"{KEY}: only {kept} of {read} product pages gave a price both sources agree on")


def _specs(note: str) -> str:
    """The specs text of a row: the Eilat-price note (when there is one) and the marker of this crawler."""
    return f"{note} · {MARKER}" if note else MARKER


def api_price(item: dict) -> float:
    """The Store API price of an item (the Eilat price), 0 when missing."""
    prices = item.get("prices") or {}
    try:
        return int(prices.get("price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
    except (TypeError, ValueError):
        return 0


def previous_prices(db_path: str | None = None) -> dict[str, tuple[float, float]]:
    """sku -> (all-Israel price, Eilat price) from this store's rows in the catalogue, read-only.

    The Eilat price is the one in the specs note, or the price itself when there is no note (an item the
    Eilat exemption does not cover). Rows without the marker (written by an older version, which kept the Eilat price as the price) are left out,
    so those products are always re-read; empty when there is no catalogue yet.
    """
    import os
    import sqlite3
    if db_path is None:
        from .. import index
        db_path = index.DB_PATH
    if not os.path.exists(db_path):
        return {}
    out: dict[str, tuple[float, float]] = {}
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT sku, price, specs FROM products WHERE store = ?", (KEY,)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    for sku, price, specs in rows:
        if MARKER not in (specs or "").split():
            continue          # a row from an older crawler (it stored the Eilat price as the price): always re-read
        m = re.search(r"מחיר לאוספים באילת: ₪([\d,]+(?:\.\d+)?)", specs or "")
        out[str(sku)] = (float(price), float(m.group(1).replace(",", "")) if m else float(price))
    return out


def reuse(item: dict, before: tuple[float, float]) -> Product | None:
    """A Product with last run's page price, when the Store API (Eilat) price has not moved since."""
    regular, eilat_before = before
    eilat = api_price(item)
    if not eilat or abs(eilat - eilat_before) > 0.5 or regular <= 0:
        return None
    images = item.get("images") or []
    brands = item.get("brands") or []
    note = f"מחיר לאוספים באילת: ₪{eilat:,.0f}" if 0 < eilat < regular else ""
    return Product(
        store=KEY, store_name=NAME, sku=str(item["id"]), title=clean_text(item.get("name")), price=regular,
        url=item["permalink"], image=images[0].get("src") if images else None,
        brand=clean_text(brands[0].get("name")) if brands else "",
        category=" > ".join(clean_text(c.get("name")) for c in item.get("categories") or []),
        vertical="electronics", in_stock=bool(item.get("is_in_stock", True)), specs=_specs(note),
    )


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    state = {"errors": 0, "read": 0, "kept": 0}
    seen: set[str] = set()
    known = previous_prices()
    checked = 0
    for page in range(1, MAX_PAGES + 1):
        r = await _get(client, API, state, params={"per_page": 100, "page": page, "stock_status": "instock"})
        if r is None:
            break
        items = r.json()
        if not items:
            break
        for item in items:
            sku = str(item.get("id") or "")
            if not sku or sku in seen or not item.get("permalink"):
                continue
            seen.add(sku)
            checked += 1
            again = known.get(sku)
            if again and checked % RECHECK_EVERY:
                kept = reuse(item, again)
                if kept:
                    yield kept
                    continue
            found = await product(client, item, state)
            _check(state)
            if found:
                yield found
        if page >= int(r.headers.get("x-wp-totalpages", page)):
            break
    _check(state, final=True)
