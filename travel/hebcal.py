# -*- coding: utf-8 -*-
"""Israel's clock and the Hebrew calendar, offline and dependency-free (no tzdata needed on Windows).

* israel_today(): "today" is the date in Israel (Asia/Jerusalem), never the server's UTC date.
  Israel Summer Time: from the Friday before the last Sunday of March (02:00) to the last Sunday of October (02:00).
* Hebrew calendar: the standard fixed-calendar arithmetic (molad / dehiyyot), checked in tests against known dates
  (Rosh Hashana 12.9.2026, Pesach 22.4.2027, Sukkot 16.10.2027, Purim 23.3.2027, Hanukkah 5.12.2026).
"""
from __future__ import annotations

import datetime as _dt
from typing import Dict, List, Optional, Tuple

# ------------------------------------------------------------------ Israel time


def _last_sunday(year: int, month: int) -> _dt.date:
    d = _dt.date(year, month + 1, 1) - _dt.timedelta(days=1) if month < 12 else _dt.date(year, 12, 31)
    return d - _dt.timedelta(days=(d.weekday() + 1) % 7)


def israel_offset_hours(utc: _dt.datetime) -> int:
    y = utc.year
    start = _dt.datetime.combine(_last_sunday(y, 3) - _dt.timedelta(days=2), _dt.time(0, 0))      # Fri 02:00 IST = 00:00 UTC
    end = _dt.datetime.combine(_last_sunday(y, 10), _dt.time(0, 0)) - _dt.timedelta(hours=1)       # Sun 02:00 IDT = 23:00 UTC
    naive = utc.replace(tzinfo=None) if utc.tzinfo else utc
    return 3 if start <= naive < end else 2


def israel_now(utc: Optional[_dt.datetime] = None) -> _dt.datetime:
    utc = utc or _dt.datetime.now(_dt.timezone.utc)
    if utc.tzinfo is not None:
        utc = utc.astimezone(_dt.timezone.utc)
    return (utc.replace(tzinfo=None) + _dt.timedelta(hours=israel_offset_hours(utc))).replace(tzinfo=None)


def israel_today(utc: Optional[_dt.datetime] = None) -> _dt.date:
    return israel_now(utc).date()


# ------------------------------------------------------------------ Hebrew calendar

def _elapsed(y: int) -> int:
    months = (235 * y - 234) // 19
    parts = 12084 + 13753 * months
    day = months * 29 + parts // 25920
    return day + 1 if (3 * (day + 1)) % 7 < 3 else day


def rosh_hashana(hy: int) -> _dt.date:
    """Gregorian date of 1 Tishrei of Hebrew year hy."""
    a, b, c = _elapsed(hy - 1), _elapsed(hy), _elapsed(hy + 1)
    b += 2 if c - b == 356 else (1 if b - a == 382 else 0)
    return _dt.date.fromordinal(b - 1373427)


def year_length(hy: int) -> int:
    return (rosh_hashana(hy + 1) - rosh_hashana(hy)).days


def is_leap(hy: int) -> bool:
    return year_length(hy) > 355


def month_keys(hy: int) -> List[str]:
    k = ["tishrei", "cheshvan", "kislev", "tevet", "shvat"]
    k += ["adar1", "adar2"] if is_leap(hy) else ["adar2"]
    return k + ["nisan", "iyar", "sivan", "tammuz", "av", "elul"]


def month_length(hy: int, key: str) -> int:
    n = year_length(hy)
    if key == "cheshvan":
        return 30 if n in (355, 385) else 29
    if key == "kislev":
        return 29 if n in (353, 383) else 30
    return {"tishrei": 30, "tevet": 29, "shvat": 30, "adar1": 30, "adar2": 29, "nisan": 30, "iyar": 29,
            "sivan": 30, "tammuz": 29, "av": 30, "elul": 29}[key]


def hebrew_to_greg(hy: int, key: str, day: int) -> Optional[_dt.date]:
    keys = month_keys(hy)
    if key not in keys or not 1 <= day <= month_length(hy, key):
        return None
    offset = sum(month_length(hy, k) for k in keys[:keys.index(key)])
    return rosh_hashana(hy) + _dt.timedelta(days=offset + day - 1)


def hebrew_year_of(d: _dt.date) -> int:
    return d.year + 3760 if d < rosh_hashana(d.year + 3761) else d.year + 3761


def next_hebrew_date(key: str, day: int, today: _dt.date) -> Optional[_dt.date]:
    """The first occurrence of day/month on or after today (the current Hebrew year, else the next)."""
    hy = hebrew_year_of(today)
    for y in (hy, hy + 1, hy + 2):
        d = hebrew_to_greg(y, key, day)
        if d and d >= today:
            return d
    return None


HEBREW_MONTH_HE = {"tishrei": "תשרי", "cheshvan": "חשוון", "kislev": "כסלו", "tevet": "טבת", "shvat": "שבט",
                   "adar1": "אדר א׳", "adar2": "אדר", "nisan": "ניסן", "iyar": "אייר", "sivan": "סיוון",
                   "tammuz": "תמוז", "av": "אב", "elul": "אלול"}


def gematria(n: int) -> str:
    """Day number as Hebrew letters with gershayim: 14 -> י״ד, 15 -> ט״ו, 30 -> ל׳."""
    if not 1 <= n <= 30:
        return str(n)
    if n in (15, 16):
        letters = "טו" if n == 15 else "טז"
    else:
        ones = "אבגדהוזחט"
        tens = {10: "י", 20: "כ", 30: "ל"}
        t, o = (n // 10) * 10, n % 10
        letters = (tens.get(t, "") if t else "") + (ones[o - 1] if o else "")
    return letters + "׳" if len(letters) == 1 else letters[:-1] + "״" + letters[-1]


# ------------------------------------------------------------------ holidays
# key -> (month, first day, length in days). Israeli lengths (one-day Yom Tov outside Israel is not used).
HOLIDAYS: Dict[str, Tuple[str, int, int]] = {
    "pesach": ("nisan", 15, 7), "purim": ("adar2", 14, 1), "shavuot": ("sivan", 6, 1), "rosh": ("tishrei", 1, 2),
    "yomkippur": ("tishrei", 10, 1), "sukkot": ("tishrei", 15, 8), "hanukkah": ("kislev", 25, 8),
}
HOLIDAY_HE = {"season": "תקופה", "pesach": "פסח", "sukkot": "סוכות", "rosh": "ראש השנה", "hanukkah": "חנוכה", "purim": "פורים",
              "shavuot": "שבועות", "yomkippur": "יום כיפור"}


def holiday_dates(key: str, today: _dt.date) -> Optional[Tuple[_dt.date, _dt.date]]:
    """(first day, last day) of the next occurrence that has not ended yet."""
    month, day, n = HOLIDAYS[key]
    hy = hebrew_year_of(today)
    for y in (hy - 1, hy, hy + 1, hy + 2):
        a = hebrew_to_greg(y, month, day)
        if a is None:
            continue
        b = a + _dt.timedelta(days=n - 1)
        if b >= today:
            return a, b
    return None


def chol_hamoed(key: str, today: _dt.date) -> Optional[Tuple[_dt.date, _dt.date]]:
    """Intermediate days: Pesach 16-20 Nisan, Sukkot 16-21 Tishrei (the next one that has not ended)."""
    month, last = ("nisan", 20) if key == "pesach" else ("tishrei", 21)
    hy = hebrew_year_of(today)
    for y in (hy - 1, hy, hy + 1, hy + 2):
        a, b = hebrew_to_greg(y, month, 16), hebrew_to_greg(y, month, last)
        if a and b and b >= today:
            return a, b
    return None
