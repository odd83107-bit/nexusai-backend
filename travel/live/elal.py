# -*- coding: utf-8 -*-
"""El Al live fares. ON by default; TRAVEL_LIVE_ELAL=0 switches it off.

STATUS OF THE SOURCE (be clear-eyed): https://elal.bazak.ai/mcp answers without sign-in (tool searchFlights,
  readOnlyHint=true), but El Al does NOT publish it on its own site (no agent catalog in elal.com robots.txt, vendor
  documentation page 404 - research/verticals/flights-live.md, section 3). The vendor's terms
  (https://bazak.ai/terms-of-use, section 5) forbid automated access "without Bazak's prior written consent" and
  incorporating the Channel "into any other website or application".
OWNER'S DECISION (2026-12-10, typed by the owner in this project's travel session): switch on now, he accepts the
  risk; a consent email to El Al and Bazak goes out in parallel (travel/CONSENT_EMAILS.md). If they object:
  TRAVEL_LIVE_ELAL=0.
MANNERS: one read-only searchFlights call per shopper search, 15-minute cache, at most 6 calls a minute across all
  shoppers, 8 s timeout (the real call took 4.9 s), never a booking or hold.
VERIFIED against a real answer (tests/fixtures/elal_tlv_ath_recorded.sse, 2026-12-10). What came back: trips with
  carrier, flight numbers, local times, stops, totalPrice + currency (USD), observedAt, ONE bookingUrl for the whole
  search (vendor short link to elal.com). NOT in that answer: baggage, seats left (the schema has an optional
  per-leg fare.seatsLeft; it was absent) -> shown as unknown. Whether totalPrice covers all passengers was checked
  with one adult only; the schema says "What EL AL charges for the itinerary".
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .base import FareAdapter, FareQuery, Itinerary, Leg, ToolError, bazak_link, mcp_call, norm_flight, utcnow

ENDPOINT = "https://elal.bazak.ai/mcp"


def _leg(d: Any) -> Optional[Leg]:
    if not isinstance(d, dict) or not d.get("flightNumbers") or not d.get("departureTime"):
        return None
    carrier = str(d.get("carrier") or "LY").upper()
    nums = [norm_flight(str(n)[:2] if str(n)[:2].isalpha() else carrier, n) for n in d["flightNumbers"]]
    return Leg(carrier, nums, str(d["departureTime"])[:16], str(d.get("arrivalTime") or "")[:16] or None,
               int(d.get("stops") or 0), d.get("operatedBy"))


def _seats(*legs: Any) -> Optional[int]:
    vals = [l["fare"]["seatsLeft"] for l in legs if isinstance(l, dict) and isinstance(l.get("fare"), dict)
            and isinstance(l["fare"].get("seatsLeft"), int)]
    return min(vals) if vals else None


def parse(data: Any, q: FareQuery) -> List[Itinerary]:
    out: List[Itinerary] = []
    now = utcnow()
    url = bazak_link(data.get("bookingUrl") if isinstance(data, dict) else None, "elal.com")
    if not url:
        return out
    for r in data.get("trips") or []:
        try:
            ob, ib = _leg(r.get("outbound")), _leg(r.get("inbound"))
            price, cur = float(r["totalPrice"]), str(r["currency"]).upper()
        except (KeyError, TypeError, ValueError):
            continue                          # a trip without a total price is not shown
        if ob is None or price <= 0 or ob.date() != q.depart.isoformat():
            continue
        if q.return_date and (ib is None or ib.date() != q.return_date.isoformat()):
            continue
        out.append(Itinerary(ob, ib, price, cur, "total", "elal", "אל על", True, now, url,
                             seats_left=_seats(r.get("outbound"), r.get("inbound")),
                             extra={"observed_at": data.get("observedAt")}))
    return out


class ElAlAdapter(FareAdapter):
    name = "elal"
    display_name = "אל על"
    env_switch = "TRAVEL_LIVE_ELAL"
    default_on = True
    is_live = True
    cache_ttl_sec = 900
    max_per_minute = 6
    timeout_sec = 20.0               # measured: 4.9 s (Athens), 8.8 s (Rome). The page gets what arrived in time;
                                     # a slower answer still lands in the cache for the retry.

    def covers(self, q: FareQuery) -> bool:
        if q.premium_cabin:                       # the El Al tool has no cabin filter: its economy fares must not answer a business request
            return False
        return (q.origin == "TLV") != (q.destination == "TLV") and len(q.origin) == 3 and len(q.destination) == 3 \
            and "ETM" not in (q.origin, q.destination) and q.adults + q.children + q.infants <= 9

    def arguments(self, q: FareQuery) -> Dict[str, Any]:
        a = {"origin": q.origin, "destination": q.destination,
             "tripType": "round_trip" if q.return_date else "one_way", "departureDate": q.depart.isoformat(),
             "passengers": {"adults": q.adults, "children": q.children, "infants": q.infants}, "locale": "he"}
        if q.return_date:
            a["returnDate"] = q.return_date.isoformat()
        return a

    def fetch(self, q: FareQuery, http: Callable[..., Any]) -> List[Itinerary]:
        try:
            return parse(mcp_call(http, ENDPOINT, "searchFlights", self.arguments(q), self.timeout_sec), q)
        except ToolError:
            return []
