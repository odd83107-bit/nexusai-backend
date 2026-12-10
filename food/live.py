# -*- coding: utf-8 -*-
"""The only door to the providers. Every outbound request of the package goes through `ask`.

- one hard cap for all shoppers together (FOOD_LIVE_PER_MINUTE, default 6 a minute);
- a short in-memory cache (FOOD_LIVE_CACHE_SECONDS, default 15 minutes, at most 300 answers) so the
  same search is not asked twice. It is not a store: nothing is written to disk and old answers are dropped;
- a timeout, and no exception ever reaches the caller.
"""
import threading
import time

from . import config, http

_cache = {}
_lock = threading.Lock()
_limit = http.RateLimit(config.LIVE_PER_MINUTE)
stats = {"asked": 0, "cached": 0, "limited": 0, "errors": 0, "refused": 0}


background_limit = http.RateLimit(max(1, config.LIVE_PER_MINUTE // 3))     # the background reader's own budget


def ask(key, loader, now=None, limiter=None):
    """-> (value or None, status, checked_at). status: live | cached | limited | error | refused."""
    now = time.time() if now is None else now
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] >= config.LIVE_CACHE_SECONDS:
            _cache.pop(key, None)
            hit = None
    if hit:
        stats["cached"] += 1
        return hit[1], "cached", hit[0]
    if not (limiter or _limit).try_acquire(now):
        stats["limited"] += 1
        return None, "limited", None
    stats["asked"] += 1
    try:
        value = loader()
    except http.Refused:
        stats["refused"] += 1
        return None, "refused", None
    except Exception:
        stats["errors"] += 1
        return None, "error", None
    with _lock:
        _cache[key] = (now, value)
        if len(_cache) > config.CACHE_MAX_ENTRIES:
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:len(_cache) - config.CACHE_MAX_ENTRIES]:
                _cache.pop(k, None)
    return value, "live", now


def peek(key, now=None):
    """A cached answer, without asking anybody."""
    now = time.time() if now is None else now
    with _lock:
        hit = _cache.get(key)
    return hit[1] if hit and now - hit[0] < config.LIVE_CACHE_SECONDS else None


def put(key, value, now=None):
    with _lock:
        _cache[key] = (time.time() if now is None else now, value)


def reset(per_minute=None):
    _cache.clear()
    _limit.calls = []
    background_limit.calls = []
    _limit.per_minute = per_minute or config.LIVE_PER_MINUTE
    for k in stats:
        stats[k] = 0
