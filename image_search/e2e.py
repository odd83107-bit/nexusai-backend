"""End-to-end measurements of the built service, on a GitHub runner.

    python -m image_search.e2e accuracy <data dir> <out.json>
        From the stored fingerprints alone: a product's own main image as the query, its own store's listings of the
        same style code hidden, the other store's listing is the right answer. First / within the four cards, per
        kind, and what share of first results is right from each score up (the basis of the "התאמה גבוהה" label).
    python -m image_search.e2e memory <data dir> <photo files...>
        A process with the model and the vectors only: memory after loading and after searches.
    python -m image_search.e2e photos <catalogue.db> <pilot results.json> <out dir>
        Fetch the pilot's sixty shopper-like photos (store photos on a foot, on a model, a sole) once, politely.
    python -m image_search.e2e http <base url> <photos dir> <data dir> <out.json>
        Post each photo to the running service; latency as the client sees it and whether the right product is on
        one of the cards.
    uvicorn --factory image_search.e2e:make_app      # the router alone, as server.py mounts it
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from typing import Dict, List

import numpy as np

from . import basis as basis_mod
from . import config, store
from .engine import Engine, collapse, recognised_kind


def make_app():
    from fastapi import FastAPI

    from .router import router
    app = FastAPI()
    app.include_router(router)
    return app


def _engines(data: str) -> Dict[str, Engine]:
    with open(os.path.join(data, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    return {e["engine"]: Engine(e["engine"], store.load(os.path.join(data, name))) for name, e in manifest["files"].items()}


def _wilson(k: int, n: int) -> List[float]:
    if not n:
        return [0.0, 0.0]
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def accuracy(argv: List[str]) -> int:
    data, out_path = argv[0], argv[1]
    out: dict = {}
    for name, engine in sorted(_engines(data).items()):
        f = engine.f
        first_row = np.full(f.products, -1, np.int64)
        for row in range(f.rows - 1, -1, -1):
            first_row[f.r_prod[row]] = row
        stores_of: Dict[int, set] = {}
        for p in np.flatnonzero(f.p_group >= 0):
            stores_of.setdefault(int(f.p_group[p]), set()).add(int(f.p_store[p]))
        shared = [int(p) for p in np.flatnonzero(f.p_group >= 0) if len(stores_of[int(f.p_group[p])]) > 1]
        single = [int(p) for p in np.flatnonzero(f.p_group >= 0) if len(stores_of[int(f.p_group[p])]) == 1]
        rng = np.random.default_rng(7)
        if len(shared) > 4000:
            shared = sorted(rng.choice(shared, 4000, replace=False).tolist())
        if len(single) > 3000:
            single = sorted(rng.choice(single, 3000, replace=False).tolist())
        per_kind: Dict[str, dict] = {}
        tops = []                                           # (kind, score of the first result, right?, product exists elsewhere?)
        for positive, queries in ((True, shared), (False, single)):
            for p in queries:
                group = f.p_group[p]
                skip = (f.p_group == group) & (f.p_store == f.p_store[p])
                skip[p] = True
                reduced = basis_mod.normalise(f.r_vec[first_row[p]].astype(np.float32))
                hits = engine.search_reduced(reduced, top=40, skip=skip)
                kind = engine.kind(p)
                right_first = bool(hits) and f.p_group[hits[0][0]] == group
                tops.append((kind, hits[0][1] if hits else 0.0, right_first, positive))
                if not positive:
                    continue
                seen = recognised_kind(engine, hits)
                shown = [h for h in hits if engine.kind(h[0]) == seen] if seen else hits
                cards = collapse(engine, shown)[: config.MAX_RESULTS]
                k = per_kind.setdefault(kind, {"n": 0, "first": 0, "in_cards": 0, "kind_recognised": 0})
                k["n"] += 1
                k["first"] += right_first
                k["in_cards"] += any(f.p_group[m[0]] == group for m, _ in cards)
                k["kind_recognised"] += seen == kind
        for k in per_kind.values():
            k["first_share"], k["first_ci"] = round(k["first"] / k["n"], 4), _wilson(k["first"], k["n"])
            k["in_cards_share"] = round(k["in_cards"] / k["n"], 4)
        labels: Dict[str, list] = {}
        for kind in sorted({t[0] for t in tops}):
            mine = [t for t in tops if t[0] == kind]
            positives = sum(1 for t in mine if t[3])
            rows = []
            for threshold in [x / 100 for x in range(70, 100)]:
                accepted = [t for t in mine if t[1] >= threshold]
                right = sum(1 for t in accepted if t[2])
                if len(accepted) >= 15:
                    rows.append({"score_from": threshold, "accepted": len(accepted), "right": right, "right_share": round(right / len(accepted), 4),
                                 "right_ci": _wilson(right, len(accepted)), "share_of_findable": round(right / positives, 4) if positives else None})
            labels[kind] = rows
        out[name] = {"products": f.products, "images": f.rows, "queries_in_two_stores": len(shared), "queries_in_one_store": len(single),
                     "per_kind": per_kind, "first_result_right_from_score": labels}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({n: {k: v for k, v in e.items() if k != "first_result_right_from_score"} for n, e in out.items()}, ensure_ascii=False, indent=1))
    for n, e in out.items():
        for kind, rows in e["first_result_right_from_score"].items():
            print(n, kind, [(r["score_from"], r["accepted"], r["right_share"], r["share_of_findable"]) for r in rows][::3])
    return 0


def memory(argv: List[str]) -> int:
    from .service import Service, _rss_mb
    before = _rss_mb()
    t = time.perf_counter()
    service = Service(argv[0], threads=2, lookup=lambda s, k: None)
    service.load()
    loaded, seconds = _rss_mb(), time.perf_counter() - t
    if service.status != "ready":
        raise SystemExit(f"not ready: {service.error}")
    took = []
    for path in argv[1:]:
        with open(path, "rb") as fh:
            raw = fh.read()
        t = time.perf_counter()
        service.search(raw)
        took.append(1000 * (time.perf_counter() - t))
    print(json.dumps({"rss_before_mb": before, "rss_loaded_mb": loaded, "load_seconds": round(seconds, 1), "rss_after_searches_mb": _rss_mb(),
                      "searches": len(took), "ms_median_without_cards": round(float(np.median(took[3:] or took or [0])), 1),
                      "engines": service.health()["engines"]}, indent=1))
    return 0


def photos(argv: List[str]) -> int:
    import httpx

    from .common import HEADERS
    from .download import tidy_url
    db, results, out = argv[0], argv[1], argv[2]
    os.makedirs(out, exist_ok=True)
    with open(results, encoding="utf-8") as fh:
        items = next(iter(json.load(fh)["shopper"].values()))["sixty"]["items"]
    con = sqlite3.connect(db)
    by_url = {str(url).split("?")[0].rstrip("/"): (s, k) for s, k, url in con.execute("SELECT store, sku, url FROM products WHERE vertical IN ('fashion', 'sports')")}
    con.close()
    listed = []
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        for item in items:
            key = by_url.get(item["product"].split("?")[0].rstrip("/"))
            if not key:
                continue
            r = client.get(tidy_url(item["image"]))
            time.sleep(0.4)
            if r.status_code == 200:
                name = f"{len(listed):02d}.img"
                with open(os.path.join(out, name), "wb") as fh:
                    fh.write(r.content)
                listed.append({"file": name, "store": key[0], "sku": key[1], "kind": item["kind"], "bytes": len(r.content)})
    with open(os.path.join(out, "photos.json"), "w", encoding="utf-8") as fh:
        json.dump(listed, fh, ensure_ascii=False, indent=1)
    print(f"{len(listed)} of {len(items)} photos fetched and matched to a catalogue product")
    return 0


def http(argv: List[str]) -> int:
    import httpx
    base, folder, data, out_path = argv[0].rstrip("/"), argv[1], argv[2], argv[3]
    with open(os.path.join(folder, "photos.json"), encoding="utf-8") as fh:
        listed = json.load(fh)
    engine = _engines(data)["fashion"]
    f = engine.f
    index = {f.key(p): p for p in range(f.products)}
    client = httpx.Client(timeout=120)
    for _ in range(120):                                    # the service loads the model and the catalogue in the background
        health = client.get(f"{base}/image/health").json()
        if health.get("status") == "ready":
            break
        time.sleep(5)
    else:
        raise SystemExit(f"service not ready: {health}")
    rows, took, server_ms = [], [], []
    for n, photo in enumerate(listed):
        with open(os.path.join(folder, photo["file"]), "rb") as fh:
            raw = fh.read()
        t = time.perf_counter()
        r = client.post(f"{base}/image/search", files={"image": ("photo.jpg", raw, "image/jpeg")}, data={"vertical": "fashion"})
        elapsed = 1000 * (time.perf_counter() - t)
        answer = r.json()
        if n >= 3:                                          # the first calls warm up
            took.append(elapsed)
            server_ms.append(answer.get("took_ms", {}))
        p = index.get((photo["store"], photo["sku"]))
        same = set(engine.members(p)) if p is not None else set()
        cards = answer.get("results", [])
        ids = [[c["nexus_id"]] + [o["nexus_id"] for o in c.get("other_offers") or []] for c in cards]
        right = {f"catalog_{f.key(m)[0]}_{f.key(m)[1]}" for m in same}
        rows.append({"kind": photo["kind"], "in_gallery": p is not None, "status": r.status_code, "cards": len(cards),
                     "first": bool(ids) and bool(right & set(ids[0])), "in_cards": any(right & set(i) for i in ids),
                     "labels": [c["label_key"] for c in cards], "ms": round(elapsed)})
    summary: dict = {"photos": len(rows), "health_after": client.get(f"{base}/image/health").json()}
    for kind in ("all", "shoes", "clothing"):
        mine = [r for r in rows if r["in_gallery"] and (kind == "all" or r["kind"] == kind)]
        if mine:
            summary[kind] = {"n": len(mine), "first": sum(r["first"] for r in mine), "in_cards": sum(r["in_cards"] for r in mine),
                             "first_ci": _wilson(sum(r["first"] for r in mine), len(mine)),
                             "in_cards_ci": _wilson(sum(r["in_cards"] for r in mine), len(mine)),
                             "high_labels_right": sum(1 for r in mine if r["labels"][:1] == ["high"] and r["first"]),
                             "high_labels": sum(1 for r in mine if r["labels"][:1] == ["high"])}
    if took:
        summary["latency_ms"] = {"n": len(took), "median": round(float(np.median(took))), "p95": round(float(np.quantile(took, 0.95))),
                                 "max": round(max(took)),
                                 "server_median": {k: round(float(np.median([s.get(k, 0) for s in server_ms]))) for k in ("decode", "fingerprint_and_search", "cards", "total")}}
    summary["rows"] = rows
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit({"accuracy": accuracy, "memory": memory, "photos": photos, "http": http}[sys.argv[1]](sys.argv[2:]))
