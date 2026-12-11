# -*- coding: utf-8 -*-
"""Run:  C:\\Users\\User\\AppData\\Local\\Python\\bin\\python.exe -m travel.tests.test_travel   (from the repo root)
Also collectable by pytest.  Python 3.9, no network."""
from __future__ import annotations

import datetime as dt
import os

os.environ["TRAVEL_LIVE"] = "0"      # this suite never goes out: all live sources off
import sys
from urllib.parse import parse_qs, urlparse

from travel.answer import answer
from travel.parser import parse
from travel.tests.cases import CASES, MULTI

TODAY = dt.date(2026, 12, 10)


def _tw(t):
    return (t["from"], t["to"]) if t else None


class env_off:
    def __enter__(self):
        self.old = os.environ.get("TRAVEL_LIVE")
        os.environ["TRAVEL_LIVE"] = "0"

    def __exit__(self, *a):
        if self.old is None:
            os.environ.pop("TRAVEL_LIVE", None)
        else:
            os.environ["TRAVEL_LIVE"] = self.old


def view(r):
    s, ctx = r["slots"], r["context"]
    iso = lambda d: d.isoformat() if d else None
    v = {"travel": r["is_travel"], "intent": r["intent"], "aw": r["awaiting"]}
    if r["is_travel"]:
        d, o = s.get("destination"), s.get("origin")
        v.update(dest=d["ref"] if d else None, origin=o["ref"] if o else None, dep=iso(s.get("depart")),
                 ret=iso(s.get("ret")), nights=s.get("nights"), adults=s["adults"], kids=s["children"],
                 inf=s["infants"], ages=s["child_ages"], rooms=s["rooms"], direct=s.get("direct_only"),
                 oneway=s["one_way"], month=s.get("month"), flex=s["flexible"], approx=bool(s.get("approx")),
                 also=s["also_stay"], baggage=s.get("baggage"), max_stops=s.get("max_stops"), cabin=s.get("cabin"), tout=_tw(s.get("time_out")), tret=_tw(s.get("time_ret")), boards=s.get("boards") or None, amenities=s.get("amenities") or None)
        b = s.get("budget")
        v.update(budget=b["amount"] if b else None, cur=b["currency"] if b else None, per=b["per"] if b else None)
    return v


def check(exp, r):
    got = view(r)
    bad = {k: (e, got.get(k)) for k, e in exp.items() if got.get(k) != e}
    return bad


def run_cases():
    fails = []
    for q, exp in CASES:
        bad = check(exp, parse(q, None, TODAY))
        if bad:
            fails.append((q, bad))
    return fails


def run_multi():
    fails = []
    for msgs, exp in MULTI:
        ctx = None
        r = None
        for m in msgs:
            r = parse(m, ctx, TODAY)
            ctx = r["context"]
        bad = check(exp, r)
        if bad:
            fails.append((msgs, bad))
    return fails


def test_cases():
    assert len(CASES) >= 150
    f = run_cases()
    assert not f, "\n".join("%r -> %r" % x for x in f)


def test_multi_turn():
    f = run_multi()
    assert not f, "\n".join("%r -> %r" % x for x in f)


def test_one_question_only():
    for q, _ in CASES:
        r = parse(q, None, TODAY)
        assert r["question"] is None or (r["question"].count("?") <= 1 and "\n" not in r["question"]), q


def _links_for(env):
    old = {k: os.environ.get(k) for k in env}
    for k, v in env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        out = []
        for q, exp in CASES:
            a = answer(q, None, TODAY)
            for c in a["providers"] + a["other"]:
                out.append((q, a, c))
        return out
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_links_wellformed_and_params():
    env = {"TRAVELPAYOUTS_MARKER": "", "BOOKING_AID": None, "AGODA_CID": None, "EXPEDIA_CAMREF": None, "TRAVEL_ENABLE_UNVERIFIED": None}
    rows = _links_for(env)
    assert len(rows) > 200
    for q, a, c in rows:
        u = urlparse(c["url"])
        assert u.scheme == "https" and u.netloc and " " not in c["url"], c["url"]
        qs = parse_qs(u.query)
        assert qs["utm_source"] == ["actolyx"], c["url"]
        assert c["affiliate"] is False and c["price_note"] == "המחיר נבדק באתר הספק"
        sl = a["slots"]
        if c["id"] == "booking":
            assert u.netloc == "www.booking.com" and u.path == "/searchresults.html"
            assert qs["selected_currency"] == ["ILS"] and qs["ss"][0] and "aid" not in qs
            assert qs["group_adults"] == [str(sl["adults"])] and qs["no_rooms"] == [str(sl["rooms"])]
            if sl["depart"] and sl["return"]:
                assert qs["checkin"] == [sl["depart"]] and qs["checkout"] == [sl["return"]]
                dt.date.fromisoformat(qs["checkin"][0])
            kids = sl["children"] + sl["infants"]
            assert int(qs.get("group_children", ["0"])[0]) == kids and len(qs.get("age", [])) == kids
        elif c["id"] == "expedia":
            assert u.netloc == "www.expedia.com" and qs["currency"] == ["ILS"] and "camref" not in qs
            assert qs["adults"] == [str(sl["adults"])]
        elif c["id"] == "aviasales":
            assert u.netloc == "www.aviasales.com" and u.path.startswith("/search/") and "marker" not in qs
            p = u.path[len("/search/"):]
            assert p.startswith(sl["origin"]["code"]) and sl["destination"]["code"] is not None
            if sl["depart"]:
                assert p[3:7] == sl["depart"][8:10] + sl["depart"][5:7]
        elif c["id"] == "agoda":
            raise AssertionError("agoda must be off by default")
        elif c["id"] in ("elal", "israir", "arkia", "google_flights", "google_hotels", "kiwi"):
            assert c["kind"] == "other"


