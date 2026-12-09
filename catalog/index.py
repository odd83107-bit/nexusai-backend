"""SQLite storage + in-memory search over the crawled catalogue."""
from __future__ import annotations

import os
import re
import sqlite3
import time
from dataclasses import asdict
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl

from .models import Product

DB_PATH = os.environ.get("CATALOG_DB", os.path.join(os.path.dirname(__file__), "catalog.db"))
REFERRAL_TAG = {"utm_source": "actolyx", "utm_medium": "price_comparison"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT,
    brand TEXT, category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT DEFAULT '',
    PRIMARY KEY (store, sku)
)"""

_QUOTES = re.compile(r"[\"'׳״`]")
_UNIT_ALIASES = {
    "ליטר": "ליטר", "ליטרים": "ליטר", "ל": "ליטר",
    "קג": "קג", "קילו": "קג", "קילוגרם": "קג",
    "אינץ": "אינץ", "אינטש": "אינץ", "inch": "אינץ",
    "כס": "כס", "כח": "כס", "כוח": "כס",
    "gb": "gb", "גיגה": "gb", "tb": "tb", "טרה": "tb",
    "וואט": "w", "ואט": "w", "w": "w",
}
# A fridge sold as "598 liters" still answers "600 liters"; model numbers get no tolerance.
_TOLERANCE = {"ליטר": 0.05, "אינץ": 0.0, "קג": 0.0, "כס": 0.0, "gb": 0.0, "tb": 0.0, "w": 0.05}
_HEB_PREFIXES = "הלבומכש"


def _norm(text: str) -> str:
    return _QUOTES.sub("", text.lower()).replace("״", "")


def _words(text: str) -> list[str]:
    # split digits from attached Hebrew/Latin unit letters: "8קג" -> "8", "קג"
    text = re.sub(r"(\d)([^\d\s.,x*%/-])", r"\1 \2", _norm(text))
    return re.findall(r"[\w֐-׿%.]+", text)


def _stem(word: str) -> str:
    for suffix in ("ים", "ות"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def save(products: list[Product], store: str) -> int:
    """Replace one store's rows atomically, so a failed crawl never empties the index."""
    con = sqlite3.connect(DB_PATH)
    con.execute(_SCHEMA)
    if "specs" not in [c[1] for c in con.execute("PRAGMA table_info(products)")]:
        con.execute("ALTER TABLE products ADD COLUMN specs TEXT DEFAULT ''")
    now = int(time.time())
    with con:
        con.execute("DELETE FROM products WHERE store = ?", (store,))
        con.executemany(
            "INSERT OR REPLACE INTO products (store, store_name, sku, title, price, url, image, brand, category,"
            " vertical, in_stock, updated_at, specs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(p.store, p.store_name, p.sku, p.title, p.price, p.url, p.image, p.brand, p.category,
              p.vertical, int(p.in_stock), now, p.specs) for p in products],
        )
    con.close()
    return len(products)


class _Row:
    __slots__ = ("p", "words", "word_set", "numbers", "units", "updated_at")

    def __init__(self, p: Product, updated_at: int) -> None:
        self.p = p
        self.updated_at = updated_at
        self.words = _words(p.title)
        self.word_set = set(self.words) | {_stem(w) for w in self.words}
        self.numbers: set[float] = set()
        self.units: dict[str, list[float]] = {}
        # Sizes are read from the title first; the store's tags/description only fill in units the title lacks.
        for source, in_title in ((self.words, True), (_words(p.specs) if p.specs else [], False)):
            found: dict[str, list[float]] = {}
            for i, w in enumerate(source):
                try:
                    value = float(w.replace(",", ""))
                except ValueError:
                    continue
                if in_title:
                    self.numbers.add(value)
                unit = _UNIT_ALIASES.get(source[i + 1]) if i + 1 < len(source) else None
                if unit:
                    found.setdefault(unit, []).append(value)
            for unit, values in found.items():
                self.units.setdefault(unit, values)


