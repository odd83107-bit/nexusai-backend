"""What every product of the newer verticals (everything except electronics, fashion and sports) gets on top of its platform crawler.

`Extra(store)` wraps a platform store (WooCommerce, UCP, Konimbo) and, for each product it yields:

- `attrs.barcode`: the product's GTIN (EAN-8, UPC-A, EAN-13 or GTIN-14) when the store's SKU - `attrs.sku`, or one of
  `attrs.skus` - is such a number with a correct check digit. This is the key for comparing the same item across
  stores; the raw SKU stays in `attrs.sku`.
- a product whose variations cost differently (WooCommerce `price_range`, kept as `attrs.range`) is left out: its listed
  price is a "from" price, not what the shopper pays for the size they want.
- placeholder prices are left out: a row priced 1 ILS or less, and a "nines" price (99,999, 59,999.9, 9,999) that is more
  than ten times the usual price of its category in that store.
- a store that sells several kinds of things is split by its own categories: `category_map.json` maps a text in the
  store's category path to our vertical (and type) per product, see `placed()`.
- pharma only: `attrs.reg`, the regulation class from `pharma_rules.classify` ("ok", "supplement", "otc", "device",
  "infant_formula", "treatment"). Owner's decision of 2026-12-10: prescription medicines and medical cannabis are
  left out (and adult products, which were never in scope); every other class is kept and marked, so a class can be
  reviewed or switched off in one place - `LEFT_OUT` below, or a filter on `attrs.reg`.
"""
from __future__ import annotations

import json
import os
import re
from typing import AsyncIterator

import httpx

from ..models import Product
from .pharma_rules import classify

CORE = ("electronics", "fashion", "sports")     # verticals whose rows are left exactly as their crawlers write them
LEFT_OUT = frozenset(("rx", "cannabis", "adult"))


def gtin(code) -> str:
    """The code when it is a GTIN with a correct check digit, else ""."""
    digits = str(code or "").strip()
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14) or len(set(digits)) == 1:
        return ""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return digits if (10 - total % 10) % 10 == int(digits[-1]) else ""


FLOOR = 1.0             # a row priced at this or less is a placeholder ("test product", "call for price")
DUMMY_TIMES = 10        # a nines price this many times the usual price of its category is a placeholder, not a price


def nines(price: float) -> bool:
    """99,999 / 59,999.9 / 9,999: the values shops type when they have no price."""
    whole = int(price)
    return whole >= 9999 and str(whole).endswith("9999")


def _median(values: list) -> float:
    ordered = sorted(values)
    return ordered[len(ordered) // 2] if ordered else 0.0


_SERVICE = re.compile(r"^(?:שירות(?:י)? )?(?:החלפת|תיקון|תיקוני|התקנת|אבחון|שחזור|פריצת|ניקוי מקצועי) ")
_SLOGAN = re.compile(r"משלוח (?:מהיר|חינם)|יבואן רשמי|אחריות יבואן|מבצע|במלאי|חדש(?:!|$)|sale", re.I)
_SPEC_ONLY = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)?\s*(?:w|v|mah|gb|tb|ליטר|וואט|אינץ)(?![A-Za-z])", re.I)


_TAIL = re.compile(r"^(?:תומך|תומכת|אחריות|משלוח|כולל משלוח|יבואן רשמי|במלאי)(?![א-ת])|תשלומים|ללא ריבית")


def main_title(title: str) -> str:
    """The title without trailing "| …" parts that are a spec fragment or a slogan, not the product's name:
    "שעון חכם Samsung Galaxy Watch 7 44mm ירוק | תומך Wi-Fi ו-Bluetooth" -> "שעון חכם Samsung Galaxy Watch 7 44mm ירוק".
    A part that names the model ("… | Apple AirTag (2nd generation)") is kept, and the first part is never dropped."""
    parts = [p.strip() for p in (title or "").split("|")]
    while len(parts) > 1 and (not parts[-1] or _TAIL.search(parts[-1])):
        parts.pop()
    return " | ".join(parts)


def not_a_product(title: str) -> str:
    """Why a row is not a product a shopper compares - "service", "slogan" - or "" when it is one.

    service: the title starts with a repair or installation ("החלפת סוללה Samsung Galaxy S20", "תיקון מחשב נייד").
    slogan:  the title is a shop-window phrase or a bare figure with at most one other word
             ("משלוח מהיר", "יבואן רשמי בראון", "120W"); a real name that merely contains such words is kept.
    """
    text = (title or "").strip()
    if re.fullmatch(r"(?:ב?[\w\"'׳״. -]{2,25}?\s+)?(?:עד \d+ תשלומים|\d+ תשלומים|בתשלומים)(?: ללא ריבית)?", text):
        return "slogan"                     # "בדינמיקה עד 24 תשלומים": a payment line, not a product
    if _SERVICE.match(text):
        return "service"
    words = lambda t: len(re.findall(r"[A-Za-zא-ת]{2,}", t))
    bare = _SPEC_ONLY.sub(" ", text)
    without = _SLOGAN.sub(" ", bare)
    if (without != bare and words(without) <= 1) or (bare != text and words(bare) == 0):
        return "slogan"
    return ""