def test_partner_ids_from_env():
    env = {"TRAVELPAYOUTS_MARKER": "m123", "BOOKING_AID": "a456", "AGODA_CID": "c789", "EXPEDIA_CAMREF": "x1",
           "TRAVEL_ENABLE_UNVERIFIED": "1", "BOOKING_LABEL": None}
    seen = set()
    for q, a, c in _links_for(env):
        qs = parse_qs(urlparse(c["url"]).query)
        want = {"aviasales": ("marker", "m123"), "booking": ("aid", "a456"), "agoda": ("cid", "c789"),
                "expedia": ("camref", "x1")}.get(c["id"])
        if want:
            seen.add(c["id"])
            assert qs[want[0]] == [want[1]] and c["affiliate"] is True and qs["utm_source"] == ["actolyx"], c["url"]
    assert seen == {"aviasales", "booking", "agoda", "expedia"}


def test_default_marker_is_the_owners_public_id():
    old = os.environ.pop("TRAVELPAYOUTS_MARKER", None)
    try:
        a = answer("טיסה לסופיה ב-15 בינואר כיוון אחד", None, TODAY)
        c = [x for x in a["providers"] if x["id"] == "aviasales"][0]
        assert parse_qs(urlparse(c["url"]).query)["marker"] == ["819940"] and c["affiliate"] is True
    finally:
        if old is not None:
            os.environ["TRAVELPAYOUTS_MARKER"] = old


def test_extras_and_kiwi_only_from_pasted_links():
    keys = ["TRAVEL_LINK_%s_%s" % (k, f) for k in ("KIWI", "CAR", "TRANSFER", "ESIM", "ATTRACTIONS") for f in ("URL", "NAME")]
    old = {k: os.environ.pop(k, None) for k in keys}
    try:
        q = "טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר"
        base = answer(q, None, TODAY)
        assert base["extras"] == [] and "kiwi" not in [c["id"] for c in base["other"]]
        os.environ.update({"TRAVEL_LINK_ESIM_URL": "https://tp.media/r?x=1", "TRAVEL_LINK_ESIM_NAME": "Airalo",
                           "TRAVEL_LINK_CAR_URL": "https://tp.media/r?x=2", "TRAVEL_LINK_CAR_NAME": "Localrent",
                           "TRAVEL_LINK_KIWI_URL": "https://tp.media/r?x=3", "TRAVEL_LINK_KIWI_NAME": "Kiwi.com",
                           "TRAVEL_LINK_TRANSFER_URL": "http://insecure.example/x", "TRAVEL_LINK_TRANSFER_NAME": "X",
                           "TRAVEL_LINK_ATTRACTIONS_URL": "https://tp.media/r?x=4"})          # no name -> no card
        a = answer(q, None, TODAY)
        assert [(c["id"], c["name"], c["title"]) for c in a["extras"]] == [("car", "Localrent", "השכרת רכב"), ("esim", "Airalo", 'eSIM לחו"ל')]
        assert all(c["kind"] == "extra" and c["url"].startswith("https://tp.media/") for c in a["extras"])
        assert [c["id"] for c in a["other"]] == sorted(c["id"] for c in a["other"]) and "kiwi" in [c["id"] for c in a["other"]]
        assert a["providers"] == base["providers"]                                  # extras never touch the results
        assert answer("מלון באילת 19-21 בינואר", None, TODAY)["extras"] == []        # not for stays in Israel
        assert answer("טיסה לאתונה ב-21 בינואר", None, TODAY)["extras"] == []        # not while a question is open
        assert answer("מקרר סמסונג", None, TODAY)["extras"] == []
    finally:
        for k in keys:
            os.environ.pop(k, None)
            if old[k] is not None:
                os.environ[k] = old[k]


