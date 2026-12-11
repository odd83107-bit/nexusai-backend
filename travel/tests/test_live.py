# -*- coding: utf-8 -*-
"""Live layer tests. NO live call: every source gets a fake `http`. Run from the repo root:
    C:\\Users\\User\\AppData\\Local\\Python\\bin\\python.exe -m travel.tests.test_live

Fixtures (travel/tests/fixtures/), all recorded on 2026-12-10 by one real query each unless said otherwise:
  israir_tlv_etm_recorded.sse        TLV-ETM round trip 21-24.1.2027, 1 adult (5 packages)
  israir_tlv_sof_empty_recorded.sse  TLV-SOF 21-25.1.2027: Israir had no flights -> {"packages": []}
  elal_tlv_ath_recorded.sse          TLV-ATH round trip 21-25.1.2027, 1 adult (2 trips)
  fattal_eilat_recorded.sse          Eilat 19-21.1.2027, 2 adults (10 hotels, 1 available)
  travelpayouts_doc_example.txt      NOT recorded: the documentation-style example of /aviasales/v3/prices_for_dates
"""
from __future__ import annotations

import datetime as dt
import os
import sys

os.environ["TRAVEL_LIVE"] = "0"          # safety net for anything imported below; each test sets its own switches

from travel.answer import answer
from travel.live.base import FareAdapter, FareQuery, Itinerary, Leg, StayQuery
from travel.live.cache import Breaker, RateLimiter, TTLCache
from travel.live.elal import ElAlAdapter
from travel.live.fattal import FattalAdapter
from travel.live.israir import IsrairAdapter
from travel.live.merge import merge
from travel.live.service import LiveService, add_live, query_from_answer, stay_query_from_answer
from travel.live.travelpayouts import TravelpayoutsAdapter

HERE = os.path.dirname(__file__)
TODAY = dt.date(2026, 12, 10)
NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
ENV = ("TRAVEL_LIVE", "TRAVEL_LIVE_ISRAIR", "TRAVEL_LIVE_ELAL", "TRAVEL_LIVE_FATTAL", "TRAVEL_LIVE_TRAVELPAYOUTS",
       "TRAVELPAYOUTS_TOKEN", "TRAVELPAYOUTS_MARKER", "TRAVEL_FX_USD_ILS", "TRAVEL_CONTACT")


def fx(name):
    return open(os.path.join(HERE, "fixtures", name), encoding="utf-8").read()


class env:
    """Clean environment for one test: only the given variables are set (so the sources are at their defaults)."""
    def __init__(self, **kw):
        self.kw = kw

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in ENV}
        for k in ENV:
            os.environ.pop(k, None)
        os.environ.update(self.kw)

    def __exit__(self, *a):
        for k, v in self.old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


class FakeHttp:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, headers=None, json_body=None, timeout=0):
        self.calls.append({"method": method, "url": url, "headers": headers or {}, "body": json_body})
        for prefix, resp in self.routes.items():
            if url.startswith(prefix):
                if isinstance(resp, Exception):
                    raise resp
                return resp
        raise AssertionError("unexpected outgoing call: " + url)

    def to(self, host):
        return [c for c in self.calls if host in c["url"]]


ISRAIR_URL, ELAL_URL, FATTAL_URL = "https://israir.bazak.ai/mcp", "https://elal.bazak.ai/mcp", "https://fattal.bazak.ai/mcp"
ALL = {ISRAIR_URL: (200, {}, fx("israir_tlv_etm_recorded.sse")), ELAL_URL: (200, {}, fx("elal_tlv_ath_recorded.sse")),
       FATTAL_URL: (200, {}, fx("fattal_eilat_recorded.sse")),
       "https://api.travelpayouts.com/": (200, {}, fx("travelpayouts_doc_example.txt"))}
Q_ETM = FareQuery("TLV", "ETM", dt.date(2027, 1, 21), dt.date(2027, 1, 24))
Q_ATH = FareQuery("TLV", "ATH", dt.date(2027, 1, 21), dt.date(2027, 1, 25))
Q_TP = FareQuery("MAD", "BCN", dt.date(2023, 7, 15), dt.date(2023, 7, 20))
S_EILAT = StayQuery("Eilat", dt.date(2027, 1, 19), dt.date(2027, 1, 21))
OFF = dict(TRAVEL_LIVE_ISRAIR="0", TRAVEL_LIVE_ELAL="0", TRAVEL_LIVE_FATTAL="0")


def svc(http, **kw):
    return LiveService(http=http, now=lambda: dt.datetime.now(dt.timezone.utc), queue_wait_sec=0, **kw)


def test_defaults_and_switches():
    with env():
        on = {a.name: a.enabled() for a in LiveService().adapters + LiveService().stay_adapters}
        assert on == {"israir": True, "elal": True, "fattal": True, "travelpayouts": False}
    for sw, name in (("TRAVEL_LIVE_ISRAIR", "israir"), ("TRAVEL_LIVE_ELAL", "elal"), ("TRAVEL_LIVE_FATTAL", "fattal")):
        with env(**{sw: "0"}):
            s = LiveService()
            assert [a.enabled() for a in s.adapters + s.stay_adapters if a.name == name] == [False]
    with env(TRAVEL_LIVE="0", TRAVELPAYOUTS_TOKEN="t"):
        s = LiveService()
        assert not any(a.enabled() for a in s.adapters + s.stay_adapters)          # one setting takes all down


def test_all_off_nothing_goes_out_and_answer_is_phase0():
    with env(TRAVEL_LIVE="0"):
        http = FakeHttp({})
        s = svc(http)
        for q in ("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", "מלון באילת 19-21 בינואר"):
            base = answer(q, None, TODAY)
            got = add_live(answer(q, None, TODAY), s)
            st = got.pop("live_status")
            got.pop("package_estimate")
            assert st["flights"]["asked"] is False and st["stays"]["asked"] is False
            assert got.pop("itineraries") == [] and got.pop("stays") == [] and got.pop("suggestions") == [] and got.pop("package_options") == [] and got == base
        assert http.calls == [] and s._pool is None and s.stats()["total_cost"] == 0


def test_failures_fall_back_to_phase0():
    q = "טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר"
    base = answer(q, None, TODAY)
    with env():
        for bad in (OSError("down"), (200, {}, "<html>challenge</html>"), (403, {}, ""), (429, {}, ""),
                    (200, {}, 'data: {"result":{"isError":true,"content":[]},"jsonrpc":"2.0","id":1}')):
            http = FakeHttp({ISRAIR_URL: bad, ELAL_URL: bad})
            got = add_live(answer(q, None, TODAY), svc(http))
            st = got.pop("live_status")
            got.pop("package_estimate")
            assert got.pop("itineraries") == [] and got.pop("stays") == [] and got.pop("suggestions") == [] and got.pop("package_options") == [] and got == base, bad
        http = FakeHttp({ISRAIR_URL: (403, {}, ""), ELAL_URL: (403, {}, "")})
        s = svc(http)
        assert s.search(Q_ATH) == [] and not s.breakers["elal"].open()       # one failure does not silence a source
        assert s.search(FareQuery("TLV", "LCA", dt.date(2027, 2, 1))) == []
        assert s.breakers["elal"].open() and s.breakers["israir"].open()    # two in a row do, for two minutes
        n = len(http.calls)
        assert s.search(FareQuery("TLV", "LCA", dt.date(2027, 2, 2))) == [] and len(http.calls) == n      # breaker
        # "the source cannot serve this query" is not an outage: no breaker
        tool_err = (200, {}, 'data: {"result":{"isError":true,"content":[]},"jsonrpc":"2.0","id":1}')
        s2 = svc(FakeHttp({ISRAIR_URL: tool_err, ELAL_URL: tool_err}))
        assert s2.search(Q_ATH) == [] and not s2.breakers["elal"].open()


