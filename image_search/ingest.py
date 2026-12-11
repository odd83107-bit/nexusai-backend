"""Fingerprints at ingest: after a catalogue merge, fingerprint only the products that are new or whose image
address changed, and write one vectors file per engine.

    python -m image_search.ingest plan  <catalogue.db> <previous dir> <plan dir> [--engines a,b] [--per-shard N] [--max-shards N] [--limit N]
    python -m image_search.ingest embed <plan dir> <shard> <models dir> <raw dir>
    python -m image_search.ingest merge <catalogue.db> <previous dir> <raw dir> <out dir> [--engines a,b]

plan   compares the catalogue with the previous vectors files (by store + sku and the hash of the image address,
       nothing is downloaded) and splits the work by store, so one store is always fetched by one machine only.
embed  fetches those images politely into memory, fingerprints them, and writes the raw 768-number vectors.
merge  drops rows of products that left the catalogue or changed their image, adds the new rows, re-reads kind and
       style code of every product from the catalogue, and writes vectors-<engine>.npz plus manifest.json.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from typing import Dict, List, Optional

import numpy as np

from . import basis as basis_mod
from . import catalogue, config, store
from .common import read_jsonl, write_jsonl
from .store import VectorFile, product_key, url_hash

MAX_ATTEMPTS = 3


def _flag(argv: List[str], name: str, default: Optional[str] = None) -> Optional[str]:
    return argv[argv.index(name) + 1] if name in argv else default


def _previous(folder: str, engine: str) -> Optional[VectorFile]:
    path = os.path.join(folder, f"vectors-{engine}.npz")
    if not os.path.exists(path):
        return None
    f = store.load(path)
    wanted = config.model_version(config.model_of(engine))
    if f.meta.get("model") != wanted or int(f.meta.get("dim") or 0) != config.DIM:
        print(f"{engine}: the previous file is of {f.meta.get('model')}, not {wanted}: starting over", flush=True)
        return None
    return f


def _engines_in(folder: str) -> List[str]:
    return sorted(n[len("vectors-"):-len(".npz")] for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                  if n.startswith("vectors-") and n.endswith(".npz"))


def _known(f: Optional[VectorFile]) -> Dict[str, int]:
    return {product_key(*f.key(p)): int(f.p_hash[p]) for p in range(f.products)} if f else {}


# ── plan ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def plan(argv: List[str]) -> int:
    db, previous, out = argv[0], argv[1], argv[2]
    engines = [e for e in (_flag(argv, "--engines") or "").split(",") if e] or None
    per_shard = int(_flag(argv, "--per-shard", "16000"))
    max_shards = int(_flag(argv, "--max-shards", "20"))
    limit = int(_flag(argv, "--limit", "0"))
    os.makedirs(out, exist_ok=True)
    jobs: List[dict] = []
    summary: dict = {"catalogue": {}, "todo": {}, "given_up": {}}
    for engine, items in sorted(catalogue.read(db, engines).items()):
        prev = _previous(previous, engine)
        known = _known(prev)
        failed = prev.failed if prev else {}
        extra_kinds = config.EXTRA_FOR.get(engine, ())
        if extra_kinds:
            catalogue.describe(engine, items)
        # Extra images switched on for an engine that has a file already: its products that have only their main image
        # are fetched again, once (the file then records that its extras are done).
        backfill = bool(extra_kinds) and prev is not None and int(prev.meta.get("extras") or 0) < config.EXTRA_IMAGES
        single = set()
        if backfill:
            counts = np.bincount(prev.r_prod, minlength=prev.products)
            single = {product_key(*prev.key(p)) for p in np.flatnonzero(counts == 1)}
        todo = []
        given_up = 0
        for it in items:
            key, h = product_key(it.store, it.sku), url_hash(it.image)
            if known.get(key) == h and not (key in single and config.wants_extra(engine, it.kind)):
                continue
            if failed.get(key, [0, 0])[0] == h and failed[key][1] >= MAX_ATTEMPTS:
                given_up += 1
                continue
            todo.append({"engine": engine, "store": it.store, "sku": it.sku, "url": it.image, "page": it.url or "",
                         "extra": config.EXTRA_IMAGES if config.wants_extra(engine, it.kind) else 0, "h": h})
        if limit and len(todo) > limit:                    # a trial run: an even spread over the stores
            todo.sort(key=lambda j: url_hash(j["store"] + j["sku"]))
            todo = todo[:limit]
        summary["catalogue"][engine], summary["todo"][engine], summary["given_up"][engine] = len(items), len(todo), given_up
        jobs += todo
    by_store: Dict[str, List[dict]] = {}
    for job in jobs:
        by_store.setdefault(job["store"], []).append(job)
    shards = max(1, min(max_shards, -(-len(jobs) // per_shard)))
    loads = [0] * shards
    parts: List[List[dict]] = [[] for _ in range(shards)]
    for name in sorted(by_store, key=lambda s: -len(by_store[s])):
        n = loads.index(min(loads))
        parts[n] += by_store[name]
        loads[n] += len(by_store[name])
    for n, part in enumerate(parts):
        write_jsonl(os.path.join(out, f"jobs-{n}.jsonl"), part)
    summary.update(shards=shards if jobs else 0, images=len(jobs), per_shard=loads, stores=len(by_store))
    with open(os.path.join(out, "plan.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


# ── embed ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def load_encoder(models: str, engine: str, threads: int):
    from .encoder import Encoder, load_card
    version = config.model_version(config.model_of(engine))
    return Encoder(os.path.join(models, f"model-{version}.onnx"), load_card(os.path.join(models, f"model-{version}.json")), threads)


async def _embed_engine(engine: str, jobs: List[dict], encoder, out_path: str) -> dict:
    from .fetch import fetch_all
    queue: asyncio.Queue = asyncio.Queue(maxsize=256)      # downloads wait when the model is behind
    keys: List[str] = []
    numbers: List[int] = []
    hashes: List[int] = []
    vectors: List[np.ndarray] = []
    loop = asyncio.get_running_loop()
    started = time.time()

    async def on_image(job: dict, n: int, image) -> None:
        await queue.put((job, n, image))

    async def consume() -> None:
        done = False
        while not done:
            batch = [await queue.get()]
            while len(batch) < 32 and not queue.empty():
                batch.append(queue.get_nowait())
            if batch[-1] is None:
                done = True
                batch = batch[:-1]
            if batch:
                out = await loop.run_in_executor(None, encoder.encode, [b[2] for b in batch])
                for (job, n, _), vector in zip(batch, out):
                    keys.append(product_key(job["store"], job["sku"]))
                    numbers.append(n)
                    hashes.append(job["h"])
                    vectors.append(vector.astype(np.float16))
                if len(keys) // 2000 != (len(keys) - len(batch)) // 2000:
                    print(f"{engine}: {len(keys)} images fingerprinted, {time.time() - started:.0f}s", flush=True)

    consumer = asyncio.ensure_future(consume())
    report = await fetch_all(jobs, on_image)
    await queue.put(None)
    await consumer
    failed = report.pop("failed")
    np.savez(out_path, keys=np.frombuffer(store.SEP.join(keys).encode("utf-8"), np.uint8), n=np.array(numbers, np.int16),
             h=np.array(hashes, np.uint64), vec=np.stack(vectors) if vectors else np.zeros((0, encoder.dim), np.float16),
             failed=np.frombuffer(store.SEP.join(product_key(j["store"], j["sku"]) for j in failed).encode("utf-8"), np.uint8),
             failed_h=np.array([j["h"] for j in failed], np.uint64))
    report.update(engine=engine, asked=len(jobs), images=len(keys), failed=len(failed), seconds=round(time.time() - started),
                  stopped={s: v["stopped"] for s, v in report["stores"].items() if v["stopped"]})
    return report


def embed(argv: List[str]) -> int:
    plan_dir, shard, models, out = argv[0], int(argv[1]), argv[2], argv[3]
    os.makedirs(out, exist_ok=True)
    jobs = read_jsonl(os.path.join(plan_dir, f"jobs-{shard}.jsonl"))
    reports = []
    for engine in sorted({j["engine"] for j in jobs}):
        encoder = load_encoder(models, engine, os.cpu_count() or 2)
        part = [j for j in jobs if j["engine"] == engine]
        reports.append(asyncio.run(_embed_engine(engine, part, encoder, os.path.join(out, f"raw-{engine}-{shard}.npz"))))
        del encoder
    for r in reports:
        r.pop("stores", None)
    with open(os.path.join(out, f"embed-{shard}.json"), "w", encoding="utf-8") as fh:
        json.dump(reports, fh, ensure_ascii=False, indent=1)
    print(json.dumps(reports, ensure_ascii=False, indent=1))
    return 0


# ── merge ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _read_raw(folder: str, engine: str) -> dict:
    keys: List[str] = []
    numbers, hashes, vectors, failed = [], [], [], {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not (name.startswith(f"raw-{engine}-") and name.endswith(".npz")):
            continue
        with np.load(os.path.join(folder, name)) as z:
            part = z["keys"].tobytes().decode("utf-8").split(store.SEP) if len(z["n"]) else []
            keys += part
            numbers.append(z["n"])
            hashes.append(z["h"])
            vectors.append(z["vec"])
            lost = z["failed"].tobytes().decode("utf-8").split(store.SEP) if len(z["failed_h"]) else []
            failed.update({k: int(h) for k, h in zip(lost, z["failed_h"])})
    return {"keys": keys, "n": np.concatenate(numbers) if numbers else np.zeros(0, np.int16),
            "h": np.concatenate(hashes) if hashes else np.zeros(0, np.uint64),
            "vec": np.concatenate(vectors) if vectors else np.zeros((0, 1), np.float16), "failed": failed}


def merge(argv: List[str]) -> int:
    db, previous, raw_dir, out = argv[0], argv[1], argv[2], argv[3]
    engines = [e for e in (_flag(argv, "--engines") or "").split(",") if e] or None
    os.makedirs(out, exist_ok=True)
    manifest: dict = {"files": {}, "models": {}}
    old_manifest = os.path.join(previous, "manifest.json")
    if os.path.exists(old_manifest):
        with open(old_manifest, encoding="utf-8") as fh:
            manifest = json.load(fh)
    by_engine = catalogue.read(db, engines)
    raws = {engine: _read_raw(raw_dir, engine) for engine in by_engine}
    summary: dict = {}
    for engine, items in sorted(by_engine.items()):
        version = config.model_version(config.model_of(engine))
        prev = _previous(previous, engine)
        raw = raws[engine]
        if prev is None and not len(raw["keys"]):
            continue
        if prev is not None:
            basis = prev.basis
        else:                                              # the engine's first run: fit on its own images, then never again
            sample = raw["vec"].astype(np.float32)
            basis = None
            if len(sample) < max(config.DIM * 40, 5000):   # a small vertical takes the basis of the largest one of its model
                donors = [f for f in (_previous(previous, e) for e in _engines_in(previous)) if f is not None and f.meta.get("model") == version]
                if not donors:
                    print(f"{engine}: {len(sample)} fingerprints are too few to fit a basis and no other engine has one yet; left for a later run", flush=True)
                    continue
                donor = max(donors, key=lambda f: f.rows)
                basis = donor.basis
                print(f"{engine}: {len(sample)} fingerprints, basis taken from {donor.meta.get('engine')}", flush=True)
            elif len(sample) > 120_000:
                sample = sample[np.random.default_rng(1).choice(len(sample), 120_000, replace=False)]
            if prev is None and basis is None:
                basis = basis_mod.fit(sample, config.DIM)
                print(f"{engine}: basis fitted on {len(sample)} fingerprints", flush=True)

        catalogue.describe(engine, items)
        current = {product_key(it.store, it.sku): (url_hash(it.image), it) for it in items}
        rows: Dict[str, List[np.ndarray]] = {}
        kept = 0
        if prev is not None:
            order = np.argsort(prev.r_prod, kind="stable")
            keys = [product_key(*prev.key(p)) for p in range(prev.products)]
            for row in order:
                p = int(prev.r_prod[row])
                if keys[p] in current and current[keys[p]][0] == int(prev.p_hash[p]):
                    rows.setdefault(keys[p], []).append(prev.r_vec[row])
                    kept += 1
        added = 0
        fresh = [n for n, k in enumerate(raw["keys"]) if k in current and current[k][0] == int(raw["h"][n])]
        for k in {raw["keys"][n] for n in fresh} & set(rows):   # fetched again (extra images): the new rows replace the old
            kept -= len(rows.pop(k))
        if fresh:
            fresh.sort(key=lambda n: (raw["keys"][n], int(raw["n"][n])))
            for start in range(0, len(fresh), 20000):
                part = fresh[start:start + 20000]
                packed = basis_mod.pack(basis_mod.project(raw["vec"][part].astype(np.float32), basis), basis)
                for n, vector in zip(part, packed):
                    rows.setdefault(raw["keys"][n], []).append(vector)
                    added += 1

        f = VectorFile()
        keys = sorted(rows)
        f.stores = sorted({current[k][1].store for k in keys})
        store_ix = {s: n for n, s in enumerate(f.stores)}
        f.kinds = sorted({current[k][1].kind for k in keys})
        kind_ix = {s: n for n, s in enumerate(f.kinds)}
        f.groups = sorted({current[k][1].group for k in keys if current[k][1].group})
        group_ix = {s: n for n, s in enumerate(f.groups)}
        f.p_sku = [current[k][1].sku for k in keys]
        f.p_store = np.array([store_ix[current[k][1].store] for k in keys], np.uint16)
        f.p_kind = np.array([kind_ix[current[k][1].kind] for k in keys], np.uint16)
        f.p_group = np.array([group_ix.get(current[k][1].group, -1) if current[k][1].group else -1 for k in keys], np.int32)
        f.p_hash = np.array([current[k][0] for k in keys], np.uint64)
        f.r_prod = np.array([p for p, k in enumerate(keys) for _ in rows[k]], np.int32)
        f.r_vec = np.stack([v for k in keys for v in rows[k]]) if keys else np.zeros((0, config.DIM), np.int8)
        f.basis = basis
        old_failed = prev.failed if prev else {}
        for k, (h, attempts) in old_failed.items():
            if k in current and current[k][0] == h and k not in rows:
                f.failed[k] = [h, attempts]
        for k, h in raw["failed"].items():
            if k in current and current[k][0] == h and k not in rows:
                f.failed[k] = [h, min(255, f.failed.get(k, [h, 0])[1] + 1)]
        f.meta = {"engine": engine, "model": version, "model_key": config.model_of(engine), "dim": config.DIM,
                  "catalogue_products": len(items), "kept": kept, "added": added,
                  "extras": config.EXTRA_IMAGES if config.EXTRA_FOR.get(engine) else 0,
                  "in_two_stores": int(sum(1 for g in np.bincount(f.p_group[f.p_group >= 0]) if g > 1)) if (f.p_group >= 0).any() else 0}
        name = f"vectors-{engine}.npz"
        store.save(os.path.join(out, name), f)
        manifest["files"][name] = {"engine": engine, "model": version, "products": f.products, "rows": f.rows,
                                   "bytes": os.path.getsize(os.path.join(out, name)), "sha256": store.sha256(os.path.join(out, name))}
        manifest["models"][version] = {"onnx": f"model-{version}.onnx", "card": f"model-{version}.json"}
        summary[engine] = dict(f.meta, products=f.products, rows=f.rows, failed=len(f.failed),
                               by_kind={k: int((f.p_kind == n).sum()) for n, k in enumerate(f.kinds)} if len(f.kinds) <= 12 else len(f.kinds))
    manifest["written"] = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "merge.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit({"plan": plan, "embed": embed, "merge": merge}[sys.argv[1]](sys.argv[2:]))
