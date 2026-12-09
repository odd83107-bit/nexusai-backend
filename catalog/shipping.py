"""Delivery, instalments and pickup per store, from `shipping.json` (collected from each store's own pages).

Used to compare stores on the final price including delivery. Where a store does not publish
its delivery fee we say so instead of guessing; such a store is compared on product price alone.
"""
from __future__ import annotations

import json
import os

_PATH = os.path.join(os.path.dirname(__file__), "shipping.json")
try:
    with open(_PATH, encoding="utf-8") as fh:
        POLICIES: dict[str, dict] = json.load(fh)
except (OSError, ValueError):
    POLICIES = {}

LARGE_WORDS = ("מקרר", "מקפיא", "מכונת כביסה", "מייבש כביסה", "מדיח", "תנור", "כיריים", "מזגן", "טלוויזיה", "מסך טלוויזיה")
# Published fee steps that the flat JSON cannot express: (store, [(order below this amount, fee)])
_TIERS = {"bug": [(249, 29), (399, 19)]}
_TV_FEES = {"fujicom": (55, 149, 250)}      # up to 55 inch, fee below, fee above


def is_large(title: str) -> bool:
    return title.startswith(LARGE_WORDS)


def delivery(store: str, price: float, title: str, inches: float | None = None) -> tuple[float | None, str]:
    """(fee in ILS or None when the store does not publish it, short Hebrew text)."""
    p = POLICIES.get(store)
    if not p:
        return None, ""
    mode = p.get("free_shipping")
    if mode == "always":
        return 0.0, "משלוח חינם"
    if mode == "above_amount" and p.get("free_above_ils") is not None:
        if price >= p["free_above_ils"]:
            return 0.0, "משלוח חינם"
        for below, fee in _TIERS.get(store, []):
            if price < below:
                return float(fee), f"משלוח ₪{fee}"
    if store in _TV_FEES and inches and title.startswith(("טלוויזיה", "מסך")):
        limit, low, high = _TV_FEES[store]
        fee = low if inches <= limit else high
        return float(fee), f"משלוח ₪{fee}"
    fee = p.get("fee_large_ils") if is_large(title) else p.get("fee_small_ils")
    if fee is None:
        return None, "דמי משלוח נקבעים בקופה"
    return (0.0, "משלוח חינם") if fee == 0 else (float(fee), f"משלוח ₪{fee:,.0f}")


def instalments(store: str) -> int | None:
    return (POLICIES.get(store) or {}).get("max_instalments")


def pickup(store: str) -> bool | None:
    return (POLICIES.get(store) or {}).get("pickup")


def delivery_days(store: str) -> str:
    return (POLICIES.get(store) or {}).get("delivery_days_he") or ""