def test_only_complete_requests_reach_the_sources():
    for q in ("טיסה לסופיה", "מקרר סמסונג", "טיסה לסופיה ב-15 בינואר", "פריז", "מלון באילת", "מלון באילת 3 לילות"):
        a = answer(q, None, TODAY)
        assert query_from_answer(a) is None and stay_query_from_answer(a) is None, q
    fq = query_from_answer(answer("טיסה לסופיה ב-15 בינואר חזרה אחרי שבוע 2 מבוגרים וילד בן 5 ישיר", None, TODAY))
    assert fq == FareQuery("TLV", "SOF", dt.date(2027, 1, 15), dt.date(2027, 1, 22), 2, 1, 0, True)
    sq = stay_query_from_answer(answer("מלון באילת 19-21 בינואר 2 מבוגרים", None, TODAY))
    assert sq == StayQuery("Eilat", dt.date(2027, 1, 19), dt.date(2027, 1, 21), 2, 0, 0, 1)
    assert stay_query_from_answer(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", None, TODAY)) is None
    both = answer("טיסה ומלון לרומא 10-15 במרץ", None, TODAY)
    assert query_from_answer(both) is not None and stay_query_from_answer(both).place == "Rome"


def test_israir_recorded():
    with env(TRAVEL_LIVE_ELAL="0"):
        http = FakeHttp(ALL)
        s = svc(http)
        out = s.search(Q_ETM)
        assert len(http.calls) == 1                                    # one request per search
        c = http.calls[0]
        assert c["method"] == "POST" and c["url"] == ISRAIR_URL and c["body"]["method"] == "tools/call"
        assert c["body"]["params"]["name"] == "searchFlights"          # the read-only search tool, nothing else
        assert c["body"]["params"]["arguments"] == {
            "origin": "TLV", "destination": ["ETM"], "oneWay": False,
            "exactSearch": {"departureDate": "2027-01-21", "returnDate": "2027-01-24"},
            "adults": 1, "children": 0, "infants": 0}
        assert len(out) == 5 and [o["price"] for o in out] == sorted(o["price"] for o in out)
        it = out[0]
        assert it["airline"] == "6H" and it["source"] == "israir" and it["is_live"] is True and it["direct"] is True
        assert it["outbound"]["flight_numbers"] == ["6H41"] and it["outbound"]["dep"] == "2027-01-21T06:30"
        assert it["outbound"]["arr"] == "2027-01-21T07:30" and it["inbound"]["dep"].startswith("2027-01-24T")
        assert it["price"] == 313 and it["currency"] == "ILS" and it["price_ils"] == 313 and it["price_basis"] == "total"
        assert it["baggage_included"] is False and it["trolley_included"] is True and it["is_full"] is False
        assert it["booking_url"].startswith("https://link.bazak.ai/israir-")
        assert it["checked_label"] in ("נבדק עכשיו", "נבדק לפני דקה") and it["fetched_at"] and it["price_note"]
        s.search(Q_ETM)                                                # cached: no second request
        assert len(http.calls) == 1 and s.stats()["sources"]["israir"]["cache_hits"] == 1
        assert s.stats()["total_cost"] == 0
        # an honest empty answer stays empty
        empty = svc(FakeHttp({ISRAIR_URL: (200, {}, fx("israir_tlv_sof_empty_recorded.sse"))}))
        assert empty.search(FareQuery("TLV", "SOF", dt.date(2027, 1, 21), dt.date(2027, 1, 25))) == []
        assert not empty.breakers["israir"].open()
        # a recorded answer is never shown for other dates
        assert svc(FakeHttp(ALL)).search(FareQuery("TLV", "ETM", dt.date(2027, 1, 22), dt.date(2027, 1, 24))) == []


def test_israir_coverage():
    a = IsrairAdapter()
    assert a.covers(Q_ETM) and a.covers(FareQuery("TLV", "FCO", TODAY)) and a.covers(FareQuery("ATH", "TLV", TODAY))
    assert a.arguments(FareQuery("TLV", "FCO", TODAY))["destination"] == ["ROM"]
    assert not a.covers(FareQuery("TLV", "BKK", TODAY)) and not a.covers(FareQuery("HFA", "ATH", TODAY))
    assert not a.covers(FareQuery("ATH", "TLV", TODAY, TODAY + dt.timedelta(days=3)))      # round trip only from TLV/LON/ETM
    assert not a.covers(FareQuery("TLV", "ATH", TODAY, None, 8)) and not a.covers(FareQuery("TLV", "ATH", TODAY, None, 1, 0, 2))


def test_elal_recorded():
    with env(TRAVEL_LIVE_ISRAIR="0"):
        http = FakeHttp(ALL)
        s = svc(http)
        out = s.search(Q_ATH)
        assert len(http.calls) == 1 and http.calls[0]["url"] == ELAL_URL
        p = http.calls[0]["body"]["params"]
        assert p["name"] == "searchFlights" and p["arguments"] == {
            "origin": "TLV", "destination": "ATH", "tripType": "round_trip", "departureDate": "2027-01-21",
            "returnDate": "2027-01-25", "passengers": {"adults": 1, "children": 0, "infants": 0}, "locale": "he"}
        assert [o["price"] for o in out] == [404, 484] and all(o["currency"] == "USD" for o in out)
        it = out[0]
        assert it["airline"] == "LY" and it["outbound"]["flight_numbers"] == ["LY543"] and it["direct"] is True
        assert it["outbound"]["dep"] == "2027-01-21T19:05" and it["outbound"]["arr"] == "2027-01-21T21:20"
        assert it["inbound"]["flight_numbers"] == ["LY542"] and it["inbound"]["dep"] == "2027-01-25T10:05"
        assert it["price_ils"] is None and it["baggage_included"] is None and it["seats_left"] is None
        assert it["booking_url"].startswith("https://link.bazak.ai/elal-") and it["source"] == "elal"
    a = ElAlAdapter()
    assert a.covers(Q_ATH) and a.covers(FareQuery("NYC", "TLV", TODAY))
    assert not a.covers(FareQuery("TLV", "ETM", TODAY)) and not a.covers(FareQuery("ATH", "LON", TODAY))


def test_same_route_both_airlines_merged_and_sorted():
    with env(TRAVEL_FX_USD_ILS="3.6"):
        etm_as_ath = fx("israir_tlv_etm_recorded.sse").replace('"ETM"', '"ATH"').replace("24/01/2027", "25/01/2027")
        http = FakeHttp({ISRAIR_URL: (200, {}, etm_as_ath), ELAL_URL: ALL[ELAL_URL]})
        out = svc(http).search(Q_ATH)
        assert len(http.to("israir")) == 1 and len(http.to("elal")) == 1      # one request per source
        assert {o["source"] for o in out} == {"israir", "elal"}
        keys = [o["price_ils"] for o in out]
        assert keys == sorted(keys) and out[0]["source"] == "israir" and out[0]["price_ils"] == 313
        ly = [o for o in out if o["source"] == "elal"][0]
        assert ly["price_ils"] == 1454 and ly["price_ils_approx"] is True


def test_fattal_recorded():
    with env():
        http = FakeHttp(ALL)
        s = svc(http)
        a = add_live(answer("מלון באילת 19-21 בינואר 2 מבוגרים", None, TODAY), s)
        assert a["itineraries"] == [] and len(http.calls) == 1 and http.calls[0]["url"] == FATTAL_URL
        p = http.calls[0]["body"]["params"]
        assert p["name"] == "searchHotels" and p["arguments"] == {
            "destinations": ["Eilat"], "checkIn": "2027-01-19", "checkOut": "2027-01-21", "rooms": [{"adults": 2}]}
        assert len(a["stays"]) == 1                                    # 9 of the 10 hotels were closed for sale
        h = a["stays"][0]
        assert h["name"].startswith("לאונרדו פריוילג") and h["city"] == "אילת" and h["brand"] == "Leonardo Hotels"
        assert h["price_total"] == 1752 and h["currency"] == "ILS" and h["nights"] == 2 and h["price_per_night"] == 876
        assert h["price_kind"] == "from" and h["price_label"] == "החל מ-₪1,752 ל-2 לילות"
        assert h["club_price"] == 1577 and h["base_price"] == 2190
        assert h["board"] == "AI" and h["board_he"] == "הכל כלול" and h["free_cancel_until"] == "2027-01-17"
        assert h["rooms_left"] == 5 and h["payment_he"] == "תשלום במלון" and h["room_name"]
        assert h["rooms_left_label"] == "נותרו 5 חדרים" and h["guests_label"] == "המחיר ל-2 מבוגרים"
        assert h["guests_text"] == "2 מבוגרים"
        assert h["booking_url"].startswith("https://link.bazak.ai/fattal-") and h["source"] == "fattal"
        assert h["checked_label"] in ("נבדק עכשיו", "נבדק לפני דקה") and isinstance(h["fetched_at"], str)
        assert "המחיר הסופי" in h["price_note"] and a["providers"]      # phase-0 cards are still there
        import json
        json.dumps(a, ensure_ascii=False)
        add_live(answer("מלון באילת 19-21 בינואר 2 מבוגרים", None, TODAY), s)
        assert len(http.calls) == 1                                    # cached
    f = FattalAdapter()
    assert f.covers(S_EILAT) and not f.covers(StayQuery("Sofia", TODAY, TODAY + dt.timedelta(days=2)))
    assert not f.covers(StayQuery("Eilat", TODAY, TODAY + dt.timedelta(days=31)))
    assert f.arguments(StayQuery("Eilat", TODAY, TODAY + dt.timedelta(days=1), 4, 2, 1, 2))["rooms"] == [
        {"adults": 2, "children": 2, "infants": 1}, {"adults": 2}]
    assert f.arguments(StayQuery("Northern District, Israel", TODAY, TODAY + dt.timedelta(days=1)))["destinations"] == [
        "Tiberias", "Zefat", "Haifa"]


def test_foreign_links_are_dropped():
    from travel.live.base import bazak_link
    assert bazak_link("https://link.bazak.ai/israir-x", "israir.co.il") and bazak_link("https://www.israir.co.il/a", "israir.co.il")
    for bad in ("http://link.bazak.ai/x", "https://evil.example/israir.co.il", "https://link.bazak.ai.evil.example/x",
                "javascript:alert(1)", None, ""):
        assert bazak_link(bad, "israir.co.il") == "", bad


def test_travelpayouts_needs_switch_and_token_and_parses_doc_example():
    with env(TRAVEL_LIVE_TRAVELPAYOUTS="1", **OFF):
        assert not TravelpayoutsAdapter().enabled()                    # no token -> off, whatever the switch says
    with env(TRAVELPAYOUTS_TOKEN="t0k", TRAVEL_LIVE_TRAVELPAYOUTS="0", **OFF):
        assert not TravelpayoutsAdapter().enabled()                    # explicit off switch wins
    with env(TRAVELPAYOUTS_TOKEN="t0k", **OFF):
        assert TravelpayoutsAdapter().enabled()                        # only the token is needed
        it = svc(FakeHttp(ALL)).search(Q_TP)[0]
        assert "marker=819940" in it["booking_url"]                    # the owner's public partner ID by default
    with env(TRAVELPAYOUTS_TOKEN="t0k", TRAVELPAYOUTS_MARKER="m1", **OFF):
        http = FakeHttp(ALL)
        s = svc(http)
        out = s.search(Q_TP)
        c = http.calls[0]
        assert len(http.calls) == 1 and c["method"] == "GET" and c["headers"]["X-Access-Token"] == "t0k"
        assert "t0k" not in c["url"] and "origin=MAD" in c["url"] and "departure_at=2023-07-15" in c["url"]
        assert "return_at=2023-07-20" in c["url"] and "currency=ils" in c["url"]
        it = out[0]
        assert len(out) == 1 and it["airline"] == "UX" and it["outbound"]["flight_numbers"] == ["UX7701"]
        assert it["is_live"] is False and it["price_basis"] == "per_adult" and it["price_ils"] == it["price"] == 1183
        assert it["checked_label"].startswith("מחיר שנמצא ב-48 השעות האחרונות")
        assert it["booking_url"].startswith("https://www.aviasales.com/search/") and "marker=m1" in it["booking_url"]
        assert "utm_source=actolyx" in it["booking_url"] and it["baggage_included"] is None
        # another date is never shown as the asked date: within 3 days it comes back marked "near", beyond it not at all
        near = s.search(FareQuery("MAD", "BCN", dt.date(2023, 7, 16), dt.date(2023, 7, 20)))
        assert len(near) == 1 and near[0]["near_dates"] is True and near[0]["dates_label"] == "תאריכים קרובים: 15.7 – 20.7 (ביקשתם 16.7 – 20.7)"
        assert s.search(FareQuery("MAD", "BCN", dt.date(2023, 7, 25), dt.date(2023, 7, 30))) == []


def _it(src, live, price, cur="ILS", fn="6H745", stops=0, date="2027-01-15", ret=None):
    ob = Leg(fn[:2], [fn], date + "T08:00", None, stops)
    ib = Leg(fn[:2], [ret], "2027-01-22T12:00", None, 0) if ret else None
    return Itinerary(ob, ib, price, cur, "total", src, src, live, NOW - dt.timedelta(minutes=7),
                     "https://x.example/" + src)


def test_merge_same_flight_cheapest_seller_first_and_sorting():
    items = [_it("aggr", False, 400), _it("israir", True, 400), _it("other", False, 350, fn="LY557"),
             _it("aggr", False, 300, fn="W64411", stops=1), _it("israir", True, 500, date="2027-01-16")]
    out = merge(items, NOW)
    assert [o["outbound"]["flight_numbers"][0] for o in out] == ["W64411", "LY557", "6H745", "6H745"]
    same = out[2]
    assert [s["source"] for s in same["sellers"]] == ["israir", "aggr"]        # same price: live first
    assert same["source"] == "israir" and same["checked_label"] == "נבדק לפני 7 דקות" and same["age_minutes"] == 7
    assert out[0]["direct"] is False and out[1]["direct"] is True
    assert [o["outbound"]["flight_numbers"][0] for o in merge(items, NOW, direct_only=True)] == ["LY557", "6H745", "6H745"]
    cheaper = merge([_it("aggr", False, 390), _it("israir", True, 400)], NOW)
    assert len(cheaper) == 1 and cheaper[0]["source"] == "aggr" and cheaper[0]["price"] == 390
    assert len(merge([_it("a", True, 1, ret="6H746"), _it("b", True, 2, ret="6H748")], NOW)) == 2
    assert len(merge([_it("a", True, 1, ret="6H746"), _it("b", True, 2, ret="6H746")], NOW)) == 1


def test_currency_rate_only_from_env():
    with env():
        a = merge([_it("israir", True, 113, "USD"), _it("x", False, 500, "ILS", fn="LY1")], NOW)
        assert a[0]["currency"] == "ILS" and a[1]["price_ils"] is None
    with env(TRAVEL_FX_USD_ILS="3.6"):
        a = merge([_it("israir", True, 113, "USD"), _it("x", False, 500, "ILS", fn="LY1")], NOW)
        assert a[0]["source"] == "israir" and a[0]["price_ils"] == 407 and a[0]["price_ils_approx"] is True


def test_cache_rate_limit_queue_breaker():
    t = [0.0]
    c = TTLCache(clock=lambda: t[0])
    c.put("k", 1, 900)
    t[0] = 899
    assert c.get("k") == 1
    t[0] = 901
    assert c.get("k") is None                                   # never served after its lifetime
    slept = []

    def sleep(x):
        slept.append(x)
        t[0] += x
    r = RateLimiter(2, clock=lambda: t[0], sleep=sleep)
    two = RateLimiter(9, clock=lambda: t[0], concurrent=2)
    assert two.acquire() and two.acquire() and not two.acquire()   # two in flight at most
    two.release()
    assert two.acquire()
    assert r.acquire() and not r.acquire()                      # one at a time
    r.release()
    assert r.acquire()
    r.release()
    assert not r.acquire()                                      # hard cap: 2 per minute
    assert not r.acquire(wait=3.0) and 2.9 < sum(slept) < 3.2   # queued 3 s, then gave up
    assert r.acquire(wait=70.0)                                 # queued until the window freed a slot
    b = Breaker(120, clock=lambda: t[0])
    b.trip()
    assert not b.open()                                         # first failure: still tried
    b.ok()
    b.trip()
    assert not b.open()                                         # a success in between resets the count
    b.trip()
    assert b.open()
    t[0] += 121
    assert not b.open()


def test_rate_cap_in_service_and_paid_adapter_refused():
    class Paid(FareAdapter):
        name, cost_per_call = "paid", 0.005
    try:
        LiveService(adapters=[Paid()])
        raise AssertionError("paid adapter must be refused")
    except ValueError:
        pass
    with env(TRAVEL_LIVE_ELAL="0"):
        http = FakeHttp(ALL)
        s = svc(http)
        for d in range(1, 10):
            s.search(FareQuery("TLV", "ETM", dt.date(2027, 2, d)))
        assert len(http.calls) == 6 and s.stats()["sources"]["israir"]["rate_limited"] == 3


def test_client_name_has_no_personal_detail():
    from travel.live import http as h
    with env():
        assert h.user_agent() == "actolyx.com price comparison"
    with env(TRAVEL_CONTACT="info@example.org"):
        assert h.user_agent() == "actolyx.com price comparison (info@example.org)"
    src = open(h.__file__, encoding="utf-8").read()
    assert "@" not in src.replace("info@example.org", "")


def test_parser_links_answer_stay_offline():
    root = os.path.join(HERE, "..")
    for fn in ("answer.py", "links.py", "parser.py", "places.py", "__init__.py", "hotels_static.py"):
        s = open(os.path.join(root, fn), encoding="utf-8").read()
        for bad in ("urllib.request", "import requests", "httpx", "aiohttp", "import socket", "http.client", ".live"):
            assert bad not in s, (fn, bad)
    for fn in os.listdir(os.path.join(root, "live")):               # in the live layer only http.py may connect
        if fn.endswith(".py") and fn != "http.py":
            s = open(os.path.join(root, "live", fn), encoding="utf-8").read()
            for bad in ("urllib.request", "import requests", "httpx", "aiohttp", "import socket", "http.client"):
                assert bad not in s, (fn, bad)
    # only read-only search tools are ever named
    for fn in ("israir.py", "elal.py", "fattal.py"):
        s = open(os.path.join(root, "live", fn), encoding="utf-8").read()
        assert s.count("mcp_call(") == 1 and ('"searchFlights"' in s or '"searchHotels"' in s)


def test_router_adds_lists_and_health():
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except Exception:
        return
    with env(TRAVEL_LIVE="0"):
        from travel.router import router
        app = FastAPI()
        app.include_router(router)
        c = TestClient(app)
        r = c.post("/travel/search", json={"query": "טיסה לסופיה ב-15 בינואר כיוון אחד"}).json()
        assert r["itineraries"] == [] and r["stays"] == [] and r["providers"] and r["status"] == "ready"
        h = c.get("/travel/health").json()
        assert h["phase"] == 0 and h["network_calls"] is False and h["live"]["total_cost"] == 0
        assert set(h["live"]["sources"]) == {"israir", "elal", "travelpayouts"} and set(h["live"]["stay_sources"]) == {"fattal"}
        assert h["live"]["sources"]["israir"]["switch"] == "TRAVEL_LIVE_ISRAIR"


def test_static_israeli_hotels_offline():
    from travel import hotels_static as hs
    rows = hs.load()
    assert len(rows) > 400 and all(29.3 < h["lat"] < 33.5 and 34.0 < h["lon"] < 36.0 for h in rows)
    assert len(hs.in_place("city:ETM")) >= 10 and len(hs.in_place("city:JRS")) >= 30
    hit = hs.find_by_name("מלון פאלמס אילת")
    assert hit and hit[0]["place"] == "city:ETM" and "_tok" not in hs.public(hit[0])
    assert hs.find_by_name("מקרר סמסונג") == [] and "OpenStreetMap" in hs.CREDIT


def test_live_status_says_what_each_source_did():
    with env():
        # incomplete request: nothing is asked, and the page is told why
        a = add_live(answer("טיסה לאתונה ב-15 בינואר", None, TODAY), svc(FakeHttp({})))
        assert a["question"] and a["itineraries"] == []
        assert a["live_status"]["flights"] == {"asked": False, "reason": "needs_details", "sources": [], "note": None}
        assert a["live_status"]["stays"]["reason"] == "not_requested"
        # El Al answers, Israir has nothing that day
        http = FakeHttp({ISRAIR_URL: (200, {}, fx("israir_tlv_sof_empty_recorded.sse")), ELAL_URL: ALL[ELAL_URL]})
        a = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", None, TODAY), svc(http))
        f = a["live_status"]["flights"]
        states = {x["source"]: (x["state"], x["count"]) for x in f["sources"]}
        assert f["asked"] is True and states == {"israir": ("empty", 0), "elal": ("answered", 2)}
        assert f["note"] == "בישראייר לא נמצאו טיסות בתאריכים האלה." and len(a["itineraries"]) == 2
        # both empty / failed -> a line the page can show instead of nothing
        empty = (200, {}, fx("israir_tlv_sof_empty_recorded.sse"))
        a = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", None, TODAY),
                     svc(FakeHttp({ISRAIR_URL: empty, ELAL_URL: OSError("x")})))
        f = a["live_status"]["flights"]
        assert {x["source"]: x["state"] for x in f["sources"]} == {"israir": "empty", "elal": "failed"}
        assert f["note"] == "בישראייר לא נמצאו טיסות בתאריכים האלה. לא הצלחנו לבדוק כרגע את אל על. אפשר לבדוק באתרים שבקישורים למטה."
        # destination no live source flies to
        a = add_live(answer("טיסה לבנגקוק ב-21 בינואר כיוון אחד", None, TODAY), svc(FakeHttp({ELAL_URL: ALL[ELAL_URL]})))
        assert a["live_status"]["flights"]["sources"][0]["state"] == "not_covered"
        # stays
        a = add_live(answer("מלון באילת 19-21 בינואר", None, TODAY), svc(FakeHttp(ALL)))
        srcs = a["live_status"]["stays"]["sources"]
        assert isinstance(srcs[0].pop("elapsed_ms"), int) and srcs == [
            {"source": "fattal", "name_he": "פתאל", "state": "answered", "count": 1, "cached": False, "reason": None}]
        a = add_live(answer("מלון בסופיה 19-21 בינואר", None, TODAY), svc(FakeHttp({})))
        assert a["live_status"]["stays"]["asked"] is False and a["live_status"]["stays"]["reason"] == "no_live_source_for_this_search"
    with env(TRAVEL_LIVE_ELAL="0"):
        a = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", None, TODAY), svc(FakeHttp(ALL)))
        assert {x["source"]: x["state"] for x in a["live_status"]["flights"]["sources"]}["elal"] == "off"


