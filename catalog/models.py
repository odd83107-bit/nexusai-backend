from __future__ import annotations

import html
import re
from dataclasses import dataclass

_BIDI = re.compile(r"[‎‏‪-‮]")


# Shop-window shouting that stores put inside product names.
_PROMO = re.compile(r"\*[^*]{2,40}\*|במלאי\s*!*|חדש\s*!+|משלוח חינם!*|הובלה חינם!*|!{2,}")


def clean_text(text: str | None) -> str:
    text = html.unescape(html.unescape(text or ""))
    text = _PROMO.sub(" ", _BIDI.sub("", text)).replace("אינטש", "אינץ'")
    return re.sub(r"\s+", " ", text).strip(" -–|/")


@dataclass
class Product:
    store: str          # store key, e.g. "firstprice"
    store_name: str     # display name in Hebrew
    sku: str            # id inside the store
    title: str
    price: float        # ILS
    url: str
    image: str | None
    brand: str
    category: str       # store's own category path, " > " separated
    vertical: str       # our vertical, e.g. "electronics"
    in_stock: bool = True
    specs: str = ""   # extra text (tags, description) used only to read sizes such as litres
    attrs: str = ""   # fashion / sports only: JSON with what the store says beyond the title (see apparel_attrs)


APPAREL_VERTICALS = ("fashion", "sports")


def apparel_attrs(**facts) -> str:
    """The `attrs` text of a fashion / sports product. Crawlers pass the store's raw facts, the index interprets them:

    sku      the product's own SKU (often the manufacturer's style code)
    skus     distinct variant SKUs
    handle   the product's URL name
    brand    brand name as the store gives it
    tags     the store's tags (short ones)
    list     list price in ILS when it is higher than the price
    on       option names, e.g. ["Size", "צבע"]
    v        variants: [[option labels in the order of `on`], 1 in stock / 0 not, price in ILS]
    attr     attributes without per-variant stock: {"מידה": ["42", "43"], "צבע": ["שחור"]}
    """
    import json
    return json.dumps({k: v for k, v in facts.items() if v not in (None, "", [], {})}, ensure_ascii=False, separators=(",", ":"))
