# -*- coding: utf-8 -*-
"""Flexible destination: "cheap flight to Europe in March" -> the cheapest cities for a month, from Aviasales' cache.

SOURCE (read by the owner's Chrome 11.12.2026 from https://support.travelpayouts.com/hc/en-us/articles/203956163):
  GET https://api.travelpayouts.com/aviasales/v3/prices_for_dates  with ONLY `origin` (no destination),
  departure_at=YYYY-MM, one_way=false|true, unique=true ("returning only unique routes, if only origin specified"),
  sorting=price, currency, limit (max 1000), token in X-Access-Token. "Cheapest tickets found by Aviasales users in the last
  48 hours". Limit 600 requests/minute (we make ONE request per search, cached 6 h per (origin, month, trip type)).
HONEST STATUS: written from that documentation; the fixture is a documentation-style example, NOT a recorded answer, and the
  endpoint has never been called by us (needs the server's token). Any failure -> no suggestions + an honest note.
We keep only European cities we know (travel.places.EUROPE), the 10 cheapest, each with a partner deep link.
"""
from __future__ import annotations

import datetime as _dt
import json
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlencode

from ..links import travelpayouts_marker
from ..places import CITY_BY_CODE, EUROPE
from .travelpayouts import ENDPOINT, _token, _day

LABEL = "מחיר שנמצא ב-48 השעות האחרונות; המחיר הסופי נקבע באתר Aviasales"


def parse(text: str, region: Optional[str], limit: int = 10) -> List[Dict[str, Any]]:
    msg = json.loads(text)
    if not msg.get("success"):
        raise ValueError("travelpayouts: not success")
    if str(msg.get("currency") or "").upper() != "ILS":
        raise ValueError("travelpayouts: prices are not in shekels")
    marker = travelpayouts_marker() or ""
    best: Dict[str, Dict[str, Any]] = {}
    for r in msg.get("data") or []:
        try:
            code, price, link = str(r["destination"]).upper(), float(r["price"]), str(r["link"])
            dep = _day(r["departure_at"])
        except (KeyError, TypeError, ValueError):
            continue
        city = CITY_BY_CODE.get(code)
        if not city or city["country"] == "IL" or price <= 0 or dep is None or not link.startswith("/"):
            continue
        if region == "europe" and city["country"] not in EUROPE:
            continue
        if code in best and best[code]["price_ils"] <= price:
            continue
        ret = _day(r.get("return_at")) if r.get("return_at") else None
        sep = "&" if "?" in link else "?"
        url = "https://www.aviasales.com" + link + sep + urlencode([("utm_source", "actolyx")] + ([("marker", marker)] if marker else []))
        best[code] = {"destination": city["name_he"], "code": code, "country": city["country"], "price_ils": int(round(price)),
                      "depart": dep.isoformat(), "return": ret.isoformat() if ret else None,
                      "airline": str(r.get("airline") or "").upper() or None, "stops": int(r.get("transfers") or 0),
                      "booking_url": url, "price_basis": "per_adult", "label": LABEL}
    out = sorted(best.values(), key=lambda x: (x["price_ils"], x["destination"]))[:limit]
    for x in out:
        x["query"] = "טיסה ל%s %s%s" % (x["destination"], _dm(x["depart"]), (" חזרה " + _dm(x["return"])) if x["return"] else " כיוון אחד")
    return out


def _dm(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return "%d.%d.%d" % (d.day, d.month, d.year)


def fetch(origin: str, month: str, one_way: bool, direct: bool, region: Optional[str], http: Callable[..., Any],
          timeout: float = 6.0) -> List[Dict[str, Any]]:
    p = [("origin", origin), ("departure_at", month), ("one_way", "true" if one_way else "false"), ("unique", "true"),
         ("sorting", "price"), ("currency", "ils"), ("direct", "true" if direct else "false"), ("limit", "200")]
    status, _h, text = http("GET", ENDPOINT + "?" + urlencode(p), headers={"X-Access-Token": _token()}, timeout=timeout)
    if status != 200:
        raise OSError("travelpayouts status %s" % status)
    return parse(text, region)


# ------------------------------------------------------------------ package: flight + hotel, same destination and month
def parse_fares(text: str, nights: Optional[int] = None) -> List[Dict[str, Any]]:
    """Round-trip fares to ONE destination for a month, cheapest first. `nights` filters the stay when the shopper said it;
    otherwise only stays of 2-14 nights count (a one-day trip is not a holiday package)."""
    msg = json.loads(text)
    if not msg.get("success"):
        raise ValueError("travelpayouts: not success")
    if str(msg.get("currency") or "").upper() != "ILS":
        raise ValueError("travelpayouts: prices are not in shekels")
    marker = travelpayouts_marker() or ""
    out: List[Dict[str, Any]] = []
    for r in msg.get("data") or []:
        try:
            price, link = float(r["price"]), str(r["link"])
            dep, ret = _day(r["departure_at"]), _day(r.get("return_at"))
        except (KeyError, TypeError, ValueError):
            continue
        if price <= 0 or dep is None or ret is None or not link.startswith("/"):
            continue
        n = (ret - dep).days
        if (nights is not None and n != nights) or (nights is None and not 2 <= n <= 14):
            continue
        sep = "&" if "?" in link else "?"
        url = "https://www.aviasales.com" + link + sep + urlencode([("utm_source", "actolyx")] + ([("marker", marker)] if marker else []))
        out.append({"price_ils": int(round(price)), "depart": dep.isoformat(), "return": ret.isoformat(), "nights": n,
                    "airline": str(r.get("airline") or "").upper() or None, "stops": int(r.get("transfers") or 0), "booking_url": url})
    out.sort(key=lambda x: (x["price_ils"], x["depart"]))
    return out


def fetch_fares(origin: str, dest: str, month: str, direct: bool, nights: Optional[int], http: Callable[..., Any],
                timeout: float = 6.0) -> List[Dict[str, Any]]:
    p = [("origin", origin), ("destination", dest), ("departure_at", month), ("one_way", "false"), ("unique", "false"),
         ("sorting", "price"), ("currency", "ils"), ("direct", "true" if direct else "false"), ("limit", "100")]
    status, _h, text = http("GET", ENDPOINT + "?" + urlencode(p), headers={"X-Access-Token": _token()}, timeout=timeout)
    if status != 200:
        raise OSError("travelpayouts status %s" % status)
    return parse_fares(text, nights)
