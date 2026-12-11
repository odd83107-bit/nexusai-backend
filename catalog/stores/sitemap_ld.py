"""Stores read from their own sitemap plus the product data embedded in each product page (schema.org JSON-LD).

For chains whose JSON interface refuses outside callers (403 on /graphql) but whose pages answer normally and
list every product in `sitemap.xml`. One request per product page, so it is slow on purpose: 0.8 s apart,
3,000 products take about 40 minutes. robots.txt is honoured (a disallowed URL is skipped). Pages without a
`Product` block (categories, articles) cost one request and are dropped. Three refusals in a row (403 / 429 /
challenge page) stop the crawl with `Blocked`, so the old rows are kept.

Price: `offers.price` (or `lowPrice`) in ILS — the VAT-included price the page shows the shopper. Delivery is not
part of it; each store file notes the terms seen on a product page. Left out: a known dummy price (`dummy_price`),
and — where the whole catalogue is held before it is yielded — a price far above everything else in its category
(`drop_outliers`). A page that shows "From X To Y" gets `attrs.range`, which `extras.Extra` drops as a "from" price.

Category: the pages draw their breadcrumb by script, so it is not in the page. It is taken from the product URL
when the shop puts the category path there (`url_category`), otherwise from the shop's own category pages listed
in the same sitemap (`listing_categories`: one request per category page, first page only, deepest categories
first; a product that no fetched category page links to has no category).

attrs (the keys the platform crawlers write, see ucp._furniture, plus type / seats / room / series — listed at
`furniture_facts`) — only where the page states them. Each store's `crawl` goes
through `extras.Extra`, which adds `attrs.barcode` when the SKU is a valid GTIN.

`one_per_title`: for shops that publish every configuration (colour) of a product as its own page under one name.
The crawl is held to the end; one row per name is kept (the first page — the base configuration), and a name whose
pages show different prices is left out, because the listing does not say which configuration costs what.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
import statistics
from dataclasses import dataclass
from typing import AsyncIterator, Iterable, Iterator
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from ..models import Product, clean_text
from .ucp import _DIM_NAMES, _DIMENSION, _MATERIAL, _MEASURE      # one reading of dimensions / material for every furniture store

DELAY = 0.8
MAX_ERRORS = 3
MAX_SITEMAPS = 60
MIN_PRICE = 3
SPECS_LENGTH = 500
FACTS_WINDOW = 6000             # characters of page text, from the product's name on, read for dimensions / material / colour
OUTLIER_FACTOR = 15             # a price this many times its category's median ...
OUTLIER_FLOOR = 20000           # ... and at least this high (ILS) is a placeholder, not a price
OUTLIER_MIN_GROUP = 8
_LD = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?([^<\]]+)", re.I)
_HREF = re.compile(r'href=["\']([^"\'#?]+)')
_RANGE = re.compile(r"From\s*([\d,]+(?:\.\d+)?)\s*₪\s*To\s*([\d,]+(?:\.\d+)?)\s*₪")
_COLOUR = re.compile(r"(?:צבע|גוון)\s*[:\-–]\s*([^\n.;|,]{2,30})")
_TAGS = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)


class Blocked(Exception):
    pass


def dummy_price(price: float) -> bool:
    """A known placeholder: all nines (9,999 / 99,999 / 999,999, with or without .99 or .90) or a million and more."""
    whole = str(int(price))
    return price >= 1_000_000 or (len(whole) >= 4 and set(whole) == {"9"})


def drop_outliers(products: Iterable[Product]) -> list[Product]:
    """The products without those priced far above everything else in their category."""
    products = list(products)
    groups: dict[str, list[float]] = {}
    for p in products:
        groups.setdefault(p.category, []).append(p.price)
    medians = {c: statistics.median(v) for c, v in groups.items() if len(v) >= OUTLIER_MIN_GROUP}
    return [p for p in products
            if not (p.category in medians and p.price >= OUTLIER_FLOOR and p.price > OUTLIER_FACTOR * medians[p.category])]


_TYPES = ("ספה פינתית", "ספה נפתחת", "ספת נוער", "ספה", "מערכת ישיבה", "סלון פינתי", "סלון", "כורסת טלוויזיה", "כורסת", "כורסא", "כורסה", "פינת איפור",
          "הדום", "פוף", "מיטת קומותיים", "מיטת נוער", "מיטת ילדים", "מיטת תינוק", "מיטת יחיד", "מיטה וחצי", "מיטה זוגית",
          "מיטה מתכווננת", "מיטה", "בסיס מיטה", "ראש מיטה", "מזרן", "מזרון", "שידת לילה", "שידת איפור", "שידת טלוויזיה", "שידה",
          "קומודה", "מזנון", "ויטרינה", "כוננית", "ספרייה", "כוורת", "ארון הזזה", "ארון בגדים", "ארון נעליים", "ארון אמבטיה",
          "ארון שירות", "ארון", "פינת אוכל", "שולחן אוכל", "שולחן סלון", "שולחן קפה", "שולחן צד", "שולחן כתיבה", "שולחן עבודה",
          "שולחן מחשב", "שולחן בר", "שולחן", "קונסולה", "כסא בר", "כיסא בר", "כסא משרדי", "כיסא משרדי", "כסא גיימינג", "כיסא גיימינג",
          "כסאות", "כיסאות", "כסא", "כיסא", "ספסל", "נדנדה", "ערסל", "מיטת שיזוף", "פינת ישיבה", "שמשיה", "שטיח", "מראה", "מנורת תליה", "מנורת תלייה",
          "מנורת שולחן", "מנורת עמידה", "מנורת קיר", "נברשת", "גוף תאורה", "מנורה", "וילון", "כרית", "שמיכה", "סט מצעים", "מצעים",
          "סדין", "ציפה", "ציפית", "מגבת", "אגרטל", "שעון", "תמונה", "מדף", "מתלה", "עמדת עבודה")
_ROOMS = (("סלון", r"סלון|ספה|ספות|כורס|מזנון|שולחן קפה|טלוויזיה"), ("חדר שינה", r"חדר(?:י)? שינה|מיטה|מזרן|מזרון|שידת לילה|מצעים"),
          ("פינת אוכל", r"פינ(?:ת|ות) אוכל|שולחן אוכל|סועדים"), ("מטבח", r"מטבח|כלי בישול"), ("ילדים ונוער", r"ילדים|נוער|תינוק"),
          ("משרד", r"משרד|כתיבה|מחשב|גיימינג"), ("גינה ומרפסת", r"גינה|גן\b|מרפסת|חוץ|שיזוף|נדנדה|ערסל"), ("אמבטיה", r"אמבט|מקלח|רחצה"),
          ("כניסה", r"כניסה|קונסולה|נעליים"))
_COLOURS = ("לבן", "שחור", "אפור כהה", "אפור בהיר", "אפור", "בז'", "בז׳", "קרם", "שמנת", "חום כהה", "חום בהיר", "חום", "כחול", "ירוק",
            "אדום", "כתום", "צהוב", "ורוד", "סגול", "טורקיז", "חרדל", "גרפיט", "מוקה", "קפוצ'ינו", "קפוצינו", "אבן", "אגוז", "אלון",
            "זהב", "כסוף", "כסף", "נחושת", "שמפניה", "בורדו", "תכלת", "אנתרציט", "שקוף", "טבעי", "סהרה", "לאטה", "פודרה", "קאמל")
_MATERIALS = ("עץ מלא", "עץ אלון", "עץ טיק", "עץ אורן", "עץ", "MDF", "מלמין", "פורמייקה", "פורניר", "מתכת", "ברזל", "אלומיניום",
              "נירוסטה", "זכוכית", "שיש", "אבן קרמית", "קרמיקה", "דמוי עור", "עור", "בד רחיץ", "קטיפה", "בוקלה", "קורדרוי", "פשתן",
              "בד", "ראטן", "פלסטיק", "במבוק", "כותנה", "ויסקו", "לטקס", "קפיצים", "ספוג")
_SEATS = ((r"דו[ -]?מושבי", 2), (r"תלת[ -]?מושבי", 3), (r"ארבע[ -]?מושבי", 4))
_COUNT = re.compile(r"(\d{1,2})\s*(מושבים|סועדים|כסאות|כיסאות|דלתות|מגירות)")
_SERIES = re.compile(r"(?:דגם|מודל|סדרת|קולקציית)\s*[-–:]?\s*[\"'״׳“”‘’]?([^\s\"'״׳“”‘’,|()]{2,25})")
_LATIN = re.compile(r"\b[A-Z][A-Za-z]{2,}(?:[ -][A-Z0-9][A-Za-z0-9]*)?\b")
_COUNT_KEYS = {"מושבים": "seats", "סועדים": "diners", "כסאות": "chairs", "כיסאות": "chairs", "דלתות": "doors", "מגירות": "drawers"}


def _word(word: str, text: str) -> bool:
    return re.search(r"(?<![א-ת])" + re.escape(word) + r"(?![א-ת])", text) is not None


def furniture_facts(title: str, text: str, sku: str = "", category: str = "") -> dict:
    """What a furniture row states beyond its name, only where the title, the category or `text` says so:

    sku       the store's article number
    type      kind of item as the title names it ("ספה פינתית", "ארון הזזה", "מזרן")
    dims      {"רוחב": 180, "עומק": 90, "גובה": 75} in cm
    size      "160x200" (mattress / bed size, table top)
    material  ["עץ מלא", "בד"]
    attr      {"צבע": ["אפור כהה"]}
    seats / diners / chairs / doors / drawers   numbers the title states
    room      "סלון", "חדר שינה", ...
    series    model or series name ("סנטוריני", "KIVIK")
    """
    facts: dict = {}
    if sku:
        facts["sku"] = sku[:60]
    found = [(m.start(), -len(t), t) for t in _TYPES for m in [re.search(r"(?<![א-ת])" + re.escape(t), title)] if m]
    if found:                                # the kind named first in the title; of two starting together, the longer
        kind = min(found)[2]
        facts["type"] = (kind.replace("מזרון", "מזרן").replace("כיסאות", "כסא").replace("כסאות", "כסא").replace("כיסא", "כסא")
                         .replace("כורסה", "כורסא").replace("כורסת", "כורסא") if kind != "כורסת טלוויזיה" else kind)
    dims: dict = {}
    for word, number, unit in _DIMENSION.findall(title + "\n" + text):
        value = float(number.replace(",", "."))
        unit = (unit or "").lower()
        if unit in ("מ\"מ", "מ''מ", "mm"):
            value /= 10
        elif unit in ("מטר", "מ'", "m"):
            value *= 100
        name = _DIM_NAMES.get(word.lower(), word)
        if 0 < value <= 1000 and name not in dims:
            dims[name] = round(value, 1)
    if dims:
        facts["dims"] = dims
    measure = _MEASURE.search(title) or _MEASURE.search(text)
    if measure:
        facts["size"] = "x".join(x.replace(",", ".") for x in measure.groups()[:3] if x)
    materials = [clean_text(m)[:60] for m in _MATERIAL.findall(text)]
    materials += [m for m in _MATERIALS if _word(m, title) and not any(m != o and m in o and _word(o, title) for o in _MATERIALS)]
    materials = list(dict.fromkeys(m for m in materials if m))[:6]
    if materials:
        facts["material"] = materials
    colours = [clean_text(c)[:30] for c in _COLOUR.findall(text)]
    colours += [c for c in _COLOURS if _word(c, title) and not any(c != o and c in o and _word(o, title) for o in _COLOURS)
                and not (c in ("אלון", "אגוז", "אבן") and not re.search(r"(?:גוון|צבע|גימור)\s+(?:\S+\s+)?" + c, title))]
    colours = list(dict.fromkeys(c for c in colours if c))[:6]
    if colours:
        facts["attr"] = {"צבע": colours}
    for pattern, n in _SEATS:
        if re.search(pattern, title):
            facts["seats"] = n
    for number, what in _COUNT.findall(title):
        facts.setdefault(_COUNT_KEYS[what], int(number))
    where = category + " " + title
    room = next((name for name, pattern in _ROOMS if re.search(pattern, category)), "") or \
        next((name for name, pattern in _ROOMS if re.search(pattern, where)), "")
    if room:
        facts["room"] = room
    series = _SERIES.search(title)
    latin = _LATIN.search(title)
    if series:
        facts["series"] = clean_text(series.group(1))
    elif latin and latin.group(0) not in ("LED", "MDF", "USB", "RGB", "NEW"):
        facts["series"] = latin.group(0)
    return facts


def _nodes(data) -> Iterator[dict]:
    if isinstance(data, list):
        for item in data:
            yield from _nodes(item)
    elif isinstance(data, dict):
        yield data
        yield from _nodes(data.get("@graph"))


def _is(node: dict, kind: str) -> bool:
    t = node.get("@type")
    return t == kind or (isinstance(t, list) and kind in t)


def read_page(body: str) -> tuple[dict | None, str]:
    """The page's schema.org Product (None when there is none) and its breadcrumb as 'a > b > c' when published."""
    product, crumbs = None, ""
    for raw in _LD.findall(body):
        try:
            data = json.loads(raw.strip(), strict=False)
        except ValueError:
            continue
        for node in _nodes(data):
            if _is(node, "Product") and product is None:
                product = node
            elif _is(node, "BreadcrumbList") and not crumbs:
                names = []
                for el in node.get("itemListElement") or []:
                    item = el.get("item") if isinstance(el, dict) else None
                    name = (el.get("name") if isinstance(el, dict) else None) or (item.get("name") if isinstance(item, dict) else None)
                    if name:
                        names.append(clean_text(str(name)))
                crumbs = " > ".join(names[1:-1] if len(names) > 2 else names[:1])    # without "home" and the product itself
    return product, crumbs


