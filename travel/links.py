# -*- coding: utf-8 -*-
"""Deep-link builders. No network: strings only.

VERIFICATION STATUS (read before trusting a format; honest, checked 2026-12-10):
  booking   PARTIAL  The official Booking.com Demand API docs show web URLs with aid, checkin, checkout, no_rooms,
            group_adults, selected_currency (https://developers.booking.com/demand/docs/accommodations/search-examples).
            The searchresults.html path, ss, group_children, age, lang, label are NOT in the docs we could read.
  expedia   PARTIAL  Expedia Group's Travel Redirect API doc shows a Hotel-Search link with startDate, endDate, adults,
            locale, currency (https://developers.expediagroup.com/travel-redirect-api/api/shopping-apis/lodging-listings).
            `destination`, children and the affiliate parameter are NOT documented there; we send children as below and
            use `camref` only when EXPEDIA_CAMREF is set; children=1_5,1_8 (room_age, comma) WAS verified in Chrome 11.12.2026 (4 travelers, ages 5 and 8 filled in) (owner: replace with the link your Expedia programme gives).
  aviasales PARTIAL  Travelpayouts says a Data API ticket "link" is appended to https://www.aviasales.com/ and turned into a
            partner link with their deep-link form (https://support.travelpayouts.com/hc/en-us/articles/203956163).
            The support site returned 403 to our reader, so the path pattern (/search/TLV1501SOF2201<adults>), the extra
            query parameters and `marker` are from the commonly used format, NOT verified. The tp.media redirect format is
            not used. The owner must test one link from the Travelpayouts account before trusting commission tracking.
            UPDATE 2026-12-10: a link generated in the owner's dashboard for /search/TLV2101ATH25011 redirects to
            https://www.aviasales.com/search/TLV2101ATH25011?marker=819940.<click id>-819940 - so `marker=<partner id>`
            is the real tracking parameter (ours is its base form, without the per-click id). The path pattern is still
            not checked by them (the generator accepts any address).
  agoda     UNVERIFIED  Only the 2017 Lite API sample (partnersearch.aspx with a hotel id) is documented; there is no
            documented city-search link. Builder exists but is OFF unless TRAVEL_ENABLE_UNVERIFIED=1.
  trip.com  LEFT OUT  City search needs Trip.com numeric city ids and no deep-link documentation was found.
  hotels.com LEFT OUT  No official format found.
  google flights/hotels, airline home pages: "compare" cards, not partners; Google's `q=` text search is unofficial.

CARD ORDER (no commission-based ordering, ever): cards are sorted alphabetically by provider id inside each group
(`providers` first, then `other`). Nothing here knows or uses commission rates.

Every link carries utm_source=actolyx (and utm_medium=travel). Partner identifiers come from environment variables;
absent -> plain link, no commission.
"""
from __future__ import annotations

import datetime as _dt
import os
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode

PRICE_NOTE = "המחיר נבדק באתר הספק"
UTM = [("utm_source", "actolyx"), ("utm_medium", "travel")]

VERIFICATION = {
    "aviasales": "partial", "booking": "partial", "expedia": "partial",
    "agoda": "unverified (off by default)", "trip.com": "left out", "hotels.com": "left out",
}


def _env(name: str) -> Optional[str]:
    v = (os.environ.get(name) or "").strip()
    return v or None


# The owner's Travelpayouts partner ID. Public (it appears in every partner link), so it may live in code.
# TRAVELPAYOUTS_MARKER overrides it; setting it to an empty string removes the marker (plain link, no commission).
DEFAULT_TRAVELPAYOUTS_MARKER = "819940"


def travelpayouts_marker() -> Optional[str]:
    return os.environ.get("TRAVELPAYOUTS_MARKER", DEFAULT_TRAVELPAYOUTS_MARKER).strip() or None


def _unverified_on() -> bool:
    return _env("TRAVEL_ENABLE_UNVERIFIED") == "1"


def _iso(d: Optional[_dt.date]) -> Optional[str]:
    return d.isoformat() if d else None


def _ages_for_hotels(s: Dict[str, Any]) -> List[int]:
    """Ages of all children for a stay: known ages, infants as 0, unknown ages as 8 (the shopper is asked)."""
    known = list(s["child_ages"])
    infants_in_ages = sum(1 for a in known if a < 2)
    ages = known + [0] * max(0, s["infants"] - infants_in_ages)
    ages += [8] * s["unknown_ages"]
    return ages


def _place_text(d: Dict[str, Any]) -> str:
    return d["search_name"]


