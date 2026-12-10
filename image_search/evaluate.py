"""Step 6: measure. Reads the fingerprints and the catalogue facts, writes numbers (JSON) and Hebrew tables.

    python -m image_search.evaluate <work dir> <out dir> base     # every model on the ground truth; picks the best two
    python -m image_search.evaluate <work dir> <out dir> full     # + crop, several images, filters, threshold, shopper photos

Ground truth: two products of DIFFERENT stores with the same manufacturer style code (same model and colour).
A query is one store's photo; it is right when another store's listing of the same code comes back. The query's
own store's listings of the same code are left out of the gallery (neither right nor wrong); everything else in
the sample competes, including the same model in other colours.
"""
from __future__ import annotations

import glob
import json
import math
import os
import random
import sys
import zlib

import numpy as np

from .common import MODELS, read_jsonl

KINDS = ("shoes", "clothing", "other")
TOP = 10


# ── loading ───────────────────────────────────────────────────────────────────────────────────────────────────────

def load_vectors(work: str, model: str, which: str, variant: str):
    ids, parts = [], []
    for path in sorted(glob.glob(os.path.join(work, "emb", model, f"{which}.{variant}*.npy"))):
        with open(path[:-4] + ".ids.json") as fh:
            part_ids = json.load(fh)["ids"]
        if part_ids:
            ids += part_ids
            parts.append(np.load(path))
    if not parts:
        return [], None
    return ids, np.concatenate(parts).astype(np.float32)


def main_matrix(work: str, model: str, variant: str, n: int):
    ids, vectors = load_vectors(work, model, "main", variant)
    if vectors is None:
        return None, None
    matrix = np.zeros((n, vectors.shape[1]), np.float32)
    have = np.zeros(n, bool)
    index = np.array([int(x) for x in ids])
    matrix[index] = vectors
    have[index] = True
    return matrix, have


class Facts:
    """The catalogue facts as arrays, one entry per product."""

    def __init__(self, products: list[dict], images: list[dict]):
        self.p = products
        n = self.n = len(products)

        def codes(values):
            table: dict = {}
            return np.array([-1 if v is None else table.setdefault(v, len(table)) for v in values]), table

        self.ident, _ = codes([p["identity"] for p in products])
        self.model, _ = codes([p["model"] for p in products])
        self.store, _ = codes([p["store"] for p in products])
        self.brand, _ = codes([p["brand"] for p in products])
        self.colour, _ = codes([(p["colours"] or [None])[0] for p in products])
        self.kind = np.array([KINDS.index(p["kind"]) for p in products])
        gender = []
        for p in products:
            g = set(p["gender"])
            gender.append(0 if not g or "unisex" in g or len(g) > 1 else {"men": 1, "women": 2, "kids": 3}.get(next(iter(g)), 0))
        self.gender = np.array(gender)
        self.dhash = np.zeros(n, np.uint64)
        for r in images:
            if r["ok"]:
                self.dhash[int(r["id"])] = int(r["dhash"], 16)
        stores_per: dict[int, set] = {}
        for i in range(n):
            if self.ident[i] >= 0:
                stores_per.setdefault(int(self.ident[i]), set()).add(int(self.store[i]))
        self.shared = np.array([self.ident[i] >= 0 and len(stores_per[int(self.ident[i])]) > 1 for i in range(n)])
        self.single = np.array([self.ident[i] >= 0 and len(stores_per[int(self.ident[i])]) == 1 for i in range(n)])


