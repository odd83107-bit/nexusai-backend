"""Merge a partial catalogue into the local one: python -m catalog.merge <url-or-path>

The server in Israel crawls the stores that refuse foreign servers and serves the result as a small
database file. The scheduled crawl pulls it in with this command before publishing.
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
import tempfile
import time

import httpx

from . import index
from .stores import STORES_BY_VERTICAL

MAX_AGE_HOURS = 36
MIN_SHARE_OF_PREVIOUS = 0.6
# a title that states a monthly payment ("ב 199₪ בחודש ל 36 חודשים") carries the instalment as its price, not the product's price
_MONTHLY = re.compile(r"(?:₪|ש\"?ח)\s*(?:ב|ל)חודש|(?:ב|ל)חודש\s+ל\s*-?\s*\d+\s+חודשים|ל\s*-?\s*\d+\s+חודשים\s+בהוראת\s+קבע")


def merge(source: str) -> int:
    if source.startswith("http"):
        r = httpx.get(source, timeout=120, follow_redirects=True)
        r.raise_for_status()
        fd, path = tempfile.mkstemp(suffix=".db")
        with os.fdopen(fd, "wb") as fh:
            fh.write(r.content)
    else:
        path = source
    src = sqlite3.connect(path)
    src.row_factory = sqlite3.Row
    merged = 0
    active = {s.KEY for stores in STORES_BY_VERTICAL.values() for s in stores}
    # A crawler may declare MARKER: a token it writes into `specs` of every row it saves. Rows of that store without
    # the token come from an older crawler (Petcom's VAT-free Eilat prices) and must never be served.
    markers = {s.KEY: s.MARKER for stores in STORES_BY_VERTICAL.values() for s in stores if getattr(s, "MARKER", None)}
    dst = sqlite3.connect(index.DB_PATH)       # a store taken off the list leaves the catalogue with the next merge
    with dst:
        for (store,) in dst.execute("SELECT DISTINCT store FROM products").fetchall():
            if store not in active:
                dst.execute("DELETE FROM products WHERE store = ?", (store,))
                print(f"[merge] {store}: REMOVED (no longer an active store)", flush=True)
        for store, marker in markers.items():
            gone = dst.execute("DELETE FROM products WHERE store = ? AND instr(coalesce(specs, ''), ?) = 0", (store, marker)).rowcount
            if gone:
                print(f"[merge] {store}: REMOVED {gone} rows written by an older crawler (no '{marker}' marker)", flush=True)
    dst.close()
    for (store,) in src.execute("SELECT DISTINCT store FROM products").fetchall():
        if store not in active:
            continue
        rows = [dict(r) for r in src.execute("SELECT * FROM products WHERE store = ?", (store,))]
        if store in markers:
            rows = [r for r in rows if markers[store] in (r.get("specs") or "")]
        if not rows:
            continue
        age_hours = (time.time() - max(r["updated_at"] for r in rows)) / 3600
        previous = index.count(store)
        full = len(rows)
        rows = [r for r in rows if not _MONTHLY.search(r["title"] or "")]
        # a price of ₪1 or less, or the dummy ₪99,999, is a placeholder a store puts on an unpriced row, never a real price
        rows = [r for r in rows if r["price"] is None or (1.0 < float(r["price"]) and round(float(r["price"])) != 99999)]
        # a repair or installation service ("החלפת סוללה …") and a row whose title is a shop slogan ("משלוח מהיר") are not products
        try:
            from .stores.extras import not_a_product
            from .stores.extras import main_title
            for r in rows:                      # "Galaxy Watch 7 | תומך Wi-Fi ו-Bluetooth" -> the product name only
                r["title"] = main_title(r["title"] or "") or r["title"]
            rows = [r for r in rows if not not_a_product(r["title"] or "")]
            # a store that sells several kinds of things: each product goes to the vertical its own category says
            from .stores.extras import place_rows
            rows = place_rows(store, rows)
        except Exception as exc:                      # the rule is a filter, never a reason to stop a merge
            print(f"[merge] not_a_product skipped: {exc}", flush=True)
        if len(rows) < full:
            print(f"[merge] {store}: dropped {full - len(rows)} monthly-payment rows", flush=True)
        if age_hours > MAX_AGE_HOURS or full < previous * MIN_SHARE_OF_PREVIOUS:
            print(f"[merge] {store}: KEPT OLD ({len(rows)} rows, {age_hours:.0f}h old, {previous} stored)", flush=True)
            continue
        dst = sqlite3.connect(index.DB_PATH)
        cols = [c[1] for c in dst.execute("PRAGMA table_info(products)")]
        for extra in rows[0].keys() if rows else ():       # a column the crawler added must not be dropped here
            if extra not in cols:
                dst.execute(f"ALTER TABLE products ADD COLUMN {extra} TEXT DEFAULT ''")
                cols.append(extra)
        with dst:
            dst.execute("DELETE FROM products WHERE store = ?", (store,))
            dst.executemany(
                f"INSERT INTO products ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                [tuple(r.get(c, "") for c in cols) for r in rows],
            )
        dst.close()
        merged += 1
        print(f"[merge] {store}: {len(rows)} rows, {age_hours:.1f}h old", flush=True)
    src.close()
    return merged


if __name__ == "__main__":
    merge(sys.argv[1])
