"""What the fashion / sports identity rules group across stores in a database, and what they leave apart.

    python -m catalog.tests.fashion_groups <sample.db> [examples per section, default 10]

Prints: how many products each rule identifies; how many identities are shared by 2+ stores, with examples;
and examples of near-misses that are deliberately NOT grouped (another colour of the same model, same title
without a manufacturer code, a store's own label, and what the electronics rule would have glued together).
"""
from __future__ import annotations

import collections
import random
import re
import sqlite3
import sys


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv:
        print(__doc__)
        return 2
    from .. import apparel, index
    from ..models import APPAREL_VERTICALS, clean_text
    show = int(argv[1]) if len(argv) > 1 else 10
    con = sqlite3.connect(argv[0])
    marks = ",".join("?" * len(APPAREL_VERTICALS))
    rows = con.execute("SELECT store, store_name, title, price, brand, category, attrs FROM products WHERE in_stock = 1 AND price > 0"
                       f" AND vertical IN ({marks}) ORDER BY rowid", APPAREL_VERTICALS).fetchall()
    store_brand: dict = {}
    groups = collections.defaultdict(list)
    by_title = collections.defaultdict(list)
    by_old_rule = collections.defaultdict(list)
    rules: collections.Counter = collections.Counter()
    unbranded = []
    for store, name, title, price, brand, category, attrs in rows:
        if store not in store_brand:
            store_brand[store] = apparel.store_brand(name or "")
        title = clean_text(title)
        f = apparel.describe(title, brand or "", category or "", attrs or "", store_brand[store])
        rules[f.rule or ("brand known, no reliable identity" if f.brand else "no brand (own label)")] += 1
        item = (store, price, title, f)
        if f.identity:
            groups[f.identity].append(item)
        elif not f.brand:
            unbranded.append((item, apparel.code_candidates(attrs or "")))
        by_title[re.sub(r"[^a-z0-9א-ת]", "", title.lower())].append(item)
        old = index.model_key(title)
        if old:
            by_old_rule[old].append(item)
    adopted = 0
    for item, candidates in unbranded:              # a store that names no brand: joined through a branded partner's code
        known = [c for c in candidates if c in groups and any(i[3].brand for i in groups[c])]
        if len(known) == 1:
            item[3].identity, item[3].rule = known[0], groups[known[0]][0][3].rule
            groups[known[0]].append(item)
            adopted += 1
    print(f"products without a brand that joined a branded product of another store through its style code: {adopted}")
    stores_of = lambda items: {i[0] for i in items}                                   # noqa: E731
    cross = {k: v for k, v in groups.items() if len(stores_of(v)) >= 2}
    print(f"{len(rows)} fashion / sports products in {len(store_brand)} stores")
    print("identified by:", dict(rules))
    print(f"identities: {len(groups)}; shared by 2+ stores: {len(cross)} "
          f"({dict(collections.Counter(v[0][3].rule for v in cross.values()))}); by 3+ stores: "
          f"{sum(1 for v in cross.values() if len(stores_of(v)) >= 3)}; products inside shared identities: "
          f"{sum(len(v) for v in cross.values())}")
    print("store combinations:", collections.Counter(tuple(sorted(stores_of(v))) for v in cross.values()).most_common(12))
    savings = sorted(((max(i[1] for i in v) - min(i[1] for i in v)) / max(i[1] for i in v) for v in cross.values()))
    if savings:
        print(f"price gap inside a shared identity: median {savings[len(savings) // 2]:.0%}, a quarter of them above {savings[len(savings) * 3 // 4]:.0%}")
    rng = random.Random(3)

    def dump(title: str, sets: list, note=lambda items: "") -> None:
        print(f"\n== {title}: {len(sets)}")
        for items in rng.sample(sets, min(show, len(sets))):
            print("  " + note(items))
            seen = set()
            for store, price, text, f in sorted(items, key=lambda i: i[1]):
                if store not in seen:
                    seen.add(store)
                    print(f"      {price:>8.2f}  {store:<14} {text[:90]}")

    for rule in ("code", "sku", "name"):
        dump(f"GROUPED across stores by {rule}", [v for v in cross.values() if v[0][3].rule == rule], lambda items: items[0][3].identity)

    # same model code, another colour, in two stores
    by_base = collections.defaultdict(dict)
    for key, items in groups.items():
        if items[0][3].rule in ("code", "sku") and "-" in key:
            by_base[key.rsplit("-", 1)[0]][key] = items
    other_colour = []
    for base, codes in by_base.items():
        keys = list(codes)
        for a in keys:
            for b in keys:
                if a < b and stores_of(codes[a]) != stores_of(codes[b]) and len(stores_of(codes[a]) | stores_of(codes[b])) >= 2:
                    other_colour.append([codes[a][0], codes[b][0]])
                    break
    dump("NOT grouped: same model, another colour code", other_colour, lambda items: f"{items[0][3].identity}  vs  {items[1][3].identity}")
    same_title = [v for v in by_title.values() if len(stores_of(v)) >= 2 and len({i[3].identity or id(i) for i in v}) > 1]
    dump("NOT grouped: same title in two stores, brand known, no manufacturer code to prove it",
         [v for v in same_title if v[0][3].brand], lambda items: f"brand {items[0][3].brand}")
    dump("NOT grouped: same title in two stores, no brand (own label)", [v for v in same_title if not v[0][3].brand])
    old_wrong = [v for v in by_old_rule.values() if len(stores_of(v)) >= 2 and len({i[3].identity or id(i) for i in v}) > 1]
    dump("NOT grouped, though the electronics rule (any letters+digits token in the title) would have glued them", old_wrong,
         lambda items: "token " + str(index.model_key(items[0][2])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
