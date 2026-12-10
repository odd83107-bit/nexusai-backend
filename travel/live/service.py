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
import datetime as _dt
from typing import Any, Callable, Dict, List, Optional

from .base import FareAdapter, FareQuery, StayQuery, utcnow
from .cache import Breaker, Counters, RateLimiter, TTLCache
from .elal import ElAlAdapter
from .fattal import FattalAdapter
from .israir import IsrairAdapter
from .merge import age_text, merge
from .travelpayouts import TravelpayoutsAdapter

OVERALL_TIMEOUT_SEC = 9.0
STAY_PRICE_NOTE = "מחיר החל מ-; המחיר הסופי נקבע באתר המלון"


class LiveService:
    def __init__(self, adapters: Optional[List[FareAdapter]] = None, stay_adapters: Optional[List[FareAdapter]] = None,
                 http: Optional[Callable[..., Any]] = None, now: Callable[[], _dt.datetime] = utcnow,
                 queue_wait_sec: float = 3.0):
        self.adapters = adapters if adapters is not None else [IsrairAdapter(), ElAlAdapter(), TravelpayoutsAdapter()]
        self.stay_adapters = stay_adapters if stay_adapters is not None else [FattalAdapter()]
        for a in self.adapters + self.stay_adapters:
            if a.cost_per_call != 0:
                raise ValueError("adapter %s is not free: refused" % a.name)
        self._http, self._now, self._wait = http, now, queue_wait_sec
        self.cache = TTLCache()
        self.limits = {a.name: RateLimiter(a.max_per_minute) for a in self.adapters + self.stay_adapters}
        self.breakers = {a.name: Breaker() for a in self.adapters + self.stay_adapters}
        self.counters = Counters()
        self._pool: Optional[_cf.ThreadPoolExecutor] = None

    def _http_fn(self) -> Callable[..., Any]:
        if self._http is None:
            from .http import request            # imported only when a live call is really about to happen
            self._http = request
        return self._http

    def _one(self, a: FareAdapter, q: Any) -> List[Any]:
        key = (a.name,) + q.key()
        hit = self.cache.get(key)
        if hit is not None:
            self.counters.add(a.name, "cache_hits")
            return hit
        if self.breakers[a.name].open():
            return []
        if not self.limits[a.name].acquire(self._wait):
            self.counters.add(a.name, "rate_limited")
            return []
        try:
            hit = self.cache.get(key)             # someone ahead of us in the queue may have fetched the same search
            if hit is not None:
                self.counters.add(a.name, "cache_hits")
                return hit
            self.counters.add(a.name, "calls")
            self.counters.add(a.name, "cost", a.cost_per_call)
            res = a.fetch(q, self._http_fn())
            self.cache.put(key, res, a.cache_ttl_sec)
            return res
        except Exception:
            self.counters.add(a.name, "errors")
            self.breakers[a.name].trip()
            return []
        finally:
            self.limits[a.name].release()

    def _run(self, adapters: List[FareAdapter], q: Any) -> List[Any]:
        active = [a for a in adapters if a.enabled() and a.covers(q)]
        if not active:
            return []
        if self._pool is None:
            self._pool = _cf.ThreadPoolExecutor(max_workers=6, thread_name_prefix="travel-live")
        futs = [self._pool.submit(self._one, a, q) for a in active]
        items: List[Any] = []
        try:
            for f in _cf.as_completed(futs, timeout=OVERALL_TIMEOUT_SEC):
                try:
                    items += f.result()
                except Exception:
                    pass
        except _cf.TimeoutError:
            pass
        return items

    def search(self, q: FareQuery) -> List[Dict[str, Any]]:
        return merge(self._run(self.adapters, q), self._now(), q.direct_only)

    def search_stays(self, q: StayQuery, limit: int = 20) -> List[Dict[str, Any]]:
        now = self._now()
        out = []
        for s in self._run(self.stay_adapters, q):
            d = dict(s)
            d["age_minutes"] = max(0, int((now - s["fetched_at"]).total_seconds() // 60))
            d["checked_label"] = age_text(d["age_minutes"])
            d["fetched_at"] = s["fetched_at"].isoformat(timespec="seconds")
            d["price_label"] = "החל מ-₪%s ל-%d לילות" % (format(int(round(s["price_total"])), ","), s["nights"]) \
                if s["nights"] != 1 else "החל מ-₪%s ללילה" % format(int(round(s["price_total"])), ",")
            d["price_note"] = STAY_PRICE_NOTE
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
    return FareQuery(o["code"], d["code"], dep, None if s.get("one_way") else ret, s["adults"], s["children"],
                     s["infants"], s.get("direct_only") is True)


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
    return StayQuery(name, dep, ret, s["adults"], s["children"], s["infants"], s["rooms"])


def add_live(ans: Dict[str, Any], service: Optional[LiveService] = None) -> Dict[str, Any]:
    """Add `itineraries` and `stays` (possibly empty) to a phase-0 answer. Nothing else in the answer changes."""
    ans["itineraries"], ans["stays"] = [], []
    svc = service or default_service()
    try:
        q = query_from_answer(ans)
        if q is not None:
            ans["itineraries"] = svc.search(q)
    except Exception:
        ans["itineraries"] = []
    try:
        sq = stay_query_from_answer(ans)
        if sq is not None:
            ans["stays"] = svc.search_stays(sq)
    except Exception:
        ans["stays"] = []
    return ans


add_itineraries = add_live      # earlier name, kept for the mounted router
