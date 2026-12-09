"""Affiliate programs: which stores pay commission, and how our outgoing links are tagged.

A store's code is read from an environment variable, so joining a program needs no code change:
set the variable on the server and every link to that store carries the code from then on.
"""
from __future__ import annotations

import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BASE_TAG = {"utm_source": "actolyx", "utm_medium": "price_comparison"}

# store key -> (query parameter the store's program expects, environment variable holding our code)
PROGRAMS: dict[str, tuple[str, str]] = {
    "lastprice": ("aff", "AFF_LASTPRICE"),   # lastprice.co.il/affiliate — up to 30%, 2-day cookie, min payout 100 ILS
}


def has_program(store: str) -> bool:
    return store in PROGRAMS


def is_active(store: str) -> bool:
    return store in PROGRAMS and bool(os.environ.get(PROGRAMS[store][1]))


def tag(store: str, url: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query.update(BASE_TAG)
    if is_active(store):
        param, env = PROGRAMS[store]
        query[param] = os.environ[env]
    return urlunsplit(parts._replace(query=urlencode(query)))