def test_product_probe_guards_place_names():
    from travel import parser as pr
    seen = []
    pr.PRODUCT_PROBE = lambda q: (seen.append(q), q in ("פוקט", "milano", "פריז"))[1]
    try:
        assert answer("פוקט", None, TODAY)["is_travel"] is False                 # a product the catalogue knows
        assert answer("milano", None, TODAY)["is_travel"] is False
        assert answer("פוקט ב-3 במרץ", None, TODAY)["is_travel"] is True         # a date makes it travel
        assert answer("טיסה לפוקט", None, TODAY)["is_travel"] is True             # a travel word makes it travel
        assert answer("ברצלונה", None, TODAY)["is_travel"] is True               # the catalogue says nothing: travel
        assert answer("פריז", None, TODAY)["is_travel"] is False
        assert "טיסה לפוקט" not in seen and "פוקט ב-3 במרץ" not in seen         # no catalogue call when not needed
    finally:
        pr.PRODUCT_PROBE = lambda q: 1 / 0
        assert answer("פוקט", None, TODAY)["is_travel"] is True                   # a failing probe never breaks travel
        pr.PRODUCT_PROBE = None


def test_hebrew_calendar_and_israel_clock():
    from travel import hebcal as h
    D = dt.date
    # known civil dates (Rosh Hashana, Pesach, Sukkot, Purim, Shavuot, Hanukkah, 9 Av)
    assert [h.rosh_hashana(y) for y in (5784, 5785, 5786, 5787, 5788)] == [
        D(2023, 9, 16), D(2024, 10, 3), D(2025, 9, 23), D(2026, 9, 12), D(2027, 10, 2)]
    assert h.holiday_dates("pesach", D(2025, 1, 1)) == (D(2025, 4, 13), D(2025, 4, 19))
    assert h.holiday_dates("pesach", D(2026, 12, 10)) == (D(2027, 4, 22), D(2027, 4, 28))
    assert h.holiday_dates("sukkot", D(2026, 12, 10)) == (D(2027, 10, 16), D(2027, 10, 23))
    assert h.holiday_dates("purim", D(2026, 12, 10)) == (D(2027, 3, 23), D(2027, 3, 23))
    assert h.holiday_dates("shavuot", D(2026, 12, 10)) == (D(2027, 6, 11), D(2027, 6, 11))
    assert h.holiday_dates("hanukkah", D(2026, 12, 10)) == (D(2026, 12, 5), D(2026, 12, 12))      # today is inside it
    assert h.hebrew_to_greg(5785, "av", 9) == D(2025, 8, 3) and h.is_leap(5787) and not h.is_leap(5786)
    assert h.hebrew_year_of(D(2026, 9, 11)) == 5786 and h.hebrew_year_of(D(2026, 9, 12)) == 5787
    assert [h.gematria(n) for n in (1, 9, 14, 15, 16, 20, 25, 30)] == ["א׳", "ט׳", "י״ד", "ט״ו", "ט״ז", "כ׳", "כ״ה", "ל׳"]
    # Israel's clock, never UTC: 22:30 UTC on 10 Dec is already 11 Dec in Israel (winter = UTC+2)
    U = dt.timezone.utc
    assert h.israel_today(dt.datetime(2026, 12, 10, 21, 59, tzinfo=U)) == D(2026, 12, 10)
    assert h.israel_today(dt.datetime(2026, 12, 10, 22, 0, tzinfo=U)) == D(2026, 12, 11)
    assert h.israel_today(dt.datetime(2026, 7, 1, 20, 59, tzinfo=U)) == D(2026, 7, 1)       # summer = UTC+3
    assert h.israel_today(dt.datetime(2026, 7, 1, 21, 0, tzinfo=U)) == D(2026, 7, 2)
    assert h.israel_offset_hours(dt.datetime(2026, 3, 26, 23, 59)) == 2 and h.israel_offset_hours(dt.datetime(2026, 3, 27, 0, 0)) == 3
    assert h.israel_offset_hours(dt.datetime(2026, 10, 24, 22, 59)) == 3 and h.israel_offset_hours(dt.datetime(2026, 10, 24, 23, 0)) == 2
    assert parse("טיסה לרומא מחר", None)["slots"]["depart"] == h.israel_today() + dt.timedelta(days=1)   # default "today" = Israel's
    a = answer("טיסה לרומא בי\"ד בניסן חזרה בכ\"א בניסן", None, TODAY)
    assert a["slots"]["heb_dates"] == [{"label": "י״ד בניסן", "iso": "2027-04-21"}, {"label": "כ״א בניסן", "iso": "2027-04-28"}]
    assert "י״ד בניסן = 21.4.2027" in a["understood"] and "כ״א בניסן = 28.4.2027" in a["understood"]
    b = answer("מלון באילת בחול המועד פסח", None, TODAY)
    assert "חול המועד פסח: 23.4.2027–27.4.2027 (תאריך משוער)" in b["understood"]


