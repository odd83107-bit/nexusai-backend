# -*- coding: utf-8 -*-
"""Runs the enabled sources for one search: cache -> rate limit (with a short queue) -> ONE request per source.

Guarantees:
  * TRAVEL_LIVE=0 switches every source off; each source also has its own switch (see README).
  * Any failure, timeout, 4xx/5xx, rate limit or empty result -> that source is simply absent; if all are absent
    the caller's answer is exactly the phase-0 answer (plus empty `itineraries` / `stays`).
  * A price is served from cache only inside the source's cache_ttl_sec, and always carries fetched_at.
  * Only a shopper's search triggers a call; there is no background crawling. Only read-only search tools.
  * cost_per_call must be 0: a source that costs money is refused at load time; `total_cost` stays 0.
"""
from __future__ import annotations

import concurrent.futures as _cf
import threading as _th
import time as _time
import datetime as _dt
from typing import Any, Callable, Dict, List, Optional

from .base import FareAdapter, FareQuery, StayQuery, utcnow
from .cache import Breaker, Counters, RateLimiter, TTLCache
from .elal import ElAlAdapter
from .fattal import FattalAdapter
from .israir import IsrairAdapter
from .merge import age_text, merge
from ..places import AMENITY_HE, BOARD_HE
from .travelpayouts import TravelpayoutsAdapter

OVERALL_TIMEOUT_SEC = 14.0     # how long one search waits. A source that needs longer keeps running in the background
                               # and fills the cache, so the retry a few seconds later is answered at once.
RETRY_AFTER_SEC = 6
STAY_PRICE_NOTE = "מחיר החל מ-; המחיר הסופי נקבע באתר המלון"


