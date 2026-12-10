"""Which label each category may carry, decided from the fingerprints themselves.

    python -m image_search.labels <data dir>       # reads manifest.json there; writes labels.json, accuracy.json, updates the manifest
    python -m image_search.labels <data dir> --catalogue catalogue.db     # also measures "same brand" (the brand is not in the vectors file)
    python -m image_search.labels <data dir> --report out.json            # only measures and writes the numbers to out.json

Besides "the same item", two softer numbers are kept per category, for the shopper whose exact item is not in the
catalogue: of the first five products shown, how many are of the photographed product's type, and how many of its brand.

For every engine a sample of products that have a style / model code is searched with the product's own main image,
its own store's listings of that code hidden. The first result is right when it carries the same code (the same item
in another store). Products whose code exists in one store only are in the sample too, and for them every first
result is wrong: that is the shopper whose item we do not have.

Per category (kind) two score thresholds are looked for: from which score the first result is right 95% of the time
("מצאנו את המוצר") and 75% of the time ("התאמה גבוהה"). A threshold is chosen on half of the codes and must hold on
the other half, with at least 30 accepted answers in each. A category without such a threshold only says "דומה".
"""
from __future__ import annotations

import json
import os
import sys
import zlib
from typing import Dict, List, Optional

import numpy as np

from . import basis as basis_mod
from . import config, store
from .engine import Engine, collapse, recognised_kind

SAMPLE = 20000
MIN_ACCEPTED = 30
GRID = [x / 200 for x in range(140, 200)]                 # 0.70 .. 0.995
TARGETS = {"found": (0.95, 0.90), "high": (0.75, 0.65)}   # share right, and the lowest the 95% interval may reach


def wilson(k: int, n: int) -> List[float]:
    if not n:
        return [0.0, 0.0]
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def observe(engine: Engine, sample: int = SAMPLE, brands: Optional[Dict[tuple, str]] = None) -> List[dict]:
    f = engine.f
    first_row = np.full(f.products, -1, np.int64)
    first_row[f.r_prod[::-1]] = np.arange(f.rows - 1, -1, -1)
    coded = np.flatnonzero(f.p_group >= 0)
    stores_of: Dict[int, set] = {}
    for p in coded:
        stores_of.setdefault(int(f.p_group[p]), set()).add(int(f.p_store[p]))
    if len(coded) > sample:
        coded = np.sort(np.random.default_rng(7).choice(coded, sample, replace=False))
    out = []
    for p in coded:
        p = int(p)
        group = int(f.p_group[p])
        skip = (f.p_group == group) & (f.p_store == f.p_store[p])
        skip[p] = True
        hits = engine.search_reduced(basis_mod.normalise(f.r_vec[first_row[p]].astype(np.float32)), top=40, skip=skip)
        seen = recognised_kind(engine, hits)
        shown = [h for h in hits if engine.kind(h[0]) == seen] if seen else hits
        five = [h[0] for h in hits[:5]]
        kind = engine.kind(p)
        brand = (brands or {}).get(f.key(p), "")
        type5 = sum(1 for q in five if engine.kind(q) == kind) / len(five) if five and kind else None
        brand5 = sum(1 for q in five if brands.get(f.key(q), "") == brand) / len(five) if five and brand else None
        cards = [int(f.p_group[m[0]]) for m, _ in collapse(engine, shown)[: config.MAX_RESULTS]]
        out.append({"kind": engine.kind(p), "score": hits[0][1] if hits else 0.0, "elsewhere": len(stores_of[group]) > 1,
                    "first": bool(hits) and int(f.p_group[hits[0][0]]) == group, "top3": group in cards[:3], "cards": group in cards,
                    "kind_seen": seen, "type5": type5, "brand5": brand5, "half": zlib.crc32(f.groups[group].encode("utf-8")) % 2})
    return out


