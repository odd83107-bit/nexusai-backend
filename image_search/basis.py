"""768 dimensions -> 128, one byte each. The basis is fitted once per model and then frozen, so a fingerprint made
today and one made next month are comparable."""
from __future__ import annotations

import numpy as np


def normalise(m: np.ndarray) -> np.ndarray:
    return m / np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9)


def fit(sample: np.ndarray, dim: int) -> dict:
    sample = sample.astype(np.float32)
    mean = sample.mean(axis=0)
    cov = np.cov((sample - mean).T.astype(np.float64))
    _, vectors = np.linalg.eigh(cov)
    axes = np.ascontiguousarray(vectors[:, ::-1][:, :dim].T.astype(np.float32))        # dim x 768
    reduced = normalise((sample - mean) @ axes.T)
    scale = 127.0 / max(float(np.quantile(np.abs(reduced), 0.9995)), 1e-9)
    return {"mean": mean.astype(np.float32), "axes": axes, "scale": np.float32(scale), "fitted_on": int(len(sample))}


def project(vectors: np.ndarray, basis: dict) -> np.ndarray:
    return normalise((vectors.astype(np.float32) - basis["mean"]) @ basis["axes"].T).astype(np.float32)


def pack(reduced: np.ndarray, basis: dict) -> np.ndarray:
    return np.clip(np.round(reduced * float(basis["scale"])), -127, 127).astype(np.int8)


def save(path: str, basis: dict) -> None:
    np.savez(path, mean=basis["mean"], axes=basis["axes"], scale=np.float32(basis["scale"]), fitted_on=np.int64(basis.get("fitted_on", 0)))


def load(path: str) -> dict:
    with np.load(path) as z:
        return {"mean": z["mean"], "axes": z["axes"], "scale": np.float32(z["scale"]), "fitted_on": int(z["fitted_on"])}
