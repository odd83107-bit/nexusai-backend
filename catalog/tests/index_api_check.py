"""Checks everything around the search that other code relies on: python -m catalog.tests.index_api_check [--db path]

get / stats / count / save / load, the automatic reload when the database file changes, refresh.py's download-and-swap,
merge.py, a database swapped behind the index's back, and searches running while a reload is in progress.
Works on temporary copies; the real catalog.db is only read. Prints one line per check; exit code 0 = all passed.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time

# queries whose answer the later, deliberate rule changes (accessories, special kinds, price words) did not touch
QUERIES = ["מקרר 500 ליטר", "מכונת כביסה 8 קג בוש", "bosch", "מכונת כביסא", "WAN2418GPL", "טלוויזיה 65 אינץ", "מדיח כלים"]


def main(argv: list[str]) -> int:
    from .. import index, merge, refresh
    from ..models import Product
    from . import legacy_index as old

    source = os.path.abspath(argv[argv.index("--db") + 1]) if "--db" in argv else index.DB_PATH
    work = tempfile.mkdtemp(prefix="index-api-check-")
    db = os.path.join(work, "catalog.db")
    shutil.copy(source, db)
    index.DB_PATH = old.DB_PATH = db
    failed: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)
        if not ok:
            failed.append(name)

    def as_before(result):
        """A result without the fields added after the freeze (`condition`), to compare with the frozen old code."""
        if isinstance(result, list):
            return [as_before(r) for r in result]
        return {k: v for k, v in result.items() if k != "condition"} if isinstance(result, dict) else result

    def same_answers() -> bool:
        old.load()
        return all(as_before(index.search(q, 12, group_models=True)) == old.search(q, 12, group_models=True)
                   and as_before(index.search(q, 20)) == old.search(q, 20) for q in QUERIES)

    try:
        check("load() returns the number of products", index.load() == old.load() == index.size() == len(index._rows))
        check("stats() is unchanged", index.stats() == old.stats(), f"{index.stats()} / {old.stats()}")
        keys = [(h["store"], h["sku"]) for q in QUERIES for h in old.search(q, 5)]
        check("get() is unchanged", all(as_before(index.get(s, k)) == old.get(s, k) for s, k in keys)
              and index.get("no-such-store", "1") is None and index.get(keys[0][0], "no-such-sku") is None)
        check("count() per store", all(index.count(s) == old.count(s) for s, _ in keys) and index.count("no-such-store") == 0)

        time.sleep(0.05)
        new = [Product("teststore", "חנות בדיקה", f"t{i}", f"מקרר בדיקהייחודית דגם ZZTEST{i}00X 500 ליטר", 1000.0 + i,
                       f"https://example.test/p/{i}", None, "", "", "electronics") for i in range(3)]
        check("save() stores a store's products", index.save(new, "teststore") == 3 and index.count("teststore") == 3)
        found = index.search("בדיקהייחודית", 10)
        check("a search notices the changed file and reloads by itself", len(found) == 3 and found[0]["sku"] == "t0")
        check("answers equal the old index after the reload", same_answers())

        part = os.path.join(work, "part.db")
        con = sqlite3.connect(part)
        con.execute(index._SCHEMA)
        con.execute("INSERT INTO products VALUES ('mergestore','חנות מיזוג','m1','מקרר מיזוגייחודי 300 ליטר',900,"
                    "'https://example.test/m1',NULL,'','','electronics',1,?,'','')", (int(time.time()),))
        con.commit()
        con.close()
        time.sleep(0.05)
        if hasattr(merge, "STORES_BY_VERTICAL"):          # merge keeps only active stores: make the test's two stores active
            class _Store:
                def __init__(self, key): self.KEY = key
            merge.STORES_BY_VERTICAL = dict(merge.STORES_BY_VERTICAL, _test=[_Store("teststore"), _Store("mergestore")]
                                            + [_Store(k) for (k,) in sqlite3.connect(db).execute("SELECT DISTINCT store FROM products")])
        check("merge.py merges a partial database", merge.merge(part) == 1 and len(index.search("מיזוגייחודי", 5, group_models=True)) == 1)

        # refresh.py: download (faked), index the new file, swap it in.
        fresh = os.path.join(work, "download.db")
        shutil.copy(db, fresh)
        con = sqlite3.connect(fresh)
        con.execute("DELETE FROM products WHERE store IN ('teststore', 'mergestore')")
        con.commit()
        con.close()
        with open(fresh, "rb") as fh:
            payload = fh.read()
        if str(getattr(refresh, "DATA_URL", "")).endswith(".gz"):          # the published file is gzip-compressed
            import gzip
            payload = gzip.compress(payload, 1)

        class Reply:
            status_code, content, headers = 200, payload, {"etag": "x"}
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def aiter_bytes(self, size=1 << 20):
                for at in range(0, len(payload), size):
                    yield payload[at:at + size]

        class Client:
            def __init__(self, *a, **k): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def get(self, *a, **k): return Reply()
            def stream(self, *a, **k): return Reply()

        real_client, refresh.httpx.AsyncClient = refresh.httpx.AsyncClient, Client
        try:
            status = asyncio.run(refresh.refresh_once())
        finally:
            refresh.httpx.AsyncClient = real_client
        check("refresh.py downloads, indexes and swaps the file in", status.startswith("updated:")
              and not index.search("בדיקהייחודית", 5) and index.size() == old.load(), status)
        check("answers equal the old index after the refresh", same_answers())

        # A different file put in place with the same modification time: rows no longer match what is loaded.
        stamp = os.stat(db)
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE p2 AS SELECT * FROM products ORDER BY price DESC")
        con.execute("DELETE FROM products")
        con.execute("INSERT INTO products SELECT * FROM p2")
        con.execute("DROP TABLE p2")
        con.commit()
        con.close()
        os.utime(db, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        check("a database replaced behind the index is detected, never mixed up", same_answers())

        errors: list[str] = []
        expected = {q: index.search(q, 12, group_models=True) for q in QUERIES}
        stop = threading.Event()

        def searcher() -> None:
            while not stop.is_set():
                for q in QUERIES:
                    try:
                        if index.search(q, 12, group_models=True) != expected[q]:
                            errors.append("different answer for " + q)
                    except Exception as exc:              # noqa: BLE001
                        errors.append(f"{type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=searcher) for _ in range(6)]
        for t in threads:
            t.start()
        for _ in range(3):
            index.load()
            os.utime(db)                                  # looks changed: the next search reloads too
        stop.set()
        for t in threads:
            t.join()
        check("searches from 6 threads during reloads all answer correctly", not errors, "; ".join(errors[:3]))

        os.remove(db)
        check("with no database file: load() is 0 and searches are empty",
              index.load() == 0 and index.search("מקרר", 5) == [] and index.stats()["products"] == 0 and index.get("a", "b") is None)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