def threshold(rows: List[dict], target: float, floor: float) -> Optional[dict]:
    halves = [[r for r in rows if r["half"] == h] for h in (0, 1)]
    findable = sum(1 for r in rows if r["elsewhere"])
    for t in GRID:
        ok = True
        for part in halves:
            accepted = [r for r in part if r["score"] >= t]
            right = sum(1 for r in accepted if r["first"])
            if len(accepted) < MIN_ACCEPTED:
                return None                                # stricter thresholds accept fewer still
            if right / len(accepted) < target or wilson(right, len(accepted))[0] < floor:
                ok = False
        if ok:
            accepted = [r for r in rows if r["score"] >= t]
            right = sum(1 for r in accepted if r["first"])
            return {"score": t, "accepted": len(accepted), "right": right, "right_share": round(right / len(accepted), 4),
                    "right_ci": wilson(right, len(accepted)), "share_of_findable": round(right / findable, 4) if findable else None}
    return None


def study(engine: Engine, brands: Optional[Dict[tuple, str]] = None) -> dict:
    rows = observe(engine, brands=brands)
    kinds: Dict[str, dict] = {}
    for kind in sorted({r["kind"] for r in rows} | {"*"}):
        mine = rows if kind == "*" else [r for r in rows if r["kind"] == kind]
        findable = [r for r in mine if r["elsewhere"]]
        n = len(findable)
        entry = {"sampled": len(mine), "in_two_stores": n}
        if n:
            for key in ("first", "top3", "cards"):
                k = sum(1 for r in findable if r[key])
                entry[key] = round(k / n, 4)
                entry[key + "_ci"] = wilson(k, n)
            entry["kind_recognised"] = round(sum(1 for r in findable if r["kind_seen"] == r["kind"]) / n, 4)
        for key in ("type5", "brand5"):                    # over every sampled product, also those sold in one store only
            known = [r[key] for r in mine if r[key] is not None]
            if known:
                entry[key] = round(sum(known) / len(known), 4)
                entry[key + "_n"] = len(known)
        similar_only = kind in config.SIMILAR_ONLY.get(engine.name, ()) or kind in ("", "*")
        for name, (target, floor) in TARGETS.items():
            entry[name] = None if similar_only else threshold(mine, target, floor)
        kinds[kind] = entry
    return kinds


def main(argv: List[str]) -> int:
    data = argv[0]
    report = argv[argv.index("--report") + 1] if "--report" in argv else None
    brands = None
    if "--catalogue" in argv:
        import sqlite3
        con = sqlite3.connect(argv[argv.index("--catalogue") + 1])
        brands = {(s, k): (b or "").strip().lower() for s, k, b in con.execute("SELECT store, sku, brand FROM products")}
        con.close()
    with open(os.path.join(data, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    accuracy, labels = {}, {}
    for name, entry in sorted(manifest["files"].items()):
        engine = Engine(entry["engine"], store.load(os.path.join(data, name)))
        kinds = study(engine, brands)
        accuracy[entry["engine"]] = {"products": engine.f.products, "images": engine.f.rows, "kinds": kinds}
        labels[entry["engine"]] = {k: {n: v[n]["score"] for n in TARGETS if v.get(n)} for k, v in kinds.items() if v.get("found") or v.get("high")}
        top = sorted(((k, v) for k, v in kinds.items() if v["in_two_stores"] >= 30), key=lambda kv: -kv[1]["in_two_stores"])[:40]
        for k, v in top:
            print(entry["engine"], k or "(no type)", v["in_two_stores"], v.get("first"), v.get("top3"),
                  "found>=%s" % v["found"]["score"] if v.get("found") else "", "high>=%s" % v["high"]["score"] if v.get("high") else "", flush=True)
    if report:
        with open(report, "w", encoding="utf-8") as fh:
            json.dump(accuracy, fh, ensure_ascii=False, indent=1)
        return 0
    for name, content in (("labels.json", labels), ("accuracy.json", accuracy)):
        with open(os.path.join(data, name), "w", encoding="utf-8") as fh:
            json.dump(content, fh, ensure_ascii=False, indent=1)
    manifest["labels"] = {"file": "labels.json", "sha256": store.sha256(os.path.join(data, "labels.json"))}
    with open(os.path.join(data, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