def test_common_words_are_never_places():
    from travel import parser as pr
    from travel.commonwords import ENGLISH, WORDS
    bad = []
    for w in WORDS.split() + ENGLISH:
        for pre in ("", "ל", "ב", "מ", "ה", "ו", "ש"):
            for fuzzy in (False, True):
                if pr._find_places([pre + w], fuzzy):
                    bad.append((pre + w, fuzzy))
    assert not bad, bad[:10]
    # a typo of a place still works next to a strong travel word, and only then
    assert answer("טיסה לבארצלונה ב-3 במרץ", None, TODAY)["slots"]["destination"]["name_he"] == "ברצלונה"
    assert answer("בארצלונה", None, TODAY)["is_travel"] is False


def test_notes_and_cheapest_are_shown():
    a = answer("טיסה לאמסטרדם ומשם לפריז", None, TODAY)
    assert a["slots"]["destination"]["name_he"] == "אמסטרדם" and a["slots"]["extra_places"] == ["פריז"]
    assert a["notes"] == ["ביקשתם כמה יעדים. בשלב זה אנחנו מחפשים יעד אחד בכל חיפוש — חיפשנו את אמסטרדם; את פריז אפשר לחפש בנפרד."]
    assert answer("טיסה לאמסטרדם ב-3 במרץ", None, TODAY)["notes"] == []
    assert answer("מלון באילת זול ל-2 לילות מחר", None, TODAY)["understood"].count("הכי זול (ממוין לפי מחיר)") == 1
    assert "הכי זול" not in answer("מלון באילת ל-2 לילות מחר", None, TODAY)["understood"]
    assert answer("מקרר", None, TODAY)["notes"] == []


def test_no_airport_place_is_not_shown_as_a_flight_destination():
    for q, name in (("טיסה לטבריה", "טבריה"), ("טיסה לצפון", "צפון"), ("טיסה לנצרת", "נצרת"), ("טיסה לירושלים", "ירושלים"),
                    ("טיסה לים המלח", "ים המלח")):
        a = answer(q, None, TODAY)
        assert a["understood"].startswith("טיסה: יעד לא נבחר (%s — אין שדה תעופה)" % name), (q, a["understood"])
        assert a["question"] and a["providers"] == [] and "←" not in a["understood"]
    assert answer("טיסה לאילת", None, TODAY)["understood"].startswith("טיסה: תל אביב ← אילת")


def test_special_requests_are_noted_not_dropped():
    a = answer("מלון באילת 24 בדצמבר עד 31 בדצמבר לזוג עם כלב", None, TODAY)
    assert a["slots"]["requests"] == ["pets"]
    assert a["notes"] == ["ביקשתם להגיע עם בעל חיים. אין לנו מידע אם המלון מקבל בעלי חיים — כדאי לבדוק מול המלון לפני ההזמנה."]
    b = answer("מלון באילת 24-26.12 חניה כשר נגיש", None, TODAY)
    assert b["slots"]["requests"] == ["access", "parking", "kosher"]
    assert len(b["notes"]) == 3 and b["notes"][0].startswith("ביקשתם") and "המלון" in b["notes"][0]
    f = answer("טיסה לאתונה ב-3 במרץ כיוון אחד עם כלב", None, TODAY)
    assert f["notes"] == ["ביקשתם להגיע עם בעל חיים. אין לנו מידע על הובלת בעל חיים בטיסה — כדאי לבדוק מול חברת התעופה לפני ההזמנה."]
    assert answer("מלון באילת 24-26.12", None, TODAY)["notes"] == []


def test_assumed_flight_is_stated_and_can_be_changed():
    a = answer("אני וחברה לברלין בסוף השבוע הבא", None, TODAY)
    assert a["intent"] == "flight" and a["slots"]["adults"] == 2 and a["slots"]["intent_assumed"] is True
    assert a["notes"][0].startswith("הנחנו שאתם מחפשים טיסה")
    h = answer("מלון בברלין", a["context"], TODAY)                    # the shopper names it: a stay, no longer an assumption
    assert h["intent"] == "stay" and h["slots"]["intent_assumed"] is False and h["notes"] == []
    assert answer("טיסה לברלין בסוף השבוע הבא", None, TODAY)["slots"]["intent_assumed"] is False


