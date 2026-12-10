"""What every product of the newer verticals (everything except electronics, fashion and sports) gets on top of its platform crawler.

`Extra(store)` wraps a platform store (WooCommerce, UCP, Konimbo) and, for each product it yields:

- `attrs.barcode`: the product's GTIN (EAN-8, UPC-A, EAN-13 or GTIN-14) when the store's SKU - `attrs.sku`, or one of
  `attrs.skus` - is such a number with a correct check digit. This is the key for comparing the same item across
  stores; the raw SKU stays in `attrs.sku`.
- a product whose variations cost differently (WooCommerce `price_range`, kept as `attrs.range`) is left out: its listed
  price is a "from" price, not what the shopper pays for the size they want.
- pharma only: `attrs.reg`, the regulation class from `pharma_rules.classify` ("ok", "supplement", "otc", "device",
  "infant_formula", "treatment"). Owner's decision of 2026-12-10: prescription medicines and medical cannabis are
  left out (and adult products, which were never in scope); every other class is kept and marked, so a class can be
  reviewed or switched off in one place - `LEFT_OUT` below, or a filter on `attrs.reg`.
"""
from __future__ import annotations

import json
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


class Extra:
    def __init__(self, store) -> None:
        self.inner = store
        self.KEY, self.NAME, self.vertical = store.KEY, store.NAME, store.vertical

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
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
            if self.vertical == "pharma":
                kind = classify(product.title, product.category)
                if kind in LEFT_OUT:
                    continue
                facts["reg"] = kind
            product.attrs = json.dumps(facts, ensure_ascii=False, separators=(",", ":")) if facts else ""
            yield product
