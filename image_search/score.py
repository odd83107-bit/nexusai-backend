"""Score an evaluation set against the published index. Runs on a GitHub runner (it runs the model), never on the owner's PC.

    python -m image_search.score <evalset.jsonl> <data dir> <catalogue.db> <out.json>
    python -m image_search.score --validate <evalset.jsonl> [catalogue.db]      # no model, no downloads: checks the file only

The format of an evaluation set is in README.md ("ערכת הערכה"). In short, one JSON object per line:
a photo (image_url or file), the vertical, and what a right answer is: same_item (catalogue keys), type, brand, style.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import urllib.request
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from . import config

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
FIELDS = {"id", "image_url", "file", "vertical", "source", "same_item", "hide", "type", "brand", "style", "note"}
SOURCES = ("shop", "shopper")


def read(path: str) -> List[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if line and not line.startswith("#"):
                try:
                    rows.append(json.loads(line))
                except ValueError as exc:
                    raise SystemExit(f"{path}:{n}: not JSON ({exc})")
    return rows


def problems(rows: List[dict], db: Optional[str] = None) -> List[str]:
    out, seen = [], set()
    known = None
    if db:
        con = sqlite3.connect(db)
        known = {(s, k) for s, k in con.execute("SELECT store, sku FROM products")}
        con.close()
    for n, r in enumerate(rows, 1):
        tag = f"line {n} ({r.get('id', '?')})"
        if not r.get("id") or r["id"] in seen:
            out.append(f"{tag}: id missing or repeated")
        seen.add(r.get("id"))
        if bool(r.get("image_url")) == bool(r.get("file")):
            out.append(f"{tag}: exactly one of image_url / file")
        if not r.get("vertical"):
            out.append(f"{tag}: vertical missing")
        if r.get("source") not in SOURCES:
            out.append(f"{tag}: source must be one of {SOURCES}")
        if set(r) - FIELDS:
            out.append(f"{tag}: unknown fields {sorted(set(r) - FIELDS)}")
        if not (r.get("same_item") or r.get("type") or r.get("brand") or r.get("style")):
            out.append(f"{tag}: nothing to score (same_item, type, brand or style)")
        for name in ("same_item", "hide"):
            for key in r.get(name) or []:
                if not (isinstance(key, list) and len(key) == 2):
                    out.append(f"{tag}: {name} entries are [store, sku]")
                elif known is not None and tuple(key) not in known:
                    out.append(f"{tag}: {name} {key} is not in the catalogue")
        for group in r.get("style") or []:
            if not (isinstance(group, list) and group and all(isinstance(w, str) and w for w in group)):
                out.append(f"{tag}: style is a list of word groups, each a non-empty list of strings")
    return out


def _wilson(k: int, n: int) -> List[float]:
    from .labels import wilson
    return wilson(k, n)


def _photo(row: dict, base: str, last: Dict[str, float]) -> bytes:
    if row.get("file"):
        with open(os.path.join(base, row["file"]), "rb") as fh:
            return fh.read()
    host = urlsplit(row["image_url"]).netloc
    wait = last.get(host, 0) + 1.0 - time.time()           # one request a second per host
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(row["image_url"], headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read(8 * 1024 * 1024)
    finally:
        last[host] = time.time()


def _text(row: Optional[tuple]) -> str:
    return " ".join(str(x or "") for x in (row or ())).lower()


def score(argv: List[str]) -> int:
    from .encoder import open_image
    from .engine import recognised_kind
    from .service import Service
    path, data, db, out_path = argv[:4]
    rows = read(path)
    bad = problems(rows)
    if bad:
        print("\n".join(bad))
        return 2
    print("\n".join(problems(rows, db)))                   # products that left the catalogue since the set was built
    con = sqlite3.connect(db)
    known = {(s, k) for s, k in con.execute("SELECT store, sku FROM products")}
    for r in rows:
        if r.get("same_item"):
            r["same_item"] = [k for k in r["same_item"] if tuple(k) in known]
            r["item_left"] = not r["same_item"]
    service = Service(source=data, cache=data, threads=2, lookup=lambda s, k: None)
    service.load()
    indexed = {name: {e.f.key(p) for p in range(e.f.products)} for name, e in service.engines.items()}
    last: Dict[str, float] = {}
    results, skipped = [], []
    for r in rows:
        wanted = config.engine_of(r["vertical"])
        if wanted not in service.engines:
            skipped.append({"id": r["id"], "why": f"no index for vertical {r['vertical']}"})
            continue
        try:
            image = open_image(_photo(r, os.path.dirname(os.path.abspath(path)), last))
        except Exception as exc:                           # noqa: BLE001
            skipped.append({"id": r["id"], "why": f"photo: {type(exc).__name__}"})
            continue
        hide = {tuple(k) for k in r.get("hide") or []}
        best_name, best_score, mine = "", -9.0, []
        for name, engine in sorted(service.engines.items()):
            vector = service._encode(engine.f.meta["model"], image, None)
            hits = [h for h in engine.search(vector, top=60) if engine.f.key(h[0]) not in hide]
            if hits and hits[0][1] > best_score:
                best_name, best_score = name, hits[0][1]
            if name == wanted:
                mine = hits
        engine = service.engines[wanted]
        kind = recognised_kind(engine, mine)
        shown = [h for h in mine if engine.kind(h[0]) == kind] if kind else mine
        five = shown[:5]
        keys = [engine.f.key(p) for p, _ in five]
        same = {tuple(k) for k in r.get("same_item") or []}
        info = {k: con.execute("SELECT title, brand, category, attrs FROM products WHERE store=? AND sku=?", k).fetchone() for k in keys}
        entry = {"id": r["id"], "vertical": r["vertical"], "source": r["source"], "score": round(best_score if best_name == wanted else (mine[0][1] if mine else 0.0), 4),
                 "vertical_detected": best_name == wanted, "kind_detected": kind, "first_five": [list(k) for k in keys]}
        if r.get("item_left"):
            entry["item_left_catalogue"] = True
        elif same and not (same & indexed[wanted]):
            entry["item_not_indexed"] = True               # in the catalogue, but its image has no fingerprint
        elif same:
            entry["item_first"] = bool(keys) and keys[0] in same
            entry["item_in_five"] = any(k in same for k in keys)
        if r.get("type") and keys:
            entry["type_first"] = engine.kind(five[0][0]) == r["type"]
            entry["type_in_five"] = sum(1 for p, _ in five if engine.kind(p) == r["type"]) / len(five)
        if r.get("brand") and keys:
            want = r["brand"].strip().lower()
            entry["brand_in_five"] = sum(1 for k in keys if want in _text(info[k])) / len(keys)
        if r.get("style") and keys:
            fits = [all(any(w.lower() in _text(info[k]) for w in group) for group in r["style"]) for k in keys]
            entry["style_first"] = fits[0]
            entry["style_in_five"] = sum(fits) / len(fits)
        results.append(entry)
    summary: Dict[str, dict] = {}
    for vertical in sorted({e["vertical"] for e in results}):
        for source in SOURCES + ("all",):
            part = [e for e in results if e["vertical"] == vertical and source in (e["source"], "all")]
            if not part:
                continue
            s = {"photos": len(part), "item_not_indexed": sum(1 for e in part if e.get("item_not_indexed")),
                 "item_left_catalogue": sum(1 for e in part if e.get("item_left_catalogue"))}
            for key in ("vertical_detected", "item_first", "item_in_five", "type_first", "style_first"):
                have = [e[key] for e in part if key in e]
                if have:
                    k = sum(1 for x in have if x)
                    s[key] = {"n": len(have), "right": k, "share": round(k / len(have), 4), "ci95": _wilson(k, len(have))}
            for key in ("type_in_five", "brand_in_five", "style_in_five"):
                have = [e[key] for e in part if key in e]
                if have:
                    s[key] = {"n": len(have), "mean_share": round(sum(have) / len(have), 4)}
            summary[f"{vertical}/{source}"] = s
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"evalset": os.path.basename(path), "engines": service.health().get("engines"), "summary": summary,
                   "skipped": skipped, "rows": results}, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"summary": summary, "skipped": len(skipped)}, ensure_ascii=False, indent=1))
    return 0


def main(argv: List[str]) -> int:
    if argv and argv[0] == "--validate":
        rows = read(argv[1])
        bad = problems(rows, argv[2] if len(argv) > 2 else None)
        print("\n".join(bad) if bad else f"{len(rows)} lines, no problems")
        return 2 if bad else 0
    return score(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