def test_slow_source_is_not_silenced_and_lands_in_cache():
    import threading
    import time
    gate = threading.Event()

    class SlowHttp(FakeHttp):
        def __call__(self, method, url, headers=None, json_body=None, timeout=0):
            if "Tel Aviv" in str(json_body):
                gate.wait(5)                                  # the 417 KB Tel Aviv answer: slower than one search waits
            return FakeHttp.__call__(self, method, url, headers, json_body, timeout)
    with env():
        http = SlowHttp(ALL)
        s = LiveService(http=http, queue_wait_sec=0, overall_timeout_sec=0.2)
        tlv = StayQuery("Tel Aviv", dt.date(2027, 1, 19), dt.date(2027, 1, 21))
        a = add_live(answer("מלון בתל אביב 19-21 בינואר", None, TODAY), s)
        st = a["live_status"]["stays"]
        assert a["stays"] == [] and st["sources"][0]["state"] == "timeout" and st["retry_after_sec"] == 6
        assert st["note"].startswith("פתאל עדיין בודק — התשובה בדרך") and a["providers"]     # links still shown
        assert not s.breakers["fattal"].open()                # one slow city does not silence the source
        # another city right behind it is served while Tel Aviv is still in flight
        b = add_live(answer("מלון באילת 19-21 בינואר", None, TODAY), s)
        assert len(b["stays"]) == 1 and b["live_status"]["stays"]["sources"][0]["state"] == "answered"
        gate.set()
        for _ in range(50):
            if s.cache.get(("fattal",) + tlv.key()) is not None:
                break
            time.sleep(0.05)
        n = len(http.calls)
        c = add_live(answer("מלון בתל אביב 19-21 בינואר", None, TODAY), s)      # the retry: from the cache, no new call
        assert len(http.calls) == n and c["live_status"]["stays"]["sources"][0]["cached"] is True
        assert not s.breakers["fattal"].open()