def _load_map() -> dict:
    """`category_map.json`: {store key: [[text in the store's category path, our vertical or "-", type (optional)], ...]}.

    A store that sells several kinds of things is split by its own categories: the first rule whose text is found in
    the product's category path decides the product's vertical ("-" leaves the product out) and, when given, its
    type; a product no rule matches keeps the store's vertical; the text "*" matches every product (a last rule). "_public_ok" lists the stores whose products may be
    mapped into a vertical the public searches although the store itself is registered elsewhere.
    """
    try:
        with open(os.path.join(os.path.dirname(__file__), "category_map.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


CATEGORY_MAP = _load_map()
PUBLIC = ("electronics",)       # mapping a product into these needs the store in "_public_ok" (it becomes searchable at once)


def placed(key: str, home: str, category: str):
    """(vertical, type, dept) of a product of store `key` by its category path; vertical None = leave the product out.

    A rule is [text, vertical, type, dept]; the last two are optional. Vertical "=" keeps the product where its store
    is ("type only" tables: the rows stay searchable as they are and still get `attrs.type` / `attrs.dept`, so the day
    the dept's vertical opens only the table changes); "-" leaves the product out; "*" as text matches everything.
    """
    path = (category or "").lower()
    for rule in CATEGORY_MAP.get(key) or []:
        if len(rule) >= 2 and rule[0] and (rule[0] == "*" or rule[0].lower() in path):
            target = rule[1]
            kind = rule[2] if len(rule) > 2 else ""
            dept = rule[3] if len(rule) > 3 else ""
            if target == "-":
                return None, "", ""
            if target == "=":
                return home, kind, dept
            if target in PUBLIC and target != home and key not in (CATEGORY_MAP.get("_public_ok") or []):
                return home, "", ""
            return target, kind, dept
    return home, "", ""


def place_rows(key: str, rows: list) -> list:
    """The same split for rows already crawled (dicts with "vertical", "category", "attrs"), for the merge step:
    hand-written crawlers do not pass through `Extra`. Rows a rule leaves out are dropped; the rest are returned
    with their vertical (and `attrs.type`) set. A store without a map entry gets its rows back untouched."""
    if key not in CATEGORY_MAP:
        return rows
    kept = []
    for row in rows:
        vertical, kind, dept = placed(key, row.get("vertical") or "", row.get("category") or "")
        if vertical is None:
            continue
        row["vertical"] = vertical
        if kind or dept:
            try:
                facts = json.loads(row.get("attrs") or "{}")
            except ValueError:
                facts = {}
            if isinstance(facts, dict):
                if kind and not facts.get("type"):
                    facts["type"] = kind
                if dept:
                    facts["dept"] = dept
                row["attrs"] = json.dumps(facts, ensure_ascii=False, separators=(",", ":"))
        kept.append(row)
    return kept


class Extra:
    def __init__(self, store) -> None:
        self.inner = store
        self.KEY, self.NAME, self.vertical = store.KEY, store.NAME, store.vertical

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        usual: dict[str, list] = {}         # category -> prices seen, to judge a nines price against
        waiting: list[Product] = []         # nines prices met before their category had enough rows
        async for product in self._marked(client):
            if product.price <= FLOOR or not_a_product(product.title):
                continue
            seen = usual.setdefault(product.category, [])
            if nines(product.price):
                if len(seen) < 5:
                    waiting.append(product)
                elif product.price <= DUMMY_TIMES * _median(seen):
                    yield product
                continue
            seen.append(product.price)
            yield product
        everything = [p for prices in usual.values() for p in prices]
        for product in waiting:             # judged at the end; a crawl cut short simply leaves them out
            seen = usual.get(product.category) or []
            if product.price <= DUMMY_TIMES * _median(seen if len(seen) >= 5 else everything):
                yield product

    async def _marked(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        async for product in self.inner.crawl(client):
            try:
                facts = json.loads(product.attrs) if product.attrs else {}
            except ValueError:
                facts = {}
            if facts.get("range"):          # variations at different prices: the listed price is only a "from" price
                continue
            code = next((g for g in map(gtin, [facts.get("sku"), *(facts.get("skus") or [])]) if g), "")
            if code:
                facts["barcode"] = code
            vertical, kind_of_product, dept = placed(self.KEY, self.vertical, product.category)
            if vertical is None:
                continue
            product.vertical = vertical
            if kind_of_product and not facts.get("type"):
                facts["type"] = kind_of_product
            if dept:
                facts["dept"] = dept
            if vertical == "pharma":
                kind = classify(product.title, product.category)
                if kind in LEFT_OUT:
                    continue
                facts["reg"] = kind
            product.attrs = json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else ""
            yield product