_rows: list[_Row] = []
_loaded_mtime = 0.0


def load() -> int:
    global _rows, _loaded_mtime
    if not os.path.exists(DB_PATH):
        _rows = []
        return 0
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = []
    for r in con.execute("SELECT * FROM products WHERE in_stock = 1 AND price > 0"):
        d = dict(r)
        updated = d.pop("updated_at")
        d["in_stock"] = bool(d["in_stock"])
        d["specs"] = d.get("specs") or ""
        rows.append(_Row(Product(**d), updated))
    con.close()
    _rows = rows
    _loaded_mtime = os.path.getmtime(DB_PATH)
    return len(rows)


def _word_matches(q: str, row: _Row) -> bool:
    if q in row.word_set or _stem(q) in row.word_set:
        return True
    # Hebrew one-letter prefixes on the title side: "למקרר", "המקרר"
    return any(len(w) > len(q) and w[0] in _HEB_PREFIXES and w[1:] == q for w in row.words)


def _referral(url: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query.update(REFERRAL_TAG)
    return urlunsplit(parts._replace(query=urlencode(query)))


def search(query: str, limit: int = 20, vertical: str | None = None) -> list[dict]:
    if os.path.exists(DB_PATH) and os.path.getmtime(DB_PATH) != _loaded_mtime:
        load()
    tokens = _words(query)
    words: list[str] = []
    plain_numbers: list[float] = []
    measures: list[tuple[str, float]] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        try:
            value = float(t)
        except ValueError:
            if t not in _UNIT_ALIASES and len(t) > 1:
                words.append(t)
            i += 1
            continue
        unit = _UNIT_ALIASES.get(tokens[i + 1]) if i + 1 < len(tokens) else None
        if unit:
            measures.append((unit, value))
            i += 2
        else:
            plain_numbers.append(value)
            i += 1
    if not (words or plain_numbers or measures):
        return []

    head = words[0] if words else None
    hits: list[tuple[int, float, _Row]] = []
    for row in _rows:
        if vertical and row.p.vertical != vertical:
            continue
        if not all(_word_matches(w, row) for w in words):
            continue
        if not all(n in row.numbers for n in plain_numbers):
            continue
        ok = True
        for unit, value in measures:
            tol = value * _TOLERANCE.get(unit, 0.0)
            have = row.units.get(unit)
            if have is None:
                ok = False
            else:
                ok = any(abs(v - value) <= tol for v in have)
            if not ok:
                break
        if not ok:
            continue
        # The product itself ("מקרר ...") ranks above accessories ("מדף למקרר").
        is_main = 0 if head and row.words and (row.words[0] == head or _stem(row.words[0]) == _stem(head)) else 1
        hits.append((is_main, row.p.price, row))
    hits.sort(key=lambda h: (h[0], h[1]))

    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for _, _, row in hits:
        key = (row.p.store, row.p.sku)
        if key in seen:
            continue
        seen.add(key)
        out.append(_to_dict(row))
        if len(out) >= limit:
            break
    return out


def _to_dict(row: _Row) -> dict:
    d = asdict(row.p)
    d.pop("specs", None)
    d["url"] = _referral(d["url"])
    d["price_text"] = f"₪{row.p.price:,.0f}" if row.p.price == int(row.p.price) else f"₪{row.p.price:,.2f}"
    d["updated_at"] = row.updated_at
    return d


def get(store: str, sku: str) -> dict | None:
    if not _rows:
        load()
    for row in _rows:
        if row.p.store == store and row.p.sku == sku:
            return _to_dict(row)
    return None


def stats() -> dict:
    by_store: dict[str, int] = {}
    for row in _rows:
        by_store[row.p.store_name] = by_store.get(row.p.store_name, 0) + 1
    newest = max((r.updated_at for r in _rows), default=0)
    return {"products": len(_rows), "by_store": by_store, "last_crawl": newest}
