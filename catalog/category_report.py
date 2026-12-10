"""Which stores sell several kinds of things: python -m catalog.category_report [min_products] > report.md

Reads the catalogue (`CATALOG_DB`, read-only) and prints, per store, its vertical(s), product count and the largest
first-level categories of ITS OWN category path with their counts. It is the raw material for `stores/category_map.json`:
a store whose first-level categories belong to different verticals needs a mapping table there.
"""
from __future__ import annotations

import collections
import sqlite3
import sys

from . import index


def report(min_products: int = 200, top: int = 12) -> None:
    con = sqlite3.connect(f"file:{index.DB_PATH}?mode=ro", uri=True)
    stores = con.execute("SELECT store, store_name, COUNT(*) FROM products GROUP BY store HAVING COUNT(*) >= ? ORDER BY 3 DESC",
                         (min_products,)).fetchall()
    print("| store | name | products | verticals | first-level categories (count) | without category |")
    print("|---|---|---|---|---|---|")
    for key, name, total in stores:
        first: collections.Counter = collections.Counter()
        verticals: collections.Counter = collections.Counter()
        empty = 0
        for category, vertical in con.execute("SELECT category, vertical FROM products WHERE store = ?", (key,)):
            verticals[vertical] += 1
            head = (category or "").split(" > ")[0].strip()
            if head:
                first[head] += 1
            else:
                empty += 1
        cats = ", ".join(f"{c} ({n})" for c, n in first.most_common(top)) + (f", … +{len(first) - top}" if len(first) > top else "")
        print(f"| {key} | {name} | {total} | {', '.join(f'{v} {n}' for v, n in verticals.most_common())} | {cats} | {empty} |")
    con.close()


if __name__ == "__main__":
    report(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
