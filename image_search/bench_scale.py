"""Step 8: what the serving side needs at 500,000, 1,000,000 and 2,000,000 products: exact search against an
approximate index, with the memory and the milliseconds of each.

    python -m image_search.bench_scale <work dir> <model key> <out.json>

The real fingerprints of the sample (reduced to 128 dimensions, as the report recommends) are repeated with noise up
to each size, so the numbers are about speed and memory; the accuracy column says how often the approximate index
returns what the exact search returns on this synthetic crowd, not how good the model is.
Searches are timed one query at a time on 2 threads (the size of the serving machine).
"""
from __future__ import annotations

import json
import os
import resource
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import faiss  # noqa: E402
import numpy as np  # noqa: E402

from .evaluate import load_vectors, normalise, pca_basis, to_int8  # noqa: E402

SIZES = (500_000, 1_000_000, 2_000_000)
DIM = 128
QUERIES = 200


def grow(matrix: np.ndarray, n: int, rng) -> np.ndarray:
    out = np.empty((n, matrix.shape[1]), np.float32)
    for start in range(0, n, 100_000):
        stop = min(n, start + 100_000)
        rows = matrix[np.arange(start, stop) % len(matrix)]
        out[start:stop] = normalise(rows + rng.normal(0, 0.02, rows.shape).astype(np.float32))
    return out


def timed(fn, queries) -> tuple[float, float, list]:
    took, results = [], []
    for q in queries:
        t = time.perf_counter()
        results.append(fn(q))
        took.append(time.perf_counter() - t)
    took = np.array(took[5:]) * 1000
    return round(float(np.median(took)), 2), round(float(np.quantile(took, 0.95)), 2), results


def overlap(found: list, truth: list, k: int) -> float:
    return round(float(np.mean([len(set(map(int, f[:k])) & set(map(int, t[:k]))) / k for f, t in zip(found, truth)])), 4)


def main(argv: list[str]) -> int:
    work, key, out_path = argv[0], argv[1], argv[2]
    _, real = load_vectors(work, key, "main", "full")
    mean, basis = pca_basis(real, np.ones(len(real), bool))
    small = normalise((real - mean) @ basis[:, :DIM]).astype(np.float32)
    out = {"model": key, "dimensions": DIM, "real_rows": int(len(real)), "search_threads": 2, "faiss": faiss.__version__,
           "cpu": next((line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")), "?"),
           "cores": os.cpu_count(), "sizes": {}}
    for n in SIZES:
        rng = np.random.default_rng(n)
        big = grow(small, n, rng)
        queries = normalise(big[rng.integers(0, n, QUERIES)] + rng.normal(0, 0.02, (QUERIES, DIM)).astype(np.float32))
        block: dict = {}

        def top(scores):
            part = np.argpartition(-scores, 10)[:10]
            return part[np.argsort(-scores[part])]

        ms, p95, truth = timed(lambda q: top(big @ q), queries)
        block["exact float32"] = {"memory_mb": round(big.nbytes / 2**20), "ms_per_search": ms, "ms_p95": p95}

        packed = to_int8(big)

        def search_int8(q):
            scores = np.empty(n, np.float32)
            for start in range(0, n, 50_000):
                scores[start:start + 50_000] = packed[start:start + 50_000].astype(np.float32) @ q
            return top(scores)
        ms, p95, found = timed(search_int8, queries)
        block["exact int8"] = {"memory_mb": round(packed.nbytes / 2**20), "ms_per_search": ms, "ms_p95": p95,
                               "same_first_as_exact": overlap(found, truth, 1), "same_ten_as_exact": overlap(found, truth, 10)}
        del packed

        def approximate(name: str, index, prepare=None, settings: dict | None = None):
            faiss.omp_set_num_threads(os.cpu_count() or 2)
            t = time.perf_counter()
            if not index.is_trained:
                index.train(big[rng.integers(0, n, min(n, 200_000))])
            index.add(big)
            build = time.perf_counter() - t
            if prepare:
                prepare(index)
            faiss.omp_set_num_threads(2)
            ms, p95, found = timed(lambda q: index.search(q[None, :], 10)[1][0], queries)
            block[name] = {"memory_mb": round(faiss.serialize_index(index).nbytes / 2**20), "build_seconds": round(build, 1),
                           "build_threads": os.cpu_count(), "ms_per_search": ms, "ms_p95": p95,
                           "same_first_as_exact": overlap(found, truth, 1), "same_ten_as_exact": overlap(found, truth, 10),
                           **(settings or {})}
            print(n, name, block[name], flush=True)

        hnsw = faiss.IndexHNSWFlat(DIM, 16, faiss.METRIC_INNER_PRODUCT)
        hnsw.hnsw.efConstruction = 80
        approximate("HNSW float32", hnsw, lambda i: setattr(i.hnsw, "efSearch", 64), {"M": 16, "efConstruction": 80, "efSearch": 64})
        del hnsw
        hnsw8 = faiss.IndexHNSWSQ(DIM, faiss.ScalarQuantizer.QT_8bit, 16, faiss.METRIC_INNER_PRODUCT)
        hnsw8.hnsw.efConstruction = 80
        approximate("HNSW int8", hnsw8, lambda i: setattr(i.hnsw, "efSearch", 64), {"M": 16, "efConstruction": 80, "efSearch": 64})
        del hnsw8
        lists = int(4 * n ** 0.5)
        ivf = faiss.IndexIVFScalarQuantizer(faiss.IndexFlatIP(DIM), DIM, lists, faiss.ScalarQuantizer.QT_8bit, faiss.METRIC_INNER_PRODUCT)
        approximate("IVF int8", ivf, lambda i: setattr(i, "nprobe", 32), {"lists": lists, "nprobe": 32})
        del ivf

        block["peak_rss_mb_so_far"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        out["sizes"][str(n)] = block
        print(n, json.dumps(block, indent=1), flush=True)
        del big
    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