def _number(raw) -> float:
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return 0.0


def _offer(product: dict) -> tuple[float, str, bool]:
    """Price, currency and stock of a Product. `offers` may be one offer or a list (Yoast), and the price may sit in
    `price`, `lowPrice` or `priceSpecification` (one object or a list; the lowest positive one is the shopper's price)."""
    offers = product.get("offers")
    if isinstance(offers, dict) and isinstance(offers.get("offers"), list):      # AggregateOffer with its offers inside
        offers = offers["offers"] + [offers]
    offers = offers if isinstance(offers, list) else [offers] if isinstance(offers, dict) else []
    prices, currency, stock = [], "", []
    for offer in offers:
        if not isinstance(offer, dict):
            continue
        specs = offer.get("priceSpecification")
        specs = specs if isinstance(specs, list) else [specs] if isinstance(specs, dict) else []
        for source in [offer, *[x for x in specs if isinstance(x, dict)]]:
            value = _number(source.get("price") or source.get("lowPrice") or 0)
            if value > 0:
                prices.append(value)
                currency = currency or str(source.get("priceCurrency") or offer.get("priceCurrency") or "")
                break
        stock.append("OutOfStock" not in str(offer.get("availability") or ""))
    return (min(prices) if prices else 0.0), (currency or "ILS"), (any(stock) if stock else True)


