# -*- coding: utf-8 -*-
"""Rule-based request parser for Hebrew and English travel requests (no AI, no network).

parse(query, context=None, today=None) -> dict
  is_travel     False when the text looks like a product search (the frontend keeps using product search)
  intent        "flight" | "stay" | "unknown"
  slots         everything understood, defaults applied (defaults_used lists them)
  context       JSON-safe slots the shopper actually said; the frontend sends it back on the next turn
  question      ONE short Hebrew clarifying question, or None
Conventions (documented and tested):
  * "ל-5 לילות" -> 5 nights.  "ל-5 ימים" -> 5 days = 4 nights.  "אחרי שבוע / אחרי 10 ימים" -> return = depart + exactly that.
  * "בשבוע הבא" -> departure next Sunday (approximate).  "סוף השבוע" -> Thursday to Saturday (approximate).
  * "לא ישיר" -> direct_only False (connections are fine).  "ישיר" -> True.
  * A child under 2 is an infant.  Israeli origins other than Eilat/Haifa map to Tel Aviv (nearest airport).
"""
from __future__ import annotations

import datetime as _dt
import difflib
import re
from typing import Any, Dict, List, Optional, Tuple

from .commonwords import ENGLISH as _COMMON_EN, WORDS as _COMMON_HE
from .hebcal import (HEBREW_MONTH_HE, HOLIDAY_HE, chol_hamoed, gematria, holiday_dates, israel_today,
                     next_hebrew_date)
from .places import CITIES, COUNTRIES, REGIONS, TOWNS

# ---------------------------------------------------------------- normalisation

_NIQQUD = re.compile(r"[֑-ׇ]")
_QUOTES = re.compile(r"[\"'׳״`’‘“”]")
_FINAL = str.maketrans("ךםןףץ", "כמנפצ")


def _norm(s: str) -> str:
    s = _NIQQUD.sub("", s or "").lower()
    s = _QUOTES.sub("", s)
    s = s.replace("־", "-").replace("–", "-").replace("—", "-")
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = re.sub(r"(?<=[א-תa-z])\s*\+\s*(?=[א-תa-z])", " ו", s)          # "טיסה+מלון", "טיסה + מלון" (not "2+2")
    s = re.sub(r"([א-ת])-(?=\d)", r"\1 ", s)
    s = re.sub(r"[₪]\s*(\d+)", r"\1 ils ", s)
    s = re.sub(r"\$\s*(\d+)", r"\1 usd ", s)
    s = re.sub(r"€\s*(\d+)", r"\1 eur ", s)
    s = re.sub(r"(\d)\s*(?:₪|שח|שקלים|שקל|nis|ils)(?![א-תa-z])", r"\1 ils ", s)
    s = re.sub(r"(\d)\s*(?:דולרים|דולר|\$|usd|dollars?)(?![א-תa-z])", r"\1 usd ", s)
    s = re.sub(r"(\d)\s*(?:אירו|יורו|€|eur|euros?)(?![א-תa-z])", r"\1 eur ", s)
    s = re.sub(r"(?<![א-ת])([בלמוהש]?)באר[ -]שבע(?![א-ת])", r"\1בארשבע", s)
    s = re.sub(r"(?<![א-ת])([בלמוהש]?)קריי?ת[ -]שמונה(?![א-ת])", r"\1קרייתשמונה", s)
    return re.sub(r"\s+", " ", s).strip()


def _skeleton(s: str) -> str:
    s = _QUOTES.sub("", s.lower()).translate(_FINAL)
    s = re.sub(r"[וי\s\-]", "", s).translate(str.maketrans("טק", "תכ"))      # ט/ת and ק/כ sound alike
    return s[:-1] + "א" if s.endswith("ה") else s                              # a final ה / א are written both ways