def test_error_payload_is_a_failure_not_an_empty_answer_and_notes_are_always_there():
    err = (200, {}, 'data: {"result":{"content":[{"type":"text","text":"{\\"message\\":\\"Tool searchFlights failed with status 502\\",'
                    '\\"domain\\":\\"TOOL\\",\\"code\\":\\"TOOL_EXECUTION_FAILED\\"}"}]},"jsonrpc":"2.0","id":1}')
    with env(TRAVEL_LIVE_ISRAIR="0"):
        s = svc(FakeHttp({ELAL_URL: err}))
        a = add_live(answer("טיסה לפראג ב-2 בינואר חזרה ב-6 בינואר", None, TODAY), s)
        f = a["live_status"]["flights"]
        assert {x["source"]: x["state"] for x in f["sources"]}["elal"] == "failed" and "לא הצלחנו לבדוק כרגע את אל על" in f["note"]
        assert s.cache.get(("elal",) + FareQuery("TLV", "PRG", dt.date(2027, 1, 2), dt.date(2027, 1, 6)).key()) is None
        assert not s.breakers["elal"].open()                          # one 502 on one route is not an outage
    with env():
        # a route no source flies: still a note, never silence
        a = add_live(answer("טיסה מחיפה לאילת מחר כיוון אחד", None, TODAY), svc(FakeHttp({})))
        f = a["live_status"]["flights"]
        assert f["reason"] == "no_live_source_for_this_search" and f["note"].startswith("בקו הזה אין לנו כרגע מחירים חיים")
        a = add_live(answer("מלון בסופיה 19-21 בינואר", None, TODAY), svc(FakeHttp({})))
        assert a["live_status"]["stays"]["note"].startswith("למקום הזה אין לנו כרגע מחירים חיים")


