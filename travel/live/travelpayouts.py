# -*- coding: utf-8 -*-
"""Travelpayouts (Aviasales) Data API - cached cheapest fares for the other airlines. Waits only for the token.

SWITCH: ON as soon as TRAVELPAYOUTS_TOKEN is set in the server's environment (the token is a SECRET: never in the
repository, never in a chat). Without the token it is off and nothing is called. TRAVEL_LIVE_TRAVELPAYOUTS=0
switches it off even with a token. The partner marker (public) defaults to the owner's ID, see travel/links.py.
Aviasales is an AGGREGATOR: showing its cached fares is the owner's decision (research/verticals/flights-live.md).

DOCUMENTATION (https://support.travelpayouts.com/hc/en-us/articles/203956163 "Aviasales Data API"):
  GET https://api.travelpayouts.com/aviasales/v3/prices_for_dates
      ?origin=&destination=&departure_at=YYYY-MM-DD&return_at=YYYY-MM-DD&one_way=&direct=&currency=&sorting=price
      &unique=false&limit=&page=      token in the X-Access-Token header.
  "Returns the cheapest tickets for specific dates found by Aviasales users in the last 48 hours";
  "It is not recommended that you use expired prices"; limit 600 requests/minute (we use 60).
  Response: {"success": true, "data": [{origin, destination, origin_airport, destination_airport, price, airline,
  flight_number, departure_at, return_at, transfers, return_transfers, duration, link}], "currency": "..."}.
HONEST STATUS: the support site answers 403 to our reader, so the request/response above were written from the
  documentation as quoted in our research reports and from memory of the article, and the test fixture is the
  documentation-style EXAMPLE, not a response recorded by us. It has never been called (needs the token).
  The price is for ONE adult (price_basis="per_adult"). No baggage, no seats. Only the outbound flight number is
  given, so a round trip carries one flight number. `currency=ils` support must be checked on the first real call.
LABEL: never "current": always "מחיר שנמצא ב-48 השעות האחרונות" + when we fetched it.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
from typing import Any, Callable, List, Optional
from urllib.parse import urlencode

from ..links import travelpayouts_marker
from .base import FareAdapter, FareQuery, Itinerary, Leg, norm_flight, utcnow

ENDPOINT = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


NEAR_DAYS = 3


def _day(v: Any) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _parse(text: str, q: FareQuery, tolerance: int = 0) -> List[Itinerary]:
    """tolerance 0: only the asked dates. tolerance N: fares within N days of the asked departure (and return);
    those whose dates differ are marked extra["near"] with the dates asked, so the page says "near dates"."""
    msg = json.loads(text)
    if not msg.get("success"):
        raise ValueError("travelpayouts: not success")
    cur = str(msg.get("currency") or "").upper()
    marker = travelpayouts_marker() or ""
    out: List[Itinerary] = []
    now = utcnow()
    for r in msg.get("data") or []:
        try:
            price, airline, link = float(r["price"]), str(r["airline"]).upper(), str(r["link"])
            dep = str(r["departure_at"])
        except (KeyError, TypeError, ValueError):
            continue
        dd = _day(dep)
        if price <= 0 or not link.startswith("/") or dd is None or abs((dd - q.depart).days) > tolerance or not cur:
            continue
        near = dd != q.depart
        ob = Leg(airline, [norm_flight(airline, r.get("flight_number"))], dep[:16], None, int(r.get("transfers") or 0))
        ib = None
        if q.return_date:
            ret = str(r.get("return_at") or "")
            rd = _day(ret)
            if rd is None or abs((rd - q.return_date).days) > tolerance:
                continue
            near = near or rd != q.return_date
            ib = Leg(airline, [], ret[:16], None, int(r.get("return_transfers") or 0))
        elif r.get("return_at") and tolerance == 0:
            pass
        sep = "&" if "?" in link else "?"
        extra = [("utm_source", "actolyx")] + ([("marker", marker)] if marker else [])
        out.append(Itinerary(ob, ib, price, cur, "per_adult", "travelpayouts", "Aviasales", False, now,
                             "https://www.aviasales.com" + link + sep + urlencode(extra), max_age_hours=48,
                             extra={"near": near, "asked_depart": q.depart.isoformat(),
                                    "asked_return": q.return_date.isoformat() if q.return_date else None}))
    return out


def _token() -> str:
    """The token as pasted, minus anything a paste can add (direction marks, spaces, quotes): letters and digits only."""
    return re.sub(r"[^A-Za-z0-9]", "", os.environ.get("TRAVELPAYOUTS_TOKEN") or "")


class TravelpayoutsAdapter(FareAdapter):
    name = "travelpayouts"
    display_name = "Aviasales"
    env_switch = "TRAVEL_LIVE_TRAVELPAYOUTS"
    default_on = True                # ...but enabled() also requires the token
    is_aggregator = True
    is_live = False
    cache_ttl_sec = 6 * 3600
    max_per_minute = 60
    timeout_sec = 5.0

    def enabled(self) -> bool:
        return super().enabled() and bool(_token())

    def covers(self, q: FareQuery) -> bool:
        if q.premium_cabin:                       # cached cheapest fares are not cabin-specific
            return False
        return len(q.origin) == 3 and len(q.destination) == 3

    def _get(self, q: FareQuery, dep: str, ret: Optional[str], limit: int, http: Callable[..., Any]) -> str:
        p = [("origin", q.origin), ("destination", q.destination), ("departure_at", dep)]
        if ret:
            p.append(("return_at", ret))
        p += [("one_way", "false" if q.return_date else "true"), ("direct", "true" if q.direct_only else "false"),
              ("currency", "ils"), ("sorting", "price"), ("unique", "false"), ("limit", str(limit))]
        status, _h, text = http("GET", ENDPOINT + "?" + urlencode(p),
                                headers={"X-Access-Token": _token()},
                                timeout=self.timeout_sec)
        if status != 200:
            raise OSError("travelpayouts status %s" % status)
        return text

    def fetch(self, q: FareQuery, http: Callable[..., Any]) -> List[Itinerary]:
        out = _parse(self._get(q, q.depart.isoformat(), q.return_date.isoformat() if q.return_date else None, 30, http), q)
        if out:
            return out
        # nothing cached for the exact pair: ask the same free API for the month (departure_at / return_at = YYYY-MM)
        # and keep fares within NEAR_DAYS of the asked dates, marked as "near dates" (never shown as the asked dates)
        text = self._get(q, q.depart.strftime("%Y-%m"), q.return_date.strftime("%Y-%m") if q.return_date else None, 100, http)
        near = _parse(text, q, NEAR_DAYS)
        near.sort(key=lambda it: (it.price, it.outbound.dep or ""))
        return near[:10]
