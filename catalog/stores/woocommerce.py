"""WooCommerce stores — public Store API (JSON), 100 products per page, same shape on every site."""
from __future__ import annotations

import asyncio
import html
import re
from dataclasses import dataclass
from typing import AsyncIterator
from urllib.parse import unquote

import httpx

from ..models import Product, apparel_attrs, clean_text
from .extras import gtin


@dataclass(frozen=True)
class WooStore:
    KEY: str
    NAME: str
    base: str
    vertical: str = "electronics"
    delay: float = 0.3      # seconds between pages; a store whose robots.txt asks for more gets it from "delay" in its entry
    price_from_page: str = ""   # the store applies a sale at page draw (a plugin) that the Store API does not show:
    #                             "listing" reads /shop/page/N/, "listing:<path>" another listing (a category holding
    #                             every product); "product" reads each product page's offer (one request per product)

    async def page_prices(self, client: httpx.AsyncClient) -> dict:
        """permalink -> the price the shop's own listing pages show every visitor now (`/shop/page/N/`).

        For stores whose discount is added when the page is drawn: the Store API then gives the full price, the listing
        shows the reduced one ("המחיר הנוכחי הוא ₪…"). One request per listing page (about 24 products), at least
        one second apart; a page that fails ends the walk and the API prices are used for the rest."""
        found: dict = {}
        mode, _, path = self.price_from_page.partition(":")
        path = "/" + (path or "/shop/").strip("/") + "/"           # "listing:/product-category/<slug>/" walks that listing
        async def one(number: int):
            url = f"{self.base}{path}" if number == 1 else f"{self.base}{path}page/{number}/"
            try:
                r = await client.get(url)
            except httpx.HTTPError:
                return None
            if r.status_code != 200:
                return None
            if number > 1 and f"/page/{number}" not in str(r.url):   # past the last page the shop redirects (home page)
                return None
            return _TILE.findall(r.text) or _TILE_LINKED.findall(r.text)

        number = 1
        while number <= PAGE_PRICE_MAX_PAGES:     # two listing pages at a time, at least a second between pairs
            pair = await asyncio.gather(*(one(n) for n in range(number, min(number + LISTING_AT_ONCE, PAGE_PRICE_MAX_PAGES + 1))))
            before = len(found)
            for tiles in pair:
                for link, block in tiles or []:
                    shown = _page_price(block)
                    if shown:
                        found[_same_page(link)] = shown
            if not all(pair) or len(found) == before:   # a failed, empty or repeated page ends the walk
                break
            number += LISTING_AT_ONCE
            await asyncio.sleep(max(self.delay, 1.0))
        print(f"[woocommerce] {self.KEY}: listing prices for {len(found)} products", flush=True)
        return found

    async def product_page(self, client: httpx.AsyncClient, url: str) -> str:
        """A product page's HTML (one request, at least half a second after the previous one); "" when it fails."""
        await asyncio.sleep(max(self.delay, 0.5))
        try:
            r = await client.get(url)
        except httpx.HTTPError:
            return ""
        return r.text if r.status_code == 200 else ""

    async def product_page_price(self, client: httpx.AsyncClient, url: str) -> float:
        """The lower of the product page's schema.org offer and its drawn price paragraph (one request, at least half a
        second apart); 0 when neither is readable."""
        return _offer_price(await self.product_page(client, url))

    async def wp_brands(self, client: httpx.AsyncClient) -> dict:
        """product id -> brand, from WordPress's own `product_brand` taxonomy, for stores whose Store API has no brands
        field (about one request per 100 products). {} when the store does not publish it."""
        names: dict = {}
        page = 1
        while page <= 50:
            r = await client.get(f"{self.base}/wp-json/wp/v2/product_brand", params={"per_page": 100, "page": page, "_fields": "id,name"})
            if r.status_code != 200 or not isinstance(r.json(), list) or not r.json():
                break
            names.update({b["id"]: clean_text(html.unescape(b.get("name") or "")) for b in r.json() if b.get("id")})
            if page >= int(r.headers.get("x-wp-totalpages", page)):
                break
            page += 1
            await asyncio.sleep(max(self.delay, 1.0))
        found: dict = {}
        page = 1
        while names and page <= 600:
            r = await client.get(f"{self.base}/wp-json/wp/v2/product", params={"per_page": 100, "page": page, "_fields": "id,product_brand"})
            if r.status_code != 200 or not isinstance(r.json(), list) or not r.json():
                break
            for it in r.json():
                ids = [i for i in it.get("product_brand") or [] if i in names]
                if len(ids) == 1:
                    found[it["id"]] = names[ids[0]]
            if page >= int(r.headers.get("x-wp-totalpages", page)):
                break
            page += 1
            await asyncio.sleep(max(self.delay, 1.0))
        print(f"[woocommerce] {self.KEY}: brand for {len(found)} products from the store's brand list", flush=True)
        return found


    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        shown = await self.page_prices(client) if self.price_from_page.startswith("listing") else {}
        brand_of = await self.wp_brands(client) if self.KEY in BRAND_FROM_WP else {}
        read_page = self.price_from_page == "product" or self.KEY in BARCODE_FROM_PAGE
        page = 1
        while True:
            r = await client.get(f"{self.base}/wp-json/wc/store/products", params={"per_page": 100, "page": page})
            if r.status_code != 200:
                note = f"{self.KEY}: HTTP {r.status_code} on page {page}: {r.text[:200]!r}"
                print(f"[woocommerce] {note}", flush=True)
                if page == 1:       # a store that answers nothing must not look like an empty one: the old rows are kept
                    raise RuntimeError(note)
                break
            try:
                items = r.json()
            except ValueError:
                note = f"{self.KEY}: HTTP 200 on page {page} but not JSON: {r.text[:200]!r}"
                print(f"[woocommerce] {note}", flush=True)
                if page == 1:
                    raise RuntimeError(note)
                break
            if not items:
                break
            pages = {}
            if read_page:                         # product pages two at a time (PRODUCT_PAGES_AT_ONCE), each still delayed
                gate = asyncio.Semaphore(PRODUCT_PAGES_AT_ONCE)
                async def fetch(url):
                    async with gate:
                        pages[url] = await self.product_page(client, url)
                await asyncio.gather(*(fetch(it["permalink"]) for it in items if it.get("permalink")))
            for it in items:
                prices = it.get("prices") or {}
                try:
                    price = int(prices.get("price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
                except (TypeError, ValueError):
                    continue
                price = _rounding_gap(prices, price)
                title = clean_text(it.get("name"))
                if not title or price <= 0 or price >= PRICE_CEILING or not it.get("permalink"):
                    continue                     # a price of a million or more is a store's placeholder, not a price
                on_page = shown.get(_same_page(it["permalink"]))
                text = pages.get(it["permalink"], "")
                if self.price_from_page == "product":
                    on_page = _offer_price(text)
                if on_page and on_page < price:     # only ever lower: the page shows a sale the API does not
                    price = on_page
                images = it.get("images") or []
                brands = it.get("brands") or []
                brand = clean_text(brands[0].get("name")) if brands else ""
                extra = {}
                brand = brand or brand_of.get(it.get("id")) or _attribute_brand(it)
                if self.vertical != "electronics":
                    extra["attrs"] = _apparel(it, prices, price, brand, _page_barcode(text) if self.KEY in BARCODE_FROM_PAGE else "")
                else:                                        # identifiers only, for matching the same item across stores
                    extra["attrs"] = _electronics_attrs(it)
                yield Product(
                    store=self.KEY, store_name=self.NAME, sku=str(it["id"]), title=title, price=price,
                    url=it["permalink"], image=images[0].get("src") if images else None,
                    brand=brand,
                    category=" > ".join(clean_text(c.get("name")) for c in it.get("categories") or []),
                    vertical=self.vertical, in_stock=bool(it.get("is_in_stock", True)), **extra,
                )
            if page >= int(r.headers.get("x-wp-totalpages", page)):
                break
            page += 1
            await asyncio.sleep(self.delay)


PAGE_PRICE_MAX_PAGES = 700
PRODUCT_PAGES_AT_ONCE = 2   # product-page reads in flight per store; more would load the store
PRICE_CEILING = 1_000_000
LISTING_AT_ONCE = 2
# themes that wrap the tile in its link and print the title as plain text (amigo)
_TILE_LINKED = re.compile(r'<a href="([^"]+/product/[^"]+)"[^>]*woocommerce-LoopProduct-link[\s\S]{0,8000}?<span class="price">([\s\S]*?)</span>\s*(?:<div|<style|</a|<a |</li)')
# the page's schema.org offer: a single object or a list, the price either on the offer or in its priceSpecification
_OFFER = re.compile(r'"offers"\s*:\s*\[?\s*\{\s*"@type"\s*:\s*"Offer"[^{}]*?(?:"priceSpecification"\s*:\s*\{[^{}]*?)?"price"\s*:\s*"?([\d,]+(?:\.\d+)?)')
# the product page's own price paragraph (WooCommerce `<p class="price">`), for pages without a schema.org offer
_PRICE_P = re.compile(r'<p class="price[^"]*">([\s\S]{0,2000}?)</p>')
# a product tile of a WooCommerce listing: its link, then its price block
_TILE = re.compile(r'woocommerce-loop-product__title[^>]*>\s*<a href="([^"]+)"[\s\S]{0,1500}?<span class="price">([\s\S]*?)</span>\s*(?:<style|<div|</div|<a |</li)')
_AMOUNT = re.compile(r"</span>\s*([\d,]+(?:\.\d+)?)\s*</bdi>")


def _rounding_gap(prices: dict, price: float) -> float:
    """A store that keeps prices in whole shekels can report `price` one agora-rounding below the price it shows and
    charges (zol4u: price 2447, sale_price = regular_price 2448, page 2,448). When the sale price (or, without one, the
    regular price) is above `price` by one shekel or less, that is a rounding gap, not a discount: take it."""
    try:
        unit = 10 ** int(prices.get("currency_minor_unit", 2))
        sale = int(prices.get("sale_price") or 0) / unit
        regular = int(prices.get("regular_price") or 0) / unit
    except (TypeError, ValueError):
        return price
    shown = sale or regular
    return shown if price < shown <= price + 1 else price


def _same_page(link: str) -> str:
    return unquote(link).split("?")[0].rstrip("/").lower()


def _offer_price(page: str) -> float:
    """The lower of a product page's schema.org offer and its drawn price paragraph; 0 when neither is readable."""
    if not page:
        return 0.0
    found = _OFFER.search(page)
    try:
        offer = float(found.group(1).replace(",", "")) if found else 0.0
    except ValueError:
        offer = 0.0
    # some sale plugins change only the drawn price paragraph and leave the schema.org offer at the full price
    shown = [v for v in (offer, _paragraph_price(page)) if v > 0]
    return min(shown) if shown else 0.0


def _paragraph_price(page: str) -> float:
    """The price the product page's `<p class="price">` shows now: the amount of its last `<ins>` (a sale drawn after the
    struck-out price, also when the struck-out part holds an `<ins>` of its own); with no `<ins>`, a single amount; else 0."""
    para = _PRICE_P.search(page)
    if not para:
        return 0.0
    block = html.unescape(para.group(1))
    last = None
    for last in re.finditer(r"<ins[^>]*>([\s\S]*?)</ins>", block):
        pass
    amounts = _AMOUNT.findall(last.group(1) if last else block)
    if not amounts or (not last and len(set(amounts)) > 1):
        return 0.0
    try:
        return float(amounts[0].replace(",", ""))
    except ValueError:
        return 0.0


def _page_price(block: str) -> float:
    """The price a listing tile shows now: the screen-reader "current price" line, else a single amount; 0 when unclear."""
    text = html.unescape(block)
    current = re.search(r"המחיר הנוכחי הוא:\s*₪\s*([\d,]+(?:\.\d+)?)", text)
    if current:
        return float(current.group(1).replace(",", ""))
    if "<ins" in block or "<del" in block:
        amounts = _AMOUNT.findall(block[block.find("<ins"):]) if "<ins" in block else []
    else:
        amounts = _AMOUNT.findall(block)
    return float(amounts[0].replace(",", "")) if len(amounts) == 1 else 0.0


# product attributes that name the maker, for stores without WooCommerce's brands field ("מותג", "מותג:", "יצרן", "Brand")
_BRAND_ATTRIBUTE = re.compile(r"^\s*(?:מותג|יצרן|brand|manufacturer)\s*:?\s*$", re.I)


def _attribute_brand(it: dict) -> str:
    """The brand a store gives as a product attribute: the single term of an attribute named like a brand; "" otherwise."""
    for a in it.get("attributes") or []:
        terms = [clean_text(t.get("name")) for t in a.get("terms") or [] if t.get("name")]
        if _BRAND_ATTRIBUTE.match(clean_text(a.get("name") or "")) and len(terms) == 1 and 1 < len(terms[0]) <= 40:
            return terms[0]
    return ""


def _gtin(code: str) -> str:
    digits = (code or "").strip()
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14) or len(set(digits)) == 1:
        return ""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return digits if (10 - total % 10) % 10 == int(digits[-1]) else ""


def _electronics_attrs(it: dict) -> str:
    """sku, barcode (a GTIN with a valid check digit, from the sku) and the manufacturer's model when an attribute
    named "דגם" / "model" states one; "" when the store gives none of them."""
    import json
    sku = clean_text(it.get("sku"))[:60]
    model = ""
    for a in it.get("attributes") or []:
        terms = [clean_text(t.get("name")) for t in a.get("terms") or [] if t.get("name")]
        if clean_text(a.get("name") or "").lower() in ("דגם", "model", "מק\"ט יצרן") and len(terms) == 1:
            model = terms[0][:60]
            break
    if not model:          # no model attribute: "דגם X" or a Latin code with digits in the product name
        from .cashcow import model_from
        model = model_from(clean_text(it.get("name") or ""))[:60]
    facts = {k: v for k, v in (("sku", sku), ("barcode", _gtin(sku)), ("model", model)) if v}
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else ""


def _page_barcode(page: str) -> str:
    """The GTIN a product page states in its schema.org data (gtin, gtin8/12/13/14, isbn), when the check digit holds."""
    for m in _GTIN.finditer(page or ""):
        code = gtin(m.group(1))
        if code:
            return code
    return ""


# stores that publish more on the product page or in WordPress than in the Store API (one extra request per product
# for BARCODE_FROM_PAGE, about one per 100 products for BRAND_FROM_WP); checked 2026-12-11
BARCODE_FROM_PAGE = frozenset(("kitchenware", "playetz"))   # nextpro too (25% barcodes) would add about 80 minutes
BRAND_FROM_WP = frozenset(("diez",))
_GTIN = re.compile(r'"(?:gtin(?:8|12|13|14)?|isbn)"\s*:\s*"?(\d{8,14})"?')


def _apparel(it: dict, prices: dict, price: float, brand: str = "", barcode: str = "") -> str:
    """Sizes, colours, gender, SKU, tags and list price of a fashion / sports product, as the Store API lists them.
    The product list has no stock per size: the sizes are the ones the model comes in."""
    attributes = {}
    for a in it.get("attributes") or []:
        terms = [clean_text(t.get("name"))[:40] for t in a.get("terms") or []][:60]
        if a.get("name") and terms:
            attributes[clean_text(a["name"])[:30]] = terms
    try:
        regular = int(prices.get("regular_price") or 0) / (10 ** int(prices.get("currency_minor_unit", 2)))
    except (TypeError, ValueError):
        regular = 0
    tags = [clean_text(t.get("name")) for t in it.get("tags") or []]
    span = prices.get("price_range") or {}          # set when the variations cost differently: `price` is then a "from" price
    return apparel_attrs(
        range=[span.get("min_amount"), span.get("max_amount")] if span and span.get("min_amount") != span.get("max_amount") else None,
        sku=clean_text(it.get("sku"))[:60], handle=unquote(str(it.get("slug") or ""))[:120],
        brand=", ".join(clean_text(b.get("name")) for b in (it.get("brands") or [])[:3]) or brand,
        tags=[t for t in tags if 0 < len(t) <= 60][:40], list=regular if regular > price else None, attr=attributes,
        barcode=barcode or None,
    )


STORES = [
    WooStore("firstprice", "פירסט פרייס", "https://www.firstprice.co.il"),
    WooStore("shukhashmal", "שוק החשמל", "https://www.shukhashmal.co.il"),
    WooStore("bestelectric", "בסט אלקטריק", "https://www.best-electric.co.il"),
    WooStore("topdeal", "טופדיל", "https://www.topdeal.co.il"),
    WooStore("fujicom", "פוג'יקום", "https://www.fujicom.co.il"),
    WooStore("miele", "Miele", "https://www.miele.co.il"),
    WooStore("tadiran", "תדיראן", "https://www.tadiran-group.co.il"),
]