def test_board_and_amenity_filters_go_to_fattal_and_are_stated():
    with env():
        http = FakeHttp(ALL)
        a = add_live(answer("מלון באילת הכל כלול ספא 19-21 בינואר", None, TODAY), svc(http))
        args = http.calls[0]["body"]["params"]["arguments"]
        assert args["boardTypes"] == ["AI"] and args["amenities"] == ["SPA"]
        assert a["live_status"]["stays"]["filters_note"] == (
            "ביקשתם: הכל כלול, ספא. בתוצאות פתאל סיננו לפי זה; בקישורים לאתרים האחרים לא סיננו — צריך לסנן שם בעצמכם.")
        assert "הכל כלול" in a["understood"] and "ספא" in a["understood"]
        http2 = FakeHttp(ALL)
        b = add_live(answer("מלון באילת 19-21 בינואר", None, TODAY), svc(http2))
        assert "boardTypes" not in http2.calls[0]["body"]["params"]["arguments"] and "filters_note" not in b["live_status"]["stays"]
        # a filtered search is cached apart from an unfiltered one
        s = svc(FakeHttp(ALL))
        add_live(answer("מלון באילת 19-21 בינואר", None, TODAY), s)
        add_live(answer("מלון באילת הכל כלול 19-21 בינואר", None, TODAY), s)
        assert s.stats()["stay_sources"]["fattal"]["calls"] == 2