def aviasales(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest or not dest.get("gateway") or not s.get("origin"):
        return None
    path = s["origin"]["code"]
    if s.get("depart"):
        path += s["depart"].strftime("%d%m")
    path += dest["gateway"]
    if s.get("ret") and not s.get("one_way"):
        path += s["ret"].strftime("%d%m")
    q: List = []
    if not s["children"] and not s["infants"]:
        path += str(min(max(s["adults"], 1), 9))
    else:
        q += [("adults", s["adults"]), ("children", s["children"]), ("infants", s["infants"])]
    q.append(("currency", "ILS"))
    if travelpayouts_marker():
        q.append(("marker", travelpayouts_marker()))
    url = "https://www.aviasales.com/search/%s?%s" % (path, urlencode(q + UTM))
    return _card("aviasales", "Aviasales", url, "מנוע חיפוש טיסות שמשווה הרבה מוכרים. כדאי לבדוק מה כלול (כבודה, בחירת מושב).",
                 bool(travelpayouts_marker()), "provider")


def booking(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest:
        return None
    q: List = [("ss", _place_text(dest))]
    if s.get("depart") and s.get("ret"):
        q += [("checkin", _iso(s["depart"])), ("checkout", _iso(s["ret"]))]
    q += [("group_adults", s["adults"]), ("no_rooms", s["rooms"])]
    ages = _ages_for_hotels(s)
    if ages:
        q.append(("group_children", len(ages)))
        q += [("age", a) for a in ages]
    q += [("selected_currency", "ILS"), ("lang", "he")]
    if _env("BOOKING_AID"):
        q.append(("aid", _env("BOOKING_AID")))
    if _env("BOOKING_LABEL"):
        q.append(("label", _env("BOOKING_LABEL")))
    url = "https://www.booking.com/searchresults.html?" + urlencode(q + UTM)
    return _card("booking", "Booking.com", url, "מבחר גדול של מלונות ודירות; לרוב יש הצעות עם ביטול חינם (לבדוק בכל הצעה).",
                 bool(_env("BOOKING_AID")), "provider")


def expedia(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest:
        return None
    q: List = [("destination", _place_text(dest))]
    if s.get("depart") and s.get("ret"):
        q += [("startDate", _iso(s["depart"])), ("endDate", _iso(s["ret"]))]
    q += [("adults", s["adults"]), ("rooms", s["rooms"]), ("currency", "ILS")]
    if _env("EXPEDIA_CAMREF"):
        q.append(("camref", _env("EXPEDIA_CAMREF")))
    note = ""
    ages = _ages_for_hotels(s)
    if ages:                                   # verified in a real browser 11.12.2026: children=1_5,1_8 = room 1, ages 5 and 8
        q.append(("children", ",".join("1_%d" % a for a in ages)))
        if s["unknown_ages"]:
            note = " גיל הילדים לא נאמר, הוצב 8; אפשר לתקן באתר."
    url = "https://www.expedia.com/Hotel-Search?" + urlencode(q + UTM)
    return _card("expedia", "Expedia", url, "מלונות וחבילות; כדאי להשוות מחיר כולל מיסים." + note,
                 bool(_env("EXPEDIA_CAMREF")), "provider")


def agoda(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest or not _unverified_on():
        return None
    q: List = [("textToSearch", _place_text(dest))]
    if s.get("depart") and s.get("ret"):
        q += [("checkIn", _iso(s["depart"])), ("checkOut", _iso(s["ret"]))]
    ages = _ages_for_hotels(s)
    q += [("rooms", s["rooms"]), ("adults", s["adults"]), ("children", len(ages)), ("currencyCode", "ILS"), ("locale", "he-il")]
    if _env("AGODA_CID"):
        q.append(("cid", _env("AGODA_CID")))
    url = "https://www.agoda.com/search?" + urlencode(q + UTM)
    return _card("agoda", "Agoda", url, "לרוב חזק במלונות באסיה ובמחירי מבצע.", bool(_env("AGODA_CID")), "provider")


def google_flights(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest or not dest.get("gateway") or not s.get("origin"):
        return None
    text = "Flights from %s to %s" % (s["origin"]["code"], dest["gateway"])
    if s.get("depart"):
        text += " on " + _iso(s["depart"])
    if s.get("ret") and not s.get("one_way"):
        text += " through " + _iso(s["ret"])
    url = "https://www.google.com/travel/flights?" + urlencode([("q", text), ("curr", "ILS"), ("hl", "he")] + UTM)
    return _card("google_flights", "Google Flights", url, "השוואת מחירים של גוגל, בלי קשר לעמלות שלנו.", False, "other")


def google_hotels(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dest = s.get("destination")
    if not dest:
        return None
    text = "hotels in " + _place_text(dest)
    if s.get("depart") and s.get("ret"):
        text += " %s to %s" % (_iso(s["depart"]), _iso(s["ret"]))
    url = "https://www.google.com/travel/search?" + urlencode([("q", text), ("curr", "ILS"), ("hl", "he")] + UTM)
    return _card("google_hotels", "Google Hotels", url, "השוואת מחירי מלונות של גוגל, בלי קשר לעמלות שלנו.", False, "other")


_AIRLINES = [("arkia", "ארקיע", "https://www.arkia.co.il"), ("elal", "אל על", "https://www.elal.com"),
             ("israir", "ישראייר", "https://www.israir.co.il")]


def airlines(s: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not s.get("origin") or s["origin"]["code"] not in ("TLV", "ETM", "HFA"):
        return []
    return [_card(i, n, u + "?" + urlencode(UTM), "בודקים גם ישירות אצל חברת התעופה, לפעמים כולל כבודה. החיפוש נעשה באתר שלהם.",
                  False, "other") for i, n, u in _AIRLINES]


def _card(pid: str, name: str, url: str, good_for: str, affiliate: bool, kind: str) -> Dict[str, Any]:
    return {"id": pid, "name": name, "url": url, "good_for": good_for, "price_note": PRICE_NOTE,
            "affiliate": affiliate, "kind": kind}


def build_cards(s: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Return {"providers": [...], "other": [...]}, each sorted alphabetically by id (fixed, not commission-based)."""
    prov: List[Optional[Dict[str, Any]]] = []
    other: List[Optional[Dict[str, Any]]] = []
    intent = s["intent"]
    if intent == "flight" or s.get("also_stay"):
        if intent == "flight":
            prov.append(aviasales(s))
            other.append(google_flights(s))
            other.append(kiwi(s))
            other.extend(airlines(s))
    if intent == "stay" or s.get("also_stay"):
        prov += [agoda(s), booking(s), expedia(s)]
        other.append(google_hotels(s))
    prov_c = sorted([c for c in prov if c], key=lambda c: c["id"])
    other_c = sorted([c for c in other if c], key=lambda c: c["id"])
    return {"providers": prov_c, "other": other_c}


# ---------------------------------------------------------------- partner links pasted by the owner
# Travelpayouts programs (Kiwi.com, car rental, transfers, eSIM, attractions) are linked ONLY with the partner link
# that the dashboard's "Generate links" produces. We do not know and do not guess the tp.media link format, so each
# link comes from the environment, exactly as generated, and a card exists only when its two variables are set:
#     TRAVEL_LINK_<KEY>_URL   the generated https link        TRAVEL_LINK_<KEY>_NAME   the provider's name as shown
# These links open the provider's general page; they are NOT prefilled with the route or dates.
# ORDER: fixed, as listed below - never by commission, and `extras` never changes the order of anything else.
_EXTRA_SLOTS = [("car", "השכרת רכב", "השכרת רכב ביעד. משווים תנאי ביטוח ודלק לפני שמזמינים."),
                ("transfer", "הסעה משדה התעופה", "הסעה מוזמנת מראש מהשדה למלון. כדאי להשוות למונית מקומית."),
                ("esim", "eSIM לחו\"ל", "חבילת גלישה לטלפון בלי להחליף כרטיס. לבדוק שהמכשיר תומך ב-eSIM."),
                ("attractions", "אטרקציות וכרטיסים", "כרטיסים לאטרקציות ולסיורים ביעד.")]


def _pasted(key: str) -> Optional[Dict[str, str]]:
    url, name = _env("TRAVEL_LINK_%s_URL" % key.upper()), _env("TRAVEL_LINK_%s_NAME" % key.upper())
    if not url or not name or not url.startswith("https://") or any(c in url for c in ' "<>\n'):
        return None
    return {"url": url, "name": name[:40]}


def kiwi(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Kiwi.com as a second flight seller: the owner's generated partner link (general page, not prefilled)."""
    p = _pasted("kiwi")
    if not p or not s.get("destination"):
        return None
    return _card("kiwi", p["name"], p["url"], "סוכנות שמחברת טיסות של חברות שונות. החיפוש נעשה באתר שלהם; לבדוק היטב מה כלול ומי אחראי לקונקשן.",
                 True, "other")


def build_extras(s: Dict[str, Any]) -> List[Dict[str, Any]]:
    """'עוד לנסיעה': optional add-ons for a trip abroad. Separate from the results; fixed order (see above)."""
    dest = s.get("destination")
    if not dest or dest.get("domestic"):
        return []
    out = []
    for key, title, line in _EXTRA_SLOTS:
        p = _pasted(key)
        if p:
            c = _card(key, p["name"], p["url"], line, True, "extra")
            c["title"] = title
            out.append(c)
    return out
