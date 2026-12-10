"""The vectors file of one engine: every fingerprinted product (store + sku, kind, style-code group) and its rows
(one per image, 128 bytes). A plain .npz without pickles; a file of a million rows loads in about a second.

    products   store, sku, kind, group (-1: no style / model code), hash of the main image's address
    rows       int8 fingerprint, the product it belongs to
    basis      what turns the model's 768 numbers into the stored 128 (kept in the file, so it is self-contained)
    failed     images that could not be fetched: store + sku, address hash, how many times it was tried
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Dict, List, Optional

import numpy as np

SEP = "\x00"
FORMAT = 1


def url_hash(url: str) -> int:
    return int.from_bytes(hashlib.blake2b((url or "").strip().encode("utf-8"), digest_size=8).digest(), "little")


def _text(items: List[str]) -> np.ndarray:
    return np.frombuffer(SEP.join(items).encode("utf-8"), np.uint8)


def _untext(a: np.ndarray, n: int) -> List[str]:
    return a.tobytes().decode("utf-8").split(SEP) if n else []


class VectorFile:
    def __init__(self) -> None:
        self.meta: dict = {}
        self.stores: List[str] = []
        self.kinds: List[str] = []
        self.groups: List[str] = []
        self.p_store = np.zeros(0, np.uint16)
        self.p_sku: List[str] = []
        self.p_kind = np.zeros(0, np.uint16)
        self.p_group = np.zeros(0, np.int32)
        self.p_hash = np.zeros(0, np.uint64)
        self.r_vec = np.zeros((0, 1), np.int8)
        self.r_prod = np.zeros(0, np.int32)
        self.basis: Optional[dict] = None
        self.failed: Dict[str, List[int]] = {}             # "store\x00sku" -> [address hash, attempts]

    @property
    def products(self) -> int:
        return len(self.p_sku)

    @property
    def rows(self) -> int:
        return int(len(self.r_prod))

    def key(self, p: int) -> tuple:
        return self.stores[int(self.p_store[p])], self.p_sku[p]


def save(path: str, f: VectorFile) -> None:
    meta = dict(f.meta, format=FORMAT, products=f.products, rows=f.rows, written=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()))
    failed = sorted(f.failed)
    tmp = path + ".tmp.npz"
    np.savez(
        tmp, meta=_text([json.dumps(meta, ensure_ascii=False)]),
        stores=_text(f.stores), n_stores=np.int64(len(f.stores)), kinds=_text(f.kinds), n_kinds=np.int64(len(f.kinds)),
        groups=_text(f.groups), n_groups=np.int64(len(f.groups)),
        p_store=f.p_store.astype(np.uint16), p_sku=_text(f.p_sku), p_kind=f.p_kind.astype(np.uint16),
        p_group=f.p_group.astype(np.int32), p_hash=f.p_hash.astype(np.uint64),
        r_vec=f.r_vec.astype(np.int8), r_prod=f.r_prod.astype(np.int32),
        b_mean=f.basis["mean"], b_axes=f.basis["axes"], b_scale=np.float32(f.basis["scale"]), b_fitted_on=np.int64(f.basis.get("fitted_on", 0)),
        f_key=_text(failed), n_failed=np.int64(len(failed)),
        f_hash=np.array([f.failed[k][0] for k in failed], np.uint64), f_count=np.array([f.failed[k][1] for k in failed], np.uint8))
    os.replace(tmp, path)


def load(path: str) -> VectorFile:
    f = VectorFile()
    with np.load(path, allow_pickle=False) as z:
        f.meta = json.loads(z["meta"].tobytes().decode("utf-8"))
        if f.meta.get("format") != FORMAT:
            raise ValueError(f"vectors file format {f.meta.get('format')} is not {FORMAT}")
        f.stores = _untext(z["stores"], int(z["n_stores"]))
        f.kinds = _untext(z["kinds"], int(z["n_kinds"]))
        f.groups = _untext(z["groups"], int(z["n_groups"]))
        f.p_store, f.p_kind, f.p_group, f.p_hash = z["p_store"], z["p_kind"], z["p_group"], z["p_hash"]
        f.p_sku = _untext(z["p_sku"], len(f.p_store))
        f.r_vec, f.r_prod = z["r_vec"], z["r_prod"]
        f.basis = {"mean": z["b_mean"], "axes": z["b_axes"], "scale": np.float32(z["b_scale"]), "fitted_on": int(z["b_fitted_on"])}
        keys = _untext(z["f_key"], int(z["n_failed"]))
        f.failed = {k: [int(h), int(c)] for k, h, c in zip(keys, z["f_hash"], z["f_count"])}
    if len(f.p_sku) != len(f.p_store) or (f.rows and int(f.r_prod.max()) >= f.products):
        raise ValueError("vectors file is inconsistent")
    return f


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def product_key(store: str, sku: str) -> str:
    return f"{store}\x01{sku}"
