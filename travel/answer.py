# -*- coding: utf-8 -*-
"""Response schema of POST /travel/search.

{
  "type": "travel",
  "is_travel": bool,                 # false -> frontend runs the normal product search
  "status": "ready" | "needs_clarification" | "not_travel",
  "intent": "flight" | "stay" | "unknown",
  "understood": "טיסה | ...",         # one Hebrew line, what we understood
  "slots": {...},                    # public slots (dates ISO, places as {code,name_he,...})
  "defaults_used": ["adults", ...],  # what we assumed (show it, let the shopper correct)
  "question": str | null,            # at most ONE short Hebrew question
  "context": {...},                  # send back unchanged as `context` with the next message
  "providers": [card], "other": [card],     # fixed order, see links.py
  "extras": [card + "title"],        # "עוד לנסיעה" (car, transfer, eSIM, attractions): only trips abroad, only links
                                     # the owner pasted; separate row, never affects the order of anything
  "price_note": "המחיר נבדק באתר הספק",
  "disclosure": "קישורי שותפים: אנחנו עשויים לקבל עמלה, והסדר הקבוע אינו תלוי בה"
}
card = {"id","name","url","good_for","price_note","affiliate","kind"}
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, Optional

from .links import PRICE_NOTE, build_cards, build_extras
from .parser import parse

DISCLOSURE = "קישורי שותפים: אנחנו עשויים לקבל עמלה, והסדר הקבוע אינו תלוי בה"


_MONTH_HE = {1: "ינואר", 2: "פברואר", 3: "מרץ", 4: "אפריל", 5: "מאי", 6: "יוני", 7: "יולי", 8: "אוגוסט", 9: "ספטמבר", 10: "אוקטובר", 11: "נובמבר", 12: "דצמבר"}


def _place(p: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not p:
        return None
    return {"kind": p["kind"], "code": p["code"], "name_he": p["name_he"], "name_en": p["name_en"],
            "country_he": p["country_he"]}


def public_slots(s: Dict[str, Any]) -> Dict[str, Any]:
    iso = lambda d: d.isoformat() if d else None
    out = {
        "intent": s["intent"], "also_stay": s["also_stay"], "origin": _place(s.get("origin")),
        "destination": _place(s.get("destination")), "anywhere": bool(s.get("anywhere")), "anywhere_region": s.get("anywhere_region"),
        "depart": iso(s.get("depart")), "return": iso(s.get("ret")), "nights": s.get("nights"),
        "month": s.get("month"), "approx_dates": bool(s.get("approx")), "one_way": s["one_way"],
        "adults": s["adults"], "children": s["children"], "infants": s["infants"], "child_ages": s["child_ages"],
        "rooms": s["rooms"], "flexible": s["flexible"], "direct_only": s.get("direct_only"),
        "cheapest": True, "cheapest_said": bool(s.get("cheapest_said")), "budget": s.get("budget"),
        "cabin": s.get("cabin"), "extra_places": s.get("extra_places") or [],
        "boards": s.get("boards") or [], "amenities": s.get("amenities") or [], "requests": s.get("requests") or [], "intent_assumed": bool(s.get("intent_assumed")),
        "ski": bool(s.get("ski")), "baggage": s.get("baggage"), "max_stops": s.get("max_stops"), "lodging_type": s.get("lodging_type"),
        "same_day": bool(s.get("same_day")), "people_total_only": s.get("people_total_only"),
    }
    if s.get("holiday"):
        from .hebcal import HOLIDAY_HE
        out["holiday_he"] = s.get("holiday_label") or HOLIDAY_HE.get(s["holiday"])
        out["holiday_range"] = s.get("holiday_range")
    out["heb_dates"] = [h for h in (s.get("heb") or []) if h["iso"] in (iso(s.get("depart")), iso(s.get("ret")))]
    if s.get("window"):
        out["window"] = s["window"]
        out["window_start_used"] = bool(s.get("window_start_used"))
    out["time_out"], out["time_ret"] = s.get("time_out"), s.get("time_ret")
    if s.get("origin_note"):
        out["origin_note"] = s["origin_note"]
    return out


def _fd(d: Optional[str]) -> str:
    return "%s.%s.%s" % (d[8:10], d[5:7], d[:4]) if d else ""


CABIN_HE = {"business": "מחלקת עסקים", "premium": "פרימיום אקונומי", "first": "מחלקה ראשונה"}


def _fd_short(d: str) -> str:
    return "%d.%d.%s" % (int(d[8:10]), int(d[5:7]), d[:4])


def summary(sl: Dict[str, Any]) -> str:
    parts = []
    dest = sl["destination"]["name_he"] if sl["destination"] else (
        "יעד גמיש" + (" (אירופה)" if sl.get("anywhere_region") == "europe" else "") if sl.get("anywhere") else "?")
    d0 = sl["destination"]
    if sl["intent"] == "flight" and d0 and (d0["kind"] in ("region", "town") or d0.get("code") in ("TIB", "DSE", "JRS")):
        parts.append("טיסה: יעד לא נבחר (%s — אין שדה תעופה)" % d0["name_he"])      # never shown as a flight destination
    elif sl["intent"] == "flight":
        parts.append("%s: %s ← %s" % ("טיסה + מלון" if sl.get("also_stay") else "טיסה",
                                      sl["origin"]["name_he"] if sl["origin"] else "?", dest))
    else:
        parts.append("לינה: %s" % dest)
    if sl.get("anywhere") and not sl["destination"] and sl.get("month") and not sl["depart"]:
        y, mo = sl["month"].split("-")
        parts.append("חודש %s %s" % (_MONTH_HE[int(mo)], y))
    if sl["depart"]:
        parts.append(("יציאה " if sl["intent"] == "flight" else "כניסה ") + _fd(sl["depart"]))
    if sl["return"]:
        parts.append(("חזרה " if sl["intent"] == "flight" else "יציאה ") + _fd(sl["return"]))
    if sl.get("same_day"):
        parts.append("חזרה באותו יום")
    if sl["intent"] == "stay" and sl["nights"]:
        parts.append("לילה אחד" if sl["nights"] == 1 else "%d לילות" % sl["nights"])
    for h in sl.get("heb_dates") or []:                 # the person sees how the Hebrew date was converted
        parts.append("%s = %s" % (h["label"], _fd_short(h["iso"])))
    if sl.get("holiday_he"):
        r = sl.get("holiday_range")
        parts.append("%s: %s (תאריך משוער)" % (sl["holiday_he"], "%s–%s" % (_fd_short(r[0]), _fd_short(r[1])) if r else "ימי החג"))
    if sl["one_way"]:
        parts.append("כיוון אחד")
    pax = "%d מבוגרים" % sl["adults"] if sl["adults"] != 1 else "מבוגר 1"
    if sl["children"]:
        pax += ", ילד אחד" if sl["children"] == 1 else ", %d ילדים" % sl["children"]
    if sl["infants"]:
        pax += ", תינוק אחד" if sl["infants"] == 1 else ", %d תינוקות" % sl["infants"]
    if sl["child_ages"]:
        ages = sorted(sl["child_ages"])
        pax += " (בן %d)" % ages[0] if len(ages) == 1 else " (בני %s ו-%d)" % (", ".join(str(a) for a in ages[:-1]), ages[-1])
    parts.append(pax)
    if sl["intent"] == "flight" and sl.get("baggage"):
        parts.append("בלי מזוודה" if sl["baggage"] == "none" else "עם מזוודה")
    if sl["intent"] == "flight" and sl.get("max_stops"):
        parts.append("עד מעבר אחד" if sl["max_stops"] == 1 else "עד שני מעברים")
    if sl["intent"] == "stay" and sl["rooms"] > 1:
        parts.append("%d חדרים" % sl["rooms"])
    if sl["direct_only"] is True:
        parts.append("ישיר בלבד")
    if sl["intent"] == "flight" and sl.get("time_out"):
        parts.append("יציאה " + sl["time_out"]["label"])
    if sl["intent"] == "flight" and sl.get("time_ret"):
        parts.append("חזרה " + sl["time_ret"]["label"])
    if sl["intent"] == "flight" and sl.get("cabin") in CABIN_HE:
        parts.append(CABIN_HE[sl["cabin"]])
    if sl.get("cheapest_said"):
        parts.append("הכי זול (ממוין לפי מחיר)")
    from .places import AMENITY_HE, BOARD_HE
    for b in sl.get("boards") or []:
        parts.append(BOARD_HE[b])
    for a in sl.get("amenities") or []:
        parts.append(AMENITY_HE[a])
    if sl["budget"]:
        parts.append("תקציב %s %s" % (sl["budget"]["amount"], sl["budget"]["currency"]))
    return " | ".join(parts)


def answer(query: str, context: Optional[Dict[str, Any]] = None, today: Optional[_dt.date] = None) -> Dict[str, Any]:
    r = parse(query, context, today)
    if not r["is_travel"]:
        return {"type": "travel", "is_travel": False, "status": "not_travel", "intent": "unknown", "understood": "",
                "slots": {}, "defaults_used": [], "question": None, "context": {}, "providers": [], "other": [],
                "extras": [], "notes": [],
                "price_note": PRICE_NOTE, "disclosure": DISCLOSURE}
    if r.get("unsupported"):
        kind = r["unsupported"]
        text, card = {
            "train": ("אין לנו חיפוש רכבות. לוחות זמנים וכרטיסים אצל רכבת ישראל.", ("rail", "רכבת ישראל", "https://www.rail.co.il")),
            "bus": ("אין לנו חיפוש אוטובוסים. לוחות זמנים וכרטיסים אצל חברות האוטובוסים.", ("egged", "אגד", "https://www.egged.co.il")),
            "taxi": ("אין לנו חיפוש מוניות או הסעות מקומיות. אפשר לחפש טיסה או מלון.", None),
            "dayspa": ("אין לנו חיפוש ימי ספא או ימי כיף בלי לינה. אפשר לחפש מלון עם ספא (למשל \"מלון ספא בים המלח\").", None)}[kind]
        from .links import UTM, _card
        from urllib.parse import urlencode
        others = [_card(card[0], card[1], card[2] + "?" + urlencode(UTM), "האתר הרשמי; החיפוש וההזמנה נעשים שם.", False, "other")] if card else []
        return {"type": "travel", "is_travel": True, "status": "unsupported", "intent": "unknown", "understood": "",
                "slots": {}, "defaults_used": [], "question": None, "context": {}, "providers": [], "other": others,
                "extras": [], "notes": [text], "price_note": PRICE_NOTE, "disclosure": DISCLOSURE}
    s = r["slots"]
    sl = public_slots(s)
    cards = {"providers": [], "other": []}
    extras = build_extras(s) if (r["intent"] in ("flight", "stay") and not r["question"]) else []
    if s.get("destination") and r["intent"] in ("flight", "stay") and not (
            r["intent"] == "flight" and (s["destination"]["kind"] in ("region", "town")
                                         or s["destination"].get("code") in ("TIB", "DSE", "JRS"))):
        cards = build_cards(s)
    notes = []
    if sl.get("intent_assumed"):
        notes.append("הנחנו שאתם מחפשים טיסה. אם מלון או שניהם — כתבו זאת (למשל \"מלון בברלין\" או \"טיסה ומלון\").")
    who = "חברת התעופה" if r["intent"] == "flight" else "המלון"
    if sl.get("ski"):
        notes.append("ביקשתם חופשת סקי. אין לנו מידע על אתרי סקי, שלג או כרטיסי מעליות — מוצגים טיסות ומלונות ליעד שנבחר; כדאי לבדוק את מצב השלג והמעליות באתר האתר.")
    if r["intent"] == "flight" and sl.get("baggage") == "checked":
        notes.append("ביקשתם מזוודה. נסנן טיסות שהמחיר שלהן בלי מזוודה כשהמקור מציין זאת (ישראייר); באל על ובקישורים לא ידוע אם מזוודה כלולה — בדקו שם.")
    if r["intent"] == "flight" and sl.get("baggage") == "none":
        notes.append("ביקשתם בלי מזוודה. בכל כרטיס כתוב אם מזוודה כלולה במחיר; בישראייר המחיר הזול לרוב בלי כבודה.")
    if r["intent"] == "flight" and sl.get("max_stops"):
        notes.append("ביקשתם %s. נסנן טיסות עם יותר מעצירות כשהמקור מציין זאת; בקישורים לאתרים האחרים לא סיננו."
                     % ("עד מעבר אחד" if sl["max_stops"] == 1 else "עד שני מעברים"))
    if r["intent"] == "stay" and sl.get("lodging_type"):
        notes.append("ביקשתם %s. אין לנו חיפוש חי של צימרים, וילות ודירות — מה שמוצג הוא מלונות פתאל (אם יש באזור) והקישורים לאתרי ההזמנה, שם אפשר לבחור סוג מקום." % sl["lodging_type"])
    if sl.get("people_total_only") and sl["children"] == 0 and sl["infants"] == 0:
        notes.append("הנחנו ש-%d האנשים כולם מבוגרים. אם יש ילדים או תינוקות — כתבו כמה ובני כמה (המחיר משתנה לפי הגיל)." % sl["people_total_only"])
    if r["intent"] == "flight" and sl.get("cabin") in CABIN_HE:        # said at once, also while a question is still open
        notes.append("ביקשתם %s. נחפש רק בישראייר (אצלה אפשר לסנן לפי מחלקה); באל על ובקישורים לאתרים האחרים לא סיננו — צריך לבדוק שם בעצמכם."
                     % CABIN_HE[sl["cabin"]] if sl["cabin"] != "first" else
                     "ביקשתם מחלקה ראשונה. אין לנו מקור שמסנן לפי מחלקה זו — צריך לבדוק באתרי החברות.")
    from .parser import _REQUEST_HE
    for key in sl.get("requests") or []:
        if key == "pets":
            notes.append("ביקשתם להגיע עם בעל חיים. אין לנו מידע על הובלת בעל חיים בטיסה — כדאי לבדוק מול חברת התעופה לפני ההזמנה."
                         if r["intent"] == "flight" else
                         "ביקשתם להגיע עם בעל חיים. אין לנו מידע אם המלון מקבל בעלי חיים — כדאי לבדוק מול המלון לפני ההזמנה.")
        else:
            notes.append("ביקשתם %s. לא סיננו לפי זה ואין לנו מידע — כדאי לבדוק מול %s." % (_REQUEST_HE[key], who))
    if sl.get("extra_places"):
        notes.append("ביקשתם כמה יעדים. בשלב זה אנחנו מחפשים יעד אחד בכל חיפוש — חיפשנו את %s; את %s אפשר לחפש בנפרד."
                     % (sl["destination"]["name_he"] if sl["destination"] else "הראשון", " ו".join(sl["extra_places"])))
    return {"type": "travel", "is_travel": True, "notes": notes,
            "status": "needs_clarification" if r["question"] else "ready",
            "intent": r["intent"], "understood": summary(sl) if r["intent"] != "unknown" else "",
            "slots": sl, "defaults_used": r["defaults_used"], "question": r["question"], "context": r["context"],
            "providers": cards["providers"], "other": cards["other"], "extras": extras, "price_note": PRICE_NOTE,
            "disclosure": DISCLOSURE}