def test_weekend_depends_on_the_weekday_we_are_in():
    D = dt.date
    cases = [  # (today, weekday name, this weekend, next weekend)
        (D(2026, 12, 6), "Sun", (D(2026, 12, 10), D(2026, 12, 12)), (D(2026, 12, 17), D(2026, 12, 19))),
        (D(2026, 12, 9), "Wed", (D(2026, 12, 10), D(2026, 12, 12)), (D(2026, 12, 17), D(2026, 12, 19))),
        (D(2026, 12, 10), "Thu", (D(2026, 12, 10), D(2026, 12, 12)), (D(2026, 12, 17), D(2026, 12, 19))),
        (D(2026, 12, 11), "Fri", (D(2026, 12, 11), D(2026, 12, 12)), (D(2026, 12, 17), D(2026, 12, 19))),
        (D(2026, 12, 12), "Sat", (D(2026, 12, 17), D(2026, 12, 19)), (D(2026, 12, 17), D(2026, 12, 19))),
        (D(2026, 12, 13), "Sun", (D(2026, 12, 17), D(2026, 12, 19)), (D(2026, 12, 24), D(2026, 12, 26))),
    ]
    for today, name, this_w, next_w in cases:
        a = parse("מלון באילת בסוף השבוע", None, today)["slots"]
        b = parse("מלון באילת בסוף השבוע הבא", None, today)["slots"]
        assert (a["depart"], a["ret"]) == this_w, (name, "this", a["depart"], a["ret"])
        assert (b["depart"], b["ret"]) == next_w, (name, "next", b["depart"], b["ret"])
    # the case from the live site: Friday 11.12.2026, "בסוף השבוע הבא" = 17-19.12 (not 24-26.12)
    f = parse("אני וחברה לברלין בסוף השבוע הבא", None, D(2026, 12, 11))["slots"]
    assert (f["depart"], f["ret"]) == (D(2026, 12, 17), D(2026, 12, 19))


def test_unsupported_transport_is_answered_not_misread_as_a_stay():
    a = answer("רכבת לירושלים מחר", None, TODAY)
    assert a["is_travel"] is True and a["status"] == "unsupported" and a["question"] is None and a["providers"] == []
    assert a["notes"] == ["אין לנו חיפוש רכבות. לוחות זמנים וכרטיסים אצל רכבת ישראל."]
    assert a["other"][0]["url"].startswith("https://www.rail.co.il?utm_source=actolyx") and a["other"][0]["name"] == "רכבת ישראל"
    assert answer("אוטובוס לאילת", None, TODAY)["notes"][0].startswith("אין לנו חיפוש אוטובוסים")
    assert answer("מונית משדה התעופה", None, TODAY)["other"] == []
    assert answer("מלון בירושלים ליד הרכבת", None, TODAY)["intent"] == "stay"          # a stay word keeps it a stay
    assert answer("כרטיס רכבת לתל אביב", None, TODAY)["status"] == "unsupported"
    for q in ("צעצוע רכבת", "רכבת צעצוע לילדים", "מזרן לאוטובוס"):                    # product searches stay products
        assert answer(q, None, TODAY)["is_travel"] is False, q


def test_cabin_is_stated_at_once():
    a = answer("טיסה לניו יורק באוקטובר ל-3 אנשים במחלקת עסקים", None, TODAY)
    assert a["status"] == "needs_clarification" and "מחלקת עסקים" in a["understood"]
    assert a["notes"] == ["הנחנו ש-3 האנשים כולם מבוגרים. אם יש ילדים או תינוקות — כתבו כמה ובני כמה (המחיר משתנה לפי הגיל).",
                          "ביקשתם מחלקת עסקים. נחפש רק בישראייר (אצלה אפשר לסנן לפי מחלקה); באל על ובקישורים לאתרים האחרים לא סיננו — צריך לבדוק שם בעצמכם."]
    assert answer("טיסה לניו יורק באוקטובר מחלקה ראשונה", None, TODAY)["notes"][0].startswith("ביקשתם מחלקה ראשונה")
    assert answer("טיסה לניו יורק באוקטובר", None, TODAY)["notes"] == []
    assert answer("מלון באילת 19-21.1", None, TODAY)["notes"] == []