def test_travelpayouts_near_dates_when_exact_pair_is_empty():
    import json as _json
    month = fx("travelpayouts_month_example.txt")
    empty = _json.dumps({"success": True, "data": [], "currency": "ils"})

    class Seq(FakeHttp):
        def __call__(self, method, url, headers=None, json_body=None, timeout=0):
            self.calls.append({"method": method, "url": url, "headers": headers or {}, "body": json_body})
            return (200, {}, empty if "departure_at=2027-01-05" in url else month)
    with env(TRAVELPAYOUTS_TOKEN="t0k", TRAVELPAYOUTS_MARKER="m1", **OFF):
        http = Seq({})
        s = svc(http)
        q = FareQuery("TLV", "ATH", dt.date(2027, 1, 5), dt.date(2027, 1, 10))
        out = s.search(q)
        assert len(http.calls) == 2                                   # the exact pair, then ONE month request
        assert "departure_at=2027-01-05" in http.calls[0]["url"] and "return_at=2027-01-10" in http.calls[0]["url"]
        assert "departure_at=2027-01" in http.calls[1]["url"] and "return_at=2027-01&" in http.calls[1]["url"]
        assert "limit=100" in http.calls[1]["url"] and "t0k" not in http.calls[1]["url"]
        # within 3 days of BOTH asked dates: 3.1–9.1 (-2/-1), 4.1–10.1 (-1/0), 7.1–12.1 (+2/+2); the 20.1 fare is far away
        assert sorted(o["outbound"]["dep"][:10] for o in out) == ["2027-01-03", "2027-01-04", "2027-01-07"]
        assert all(o["near_dates"] is True for o in out)
        by = {o["outbound"]["dep"][:10]: o for o in out}
        assert by["2027-01-04"]["dates_label"] == "תאריכים קרובים: 4.1 – 10.1 (ביקשתם 5.1 – 10.1)"
        assert by["2027-01-04"]["price"] == 401 and by["2027-01-04"]["checked_label"].startswith("מחיר שנמצא ב-48")
        assert "marker=m1" in by["2027-01-04"]["booking_url"] and out[0]["price"] <= out[-1]["price"]
        # exact dates present -> no second request, not marked near
        http2 = FakeHttp(ALL)
        s2 = svc(http2)
        e = s2.search(Q_TP)
        assert len(http2.calls) == 1 and e[0]["near_dates"] is False and e[0]["dates_label"] is None
        # exact fares sort before near ones even when the near one is cheaper
        from travel.live.merge import merge as _merge
        a = _it("travelpayouts", False, 500, fn="W61")
        b = _it("travelpayouts", False, 300, fn="W62", date="2027-01-16")
        b.extra["near"] = True
        assert [o["outbound"]["flight_numbers"][0] for o in _merge([b, a], NOW)] == ["W61", "W62"]


def test_only_asks_just_the_named_sources_two_stage():
    with env():
        http = FakeHttp(ALL)
        s = svc(http)
        q = "טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר"
        a1 = add_live(answer(q, None, TODAY), s, only=["elal"])
        assert [c["url"] for c in http.calls] == [ELAL_URL] and {x["source"] for x in a1["itineraries"]} == {"elal"}
        assert {x["source"] for x in a1["live_status"]["flights"]["sources"] if x["state"] == "answered"} == {"elal"}
        a2 = add_live(answer(q, None, TODAY), s)                      # the full search: El Al from the cache, Israir asked
        assert len(http.to("elal")) == 1 and len(http.to("israir")) == 1 and len(a2["itineraries"]) >= 2
        # the router passes `only` through and ignores unknown names
        try:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
        except Exception:
            return
        from travel.router import router
        app = FastAPI()
        app.include_router(router)
        r = TestClient(app).post("/travel/search", json={"query": "טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", "only": ["nope"]})
        assert r.status_code == 200


def test_budget_filters_and_explains():
    from travel.live.service import apply_budget
    items = [{"price_total": 1520}, {"price_total": 1800}, {"price_total": 1450}]
    ok, note = apply_budget(items, {"amount": 1500, "currency": "ILS", "per": None}, "stays", 2, 2)
    assert [i["price_total"] for i in ok] == [1450] and note == "הוצגו רק תוצאות עד התקציב (₪1,500); 2 תוצאות מעל התקציב הוסתרו."
    ok, note = apply_budget(items[:2], {"amount": 1500, "currency": "ILS", "per": None}, "stays", 2, 2)
    assert len(ok) == 2 and note == "אין תוצאה בתקציב של ₪1,500. הזולה ביותר היא ₪1,520, כלומר ₪20 מעל."
    ok, note = apply_budget(items, {"amount": 750, "currency": "ILS", "per": "night"}, "stays", 2, 2)
    assert [i["price_total"] for i in ok] == [1450] and "ללילה" in note
    ok, note = apply_budget(items, {"amount": 100, "currency": "USD", "per": None}, "stays", 2, 2)
    assert ok == items and "רק בשקלים" in note
    assert apply_budget(items, None, "stays", 2, 2) == (items, None)
    assert apply_budget([{"price_ils": None}], {"amount": 5, "currency": "ILS", "per": None}, "flights", 1, 1)[1] is None
    # end to end: Fattal Eilat 19-21.1 has a hotel at 1752; a 1500 budget -> the explanation, hotel kept (none fits)
    with env():
        a = add_live(answer("מלון באילת 19-21 בינואר עד 1500 שקל", None, TODAY), svc(FakeHttp(ALL)))
        assert len(a["stays"]) == 1 and a["live_status"]["stays"]["budget_note"] == "אין תוצאה בתקציב של ₪1,500. הזולה ביותר היא ₪1,752, כלומר ₪252 מעל."
        b = add_live(answer("מלון באילת 19-21 בינואר עד 2000 שקל", None, TODAY), svc(FakeHttp(ALL)))
        assert len(b["stays"]) == 1 and "budget_note" not in b["live_status"]["stays"]


def test_hebrew_words_for_differences():
    from travel.live.merge import day_diff_text
    from travel.live.service import hebrew_minutes
    assert [day_diff_text(d) for d in (0, -1, 1, -2, 2, 3, -5)] == [
        "באותו יום", "יום אחד לפני", "יום אחד אחרי", "יומיים לפני", "יומיים אחרי", "3 ימים אחרי", "5 ימים לפני"]
    assert [hebrew_minutes(m) for m in (20, 60, 90, 120, 150, 180, 200, 61, 1)] == [
        "20 דקות", "שעה", "שעה וחצי", "שעתיים", "שעתיים וחצי", "3 שעות", "3 שעות ו-20 דקות", "שעה ודקה", "דקה"]


def test_near_dates_in_words_and_header():
    import json as _json
    month = fx("travelpayouts_month_example.txt")
    empty = _json.dumps({"success": True, "data": [], "currency": "ils"})

    class Seq(FakeHttp):
        def __call__(self, method, url, headers=None, json_body=None, timeout=0):
            self.calls.append({"method": method, "url": url, "headers": headers or {}, "body": json_body})
            return (200, {}, empty if "departure_at=2027-01-05" in url else month)
    with env(TRAVELPAYOUTS_TOKEN="t0k", **OFF):
        a = add_live(answer("טיסה לאתונה ב-5 בינואר חזרה ב-10 בינואר", None, TODAY), svc(Seq({})))
        f = a["live_status"]["flights"]
        assert f["near_header"] == "לא מצאנו בדיוק בתאריכים שביקשתם — הנה הקרובים"
        by = {i["outbound"]["dep"][:10]: i["date_diff_text"] for i in a["itineraries"]}
        assert by == {"2027-01-03": "יציאה: יומיים לפני; חזרה: יום אחד לפני",
                      "2027-01-04": "יציאה: יום אחד לפני; חזרה: באותו יום",
                      "2027-01-07": "יציאה: יומיים אחרי; חזרה: יומיים אחרי"}
        # exact dates: no header, no difference text
        b = add_live(answer("טיסה למדריד ב-15 ביולי חזרה ב-20 ביולי", None, dt.date(2023, 7, 1)), svc(FakeHttp(ALL)))
        assert "near_header" not in b["live_status"]["flights"]


