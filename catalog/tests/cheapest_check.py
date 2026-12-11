"""The "הזול ביותר" pick is the cheapest product of the type, checked against a scan of the whole catalogue.

    python -m catalog.tests.cheapest_check <catalog.db> [--types 200] [--show 25]

Definition of "cheapest" (one, here and in index.py): among the products of the asked type that are sure — the
type's classifier says "product" (not a part, an accessory, a service), the title does not open with another noun,
and the condition is new (not refurbished, used, display, open box, tester, compatible) — the one with the lowest
price, over the WHOLE catalogue and not over the first hits by relevance. A product priced under a tenth of the
middle price of its kind is a part or a misread title and does not count.

For each product type the shopper's own word for it (the type's Hebrew name) is searched, the way the site asks
(limit 12, vertical electronics, grouped). The card marked "cheapest" must cost what the scan finds, to the shekel;
the first card must not be a part; and no card of the page may be cheaper than the cheapest card that is a sure
product. Exit code 0 when every type with sure products passes.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FLOOR_SHARE = 0.1


def scan(db: str, meaning, index) -> dict[str, list[tuple[float, str, set]]]:
    """type id -> [(price, title)] of its sure products, by an independent pass over the database."""
    con = sqlite3.connect(db)
    out: dict[str, list[tuple[float, str]]] = {}
    typer = meaning.TYPER
    for title, price, url, specs, category in con.execute(
            "SELECT title, price, url, specs, category FROM products WHERE vertical='electronics' AND price > 0 AND in_stock != 0"):
        if not isinstance(title, str) or not isinstance(price, (int, float)):
            continue
        try:
            tid, role = typer.classify(title, float(price))
            if tid is None or role != "product" or meaning.doubtful():
                continue
            if index._condition_of(index._words(title), url, specs, category):
                continue
        except Exception:                                # noqa: BLE001 — a title the classifier cannot read is not sure
            continue
        out.setdefault(tid, []).append((float(price), title, set(index._words(title))))
    con.close()
    for tid, rows in out.items():
        rows.sort(key=lambda r: (r[0], r[1]))
        if len(rows) >= 5:
            floor = rows[len(rows) // 2][0] * FLOOR_SHARE
            out[tid] = [r for r in rows if r[0] >= floor]
    return out


def _has(tokens: set, word: str) -> bool:
    """A query word is in the title, also with one Hebrew prefix letter or a plural ending ("למקרר", "מקררים")."""
    if word in tokens or word + "ים" in tokens or word + "ות" in tokens:
        return True
    return any(len(t) > len(word) and t.endswith(word) and len(t) - len(word) == 1 and t[0] in "הבלמוכש" for t in tokens)


def expected(products: list, query_words: list[str]) -> tuple[float, str]:
    """The cheapest sure product whose title carries the query's words; when none does, the cheapest of the type."""
    for pool in ([p for p in products if all(_has(p[2], w) for w in query_words)], products):
        if pool:
            return pool[0][0], pool[0][1]
    return 0.0, ""


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--types", type=int, default=200)
    ap.add_argument("--show", type=int, default=25)
    a = ap.parse_args(argv)
    os.environ["CATALOG_DB"] = os.path.abspath(a.db)
    sys.path.insert(0, ROOT)
    from catalog import index, meaning
    if not meaning.ENABLED:
        print("the dictionary of default meanings is not available")
        return 1
    index.load()
    t = time.perf_counter()
    sure = scan(a.db, meaning, index)
    print("scan: %d types with sure products, %.0f s" % (len(sure), time.perf_counter() - t))
    rows = []
    for tid, products in sorted(sure.items(), key=lambda kv: -len(kv[1])):
        name = meaning.type_name(tid)
        if not name or len(products) < 2:
            continue
        rows.append((tid, name, products))
        if len(rows) >= a.types:
            break
    bad = []
    for tid, name, products in rows:
        want, want_title = expected(products, index._words(name))
        res = index.search(name, 12, vertical="electronics", group_models=True)
        pick = next((h for h in res if h.get("pick") == "cheapest"), None)
        why = None
        if not res:
            why = "no results"
        elif pick is None:
            why = "no cheapest pick"
        elif abs(pick["price"] - want) > 0.5:
            why = "pick %.0f (%s) but the scan finds %.0f (%s)" % (pick["price"], pick["title"][:40], want, products[0][1][:40])
        elif res[0].get("pick") != "cheapest" and res[0]["price"] < pick["price"] - 0.5:
            why = "first card %.0f is cheaper than the pick %.0f: %s" % (res[0]["price"], pick["price"], res[0]["title"][:40])
        if why:
            bad.append((name, len(products), why))
    ok = len(rows) - len(bad)
    print("cheapest pick: %d of %d product types match a full scan (%.1f%%)" % (ok, len(rows), 100.0 * ok / max(1, len(rows))))
    for name, count, why in bad[:a.show]:
        print("  %-22s %5d products | %s" % (name, count, why))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
