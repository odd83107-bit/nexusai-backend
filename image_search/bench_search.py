"""Step 7: how long an exact search over 400,000 fingerprints takes, and what it holds in memory.

    OMP_NUM_THREADS=2 python -m image_search.bench_search <work dir> <model key> <out.json>

The real fingerprints of the sample are repeated with a little noise up to 400,000 rows; a search is one matrix
product and a top-10 selection. Measured for each storage format the report compares.
"""
from __future__ import annotations

import json
import os
import resource
import sys
import time

import numpy as np

from .evaluate import load_vectors, normalise, pca_basis, to_int8

N = 400_000


def main(argv: list[str]) -> int:
    work, key, out_path = argv[0], argv[1], argv[2]
    _, real = load_vectors(work, key, "main", "full")
    rng = np.random.default_rng(3)
    mean, basis = pca_basis(real, np.ones(len(real), bool))
    out = {"model": key, "rows": N, "threads": os.environ.get("OMP_NUM_THREADS", "all"), "formats": {}}

    def grow(matrix: np.ndarray) -> np.ndarray:
        reps = N // len(matrix) + 1
        big = np.concatenate([matrix] * reps)[:N]
        big = big + rng.normal(0, 0.02, big.shape).astype(np.float32)
        return normalise(big).astype(np.float32)

    def timed(search, queries) -> float:
        took = []
        for q in queries:
            t = time.perf_counter()
            search(q)
            took.append(time.perf_counter() - t)
        return round(1000 * float(np.median(took[2:])), 1)

    variants = {"float32": real}
    for k in (256, 128):
        if k < real.shape[1]:
            variants[f"pca{k}"] = normalise((real - mean) @ basis[:, :k])
    for name, matrix in variants.items():
        big = grow(matrix)
        queries = big[rng.integers(0, N, 22)] + 0
        d = big.shape[1]

        def top(scores):
            part = np.argpartition(-scores, 10)[:10]
            return part[np.argsort(-scores[part])]

        out["formats"][f"{name}, held as float32"] = {"dimensions": d, "memory_mb": round(big.nbytes / 2**20),
                                                    "ms_per_search": timed(lambda q: top(big @ q), queries)}
        half = big.astype(np.float16)

        def search_half(q, half=half):
            scores = np.empty(N, np.float32)
            for start in range(0, N, 50_000):
                scores[start:start + 50_000] = half[start:start + 50_000].astype(np.float32) @ q
            return top(scores)
        out["formats"][f"{name}, held as float16"] = {"dimensions": d, "memory_mb": round(half.nbytes / 2**20),
                                                    "ms_per_search": timed(search_half, queries)}
        small = to_int8(big)

        def search_small(q, small=small):
            scores = np.empty(N, np.float32)
            for start in range(0, N, 50_000):
                scores[start:start + 50_000] = small[start:start + 50_000].astype(np.float32) @ q
            return top(scores)
        out["formats"][f"{name}, held as int8"] = {"dimensions": d, "memory_mb": round(small.nbytes / 2**20),
                                                 "ms_per_search": timed(search_small, queries)}
        del big, half, small
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
