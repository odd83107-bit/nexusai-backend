# -*- coding: utf-8 -*-
"""Live-fare layer: shared types and the adapter interface (design: research/verticals/flights-live.md, section 6).

Nothing in this file touches the network. The ONLY module that opens a connection is travel/live/http.py.
"""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


def utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


@dataclass(frozen=True)
class FareQuery:
    origin: str                      # IATA city/airport code
    destination: str
    depart: _dt.date
    return_date: Optional[_dt.date] = None
    adults: int = 1
    children: int = 0
    infants: int = 0
    direct_only: bool = False
    cabin: str = ""                  # "" / economy / premium / business / first

    def key(self) -> tuple:
        return (self.origin, self.destination, self.depart, self.return_date, self.adults, self.children, self.infants,
                self.cabin)

    @property
    def premium_cabin(self) -> bool:
        return self.cabin in ("premium", "business", "first")


@dataclass
class Leg:
    carrier: str                     # marketing airline IATA code, e.g. "6H"
    flight_numbers: List[str]        # normalised, e.g. ["6H745"]
    dep: Optional[str]               # local time, ISO "2027-01-15T08:00" (as the source gave it)
    arr: Optional[str]
    stops: int = 0
    operated_by: Optional[str] = None

    def date(self) -> str:
        return (self.dep or "")[:10]


@dataclass
class Itinerary:
    outbound: Leg
    inbound: Optional[Leg]
    price: float
    currency: str                    # as the source gave it
    price_basis: str                 # "total" (all passengers) | "per_adult"
    source: str                      # "israir" | "travelpayouts" | ...
    source_name: str
    is_live: bool
    fetched_at: _dt.datetime         # when WE asked the source
    booking_url: str
    baggage_included: Optional[bool] = None
    trolley_included: Optional[bool] = None
    seats_left: Optional[int] = None
    is_full: Optional[bool] = None
    max_age_hours: Optional[int] = None      # cached sources: how old the fare may be at the source
    extra: Dict[str, Any] = field(default_factory=dict)

    def flight_key(self) -> tuple:
        o = (self.outbound.carrier, tuple(self.outbound.flight_numbers), self.outbound.date())
        i = (self.inbound.carrier, tuple(self.inbound.flight_numbers), self.inbound.date()) if self.inbound else None
        return (o, i)


class FareAdapter:
    """One source. Subclasses set the attributes and implement covers() and fetch()."""
    name = "base"
    display_name = "base"
    env_switch = ""                  # environment variable that switches this source
    default_on = False               # True: ON unless env_switch is "0". False: OFF unless env_switch is "1".
    is_aggregator = False
    is_live = True
    needs_consent = False            # True: do not switch on before written consent (see README)
    cache_ttl_sec = 900
    max_per_minute = 6
    max_concurrent = 2               # calls in flight at the same moment, across all shoppers
    timeout_sec = 6.0
    cost_per_call = 0.0              # must be 0; an adapter with any other value is never loaded

    def enabled(self) -> bool:
        if os.environ.get("TRAVEL_LIVE", "").strip() == "0" or not self.env_switch:      # TRAVEL_LIVE=0: all off
            return False
        v = os.environ.get(self.env_switch, "").strip()
        return v != "0" if self.default_on else v == "1"

    def covers(self, q: Any) -> bool:
        raise NotImplementedError

    def fetch(self, q: Any, http: Callable[..., Any]) -> List[Any]:
        """ONE outgoing request through `http` (travel.live.http.request or a test double). Never books or holds."""
        raise NotImplementedError


def norm_flight(carrier: str, number: Any) -> str:
    c = (carrier or "").strip().upper()
    n = str(number or "").strip().upper().replace(" ", "")
    if n.startswith(c) and c:
        n = n[len(c):]
    n = n.lstrip("0") or "0"
    return c + n


@dataclass(frozen=True)
class StayQuery:
    place: str                       # english place name as in our places ("Eilat", "Tel Aviv", ...)
    check_in: _dt.date
    check_out: _dt.date
    adults: int = 2
    children: int = 0
    infants: int = 0
    rooms: int = 1
    boards: tuple = ()               # RO BB HB FB AI - sent to sources that can filter
    amenities: tuple = ()            # POOL GYM SPA BEACH

    def key(self) -> tuple:
        return (self.place, self.check_in, self.check_out, self.adults, self.children, self.infants, self.rooms,
                self.boards, self.amenities)


class ToolError(Exception):
    """The source answered, but said it cannot serve this query (not an outage: the breaker is not tripped)."""


def mcp_call(http: Callable[..., Any], url: str, tool: str, arguments: Dict[str, Any], timeout: float) -> Any:
    """ONE read-only MCP `tools/call` (stateless JSON-RPC over HTTPS). Returns the tool's structured result."""
    import json
    status, _h, text = http("POST", url, headers={"Accept": "application/json, text/event-stream"},
                            json_body={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": tool, "arguments": arguments}}, timeout=timeout)
    if status != 200:
        raise OSError("%s status %s" % (url, status))
    body = text.strip()
    if not body.startswith("{"):
        lines = [l[5:].strip() for l in body.splitlines() if l.startswith("data:")]
        if not lines:
            raise OSError("unreadable answer")
        body = lines[-1]
    msg = json.loads(body)
    res = msg.get("result")
    if not isinstance(res, dict) or res.get("isError"):
        raise ToolError(str(msg.get("error") or "tool error")[:200])
    if isinstance(res.get("structuredContent"), dict):
        return res["structuredContent"]
    for c in res.get("content") or []:
        if c.get("type") == "text":
            data = json.loads(c["text"])
            if isinstance(data, dict) and data.get("code") and data.get("message") and not any(
                    k in data for k in ("trips", "packages", "hotels")):
                raise OSError("source error: %s" % str(data.get("message"))[:120])   # e.g. the airline's backend gave 502
            return data
    return {}


def bazak_link(url: Any, own_suffix: str) -> str:
    """Accept only the vendor's short booking link or the brand's own site, over https."""
    from urllib.parse import urlparse
    u = urlparse(str(url or ""))
    host = (u.hostname or "").lower()
    ok = host == "link.bazak.ai" or host == own_suffix or host.endswith("." + own_suffix)
    return str(url) if u.scheme == "https" and ok else ""
