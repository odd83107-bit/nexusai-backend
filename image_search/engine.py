"""Exact search over one vectors file: the shopper's fingerprint against every row, best row per product."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from . import basis as basis_mod
from .store import VectorFile

CHUNK = 65536


class Engine:
    def __init__(self, name: str, f: VectorFile):
        self.name = name
        self.f = f
        norms = np.empty(f.rows, np.float32)
        for start in range(0, f.rows, CHUNK):
            norms[start:start + CHUNK] = np.linalg.norm(f.r_vec[start:start + CHUNK].astype(np.float32), axis=1)
        self.inverse_norm = 1.0 / np.maximum(norms, 1e-9)
        order = np.argsort(f.p_group, kind="stable")
        groups = f.p_group[order]
        starts = np.flatnonzero(np.r_[True, groups[1:] != groups[:-1]]) if len(groups) else np.zeros(0, np.int64)
        ends = np.r_[starts[1:], len(groups)] if len(groups) else starts
        self._members: Dict[int, np.ndarray] = {int(groups[a]): order[a:b] for a, b in zip(starts, ends) if groups[a] >= 0 and b - a > 1}

    def products_of_group(self, group: int) -> List[int]:
        return [int(p) for p in np.flatnonzero(self.f.p_group == group)]

    def members(self, product: int) -> List[int]:
        """Every product with the same style / model code, the product itself included."""
        group = int(self.f.p_group[product])
        return [int(p) for p in self._members.get(group, [product])]

    def kind(self, product: int) -> str:
        return self.f.kinds[int(self.f.p_kind[product])] if self.f.kinds else ""

    def reduce(self, vector: np.ndarray) -> np.ndarray:
        return basis_mod.project(vector.reshape(1, -1), self.f.basis)[0]

    def scores(self, reduced: np.ndarray) -> np.ndarray:
        f = self.f
        out = np.empty(f.rows, np.float32)
        for start in range(0, f.rows, CHUNK):
            out[start:start + CHUNK] = f.r_vec[start:start + CHUNK].astype(np.float32) @ reduced
        out *= self.inverse_norm
        return out

    def search(self, vector: np.ndarray, top: int = 40, skip: Optional[np.ndarray] = None) -> List[Tuple[int, float]]:
        """[(product, score)] best first, one entry per product. `vector` is the model's full fingerprint.
        `skip`: a boolean mask over products that must not be returned (used by the measurements)."""
        return self.search_reduced(self.reduce(vector), top, skip) if self.f.rows else []

    def search_reduced(self, reduced: np.ndarray, top: int = 40, skip: Optional[np.ndarray] = None) -> List[Tuple[int, float]]:
        scores = self.scores(reduced)
        if skip is not None:
            scores[skip[self.f.r_prod]] = -9.0
        take = min(len(scores), max(top * 6, 200))
        part = np.argpartition(-scores, take - 1)[:take]
        part = part[np.argsort(-scores[part])]
        out: List[Tuple[int, float]] = []
        seen = set()
        for row in part:
            product = int(self.f.r_prod[row])
            if product not in seen and scores[row] > -8.0:
                seen.add(product)
                out.append((product, float(scores[row])))
                if len(out) >= top:
                    break
        return out


def recognised_kind(engine: Engine, hits: List[Tuple[int, float]], strong: int = 7) -> str:
    """The kind most of the ten nearest products share, when at least `strong` of them agree; otherwise ""."""
    kinds = [engine.kind(p) for p, _ in hits[:10]]
    if len(kinds) < 10:
        return ""
    best = max(set(kinds), key=kinds.count)
    return best if best and kinds.count(best) >= strong else ""


def collapse(engine: Engine, hits: List[Tuple[int, float]]) -> List[Tuple[List[int], float]]:
    """One entry per style / model code: [(products of that code, the best score)], best first."""
    out: List[Tuple[List[int], float]] = []
    seen = set()
    for product, score in hits:
        if product in seen:
            continue
        members = engine.members(product)
        seen.update(members)
        out.append(([product] + [m for m in members if m != product], score))
    return out
