"""End-to-end measurements of the built service, on a GitHub runner.

    python -m image_search.e2e memory <data dir> <photo files...>
        A process with the model and the vectors only: memory after loading and after searches.
    python -m image_search.e2e photos <catalogue.db> <data dir> <out dir> <pilot results.json>
        Fetch shopper-like photos once, politely: the pilot's sixty for fashion (on a foot, on a model, a sole) and,
        for every other engine, a second image of products that are sold in two stores.
    python -m image_search.e2e http <base url> <photos dir> <data dir> <out.json>
        Post each photo to the running service; latency as the client sees it and whether the right product is on
        one of the cards.
    python -m image_search.e2e read-codes <photos dir> <data dir> <out.json>
        What reading printed codes in the photo would add, and what it costs in time.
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

from . import store
from .engine import Engine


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
    from .labels import wilson
    return wilson(k, n)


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
    """Photos that are not the listing's main image, each of a product whose style / model code is in two stores.
    Fashion: the pilot's sixty. Any other engine: for up to `PER_ENGINE` such products of stores whose own product
    JSON is public (Shopify, WooCommerce), the second image the store shows."""
    import httpx

    from .common import HEADERS
    from .download import tidy_url
    from .fetch import _same_picture, platforms
    db, data, out, results = argv[0], argv[1], argv[2], argv[3]
    os.makedirs(out, exist_ok=True)
    con = sqlite3.connect(db)
    rows = con.execute("SELECT store, sku, url, image, vertical FROM products").fetchall()
    con.close()
    by_url = {str(url).split("?")[0].rstrip("/"): (s, k) for s, k, url, _, v in rows if v in ("fashion", "sports")}
    by_key = {(s, str(k)): (url, image) for s, k, url, image, _ in rows}
    listed: List[dict] = []
    known = platforms()
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        def keep(engine: str, key, kind: str, url: str) -> bool:
            try:
                r = client.get(tidy_url(url))
            except httpx.HTTPError:
                return False
            time.sleep(0.4)
            if r.status_code != 200 or len(r.content) < 2000:
                return False
            name = f"{len(listed):03d}.img"
            with open(os.path.join(out, name), "wb") as fh:
                fh.write(r.content)
            listed.append({"file": name, "engine": engine, "store": key[0], "sku": key[1], "kind": kind})
            return True

        with open(results, encoding="utf-8") as fh:
            for item in next(iter(json.load(fh)["shopper"].values()))["sixty"]["items"]:
                key = by_url.get(item["product"].split("?")[0].rstrip("/"))
                if key:
                    keep("fashion", key, item["kind"], item["image"])
        for name, engine in sorted(_engines(data).items()):
            if name == "fashion":
                continue
            f = engine.f
            rng = np.random.default_rng(3)
            per_store: Dict[str, int] = {}
            got = 0
            for p in rng.permutation(f.products):
                if got >= PER_ENGINE:
                    break
                p = int(p)
                store_key, sku = f.key(p)
                entry = known.get(store_key) or {}
                page, main = by_key.get((store_key, sku), ("", ""))
                if len(engine.members(p)) < 2 or per_store.get(store_key, 0) >= 8 or not page:
                    continue
                if entry.get("platform") == "woocommerce" and entry.get("base_url"):
                    address = f"{entry['base_url'].rstrip('/')}/wp-json/wc/store/products/{sku}"
                elif "/products/" in page:
                    address = page.split("?")[0].rstrip("/") + ".js"
                else:
                    continue
                per_store[store_key] = per_store.get(store_key, 0) + 1
                try:
                    r = client.get(address)
                    time.sleep(0.4)
                    images = r.json().get("images") or [] if r.status_code == 200 else []
                except (httpx.HTTPError, ValueError):
                    continue
                urls = [u if isinstance(u, str) else (u or {}).get("src") for u in images]
                urls = [u for u in urls if u and not _same_picture(u, main)]
                if urls and keep(name, (store_key, sku), engine.kind(p), urls[0]):
                    got += 1
    with open(os.path.join(out, "photos.json"), "w", encoding="utf-8") as fh:
        json.dump(listed, fh, ensure_ascii=False, indent=1)
    print({e: sum(1 for x in listed if x["engine"] == e) for e in sorted({x["engine"] for x in listed})})
    return 0


PER_ENGINE = 150


def http(argv: List[str]) -> int:
    """Each photo is posted as the site will post it: no vertical, no hint."""
    import httpx
    base, folder, data, out_path = argv[0].rstrip("/"), argv[1], argv[2], argv[3]
    with open(os.path.join(folder, "photos.json"), encoding="utf-8") as fh:
        listed = json.load(fh)
    engines = _engines(data)
    index = {name: {e.f.key(p): p for p in range(e.f.products)} for name, e in engines.items()}
    client = httpx.Client(timeout=120)
    for _ in range(120):                                    # the service loads the model and the catalogue in the background
        try:
            health = client.get(f"{base}/image/health").json()
        except httpx.HTTPError as exc:                      # the port is not open in the first seconds
            health = {"status": type(exc).__name__}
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
        r = client.post(f"{base}/image/search", files={"image": ("photo.jpg", raw, "image/jpeg")})
        elapsed = 1000 * (time.perf_counter() - t)
        answer = r.json()
        if n >= 3:                                          # the first calls warm up
            took.append(elapsed)
            server_ms.append(answer.get("took_ms", {}))
        engine = engines[photo["engine"]]
        f = engine.f
        p = index[photo["engine"]].get((photo["store"], photo["sku"]))
        right = {f"catalog_{f.key(m)[0]}_{f.key(m)[1]}" for m in (engine.members(p) if p is not None else [])}
        cards = answer.get("results", [])
        ids = [[c["nexus_id"]] + [o["nexus_id"] for o in c.get("other_offers") or []] for c in cards]
        rows.append({"engine": photo["engine"], "kind": photo["kind"], "in_gallery": p is not None, "status": r.status_code,
                     "vertical_right": answer.get("vertical") == photo["engine"], "kind_right": answer.get("kind") == photo["kind"],
                     "first": bool(ids) and bool(right & set(ids[0])), "top3": any(right & set(i) for i in ids[:3]),
                     "in_cards": any(right & set(i) for i in ids), "label": cards[0]["label_key"] if cards else None, "ms": round(elapsed)})
    summary: dict = {"photos": len(rows), "health_after": client.get(f"{base}/image/health").json(), "groups": {}}
    names = [("fashion", "shoes"), ("fashion", "clothing")] + [(e, None) for e in sorted(engines) if e != "fashion"]
    for engine_name, kind in names:
        mine = [r for r in rows if r["in_gallery"] and r["engine"] == engine_name and (kind is None or r["kind"] == kind)]
        if not mine:
            continue
        block = {"n": len(mine)}
        for key in ("first", "top3", "in_cards", "vertical_right", "kind_right"):
            k = sum(1 for r in mine if r[key])
            block[key] = k
            block[key + "_ci"] = _wilson(k, len(mine))
        for label in ("found", "high"):
            said = [r for r in mine if r["label"] == label]
            block[f"said_{label}"] = len(said)
            block[f"said_{label}_right"] = sum(1 for r in said if r["first"])
        summary["groups"][engine_name + ("/" + kind if kind else "")] = block
    if took:
        summary["latency_ms"] = {"n": len(took), "median": round(float(np.median(took))), "p95": round(float(np.quantile(took, 0.95))),
                                 "max": round(max(took)),
                                 "server_median": {k: round(float(np.median([s.get(k, 0) for s in server_ms]))) for k in ("decode", "fingerprint_and_search", "cards", "total")}}
    summary["rows"] = rows
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False, indent=1))
    return 0


def read_codes(argv: List[str]) -> int:
    """What reading text in the photo would add: how long it takes on these photos and how often a code read in the
    photo is the catalogue code of the very product photographed."""
    from . import ocr
    from .encoder import open_image
    folder, data, out_path = argv[0], argv[1], argv[2]
    with open(os.path.join(folder, "photos.json"), encoding="utf-8") as fh:
        listed = json.load(fh)
    engines = _engines(data)
    tables = {n: ocr.code_table(e.f.groups) for n, e in engines.items()}
    index = {n: {e.f.key(p): p for p in range(e.f.products)} for n, e in engines.items()}
    out: dict = {}
    for name in sorted(engines):
        took, any_text, any_code, right = [], 0, 0, 0
        mine = [x for x in listed if x["engine"] == name]
        for photo in mine:
            with open(os.path.join(folder, photo["file"]), "rb") as fh:
                image = open_image(fh.read())
            t = time.perf_counter()
            lines = ocr.read(image)
            took.append(1000 * (time.perf_counter() - t))
            groups = ocr.codes_in(lines, tables[name])
            p = index[name].get((photo["store"], photo["sku"]))
            any_text += bool(lines)
            any_code += bool(groups)
            right += p is not None and int(engines[name].f.p_group[p]) in groups
        if mine:
            out[name] = {"photos": len(mine), "with_any_text": any_text, "with_a_catalogue_code": any_code, "code_is_the_product": right,
                         "ms_median": round(float(np.median(took[2:] or took))), "ms_p95": round(float(np.quantile(took[2:] or took, 0.95)))}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit({"memory": memory, "photos": photos, "http": http, "read-codes": read_codes}[sys.argv[1]](sys.argv[2:]))
