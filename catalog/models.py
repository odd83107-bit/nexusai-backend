from __future__ import annotations

import html
import re
from dataclasses import dataclass

_BIDI = re.compile(r"[‎‏‪-‮]")


def clean_text(text: str | None) -> str:
    return re.sub(r"\s+", " ", _BIDI.sub("", html.unescape(html.unescape(text or "")))).strip()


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
