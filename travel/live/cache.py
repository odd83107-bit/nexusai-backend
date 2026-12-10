# -*- coding: utf-8 -*-
"""Small in-memory helpers: TTL cache, per-source rate limit, circuit breaker, call/cost counters. Thread-safe."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple


class TTLCache:
    def __init__(self, max_items: int = 500, clock: Callable[[], float] = time.monotonic):
        self._d: Dict[Any, Tuple[float, Any]] = {}
        self._max, self._clock, self._lock = max_items, clock, threading.Lock()

    def get(self, key: Any) -> Optional[Any]:
        with self._lock:
            hit = self._d.get(key)
            if not hit:
                return None
            if hit[0] <= self._clock():
                del self._d[key]
                return None
            return hit[1]

    def put(self, key: Any, value: Any, ttl: float) -> None:
        with self._lock:
            if len(self._d) >= self._max:
                now = self._clock()
                for k in [k for k, v in self._d.items() if v[0] <= now] or list(self._d)[: self._max // 4]:
                    self._d.pop(k, None)
            self._d[key] = (self._clock() + ttl, value)


class RateLimiter:
    """Hard cap across ALL shoppers: at most `per_minute` calls in any 60 s window and `concurrent` at a time
    (some answers take 13 s; with one at a time a slow city blocked every search behind it).
    acquire(wait) queues: it waits up to `wait` seconds for a free slot, then gives up (the search falls back)."""
    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, concurrent: int = 1):
        self._n, self._clock, self._sleep, self._times, self._lock = per_minute, clock, sleep, [], threading.Lock()
        self._busy, self._max = 0, concurrent

    def _try(self) -> bool:
        with self._lock:
            now = self._clock()
            self._times = [t for t in self._times if now - t < 60.0]
            if self._busy >= self._max or len(self._times) >= self._n:
                return False
            self._times.append(now)
            self._busy += 1
            return True

    def acquire(self, wait: float = 0.0) -> bool:
        deadline = self._clock() + wait
        while True:
            if self._try():
                return True
            if self._clock() >= deadline:
                return False
            self._sleep(0.1)

    def release(self) -> None:
        with self._lock:
            self._busy = max(0, self._busy - 1)


class Breaker:
    """After `threshold` failures in a row the source is skipped for `cooldown` seconds, then tried again.
    One slow answer must not silence a source: a single failure only counts, a success resets the count."""
    def __init__(self, cooldown: float = 120.0, clock: Callable[[], float] = time.monotonic, threshold: int = 2):
        self._until, self._cooldown, self._clock, self._threshold, self._fails = 0.0, cooldown, clock, threshold, 0

    def open(self) -> bool:
        return self._clock() < self._until

    def trip(self) -> None:
        self._fails += 1
        if self._fails >= self._threshold:
            self._until = self._clock() + self._cooldown
            self._fails = 0

    def ok(self) -> None:
        self._fails = 0


class Counters:
    def __init__(self):
        self._lock = threading.Lock()
        self.data: Dict[str, Dict[str, float]] = {}

    def add(self, source: str, what: str, n: float = 1) -> None:
        with self._lock:
            self.data.setdefault(source, {"calls": 0, "cache_hits": 0, "errors": 0, "rate_limited": 0, "cost": 0.0})
            self.data[source][what] += n

    def snapshot(self) -> Dict[str, Dict[str, float]]:
        with self._lock:
            return {k: dict(v) for k, v in self.data.items()}
