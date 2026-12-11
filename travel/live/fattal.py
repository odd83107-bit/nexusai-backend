# -*- coding: utf-8 -*-
"""Fattal hotels (Leonardo, Herods, U, NYX, ...) live prices. ON by default; TRAVEL_LIVE_FATTAL=0 switches it off.

SOURCE: https://fattal.bazak.ai/mcp, tool searchHotels (readOnlyHint=true), answers without sign-in. Fattal's own
  site loads the same vendor's assistant and publishes llms.txt (research/verticals/hotels-live.md, section 3).
  The tool says: "All prices are in ILS. Every price is a starting-from price, not a final quote."
TERMS: the same vendor terms as Israir (https://bazak.ai/terms-of-use, section 5): no automated access "without
  Bazak's prior written consent", no incorporating the Channel "into any other website or application".
OWNER'S DECISION (2026-12-10, typed by the owner in this project's travel session): switch on now, he accepts the
  risk; consent email in parallel (travel/CONSENT_EMAILS.md). If they object: TRAVEL_LIVE_FATTAL=0.
MANNERS: one read-only searchHotels call per shopper search, 15-minute cache, at most 6 calls a minute across all
  shoppers, 6 s timeout, never a booking.
VERIFIED against a real answer (tests/fixtures/fattal_eilat_recorded.sse, 2026-12-10): per hotel - name, brand,
  city, rating, available / unavailabilityReason; per booking option - total "website" price for the whole stay,
  club price, base price, nights, rooms with deals, board, rooms left, free-cancellation date, payment terms,
  booking link (vendor short link to Fattal's site).
We show the public website price (never the club price as the headline) and always as "החל מ-".
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

from .base import FareAdapter, StayQuery, ToolError, bazak_link, mcp_call, utcnow

ENDPOINT = "https://fattal.bazak.ai/mcp"
# our place name (places.py english name) -> Fattal destination names (enum of searchHotels, 2026-12-10)
PLACES = {"Eilat": ["Eilat"], "Tel Aviv": ["Tel Aviv"], "Jerusalem": ["Jerusalem"], "Haifa": ["Haifa"],
          "Dead Sea": ["Dead Sea"], "Tiberias": ["Tiberias"], "Netanya": ["Netanya"], "Herzliya": ["Herzliya"],
          "Ashdod": ["Ashdod"], "Rehovot": ["Rehovot"], "Safed": ["Zefat"], "Mitzpe Ramon": ["Negev"], "Northern District, Israel": ["Tiberias", "Zefat", "Haifa"],
          "Southern District, Israel": ["Negev"], "Paris": ["Paris"], "Prague": ["Prague"], "Barcelona": ["Barcelona"],
          "Venice": ["Venice"], "Rome": ["Rome"], "Warsaw": ["Warsaw"], "Krakow": ["Krakow"], "Zurich": ["Zurich"],
          "Amsterdam": ["Amsterdam"], "Berlin": ["Berlin"], "London": ["London"], "Munich": ["Munich"],
          "Frankfurt": ["Frankfurt"], "Vienna": ["Vienna"], "Lisbon": ["Lisbon"], "Budapest": ["Budapest"],
          "Bucharest": ["Bucharest"], "Madrid": ["Madrid"], "Milan": ["Milan"]}
BOARD_HE = {"RO": "לינה בלבד", "BB": "לינה וארוחת בוקר", "HB": "חצי פנסיון", "FB": "פנסיון מלא", "AI": "הכל כלול"}
PAYMENT_HE = {"PAY_AT_HOTEL": "תשלום במלון", "PAY_ON_BOOKING": "תשלום בהזמנה"}


def _cheapest_row(option: Dict[str, Any], price: float) -> Dict[str, Any]:
    """The public room/deal/board row that carries the headline price (single-room searches)."""
    best: Optional[Dict[str, Any]] = None
    for comp in option.get("compositions") or []:
        for room in comp.get("rooms") or []:
            if not room.get("available"):
                continue
            for deal in room.get("deals") or []:
                if deal.get("isPublic") is False:
                    continue
                for b in deal.get("boards") or []:
                    if b.get("isPublic") is False or not isinstance(b.get("price"), (int, float)):
                        continue
                    row = {"room_name": room.get("name"), "board": b.get("boardType"), "price": b["price"],
                           "free_cancel_until": b.get("freeCancelDate") or deal.get("freeCancelDate"),
                           "rooms_left": b.get("availableRooms") or deal.get("availableRooms"),
                           "payment": room.get("paymentTerms"), "deal": deal.get("dealType")}
                    if best is None or abs(row["price"] - price) < abs(best["price"] - price):
                        best = row
    return best or {}


_PET_RX = re.compile(r"[^.!?\n]{0,60}(?:חיות מחמד|חיית מחמד|כלבים|כלב|חתולים|בעלי חיים)[^.!?\n]{0,60}")


def _pets_mention(h: Dict[str, Any]) -> Optional[str]:
    """A sentence from the hotel's own texts that mentions pets (raw, uninterpreted), else None. The source has no
    structured pet policy; the recorded Eilat and Tel Aviv answers contain no such mention."""
    for key in ("description", "highlights", "dealDescriptions", "entertainmentEvents"):
        v = h.get(key)
        text = " . ".join(map(str, v)) if isinstance(v, list) else (json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else str(v or ""))
        m = _PET_RX.search(text)
        if m:
            return m.group(0).strip()[:140]
    return None


def parse(data: Any, q: StayQuery) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    now = utcnow()
    nights = (q.check_out - q.check_in).days
    for h in (data.get("hotels") if isinstance(data, dict) else None) or []:
        if not isinstance(h, dict) or not h.get("available"):
            continue
        for o in h.get("bookingOptions") or []:
            try:
                price = o["cheapestPublicPrice"].get("websitePrice")
                url = bazak_link(o.get("bookingUrl"), "fattal.co.il") or bazak_link(o.get("bookingUrl"), "leonardo-hotels.co.il")
                if not isinstance(price, (int, float)) or price <= 0 or not url or o.get("currency") != "ILS":
                    continue
                if o.get("checkIn") != q.check_in.isoformat() or o.get("checkOut") != q.check_out.isoformat():
                    continue
            except (KeyError, TypeError, AttributeError):
                continue
            row = _cheapest_row(o, price) if q.rooms == 1 else {}
            exact = row.get("price") == price
            out.append({
                "hotel_id": "fattal:" + str(h.get("hotelID")), "name": h.get("hotelName"), "brand": h.get("brandName"),
                "city": h.get("cityName"), "address": (h.get("address") or "").strip() or None,
                "rating": h.get("rating"), "image": (h.get("images") or [None])[0],
                "check_in": o["checkIn"], "check_out": o["checkOut"], "nights": nights,
                "price_total": float(price), "currency": "ILS", "price_per_night": round(price / max(nights, 1), 2),
                "price_kind": "from",                      # the source: "a starting-from price, not a final quote"
                "club_price": o["cheapestPublicPrice"].get("clubPrice"),
                "base_price": o["cheapestPublicPrice"].get("basePrice"),
                "room_name": row.get("room_name") if exact else None,
                "board": row.get("board") if exact else None,
                "board_he": BOARD_HE.get(row.get("board")) if exact else None,
                "free_cancel_until": row.get("free_cancel_until") if exact else None,
                "rooms_left": row.get("rooms_left") if exact else None,
                "payment_he": PAYMENT_HE.get(row.get("payment")) if exact else None,
                "pets_mention": _pets_mention(h),
                "source": "fattal", "source_name": "פתאל", "is_live": True, "fetched_at": now,
                "booking_url": url})
            break                                          # one (the first) booking option per hotel
    return out


class FattalAdapter(FareAdapter):
    name = "fattal"
    display_name = "פתאל"
    env_switch = "TRAVEL_LIVE_FATTAL"
    default_on = True
    is_live = True
    cache_ttl_sec = 900
    max_per_minute = 6
    timeout_sec = 25.0               # measured: Eilat 70 KB in 2.3 s, Tel Aviv 417 KB in 12.9 s

    def covers(self, q: StayQuery) -> bool:
        nights = (q.check_out - q.check_in).days
        return q.place in PLACES and 1 <= nights <= 30 and 1 <= q.rooms <= 4 and q.adults >= q.rooms

    def arguments(self, q: StayQuery) -> Dict[str, Any]:
        rooms = []
        for i in range(q.rooms):                           # adults spread evenly; children and infants in room 1
            r = {"adults": q.adults // q.rooms + (1 if i < q.adults % q.rooms else 0)}
            if i == 0 and q.children:
                r["children"] = q.children
            if i == 0 and q.infants:
                r["infants"] = q.infants
            rooms.append(r)
        a = {"destinations": PLACES[q.place], "checkIn": q.check_in.isoformat(),
             "checkOut": q.check_out.isoformat(), "rooms": rooms}
        if q.boards:
            a["boardTypes"] = list(q.boards)           # the tool filters: "hotels matching ANY of the board types"
        if q.amenities:
            a["amenities"] = list(q.amenities)         # "a hotel must have all of them"
        return a

    def fetch(self, q: StayQuery, http: Callable[..., Any]) -> List[Dict[str, Any]]:
        try:
            return parse(mcp_call(http, ENDPOINT, "searchHotels", self.arguments(q), self.timeout_sec), q)
        except ToolError:
            return []