def test_time_of_day_filter_and_nearest():
    with env(TRAVEL_LIVE_ELAL="0"):
        # Israir TLV-ETM 21-24.1: outbound 06:30; returns 06:30, 08:15, 13:00, 16:45, 20:15
        a = add_live(answer("טיסה לאילת ב-21 בינואר חזרה ב-24 בינואר אחרי 16:00", None, TODAY), svc(FakeHttp(ALL)))
        assert sorted(i["inbound"]["dep"][11:16] for i in a["itineraries"]) == ["16:45", "20:15"]
        assert a["live_status"]["flights"]["time_note"] == "הוצגו רק טיסות בחזרה (אחרי 16:00); 3 טיסות בשעות אחרות הוסתרו."
        assert "חזרה אחרי 16:00" in a["understood"]
        # nothing at that time: all flights, nearest first, each with the gap in words, and one honest sentence
        b = add_live(answer("טיסה לאילת ב-21 בינואר חזרה ב-24 בינואר ביציאה אחרי 18:00", None, TODAY), svc(FakeHttp(ALL)))
        assert len(b["itineraries"]) == 5 and all(i["time_diff_text"] == "11 שעות וחצי לפני השעה שביקשתם" for i in b["itineraries"])
        assert b["live_status"]["flights"]["time_note"] == "לא מצאנו טיסה בשעה הזאת (אחרי 18:00); הכי קרוב יוצא ב-06:30, 11 שעות וחצי לפני."
        # a window that matches everything changes nothing
        c = add_live(answer("טיסה לאילת ב-21 בינואר חזרה ב-24 בינואר בבוקר", None, TODAY), svc(FakeHttp(ALL)))
        assert "time_note" in c["live_status"]["flights"]                 # "בבוקר" is the return: 06:30 and 08:15 match
        assert sorted(i["inbound"]["dep"][11:16] for i in c["itineraries"]) == ["06:30", "08:15"]
    from travel.live.service import apply_time
    items = [{"outbound": {"dep": "2027-01-21T12:40"}}, {"outbound": {"dep": "2027-01-21T09:00"}}]
    out, note = apply_time(items, {"from": "05:00", "to": "07:59", "label": "בבוקר"}, "outbound", "ביציאה")
    assert note == "לא מצאנו טיסה בשעה הזאת (בבוקר); הכי קרוב יוצא ב-09:00, שעה ודקה אחרי."
    assert [i["time_diff_text"] for i in out] == ["שעה ודקה אחרי השעה שביקשתם", "4 שעות ו-41 דקות אחרי השעה שביקשתם"]
    # a night window (21:00-05:59) wraps past midnight
    from travel.live.service import _gap
    assert _gap(23 * 60, 21 * 60, 5 * 60 + 59) == (0, "") and _gap(7 * 60, 21 * 60, 5 * 60 + 59) == (61, "אחרי")


def test_pets_info_on_fattal_cards():
    from travel.live.fattal import _pets_mention
    assert _pets_mention({"description": "מלון מפנק. מותר להגיע עם כלבים קטנים בתוספת תשלום. בריכה גדולה."}) == "מותר להגיע עם כלבים קטנים בתוספת תשלום"
    assert _pets_mention({"highlights": ["בריכה", "ספא"], "description": "מלון נחמד"}) is None
    with env():
        a = add_live(answer("מלון באילת 19-21 בינואר עם כלב", None, TODAY), svc(FakeHttp(ALL)))
        assert a["stays"][0]["pets_info"] == "אין בנתוני פתאל מידע על קבלת בעלי חיים — כדאי לשאול את המלון"
        b = add_live(answer("מלון באילת 19-21 בינואר", None, TODAY), svc(FakeHttp(ALL)))
        assert "pets_info" not in b["stays"][0]


def test_cabin_class_goes_to_israir_only_and_is_stated():
    with env(TRAVELPAYOUTS_TOKEN="t0k"):
        http = FakeHttp(ALL)
        a = add_live(answer("טיסה לאילת ב-21 בינואר חזרה ב-24 בינואר מחלקת עסקים", None, TODAY), svc(http))
        assert a["itineraries"] == [] and http.calls == []                  # Eilat is economy only: nothing is asked
        b = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר מחלקת עסקים", None, TODAY), svc(http))
        assert [c["url"] for c in http.calls] == [ISRAIR_URL]               # El Al and Aviasales are not asked
        assert http.calls[0]["body"]["params"]["arguments"]["classType"] == "BUSINESS"
        assert b["live_status"]["flights"]["cabin_note"].startswith("ביקשתם מחלקת עסקים. חיפשנו רק בישראייר")
        c = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר", None, TODAY), svc(FakeHttp(ALL)))
        assert "cabin_note" not in c["live_status"]["flights"]
        d = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-25 בינואר מחלקה ראשונה", None, TODAY), svc(FakeHttp({})))
        assert d["live_status"]["flights"]["cabin_note"] == "ביקשתם מחלקה ראשונה. אין לנו מקור שמסנן לפי מחלקה זו — בדקו באתרי החברות."


def test_shabbat_explanation_when_nothing_is_found():
    with env():
        # Saturday 12.12.2026, nothing answers -> the note explains Shabbat and offers Friday and Sunday
        a = add_live(answer("טיסה לאילת ב-12 בדצמבר כיוון אחד", None, TODAY), svc(FakeHttp({})))
        note = a["live_status"]["flights"]["note"]
        assert "ביקשתם יציאה בשבת (12.12). אל על וישראייר בדרך כלל לא טסות בשבת" in note
        assert "יום שישי (11.12) או מוצאי שבת (שבת בערב, או יום ראשון 13.12)" in note
        b = add_live(answer("טיסה לאילת ב-13 בדצמבר כיוון אחד", None, TODAY), svc(FakeHttp({})))
        assert "שבת" not in (b["live_status"]["flights"]["note"] or "")
        c = add_live(answer("טיסה לאתונה ב-21 בינואר חזרה ב-23 בינואר", None, TODAY), svc(FakeHttp({})))   # 23.1.2027 is a Saturday
        assert "ביקשתם חזרה בשבת (23.1)" in c["live_status"]["flights"]["note"]


def test_stops_and_baggage_filters():
    from travel.live.service import apply_baggage, apply_stops
    items = [{"outbound": {"stops": 0}, "inbound": {"stops": 0}, "baggage_included": False},
             {"outbound": {"stops": 1}, "inbound": {"stops": 2}, "baggage_included": True},
             {"outbound": {"stops": 1}, "inbound": None, "baggage_included": None}]
    assert apply_stops(items, 1) == [items[0], items[2]] and apply_stops(items, None) == items and apply_stops(items, 2) == items
    assert apply_baggage(items, "checked") == [items[1], items[2]] and apply_baggage(items, "none") == items