def test_same_day_return_and_people_total_notes():
    a = answer("טיסה לאתונה ביום חמישי הבא ולחזור באותו יום בערב", None, TODAY)
    assert a["status"] == "ready" and a["slots"]["return"] == a["slots"]["depart"] == "2026-12-17" and a["slots"]["nights"] == 0
    assert "חזרה באותו יום" in a["understood"] and "חזרה בערב" in a["understood"]
    b = answer("מלון לארבעה בני אדם באילת בינואר", None, TODAY)
    assert b["slots"]["adults"] == 4 and b["notes"] == ["הנחנו ש-4 האנשים כולם מבוגרים. אם יש ילדים או תינוקות — כתבו כמה ובני כמה (המחיר משתנה לפי הגיל)."]
    assert answer("מלון באילת 19-21.1 לארבעה מבוגרים", None, TODAY)["notes"] == []
    assert answer("מלון ל-3 אנשים כולל ילד בן 5 באילת 19-21.1", None, TODAY)["notes"] == []


def test_season_window_is_stated():
    a = answer("מלון ביוון בקיץ לשבועיים", None, TODAY)
    assert "בקיץ: 1.7.2027–31.8.2027 (תאריך משוער)" in a["understood"]
    assert answer("טיסה לפריז בקיץ", None, TODAY)["question"].startswith("לכמה ימים? התקופה היא 1.7–31.8.2027")


def test_summary_shows_stops_baggage_ages_and_lodging_note():
    a = answer("טיסה לברלין ב-3 במרץ כיוון אחד עם מעבר אחד בלי מזוודה", None, TODAY)
    assert a["intent"] == "flight" and "עד מעבר אחד" in a["understood"] and "בלי מזוודה" in a["understood"]
    assert any(n.startswith("ביקשתם בלי מזוודה") for n in a["notes"]) and any(n.startswith("ביקשתם עד מעבר אחד") for n in a["notes"])
    b = answer("מלון באילת 19-21.1 קרוב לים עם ילד בן 5", None, TODAY)
    assert "2 מבוגרים, ילד אחד (בן 5)" in b["understood"] and b["understood"].endswith("חוף")
    assert b["slots"]["amenities"] == ["BEACH"]
    c = answer("מלון באילת 19-21.1 2 ילדים בני 4 ו-9", None, TODAY)
    assert "2 מבוגרים, 2 ילדים (בני 4 ו-9)" in c["understood"]
    z = answer("צימר ברמת הגולן בחנוכה", None, TODAY)
    assert z["notes"] == ["ביקשתם צימר. אין לנו חיפוש חי של צימרים, וילות ודירות — מה שמוצג הוא מלונות פתאל (אם יש באזור) והקישורים לאתרי ההזמנה, שם אפשר לבחור סוג מקום."]
    assert answer("מלון באילת 19-21.1", None, TODAY)["notes"] == []


def test_phrasings():
    from travel.tests.phrasings import CASES as PH
    assert len(PH) >= 100
    bad = []
    for q, intent, dest, ex in PH:
        r = parse(q, None, TODAY)
        if intent is None:
            if r["is_travel"]:
                bad.append((q, "should not be travel"))
            continue
        if not r["is_travel"]:
            bad.append((q, "not travel"))
            continue
        if intent != "unknown" and r["intent"] != intent:
            bad.append((q, "intent " + r["intent"]))
        d = r["slots"].get("destination")
        if dest and (d or {}).get("name_he") != dest:
            bad.append((q, "dest %s" % (d or {}).get("name_he")))
        for k, v in ex.items():
            if r["slots"].get(k) != v:
                bad.append((q, "%s=%s" % (k, r["slots"].get(k))))
    assert not bad, bad[:12]


def test_ski_note_and_question():
    a = answer("חופשת סקי בבולגריה", None, TODAY)
    assert a["slots"]["ski"] is True and a["notes"][0].startswith("ביקשתם חופשת סקי. אין לנו מידע על אתרי סקי")
    q = answer("טיסה לחופשת סקי", None, TODAY)["question"]
    assert q == "לאן לנסוע לסקי? (יעדי סקי נפוצים מישראל: בולגריה, גאורגיה, אוסטריה, איטליה, צרפת)"
    assert answer("חליפת סקי לילדים", None, TODAY)["notes"] == []


