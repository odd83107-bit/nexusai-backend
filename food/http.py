"""One polite HTTP helper: fixed client name, timeout, optional pause, no retries around refusals."""
import json
import threading
import time
import urllib.error
import urllib.request

from . import config


class Refused(Exception):
    """403 / 429 / challenge: recorded and left alone."""


class RateLimit(object):
    """At most `per_minute` calls a minute. try_acquire() never blocks."""

    def __init__(self, per_minute):
        self.per_minute = max(1, per_minute)
        self.calls = []
        self.lock = threading.Lock()

    def try_acquire(self, now=None):
        now = time.time() if now is None else now
        with self.lock:
            self.calls = [t for t in self.calls if now - t < 60]
            if len(self.calls) >= self.per_minute:
                return False
            self.calls.append(now)
            return True


def fetch(url, data=None, headers=None, timeout=None):
    h = {"User-Agent": config.USER_AGENT, "Accept-Language": "he"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout or config.HTTP_TIMEOUT)
        body = resp.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise Refused("%s -> %s" % (url, e.code))
        raise
    if "Just a moment..." in body[:600] or "Access Denied" in body[:600]:
        raise Refused("%s -> challenge" % url)
    return body


def post_json(url, payload, headers=None, timeout=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    return fetch(url, json.dumps(payload).encode("utf-8"), h, timeout)
