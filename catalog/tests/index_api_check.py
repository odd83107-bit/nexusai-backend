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


ODD_TITLES = [
    "", " ", "256GB", "GB", "תואם", "מחודש", "מחודש מחודש", "תצוגה", "יד", "יד שניה", "ל", "\u200f\u202b\u2066", "😀🔥", "Ｓａｍｓｕｎｇ ２５６ＧＢ",
    "מקרר\u0000מקפיא", "<!--x--><span>מקרר</span>", "<span", "ש\"ח 999", "iPhone 16 256GB 256GB 256GB", "SM-S921B/DS SM-S921B/DS",
    "١٢٣٤٥ مكيف", "a" * 3000, "מקרר " * 400, "x" * 6 + "1" * 6, "AX3000 DDR5 B760M i5-14400F 120MM 10000mAh",
    "טונר תואם HP 85A CE285A", "טונר HP 85A CE285A מקורי", "WAN2418GPL", "WAN2418GPL תצוגה", "nan", "inf", "-1", "1e309",
]


def odd_database_checks(index, work: str, check) -> None:
    """Databases a crawl might really produce: empty brands and titles, title fragments, odd unicode, missing optional
    columns, wrong types, broken JSON. Every one must load, and searches on it must answer without an error."""
    import random
    rng = random.Random(3)
    full = os.path.join(work, "odd.db")
    con = sqlite3.connect(full)
    con.execute(index._SCHEMA)
    rows = []
    for i in range(600):
        title = ODD_TITLES[i % len(ODD_TITLES)] if i % 3 else rng.choice(["מקרר", "Samsung", "מכונת כביסה", "אייפון 16"]) + f" {rng.choice(['', '256GB', 'RT42CG6004S9', 'תצוגה', 'מחודש'])} {i}"
        rows.append((rng.choice(["oddA", "oddB", "oddC", None, ""]), rng.choice(["חנות", None, ""]), str(i) if i % 7 else None,
                     title if i % 11 else None, rng.choice([1.0, 99.9, 4500, 1e9, 0.01]),
                     rng.choice(["https://x.test/p", None, ""]), None, rng.choice(["", None, "Samsung", "סמסונג", "\u200f"]),
                     rng.choice(["", None, "מקררים > ", "a > b > c"]), rng.choice(["electronics", "fashion", "sports", None, "", "toys"]),
                     1, rng.choice([0, None, 1765000000]), rng.choice(["", None, "500 ליטר", "ליטר"]),
                     rng.choice(["", None, "{", "[]", '{"v": [[["42"], 1, 100]], "on": ["Size"]}', '{"v": "x", "attr": [1]}',
                                 '{"skus": "ABC123", "tags": [null, 5, "nike"], "brand": 7}'])))
    con.executemany("INSERT INTO products (store, store_name, sku, title, price, url, image, brand, category, vertical, "
                    "in_stock, updated_at, specs, attrs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.execute("INSERT INTO products (store, sku, title, price, in_stock) VALUES ('oddA', 'text-price', 'מקרר טקסט', 'abc', 1)")
    con.execute("INSERT INTO products (store, sku, title, price, in_stock) VALUES ('oddA', 'blob', X'00FF', 50, 1)")
    con.commit()
    # every row with a real price loads, except the one whose title is binary data (skipped and logged)
    expected = con.execute("SELECT COUNT(*) FROM products WHERE in_stock = 1 AND typeof(price) IN ('integer','real') AND price > 0"
                           " AND typeof(title) != 'blob'").fetchone()[0]
    con.close()
    bare = os.path.join(work, "bare.db")                 # only the columns nothing can do without
    con = sqlite3.connect(bare)
    con.execute("CREATE TABLE products (store TEXT, sku TEXT, title TEXT, price REAL)")
    con.executemany("INSERT INTO products VALUES (?,?,?,?)", [("s1", "1", "מקרר Samsung RT42CG6004S9", 3000.0),
                                                                ("s2", "2", "מקרר סמסונג RT42CG6004S9", 3100.0), ("s3", "3", None, 10.0)])
    con.commit()
    con.close()

    keep = index.DB_PATH
    try:
        for path, label, count in ((full, "rows with empty, broken and odd values", expected), (bare, "a table missing optional columns", 3)):
            index.DB_PATH = path
            loaded = index.load()
            problems = []
            for q in ["מקרר", "samsung", "256GB", "תצוגה", "אייפון 16", "😀", "", "מחודש", "RT42CG6004S9", "מקרר עד 2000"]:
                try:
                    for grouped in (True, False):
                        index.search(q, 12, group_models=grouped)
                    index.search(q, 5, vertical="electronics", group_models=True)
                except Exception as exc:                  # noqa: BLE001
                    problems.append(f"{q!r}: {type(exc).__name__}: {exc}")
            try:
                index.stats()
                index.get("s1", "1")
            except Exception as exc:                      # noqa: BLE001
                problems.append(f"stats/get: {type(exc).__name__}: {exc}")
            check(f"a database with {label} loads ({loaded} of {count} products) and answers searches",
                  index._index is not None and loaded == count and not problems, "; ".join(problems[:3]) or f"{loaded} loaded")

        # one product whose indexing fails, and a grouping step that fails: both are logged and the rest loads
        index.DB_PATH = full
        real_traits, real_settle = index._traits, index._Builder._settle_groups
        def boom(words, brand):
            if "samsung" in words:                       # every Samsung product with a model code fails
                raise ValueError("test: this product cannot be indexed")
            return real_traits(words, brand)
        def settle_boom(self):
            raise RuntimeError("test: grouping fails")
        index._traits = boom
        try:
            loaded = index.load()
            ok = index._index is not None and 0 < loaded < expected and bool(index.search("מקרר", 5))
        finally:
            index._traits = real_traits
        check("a product that cannot be indexed is skipped and logged, the rest loads", ok, f"{loaded} of {expected}")
        index._Builder._settle_groups = settle_boom
        try:
            loaded = index.load()
            ok = index._index is not None and loaded == expected and bool(index.search("מקרר", 5, group_models=True))
        finally:
            index._Builder._settle_groups = real_settle
        check("a failing grouping step falls back to grouping by title, the load completes", ok, f"{loaded} of {expected}")

        # a build that fails as a whole keeps what is loaded
        before = index.load()
        real_build = index._build
        index._build = lambda path: (_ for _ in ()).throw(MemoryError("test: the build fails"))
        try:
            os.utime(full)
            after = index.search("מקרר", 5)
            still = index.load()
        finally:
            index._build = real_build
        check("a build that fails keeps serving the previous catalogue", still == before and bool(after) and index._index is not None)
    finally:
        index.DB_PATH = keep
        index.load()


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
        return {k: v for k, v in result.items() if k not in ("condition", "condition_label", "import_type", "product_missing")} if isinstance(result, dict) else result

    def same_answers() -> bool:
        old.load()
        # Which products match, and in what order, is compared with the frozen old code. The store comparison is not:
        # grouping was changed on purpose (2026-12-10) — it only has to come out the same from a second, fresh load.
        # Queries the dictionary of default meanings reads ("מקרר", "סמסונג") are ordered by it on purpose (2026-12-10)
        # and may show products of the type whose titles lack the word: they too only have to repeat after a load.
        from .. import meaning
        plain = [q for q in QUERIES if any(c.isdigit() for c in q)       # a number or a measure: read as typed, no meaning
                 or meaning.resolve(meaning.synonyms(index._parse(index._norm(q))[0])) is None]
        assert len(plain) >= 4, plain
        again = [index.search(q, 12, group_models=True) for q in QUERIES] + [index.search(q, 20) for q in QUERIES]
        index.load()
        if again[len(QUERIES):] != [index.search(q, 20) for q in QUERIES]:
            return False
        again = again[:len(QUERIES)]
        return all(as_before(index.search(q, 20)) == old.search(q, 20) for q in plain)             and again == [index.search(q, 12, group_models=True) for q in QUERIES]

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
            con = sqlite3.connect(db)                    # closed at once: an open handle stops the file being replaced
            try:
                stored = [k for (k,) in con.execute("SELECT DISTINCT store FROM products")]
            finally:
                con.close()
            merge.STORES_BY_VERTICAL = dict(merge.STORES_BY_VERTICAL, _test=[_Store("teststore"), _Store("mergestore")]
                                            + [_Store(k) for k in stored])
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

        odd_database_checks(index, work, check)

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
