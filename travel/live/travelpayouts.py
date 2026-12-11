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

import json
import os
import re
from typing import Any, Callable, List
from urllib.parse import urlencode

from ..links import travelpayouts_marker
from .base import FareAdapter, FareQuery, Itinerary, Leg, norm_flight, utcnow

ENDPOINT = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


def _parse(text: str, q: FareQuery) -> List[Itinerary]:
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
        if price <= 0 or not link.startswith("/") or dep[:10] != q.depart.isoformat() or not cur:
            continue
        ob = Leg(airline, [norm_flight(airline, r.get("flight_number"))], dep[:16], None, int(r.get("transfers") or 0))
        ib = None
        if q.return_date:
            ret = str(r.get("return_at") or "")
            if ret[:10] != q.return_date.isoformat():
                continue
            ib = Leg(airline, [], ret[:16], None, int(r.get("return_transfers") or 0))
        sep = "&" if "?" in link else "?"
        extra = [("utm_source", "actolyx")] + ([("marker", marker)] if marker else [])
        out.append(Itinerary(ob, ib, price, cur, "per_adult", "travelpayouts", "Aviasales", False, now,
                             "https://www.aviasales.com" + link + sep + urlencode(extra), max_age_hours=48))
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
        return len(q.origin) == 3 and len(q.destination) == 3

    def fetch(self, q: FareQuery, http: Callable[..., Any]) -> List[Itinerary]:
        p = [("origin", q.origin), ("destination", q.destination), ("departure_at", q.depart.isoformat())]
        if q.return_date:
            p.append(("return_at", q.return_date.isoformat()))
        p += [("one_way", "false" if q.return_date else "true"), ("direct", "true" if q.direct_only else "false"),
              ("currency", "ils"), ("sorting", "price"), ("unique", "false"), ("limit", "30")]
        status, _h, text = http("GET", ENDPOINT + "?" + urlencode(p),
                                headers={"X-Access-Token": _token()},
                                timeout=self.timeout_sec)
        if status != 200:
            raise OSError("travelpayouts status %s" % status)
        return _parse(text, q)