def test_phrasings_second_batch():
    from travel.tests.phrasings2 import CASES as PH
    assert len(PH) >= 120
    bad = []
    for q, intent, dest, ex in PH:
        r = parse(q, None, TODAY)
        if intent == "unsupported":
            if r.get("unsupported") != "dayspa":
                bad.append((q, "not answered as unsupported"))
            continue
        if intent is None:
            if r["is_travel"]:
                bad.append((q, "should not be travel"))
            continue
        if not r["is_travel"]:
            bad.append((q, "not travel"))
            continue
        if intent != "unknown" and r["intent"] != intent:
            bad.append((q, "intent " + r["intent"]))
        d = r["slots"].get("destination")
        if dest and (d or {}).get("name_he") != dest:
            bad.append((q, "dest %s" % (d or {}).get("name_he")))
        for k, v in ex.items():
            if r["slots"].get(k) != v:
                bad.append((q, "%s=%s" % (k, r["slots"].get(k))))
    assert not bad, bad[:12]
    a = answer("יום ספא בים המלח", None, TODAY)
    assert a["status"] == "unsupported" and a["notes"][0].startswith("אין לנו חיפוש ימי ספא או ימי כיף בלי לינה")
    assert answer("צימר עם ג'קוזי בצפון 24-26.12", None, TODAY)["slots"]["requests"] == ["jacuzzi"]


def test_phrasings_third_batch_and_followups():
    from travel.tests.phrasings3 import CASES as PH, CONVOS
    bad = []
    for q, intent, dest, ex in PH:
        r = parse(q, None, TODAY)
        if intent is None:
            if r["is_travel"]:
                bad.append((q, "should not be travel"))
            continue
        if not r["is_travel"]:
            bad.append((q, "not travel"))
            continue
        if intent != "unknown" and r["intent"] != intent:
            bad.append((q, "intent " + r["intent"]))
        d = r["slots"].get("destination")
        if dest and (d or {}).get("name_he") != dest:
            bad.append((q, "dest %s" % (d or {}).get("name_he")))
        for k, v in ex.items():
            if k == "also_stay" and r["slots"].get("also_stay") != v:
                bad.append((q, "also_stay"))
            elif k != "also_stay" and r["slots"].get(k) != v:
                bad.append((q, "%s=%s" % (k, r["slots"].get(k))))
    for msgs, exp in CONVOS:
        ctx, r = None, None
        for m in msgs:
            r = parse(m, ctx, TODAY)
            ctx = r["context"]
        got = view(r)
        miss = {k: (e, got.get(k)) for k, e in exp.items() if got.get(k) != e}
        if miss:
            bad.append((" > ".join(msgs), miss))
    assert not bad, bad[:10]


def test_package_estimate_and_summary():
    with env_off():
        a = answer("טיסה ומלון לפריז 10-14 במרץ זוג", None, TODAY)
    assert a["understood"].startswith("טיסה + מלון: תל אביב ← פריז | יציאה 10.03.2027 | חזרה 14.03.2027")


def test_expedia_link_carries_children():
    a = answer("מלון בפריז 10-14 במרץ זוג ושני ילדים בני 5 ו-8", None, TODAY)
    u = next(c["url"] for c in a["providers"] if c["id"] == "expedia")
    assert "children=1_5%2C1_8" in u and "adults=2" in u and "startDate=2027-03-10" in u


def test_spoken_hebrew_phrasings():
    from travel.tests.phrasings4 import CASES as PH
    bad = []
    for q, intent, dest, ex in PH:
        r = parse(q, None, TODAY)
        if not r["is_travel"]:
            bad.append((q, "not travel")); continue
        s = r["slots"]
        if intent != "unknown" and r["intent"] != intent:
            bad.append((q, "intent " + r["intent"]))
        if dest != "?" and (s.get("destination") or {}).get("name_he") != dest:
            bad.append((q, "dest %s" % (s.get("destination") or {}).get("name_he")))
        for k, v in ex.items():
            if k == "dm":
                if not str(s.get("depart") or s.get("month") or "").startswith(v):
                    bad.append((q, "date %s" % (s.get("depart") or s.get("month"))))
            elif k == "q":
                if not r.get("question"):
                    bad.append((q, "no question"))
            elif s.get(k) != v:
                bad.append((q, "%s=%s" % (k, s.get(k))))
    assert len(PH) >= 50 and not bad, bad[:10]


def test_spoken_hebrew_hotels():
    from travel.tests.phrasings5 import CASES as PH
    keys = {"am": "amenities", "rq": "requests", "bd": "boards"}
    bad = []
    for q, dest, ex in PH:
        r = parse(q, None, TODAY)
        s = r["slots"]
        if not r["is_travel"] or r["intent"] != "stay":
            bad.append((q, "intent")); continue
        if (s.get("destination") or {}).get("name_he") != dest:
            bad.append((q, "dest %s" % (s.get("destination") or {}).get("name_he")))
        for k, v in ex.items():
            if k == "dm":
                if not str(s.get("depart") or "").startswith(v):
                    bad.append((q, "date"))
            elif k in keys:
                if sorted(s.get(keys[k]) or []) != sorted(v):
                    bad.append((q, "%s=%s" % (k, s.get(keys[k]))))
            elif s.get(k) != v:
                bad.append((q, "%s=%s" % (k, s.get(k))))
    assert len(PH) >= 40 and not bad, bad[:10]


