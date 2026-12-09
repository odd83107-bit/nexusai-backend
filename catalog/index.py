"""SQLite storage + in-memory search over the crawled catalogue."""
from __future__ import annotations

import os
import re
import sqlite3
import time
from dataclasses import asdict

from . import affiliates, shipping
from .models import Product

DB_PATH = os.environ.get("CATALOG_DB", os.path.join(os.path.dirname(__file__), "catalog.db"))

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
# How people type it -> how stores write it.
_QUERY_REWRITES = [
    (r"כו?ח[ות]? סוס", "כס"), (r"(?<![a-z0-9])tv(?![a-z0-9])", "טלוויזיה"), (r"טלויזיה", "טלוויזיה"), (r"קילו(גרם)?(?![א-ת])", "קג"),
    (r"אינצ'?", "אינץ"), (r"(?<![a-z])inch(es)?(?![a-z])", "אינץ"),
]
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


def count(store: str) -> int:
    if not os.path.exists(DB_PATH):
        return 0
    con = sqlite3.connect(DB_PATH)
    try:
        return con.execute("SELECT COUNT(*) FROM products WHERE store = ?", (store,)).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


class _Row:
    __slots__ = ("p", "words", "word_set", "numbers", "units", "updated_at", "model")

    def __init__(self, p: Product, updated_at: int) -> None:
        self.p = p
        self.updated_at = updated_at
        self.model = model_key(p.title)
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


TYPICAL_PRICE_SHARE = 0.2
_MODEL_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/.~]{3,}")


def model_key(title: str) -> str | None:
    """Manufacturer model code in a title (e.g. RT42CG6004S9, SJ-5878-SL), normalised; None when there is none."""
    best = ""
    for token in _MODEL_TOKEN.findall(title):
        code = re.sub(r"[^A-Za-z0-9]", "", token).upper()
        letters = sum(c.isalpha() for c in code)
        digits = sum(c.isdigit() for c in code)
        if len(code) >= 5 and letters >= 2 and digits >= 2 and len(code) > len(best):
            best = code
    return best or None


def search(query: str, limit: int = 20, vertical: str | None = None, group_models: bool = False) -> list[dict]:
    if os.path.exists(DB_PATH) and os.path.getmtime(DB_PATH) != _loaded_mtime:
        load()
    for phrase, short in _QUERY_REWRITES:
        query = re.sub(phrase, short, query, flags=re.IGNORECASE)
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

    if group_models:
        return _group_by_model(hits, limit)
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


def _price_text(price: float) -> str:
    return f"₪{price:,.0f}" if price == int(price) else f"₪{price:,.2f}"


def _group_by_model(hits: list[tuple[int, float, "_Row"]], limit: int) -> list[dict]:
    """One result per model: the cheapest offer, plus what the same model costs in the other stores.

    Three picks lead the list: the cheapest, the most widely sold, and a higher-end model.
    They rest on price and on how many stores carry the model — we hold no quality ratings.
    """
    groups: dict[str, dict] = {}
    for is_main, _, row in hits:                 # hits are already sorted: main products first, then by price
        key = row.model or f"{row.p.store}:{row.p.sku}"
        g = groups.setdefault(key, {"main": is_main == 0, "per_store": {}})
        best = g["per_store"].get(row.p.store)
        if best is None or row.p.price < best.p.price:
            g["per_store"][row.p.store] = row
    summaries = []
    for g in groups.values():
        offers = [_offer(r) for r in g["per_store"].values()]
        offers.sort(key=lambda o: (o["total"], not affiliates.is_active(o["store"])))
        summaries.append({"main": g["main"], "offers": offers, "price": offers[0]["total"]})
    # A broad search ("מקרר") also matches miniature variants (a 7-litre car fridge). They stay in the list,
    # but after the typical products: anything priced under 35% of the median counts as a miniature.
    main_prices = sorted(x["price"] for x in summaries if x["main"])
    floor = main_prices[len(main_prices) // 2] * TYPICAL_PRICE_SHARE if len(main_prices) >= 8 else 0
    for x in summaries:
        x["rank"] = 2 if not x["main"] else (1 if x["price"] < floor else 0)
    summaries.sort(key=lambda x: (x["rank"], x["price"]))

    picks: list[tuple[str, str, dict]] = []
    main = [x for x in summaries if x["rank"] == 0]
    if len(main) >= 4:
        picks.append(("cheapest", "הזול ביותר", main[0]))
        median = main[len(main) // 2]["price"]
        popular = max(main, key=lambda x: (len(x["offers"]), -abs(x["price"] - median)))
        if len(popular["offers"]) >= 2:
            picks.append(("popular", f"הפופולרי · נמכר ב-{len(popular['offers'])} חנויות", popular))
        picks.append(("premium", "רמה גבוהה", main[min(len(main) - 1, int(len(main) * 0.8))]))
    ordered: list[tuple[dict, str | None, str | None]] = []
    used: set[int] = set()
    for code, label, x in picks:
        if id(x) not in used:
            used.add(id(x))
            ordered.append((x, code, label))
    ordered += [(x, None, None) for x in summaries if id(x) not in used]

    out: list[dict] = []
    for x, code, label in ordered[:limit]:
        offers = x["offers"]
        best = offers[0]
        d = _to_dict(best["row"])
        for key in ("shipping_fee", "shipping_text", "total", "total_text", "instalments", "pickup", "delivery_days"):
            d[key] = best[key]
        d["model"] = best["row"].model
        d["stores_count"] = len(offers)
        d["other_offers"] = [{k: v for k, v in o.items() if k != "row"} for o in offers[1:]]
        d["saving"] = round(max(o["total"] for o in offers) - best["total"], 2) if len(offers) > 1 else 0
        with_plan = [o for o in offers if o["instalments"]]
        top = max(with_plan, key=lambda o: o["instalments"]) if with_plan else None
        d["best_instalments"] = (
            {"store_name": top["store_name"], "instalments": top["instalments"], "url": top["url"]}
            if top and top["store"] != best["store"] and top["instalments"] > (best["instalments"] or 0) else None
        )
        d["pick"] = code
        d["pick_label"] = label
        out.append(d)
    return out


def _offer(row: "_Row") -> dict:
    """One store's offer for a model, priced as the buyer pays it: product plus published delivery fee."""
    inches = (row.units.get("אינץ") or [None])[0]
    fee, text = shipping.delivery(row.p.store, row.p.price, row.p.title, inches)
    total = row.p.price + (fee or 0)
    return {
        "row": row, "store": row.p.store, "store_name": row.p.store_name, "price": row.p.price,
        "price_text": _price_text(row.p.price), "url": affiliates.tag(row.p.store, row.p.url),
        "shipping_fee": fee, "shipping_text": text, "total": total, "total_text": _price_text(total),
        "instalments": shipping.instalments(row.p.store), "pickup": shipping.pickup(row.p.store),
        "delivery_days": shipping.delivery_days(row.p.store),
    }


def _to_dict(row: _Row) -> dict:
    d = asdict(row.p)
    d.pop("specs", None)
    d["url"] = affiliates.tag(row.p.store, d["url"])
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