def test_covers_label_says_what_the_price_is_for():
    with env(TRAVEL_LIVE_ISRAIR="0"):
        out = svc(FakeHttp(ALL)).search(Q_ATH)
        assert out[0]["covers_label"] == "הלוך-חזור, סה\"כ למבוגר אחד" and out[0]["sellers"][0]["covers_label"]
    with env(TRAVELPAYOUTS_TOKEN="t", **OFF):
        assert svc(FakeHttp(ALL)).search(Q_TP)[0]["covers_label"] == "הלוך-חזור, מחיר לנוסע אחד"
    with env(TRAVEL_LIVE_ELAL="0"):
        q = FareQuery("TLV", "ETM", dt.date(2027, 1, 21), dt.date(2027, 1, 24), 2, 2, 0)
        assert svc(FakeHttp(ALL)).search(q)[0]["covers_label"] == "הלוך-חזור, סה\"כ ל-2 מבוגרים + 2 ילדים"


def test_party_children_and_quick_mode():
    from travel.live.service import guests_text
    assert guests_text(1, 1, 1) == "מבוגר אחד + ילד אחד + תינוק אחד" and guests_text(2, 2, 0) == "-2 מבוגרים + 2 ילדים"
    with env():
        http = FakeHttp(ALL)
        a = add_live(answer("מלון באילת 19-21 בינואר זוג + 2 ילדים בני 4 ו-14", None, TODAY), svc(http))
        # the 14-year-old is priced as an adult; the 4-year-old as a child - and the card says who the price is for
        assert http.calls[0]["body"]["params"]["arguments"]["rooms"] == [{"adults": 3, "children": 1}]
        assert a["stays"][0]["guests_label"] == "המחיר ל-3 מבוגרים + ילד אחד"
        # children without ages: one question first, the source is not asked with a wrong party
        a = add_live(answer("מלון באילת לסוף שבוע זוג + 2", None, TODAY), svc(FakeHttp({})))
        assert a["question"] == "בני כמה הילדים? (למשל 4 ו-9)" and a["live_status"]["stays"]["reason"] == "needs_details"
        fq = query_from_answer(answer("טיסה לדובאי 1-8 במרץ 2+2", None, TODAY))
        assert (fq.adults, fq.children) == (2, 2)
        # quick mode: nothing goes out, the answer is the phase-0 answer
        http = FakeHttp({})
        q = "טיסה לאתונה ב-21 בינואר חזרה ב-25"
        a = add_live(answer(q, None, TODAY), svc(http), live=False)
        assert http.calls == [] and a["itineraries"] == [] and a["status"] == "ready" and a["providers"]
        assert a["live_status"]["flights"]["reason"] == "live_not_requested"


def test_same_search_at_once_makes_one_call():
    import threading
    import time as _t

    class Slow(FakeHttp):
        def __call__(self, *a, **k):
            _t.sleep(0.4)
            return super().__call__(*a, **k)
    with env():
        http = Slow({ELAL_URL: ALL[ELAL_URL]})
        sv = LiveService(http=http, now=lambda: dt.datetime.now(dt.timezone.utc), queue_wait_sec=5)
        out = []
        ts = [threading.Thread(target=lambda: out.append(sv.search(Q_ATH, only=["elal"]))) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        assert len(http.to("elal.bazak.ai")) == 1, len(http.to("elal.bazak.ai"))      # one call for three shoppers
        assert len(out) == 3 and all(o for o in out)


def test_flexible_destination_cheapest_cities_for_the_month():
    import json as _j
    from travel.live import flexible
    body = open(os.path.join(os.path.dirname(__file__), "fixtures", "travelpayouts_cheapest_destinations_doc_style.json"), encoding="utf-8").read()
    got = flexible.parse(body, "europe")
    assert [x["code"] for x in got] == ["SOF", "ATH", "LCA"]                   # Bangkok is not Europe, ZZZ is unknown, Athens once (the cheaper)
    assert got[1]["price_ils"] == 455 and got[0]["destination"] == "סופיה" and got[0]["stops"] == 0
    assert got[0]["booking_url"].startswith("https://www.aviasales.com/search/TLV0903SOF14031") and "utm_source=actolyx" in got[0]["booking_url"]
    assert got[0]["query"] == "טיסה לסופיה 9.3.2027 חזרה 14.3.2027"
    assert len(flexible.parse(body, None)) == 4                                    # no region: Bangkok too
    try:
        flexible.parse(body.replace('"ILS"', '"USD"'), "europe")
        assert False
    except ValueError:
        pass
    with env(TRAVELPAYOUTS_TOKEN="t0k"):
        http = FakeHttp({"https://api.travelpayouts.com/": (200, {}, body)})
        sv = svc(http)
        a = add_live(answer("טיסה זולה לאירופה במרץ", None, TODAY), sv)
        assert [x["code"] for x in a["suggestions"]] == ["SOF", "ATH", "LCA"] and a["itineraries"] == []
        call = http.to("travelpayouts")[0]["url"]
        assert "origin=TLV" in call and "destination" not in call and "departure_at=2027-03" in call and "unique=true" in call
        add_live(answer("טיסה זולה לאירופה במרץ", None, TODAY), sv)
        assert len(http.to("travelpayouts")) == 1                                  # the second search is served from the cache
        down = add_live(answer("טיסה זולה לאירופה בפברואר", None, TODAY), svc(FakeHttp({"https://api.travelpayouts.com/": OSError("down")})))
        assert down["suggestions"] == [] and down["live_status"]["flights"]["note"].startswith("לא הצלחנו לבדוק כרגע יעדים זולים")
    q = answer("טיסה זולה לאירופה", None, TODAY)
    assert q["status"] == "needs_clarification" and q["question"].startswith("באיזה חודש")
    assert answer("טיסה זולה לאירופה במרץ", None, TODAY)["understood"].startswith("טיסה: תל אביב ← יעד גמיש (אירופה) | חודש מרץ 2027")


def test_month_package_flight_plus_hotel_estimate():
    from travel.live import flexible
    body = open(os.path.join(os.path.dirname(__file__), "fixtures", "travelpayouts_cheapest_destinations_doc_style.json"), encoding="utf-8").read()
    fares = flexible.parse_fares(body)
    assert [f["price_ils"] for f in fares][:3] == [100, 412, 455] and fares[2]["nights"] == 4
    assert flexible.parse_fares(body, 5)[0]["price_ils"] == 412 and all(f["nights"] == 5 for f in flexible.parse_fares(body, 5))
    with env(TRAVELPAYOUTS_TOKEN="t0k"):
        http = FakeHttp({"https://api.travelpayouts.com/": (200, {}, body)})
        sv = svc(http)
        sv.search_stays = lambda q, limit=20, only=None: [{"name": "מלון בדיקה", "price_total": 1000.0, "price_label": "החל מ-", "booking_url": "https://x", "image": None}]
        sv.take_status = lambda q: [{"source": "fattal", "name_he": "פתאל", "state": "answered"}]
        a = add_live(answer("חבילה לרומא במרץ", None, TODAY), sv)
        assert a["status"] == "ready" and a["package_options"] == [] or a["package_options"]
        a = add_live(answer("חבילה לאתונה במרץ זוג", None, TODAY), sv)
        po = a["package_options"][0]
        assert "destination" not in http.to("travelpayouts")[-1]["url"].replace("destination=ATH", "")
        assert po["flight"]["total_ils"] == po["flight"]["price_ils"] * 2 and po["hotel"]["name"] == "מלון בדיקה"
        assert po["total_ils"] == po["flight"]["total_ils"] + 1000 and "לא חבילה מוזמנת" in po["label"]


if __name__ == "__main__":
    n = bad = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            n += 1
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                bad += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, str(e)[:2000])
    print("live tests:", n, "failed:", bad)
    sys.exit(1 if bad else 0)
