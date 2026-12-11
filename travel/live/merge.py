# -*- coding: utf-8 -*-
"""Merge itineraries from several sources and turn them into the JSON the page gets.

Same flight (marketing airline + flight numbers + local departure date, per direction) = ONE itinerary whose
`sellers` are sorted cheapest first (live beats cached at the same price). Itineraries are sorted by their cheapest
seller. Never by commission: nothing here knows commission rates.

Currency: the source's own price and currency are always shown. `price_ils` is filled when the price is already in
ILS, or when the owner set TRAVEL_FX_USD_ILS / TRAVEL_FX_EUR_ILS (then it is marked approximate). Without a rate,
prices in other currencies sort after ILS prices, by amount.
"""
from __future__ import annotations

import datetime as _dt
import os
from typing import Any, Dict, List, Optional

from .base import Itinerary, Leg

FINAL_PRICE_NOTE = "המחיר הסופי נקבע באתר הספק"


def _to_ils(price: float, cur: str) -> Optional[float]:
    if cur == "ILS":
        return price
    try:
        rate = float(os.environ.get("TRAVEL_FX_%s_ILS" % cur, ""))
    except ValueError:
        return None
    return float(round(price * rate)) if 1 < rate * 1.0 < 100 else None      # whole shekels: it is approximate


def age_text(mins: int) -> str:
    if mins < 1:
        return "נבדק עכשיו"
    if mins == 1:
        return "נבדק לפני דקה"
    return "נבדק לפני %d דקות" % mins if mins < 120 else "נבדק לפני %d שעות" % (mins // 60)


def age_label(it: Itinerary, now: _dt.datetime) -> str:
    when = age_text(max(0, int((now - it.fetched_at).total_seconds() // 60)))
    if it.is_live:
        return when
    return "מחיר שנמצא ב-%d השעות האחרונות (%s)" % (it.max_age_hours or 48, when)


def _leg(l: Optional[Leg]) -> Optional[Dict[str, Any]]:
    if l is None:
        return None
    return {"airline": l.carrier, "flight_numbers": l.flight_numbers, "dep": l.dep, "arr": l.arr, "stops": l.stops,
            "direct": l.stops == 0, "operated_by": l.operated_by}


def _dm(iso: Optional[str]) -> str:
    return "%d.%d" % (int(iso[8:10]), int(iso[5:7])) if iso else ""


def day_diff_text(days: int) -> str:
    """Whole days as people say them: 0 -> "באותו יום", 1 -> "יום אחד לפני", 2 -> "יומיים אחרי", 5 -> "5 ימים לפני"."""
    if days == 0:
        return "באותו יום"
    n, side = abs(days), "לפני" if days < 0 else "אחרי"
    return "%s %s" % ("יום אחד" if n == 1 else "יומיים" if n == 2 else "%d ימים" % n, side)


def date_diff_text(it: Itinerary) -> Optional[str]:
    """For a fare on neighbouring dates: the difference in words, for the outbound and the return separately."""
    if not it.extra.get("near"):
        return None
    def diff(a: Optional[str], b: Optional[str]) -> Optional[int]:
        if not a or not b:
            return None
        return (_dt.date.fromisoformat(a[:10]) - _dt.date.fromisoformat(b[:10])).days
    d_out = diff(it.outbound.date(), it.extra.get("asked_depart"))
    d_ret = diff(it.inbound.date() if it.inbound else None, it.extra.get("asked_return"))
    parts = []
    if d_out is not None:
        parts.append("יציאה: " + day_diff_text(d_out))
    if d_ret is not None:
        parts.append("חזרה: " + day_diff_text(d_ret))
    return "; ".join(parts) or None


def dates_label(it: Itinerary) -> Optional[str]:
    """For a fare found on neighbouring dates: say so plainly, with the actual dates and the asked ones."""
    if not it.extra.get("near"):
        return None
    got = _dm(it.outbound.date()) + ((" – " + _dm(it.inbound.date())) if it.inbound else "")
    asked = _dm(it.extra.get("asked_depart")) + ((" – " + _dm(it.extra.get("asked_return"))) if it.extra.get("asked_return") else "")
    return "תאריכים קרובים: %s (ביקשתם %s)" % (got, asked)


def _seller(it: Itinerary, now: _dt.datetime) -> Dict[str, Any]:
    ils = _to_ils(it.price, it.currency)
    return {"source": it.source, "name": it.source_name, "price": it.price, "currency": it.currency,
            "price_ils": ils, "name_he": it.source_name, "price_ils_approx": ils is not None and it.currency != "ILS",
            "price_basis": it.price_basis, "is_live": it.is_live,
            "fetched_at": it.fetched_at.isoformat(timespec="seconds"),
            "age_minutes": max(0, int((now - it.fetched_at).total_seconds() // 60)),
            "checked_label": age_label(it, now), "booking_url": it.booking_url,
            "baggage_included": it.baggage_included, "trolley_included": it.trolley_included,
            "seats_left": it.seats_left, "is_full": it.is_full,
            "near_dates": bool(it.extra.get("near")), "dates_label": dates_label(it),
            "date_diff_text": date_diff_text(it)}


def _sort_key(s: Dict[str, Any]):
    k = (0, s["price_ils"], not s["is_live"]) if s["price_ils"] is not None else (1, s["price"], not s["is_live"])
    return (1 if s.get("near_dates") else 0,) + k           # fares on the exact dates first, near dates after them


def merge(items: List[Itinerary], now: _dt.datetime, direct_only: bool = False, limit: int = 20) -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Itinerary]] = {}
    for it in items:
        key = it.flight_key()
        if not it.outbound.flight_numbers or (it.inbound is not None and not it.inbound.flight_numbers):
            key = key + (it.source, it.booking_url)       # flight not fully identified: never merged with another
        groups.setdefault(key, []).append(it)
    out = []
    for key, its in groups.items():
        sellers = sorted((_seller(i, now) for i in its), key=_sort_key)
        best = sellers[0]
        lead = next(i for i in its if i.source == best["source"])
        direct = lead.outbound.stops == 0 and (lead.inbound is None or lead.inbound.stops == 0)
        if direct_only and not direct:
            continue
        card = {"airline": lead.outbound.carrier, "outbound": _leg(lead.outbound), "inbound": _leg(lead.inbound),
                "direct": direct, "price_note": FINAL_PRICE_NOTE, "sellers": sellers}
        card.update({k: best[k] for k in ("price", "currency", "price_ils", "price_ils_approx", "price_basis", "source",
                                          "is_live", "fetched_at", "age_minutes", "checked_label", "booking_url",
                                          "baggage_included", "trolley_included", "seats_left", "is_full",
                                          "near_dates", "dates_label", "date_diff_text")})
        out.append(card)
    out.sort(key=_sort_key)
    return out[:limit]