def _path_category(path: str) -> str:
    """'/חדר-שינה/מצעים' -> 'חדר שינה > מצעים'."""
    return " > ".join(clean_text(part.replace("-", " ").replace("_", " ")) for part in unquote(path).strip("/").split("/") if part)


@dataclass(frozen=True)
class SitemapLdStore:
    KEY: str
    NAME: str
    base: str
    sitemap: str = "/sitemap.xml"
    skip: str = ""                    # regex of sitemap URLs that are certainly not product pages
    only: str = ""                    # regex a product URL must match (when the shop's product URLs have a clear shape)
    vertical: str = "furniture"
    url_category: bool = False        # the product URL carries its category path: /<category>/<sub>/<id>
    listing_categories: bool = False  # read the category of each product from the shop's category pages (needs `only`)
    max_listing_pages: int = 800
    one_per_title: bool = False       # see the module text
    max_products: int = 0             # stop after this many product pages (0: no limit); for a short trial run

    def parse(self, body: str, url: str, category: str = "") -> Product | None:
        product, crumbs = read_page(body)
        if not product:
            return None
        title = clean_text(str(product.get("name") or ""))
        price, currency, in_stock = _offer(product)
        if not title or price < MIN_PRICE or currency != "ILS" or dummy_price(price):
            return None
        image = product.get("image")
        if isinstance(image, list):
            image = image[0] if image else None
        if isinstance(image, dict):
            image = image.get("url")
        brand = product.get("brand")
        brand = brand.get("name") if isinstance(brand, dict) else brand if isinstance(brand, str) else ""
        description = clean_text(re.sub(r"<[^>]+>", " ", str(product.get("description") or "")))
        sku = str(product.get("sku") or product.get("mpn") or product.get("productID") or urlsplit(url).path.strip("/"))
        text = html.unescape(_TAGS.sub("\n", body))
        start = text.find(title[:40])
        window = re.sub(r"[ \t\r\f\v]+", " ", text[start:start + FACTS_WINDOW]) if start >= 0 else ""
        category = crumbs or (_path_category(urlsplit(url).path.rsplit("/", 1)[0]) if self.url_category else category)
        facts = furniture_facts(title, description + "\n" + window, clean_text(sku), category)
        span = _RANGE.search(re.sub(r"\s+", " ", window))
        if span:
            low, high = (float(x.replace(",", "")) for x in span.groups())
            if low != high:
                facts["range"] = [low, high]
        return Product(
            store=self.KEY, store_name=self.NAME, sku=sku, title=title, price=price, url=url,
            image=image if isinstance(image, str) and image.startswith("http") and "placeholder" not in image else None,
            brand=clean_text(str(brand or "")), category=category, vertical=self.vertical, in_stock=in_stock,
            specs=description[:SPECS_LENGTH],
            attrs=json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else "",
        )

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        from .konimbo import Robots       # the same robots.txt reader the Konimbo crawler uses
        robots = Robots()
        try:
            r = await client.get(self.base + "/robots.txt")
            if r.status_code == 200 and "<html" not in r.text[:500].lower():
                robots = Robots(r.text)
        except httpx.HTTPError:
            pass
        errors = 0

        async def fetch(url: str) -> str | None:
            nonlocal errors
            try:
                r = await client.get(url, timeout=40)
            except httpx.TooManyRedirects:       # one page redirecting in a circle: skip that page, keep the crawl
                await asyncio.sleep(DELAY)
                return None
            except httpx.TransportError:
                r = None
            await asyncio.sleep(DELAY)
            if r is not None and r.status_code == 200 and "Attention Required" not in r.text[:600]:
                errors = 0
                return r.text
            if r is None or r.status_code in (403, 429, 503) or r.status_code == 200:
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{self.KEY}: repeated refusals, stopping at {url}")
            return None

        def allowed(url: str) -> bool:
            path = urlsplit(url).path
            return path not in ("", "/") and robots.allowed(unquote(path)) and robots.allowed(path)

        maps, pages, seen_maps = [self.sitemap if self.sitemap.startswith("http") else self.base + self.sitemap], [], set()
        while maps and len(seen_maps) < MAX_SITEMAPS:
            m = maps.pop(0)
            if m in seen_maps:
                continue
            seen_maps.add(m)
            body = await fetch(m)
            if body is None:
                if not pages and not maps:
                    raise RuntimeError(f"{self.KEY}: sitemap {m} unavailable")
                continue
            for loc in _LOC.findall(body):
                loc = loc.strip().replace("&amp;", "&")
                (maps if loc.split("?")[0].endswith((".xml", ".xml.gz")) else pages).append(loc)
        pages = list(dict.fromkeys(pages))
        skip = re.compile(self.skip) if self.skip else None
        only = re.compile(self.only) if self.only else None

        def is_product(url: str) -> bool:
            return not (skip and skip.search(url)) and not (only and not only.search(unquote(url)))

        categories: dict[str, str] = {}              # product id (last part of its URL) -> its deepest category
        if self.listing_categories and only:
            listings = [u for u in pages if not is_product(u) and allowed(u)]
            listings.sort(key=lambda u: -urlsplit(u).path.count("/"))        # deepest first: the first one to name a product wins
            for url in listings[:self.max_listing_pages]:
                body = await fetch(url)
                if not body:
                    continue
                name = _path_category(urlsplit(url).path)
                for href in _HREF.findall(body):
                    link = unquote(urljoin(url, href))
                    last = link.rstrip("/").rsplit("/", 1)[-1]       # category pages link /<category>/<id>, the sitemap lists /<id>
                    if only.search(link) or only.search(f"{self.base}/{last}"):
                        categories.setdefault(last, name)

        held: dict[str, list[Product]] = {}
        seen: set[str] = set()
        fetched = 0
        for url in pages:
            if not is_product(url) or not allowed(url):
                continue
            if self.max_products and fetched >= self.max_products:
                break
            fetched += 1
            body = await fetch(url)
            p = self.parse(body, url, categories.get(unquote(url).rstrip("/").rsplit("/", 1)[-1], "")) if body else None
            if not p or p.sku in seen:
                continue
            seen.add(p.sku)
            if self.one_per_title:
                held.setdefault(p.title, []).append(p)
            else:
                yield p
        if self.one_per_title:
            rows = [group[0] for group in held.values() if len({p.price for p in group}) == 1]
            for p in drop_outliers(rows):
                yield p