def test_twenty_multi_message_conversations():
    from travel.tests.phrasings6 import CONVOS as CV
    bad = []
    for msgs, exp in CV:
        ctx, r = None, None
        for m in msgs:
            r = parse(m, ctx, dt.date(2026, 12, 11))
            ctx = r["context"]
        miss = check(exp, r)
        if miss:
            bad.append((" > ".join(msgs), miss))
    assert len(CV) == 20 and not bad, bad[:5]


def test_wording_singular_forms():
    u = answer("מלון באילת 15.1 לילה אחד 2 מבוגרים ותינוק וילד בן 5", None, TODAY)["understood"]
    assert "לילה אחד" in u and "תינוק אחד" in u and "ילד אחד" in u
    for bad in ("1 לילות", "1 תינוקות", "1 ילדים"):
        assert bad not in u
    a = answer("מלון בנצרת 15.1 לילה אחד", None, TODAY)
    assert a["status"] == "ready" and a["slots"]["destination"]["name_he"] == "נצרת"
    assert [c["id"] for c in a["providers"]] == ["booking", "expedia"] and "Nazareth" in a["providers"][0]["url"]


def test_card_order_is_fixed_and_not_commission_based():
    a = answer("מלון בסופיה 3 לילות מ-15 בינואר", None, TODAY)
    assert [c["id"] for c in a["providers"]] == sorted(c["id"] for c in a["providers"])
    f = answer("טיסה לסופיה ב-15 בינואר", None, TODAY)
    assert [c["id"] for c in f["other"]] == sorted(c["id"] for c in f["other"])
    assert f["disclosure"].startswith("קישורי שותפים")


def test_response_schema():
    a = answer("טיסה לבולגריה ב-15 בינואר, חזרה אחרי שבוע", None, TODAY)
    for k in ("type", "is_travel", "status", "intent", "understood", "slots", "defaults_used", "question", "context",
              "providers", "other", "extras", "price_note", "disclosure"):
        assert k in a, k
    assert a["status"] == "ready" and a["slots"]["destination"]["name_he"] == "בולגריה"
    n = answer("מקרר סמסונג", None, TODAY)
    assert n["is_travel"] is False and n["status"] == "not_travel" and n["providers"] == []
    import json
    json.dumps(a, ensure_ascii=False)


def test_context_is_json_safe_and_hostile_input_ok():
    import json
    r = parse("מלון בסופיה", None, TODAY)
    ctx = json.loads(json.dumps(r["context"]))
    r2 = parse("15 בינואר", ctx, TODAY)
    assert r2["slots"]["depart"] == dt.date(2027, 1, 15) and r2["awaiting"] == "nights"
    parse("x", {"destination": {"evil": 1}, "depart": "not-a-date", "adults": "9" * 50, "child_ages": "x"}, TODAY)
    parse("טיסה " * 200, None, TODAY)


def test_router_has_no_network_import():
    src = open(os.path.join(os.path.dirname(__file__), "..", "router.py"), encoding="utf-8").read()
    for bad in ("import requests", "httpx", "urllib.request", "aiohttp", "import socket", "http.client"):
        assert bad not in src, bad
    for fn in ("answer.py", "links.py", "parser.py", "places.py"):
        s = open(os.path.join(os.path.dirname(__file__), "..", fn), encoding="utf-8").read()
        for bad in ("import requests", "import httpx", "urllib.request", "aiohttp", "import socket", "http.client"):
            assert bad not in s, (fn, bad)


def test_router_endpoints():
    try:
        from fastapi.testclient import TestClient
        from fastapi import FastAPI
    except Exception:       # TestClient needs httpx; skip if absent
        return
    from travel.router import router
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    assert c.get("/travel/health").json()["ok"] is True
    r = c.post("/travel/search", json={"query": "מלון בסופיה 3 לילות 2 מבוגרים"}).json()
    assert r["intent"] == "stay" and r["question"]
    r2 = c.post("/travel/search", json={"query": "15 בינואר", "context": r["context"]}).json()
    assert r2["status"] == "ready" and r2["slots"]["depart"] == "2027-01-15"


if __name__ == "__main__":
    n = 0
    bad = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            n += 1
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, "\n", str(e)[:6000])
    print("cases:", len(CASES), "multi-turn:", len(MULTI), "| tests:", n, "failed:", bad)
    sys.exit(1 if bad else 0)
