# -*- coding: utf-8 -*-
"""Static list of Israeli hotels (names, coordinates) - no network, no prices.

DATA: travel/data/il_hotels_osm.tsv - OpenStreetMap (tourism=hotel, named), fetched once through the Overpass API.
LICENCE: (c) OpenStreetMap contributors, ODbL 1.0. Wherever this list is shown, show "© OpenStreetMap contributors".
Wikidata (CC0) was NOT fetched; the `wikidata` column holds the ids OSM already carries.
Most OSM hotels have no addr:city, so each hotel is attached to the nearest known place within 20 km.
"""
from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, List, Optional

CREDIT = "© OpenStreetMap contributors"
_FILE = os.path.join(os.path.dirname(__file__), "data", "il_hotels_osm.tsv")
# place ref (as in parser.BY_REF) -> lat, lon
_CENTERS = {"city:TLV": (32.08, 34.78), "city:ETM": (29.55, 34.95), "city:HFA": (32.80, 34.99),
            "city:JRS": (31.78, 35.22), "city:TIB": (32.79, 35.53), "city:DSE": (31.20, 35.36)}
_STOP = {"מלון", "hotel", "מלונות", "the", "by", "בית", "ב", "אילת", "eilat", "ירושלים", "jerusalem", "תל", "אביב", "tel",
         "aviv", "חיפה", "haifa", "טבריה", "tiberias", "ים", "המלח", "dead", "sea", "לילות", "לילה", "מבוגרים", "חדר"}
_cache: Optional[List[Dict[str, Any]]] = None


def _km(a, b) -> float:
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371.0 * math.hypot(dlat, dlon)


def _tokens(s: str) -> List[str]:
    return [t for t in re.split(r"[^0-9a-zא-ת]+", (s or "").lower()) if t and t not in _STOP]


def load() -> List[Dict[str, Any]]:
    global _cache
    if _cache is None:
        rows = []
        with open(_FILE, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or line.startswith("osm_id"):
                    continue
                p = line.rstrip("\n").split("\t")
                if len(p) != 8:
                    continue
                pos = (float(p[4]), float(p[5]))
                near = min(_CENTERS, key=lambda k: _km(pos, _CENTERS[k]))
                rows.append({"osm_id": p[0], "name_he": p[1], "name_en": p[2], "addr_city": p[3], "lat": pos[0],
                             "lon": pos[1], "stars": p[6], "wikidata": p[7],
                             "place": near if _km(pos, _CENTERS[near]) <= 20 else None,
                             "_tok": set(_tokens(p[1]) + _tokens(p[2]))})
        _cache = rows
    return _cache


def in_place(ref: str) -> List[Dict[str, Any]]:
    return [h for h in load() if h["place"] == ref]


def find_by_name(text: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Hotels whose name shares a distinctive word (4+ letters, not a city or filler word) with the text; more
    shared words first. A helper for stay requests only - not an intent detector."""
    q = set(_tokens(text))
    scored = []
    for h in load():
        common = q & h["_tok"]
        n = len(common)
        if n >= 2 or (n == 1 and len(next(iter(common))) >= 4):
            scored.append((-n, len(h["_tok"]), h["osm_id"], h))
    return [s[3] for s in sorted(scored, key=lambda s: s[:3])[:limit]]


def public(h: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in h.items() if not k.startswith("_")}