class LiveService:
    def __init__(self, adapters: Optional[List[FareAdapter]] = None, stay_adapters: Optional[List[FareAdapter]] = None,
                 http: Optional[Callable[..., Any]] = None, now: Callable[[], _dt.datetime] = utcnow,
                 queue_wait_sec: float = 3.0, overall_timeout_sec: float = OVERALL_TIMEOUT_SEC):
        self.adapters = adapters if adapters is not None else [IsrairAdapter(), ElAlAdapter(), TravelpayoutsAdapter()]
        self.stay_adapters = stay_adapters if stay_adapters is not None else [FattalAdapter()]
        for a in self.adapters + self.stay_adapters:
            if a.cost_per_call != 0:
                raise ValueError("adapter %s is not free: refused" % a.name)
        self._http, self._now, self._wait, self._overall = http, now, queue_wait_sec, overall_timeout_sec
        self.cache = TTLCache()
        self.limits = {a.name: RateLimiter(a.max_per_minute, concurrent=a.max_concurrent) for a in self.adapters + self.stay_adapters}
        self.breakers = {a.name: Breaker() for a in self.adapters + self.stay_adapters}
        self.counters = Counters()
        self._pool: Optional[_cf.ThreadPoolExecutor] = None
        self._status_of: Dict[int, List[Dict[str, Any]]] = {}
        self._key_locks: Dict[Any, Any] = {}
        self._key_locks_guard = _th.Lock()

    def _http_fn(self) -> Callable[..., Any]:
        if self._http is None:
            from .http import request            # imported only when a live call is really about to happen
            self._http = request
        return self._http

    def _timed(self, a: FareAdapter, q: Any, st: Dict[str, Any], t0: float) -> List[Any]:
        try:
            return self._one(a, q, st)
        finally:
            st["elapsed_ms"] = int((_time.monotonic() - t0) * 1000)      # from the start of this search, queue included

    def _one(self, a: FareAdapter, q: Any, st: Dict[str, Any]) -> List[Any]:
        """Fetch from one source. `st` receives the outcome: answered | empty | failed | busy."""
        def done(res: List[Any], cached: bool) -> List[Any]:
            st.update(state="answered" if res else "empty", count=len(res), cached=cached)
            return res
        key = (a.name,) + q.key()
        hit = self.cache.get(key)
        if hit is not None:
            self.counters.add(a.name, "cache_hits")
            return done(hit, True)
        if self.breakers[a.name].open():
            st.update(state="failed", reason="paused_after_error")
            return []
        with self._key_locks_guard:
            klock = self._key_locks.setdefault(key, _th.Lock())
            if len(self._key_locks) > 2000:             # keep the table small: drop the idle locks
                for k in [k for k, l in self._key_locks.items() if not l.locked() and k != key]:
                    self._key_locks.pop(k, None)
        # single flight: the same search asked by two shoppers at once makes ONE call; the second waits for the first
        # (up to the usual wait) and is then answered from the cache, so the source is asked once, not twice.
        if not klock.acquire(timeout=self._overall):
            st.update(state="busy")
            return []
        try:
            return self._fetch_locked(a, q, st, key, done)
        finally:
            klock.release()

    def _fetch_locked(self, a: FareAdapter, q: Any, st: Dict[str, Any], key: Any, done: Callable[..., Any]) -> List[Any]:
        hit = self.cache.get(key)
        if hit is not None:
            self.counters.add(a.name, "cache_hits")
            return done(hit, True)
        if not self.limits[a.name].acquire(self._wait):
            self.counters.add(a.name, "rate_limited")
            st.update(state="busy")
            return []
        try:
            hit = self.cache.get(key)             # someone ahead of us in the queue may have fetched the same search
            if hit is not None:
                self.counters.add(a.name, "cache_hits")
                return done(hit, True)
            self.counters.add(a.name, "calls")
            self.counters.add(a.name, "cost", a.cost_per_call)
            res = a.fetch(q, self._http_fn())
            self.cache.put(key, res, a.cache_ttl_sec)
            self.breakers[a.name].ok()
            return done(res, False)
        except Exception as e:
            self.counters.add(a.name, "errors")
            self.breakers[a.name].trip()
            st.update(state="failed", reason=type(e).__name__)
            return []
        finally:
            self.limits[a.name].release()

    def _run(self, adapters: List[FareAdapter], q: Any) -> List[Any]:
        """Returns the items; self.last_status (per call, returned by search*/status) says what each source did:
        off | not_covered | answered | empty | failed | busy | timeout."""
        status: List[Dict[str, Any]] = []
        active = []
        for a in adapters:
            st = {"source": a.name, "name_he": a.display_name, "state": "off", "count": 0}
            if a.enabled():
                if a.covers(q):
                    st["state"] = "timeout"       # replaced by the real outcome when the source returns in time
                    active.append((a, st))
                else:
                    st["state"] = "not_covered"
            elif not a.env_switch or a.name == "travelpayouts":
                continue                          # a source that is not set up yet is not reported to the page
            status.append(st)
        self._status_of[id(q)] = status
        if not active:
            return []
        if self._pool is None:
            self._pool = _cf.ThreadPoolExecutor(max_workers=6, thread_name_prefix="travel-live")
        t0 = _time.monotonic()
        futs = [self._pool.submit(self._timed, a, q, st, t0) for a, st in active]
        items: List[Any] = []
        try:
            # a request for ONE source (the page's own slow-source call, e.g. El Al) may wait longer: it blocks nothing else
            for f in _cf.as_completed(futs, timeout=self._overall * 1.6 if len(futs) == 1 else self._overall):
                try:
                    items += f.result()
                except Exception:
                    pass
        except _cf.TimeoutError:
            pass
        for _a, st in active:                        # the answer is not in yet: say so, with the time we waited
            if st["state"] == "timeout":
                st["elapsed_ms"] = int((_time.monotonic() - t0) * 1000)
        return items

    def take_status(self, q: Any) -> List[Dict[str, Any]]:
        out = [dict(x) for x in self._status_of.pop(id(q), [])]
        for x in out:                                  # one machine-readable reason per source
            if "reason" not in x:
                x["reason"] = {"timeout": "timeout", "busy": "busy", "empty": "no_results"}.get(x["state"])
        return out

    def search(self, q: FareQuery, only: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """`only` = source names to ask (two-stage fill: the page asks israir first, then elal; the cache makes a
        later full search instant)."""
        out = merge(self._run([a for a in self.adapters if only is None or a.name in only], q), self._now(), q.direct_only)
        trip = "הלוך-חזור" if q.return_date else "כיוון אחד"
        party = guests_text(q.adults, q.children, q.infants)
        for c in out:                              # say exactly what the price covers, so it can be compared
            for x in [c] + c["sellers"]:
                x["covers_label"] = "%s, %s" % (trip, "מחיר לנוסע אחד" if x["price_basis"] == "per_adult"
                                                else "סה\"כ ל" + party)
        return out

    def search_stays(self, q: StayQuery, limit: int = 20, only: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        now = self._now()
        out = []
        for s in self._run([a for a in self.stay_adapters if only is None or a.name in only], q):
            d = dict(s)
            d["age_minutes"] = max(0, int((now - s["fetched_at"]).total_seconds() // 60))
            d["checked_label"] = age_text(d["age_minutes"])
            d["fetched_at"] = s["fetched_at"].isoformat(timespec="seconds")
            d["price_label"] = "החל מ-₪%s ל-%d לילות" % (format(int(round(s["price_total"])), ","), s["nights"]) \
                if s["nights"] != 1 else "החל מ-₪%s ללילה" % format(int(round(s["price_total"])), ",")
            d["price_note"] = STAY_PRICE_NOTE
            d["price_per_night"] = int(round(d["price_per_night"]))
            for k in ("price_total", "club_price", "base_price"):       # whole shekels only, never "1745.4"
                if isinstance(d.get(k), (int, float)):
                    d[k] = int(round(d[k]))
            n = d.get("rooms_left")
            d["rooms_left_label"] = None if not n else ("נותר חדר אחד" if n == 1 else "נותרו %d חדרים" % n)
            d["guests_text"] = guests_text(q.adults, q.children, q.infants).lstrip("-") + (
                " ב-%d חדרים" % q.rooms if q.rooms > 1 else "")       # short, to wrap on its own line
            d["guests_label"] = "המחיר ל" + guests_text(q.adults, q.children, q.infants) + (
                " ב-%d חדרים" % q.rooms if q.rooms > 1 else "")
            out.append(d)
        out.sort(key=lambda d: (d["price_total"], d["name"] or ""))      # total price only; never commission
        return out[:limit]

    def stats(self) -> Dict[str, Any]:
        snap = self.counters.snapshot()

        def row(a: FareAdapter) -> Dict[str, Any]:
            d = {"enabled": a.enabled(), "switch": a.env_switch, "default_on": a.default_on,
                 "is_aggregator": a.is_aggregator, "is_live": a.is_live, "breaker_open": self.breakers[a.name].open()}
            d.update(snap.get(a.name, {}))
            return d
        return {"sources": {a.name: row(a) for a in self.adapters}, "stay_sources": {a.name: row(a) for a in self.stay_adapters},
                "total_cost": sum(v.get("cost", 0) for v in snap.values())}


_default: Optional[LiveService] = None


def default_service() -> LiveService:
    global _default
    if _default is None:
        _default = LiveService()
    return _default


def guests_text(adults: int, children: int, infants: int) -> str:
    parts = ["מבוגר אחד" if adults == 1 else "-%d מבוגרים" % adults]
    if children:
        parts.append("ילד אחד" if children == 1 else "%d ילדים" % children)
    if infants:
        parts.append("תינוק אחד" if infants == 1 else "%d תינוקות" % infants)
    return " + ".join(parts)


def _party(s: Dict[str, Any]):
    """Adults / children (2-12) / infants as the sources count them: a child of 13+ is priced as an adult."""
    teens = sum(1 for a in (s.get("child_ages") or []) if a > 12)
    teens = min(teens, s["children"])
    return s["adults"] + teens, s["children"] - teens, s["infants"]


def _dates(s: Dict[str, Any]):
    dep = _dt.date.fromisoformat(s["depart"])
    ret = _dt.date.fromisoformat(s["return"]) if s.get("return") else None
    return dep, ret


def query_from_answer(ans: Dict[str, Any]) -> Optional[FareQuery]:
    """A FareQuery from a phase-0 answer; None unless it is a complete flight request."""
    if not ans.get("is_travel") or ans.get("intent") != "flight" or ans.get("status") != "ready":
        return None
    s = ans["slots"]
    o, d = s.get("origin"), s.get("destination")
    if not o or not d or not o.get("code") or not d.get("code") or not s.get("depart"):
        return None
    try:
        dep, ret = _dates(s)
    except ValueError:
        return None
    ad, ch, inf = _party(s)
    return FareQuery(o["code"], d["code"], dep, None if s.get("one_way") else ret, ad, ch, inf,
                     s.get("direct_only") is True, s.get("cabin") or "")


def stay_query_from_answer(ans: Dict[str, Any]) -> Optional[StayQuery]:
    """A StayQuery from a phase-0 answer; None unless it is a complete stay request (or flight + stay)."""
    if not ans.get("is_travel") or ans.get("status") != "ready":
        return None
    s = ans["slots"]
    if not (ans.get("intent") == "stay" or s.get("also_stay")):
        return None
    d = s.get("destination")
    if not d or not s.get("depart") or not s.get("return"):
        return None
    try:
        dep, ret = _dates(s)
    except ValueError:
        return None
    name = (d.get("name_en") or "").split(" (")[0]
    ad, ch, inf = _party(s)
    return StayQuery(name, dep, ret, ad, ch, inf, s["rooms"], tuple(s.get("boards") or ()), tuple(s.get("amenities") or ()))


NO_SOURCE_NOTE = {
    "flights": "בקו הזה אין לנו כרגע מחירים חיים (יש לנו ישראייר ואל על מנתב\"ג, ואילת). אפשר לבדוק באתרים שבקישורים למטה.",
    "stays": "למקום הזה אין לנו כרגע מחירים חיים (יש לנו רשת מלונות פתאל ביעדים נבחרים). אפשר לבדוק באתרים שבקישורים למטה."}


def filters_note(s: Dict[str, Any]) -> Optional[str]:
    """Say what was asked for and where it is applied (the live source filters; the website links do not carry it)."""
    asked = [BOARD_HE[b] for b in s.get("boards") or []] + [AMENITY_HE[a] for a in s.get("amenities") or []]
    if not asked:
        return None
    return ("ביקשתם: %s. בתוצאות פתאל סיננו לפי זה; בקישורים לאתרים האחרים לא סיננו — צריך לסנן שם בעצמכם."
            % ", ".join(asked))


def apply_budget(items: List[Dict[str, Any]], budget: Optional[Dict[str, Any]], kind: str,
                 nights: int, people: int):
    """Keep what fits the shopper's budget and SAY what happened. Returns (items, note or None).
    Only ILS amounts can be compared (an item without a price in shekels is kept and not judged).
    per="night" compares the price per night, per="person" the price per person, otherwise the total."""
    if not budget or not items:
        return items, None
    if (budget.get("currency") or "ILS").upper() != "ILS":
        return items, "הוגדר תקציב ב-%s; סינון לפי תקציב נעשה כרגע רק בשקלים." % budget.get("currency")
    limit, per = float(budget["amount"]), budget.get("per")

    def value(it):
        v = it.get("price_total") if kind == "stays" else it.get("price_ils")
        if v is None:
            return None
        if per == "night":
            return v / max(nights, 1)
        if per == "person":
            return v / max(people, 1)
        return v
    vals = [value(i) for i in items]
    known = [v for v in vals if v is not None]
    if not known:
        return items, None
    unit = " ללילה" if per == "night" else (" לאדם" if per == "person" else "")
    ok = [i for i, v in zip(items, vals) if v is None or v <= limit]
    if ok:
        hidden = len(items) - len(ok)
        return ok, ("הוצגו רק תוצאות עד התקציב (₪%s%s)%s." % (format(int(limit), ","), unit, "; %d תוצאות מעל התקציב הוסתרו" % hidden if hidden else "")
                    ) if hidden else None
    cheapest = min(known)
    return items, "אין תוצאה בתקציב של ₪%s%s. הזולה ביותר היא ₪%s%s, כלומר ₪%s מעל." % (
        format(int(limit), ","), unit, format(int(round(cheapest)), ","), unit, format(int(round(cheapest - limit)), ","))


NEAR_HEADER = "לא מצאנו בדיוק בתאריכים שביקשתם — הנה הקרובים"


def hebrew_minutes(m: int) -> str:
    """Minutes as people say them: 20 -> "20 דקות", 60 -> "שעה", 150 -> "שעתיים וחצי", 200 -> "3 שעות ו-20 דקות"."""
    h, r = divmod(int(m), 60)
    hs = "" if h == 0 else "שעה" if h == 1 else "שעתיים" if h == 2 else "%d שעות" % h
    if r == 0:
        return hs
    if r == 30 and h:
        return hs + " וחצי"
    if not hs:
        return "דקה" if r == 1 else "%d דקות" % r
    return "%s ודקה" % hs if r == 1 else "%s ו-%d דקות" % (hs, r)


def _mins(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _in_window(t: int, w0: int, w1: int) -> bool:
    return (w0 <= t <= w1) if w0 <= w1 else (t >= w0 or t <= w1)          # a window past midnight: 21:00-05:59


def _gap(t: int, w0: int, w1: int):
    """(minutes outside the window, "אחרי" / "לפני"); distance to the nearest edge, around the clock."""
    if _in_window(t, w0, w1):
        return 0, ""
    if w0 <= w1:                                  # an ordinary window inside one day: plain distance
        return (w0 - t, "לפני") if t < w0 else (t - w1, "אחרי")
    after = (t - w1) % 1440
    before = (w0 - t) % 1440
    return (after, "אחרי") if after <= before else (before, "לפני")


def apply_time(items: List[Dict[str, Any]], pref: Optional[Dict[str, Any]], leg: str, kind_he: str):
    """Filter flights by the wished time of day on the outbound or the return leg.
    Some match -> only those, with a note. None -> all, nearest first, each with time_diff_text, and a note that says
    which one is nearest and by how much."""
    if not pref or not items:
        return items, None
    w0, w1 = _mins(pref["from"]), _mins(pref["to"])
    scored = []
    for it in items:
        node = it.get(leg)
        t = node.get("dep") if isinstance(node, dict) else None
        if not t or len(t) < 16:
            scored.append((None, "", it, ""))
            continue
        tm = _mins(t[11:16])
        g, side = _gap(tm, w0, w1)
        scored.append((g, side, it, t[11:16]))
    known = [x for x in scored if x[0] is not None]
    if not known:
        return items, None
    ok = [x for x in known if x[0] == 0]
    if ok:
        hidden = len(items) - len(ok)
        return [x[2] for x in ok] + [x[2] for x in scored if x[0] is None], (
            "הוצגו רק טיסות %s (%s); %d טיסות בשעות אחרות הוסתרו." % (kind_he, pref["label"], hidden) if hidden else None)
    known.sort(key=lambda x: x[0])
    for g, side, it, hhmm in known:
        it["time_diff_text"] = "%s %s השעה שביקשתם" % (hebrew_minutes(g), side)
    g, side, _it, hhmm = known[0]
    return [x[2] for x in known] + [x[2] for x in scored if x[0] is None], (
        "לא מצאנו %s (%s); הכי קרוב יוצא ב-%s, %s %s." % (kind_he + " בשעה הזאת" if False else "טיסה בשעה הזאת", pref["label"], hhmm, hebrew_minutes(g), side))


def apply_stops(items: List[Dict[str, Any]], max_stops: Optional[int]) -> List[Dict[str, Any]]:
    """Drop itineraries with more stops than asked, where the source states the stops (Israir: direct, El Al, Aviasales)."""
    if not max_stops:
        return items
    keep = []
    for it in items:
        legs = [it.get("outbound"), it.get("inbound")]
        if all(l is None or l.get("stops") is None or l["stops"] <= max_stops for l in legs):
            keep.append(it)
    return keep


def apply_baggage(items: List[Dict[str, Any]], baggage: Optional[str]) -> List[Dict[str, Any]]:
    """"With a suitcase": hide fares the source marks as WITHOUT checked baggage; unknown stays (and says so on the card)."""
    if baggage != "checked":
        return items
    return [it for it in items if it.get("baggage_included") is not False]


def _add_flexible(ans: Dict[str, Any], svc: LiveService, only: Optional[List[str]]) -> Dict[str, Any]:
    """"Cheap flight to Europe in March": the cheapest cities for the month from Aviasales' cache (one cached request)."""
    from . import flexible
    s = ans["slots"]
    block: Dict[str, Any] = {"asked": False, "reason": None, "sources": [], "note": None}
    ad = next((a for a in svc.adapters if a.name == "travelpayouts"), None)
    dep, month = s.get("depart"), s.get("month")
    ym = dep.strftime("%Y-%m") if dep else month
    if ans.get("status") != "ready" or not ym:
        block["reason"] = "needs_details"
    elif ad is None or not ad.enabled() or (only is not None and "travelpayouts" not in only):
        block["reason"] = "not_requested" if only is not None and "travelpayouts" not in (only or []) else "no_live_source_for_this_search"
        block["note"] = "אין לנו כרגע מקור למחירי יעדים גמישים. אפשר לבדוק באתרים שבקישורים למטה."
    else:
        key = ("flexible", "TLV", ym, bool(s.get("one_way")), bool(s.get("direct_only")), s.get("anywhere_region") or "")
        st = {"source": "travelpayouts", "name_he": "Aviasales", "state": "answered", "count": 0}
        res = svc.cache.get(key)
        t0 = _time.monotonic()
        try:
            if res is None:
                if svc.breakers["travelpayouts"].open() or not svc.limits["travelpayouts"].acquire(svc._wait):
                    raise OSError("busy")
                try:
                    svc.counters.add("travelpayouts", "calls")
                    res = flexible.fetch("TLV", ym, bool(s.get("one_way")), bool(s.get("direct_only")), s.get("anywhere_region"),
                                         svc._http_fn(), timeout=ad.timeout_sec)
                    svc.cache.put(key, res, ad.cache_ttl_sec)
                    svc.breakers["travelpayouts"].ok()
                finally:
                    svc.limits["travelpayouts"].release()
            else:
                st["cached"] = True
            ans["suggestions"] = res
            st.update(state="answered" if res else "empty", count=len(res))
            block["asked"] = True
            if not res:
                block["note"] = "לא נמצאו כרגע מחירים זולים ליעדים בחודש הזה. אפשר לבדוק באתרים שבקישורים למטה."
        except Exception as e:
            svc.counters.add("travelpayouts", "errors")
            svc.breakers["travelpayouts"].trip()
            st.update(state="failed", reason=type(e).__name__)
            block["asked"] = True
            block["note"] = "לא הצלחנו לבדוק כרגע יעדים זולים. אפשר לבדוק באתרים שבקישורים למטה."
        st["elapsed_ms"] = int((_time.monotonic() - t0) * 1000)
        block["sources"] = [st]
    ans["live_status"] = {"flights": block, "stays": {"asked": False, "reason": "not_requested", "sources": [], "note": None}}
    ans["package_estimate"] = None
    return ans


def _add_month_package(ans: Dict[str, Any], svc: LiveService) -> Dict[str, Any]:
    """"Package to Rome in March": the cheapest round trip of the month (Aviasales cache) + the cheapest hotel for exactly those
    dates (Fattal), one request to each source. An estimate: flight and hotel are booked separately."""
    from . import flexible
    s = ans["slots"]
    d = s["destination"]
    flights: Dict[str, Any] = {"asked": False, "reason": None, "sources": [], "note": None}
    stays: Dict[str, Any] = {"asked": False, "reason": None, "sources": [], "note": None}
    ans["live_status"] = {"flights": flights, "stays": stays}
    ad = next((a for a in svc.adapters if a.name == "travelpayouts"), None)
    nights = s.get("nights")
    if ad is None or not ad.enabled() or not d.get("code") or len(d["code"]) != 3:
        flights["reason"] = "no_live_source_for_this_search"
        flights["note"] = "אין לנו כרגע מקור למחירי טיסה לפי חודש. אפשר לבדוק באתרים שבקישורים למטה."
        return ans
    key = ("monthfares", "TLV", d["code"], s["month"], bool(s.get("direct_only")), nights)
    fares = svc.cache.get(key)
    st = {"source": "travelpayouts", "name_he": "Aviasales", "state": "answered", "count": 0}
    t0 = _time.monotonic()
    try:
        if fares is None:
            if svc.breakers["travelpayouts"].open() or not svc.limits["travelpayouts"].acquire(svc._wait):
                raise OSError("busy")
            try:
                svc.counters.add("travelpayouts", "calls")
                fares = flexible.fetch_fares("TLV", d["code"], s["month"], bool(s.get("direct_only")), nights, svc._http_fn(), ad.timeout_sec)
                svc.cache.put(key, fares, ad.cache_ttl_sec)
                svc.breakers["travelpayouts"].ok()
            finally:
                svc.limits["travelpayouts"].release()
    except Exception as e:
        svc.counters.add("travelpayouts", "errors")
        svc.breakers["travelpayouts"].trip()
        st.update(state="failed", reason=type(e).__name__)
        fares = []
        flights["note"] = "לא הצלחנו לבדוק כרגע טיסות לחודש הזה. אפשר לבדוק באתרים שבקישורים למטה."
    st["elapsed_ms"] = int((_time.monotonic() - t0) * 1000)
    flights["asked"], flights["sources"] = True, [st]
    if not fares:
        st["state"] = st["state"] if st["state"] == "failed" else "empty"
        flights["note"] = flights["note"] or "לא נמצאו כרגע טיסות זולות ליעד בחודש הזה. אפשר לבדוק באתרים שבקישורים למטה."
        return ans
    st["count"] = len(fares)
    best = fares[0]
    pax, kids = s.get("adults", 1), s.get("children", 0)
    flight_total = best["price_ils"] * (pax + kids)
    opt: Dict[str, Any] = {"depart": best["depart"], "return": best["return"], "nights": best["nights"],
                           "flight": {"price_ils": best["price_ils"], "price_basis": "per_adult", "total_ils": flight_total,
                                      "airline": best["airline"], "stops": best["stops"], "booking_url": best["booking_url"]},
                           "hotel": None, "total_ils": None,
                           "query": "טיסה ומלון ל%s %s עד %s" % (d["name_he"], _dmy(best["depart"]), _dmy(best["return"]))}
    flexible_label = "מחיר הטיסה נמצא ב-48 השעות האחרונות לנוסע אחד."
    sub = dict(ans)
    sub["slots"] = dict(s, depart=best["depart"], **{"return": best["return"]}, nights=best["nights"])
    sq = stay_query_from_answer(sub)
    if sq is not None:
        try:
            hotels = svc.search_stays(sq, limit=1)
            stays["asked"], stays["sources"] = True, svc.take_status(sq)
            if hotels:
                h = hotels[0]
                opt["hotel"] = {"name": h["name"], "price_total": h["price_total"], "price_label": h.get("price_label"),
                                "booking_url": h.get("booking_url"), "image": h.get("image")}
                opt["total_ils"] = int(round(flight_total + h["price_total"]))
            else:
                stays["note"] = _note("stays", stays["sources"], 0)
        except Exception:
            stays["asked"], stays["reason"] = True, "error"
    else:
        stays["reason"] = "no_live_source_for_this_search"
        stays["note"] = NO_SOURCE_NOTE["stays"]
    fmt = lambda n: format(int(round(n)), ",")
    if opt["total_ils"]:
        opt["label"] = ("בערך ₪%s: טיסה ₪%s + מלון ₪%s. הטיסה הזולה בחודש והמלון הזול באותם תאריכים; כל אחד מוזמן בנפרד, לא חבילה מוזמנת. %s"
                        % (fmt(opt["total_ils"]), fmt(flight_total), fmt(opt["hotel"]["price_total"]), flexible_label))
    else:
        opt["label"] = "הטיסה הזולה בחודש: ₪%s (%s). לא מצאנו מלון בדוק לאותם תאריכים; אפשר לבדוק באתרים שבקישורים למטה." % (
            fmt(flight_total), flexible_label)
    ans["package_options"] = [opt]
    return ans


def _dmy(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return "%d.%d.%d" % (d.day, d.month, d.year)


def package_estimate(ans: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Flight + hotel asked together: the cheapest flight plus the cheapest hotel, in shekels. NOT a booked package:
    each is bought separately. Only when both prices are known in shekels."""
    s = ans.get("slots") or {}
    if not s.get("also_stay") or not ans.get("itineraries") or not ans.get("stays"):
        return None
    flight = next((i for i in ans["itineraries"] if i.get("price_ils") is not None), None)
    stay = ans["stays"][0] if ans["stays"] and ans["stays"][0].get("price_total") else None
    if not flight or not stay:
        return None
    pax = max(1, s.get("adults", 1) + s.get("children", 0))
    flight_total = flight["price_ils"] * (pax if flight.get("price_basis") == "per_adult" else 1)
    total = int(round(flight_total + stay["price_total"]))
    fmt = lambda n: format(int(round(n)), ",")
    return {"flight_ils": int(round(flight_total)), "stay_ils": int(stay["price_total"]), "total_ils": total,
            "label": "בערך ₪%s: טיסה ₪%s + מלון ₪%s. זו הערכה של הטיסה הזולה והמלון הזול — כל אחד מוזמן בנפרד, לא חבילה." % (
                fmt(total), fmt(flight_total), fmt(stay["price_total"]))}


def shabbat_note(q: FareQuery) -> Optional[str]:
    """Israeli airlines (El Al, Israir) do not usually fly on Shabbat: say so and offer the days around it."""
    parts = []
    for label, d in (("יציאה", q.depart), ("חזרה", q.return_date)):
        if d is not None and d.weekday() == 5:
            fri, sun = d - _dt.timedelta(days=1), d + _dt.timedelta(days=1)
            parts.append("ביקשתם %s בשבת (%d.%d)" % (label, d.day, d.month) + ". אל על וישראייר בדרך כלל לא טסות בשבת, ולכן אולי לא נמצאו טיסות; "
                         "אפשר לנסות יום שישי (%d.%d) או מוצאי שבת (שבת בערב, או יום ראשון %d.%d)." % (fri.day, fri.month, sun.day, sun.month))
    return " ".join(parts) or None


def _note(kind: str, status: List[Dict[str, Any]], found: int) -> Optional[str]:
    """One honest Hebrew line for the page when a live list is empty or partial."""
    asked = [x for x in status if x["state"] in ("answered", "empty", "failed", "busy", "timeout")]
    if not asked:
        return None
    bad = [x["name_he"] for x in asked if x["state"] == "failed"]
    slow = [x["name_he"] for x in asked if x["state"] in ("busy", "timeout")]
    empty = [x["name_he"] for x in asked if x["state"] == "empty"]
    what = "טיסות" if kind == "flights" else "חדרים פנויים"
    parts = []
    if empty:
        parts.append("ב%s לא נמצאו %s בתאריכים האלה" % (" וב".join(empty), what))
    if bad:
        parts.append("לא הצלחנו לבדוק כרגע את %s" % " ואת ".join(bad))
    if slow:
        parts.append("%s עדיין בודק — התשובה בדרך, נסו שוב בעוד כמה שניות" % " ו".join(slow) if len(slow) == 1 else
                     "%s עדיין בודקים — התשובה בדרך, נסו שוב בעוד כמה שניות" % " ו".join(slow))
    if not parts:
        return None
    tail = "אפשר לבדוק באתרים שבקישורים למטה." if not found else ""
    return (". ".join(parts) + ". " + tail).strip()


def add_live(ans: Dict[str, Any], service: Optional[LiveService] = None, live: bool = True,
             only: Optional[List[str]] = None) -> Dict[str, Any]:
    """Add `itineraries`, `stays` and `live_status` to a phase-0 answer. Nothing else in the answer changes.

    live_status = {"flights": {"asked": bool, "reason": str|None, "sources": [...], "note": str|None}, "stays": {...}}
      asked=False + reason "needs_details": the request is not complete yet (the clarifying question is shown);
      reason "not_requested": this kind was not asked for.  sources[].state: answered | empty | failed | busy |
      timeout | not_covered | off.   note: one Hebrew line to show when the list is empty or a source failed.
    """
    ans["itineraries"], ans["stays"], ans["suggestions"], ans["package_options"] = [], [], [], []
    if not live:                                  # quick first call from the page: understanding and links only
        skipped = {"asked": False, "reason": "live_not_requested", "sources": [], "note": None}
        ans["live_status"] = {"flights": dict(skipped), "stays": dict(skipped)}
        return ans
    svc = service or default_service()
    s = ans.get("slots") or {}
    if ans.get("is_travel") and ans.get("intent") == "flight" and s.get("anywhere") and not s.get("destination"):
        return _add_flexible(ans, svc, only)
    if ans.get("is_travel") and ans.get("intent") == "flight" and s.get("also_stay") and s.get("destination") and s.get("month") \
            and not s.get("depart") and ans.get("status") == "ready":
        return _add_month_package(ans, svc)
    wants = {"flights": bool(ans.get("is_travel")) and ans.get("intent") == "flight",
             "stays": bool(ans.get("is_travel")) and (ans.get("intent") == "stay" or bool(s.get("also_stay")))}
    live: Dict[str, Any] = {}
    for kind, build, run, field in (("flights", query_from_answer, lambda q: svc.search(q, only), "itineraries"),
                                    ("stays", stay_query_from_answer, lambda q: svc.search_stays(q, only=only), "stays")):
        block: Dict[str, Any] = {"asked": False, "reason": None if wants[kind] else "not_requested", "sources": [], "note": None}
        try:
            q = build(ans)
            if q is None:
                if wants[kind]:
                    block["reason"] = "needs_details"
            else:
                ans[field] = run(q)
                nts = (q.check_out - q.check_in).days if kind == "stays" else ((q.return_date - q.depart).days if q.return_date else 1)
                tnote = None
                if kind == "flights":
                    ans[field] = apply_baggage(apply_stops(ans[field], s.get("max_stops")), s.get("baggage"))
                    ans[field], tnote = apply_time(ans[field], s.get("time_out"), "outbound", "ביציאה")
                    ans[field], tnote2 = apply_time(ans[field], s.get("time_ret"), "inbound", "בחזרה")
                    tnote = " ".join(x for x in (tnote, tnote2) if x) or None
                    if tnote:
                        block["time_note"] = tnote
                    if any(i.get("near_dates") for i in ans[field]):
                        block["near_header"] = NEAR_HEADER
                if kind == "flights" and q.premium_cabin:
                    names = {"business": "מחלקת עסקים", "premium": "פרימיום אקונומי", "first": "מחלקה ראשונה"}[q.cabin]
                    block["cabin_note"] = ("ביקשתם %s. חיפשנו רק בישראייר (אצלה אפשר לסנן לפי מחלקה); אל על ו-Aviasales לא נבדקו כי איננו "
                                           "יכולים לסנן אצלם לפי מחלקה — בדקו באתריהם." % names) if q.cabin != "first" else (
                        "ביקשתם מחלקה ראשונה. אין לנו מקור שמסנן לפי מחלקה זו — בדקו באתרי החברות.")
                if kind == "stays" and "pets" in (s.get("requests") or []):
                    for it in ans[field]:                      # what the hotel's own text says, or that we do not know
                        it["pets_info"] = ("בתיאור המלון מופיע: «%s»" % it["pets_mention"]) if it.get("pets_mention") else \
                            "אין בנתוני פתאל מידע על קבלת בעלי חיים — כדאי לשאול את המלון"
                ans[field], bnote = apply_budget(ans[field], s.get("budget"), kind, nts, s.get("adults", 1) + s.get("children", 0))
                if bnote:
                    block["budget_note"] = bnote
                block["sources"] = svc.take_status(q)
                block["asked"] = any(x["state"] not in ("off", "not_covered") for x in block["sources"])
                if not block["asked"]:
                    block["reason"] = "no_live_source_for_this_search"
                    block["note"] = NO_SOURCE_NOTE[kind]
                else:
                    block["note"] = _note(kind, block["sources"], len(ans[field]))
                    if kind == "flights" and not ans[field]:
                        sn = shabbat_note(q)
                        if sn:
                            block["note"] = ((block["note"] + " ") if block["note"] else "") + sn
                if any(x["state"] in ("busy", "timeout") for x in block["sources"]):
                    block["retry_after_sec"] = RETRY_AFTER_SEC      # the answer is on its way into the cache
        except Exception:
            ans[field] = []
            block["reason"] = "error"
        live[kind] = block
    if wants["stays"]:
        fn = filters_note(s)
        if fn:
            live["stays"]["filters_note"] = fn
    ans["live_status"] = live
    ans["package_estimate"] = package_estimate(ans)
    return ans


add_itineraries = add_live      # earlier name, kept for the mounted router