def _clean_phrase(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[-,.;:!?()]", " ", _QUOTES.sub("", s.lower()))).strip()


# ---------------------------------------------------------------- place index

_PLACE: Dict[str, Dict[str, Any]] = {}
_SKEL: Dict[str, Optional[str]] = {}
_COUNTRY_HE = {c[0]: c[2] for c in COUNTRIES}
_COUNTRY_EN = {c[0]: c[1] for c in COUNTRIES}
CITY_BY_CODE: Dict[str, Dict[str, Any]] = {}
BY_REF: Dict[str, Dict[str, Any]] = {}


def _add(alias: str, entry: Dict[str, Any]) -> None:
    key = _clean_phrase(alias)
    if key:
        _PLACE.setdefault(key, entry)


for _code, _en, _he, _cc, _hea, _ena in CITIES:
    _e = {"ref": "city:" + _code, "kind": "city", "code": _code, "name_en": _en, "name_he": _he, "country": _cc,
          "country_he": _COUNTRY_HE.get(_cc, ""), "domestic": _cc == "IL", "gateway": _code,
          "search_name": _en.split(" (")[0]}
    CITY_BY_CODE[_code] = _e
    BY_REF[_e["ref"]] = _e
    for _a in [_he, _en] + list(_hea) + list(_ena):
        if _a.lower() not in ("nice", "split"):          # English words: only the Hebrew names (ניס, ספליט) count
            _add(_a, _e)
for _cc, _en, _he, _gw, _hea, _ena in COUNTRIES:
    if _cc == "IL":
        continue
    _e = {"ref": "country:" + _cc, "kind": "country", "code": _gw, "name_en": _en, "name_he": _he, "country": _cc,
          "country_he": _he, "domestic": False, "gateway": _gw, "gateway_name_he": CITY_BY_CODE[_gw]["name_he"],
          "search_name": _en}
    BY_REF[_e["ref"]] = _e
    for _a in [_he, _en] + list(_hea) + list(_ena):
        _add(_a, _e)
for _k, _en, _he, _hea, _ena in TOWNS:
    _e = {"ref": "town:" + _k, "kind": "town", "code": None, "name_en": _en, "name_he": _he, "country": "IL",
          "country_he": "ישראל", "domestic": True, "gateway": None, "search_name": _en + ", Israel"}
    BY_REF[_e["ref"]] = _e
    for _a in [_he, _en] + list(_hea) + list(_ena):
        _add(_a, _e)
for _k, _en, _he, _hea, _ena in REGIONS:
    _e = {"ref": "region:" + _k, "kind": "region", "code": None, "name_en": _en, "name_he": _he, "country": "IL",
          "country_he": "ישראל", "domestic": True, "gateway": None, "search_name": _en}
    BY_REF[_e["ref"]] = _e
    for _a in [_he] + list(_hea) + list(_ena):
        _add(_a, _e)
_cnt: Dict[str, List[str]] = {}
for _k2 in _PLACE:
    _cnt.setdefault(_skeleton(_k2), []).append(_k2)
for _s, _ks in _cnt.items():
    _SKEL[_s] = _ks[0] if len({id(_PLACE[k]) for k in _ks}) == 1 else None

# ---------------------------------------------------------------- vocabulary

_HE_NUM = {"אחד": 1, "אחת": 1, "שני": 2, "שניים": 2, "שתי": 2, "שתיים": 2, "שנים": 2, "שלושה": 3, "שלוש": 3,
           "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5, "שישה": 6, "שש": 6, "שבעה": 7, "שבע": 7,
           "שמונה": 8, "תשעה": 9, "תשע": 9, "עשרה": 10, "עשר": 10,
           "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10}
_NUM = r"(\d{1,3}|" + "|".join(sorted(_HE_NUM, key=len, reverse=True)) + r")"

_MON = {"ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3, "אפריל": 4, "מאי": 5, "יוני": 6, "יולי": 7,
        "אוגוסט": 8, "ספטמבר": 9, "אוקטובר": 10, "נובמבר": 11, "דצמבר": 12,
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
        "september": 9, "october": 10, "november": 11, "december": 12,
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sept": 9, "sep": 9,
        "oct": 10, "nov": 11, "dec": 12}
_MON_FULL = {k: v for k, v in _MON.items() if len(k) > 4 or k in ("מאי", "מרץ", "מרס")}
_MON_HE_NAMES = {1: "ינואר", 2: "פברואר", 3: "מרץ", 4: "אפריל", 5: "מאי", 6: "יוני", 7: "יולי",
                 8: "אוגוסט", 9: "ספטמבר", 10: "אוקטובר", 11: "נובמבר", 12: "דצמבר"}


def _alt(d) -> str:
    return "(" + "|".join(sorted(d, key=len, reverse=True)) + ")"


_MON_RE = r"(?<![א-תa-z])[בלמ]?" + _alt(_MON) + r"(?![א-תa-z])"
_MONF_RE = r"(?<![א-תa-z])[בלמ]?" + _alt(_MON_FULL) + r"(?![א-תa-z])"
_MON_EN_RE = r"(?<![a-z])" + _alt({k: 0 for k in _MON if re.match("[a-z]", k)}) + r"(?![a-z])"
_WD = {"ראשון": 6, "שני": 0, "שלישי": 1, "רביעי": 2, "חמישי": 3, "שישי": 4, "שבת": 5,
       "sunday": 6, "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5}

# STRONG words claim a query for travel on their own. WEAK words ("כרטיס", "חדר", "טיול", "חבילה" ...) are everyday
# product words too ("כרטיס זיכרון", "ארון לחדר", "עגלת טיול", "חבילת גלישה"), so they count ONLY together with a
# travel signal: a strong word, a recognised place, or an open travel conversation (context from the last turn).
_FLIGHT_W = {"טיסה", "טיסות", "טיסת", "לטוס", "טסים", "flight", "flights", "fly", "flying", "airfare", "טיסתי"}
_FLIGHT_WEAK = {"כרטיס", "כרטיסים", "כרטיסי", "ticket", "tickets", "airline", "טס", "טסה"}
_STAY_W = {"מלון", "מלונות", "לינה", "ללון", "צימר", "צימרים", "אכסניה", "הוסטל", "hotel", "hotels", "hostel",
           "airbnb", "accommodation", "lodging", "bnb", "מלונית"}
_STAY_WEAK = {"דירה", "דירת", "וילה", "אירוח", "חדר", "חדרים", "לישון", "stay", "apartment", "resort", "room", "rooms",
              "villa", "בקתה", "יחידת"}
_BOTH_W = {"שניהם", "both", "חבילה", "חבילת", "package"}                      # all weak
_TRAVEL_W = {"חופשה", "חופשת", "נופש", "לנפוש", "לטייל", "vacation", "getaway", "לנסוע", "לברוח"}
_TRAVEL_WEAK = {"טיול", "טיולים", "נסיעה", "חופש", "trip", "travel", "holiday", "weekend"}
_PRODUCT_W = {"למכירה", "למכור", "נדלן", "משכנתא", "להשקעה", "נתב", "נתבים", "ראוטר", "שטיח", "וילון", "מנורה", "שידה", "כורסה", "דלת", "רהיט", "מדפסת", "router",
              "מזוודה", "מזוודות", "תיק", "תיקים", "מצלמה", "כרית", "מתאם", "מטען", "נעלי", "נעליים", "מקרר",
              "טלוויזיה", "טלויזיה", "מחשב", "אייפון", "סמסונג", "שואב", "מכונת", "ספה", "מיטה", "מזרן", "כיסא",
              "שולחן", "מדף", "אוזניות", "טלפון", "סלולרי", "מקלדת", "עכבר", "מסך", "לפטופ", "מזגן", "תנור",
              "מיקרוגל", "מכשיר", "שעון", "בגד", "בגדי", "חולצה", "חולצת", "מכנסיים", "שמלה", "מעיל", "מחצלת", "אוהל",
              "ילקוט", "luggage", "suitcase", "backpack", "camera", "adapter", "charger", "laptop", "phone",
              "tv", "fridge", "shoes", "sofa", "mattress", "headphones", "טאבלט", "משקפי", "מצלמות",
              "זיכרון", "sim", "סים", "אשראי", "מתנה", "טיסן", "טיסנים", "רחפן", "רחפנים", "מלונאית", "מלונאי", "עגלה",
              "עגלת", "מזוודת", "ארון", "כדור", "משחק", "ספר", "צעצוע", "gb", "ssd", "usb", "sd", "כבל", "מגבת",
              "מצעים", "סדין", "שמיכה", "כוס", "בקבוק", "drone", "card", "memory"}
_NOT_PLACE = {"כיוון", "הלוך", "חזרה", "וחזרה", "אחד", "אחת", "שבוע", "לילות", "ימים", "מבוגרים", "ילדים", "ילד",
              "תינוק", "חדר", "חדרים", "זוג", "לבד", "גמיש", "ישיר", "זול", "בבקשה", "תמצא", "מחפש", "רוצה", "אפשר",
              "ישירה", "הבא", "הקרוב", "מחר", "היום", "בחודש", "אחרי", "גמישים", "תאריכים", "משפחה", "ביזנס"}
# words that may surround an answer inside a travel conversation without making it a new search
_FILLER = {"מה", "ומה", "לגבי", "במקום", "תשנה", "תשני", "שנה", "תחליף", "תחליפי", "החלף", "תוסיף", "תוסיפי", "הוסף", "להוסיף",
           "וגם", "בנוסף", "אותו", "אותה", "זה", "זאת", "ככה", "אחר", "אחרת", "שונה", "משהו", "אוקיי", "אוקי", "סבבה", "בסדר",
           "עדיף", "נסה", "נסי", "תנסה", "תנסי", "שוב", "מחדש", "בלי", "ללא", "what", "about", "how", "instead", "change", "make",
           "same", "again", "also", "add", "plus", "ok", "okay", "מה אם", "נגיד", "למשל", "אפילו", "ממש", "תעשה", "תעשי",
           "אני", "אנחנו", "רוצה", "רוצים", "צריך", "צריכה", "בבקשה", "תודה", "אפשר", "יהיה", "יכול", "פחות", "יותר",
           "אני", "אנחנו", "רוצה", "רוצים", "צריך", "צריכים", "מחפש", "מחפשת", "מחפשים", "בבקשה", "תודה", "כן", "לא", "אולי",
           "רק", "גם", "עם", "בלי", "ללא", "אין", "יש", "של", "את", "או", "עד", "מ", "זה", "אז", "אפשר", "עדיף", "בערך",
           "סביב", "קונקשן", "קונקשנים", "עצירה", "עצירות", "ישיר", "ישירה", "ישירות", "כיוון", "הלוך", "חזור", "וחזור",
           "חזרה", "וחזרה", "בחזרה", "חוזרים", "חוזר", "יוצאים", "יוצא", "נכנסים", "זול", "הזול", "הכי", "זולה", "משתלם",
           "גמיש", "גמישים", "תאריכים", "תאריך", "ביזנס", "אקונומי", "פרימיום", "מחלקה", "ראשונה", "עסקים", "תקציב",
           "שקל", "שקלים", "ils", "usd", "eur", "דולר", "אירו", "ללילה", "לאדם", "בני", "בן", "בת", "בנות", "גיל", "גילאי",
           "חג", "לחג", "בחג", "סוף", "אמצע", "תחילת", "חודש", "בחודש", "שנה", "השנה", "הבא", "הבאה", "הקרוב", "יום",
           "ביום", "לילה", "לילות", "ימים", "שבוע", "שבועות", "שבועיים", "מבוגר", "מבוגרים", "ילד", "ילדים", "תינוק",
           "תינוקות", "אנשים", "נוסעים", "זוג", "משפחה", "לבד", "אחד", "אחת", "שם", "לשם", "מקום", "לכל", "בכל", "כל", "יעד",
           "yes", "no", "ok", "please", "i", "we", "want", "need", "to", "from", "in", "on", "at", "the", "a", "for", "and",
           "or", "with", "without", "only", "just", "return", "returning", "back", "direct", "nonstop", "stop", "stops",
           "one", "way", "round", "roundtrip", "cheap", "cheapest", "flexible", "business", "economy", "class", "night",
           "nights", "day", "days", "week", "weeks", "adult", "adults", "kid", "kids", "child", "children", "infant",
           "people", "persons", "of", "us", "me", "next", "this", "budget", "under", "max", "per", "aged", "age", "ages"}
NO_AIRPORT = {"TIB", "DSE", "JRS"}            # Israeli places that are cities in our list but have no airport of their own
_COMMON = set(_COMMON_HE.split()) | set(_COMMON_EN) | _FILLER | _NOT_PLACE
_TRANSPORT = {"רכבת", "רכבות", "train", "trains", "אוטובוס", "אוטובוסים", "bus", "buses", "מונית", "מוניות", "taxi"}
_TRANSPORT_KEY = {"רכבת": "train", "רכבות": "train", "train": "train", "trains": "train", "אוטובוס": "bus",
                  "אוטובוסים": "bus", "bus": "bus", "buses": "bus", "מונית": "taxi", "מוניות": "taxi", "taxi": "taxi"}
_PREFIX = "בלמוהש"


def _variants(tok: str):
    yield tok
    for n in (1, 2):
        if len(tok) - n >= 3 and all(c in _PREFIX for c in tok[:n]):
            yield tok[n:]


def _is_word(tok: str, vocab) -> bool:
    return any(v in vocab for v in _variants(tok))


def _close(a: str, b: str) -> bool:
    if len(a) == len(b):
        if sum(x != y for x, y in zip(a, b)) <= 1 or sorted(a) == sorted(b):
            return len(a) >= 4
    return len(a) >= 6 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def _fuzzy_word(tok: str, vocab: List[str]) -> bool:
    if len(tok) < 4 or tok.isdigit() or any(v in _PLACE for v in _variants(tok)):
        return False
    return any(_close(v, w) for v in _variants(tok) for w in vocab)


# ---------------------------------------------------------------- helpers

def _blank(text: str, s: int, e: int) -> str:
    return text[:s] + " " * (e - s) + text[e:]


def _num(s: str) -> int:
    return int(s) if s.isdigit() else _HE_NUM[s]


def _resolve(d: int, m: int, y: Optional[int], today: _dt.date) -> Optional[_dt.date]:
    try:
        if y is not None:
            return _dt.date(y + 2000 if y < 100 else y, m, d)
        c = _dt.date(today.year, m, d)
        return c if c >= today else _dt.date(today.year + 1, m, d)
    except ValueError:
        return None


def _next_weekday(today: _dt.date, wd: int, strictly_after: bool = True) -> _dt.date:
    delta = (wd - today.weekday()) % 7
    if delta == 0 and strictly_after:
        delta = 7
    return today + _dt.timedelta(days=delta)


_HOLIDAYS = {"פסח": "pesach", "passover": "pesach", "pesach": "pesach", "סוכות": "sukkot", "sukkot": "sukkot",
             "ראש השנה": "rosh", "rosh hashana": "rosh", "rosh hashanah": "rosh", "חנוכה": "hanukkah",
             "hanukkah": "hanukkah", "chanukah": "hanukkah", "פורים": "purim", "purim": "purim",
             "שבועות": "shavuot", "shavuot": "shavuot", "יום כיפור": "yomkippur", "יום הכיפורים": "yomkippur",
             "yom kippur": "yomkippur"}

# Hebrew months as people write them (quotes are removed by _norm). "אב" only with a prefix letter or "מנחם".
_HMONTHS = {"תשרי": "tishrei", "חשוון": "cheshvan", "חשון": "cheshvan", "מרחשוון": "cheshvan", "מרחשון": "cheshvan",
            "כסלו": "kislev", "כסליו": "kislev", "טבת": "tevet", "שבט": "shvat", "אדר א": "adar1", "אדר ב": "adar2",
            "אדר": "adar2", "ניסן": "nisan", "אייר": "iyar", "איר": "iyar", "סיוון": "sivan", "סיון": "sivan",
            "תמוז": "tammuz", "מנחם אב": "av", "באב": "av", "לאב": "av", "אלול": "elul"}
_HM = _alt(_HMONTHS)
# named days of the Hebrew calendar (Israel): key -> (month, day). Independence Day is not moved for Fri/Sat here.
_SPECIAL = {"לג בעומר": ("iyar", 18), "שמחת תורה": ("tishrei", 22), "ערב פסח": ("nisan", 14),
            "ערב ראש השנה": ("elul", 29), "ערב יום כיפור": ("tishrei", 9), "ערב סוכות": ("tishrei", 14),
            "ערב שבועות": ("sivan", 5), "שושן פורים": ("adar2", 15), "יום ירושלים": ("iyar", 28),
            "יום העצמאות": ("iyar", 5), "הושענא רבה": ("tishrei", 21), "יום השואה": ("nisan", 27)}
_GEM = r"(ל|טו|טז|[יכ]?[א-ט]|\d{1,2})"


def _gem_value(t: str) -> Optional[int]:
    if t.isdigit():
        return int(t) if 1 <= int(t) <= 30 else None
    if t == "ל":
        return 30
    if t == "טו":
        return 15
    if t == "טז":
        return 16
    ones = "אבגדהוזחט"
    if len(t) == 1:
        return 10 if t == "י" else 20 if t == "כ" else (ones.index(t) + 1 if t in ones else None)
    if len(t) == 2 and t[0] in "יכ" and t[1] in ones:
        return (10 if t[0] == "י" else 20) + ones.index(t[1]) + 1
    return None


def _hdate(key: str, day: int, today: _dt.date) -> Optional[_dt.date]:
    return next_hebrew_date(key, day, today)


def _range_dm(d1: int, d2: int, mon: int, year, today):
    a = _resolve(d1, mon, year, today)
    if not a:
        return None
    b = _resolve(d2, mon, a.year, today)
    if b and b < a:
        b = _resolve(d2, mon % 12 + 1, a.year + (1 if mon == 12 else 0), today)
    return ("r", a, b) if b else None


def _range(g, today):
    d1, d2, mon = int(g.group(1)), int(g.group(2)), _MON[g.group(3)]
    a = _resolve(d1, mon, None, today)
    if not a:
        return None
    b = _resolve(d2, mon, a.year, today)
    if b and b < a:
        b = _resolve(d2, mon % 12 + 1, a.year + (1 if mon == 12 else 0), today)
    return ("r", a, b) if b else None


_BOARDS = [(r"הכל כלול|הכול כלול|אול אינקלוסיב|all[ -]?inclusive|\bai\b", "AI"),
           (r"חצי פנסיון|half[ -]?board", "HB"), (r"פנסיון מלא|full[ -]?board", "FB"),
           (r"לינה וארוחת בוקר|עם ארוחת בוקר|ארוחת בוקר|breakfast", "BB"), (r"לינה בלבד|בלי ארוחות|room only", "RO")]
_AMENITIES = [(r"(?<![א-ת])[בלו]?ספא(?![א-ת])|(?<![a-z])spa(?![a-z])", "SPA"),
              (r"(?<![א-ת])[בלו]?בריכה(?![א-ת])|(?<![a-z])pool(?![a-z])", "POOL"),
              (r"חדר כושר|(?<![a-z])gym(?![a-z])", "GYM"),
              (r"קרוב לים|קרוב לחוף|ליד הים|ליד החוף|על הים|על חוף הים|(?<![א-ת])[בלו]?חוף(?![א-ת])|(?<![a-z])(?:near the sea|beach(?:front)?)(?![a-z])", "BEACH")]

# Optional hook set by the server: PRODUCT_PROBE(query) -> True when the catalogue has exact matches for the whole
# query. A place name that is also part of a product name ("Pocket", "Milano") is then NOT travel unless the
# query carries a travel word or a date.
PRODUCT_PROBE = None

_REQUESTS = [
    ("pets", r"(?<![א-ת])(?:עם\s+|ו)?(?:ה)?(?:כלבים|כלבה|כלב|חתולים|חתולה|חתול|חיות מחמד|חיית מחמד|בעלי חיים|בעל חיים)(?![א-ת])(?:\s+שלי)?|(?<![a-z])(?:with (?:a |my )?)?(?:dogs?|cats?|pets?)(?![a-z])|pet[- ]friendly|dog[- ]friendly"),
    ("access", r"(?<![א-ת])(?:(?:נגיש|נגישה|נגישות)(?:\s+[לב]?כ(?:יסא|סא) גלגלים)?|[לב]?כ(?:יסא|סא) גלגלים|נכה|נכים|מוגבל בניידות)(?![א-ת])|wheelchair|accessible"),
    ("parking", r"(?<![א-ת])[בלו]?(?:חניה|חנייה)(?![א-ת])|(?<![a-z])parking(?![a-z])"),
    ("kosher", r"(?<![א-ת])(?:כשר|כשרה|כשרות)(?![א-ת])|(?<![a-z])kosher(?![a-z])"),
    ("jacuzzi", r"(?<![א-ת])[בלו]?גקוזי(?![א-ת])|(?<![a-z])(?:jacuzzi|hot tub)(?![a-z])"),
    ("cot", r"(?<![א-ת])(?:עריסה|מיטת תינוק|מיטת תינוקות)(?![א-ת])|(?<![a-z])(?:crib|baby cot)(?![a-z])"),
    ("view", r"נוף לים|נוף להר|נוף לכנרת|(?<![a-z])sea view(?![a-z])"),
]
_REQUEST_HE = {"pets": "בעל חיים", "access": "נגישות", "parking": "חניה", "kosher": "כשרות", "cot": "עריסה", "view": "נוף", "jacuzzi": "ג'קוזי"}

_EMPTY = ["anywhere_region", "nights_delta", "ski", "baggage", "max_stops", "lodging_type", "people_total_only", "same_day", "requests", "time_out", "time_ret", "extra_places", "window", "holiday_label", "hmonth", "heb", "holiday_range", "boards", "amenities", "holiday", "ret_day", "intent", "also_stay", "origin", "destination", "anywhere", "depart", "ret", "nights", "month", "approx",
          "one_way", "adults", "children", "infants", "child_ages", "rooms", "flexible", "direct_only", "cheapest",
          "budget", "cabin", "family", "people"]


def _time_role(t: str, pos: int) -> str:
    """A time of day belongs to the return if a return word came shortly before it with no departure word after it."""
    ctx = t[max(0, pos - 32):pos]
    m = None
    for m in re.finditer(r"חזרה|חזור|חוזר|חוזרים|להיפך|להפך|return|back", ctx):
        pass
    if m is None:
        return "out"
    return "out" if re.search(r"יציאה|יוצא|יוצאים|depart|outbound", ctx[m.end():]) else "ret"


def _extract(text0: str, today: _dt.date, has_ctx: bool) -> Dict[str, Any]:
    t = _norm(text0)
    w = t
    out: Dict[str, Any] = {k: None for k in _EMPTY}

    # ---- budget (keyword + amount >= 50, so "עד 22 בינואר" stays a date)
    m = re.search(r"(?:עד|מתחת ל?|לא יותר מ|תקציב(?: של)?|budget(?: of)?|up to|under|max|below|סביב|around)\s*(\d{2,6})(?!\d)\s*(ils|usd|eur)?", w)
    if m and int(m.group(1)) >= 50:
        tail = w[m.end():m.end() + 24]
        per = "night" if re.match(r"\s*(ללילה|לילה|per night|a night)", tail) else (
            "person" if re.match(r"\s*(לאדם|לנפש|per person|each)", tail) else None)
        out["budget"] = {"amount": int(m.group(1)), "currency": (m.group(2) or "ils").upper(), "per": per}
        w = _blank(w, m.start(), m.end())
    else:
        m = re.search(r"(?<![\d.])(\d{3,6})\s*(ils|usd|eur)\b", w)
        if m:
            out["budget"] = {"amount": int(m.group(1)), "currency": m.group(2).upper(), "per": None}
            w = _blank(w, m.start(), m.end())

    found: List[Tuple[int, Any]] = []
    approx = False
    heb: List[Dict[str, str]] = []

    def eat(rx, handler):
        nonlocal w
        for mm in list(re.finditer(rx, w)):
            if not w[mm.start():mm.end()].strip():
                continue
            r = handler(mm)
            if r is not None:
                found.append((mm.start(), r))
                w = _blank(w, mm.start(), mm.end())

    # ---- Hebrew-calendar dates -> civil dates (by the current Hebrew year; the next occurrence that has not passed)
    def heb_item(label: str, d: Optional[_dt.date]):
        if d is None:
            return None
        heb.append({"label": label, "iso": d.isoformat()})
        return ("d", d)

    def hday(g):
        nonlocal approx
        val = _gem_value(g.group(1))
        key = _HMONTHS.get(g.group(2))
        if not val or not key:
            return None
        d = _hdate(key, val, today)
        if d is None:
            return None
        evening = "מוצאי" in g.group(0)
        if key == "av" and val == 9 and d.weekday() == 5:
            d += _dt.timedelta(days=1)                    # the fast of 9 Av moves to Sunday
        approx = approx or evening
        return heb_item(("מוצאי " if evening else "") + gematria(val) + " " + HEBREW_MONTH_HE[key].replace("אב", "באב", 1)
                        if key == "av" else ("מוצאי " if evening else "") + gematria(val) + " ב" + HEBREW_MONTH_HE[key], d)
    def tisha_beav(g):
        nonlocal approx
        d = _hdate("av", 9, today)
        if d and d.weekday() == 5:
            d += _dt.timedelta(days=1)                      # the fast moves to Sunday
        evening = "מוצאי" in g.group(0)
        approx = approx or evening
        return heb_item(("מוצאי " if evening else "") + "תשעה באב", d)
    eat(r"(?<![א-ת])(?:מוצאי\s+)?[בל]?(?:תשעה|ט)\s+(באב)(?![א-ת])", tisha_beav)
    def special(g):
        key, day = _SPECIAL[g.group(1)]
        return heb_item(g.group(1) if g.group(1) != "לג בעומר" else "ל״ג בעומר", _hdate(key, day, today))
    eat(r"(?<![א-ת])[בל]?(" + _alt(_SPECIAL) + r")(?![א-ת])", special)
    eat(r"(?<![א-ת])(?:מוצאי\s+)?(?:ה\s*|[בל])?" + _GEM + r"\s+[בל]?" + _HM + r"(?![א-ת])", hday)
    eat(r"(?<![א-ת])(?:ר ?ח|ראש חודש)\s+[בל]?" + _HM + r"(?![א-ת])",
        lambda g: heb_item("ר״ח " + HEBREW_MONTH_HE[_HMONTHS[g.group(1)]], _hdate(_HMONTHS[g.group(1)], 1, today)))
    hmm = re.search(r"(?<![א-ת])[בל]?" + _HM + r"(?![א-ת])", w)          # a month alone: "בתשרי"
    if hmm and not re.search(r"\d", w[max(0, hmm.start() - 3):hmm.start()]):
        out["hmonth"] = _HMONTHS[hmm.group(1)]
        w = _blank(w, hmm.start(), hmm.end())

    # holiday phrases: "אחרי סוכות", "בין פסח לשבועות", "בחול המועד"
    hol_alt = _alt(_HOLIDAYS)
    mm = re.search(r"(?<![א-ת])בין\s+(?:חג\s+ה?)?" + hol_alt + r"\s+ל?(?:חג\s+ה?)?" + hol_alt + r"(?![א-תa-z])", w)
    if mm:
        h1, h2 = _HOLIDAYS[mm.group(1)], _HOLIDAYS[mm.group(2)]
        d1, d2 = holiday_dates(h1, today), holiday_dates(h2, today)
        if d1 and d2:
            a1 = d1[1] + _dt.timedelta(days=1)
            if d2[0] <= d1[1]:
                d2 = holiday_dates(h2, d1[1] + _dt.timedelta(days=1)) or d2
            b1 = d2[0] - _dt.timedelta(days=1)
            if b1 > a1:
                # a range between two holidays is a WINDOW to travel in, not a trip of that length
                out["window"] = [max(a1, today).isoformat(), b1.isoformat()]
                out["holiday"], out["holiday_range"] = h1, [a1.isoformat(), b1.isoformat()]
                out["holiday_label"] = "בין %s ל%s" % (HOLIDAY_HE[h1], HOLIDAY_HE[h2])
                approx = True
                w = _blank(w, mm.start(), mm.end())
    mh = re.search(r"(?<![א-ת])(?:אחרי|לאחר)\s+ה?חגים(?![א-ת])", w)          # "after the holidays": the nearest holiday season
    if mh:
        ends = []
        for hk in ("sukkot", "pesach"):
            hd0 = holiday_dates(hk, today)
            if hd0:
                ends.append((hd0[1], hk, hd0[0]))
        if ends:
            e1, hk, s1 = min(ends)
            found.append((mh.start(), ("d", max(e1 + _dt.timedelta(days=1), today))))
            out["holiday"], out["holiday_range"] = hk, [s1.isoformat(), e1.isoformat()]
            out["holiday_label"] = "אחרי החגים (אחרי %s)" % HOLIDAY_HE[hk]
            approx = True
            w = _blank(w, mh.start(), mh.end())
    mm = re.search(r"(?<![א-ת])(?:אחרי|לאחר)\s+(?:חג\s+ה?)?" + hol_alt + r"(?![א-תa-z])", w)
    if mm:
        hd = holiday_dates(_HOLIDAYS[mm.group(1)], today)
        if hd:
            found.append((mm.start(), ("d", max(hd[1] + _dt.timedelta(days=1), today))))
            out["holiday"], out["holiday_range"] = _HOLIDAYS[mm.group(1)], [hd[0].isoformat(), hd[1].isoformat()]
            out["holiday_label"] = "אחרי " + HOLIDAY_HE[_HOLIDAYS[mm.group(1)]]
            approx = True
            w = _blank(w, mm.start(), mm.end())
    mm = re.search(r"(?<![א-ת])[בל]?חול המועד(?:\s+(?:של\s+)?(פסח|סוכות))?(?![א-ת])", w)
    if mm:
        cands = [k for k in ("pesach", "sukkot") if not mm.group(1) or HOLIDAY_HE[k] == mm.group(1)]
        got = sorted((chol_hamoed(k, today), k) for k in cands if chol_hamoed(k, today))
        if got:
            (a2, b2), k2 = got[0]
            found.append((mm.start(), ("r", max(a2, today), b2)))
            out["holiday"], out["holiday_range"] = k2, [a2.isoformat(), b2.isoformat()]
            out["holiday_label"] = "חול המועד " + HOLIDAY_HE[k2]
            approx = True
            w = _blank(w, mm.start(), mm.end())

    eat(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)",
        lambda g: ("d", _resolve(int(g.group(3)), int(g.group(2)), int(g.group(1)), today)))
    eat(r"(?<![א-ת])בין\s+(?:ה\s*)?(\d{1,2})\s+ל\s*(?:ה\s*)?(\d{1,2})\s+" + _MON_RE, lambda g: _range(g, today))
    eat(r"(?<![a-z])between\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+and\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON_RE,
        lambda g: _range(g, today))
    eat(r"(?<!\d)(\d{1,2})\s*(?:-|עד|to|until|till|through)\s*(?:ה\s*)?(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?" + _MON_RE,
        lambda g: _range(g, today))
    eat(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?" + _MON_RE + r"(?:\s+(\d{4}))?",
        lambda g: ("d", _resolve(int(g.group(1)), _MON[g.group(2)], int(g.group(3)) if g.group(3) else None, today)))
    eat(_MON_EN_RE + r"\s+(\d{1,2})\s*(?:-|to|through)\s*(\d{1,2})(?![\d./])",              # "jan 21-25"
        lambda g: _range_dm(int(g.group(2)), int(g.group(3)), _MON[g.group(1)], None, today))
    eat(r"(?<![\d./])(\d{1,2})\s*(?:-|עד)\s*(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?![\d])",    # "19-21.1"
        lambda g: _range_dm(int(g.group(1)), int(g.group(2)), int(g.group(3)),
                            int(g.group(4)) if g.group(4) else None, today) if 1 <= int(g.group(3)) <= 12 else None)
    eat(_MON_EN_RE + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:,?\s*(\d{4}))?",
        lambda g: ("d", _resolve(int(g.group(2)), _MON[g.group(1)], int(g.group(3)) if g.group(3) else None, today)))
    eat(r"(?<![\d.])(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?![\d])",
        lambda g: ("d", _resolve(int(g.group(1)), int(g.group(2)), int(g.group(3)) if g.group(3) else None, today))
        if 1 <= int(g.group(2)) <= 12 and 1 <= int(g.group(1)) <= 31 else None)

    # weekend (Israeli weekend; we use Thursday to Saturday)
    mm = re.search(r"(?<![א-ת])[בל]?(?:סוף השבוע|סוף שבוע|סופש)(?:\s+ארוך)?(?:\s+(הבא|הקרוב|הזה))?(?:\s+ארוך)?|(?<![a-z])(this |next |long )?weekend(?![a-z])", w)
    if mm:
        nxt = (mm.group(1) == "הבא") or (mm.group(2) or "").strip() == "next"
        wd = today.weekday()                          # Mon=0 ... Thu=3, Fri=4, Sat=5, Sun=6
        # The weekend we are in on Thu/Fri/Sat started on THIS week's Thursday (not the coming one):
        cur_thu = today - _dt.timedelta(days=wd - 3) if wd in (3, 4, 5) else today + _dt.timedelta(days=(3 - wd) % 7)
        if wd == 5 and not nxt:                       # it is Saturday: "this weekend" is over, take the coming one
            cur_thu += _dt.timedelta(days=7)
        thu = cur_thu + _dt.timedelta(days=7 if nxt else 0)
        start = max(thu, today)                       # already inside the weekend: from today
        long_we = "ארוך" in mm.group(0) or "long" in mm.group(0)           # Thursday to Sunday
        found.append((mm.start(), ("r", start, thu + _dt.timedelta(days=3 if long_we else 2))))
        approx = True
        w = _blank(w, mm.start(), mm.end())

    msh = re.search(r"(?<![א-ת])לשבת(?:\s+(?:הקרובה|הבאה|הזאת))?(?![א-ת])", w)
    if msh:                                           # "for Shabbat": Friday to Saturday (the coming one; today if it is Fri/Sat)
        wd = today.weekday()
        fri = today if wd in (4, 5) else today + _dt.timedelta(days=(4 - wd) % 7)
        if wd == 5:
            fri = today + _dt.timedelta(days=6)
        found.append((msh.start(), ("r", fri, fri + _dt.timedelta(days=1))))
        approx = True
        w = _blank(w, msh.start(), msh.end())

    def rel(rx, fn, is_approx=False, kind="d"):
        nonlocal w, approx
        for mm2 in list(re.finditer(rx, w)):
            d = fn(mm2)
            if d is None:
                continue
            found.append((mm2.start(), (kind, d)))
            approx = approx or is_approx
            w = _blank(w, mm2.start(), mm2.end())

    rel(r"(?<![א-ת])(?:ב|ל)?מוצ(?:א)?י?ש(?:בת)?(?![א-ת])|(?<![א-ת])מוצאי שבת(?![א-ת])", lambda g: _next_weekday(today, 5), False, "w")
    rel(r"(?<![א-ת])[בל]?השבוע(?![א-ת])", lambda g: today, True)                     # "this week": as soon as possible
    def end_of_month(g):
        last = (_dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1) - _dt.timedelta(days=1))
        return min(max(_dt.date(today.year, today.month, 25), today), last)
    rel(r"(?<![א-ת])[בל]?סוף החודש(?![א-ת])", end_of_month, True)
    rel(r"(?<![א-ת])מ(?:ה)?יום\s+ה?(ראשון|שלישי|רביעי|חמישי|שישי|שבת)(?:\s+(?:הקרוב|הבא))?(?![א-ת])",
        lambda g: _next_weekday(today, _WD[g.group(1)]), False, "w")
    rel(r"(?<![א-ת])ב(ראשון|שלישי|רביעי|חמישי|שישי|שבת)(?:\s+(?:הקרוב|הבא))?(?![א-ת])",
        lambda g: _next_weekday(today, _WD[g.group(1)]), False, "w")
    rel(r"(?<![א-ת])ב?יום\s+(ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)(?:\s+(?:הקרוב|הבא))?(?![א-ת])|(?<![a-z])(?:on\s+)?(sunday|monday|tuesday|wednesday|thursday|friday|saturday)(?![a-z])",
        lambda g: _next_weekday(today, _WD[g.group(1) or g.group(2)]), False, "w")
    tonight = re.search(r"(?<![א-ת])הלילה(?![א-ת])|(?<![a-z])tonight(?![a-z])", w)
    if tonight:
        found.append((tonight.start(), ("d", today)))
        w = _blank(w, tonight.start(), tonight.end())
    rel(r"(?<![א-ת])מחרתיים(?![א-ת])", lambda g: today + _dt.timedelta(days=2))
    rel(r"(?<![א-ת])[בל]?מחר(?![א-ת])|(?<![a-z])tomorrow(?![a-z])", lambda g: today + _dt.timedelta(days=1))
    rel(r"(?<![א-ת])[בל]?היום(?![א-ת])|(?<![a-z])today(?![a-z])", lambda g: today)
    rel(r"(?<![א-ת])(?:באופן מיידי|מיידי|מיידית|מיד|עכשיו|כרגע|בהקדם(?: האפשרי)?|דחוף|בדחיפות|כמה שיותר מהר|הכי מהר|בהקדם)(?![א-ת])"
        r"|(?<![a-z])(?:asap|right now|immediately|urgent(?:ly)?|as soon as possible)(?![a-z])", lambda g: today, True)

    def in_n(g):
        nonlocal approx
        u = g.group(2)
        n = _num(g.group(1)) if g.group(1) else 1
        if u in ("שבועיים", "חודשיים", "יומיים"):
            n = 2
        if u.startswith("שבוע") or u.startswith("week"):
            return today + _dt.timedelta(days=7 * n)
        if u.startswith("חודש") or u.startswith("month"):
            approx = True
            return today + _dt.timedelta(days=30 * n)
        return today + _dt.timedelta(days=n)
    rel(r"(?<![א-ת])ב?עוד\s+(?:" + _NUM + r"\s+)?(שבועיים|חודשיים|יומיים|ימים|יום|שבועות|שבוע|חודשים|חודש)(?![א-ת])", in_n)
    rel(r"(?<![a-z])in\s+(?:" + _NUM + r"\s+)?(days?|weeks?|months?)(?![a-z])", in_n)
    rel(r"(?<![א-ת])ב?שבוע הבא|next week", lambda g: _next_weekday(today, 6), True)
    mm = re.search(r"(?<![א-ת])ב?חודש הבא|next month", w)
    if mm:
        nm = today.month % 12 + 1
        out["month"] = "%04d-%02d" % (today.year + (1 if today.month == 12 else 0), nm)
        w = _blank(w, mm.start(), mm.end())
    ms = re.search(r"(?<![א-ת])(?<!תל )(?<!תל-)[בלה]?(קיץ|חורף|אביב|סתיו|חופש הגדול|חופשה הגדולה)(?![א-ת])", w)
    if ms and not found:
        season = {"קיץ": ((7, 1), (8, 31)), "חופש הגדול": ((7, 1), (8, 31)), "חופשה הגדולה": ((7, 1), (8, 31)),
                  "חורף": ((12, 1), (2, 28)), "אביב": ((4, 1), (5, 31)), "סתיו": ((10, 1), (11, 30))}[ms.group(1)]
        for yr in (today.year - 1, today.year, today.year + 1):
            a0 = _dt.date(yr, season[0][0], season[0][1])
            b0 = _dt.date(yr + (1 if season[1][0] < season[0][0] else 0), season[1][0], season[1][1])
            if b0 >= today:
                out["window"] = [max(a0, today).isoformat(), b0.isoformat()]
                out["holiday"], out["holiday_range"] = "season", [max(a0, today).isoformat(), b0.isoformat()]
                out["holiday_label"] = "ב" + ms.group(1) if ms.group(1)[0] != "ח" or ms.group(1) == "חורף" else "בחופש הגדול"
                approx = True
                w = _blank(w, ms.start(), ms.end())
                break
    mm = re.search(r"(?<![א-ת])[בל]?(סוף|אמצע|תחילת)\s+(?:של\s+)?" + _MONF_RE + r"|(?<![a-z])(early|mid|late|end of)\s+" + _MON_EN_RE, w)
    if mm:
        mod = mm.group(1) or mm.group(4)
        mon = _MON[mm.group(2) or mm.group(5)]
        d = _resolve({"סוף": 25, "late": 25, "end of": 25, "אמצע": 15, "mid": 15}.get(mod, 3), mon, None, today)
        if d:
            found.append((mm.start(), ("d", d)))
            approx = True
            w = _blank(w, mm.start(), mm.end())
    mm = re.search(_MONF_RE, w)
    if mm:
        mon = _MON[mm.group(1)]
        out["month"] = "%04d-%02d" % (today.year if mon >= today.month else today.year + 1, mon)
        w = _blank(w, mm.start(), mm.end())

    found.sort(key=lambda x: x[0])
    depart = ret = None
    for pos, item in found:
        if item[0] == "r":
            depart = depart or item[1]
            ret = ret or item[2]
            continue
        d = item[1]
        if d is None:
            continue
        ctx = t[max(0, pos - 16):pos]
        if re.search(r"(חזרה|חוזר|חוזרים|להיפך|להפך|return|back|until|עד|checkout|check out|עזיבה)\s*(?:ב|ל|ה)?\s*$", ctx):
            if item[0] == "w" and depart is not None:
                while d <= depart:
                    d += _dt.timedelta(days=7)
            ret = ret or d
        elif depart is None:
            depart = d
        elif ret is None:
            ret = d
    hm = re.search(r"(?<![א-תa-z])(?:[בל]|ל?חג ה?|for |on |during )?" + _alt(_HOLIDAYS) + r"(?![א-תa-z])", w)
    if hm and _HOLIDAYS[hm.group(1)] == "shavuot" and re.search(r"(\d|שלושה|שני|ארבעה|חמישה|שישה|כמה|מספר)\s*$", w[:hm.start()]):
        hm = None                                     # "3 שבועות" is three weeks, not the holiday
    if hm:
        out["holiday"] = _HOLIDAYS[hm.group(1)]
        w = _blank(w, hm.start(), hm.end())
        if depart is None:
            hd = holiday_dates(out["holiday"], today)
            if hd:
                depart = max(hd[0], today)                               # the first day of the holiday
                out["holiday_range"] = [hd[0].isoformat(), hd[1].isoformat()]
                approx = True
    msd = re.search(r"(?<![א-ת])ו?(?:ל?חזור|חוזר|חוזרים|חזרה|return(?:ing)?|back)\s+(?:ב)?(?:אותו יום|אותו היום|היום עצמו|same day)(?![א-ת])"
                    r"|(?<![א-ת])(?:חזרה |ו)?(?:ב)?אותו יום(?![א-ת])|(?<![a-z])(?:return(?:ing)? )?(?:the )?same day(?![a-z])", w)
    if msd and depart is not None and ret is None:
        out["same_day"] = True
        w = _blank(w, msd.start(), msd.end())
    if ret is None:                                   # "חזרה ב-25", "עד ה-25": a day without a month
        dm = re.search(r"(?:חזרה|חוזרת|חוזרים|חוזר|return(?:ing)?|back|עד)\s*(?:on\s+|the\s+)?[בל]?\s*ה?\s*(\d{1,2})(?:st|nd|rd|th)?"
                       r"(?![\d./:])(?!\s*(?:לילות|לילה|ימים|יום|שבועות|שקל|ils|usd|eur|נוסעים|אנשים|מבוגרים|ילדים|חדרים|nights?|days?|weeks?))", w)
        if dm and 1 <= int(dm.group(1)) <= 31:
            out["ret_day"] = int(dm.group(1))
            w = _blank(w, dm.start(), dm.end())
    out["depart"], out["ret"] = depart, ret
    if depart or ret:
        out["month"] = None
        out["hmonth"] = None
    out["heb"] = [h for h in heb if h["iso"] in [d.isoformat() for d in (depart, ret) if d]] or None
    out["approx"] = approx or None

    # ---- time of day ("בבוקר", "אחרי 18:00", "לפני 10", "בסביבות 14:30", "ב-10 בערב"), for the outbound or the return
    _PARTS = [(r"(?<![א-ת])(?:ב|ל)?(?:אחרי הצהריים|אחר הצהריים|אחהצ|אחה צ)(?![א-ת])|(?<![a-z])afternoon(?![a-z])", (14 * 60, 18 * 60 + 59), "אחר הצהריים"),
              (r"(?<![א-ת])ב?צהריים(?![א-ת])|(?<![a-z])noon(?![a-z])", (11 * 60, 14 * 60 + 59), "בצהריים"),
              (r"(?<![א-ת])בבוקר(?![א-ת])|(?<![a-z])morning(?![a-z])", (5 * 60, 11 * 60 + 59), "בבוקר"),
              (r"(?<![א-ת])בערב(?![א-ת])|(?<![a-z])evening(?![a-z])", (18 * 60, 22 * 60 + 59), "בערב"),
              (r"(?<![א-ת])בלילה(?![א-ת])|(?<![a-z])at night(?![a-z])", (21 * 60, 5 * 60 + 59), "בלילה")]
    times: List[Tuple[int, Dict[str, Any]]] = []

    def hm(h: str, m: Optional[str], part: str = "") -> Optional[int]:
        hh, mm_ = int(h), int(m or 0)
        if hh > 23 or mm_ > 59:
            return None
        if part in ("ערב", "אחר הצהריים", "לילה") and hh < 12:
            hh += 12 if not (part == "לילה" and hh in (10, 11) and False) else 0
        return hh * 60 + mm_

    def fmt(mn: int) -> str:
        return "%02d:%02d" % (mn // 60 % 24, mn % 60)
    for mt in list(re.finditer(r"(?<![א-תa-z\d])(?:ב|בשעה|בסביבות|סביב|בערך ב|החל מ|מ|אחרי|לפני|after|before|around|at|from)\s*(?:השעה\s*)?(\d{1,2})(?::(\d{2}))?"
                               r"(?:\s*(?:לפנות בוקר|בבוקר|בצהריים|אחר הצהריים|אחה\"צ|בערב|בלילה|am|pm))?(?![\d./])", w)):
        whole = mt.group(0)
        verb = re.match(r"(בשעה|בסביבות|סביב|בערך ב|החל מ|אחרי|לפני|after|before|around|at|from|ב|מ)", whole).group(1)
        h, m5 = mt.group(1), mt.group(2)
        tail = w[mt.end():mt.end() + 14]
        if not m5 and verb in ("ב", "מ") and not re.search(r"בבוקר|בצהריים|בערב|בלילה|אחר הצהריים|אחה", whole):
            continue                                                # a bare "ב-10" / "מ-5" is a day, not a time
        if not m5 and re.match(r"\s*(?:" + "|".join(k for k in _MON_FULL) + r"|ב(?:" + "|".join(_MON_FULL) + r")|לילות|לילה|ימים|יום|שבוע|שבועות|אנשים|מבוגרים|ילדים|חדרים|שקל|ils|usd|eur)", tail):
            continue                                                # "אחרי 18 בינואר", "לפני 3 ימים"
        part = ("ערב" if "בערב" in whole else "לילה" if "בלילה" in whole else "אחר הצהריים" if ("אחר הצהריים" in whole or "אחה" in whole or "pm" in whole)
                else "")
        mins = hm(h, m5, part)
        if mins is None:
            continue
        if verb in ("אחרי", "החל מ", "after", "from") or (verb == "מ" and m5):
            win = (mins, 23 * 60 + 59)
            label = "אחרי %s" % fmt(mins)
        elif verb in ("לפני", "before"):
            win = (0, mins)
            label = "לפני %s" % fmt(mins)
        else:
            win = (max(mins - 60, 0), min(mins + 60, 23 * 60 + 59))
            label = "בסביבות %s" % fmt(mins)
        role = _time_role(t, mt.start())
        times.append((mt.start(), {"role": role, "from": fmt(win[0]), "to": fmt(win[1]), "label": label}))
        w = _blank(w, mt.start(), mt.end())
    for rx, win, label in _PARTS:
        mp = re.search(rx, w)
        if mp:
            role = _time_role(t, mp.start())
            if not any(x[1]["role"] == role for x in times):
                times.append((mp.start(), {"role": role, "from": fmt(win[0]), "to": fmt(win[1]), "label": label}))
            w = _blank(w, mp.start(), mp.end())
    for _pos, tp in sorted(times, key=lambda x: x[0]):
        out["time_ret" if tp["role"] == "ret" else "time_out"] = {k: tp[k] for k in ("from", "to", "label")}

    # ---- durations
    def take(rx):
        nonlocal w
        mm3 = re.search(rx, w)
        if mm3:
            w = _blank(w, mm3.start(), mm3.end())
        return mm3

    md = re.search(r"(?<![א-ת])(?:עוד|תוסיף|תוסיפי|להוסיף|הוסף|להאריך ב)\s+(?:" + _NUM + r"\s+)?(לילות|לילה|ימים|יום)(?![א-ת])", w)
    if md:
        out["nights_delta"] = _num(md.group(1)) if md.group(1) else 1
        w = _blank(w, md.start(), md.end())

    mm = take(r"(?:אחרי|לאחר)\s+(?:" + _NUM + r"\s+)?(שבועיים|שבועות|שבוע|ימים|יום|לילות|לילה)(?![א-ת])")
    if mm:
        n = _num(mm.group(1)) if mm.group(1) else 1
        u = mm.group(2)
        out["nights"] = 14 if u == "שבועיים" else (7 * n if u.startswith("שבוע") else n)
    if out["nights"] is None:
        mm = take(r"(?<![א-ת\d])ל?\s*" + _NUM + r"\s*(?:לילות|לילה|nights?)(?![א-תa-z])")
        if mm:
            out["nights"] = _num(mm.group(1))
    if out["nights"] is None:
        mm = take(r"(?<![א-ת\d])ל?\s*" + _NUM + r"\s*(?:ימים|days?)(?![א-תa-z])")
        if mm and _num(mm.group(1)) > 1:
            out["nights"] = _num(mm.group(1)) - 1
    if out["nights"] is None:
        mm = take(r"(?<![א-ת\d])ל?\s*" + _NUM + r"\s*(?:שבועות|weeks?)(?![א-תa-z])")
        if mm:
            out["nights"] = 7 * _num(mm.group(1))
    if out["nights"] is None and take(r"(?<![א-ת])[לב]?שבועיים(?![א-ת])|(?<![a-z])(?:for\s+)?(?:two|2)\s+weeks?(?![a-z])"):
        out["nights"] = 14
    if out["nights"] is None and take(r"(?<![א-ת])[לב]?שבוע(?![א-ת])|(?<![a-z])(?:for\s+)?(?:a|one)\s+week(?![a-z])"):
        out["nights"] = 7
    if out["nights"] is None and take(r"(?<![א-ת])ל?יומיים(?![א-ת])"):
        out["nights"] = 2                              # "ליומיים" = two nights (a short stay; 5 days elsewhere = 4 nights)
    if out["nights"] is None and take(r"(?<![א-ת])[לב]?(?:לילה|יום) אחד|(?<![א-ת])ללילה(?![א-ת])|(?<![a-z])(?:one|a|1) night"):
        out["nights"] = 1

    if tonight and out["nights"] is None and out["ret"] is None:
        out["nights"] = 1                              # "הלילה" = one night from today, unless said otherwise

    # ---- passengers
    plus = re.search(r"(?<![\d+])(זוג|\d)\s*\+\s*(\d)(?![\d+])(?:\s*(?:ילדים|ילד|kids?|children))?", w)
    plus_adults = plus_kids = None
    if plus:                                           # Israeli shorthand: adults + children
        plus_adults = 2 if plus.group(1) == "זוג" else int(plus.group(1))
        plus_kids = int(plus.group(2))
        if not (1 <= plus_adults <= 9):
            plus_adults = plus_kids = None
        else:
            w = _blank(w, plus.start(), plus.end())
    ages: List[int] = []
    for mm in list(re.finditer(r"(?:בני|בנות|בן|בת|aged?|ages?|בגילאי|בגיל|בגילי)\s*((?:(?:\d{1,2}|שנה|שנתיים)\s*(?:ו|,|and|&)?\s*)+)", w)):
        for a in re.findall(r"\d{1,2}|שנתיים|שנה", mm.group(1)):
            ages.append(2 if a == "שנתיים" else (1 if a == "שנה" else int(a)))
        w = _blank(w, mm.start(), mm.end())
    out["child_ages"] = ages or None

    def count_of(rx):
        nonlocal w
        tot, hit = 0, False
        for mm4 in list(re.finditer(rx, w)):
            hit = True
            tot += _num(mm4.group(1)) if mm4.group(1) else 1
            w = _blank(w, mm4.start(), mm4.end())
        return tot if hit else None

    a1 = count_of(r"(?<![א-ת\d])(?:ל\s*)?" + _NUM + r"\s*(?:מבוגרים|מבוגר|adults?|בוגרים)(?![א-תa-z])")
    a2 = count_of(r"(?<![א-ת])(?:מבוגר|adult)(?![א-תa-z])(?:\s+(?:אחד|one))?")
    mno = re.search(r"(?<![א-ת])(?:בלי|ללא)\s+(?:ה)?(ילדים|ילדה|ילד|תינוקות|תינוק|תינוקת)(?![א-ת])", w)
    if mno:
        w = _blank(w, mno.start(), mno.end())
    out["adults"] = (a1 or 0) + (a2 or 0) or None
    out["children"] = count_of(r"(?<![א-ת\d])ו?(?:ל\s*)?(?:" + _NUM + r"\s*)?(?:ילדים|ילדות|ילדה|ילד|kids?|children|child)(?![א-תa-z])")
    out["infants"] = count_of(r"(?<![א-ת\d])ו?(?:ל\s*)?(?:" + _NUM + r"\s*)?(?:תינוקות|תינוקת|תינוק|infants?|babies|baby)(?![א-תa-z])")
    if mno:                                                           # "בלי הילדים": the children are taken out
        if mno.group(1).startswith("תינוק"):
            out["infants"] = 0
        else:
            out["children"], out["infants"], out["child_ages"] = 0, 0, []
    if plus_adults is not None:
        out["adults"] = out["adults"] or plus_adults
        out["children"] = (out["children"] or 0) + plus_kids or None
    out["people"] = count_of(r"(?<![א-ת\d])(?:ל\s*)?" + _NUM + r"\s*(?:בני אדם|אנשים|איש|נוסעים|נפשות|people|persons|pax|travell?ers|passengers|guests|אורחים)(?![א-תa-z])")
    if out["adults"] is None and out["people"] is None:           # spoken counts: "אנחנו שלושה", "חמישה אחים", "לארבעה", "לשתי נוסעות"
        mw = (re.search(r"(?<![א-ת])(?:אנחנו|אנו|נהיה|נהיו)\s+(\d|" + "|".join(k for k in _HE_NUM if k.isalpha() and not k.isascii()) + r")(?![א-ת\d])(?!\s*(?:לילות|ימים|שבוע))", w)
              or re.search(r"(?<![א-ת])(" + "|".join(k for k in _HE_NUM if not k.isascii()) + r")\s+(?:אחים|אחיות|חברים|חברות|נוסעים|נוסעות|בני משפחה|אנשים|בנות|בנים)(?![א-ת])", w)
              or re.search(r"(?<![א-ת])ל(" + "|".join(k for k in _HE_NUM if not k.isascii()) + r")(?![א-ת])(?=\s*(?:[,.!?]|$))", w)
              or re.search(r"(?<![א-ת])ל(שתי|שני)\s+(?:נוסעות|נוסעים|אחיות|אחים|בנות|בנים|חברים|חברות)(?![א-ת])", w))
        if mw and 1 <= _num(mw.group(1)) <= 9:
            out["people"] = _num(mw.group(1))
            w = _blank(w, mw.start(), mw.end())
    if out["adults"] is None and out["people"] is None:
        mf = re.search(r"(?<![a-z])for\s+" + _NUM + r"(?:\s+(?:people|persons|adults|pax|travell?ers|passengers|guests))?(?![a-z\d])"
                       r"(?!\s*(?:nights?|days?|weeks?|months?|%|usd|eur|ils))", w)
        if mf and 1 <= _num(mf.group(1)) <= 9:
            out["adults"] = _num(mf.group(1))
            w = _blank(w, mf.start(), mf.end())
    if out["adults"] is None:
        if re.search(r"(?<![א-ת])(?:ל?זוג|couple|ל?שנינו|ל?שניים|אני ו(?:ה?אישה|ה?אשה|אשתי|ה?בעל|בעלי|בת זוגי|בן זוגי|בת הזוג|בן הזוג|ה?חבר|ה?חברה|אחי|אחותי|אמא|אבא)|לי ול(?:אשתי|בעלי|חברה|חבר))(?![א-ת])|for two|two of us|us two", w):
            out["adults"] = 2
        elif re.search(r"(?<![א-ת])(?:לבד|solo|alone|עבורי)(?![א-ת])|just me|for me|only me", w):
            out["adults"] = 1
        elif (out["children"] or out["infants"]) and re.search(r"(?<![א-ת])אני\s*ו[\s-]*(?![א-ת])", w):
            out["adults"] = 1                                   # "אני ו-3 ילדים"
        elif re.search(r"(?<![א-ת])(?:אמא ואבא|אבא ואמא|הורים|סבא וסבתא|סבתא וסבא)(?![א-ת])", w):
            out["adults"] = 2
        elif re.search(r"(?<![א-ת])(?:אמא|אימא|אבא)(?![א-ת])", w):
            out["adults"] = 1                                   # "אמא ושני ילדים": one adult
    mm = re.search(r"משפחה(?: של)?\s*" + _NUM + r"|family of\s*" + _NUM, w)
    if mm:
        n = _num(mm.group(1) or mm.group(2))
        if out["adults"] is None:
            out["adults"] = 2 if n >= 3 else n
        if out["children"] is None and n >= 3:
            out["children"] = n - 2
    elif re.search(r"(?<![א-ת])[לבוה]?(משפחה|family)(?![א-תa-z])", w):
        out["family"] = True

    mm = re.search(r"(?:" + _NUM + r"\s*(?:חדרים|חדר|rooms?)|(?:חדר|room)\s+(?:אחד|one|1))(?![א-תa-z])", w)
    if mm:
        out["rooms"] = _num(mm.group(1)) if mm.group(1) else 1
        w = _blank(w, mm.start(), mm.end())

    # ---- special requests we cannot filter by: we notice them and say so (never silently dropped)
    reqs: List[str] = []
    for key, rx in _REQUESTS:
        mq = re.search(rx, w)
        if mq:
            reqs.append(key)
            w = _blank(w, mq.start(), mq.end())
    out["requests"] = reqs or None

    # ---- board basis and amenities (stays)
    bl, al = [], []
    for rx, code in _BOARDS:
        m5 = re.search(rx, w)
        if m5 and code not in bl:
            bl.append(code)
            w = _blank(w, m5.start(), m5.end())
    for rx, code in _AMENITIES:
        m6 = re.search(rx, w)
        if m6 and code not in al:
            al.append(code)
            w = _blank(w, m6.start(), m6.end())
    out["boards"], out["amenities"] = bl or None, al or None

    # ---- baggage and number of stops: said, shown, and used where the source states them
    mbag = re.search(r"(?<![א-ת])(?:בלי|ללא|אפילו בלי)\s+(?:מזוודה|מזוודות|כבודה|תיק)(?![א-ת])|no (?:checked )?(?:bag|baggage|luggage)", w)
    if mbag:
        out["baggage"] = "none"
        w = _blank(w, mbag.start(), mbag.end())
    else:
        mbag = re.search(r"(?<![א-ת])(?:עם|כולל|כולל גם)\s+(?:מזוודה|מזוודות|כבודה)(?![א-ת])|כבודה כלולה|with (?:a )?(?:checked )?(?:bag|baggage|luggage)", w)
        if mbag:
            out["baggage"] = "checked"
            w = _blank(w, mbag.start(), mbag.end())
    mst = re.search(r"(?<![א-ת])(?:עם|עד|לכל היותר|מקסימום)?\s*(?:מעבר|עצירה|קונקשן|החלפה)\s+(?:אחד|אחת|1)(?![א-ת\d])|(?:one|1)[ -]stop|(?<![א-ת])(?:שני|שתי|2)\s+(?:מעברים|עצירות|קונקשנים)", w)
    if mst:
        out["max_stops"] = 2 if re.search(r"שני|שתי|(?<!\d)2", mst.group(0)) and not re.search(r"אחד|אחת|1|one", mst.group(0)) else 1
        out["direct_only"] = False
        w = _blank(w, mst.start(), mst.end())

    # ---- flags
    if out.get("direct_only") is None and re.search(r"לא\s+(?:חייב\s+)?ישיר|not direct|connecting ok|with (?:a )?(?:stop|layover)s?|עם (?:קונקשן|עצירה|עצירות|קונקשנים)|גם עם קונקשן", w):
        out["direct_only"] = False
    elif out.get("direct_only") is None and re.search(r"(?<![א-ת])(?:ישיר|ישירה|ישירות)(?![א-ת])|(?<![a-z])(?:direct|non-?stop)(?![a-z])|(?:בלי|ללא|אין)\s+(?:קונקשן|עצירות|עצירה)|no stops?", w):
        out["direct_only"] = True
    if re.search(r"כיוון אחד|הלוך בלבד|רק הלוך|חד כיווני|one[ -]?way|(?:בלי|ללא|אין צורך ב|לא צריך|לא רוצה|לא מעוניין ב)\s*(?:לחזור|חזרה|טיסת חזרה)|לא חוזר|לא חוזרים|בלי הלוך חזור|no return|without (?:a )?return", w):
        out["one_way"] = True
    elif re.search(r"הלוך וחזור|הלוך חזור|round[ -]?trip|return ticket", w):
        out["one_way"] = False
    if re.search(r"הכי זול|(?<![א-ת])ה?זול(?![א-ת])|cheap|lowest|הכי משתלם|במחיר הנמוך", w):
        out["cheapest"] = True
    if re.search(r"גמיש|פלוס מינוס|±|\+-|flexib|בכל תאריך|any date|כל תאריך", w):
        out["flexible"] = True
    for _rx, _cab in ((r"(?:במחלקת |מחלקת |ב)?(?:ביזנס|עסקים)|business(?: class)?", "business"),
                      (r"first class|(?:ב)?מחלקה ראשונה", "first"), (r"(?:ב)?פרימיום|premium", "premium"),
                      (r"(?:ב)?(?:מחלקת )?(?:אקונומי|תיירים)|economy", "economy")):
        _mc = re.search(_rx, w)
        if _mc:
            out["cabin"] = _cab
            w = _blank(w, _mc.start(), _mc.end())
            break
    if re.search(r"לכל מקום|בכל מקום|anywhere|לאן שזול|לאן שהכי זול|everywhere|כל יעד|יעד זול|לא משנה לאן|לא משנה איפה|לאנשהו|לאן כדאי|לאן לטוס", t):
        out["anywhere"] = True
    if re.search(r"(?<![א-ת])[בלמ]?אירופה(?![א-ת])|(?<![a-z])europe(?![a-z])", t):
        out["anywhere"], out["anywhere_region"] = True, "europe"          # "טיסה זולה לאירופה": the cheapest European cities

    # ---- words and places
    toks = [x for x in _clean_phrase(w).split(" ") if x]
    allw = [x for x in _clean_phrase(t).split(" ") if x]
    # A travel word used as the PURPOSE of a thing ("סוללה ניידת לטיסה", "תיק למלון") is a product search. It is
    # recognised by the "ל" prefix after a word that is not a request word or a ticket/booking noun.
    purpose_ok_before = _FILLER | {"כרטיס", "כרטיסים", "כרטיסי", "מחיר", "מחירי", "הזמנה", "הזמנת", "חיפוש", "בדיקת", "ticket",
                                   "tickets", "תמצא", "תבדוק", "חפש", "מצא", "טיפ", "טיפים", "דילים", "דיל", "מבצע", "מבצעים"}
    purpose_nouns = {"טיסה", "טיסות", "מלון", "מלונות", "חופשה", "נופש", "טיול", "טיולים", "נסיעה", "צימר", "בקתה"}
    eff = []
    for i, x in enumerate(allw):
        if (len(x) > 3 and x[0] == "ל" and x[1:] in purpose_nouns and i > 0
                and allw[i - 1] not in purpose_ok_before and not re.fullmatch(r"\d+", allw[i - 1])):
            continue                                   # skipped: not counted as a travel word
        eff.append(x)
    out["_purpose"] = len(eff) != len(allw)
    f = any(_is_word(x, _FLIGHT_W) for x in eff)
    s = any(_is_word(x, _STAY_W) for x in eff)
    tw = any(_is_word(x, _TRAVEL_W) for x in eff)
    ski = bool(re.search(r"(?:חופשת|חופשה|טיול|נסיעת|נסיעה|יציאה|חבילת)\s+(?:ל)?סקי|(?<![א-ת])לסקי|ski (?:trip|holiday|vacation)|(?<![a-z])skiing trip", t))
    if ski:
        tw = True
        out["ski"] = True
    honey = bool(re.search(r"ירח דבש|הנימון|הונימון|honeymoon", t))      # a honeymoon: a trip for two, flight / stay not said
    if honey:
        tw = True
        if out["adults"] is None:
            out["adults"] = 2
    tr = next((x for x in eff if _is_word(x, _TRANSPORT)), None)
    out["_transport"] = _TRANSPORT_KEY.get(tr) if tr else None
    if re.search(r"(?<![א-ת])יום (?:ספא|כיף|פינוק)|(?<![a-z])(?:spa day|fun day|day pass)(?![a-z])", t) and not any(
            _is_word(x, _STAY_W) for x in eff):
        out["_transport"] = "dayspa"                  # a spa or fun DAY (no overnight): not a stay, we do not search it
    prod = any(_is_word(x, _PRODUCT_W) for x in toks)        # words already explained as a request ("כיסא גלגלים") do not count
    if prod:
        i_prod = next(i for i, x in enumerate(eff) if _is_word(x, _PRODUCT_W)) if any(_is_word(x, _PRODUCT_W) for x in eff) else 10 ** 6
        i_strong = next((i for i, x in enumerate(eff) if any(_is_word(x, v) for v in (_FLIGHT_W, _STAY_W))), 10 ** 6)
        if i_strong < i_prod:                                  # the travel word comes first: the product word is a detail
            prod = False
    if any(_is_word(x, {"למכירה", "למכור", "נדלן", "משכנתא", "להשקעה"}) for x in toks):
        prod = True                                            # real estate for sale is never a trip, whatever comes first
    lodg = next((x for x in eff if _is_word(x, {"צימר", "צימרים", "בקתה", "בקתות", "וילה", "דירת", "דירה", "אכסניה", "הוסטל", "airbnb",
                                                   "apartment", "villa", "cabin", "hostel"})), None)
    out["lodging_type"] = lodg and lodg.lstrip("בלמהו") if lodg and lodg not in ("דירה",) else None
    places = _find_places(toks, False)
    # weak words need a travel signal next to them (see the vocabulary note)
    strong = f or s or tw                              # strong words only: weak words never enable typo repair
    signal = f or s or tw or bool(places) or has_ctx
    fw = any(_is_word(x, _FLIGHT_WEAK) for x in eff) or bool(
        re.search(r"round[ -]?trip|one[ -]?way|הלוך וחזור|הלוך חזור|כיוון אחד|הלוך בלבד", t))
    sw = any(_is_word(x, _STAY_WEAK) for x in allw) or out["rooms"] is not None
    b = signal and any(_is_word(x, _BOTH_W) for x in allw)
    if signal:
        f = f or fw
        s = s or (sw and not f)
        tw = tw or any(_is_word(x, _TRAVEL_WEAK) for x in allw)
    if not (f or s or b) and (places or out["depart"] or out["month"]) and not prod:
        f = any(_fuzzy_word(x, list(_FLIGHT_W)) for x in allw)
        s = any(_fuzzy_word(x, list(_STAY_W)) for x in allw)
        if f or s:                                # a typo of a strong word is a signal for the weak ones too
            b = any(_is_word(x, _BOTH_W) for x in allw)
            strong = True
    if strong and not prod:
        places = _find_places(toks, True)
    # IATA codes typed in capitals ("TLV to PRG")
    used_i = {p["i"] for p in places}
    for code in re.findall(r"(?<![A-Za-z])([A-Z]{3})(?![A-Za-z])", text0):
        if code in CITY_BY_CODE and code.lower() in toks:
            i = toks.index(code.lower())
            if i not in used_i and (f or s or b):
                places.append({"i": i, "n": 1, "fuzzy": False, "entry": CITY_BY_CODE[code], "prefix": "",
                               "prev": toks[i - 1] if i else ""})
                used_i.add(i)
    places.sort(key=lambda h: (h["fuzzy"], h["i"]))
    origin = dest = None
    rest = []
    for p in places:
        if p["prefix"] == "מ" or p["prev"] in ("from", "מ", "departing"):
            if p["entry"]["kind"] == "city":
                origin = origin or p["entry"]
        else:
            rest.append(p)
    marked = [p for p in rest if p["prefix"] == "ל" or p["prev"] in ("to", "ל", "אל")]
    if len(rest) >= 2 and origin is None and (f or b):
        if marked:
            dest = marked[0]["entry"]
            others = [p for p in rest if p is not marked[0] and p["i"] < marked[0]["i"] and p["entry"]["kind"] == "city"]
            origin = others[0]["entry"] if others else None
        else:                      # "tlv paris": first is the origin, second the destination
            cities = [p for p in rest if p["entry"]["kind"] == "city"]
            if len(cities) >= 2 and not cities[0]["entry"]["domestic"] is False or len(cities) >= 2:
                origin, dest = cities[0]["entry"], rest[1]["entry"]
    if dest is None and rest:
        dest = (marked or rest)[0]["entry"]
    used = set()
    for p in places:
        used.update(range(p["i"], p["i"] + p.get("n", 1)))
    out["_bare"] = not [x for i, x in enumerate(toks) if i not in used and len(x) > 1 and not x.isdigit()]
    known = (_FILLER, _NOT_PLACE, _HE_NUM, _MON, _WD, _FLIGHT_W, _FLIGHT_WEAK, _STAY_W, _STAY_WEAK, _TRAVEL_W,
             _TRAVEL_WEAK, _BOTH_W)
    out["_unknown"] = len([x for i, x in enumerate(toks) if i not in used and len(x) > 1 and not x.isdigit()
                           and not any(_is_word(x, v) for v in known)])
    out["_strong"] = any(_is_word(x, v) for x in eff for v in (_FLIGHT_W, _STAY_W, _TRAVEL_W)) or (
        has_ctx and any(x in ("שניהם", "both") for x in allw))
    # more than one place: we search ONE destination per request; the first one named, and we say so
    cand = [p for p in places if p["entry"] is not origin]
    multi = re.search(r"ומשם|ואז|ואחר כך|אחר כך|ולאחר מכן|ואחריה|ואחריו|\band then\b|\bthen\b|\bvia\b|דרך|(?<![א-ת])או(?![א-ת])|\bor\b", t)
    if multi and len(cand) >= 2:
        cand.sort(key=lambda h: h["i"])
        dest = cand[0]["entry"]
    seen_refs = {dest["ref"]} if dest else set()
    others = []
    for p in sorted(cand, key=lambda h: h["i"]):
        if p["entry"]["ref"] not in seen_refs:
            seen_refs.add(p["entry"]["ref"])
            others.append(p["entry"]["ref"])
    out["_origin"], out["_dest"], out["_others"] = origin, dest, others or None
    out["_flags"] = (f, s, b, tw, prod)
    return out


def _find_places(toks: List[str], allow_fuzzy: bool) -> List[Dict[str, Any]]:
    used = [False] * len(toks)
    hits: List[Dict[str, Any]] = []
    pools = list(_PLACE)
    for fuzzy_pass in (False, True):
        if fuzzy_pass and not allow_fuzzy:
            break
        for i in range(len(toks)):
            if used[i]:
                continue
            for n in (3, 2, 1):
                if i + n > len(toks) or any(used[i:i + n]):
                    continue
                got = None
                for cut in (0, 1, 2):
                    first = toks[i]
                    if cut and (len(first) - cut < 2 or not all(c in _PREFIX for c in first[:cut])):
                        continue
                    cand = " ".join([first[cut:]] + toks[i + 1:i + n])
                    pref = first[:cut]
                    if not fuzzy_pass:
                        if cand in _PLACE:
                            got = (_PLACE[cand], pref)
                    elif n == 1 and len(cand) >= 4 and not cand.isdigit() and not _is_word(first, _COMMON) and not any(
                            _is_word(first, v) for v in (_FLIGHT_W, _STAY_W, _TRAVEL_W, _BOTH_W, _PRODUCT_W, _FLIGHT_WEAK,
                                                         _STAY_WEAK, _TRAVEL_WEAK)):
                        k = _SKEL.get(_skeleton(cand))
                        if not k and len(cand) >= 5:
                            cm = [c for c in difflib.get_close_matches(cand, pools, n=3, cutoff=0.8) if c[0] == cand[0]]
                            k = cm[0] if cm else None
                        if k:
                            got = (_PLACE[k], pref)
                    if got:
                        break
                if got:
                    hits.append({"i": i, "n": n, "fuzzy": fuzzy_pass, "entry": got[0], "prefix": got[1][-1:] if got[1] else "",
                                 "prev": toks[i - 1] if i else ""})
                    for j in range(i, i + n):
                        used[j] = True
                    break
    hits.sort(key=lambda h: (h["fuzzy"], h["i"]))
    return hits


# ---------------------------------------------------------------- context (JSON in / out)

def _ctx_load(ctx: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in (ctx or {}).items():
        if k in ("depart", "ret") and isinstance(v, str):
            try:
                out[k] = _dt.date.fromisoformat(v)
            except ValueError:
                pass
        elif k in ("origin", "destination"):
            if isinstance(v, str) and v in BY_REF:
                out[k] = BY_REF[v]
        elif k in ("intent",):
            if v in ("flight", "stay"):
                out[k] = v
        elif k in ("_awaiting", "month", "cabin"):
            out[k] = v if isinstance(v, str) else None
        elif k in ("boards", "amenities"):
            ok = ("RO", "BB", "HB", "FB", "AI") if k == "boards" else ("POOL", "GYM", "SPA", "BEACH")
            if isinstance(v, list):
                out[k] = [x for x in v if x in ok][:5]
        elif k == "holiday":
            if v in HOLIDAY_HE:
                out[k] = v
        elif k == "window" and isinstance(v, list) and len(v) == 2:
            try:
                out[k] = [_dt.date.fromisoformat(x).isoformat() for x in v]
            except (TypeError, ValueError):
                pass
        elif k == "people_total_only" and isinstance(v, int) and 2 <= v <= 60:
            out[k] = v
        elif k == "ski" and isinstance(v, bool):
            out[k] = v
        elif k == "baggage" and v in ("none", "checked"):
            out[k] = v
        elif k == "max_stops" and v in (1, 2):
            out[k] = v
        elif k == "lodging_type" and isinstance(v, str):
            out[k] = v[:20]
        elif k == "same_day" and isinstance(v, bool):
            out[k] = v
        elif k == "requests" and isinstance(v, list):
            out[k] = [x for x in v if x in ("pets", "access", "parking", "kosher", "cot", "view", "jacuzzi")][:6]
        elif k in ("time_out", "time_ret") and isinstance(v, dict):
            try:
                ok_ = all(re.fullmatch(r"\d\d:\d\d", str(v.get(x, ""))) for x in ("from", "to"))
                if ok_:
                    out[k] = {"from": v["from"], "to": v["to"], "label": str(v.get("label", ""))[:30]}
            except (TypeError, AttributeError):
                pass
        elif k == "extra_places" and isinstance(v, list):
            out[k] = [x for x in v if x in BY_REF][:4]
        elif k == "holiday_label":
            if isinstance(v, str):
                out[k] = v[:30]
        elif k == "hmonth":
            if v in HEBREW_MONTH_HE:
                out[k] = v
        elif k == "holiday_range" and isinstance(v, list) and len(v) == 2:
            try:
                out[k] = [_dt.date.fromisoformat(x).isoformat() for x in v]
            except (TypeError, ValueError):
                pass
        elif k == "heb" and isinstance(v, list):
            clean = []
            for x in v[:4]:
                try:
                    if isinstance(x, dict) and isinstance(x.get("label"), str):
                        clean.append({"label": x["label"][:30], "iso": _dt.date.fromisoformat(x["iso"]).isoformat()})
                except (TypeError, ValueError, KeyError):
                    pass
            out[k] = clean
        elif k in ("nights", "adults", "children", "infants", "rooms", "ret_day") and isinstance(v, int) and 0 <= v <= 60:
            out[k] = v
        elif k == "child_ages" and isinstance(v, list) and all(isinstance(a, int) for a in v):
            out[k] = [a for a in v if 0 <= a <= 17][:10]
        elif k in ("also_stay", "one_way", "flexible", "direct_only", "approx", "anywhere", "family", "intent_assumed") and (isinstance(v, bool)):
            out[k] = v
        elif k == "budget" and isinstance(v, dict) and isinstance(v.get("amount"), int):
            out[k] = {"amount": v["amount"], "currency": str(v.get("currency", "ILS"))[:3], "per": v.get("per")}
    return out


def context_dump(e: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in e.items():
        if v is None:
            continue
        if isinstance(v, _dt.date):
            out[k] = v.isoformat()
        elif k in ("origin", "destination"):
            out[k] = v["ref"]
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------- full parse

def _bare_answer(text: str, awaiting: Optional[str]) -> Optional[Dict[str, Any]]:
    t = _norm(text)
    if awaiting == "nights":
        m = re.fullmatch(r"ל?\s*" + _NUM + r"(?:\s*(?:לילות|לילה|nights?))?", t)
        if m:
            return {"nights": _num(m.group(1))}
    if awaiting in ("return", "depart"):
        m = re.fullmatch(r"(?:[בל]|עד|חזרה)?\s*ה?\s*(\d{1,2})", t)
        if m and 1 <= int(m.group(1)) <= 31:
            return {"ret_day" if awaiting == "return" else "dep_day": int(m.group(1))}
    if awaiting == "ages":
        if re.fullmatch(r"(?:\s*(?:שנתיים|שנה|ו|,|and|&|\d{1,2}))+", t):
            return {"child_ages": [2 if a == "שנתיים" else 1 if a == "שנה" else int(a)
                                   for a in re.findall(r"\d{1,2}|שנתיים|שנה", t)]}
    return None


def parse(query: str, context: Optional[Dict[str, Any]] = None, today: Optional[_dt.date] = None) -> Dict[str, Any]:
    today = today or israel_today()          # Israel's date, never the server's UTC date
    ctx = _ctx_load(context or {})
    awaiting = ctx.pop("_awaiting", None)
    text = (query or "").strip()[:500]
    if ctx.get("hmonth") and awaiting == "depart":      # "י״ד" / "14" as the answer to "באיזה יום בתשרי?"
        mday = re.fullmatch(r"(?:ה\s*)?" + _GEM, _norm(text))
        if mday and _gem_value(mday.group(1)):
            text = "%s ב%s" % (text, HEBREW_MONTH_HE[ctx["hmonth"]])
            ctx.pop("hmonth", None)
    x = _extract(text, today, bool(ctx))
    org_e, dst_e = x.pop("_origin"), x.pop("_dest")
    others_refs = x.pop("_others")
    transport = x.pop("_transport")
    f, s, b, tw, prod = x.pop("_flags")
    only_place = x.pop("_bare")
    unknown, strong_word = x.pop("_unknown"), x.pop("_strong")
    x.pop("_purpose", None)

    if transport and not strong_word and not prod:        # a train, a bus or a taxi: we do not search those, and say so
        return {"is_travel": True, "unsupported": transport, "intent": "unknown", "slots": {}, "context": {},
                "question": None, "awaiting": None, "defaults_used": []}
    if prod:
        msg_intent = None
    elif f:
        msg_intent = "flight"
    elif b:
        msg_intent = "flight"
    elif s:
        msg_intent = "stay"
    elif x["nights"] is not None and not tw and not ctx.get("intent") and (dst_e is not None or ctx.get("destination")):
        msg_intent = "stay"
    elif dst_e is not None and dst_e["kind"] == "region":
        msg_intent = "stay"
    elif dst_e is not None and dst_e["domestic"] and (x["depart"] or x["month"]):
        msg_intent = "stay"
    else:
        msg_intent = None
    if awaiting == "return" and x["depart"] and not x["ret"] and not msg_intent and not dst_e:
        x["ret"], x["depart"] = x["depart"], None
    new = {k: v for k, v in x.items() if v is not None and k != "people"}
    if msg_intent:
        new["intent"] = msg_intent
    if ctx.get("intent") and msg_intent and msg_intent != ctx["intent"] and not dst_e and re.search(
            r"(?<![א-ת])(?:תוסיף|תוסיפי|להוסיף|הוסף|גם|וגם|בנוסף)(?![א-ת])|(?<![a-z])(?:also|add|plus)(?![a-z])", _norm(text)):
        new["intent"], new["also_stay"] = "flight", True               # "תוסיף מלון" / "תוסיף טיסה": a package, flight first
    if b or (f and s):
        new["also_stay"] = True
    if org_e:
        new["origin"] = org_e
    if dst_e:
        new["destination"] = dst_e
        new["extra_places"] = others_refs
    bare = _bare_answer(text, awaiting)
    if bare:
        new.update(bare)
    if x["people"] and x["adults"] is None:
        new["adults"] = max(1, x["people"] - (x["children"] or 0) - (x["infants"] or 0))
        if not x["children"] and not x["infants"] and not x["child_ages"] and x["people"] >= 2:
            new["people_total_only"] = x["people"]         # "4 אנשים": we assume adults and say so

    # Inside an open conversation a message continues it ONLY if it answers it: a date, a place, a traveller count,
    # "כיוון אחד", a travel word... and nothing unexplained around it. Anything else ("מרשל", "כרטיס קול", "דייסון")
    # is a NEW search: the context is dropped and the message is judged on its own, as a first message.
    if ctx:
        specific = org_e or dst_e or any(new.get(k) is not None for k in ("depart", "ret", "ret_day", "dep_day", "month", "holiday", "hmonth"))
        answers = specific or bare or strong_word or any(new.get(k) is not None for k in (
            "nights", "adults", "children", "infants", "child_ages", "rooms", "one_way", "direct_only", "anywhere",
            "family", "budget", "flexible", "cabin", "nights_delta", "time_out", "time_ret", "boards", "amenities", "requests",
            "max_stops", "baggage", "lodging_type", "same_day")) or (msg_intent is not None)
        if prod or not answers or unknown > (1 if specific else 0):
            return parse(query, None, today)

    # merge with the previous turn, unless this is clearly a new request
    fresh = False
    if ctx and not prod and awaiting != "intent":
        if msg_intent and dst_e and ctx.get("destination") and dst_e["ref"] != ctx["destination"]["ref"]:
            fresh = True
        same_dest = bool(dst_e and ctx.get("destination") and dst_e["ref"] == ctx["destination"]["ref"])
        if msg_intent and ctx.get("intent") and msg_intent != ctx["intent"] and dst_e and not same_dest:
            fresh = True
        elif msg_intent and ctx.get("intent") and msg_intent != ctx["intent"] and same_dest and not ctx.get("intent_assumed") and re.search(
                r"(?<![א-ת])ו(?:מלון|לינה|צימר|טיסה)|(?<![א-ת])(?:גם|תוסיף|תוסיפי|בנוסף)(?![א-ת])", _norm(text)):
            new["intent"], new["also_stay"] = "flight", True       # "ומלון ליד הקולוסיאום" after a flight to Rome: a package
    base = {} if (fresh or prod) else ctx
    merged = dict(base)
    merged.update(new)
    if "depart" in new and "month" in merged:
        merged.pop("month", None)
    dep_day = merged.pop("dep_day", None)             # "15" as the answer to "באיזה יום בינואר יוצאים?"
    if dep_day and not merged.get("depart") and merged.get("month"):
        try:
            merged["depart"] = _dt.date(int(merged["month"][:4]), int(merged["month"][5:7]), dep_day)
            merged.pop("month", None)
        except ValueError:
            pass
    if merged.get("ret_day") and merged.get("depart") and not merged.get("ret"):
        d0, day = merged["depart"], merged["ret_day"]
        y, mth = (d0.year, d0.month) if day > d0.day else (d0.year + (d0.month == 12), d0.month % 12 + 1)
        try:
            merged["ret"] = _dt.date(y, mth, day)
            merged.pop("ret_day", None)
            merged.pop("nights", None)
        except ValueError:
            pass
    delta = new.pop("nights_delta", None)
    merged.pop("nights_delta", None)
    if delta:
        if merged.get("depart") and merged.get("ret"):
            merged["ret"] = merged["ret"] + _dt.timedelta(days=delta)
            merged.pop("nights", None)
        elif merged.get("nights"):
            merged["nights"] = merged["nights"] + delta
        else:
            merged["nights"] = delta
    if (new.get("ret") or new.get("ret_day")) and "one_way" not in new and merged.get("one_way"):
        merged["one_way"] = False                      # "תוסיף חזרה ב-8": a return date makes it a round trip
    if new.get("month") and not new.get("depart"):     # "אולי בפברואר": a new month replaces the old dates
        merged.pop("depart", None)
        merged.pop("ret", None)
        merged.pop("ret_day", None)
    if "intent" in new:
        merged.pop("intent_assumed", None)             # the shopper named it: no longer an assumption
    if merged.get("depart"):
        merged.pop("hmonth", None)
        merged.pop("window", None)
    explicit = {k: v for k, v in merged.items() if v is not None}

    intent = explicit.get("intent") or "unknown"
    dest = explicit.get("destination")
    foreign = dest is not None and not dest["domestic"]
    # a foreign place alone ("ברצלונה", "פריז ב-3 במרץ") is travel; a place inside other words ("כדור ברצלונה") is not
    dated = any(explicit.get(k) is not None for k in ("depart", "ret", "month", "holiday", "nights", "window", "hmonth"))
    is_travel = (not prod) and (intent != "unknown" or (foreign and (only_place or bool(base) or dated)) or tw
                                or bool(base and awaiting))
    if is_travel and PRODUCT_PROBE is not None and not base and not strong_word and not any(
            explicit.get(k) is not None for k in ("depart", "ret", "month", "holiday", "nights", "dep_day", "ret_day")):
        try:
            if PRODUCT_PROBE(text):                   # only a place name and the catalogue knows this exact product
                is_travel = False
        except Exception:
            pass
    if not is_travel:
        return {"is_travel": False, "intent": "unknown", "slots": {}, "context": {}, "question": None,
                "awaiting": None, "defaults_used": []}
    if intent == "unknown" and foreign and dated and not tw and not strong_word:
        intent = "flight"                              # "אני וחברה לברלין בסוף השבוע הבא": a trip abroad on dates = a flight
        explicit["intent"], explicit["intent_assumed"] = "flight", True
    slots, defaults = _finish(explicit, intent)
    question, aw = _question(slots, explicit, intent)
    ctx_out = context_dump(explicit)
    if aw:
        ctx_out["_awaiting"] = aw
    return {"is_travel": True, "intent": intent, "slots": slots, "context": ctx_out, "question": question,
            "awaiting": aw, "defaults_used": defaults}


def _finish(e: Dict[str, Any], intent: str) -> Tuple[Dict[str, Any], List[str]]:
    d: List[str] = []
    s = dict(e)
    s["intent"] = intent
    s["also_stay"] = bool(e.get("also_stay"))
    if intent == "flight" and not s.get("origin"):
        s["origin"] = CITY_BY_CODE["TLV"]
        d.append("origin")
    o = s.get("origin")
    if o and o["domestic"] and o["code"] not in ("TLV", "ETM", "HFA"):
        s["origin"] = CITY_BY_CODE["TLV"]
        s["origin_note"] = "שדה התעופה הקרוב: תל אביב"
    if s.get("adults") is None:
        s["adults"] = 2 if intent == "stay" else 1
        d.append("adults")
    ages = list(e.get("child_ages") or [])
    kids, inf_words = e.get("children") or 0, e.get("infants") or 0
    inf_ages = sum(1 for a in ages if a < 2)
    ages_ge2 = len([a for a in ages if a >= 2])
    infants = max(inf_words, inf_ages)
    s["infants"] = infants
    s["children"] = max(kids - inf_ages, ages_ge2)          # "תינוק ופעוט בן 2": the infant word and the child age add up
    s["child_ages"] = ages
    s["unknown_ages"] = max(0, s["children"] - len([a for a in ages if a >= 2]))
    s["rooms"] = e.get("rooms") or 1
    if e.get("rooms") is None:
        d.append("rooms")
    s["flexible"] = bool(e.get("flexible"))
    s["cheapest"] = True            # the order is always "cheapest honest total", never by commission
    s["cheapest_said"] = bool(e.get("cheapest"))
    s["extra_places"] = [BY_REF[r]["name_he"] for r in (e.get("extra_places") or []) if r in BY_REF]
    s["one_way"] = bool(e.get("one_way"))
    s.setdefault("direct_only", None)
    dep, ret, nights = e.get("depart"), e.get("ret"), e.get("nights")
    hr = e.get("holiday_range")
    if (hr and not e.get("window") and not e.get("holiday_label") and dep and not ret and not nights
            and not e.get("one_way") and dep == max(_dt.date.fromisoformat(hr[0]), dep if dep < _dt.date.fromisoformat(hr[0]) else dep)):
        h0, h1 = _dt.date.fromisoformat(hr[0]), _dt.date.fromisoformat(hr[1])
        if (h1 - h0).days >= 1 and dep >= h0:           # a multi-day holiday: stay / fly back by its last day
            ret = h1 + _dt.timedelta(days=1 if intent == "stay" else 0)
            s["holiday_dates_used"] = True
    if e.get("window") and not dep and nights:         # inside a window: start at its beginning, for N nights
        dep = _dt.date.fromisoformat(e["window"][0])
        s["window_start_used"] = True
    if e.get("same_day") and dep and not ret and not s["one_way"]:
        ret, nights = dep, 0                              # a day trip: back on the same day (the time of day is a separate slot)
        s["same_day"] = True
    if dep and ret and not nights and not s.get("same_day"):
        nights = (ret - dep).days
    if dep and nights and not ret and not s["one_way"]:
        ret = dep + _dt.timedelta(days=nights)
    if dep and ret and ret <= dep and not s.get("same_day"):
        ret, nights = None, None
        s["date_conflict"] = True
    s["depart"], s["ret"], s["nights"] = dep, ret, nights
    return s, d


def _question(s: Dict[str, Any], e: Dict[str, Any], intent: str) -> Tuple[Optional[str], Optional[str]]:
    dest = s.get("destination")
    if intent == "unknown":
        return "מחפשים טיסה, מלון (לינה) או שניהם?", "intent"
    if s.get("anywhere") and not dest and intent == "flight":
        if not (s.get("depart") or s.get("month") or e.get("window") or e.get("holiday") or e.get("hmonth")):
            return "באיזה חודש (או באילו תאריכים) לבדוק את היעדים הזולים?", "depart"
        return None, None
    if s.get("anywhere") and not dest:
        return "יש אזור או מדינה שמעניינים אתכם? אפשר לכתוב גם כמה יעדים.", "destination"
    if dest is None and e.get("ski"):
        return "לאן לנסוע לסקי? (יעדי סקי נפוצים מישראל: בולגריה, גאורגיה, אוסטריה, איטליה, צרפת)", "destination"
    if dest is None:
        return ("לאן טסים? (עיר או מדינה)" if intent == "flight" else "באיזו עיר, אזור או מדינה?"), "destination"
    if intent == "flight" and (dest["kind"] in ("region", "town") or dest.get("code") in NO_AIRPORT):
        return "לאיזו עיר טסים? (למשל אילת)", "destination"
    if intent == "flight" and s["origin"]["code"] == dest["gateway"] and e.get("origin") is None:
        return "מאיזה שדה תעופה יוצאים?", "origin"
    if s.get("date_conflict"):
        return "תאריך החזרה צריך להיות אחרי היציאה. מתי חוזרים?", "return"
    if e.get("window") and not s["depart"]:
        w0, w1 = (_dt.date.fromisoformat(x) for x in e["window"])
        return ("לכמה %s? התקופה היא %d.%d–%d.%d.%d; נתחיל מתחילתה (אפשר גם לכתוב תאריך מדויק בתוכה)."
                % ("לילות" if intent == "stay" else "ימים", w0.day, w0.month, w1.day, w1.month, w1.year)), "nights"
    if not s["depart"] and intent == "flight" and s.get("also_stay") and dest and dest.get("code") and dest["kind"] in ("city", "country") \
            and s.get("month") and not e.get("hmonth") and not s.get("window"):
        return None, None                  # "חבילה לרומא במרץ": the cheapest dates of the month are found for them
    if not s["depart"]:
        if e.get("hmonth"):
            mh = HEBREW_MONTH_HE[e["hmonth"]]
            return "באיזה יום %s? (למשל %s ב%s, או תאריך רגיל)" % (("בחודש " if e["hmonth"] == "av" else "ב") + mh if e["hmonth"] != "av" else "באב", gematria(14), mh), "depart"
        if e.get("month"):
            return "באיזה יום ב%s %s?" % (_MON_HE_NAMES[int(e["month"][5:7])], "יוצאים" if intent == "flight" else "נכנסים"), "depart"
        return ("באיזה תאריך יוצאים? (למשל 15 בינואר, או בשבוע הבא)" if intent == "flight"
                else "באיזה תאריך נכנסים? (למשל 15 בינואר, או בסוף השבוע)"), "depart"
    if intent == "stay" and not s["ret"]:
        return "כמה לילות?", "nights"
    if intent == "flight" and not s["ret"] and not s["one_way"]:
        return "ומתי חוזרים? (תאריך, 'אחרי שבוע', או 'כיוון אחד')", "return"
    if (intent == "stay" or s["also_stay"]) and s["unknown_ages"] > 0:
        return "בני כמה הילדים? (למשל 4 ו-9)", "ages"
    if e.get("family") and not (e.get("children") or e.get("adults")):
        return "כמה מבוגרים וכמה ילדים (ובני כמה)?", "passengers"
    return None, None
