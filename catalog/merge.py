"""Merge a partial catalogue into the local one: python -m catalog.merge <url-or-path>

The server in Israel crawls the stores that refuse foreign servers and serves the result as a small
database file. The scheduled crawl pulls it in with this command before publishing.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import time

import httpx

from . import index
from .stores import STORES_BY_VERTICAL

MAX_AGE_HOURS = 36
MIN_SHARE_OF_PREVIOUS = 0.6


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
    dst = sqlite3.connect(index.DB_PATH)       # a store taken off the list leaves the catalogue with the next merge
    with dst:
        for (store,) in dst.execute("SELECT DISTINCT store FROM products").fetchall():
            if store not in active:
                dst.execute("DELETE FROM products WHERE store = ?", (store,))
                print(f"[merge] {store}: REMOVED (no longer an active store)", flush=True)
    dst.close()
    for (store,) in src.execute("SELECT DISTINCT store FROM products").fetchall():
        if store not in active:
            continue
        rows = [dict(r) for r in src.execute("SELECT * FROM products WHERE store = ?", (store,))]
        age_hours = (time.time() - max(r["updated_at"] for r in rows)) / 3600
        previous = index.count(store)
        if age_hours > MAX_AGE_HOURS or len(rows) < previous * MIN_SHARE_OF_PREVIOUS:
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
