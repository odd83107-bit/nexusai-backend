# -*- coding: utf-8 -*-
"""Israir live fares through the server Israir publishes itself. ON by default; TRAVEL_LIVE_ISRAIR=0 switches it off.

WHERE ISRAIR PUBLISHES IT (read 2026-12-10):
  * https://www.israir.co.il/robots.txt : "# Bazak connector catalog." / "Agentmap: https://www.israir.co.il/.well-known/ard.json"
    and "Content-Signal: search=yes, ai-input=yes, ai-train=no".
  * https://bazak.ai/israir/mcp/docs : "Public · no sign-in", endpoint https://israir.bazak.ai/mcp,
    tool searchFlights, annotated readOnlyHint=true.
WHAT THE TERMS SAY (https://bazak.ai/terms-of-use, section 5):
  * licence "for your lawful personal and internal business purposes";
  * may not "frame, mirror, or otherwise incorporate any part of the Channels into any other website or application";
  * may not "employ automated means (including spiders, robots, crawlers, scrapers, or data mining tools) to access
    or extract information from any Channel without Bazak's prior written consent";
  * the Channel "is not designed to neutrally compare the Brand Partner to alternatives".
OWNER'S DECISION (2026-12-10, typed by the owner in this project's travel session): switch on now, he accepts the
  terms risk after speaking with his lawyer; consent emails go out in parallel (travel/CONSENT_EMAILS.md); if Israir
  or Bazak object, set TRAVEL_LIVE_ISRAIR=0 (one setting, no code change).
MANNERS: one read-only searchFlights call per shopper search, 15-minute cache, at most 6 calls a minute across all
  shoppers, 6 s timeout, never a booking or hold. No caching lifetime is stated by the source; 15 min is our choice.
VERIFIED against a real answer (tests/fixtures/israir_tlv_etm_recorded.sse, 2026-12-10): request and response shape
  below. The booking link is the vendor's short link (https://link.bazak.ai/israir-...) to Israir's site; we do not
  alter it, so it carries no utm_source.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Callable, Dict, List, Optional

from .base import FareAdapter, FareQuery, Itinerary, Leg, ToolError, bazak_link, mcp_call, norm_flight, utcnow

ENDPOINT = "https://israir.bazak.ai/mcp"
# destination codes of searchFlights (tools/list, 2026-12-10)
DESTINATIONS = {"TIV", "SZG", "PRG", "BLQ", "VAR", "RVN", "BUD", "CFU", "VRN", "LJU", "VNO", "RHO", "PFO", "NYC", "BSL",
                "MUC", "BOJ", "BUS", "TBS", "ZNZ", "LON", "AGP", "LCA", "SOF", "BCN", "BAK", "TIA", "BER", "SKG", "DXB",
                "MAD", "ROM", "CTA", "PMO", "HER", "ATH", "BRI", "GNB", "NAP", "RAK", "ETM"}
_OUR_TO_ISRAIR = {"FCO": "ROM"}       # our gateway code -> the code Israir lists
_ROUNDTRIP_ORIGINS = {"TLV", "LON", "ETM"}   # "from any other origin, only one-way flights to TLV are sold"


def _code(c: str) -> str:
    return _OUR_TO_ISRAIR.get(c, c)


def _time(s: Any) -> Optional[str]:
    """'21/01/2027 06:30:00' -> '2027-01-21T06:30'."""
    try:
        return _dt.datetime.strptime(str(s), "%d/%m/%Y %H:%M:%S").strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def _leg(d: Any) -> Optional[Leg]:
    if not isinstance(d, dict) or not d.get("flightNumber") or not _time(d.get("departureTime")):
        return None
    carrier = str(d.get("carrier") or "6H").upper()
    return Leg(carrier, [norm_flight(carrier, d["flightNumber"])], _time(d["departureTime"]), _time(d.get("arrivalTime")),
               0, d.get("operatedBy"))


def parse(data: Any, q: FareQuery) -> List[Itinerary]:
    out: List[Itinerary] = []
    now = utcnow()
    for r in (data.get("packages") if isinstance(data, dict) else None) or []:
        try:
            fl = r["flights"]
            ob, ib = _leg(fl.get("outbound")), _leg(fl.get("return"))
            price, cur = float(r["totalPrice"]["value"]), str(r["totalPrice"]["currency"]).upper()
            url = bazak_link(r.get("bookingURL"), "israir.co.il")
        except (KeyError, TypeError, ValueError):
            continue
        if ob is None or price <= 0 or not url or ob.date() != q.depart.isoformat():
            continue                         # never show a fare without flight, price and the airline's booking link
        if q.return_date and (ib is None or ib.date() != q.return_date.isoformat()):
            continue
        legs = [x for x in (fl.get("outbound"), fl.get("return")) if isinstance(x, dict)]
        out.append(Itinerary(ob, ib, price, cur, "total", "israir", "ישראייר", True, now, url,
                             baggage_included=all(l.get("baggageIncluded") is True for l in legs),
                             trolley_included=all(l.get("trolleyIncluded") is True for l in legs),
                             is_full=any(l.get("isFlightFull") is True for l in legs),
                             extra={"cabin": r.get("classType")}))
    return out


class IsrairAdapter(FareAdapter):
    name = "israir"
    display_name = "ישראייר"
    env_switch = "TRAVEL_LIVE_ISRAIR"
    default_on = True
    is_live = True
    cache_ttl_sec = 900
    max_per_minute = 6
    timeout_sec = 15.0

    def covers(self, q: FareQuery) -> bool:
        o, d = _code(q.origin), _code(q.destination)
        if q.cabin == "first" or (q.premium_cabin and "ETM" in (o, d)):        # Israir has no first class; Eilat is economy only
            return False
        if q.adults > 7 or q.children > 3 or q.infants > 2 or q.infants > q.adults or q.adults + q.children + q.infants > 9:
            return False
        if o == "TLV":
            return d in DESTINATIONS and not (d == "GNB" and q.return_date)
        return d == "TLV" and o in DESTINATIONS and (q.return_date is None or o in _ROUNDTRIP_ORIGINS)

    def arguments(self, q: FareQuery) -> Dict[str, Any]:
        exact = {"departureDate": q.depart.isoformat()}
        if q.return_date:
            exact["returnDate"] = q.return_date.isoformat()
        a = {"origin": _code(q.origin), "destination": [_code(q.destination)], "oneWay": q.return_date is None,
             "exactSearch": exact, "adults": q.adults, "children": q.children, "infants": q.infants}
        cls = {"economy": "ECONOMY", "premium": "PREMIUM_ECONOMY", "business": "BUSINESS"}.get(q.cabin)
        if cls:
            a["classType"] = cls                       # the tool's documented filter: "only return flights in this cabin"
        return a

    def fetch(self, q: FareQuery, http: Callable[..., Any]) -> List[Itinerary]:
        try:
            return parse(mcp_call(http, ENDPOINT, "searchFlights", self.arguments(q), self.timeout_sec), q)
        except ToolError:
            return []