def cross_store_pairs(f: Facts, queries: np.ndarray) -> int:
    per: dict[int, dict[int, int]] = {}
    for q in queries:
        stores = per.setdefault(int(f.ident[q]), {})
        stores[int(f.store[q])] = stores.get(int(f.store[q]), 0) + 1
    return sum((sum(c.values()) ** 2 - sum(v * v for v in c.values())) // 2 for c in per.values())


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def near_same_photo(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    x = np.bitwise_xor(a, b)
    return np.array([bin(int(v)).count("1") for v in x]) <= 6


# ── one search experiment ─────────────────────────────────────────────────────────────────────────────────────────

def search(f: Facts, q_vec: np.ndarray, q_prod: np.ndarray, gallery: np.ndarray, have: np.ndarray, *, allowed=None,
           extra=None, own_ok: bool = False) -> dict:
    """For each query (a vector + the product it pictures): where the right answer lands and what came first.
    allowed(q products) -> bool matrix (queries x gallery) of gallery items the search is restricted to.
    extra = (vectors, product of each): more images of gallery products; a product scores by its best image.
    own_ok: the query is not a catalogue image, so the pictured product's own listing is a right answer too."""
    nq = len(q_prod)
    rank = np.zeros(nq, np.int64)
    rel_score = np.full(nq, -1.0, np.float32)
    rel_item = np.full(nq, -1, np.int64)
    top_i = np.zeros((nq, TOP), np.int64)
    top_s = np.zeros((nq, TOP), np.float32)
    for start in range(0, nq, 512):
        qs = slice(start, min(nq, start + 512))
        qp = q_prod[qs]
        s = q_vec[qs] @ gallery.T
        if extra is not None:
            xs = q_vec[qs] @ extra[0].T
            for col, prod in enumerate(extra[1]):
                np.maximum(s[:, prod], xs[:, col], out=s[:, prod])
        same = (f.ident[None, :] == f.ident[qp][:, None]) & (f.ident[qp][:, None] >= 0)
        own_store = f.store[None, :] == f.store[qp][:, None]
        relevant = (same if own_ok else same & ~own_store) & have[None, :]
        hidden = ~np.broadcast_to(have[None, :], s.shape).copy()
        if not own_ok:
            hidden |= same & own_store
            hidden[np.arange(len(qp)), qp] = True
        if allowed is not None:
            hidden |= ~allowed(qp)
        s[hidden] = -9.0
        rs = np.where(relevant & ~hidden, s, -9.0)
        best = rs.max(axis=1)
        rel_score[qs] = best
        rel_item[qs] = rs.argmax(axis=1)
        rank[qs] = 1 + (s > best[:, None]).sum(axis=1)
        part = np.argpartition(-s, TOP, axis=1)[:, :TOP]
        order = np.argsort(-np.take_along_axis(s, part, axis=1), axis=1)
        top_i[qs] = np.take_along_axis(part, order, axis=1)
        top_s[qs] = np.take_along_axis(s, top_i[qs], axis=1)
    found = rel_score > -8.0
    rank = np.where(found, rank, 0)                      # 0 = the right answer is not in the gallery (filtered out)
    return {"rank": rank, "rel_score": rel_score, "rel_item": rel_item, "top_i": top_i, "top_s": top_s}


def top1_class(f: Facts, q_prod: np.ndarray, res: dict, own_ok: bool = False) -> np.ndarray:
    """What the first result is: 0 the same item, 1 the same model in another colour, 2 something else, 3 a product
    with no manufacturer code (cannot be judged)."""
    g = res["top_i"][:, 0]
    out = np.full(len(q_prod), 2)
    out[f.ident[g] < 0] = 3
    out[(f.model[g] == f.model[q_prod]) & (f.model[q_prod] >= 0)] = 1
    out[(f.ident[g] == f.ident[q_prod]) & (f.ident[q_prod] >= 0)] = 0
    return out


def recall(rank: np.ndarray, valid: np.ndarray) -> dict:
    n = int(valid.sum())
    r = rank[valid]
    out = {"n": n}
    for k in (1, 3, 10):
        hits = int(((r >= 1) & (r <= k)).sum())
        out[f"r{k}"] = round(hits / n, 4) if n else None
    lo, hi = wilson(int(((r >= 1) & (r <= 1)).sum()), n)
    out["r1_ci"] = [round(lo, 3), round(hi, 3)]
    return out


def by_kind(f: Facts, q_prod: np.ndarray, rank: np.ndarray, extra_mask=None) -> dict:
    base = np.ones(len(q_prod), bool) if extra_mask is None else extra_mask
    out = {"all": recall(rank, base)}
    for k, name in enumerate(KINDS):
        out[name] = recall(rank, base & (f.kind[q_prod] == k))
    return out


# ── compression ───────────────────────────────────────────────────────────────────────────────────────────────────

def normalise(m: np.ndarray) -> np.ndarray:
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def pca_basis(m: np.ndarray, have: np.ndarray):
    sample = m[have]
    mean = sample.mean(axis=0)
    cov = np.cov((sample - mean).T.astype(np.float64))
    values, vectors = np.linalg.eigh(cov)
    return mean, vectors[:, ::-1].astype(np.float32)


def to_int8(m: np.ndarray) -> np.ndarray:
    scale = 127.0 / max(float(np.quantile(np.abs(m[::7]), 0.9995)), 1e-9)
    return np.clip(np.round(m * scale), -127, 127).astype(np.int8)


def compressions(m: np.ndarray, have: np.ndarray) -> dict:
    """name -> (matrix used for search as float32, bytes per product)."""
    d = m.shape[1]
    out = {"float32": (m, d * 4), "float16": (m.astype(np.float16).astype(np.float32), d * 2),
           "int8": (normalise(to_int8(m).astype(np.float32)), d)}
    mean, basis = pca_basis(m, have)
    for k in (256, 128, 64):
        if k < d:
            reduced = normalise((m - mean) @ basis[:, :k])
            out[f"pca{k}-float16"] = (reduced.astype(np.float16).astype(np.float32), k * 2)
            out[f"pca{k}-int8"] = (normalise(to_int8(reduced).astype(np.float32)), k)
    return out


# ── the "this is the model" threshold ─────────────────────────────────────────────────────────────────────────────

def decision_features(f: Facts, q_prod: np.ndarray, res: dict) -> tuple[np.ndarray, np.ndarray]:
    """Score of the first result, and its lead over the best result that is a different item."""
    s1 = res["top_s"][:, 0]
    gap = np.zeros(len(q_prod), np.float32)
    for n in range(len(q_prod)):
        items = res["top_i"][n]
        first = f.ident[items[0]]
        other = next((j for j in range(1, TOP) if first < 0 or f.ident[items[j]] != first), TOP - 1)
        gap[n] = s1[n] - res["top_s"][n, other]
    return s1, gap


def choose_rule(s1, gap, cls, positive, calib, target: float) -> dict | None:
    """The loosest rule "score >= t and lead >= g" that is right at least `target` of the time on the calibration
    half; judged only on results that can be judged (class 3 = no code is left out)."""
    judged = cls != 3
    best = None
    n_pos = int((positive & calib).sum())
    for g in (0.0, 0.01, 0.02, 0.03, 0.05, 0.08):
        for t in np.arange(0.30, 1.0, 0.005):
            accepted = calib & judged & (s1 >= t) & (gap >= g)
            n = int(accepted.sum())
            if n < 15:
                break
            right = int((accepted & (cls == 0)).sum())
            if right / n >= target:
                cover = right / max(n_pos, 1)
                if best is None or cover > best["calib_coverage"]:
                    best = {"t": round(float(t), 3), "g": g, "calib_precision": round(right / n, 4), "calib_coverage": round(cover, 4),
                            "calib_accepted": n}
                break                                      # the loosest t for this g
    return best


def apply_rule(rule: dict, s1, gap, cls, positive, subset) -> dict:
    accepted = subset & (s1 >= rule["t"]) & (gap >= rule["g"])
    judged = accepted & (cls != 3)
    n, right = int(judged.sum()), int((judged & (cls == 0)).sum())
    lo, hi = wilson(right, n)
    n_pos = int((positive & subset).sum())
    return {"accepted": int(accepted.sum()), "judged": n, "right": right, "precision": round(right / n, 4) if n else None,
            "precision_ci": [round(lo, 3), round(hi, 3)], "wrong_other_colour": int((judged & (cls == 1)).sum()),
            "wrong_other_item": int((judged & (cls == 2)).sum()), "unjudged_no_code": int((accepted & (cls == 3)).sum()),
            "positives": n_pos, "coverage": round(right / n_pos, 4) if n_pos else None,
            "negatives": int((~positive & subset).sum()),
            "negatives_accepted": int((accepted & ~positive & (cls != 3)).sum())}


def threshold_study(f: Facts, gallery, have, pos_q: np.ndarray, neg_q: np.ndarray, **kw) -> dict:
    q = np.concatenate([pos_q, neg_q])
    positive = np.concatenate([np.ones(len(pos_q), bool), np.zeros(len(neg_q), bool)])
    res = search(f, gallery[q], q, gallery, have, **kw)
    cls = top1_class(f, q, res)
    cls[~positive & (cls == 0)] = 2
    s1, gap = decision_features(f, q, res)
    calib = np.array([zlib.crc32(str(f.p[i]["identity"]).encode()) % 2 == 0 for i in q])
    out = {"positives": int(positive.sum()), "negatives": int((~positive).sum())}
    for scope, mask in [("all", np.ones(len(q), bool))] + [(name, f.kind[q] == k) for k, name in enumerate(KINDS)]:
        if int((mask & positive).sum()) < 40:
            out[scope] = {"too_few_positives": int((mask & positive).sum())}
            continue
        block = {}
        for target in (0.95, 0.98):
            rule = choose_rule(s1, gap, cls, positive, calib & mask, target)
            if rule is None:
                block[str(target)] = None
                continue
            block[str(target)] = {"rule": rule, "held_out": apply_rule(rule, s1, gap, cls, positive, ~calib & mask),
                                  "everything": apply_rule(rule, s1, gap, cls, positive, mask)}
            simple = choose_rule(s1, np.full_like(gap, 9.0), cls, positive, calib & mask, target)
            if simple:
                simple["g"] = 0.0
                block[str(target)]["score_only"] = {"rule": simple, "held_out": apply_rule(simple, s1, gap, cls, positive, ~calib & mask)}
        # the unsure case: when the rule (95%) does not fire, is the right item among the first three / four?
        rule = (block.get("0.95") or {}).get("rule")
        if rule:
            unsure = mask & positive & ~((s1 >= rule["t"]) & (gap >= rule["g"]))
            r = res["rank"][unsure]
            block["unsure"] = {"positives_not_accepted": int(unsure.sum()),
                               "right_in_top3": round(float(((r >= 1) & (r <= 3)).mean()), 4) if len(r) else None,
                               "right_in_top4": round(float(((r >= 1) & (r <= 4)).mean()), 4) if len(r) else None,
                               "right_first": round(float((r == 1).mean()), 4) if len(r) else None}
        out[scope] = block
    # what a score means: for each of the first four results of every query, by score band
    bands = {}
    for n in range(len(q)):
        for j in range(4):
            g = res["top_i"][n, j]
            band = f"{math.floor(float(res['top_s'][n, j]) * 20) / 20:.2f}"
            b = bands.setdefault(band, {"n": 0, "same_item": 0, "same_model": 0, "same_brand_kind": 0, "no_code": 0})
            b["n"] += 1
            same_item = f.ident[g] >= 0 and f.ident[g] == f.ident[q[n]]
            same_model = same_item or (f.model[g] >= 0 and f.model[g] == f.model[q[n]])
            b["same_item"] += bool(same_item)
            b["same_model"] += bool(same_model)
            b["same_brand_kind"] += bool(f.brand[g] >= 0 and f.brand[g] == f.brand[q[n]] and f.kind[g] == f.kind[q[n]])
            b["no_code"] += bool(f.ident[g] < 0)
    out["bands"] = dict(sorted(bands.items(), reverse=True))
    return out


# ── experiments ───────────────────────────────────────────────────────────────────────────────────────────────────

def base_numbers(f: Facts, m, have, q) -> dict:
    res = search(f, m[q], q, m, have)
    cls = top1_class(f, q, res)
    valid = res["rank"] > 0
    same_photo = near_same_photo(f.dhash[q], f.dhash[res["rel_item"]]) & valid
    out = {"recall": by_kind(f, q, res["rank"], valid), "recall_different_photo": by_kind(f, q, res["rank"], valid & ~same_photo),
           "recall_same_photo": by_kind(f, q, res["rank"], valid & same_photo), "first_result": {}}
    for name, mask in [("all", valid)] + [(kn, valid & (f.kind[q] == k)) for k, kn in enumerate(KINDS)]:
        n = int(mask.sum())
        out["first_result"][name] = {"n": n, "same_item": int((cls[mask] == 0).sum()), "same_model_other_colour": int((cls[mask] == 1).sum()),
                                     "other": int((cls[mask] == 2).sum()), "no_code": int((cls[mask] == 3).sum())}
    return out, res, cls


def md_table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def pct(x) -> str:
    return "—" if x is None else f"{100 * x:.1f}%"


def run(work: str, out_dir: str, stage: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    products = read_jsonl(os.path.join(work, "products.jsonl"))
    images = read_jsonl(os.path.join(work, "images-main.jsonl"))
    f = Facts(products, images)
    results: dict = {"stage": stage, "models": {}}
    for name in ("prepare", "download-main", "download-extra", "extras", "crop-main", "crop-extra"):
        path = os.path.join(work, name + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                results[name] = json.load(fh)
    licences_path = os.path.join(work, "licences.json")
    if os.path.exists(licences_path):
        with open(licences_path) as fh:
            results["licences"] = json.load(fh)

    matrices = {}
    for key in MODELS:
        m, have = main_matrix(work, key, "full", f.n)
        if m is not None:
            matrices[key] = (m, have)
    if not matrices:
        raise SystemExit("no fingerprints found")
    most = max(int(h.sum()) for _, h in matrices.values())
    for key in [k for k, (_, h) in matrices.items() if h.sum() < 0.98 * most]:      # a model whose run did not finish
        results.setdefault("incomplete_models", {})[key] = int(matrices.pop(key)[1].sum())
    have_all = np.logical_and.reduce([h for _, h in matrices.values()])
    queries = np.where(f.shared & have_all)[0]
    limit = int(os.environ.get("MAX_QUERIES") or 0)
    results["ground_truth_available"] = int(len(queries))
    if limit and len(queries) > limit:                  # a first small pass: whole identities, picked at random, until the limit
        groups: dict[int, list[int]] = {}
        for q in queries:
            groups.setdefault(int(f.ident[q]), []).append(int(q))
        keys = sorted(groups)
        random.Random(5).shuffle(keys)
        chosen: list[int] = []
        for k in keys:
            if len(chosen) >= limit:
                break
            chosen += groups[k]
        queries = np.array(sorted(chosen))
    results["ground_truth"] = {
        "queries": int(len(queries)), "identities": int(len(set(f.ident[queries].tolist()))),
        "pairs": cross_store_pairs(f, queries),
        "by_kind": {name: int((f.kind[queries] == k).sum()) for k, name in enumerate(KINDS)},
        "by_store": {}, "by_brand": {}, "gallery": int(have_all.sum())}
    for q in queries:
        p = products[q]
        results["ground_truth"]["by_store"][p["store"]] = results["ground_truth"]["by_store"].get(p["store"], 0) + 1
        results["ground_truth"]["by_brand"][str(p["brand"])] = results["ground_truth"]["by_brand"].get(str(p["brand"]), 0) + 1
    if len(queries) == 0:
        with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as fh:
            json.dump(results, fh, ensure_ascii=False, indent=1)
        raise SystemExit("no ground truth: no manufacturer code appears in two stores")

    kept = {}
    for key, (m, have) in matrices.items():
        entry: dict = {"dimensions": int(m.shape[1])}
        bench_path = os.path.join(work, "emb", key, "bench.json")
        if os.path.exists(bench_path):
            with open(bench_path) as fh:
                entry["bench"] = json.load(fh)
        numbers, res, cls = base_numbers(f, m, have_all, queries)
        entry.update(numbers)
        entry["compression"] = {}
        for name, (cm, size) in compressions(m, have_all).items():
            r = search(f, cm[queries], queries, cm, have_all)
            entry["compression"][name] = {"bytes_per_product": size, "mb_for_400k": round(size * 400000 / 2**20, 1),
                                          "recall": by_kind(f, queries, r["rank"], r["rank"] > 0)}
        results["models"][key] = entry
        kept[key] = (res, cls)
        print(key, entry["recall"]["all"], flush=True)

    order = sorted(results["models"], key=lambda k: (-results["models"][k]["recall"]["all"]["r1"],
                                                     results["models"][k].get("bench", {}).get("seconds_per_image_2_threads", 9)))
    results["best_two"] = order[:2]
    with open(os.path.join(out_dir, "best_two.json"), "w") as fh:
        json.dump(order[:2], fh)

    res, _ = kept[order[0]]                                # thirty random ground-truth pairs, for a check by eye
    picks = list(range(len(queries)))
    random.Random(7).shuffle(picks)
    results["pairs_sample"] = [
        {"rank": int(res["rank"][n]), "score": round(float(res["rel_score"][n]), 3),
         "a": {k: products[int(queries[n])][k] for k in ("store", "title", "price", "url", "image", "identity")},
         "b": {k: products[int(res["rel_item"][n])][k] for k in ("store", "title", "price", "url", "image", "identity")}}
        for n in picks[:30]]

    if stage == "full":
        full_stage(work, out_dir, f, products, matrices, have_all, queries, results, kept)

    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=1)
    write_tables(out_dir, results)


def full_stage(work, out_dir, f: Facts, products, matrices, have_all, queries, results, kept) -> None:
    rng = random.Random(7)
    extra_rows = read_jsonl(os.path.join(work, "extra.jsonl")) if os.path.exists(os.path.join(work, "extra.jsonl")) else []
    extra_product = {e["id"]: e["product"] for e in extra_rows}
    extra_url = {e["id"]: e["url"] for e in extra_rows}
    crops_extra = {r["id"]: r for r in read_jsonl(os.path.join(work, "crops-extra.jsonl"))} if os.path.exists(os.path.join(work, "crops-extra.jsonl")) else {}
    negatives_pool = np.where(f.single & have_all)[0].tolist()
    rng.shuffle(negatives_pool)
    negatives = np.array(sorted(negatives_pool[:3000]), dtype=np.int64)
    results["boosts"], results["threshold"], results["shopper"] = {}, {}, {}

    def kind_filter(qp):
        return f.kind[None, :] == f.kind[qp][:, None]

    def kind_gender_filter(qp):
        g, q = f.gender[None, :], f.gender[qp][:, None]
        return kind_filter(qp) & ((g == q) | (g == 0) | (q == 0))

    def brand_filter(qp):
        return f.brand[None, :] == f.brand[qp][:, None]

    def colour_filter(qp):
        g, q = f.colour[None, :], f.colour[qp][:, None]
        return (g == q) | (g < 0) | (q < 0)

    for key in results["best_two"]:
        m, _ = matrices[key]
        base_res, _ = kept[key]
        boosts = {"baseline": by_kind(f, queries, base_res["rank"], base_res["rank"] > 0)}

        def record(name, res):                          # same queries as the baseline; a right answer filtered out is a miss
            boosts[name] = by_kind(f, queries, res["rank"], base_res["rank"] > 0)

        # the type the search would recognise by itself: the commonest kind among the ten nearest products
        voted = np.array([np.bincount(f.kind[base_res["top_i"][n]], minlength=3).argmax() for n in range(len(queries))])
        boosts["kind_recognised_correctly"] = round(float((voted == f.kind[queries]).mean()), 4)

        def voted_filter(qp, voted=voted):
            position = {int(p): n for n, p in enumerate(queries)}
            v = np.array([voted[position[int(p)]] for p in qp])
            return f.kind[None, :] == v[:, None]

        record("kind_recognised", search(f, m[queries], queries, m, have_all, allowed=voted_filter))
        record("kind_from_catalogue", search(f, m[queries], queries, m, have_all, allowed=kind_filter))
        record("kind_and_gender_from_catalogue", search(f, m[queries], queries, m, have_all, allowed=kind_gender_filter))
        record("brand_known", search(f, m[queries], queries, m, have_all, allowed=brand_filter))
        record("colour_known", search(f, m[queries], queries, m, have_all, allowed=colour_filter))
        record("brand_and_colour_known", search(f, m[queries], queries, m, have_all,
                                                allowed=lambda qp: brand_filter(qp) & colour_filter(qp)))

        mc, have_c = main_matrix(work, key, "crop", f.n)
        if mc is not None:
            mc[~have_c] = m[~have_c]
            record("crop_query_and_gallery", search(f, mc[queries], queries, mc, have_all))
            record("crop_query_only", search(f, mc[queries], queries, m, have_all))

        x_ids, x = load_vectors(work, key, "extra", "full")
        xc_ids, xc = load_vectors(work, key, "extra", "crop")
        extra = None
        if x is not None:
            x_prod = np.array([extra_product[i] for i in x_ids])
            extra = (x, x_prod)
            res_multi = search(f, m[queries], queries, m, have_all, extra=extra)
            record("several_images_per_product", res_multi)
            boosts["several_images_note"] = {"products_with_extra_images": int(len(set(x_prod.tolist()))), "extra_images": int(len(x_ids))}
        results["boosts"][key] = boosts

        results["threshold"][key] = {"one_image": threshold_study(f, m, have_all, queries, negatives)}
        if extra is not None:
            results["threshold"][key]["several_images"] = threshold_study(f, m, have_all, queries, negatives, extra=extra)

        # photos that are not the shop's main photo: the stores' own other images of the ground-truth products
        if x is not None:
            results["shopper"][key] = shopper_test(f, products, m, have_all, x_ids, x, xc_ids, xc, extra_product, extra_url,
                                                   crops_extra, out_dir, first=key == results["best_two"][0])

    best = results["best_two"][0]
    res, cls = kept[best]
    picks = list(range(len(queries)))
    rng.shuffle(picks)

    def show(i: int) -> dict:
        p = products[int(i)]
        return {"store": p["store_name"] or p["store"], "title": p["title"], "url": p["url"], "image": p["image"],
                "code": p["identity"], "kind": p["kind"]}

    def example(n: int) -> dict:
        q = int(queries[n])
        tops = []
        for j in range(3):
            g = int(res["top_i"][n, j])
            verdict = ("same" if f.ident[g] == f.ident[q] else "other_colour" if f.model[g] >= 0 and f.model[g] == f.model[q]
                       else "no_code" if f.ident[g] < 0 else "other")
            tops.append({**show(g), "score": round(float(res["top_s"][n, j]), 3), "verdict": verdict})
        return {"query": show(q), "rank_of_right": int(res["rank"][n]), "right": show(int(res["rel_item"][n])),
                "right_score": round(float(res["rel_score"][n]), 3), "top": tops}

    results["examples"] = [example(n) for n in picks[:20]]
    failed = [n for n in picks if res["rank"][n] > 1]
    results["failures"] = [example(n) for n in failed[:40]]
    results["failure_count"] = len(failed)
    pairs = [(int(queries[n]), int(res["rel_item"][n])) for n in picks[:30]]
    results["eyeball_pairs"] = [{"a": show(a), "b": show(b)} for a, b in pairs]
    try:
        from .montage import sheet
        sheet(work, [[("main", str(a)), ("main", str(b))] for a, b in pairs], os.path.join(out_dir, "review", "gt_pairs.jpg"), per_row=5)
        sheet(work, [[("main", str(int(queries[n]))), ("main", str(int(res["rel_item"][n]))), ("main", str(int(res["top_i"][n, 0])))]
                     for n in failed[:30]], os.path.join(out_dir, "review", "failures.jpg"), per_row=3)
    except Exception as exc:                              # noqa: BLE001 — the pictures are only for the reviewer
        print("montage failed:", exc)


def shopper_test(f: Facts, products, m, have, x_ids, x, xc_ids, xc, extra_product, extra_url, crops, out_dir, first: bool) -> dict:
    """Queries are the stores' other images (not the main one). Reported for all of them, split by background, and
    for a fixed set of about sixty that prefers real-life backgrounds (reviewed by eye)."""
    q_prod = np.array([extra_product[i] for i in x_ids])
    scene = np.array([not crops.get(i, {}).get("plain", True) for i in x_ids])
    usable = f.shared[q_prod] & have[q_prod]
    out: dict = {"images": int(usable.sum()), "scene_background": int((usable & scene).sum())}

    def measure(vectors, label):
        strict = search(f, vectors, q_prod, m, have)                       # right = the other store's listing
        lenient = search(f, vectors, q_prod, m, have, own_ok=True)         # right = any listing of the item
        block = {}
        for name, mask in (("all_other_images", usable), ("scene_background", usable & scene), ("plain_background", usable & ~scene)):
            block[name] = {"other_store": by_kind(f, q_prod, strict["rank"], mask & (strict["rank"] > 0)),
                           "any_store": by_kind(f, q_prod, lenient["rank"], mask & (lenient["rank"] > 0))}
        out[label] = block
        return strict, lenient

    strict, lenient = measure(x, "full_image")
    if xc is not None and xc_ids == x_ids:
        measure(xc, "cropped_query")

    # the fixed set of about sixty: scenes first, one per product, spread over stores and kinds
    rng = random.Random(11)
    candidates = [n for n in range(len(x_ids)) if usable[n]]
    rng.shuffle(candidates)
    candidates.sort(key=lambda n: (not scene[n],))
    chosen, used, per_group = [], set(), {}
    for limit in (4, 8, 99):
        for n in candidates:
            p = int(q_prod[n])
            group = (products[p]["store"], products[p]["kind"])
            if p in used or per_group.get(group, 0) >= limit or len(chosen) >= 60:
                continue
            used.add(p)
            per_group[group] = per_group.get(group, 0) + 1
            chosen.append(n)
    mask = np.zeros(len(x_ids), bool)
    mask[chosen] = True
    out["sixty"] = {"count": len(chosen), "scene_background": int(scene[chosen].sum()) if chosen else 0,
                    "other_store": by_kind(f, q_prod, strict["rank"], mask & (strict["rank"] > 0)),
                    "any_store": by_kind(f, q_prod, lenient["rank"], mask & (lenient["rank"] > 0)),
                    "items": [{"n": k + 1, "image": extra_url[x_ids[n]], "product": products[int(q_prod[n])]["url"],
                               "title": products[int(q_prod[n])]["title"], "kind": products[int(q_prod[n])]["kind"],
                               "store": products[int(q_prod[n])]["store"], "scene": bool(scene[n]),
                               "rank_other_store": int(strict["rank"][n]), "rank_any_store": int(lenient["rank"][n]),
                               "first_result": products[int(lenient["top_i"][n, 0])]["url"],
                               "first_score": round(float(lenient["top_s"][n, 0]), 3)} for k, n in enumerate(chosen)]}
    if first:
        try:
            from .montage import sheet
            sheet(WORK[0],
                  [[("extra", x_ids[n]), ("main", str(int(lenient["top_i"][n, 0])))] for n in chosen],
                  os.path.join(out_dir, "review", "shopper.jpg"), per_row=5)
        except Exception as exc:                          # noqa: BLE001
            print("montage failed:", exc)
    return out


WORK = [""]


# ── Hebrew tables ─────────────────────────────────────────────────────────────────────────────────────────────────

KIND_HE = {"all": "הכול", "shoes": "נעליים", "clothing": "ביגוד", "other": "אחר (תיקים, אביזרים, ציוד)"}
VERDICT_HE = {"same": "✓ אותו פריט", "other_colour": "≈ אותו דגם, צבע אחר", "other": "✗ פריט אחר", "no_code": "? בלי מק\"ט יצרן"}


def write_tables(out_dir: str, r: dict) -> None:
    t: list[str] = []
    gt = r["ground_truth"]
    t.append("## אמת מידה (ground truth)\n")
    t.append(f"שאילתות: {gt['queries']} · קודי יצרן משותפים: {gt['identities']} · זוגות בין חנויות: {gt['pairs']} · מוצרים בגלריה: {gt['gallery']}\n")
    t.append(md_table(["סוג", "שאילתות"], [[KIND_HE[k], gt["by_kind"][k]] for k in KINDS]))
    t.append(md_table(["חנות", "שאילתות"], sorted(gt["by_store"].items(), key=lambda x: -x[1])))
    t.append(md_table(["מותג", "שאילתות"], sorted(gt["by_brand"].items(), key=lambda x: -x[1])[:15]))

    t.append("## דיוק לפי מודל (תמונת חנות א' → אותו פריט בחנות ב')\n")
    for kind in ("all", "shoes", "clothing", "other"):
        rows = []
        for key, e in r["models"].items():
            c = e["recall"][kind]
            d = e["recall_different_photo"][kind]
            fr = e["first_result"][kind]
            rows.append([key, c["n"], pct(c["r1"]), f"{pct(c['r1_ci'][0])}–{pct(c['r1_ci'][1])}", pct(c["r3"]), pct(c["r10"]),
                         f"{d['n']}: {pct(d['r1'])}", pct(fr["same_model_other_colour"] / fr["n"]) if fr["n"] else "—"])
        t.append(f"### {KIND_HE[kind]}\n")
        t.append(md_table(["מודל", "שאילתות", "ראשון", "טווח 95%", "ב-3 הראשונים", "ב-10 הראשונים", "כשהצילום שונה (מספר: ראשון)",
                           "ראשון = אותו דגם בצבע אחר"], rows))

    t.append("## מהירות וזיכרון (נמדד על שרת ההרצה של GitHub)\n")
    rows = []
    for key, e in r["models"].items():
        b = e.get("bench", {})
        lic = (r.get("licences") or {}).get(key, {})
        rows.append([key, MODELS[key]["family"], lic.get("license", "?"), e["dimensions"], b.get("parameters_millions", "?"),
                     b.get("seconds_per_image_2_threads", "?"), b.get("seconds_per_image_1_threads", "?"),
                     b.get("rss_loaded_mb", "?"), b.get("rss_peak_mb", "?")])
    t.append(md_table(["מודל", "משפחה", "רישיון", "ממדים", "פרמטרים (מיליונים)", "שניות לתמונה, 2 ליבות", "שניות לתמונה, ליבה 1",
                       "זיכרון אחרי טעינה (MB)", "שיא זיכרון (MB)"], rows))
    cpus = {e.get("bench", {}).get("cpu") for e in r["models"].values()} - {None}
    t.append(f"מעבדים: {', '.join(sorted(cpus))}\n")

    t.append("## דחיסה: גודל ל-400,000 מוצרים ומחיר בדיוק (ראשון / ב-10 הראשונים, כל השאילתות)\n")
    names = list(next(iter(r["models"].values()))["compression"])
    rows = []
    for key, e in r["models"].items():
        for name in names:
            c = e["compression"].get(name)
            if c:
                rows.append([key, name, c["bytes_per_product"], c["mb_for_400k"], pct(c["recall"]["all"]["r1"]), pct(c["recall"]["all"]["r10"]),
                             pct(c["recall"]["shoes"]["r1"]), pct(c["recall"]["clothing"]["r1"])])
    t.append(md_table(["מודל", "דחיסה", "בתים למוצר", "MB ל-400 אלף", "ראשון", "ב-10", "ראשון נעליים", "ראשון ביגוד"], rows))

    if r.get("boosts"):
        t.append("## מה מעלה דיוק (שני המודלים הטובים)\n")
        for key, b in r["boosts"].items():
            rows = []
            for name, v in b.items():
                if isinstance(v, dict) and "all" in v:
                    rows.append([name, v["all"]["n"], pct(v["all"]["r1"]), pct(v["all"]["r3"]), pct(v["all"]["r10"]),
                                 f"{v['shoes']['n']}: {pct(v['shoes']['r1'])}", f"{v['clothing']['n']}: {pct(v['clothing']['r1'])}"])
            t.append(f"### {key}\n")
            t.append(md_table(["ניסוי", "שאילתות", "ראשון", "ב-3", "ב-10", "נעליים (מספר: ראשון)", "ביגוד (מספר: ראשון)"], rows))
            t.append(f"זיהוי סוג המוצר לפי השכנים הקרובים: {pct(b.get('kind_recognised_correctly'))} · {json.dumps(b.get('several_images_note', {}))}\n")

    if r.get("threshold"):
        t.append("## סף \"זה הדגם\"\n")
        for key, variants in r["threshold"].items():
            for variant, study in variants.items():
                t.append(f"### {key} · {variant} · חיוביות {study['positives']} · שליליות {study['negatives']}\n")
                rows = []
                for scope in ("all", "shoes", "clothing", "other"):
                    block = study.get(scope) or {}
                    for target in ("0.95", "0.98"):
                        b = block.get(target)
                        if not b:
                            rows.append([KIND_HE[scope], target, "אין מספיק נתונים / אין סף", "", "", "", "", "", ""])
                            continue
                        h, rule = b["held_out"], b["rule"]
                        rows.append([KIND_HE[scope], target, f"ציון ≥ {rule['t']}, פער ≥ {rule['g']}", h["judged"], pct(h["precision"]),
                                     f"{pct(h['precision_ci'][0])}–{pct(h['precision_ci'][1])}", pct(h["coverage"]),
                                     f"{h['wrong_other_colour']} / {h['wrong_other_item']}", h["unjudged_no_code"]])
                    u = block.get("unsure")
                    if u:
                        rows.append([KIND_HE[scope], "לא בטוח", f"{u['positives_not_accepted']} שאילתות", "", "", "",
                                     f"ב-3: {pct(u['right_in_top3'])} · ב-4: {pct(u['right_in_top4'])}", "", ""])
                t.append(md_table(["סוג", "יעד", "כלל", "התקבלו (חצי הבדיקה)", "צדק", "טווח 95%", "כיסוי מההתאמות האמיתיות",
                                   "טעויות: צבע אחר / פריט אחר", "בלי מק\"ט (לא נשפט)"], rows))
                rows = [[band, b["n"], pct(b["same_item"] / b["n"]), pct(b["same_model"] / b["n"]), pct(b["same_brand_kind"] / b["n"]),
                         pct(b["no_code"] / b["n"])] for band, b in study["bands"].items() if b["n"] >= 10]
                t.append(md_table(["ציון (מ-)", "תוצאות", "אותו פריט", "אותו דגם (כל צבע)", "אותו מותג וסוג", "בלי מק\"ט"], rows))

    if r.get("shopper"):
        t.append("## תמונות שאינן תמונת החנות הראשית\n")
        for key, s in r["shopper"].items():
            t.append(f"### {key} · {s['images']} תמונות, מהן {s['scene_background']} עם רקע אמיתי\n")
            rows = []
            for label in ("full_image", "cropped_query"):
                for group, block in (s.get(label) or {}).items():
                    for target in ("other_store", "any_store"):
                        for kind in ("all", "shoes", "clothing"):
                            c = block[target][kind]
                            if c["n"]:
                                rows.append([label, group, target, KIND_HE[kind], c["n"], pct(c["r1"]),
                                             f"{pct(c['r1_ci'][0])}–{pct(c['r1_ci'][1])}", pct(c["r3"]), pct(c["r10"])])
            for target in ("other_store", "any_store"):
                for kind in ("all", "shoes", "clothing"):
                    c = s["sixty"][target][kind]
                    if c["n"]:
                        rows.append(["full_image", "sixty", target, KIND_HE[kind], c["n"], pct(c["r1"]),
                                     f"{pct(c['r1_ci'][0])}–{pct(c['r1_ci'][1])}", pct(c["r3"]), pct(c["r10"])])
            t.append(md_table(["תמונה", "קבוצה", "מה נחשב נכון", "סוג", "שאילתות", "ראשון", "טווח 95%", "ב-3", "ב-10"], rows))

    def link(x: dict) -> str:
        title = (x["title"] or "").replace("|", "/").replace("[", "(").replace("]", ")")[:70]
        return f"[{x['store']}: {title}]({x['url']})"

    for name, heading in (("examples", "## עשרים שאילתות לדוגמה"), ("failures", "## כישלונות")):
        if r.get(name):
            t.append(heading + "\n")
            for n, e in enumerate(r[name], 1):
                t.append(f"{n}. שאילתה: {link(e['query'])} · [תמונה]({e['query']['image']}) · מק\"ט `{e['query']['code']}` · "
                         f"הפריט הנכון הגיע למקום {e['rank_of_right']} (ציון {e['right_score']}): {link(e['right'])}")
                for j, top in enumerate(e["top"], 1):
                    t.append(f"   - {j}) {top['score']} · {VERDICT_HE[top['verdict']]} · {link(top)}")
            t.append("")
    with open(os.path.join(out_dir, "tables.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(t))


if __name__ == "__main__":
    WORK[0] = sys.argv[1]
    run(sys.argv[1], sys.argv[2], sys.argv[3])
