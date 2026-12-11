"""The serving side of search-by-photo: holds the model and the vectors files, answers one photo at a time.

Nothing about the shopper's photo is kept: it is decoded, fingerprinted and dropped inside `search`; no file is
written and nothing of it is logged.

Data comes from IMAGE_SEARCH_DATA: a folder, or the address of a folder (default: the GitHub release the ingest
workflow publishes to). `manifest.json` there names the vectors files and the model, each with its SHA-256; a file
is downloaded once into IMAGE_SEARCH_CACHE and again only when its hash changes.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from typing import Callable, Dict, List, Optional

import numpy as np

from . import config, ocr, store
from .encoder import Encoder, load_card, open_image
from .engine import Engine, collapse, recognised_kind

REFRESH_SECONDS = 15 * 60
MAX_WAITING = 4
MAX_OFFERS = 6
_WORD = re.compile(r"[\w֐-׿]+")


class Busy(Exception):
    pass


class NotReady(Exception):
    pass


class BadImage(Exception):
    pass


def _rss_mb() -> Optional[int]:
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None


class Service:
    def __init__(self, source: str = "", cache: str = "", threads: int = 2,
                 lookup: Optional[Callable[[str, str], Optional[dict]]] = None,
                 encoder_factory: Optional[Callable[[str, dict, int], object]] = None, read_text: Optional[Callable] = None):
        self.source = (source or config.RELEASE_URL).rstrip("/")
        self.cache = cache or os.path.join(tempfile.gettempdir(), "image_search")
        self.threads = threads
        self._lookup = lookup
        self._encoder_factory = encoder_factory or (lambda path, card, n: Encoder(path, card, n))
        self.engines: Dict[str, Engine] = {}
        self.encoders: Dict[str, object] = {}
        self._hashes: Dict[str, str] = {}
        self.labels: Dict[str, dict] = {}
        self._read_text = read_text                        # None: no text is read from the photo
        self._codes: Dict[str, dict] = {}
        self.status = "off"
        self.error: Optional[str] = None
        self.loaded_at: Optional[str] = None
        self.checked_at: Optional[str] = None
        self.searches = 0
        self._model_lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._waiting = 0
        self._thread: Optional[threading.Thread] = None

    # ── data ──────────────────────────────────────────────────────────────────────────────────────────────────
    def _local(self, name: str, sha: Optional[str] = None) -> str:
        if not self.source.startswith(("http://", "https://")):
            return os.path.join(self.source, name)
        path = os.path.join(self.cache, name)
        if sha and os.path.exists(path) and store.sha256(path) == sha:
            return path
        import httpx
        os.makedirs(self.cache, exist_ok=True)
        tmp = path + ".part"
        with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=600)) as client:
            with client.stream("GET", f"{self.source}/{name}") as r:
                r.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_bytes(1 << 20):
                        fh.write(chunk)
        if sha and store.sha256(tmp) != sha:
            os.remove(tmp)
            raise ValueError(f"{name}: the downloaded file does not match its SHA-256")
        os.replace(tmp, path)
        return path

    def load(self) -> None:
        """Read the manifest and bring in whatever changed. The engines already loaded keep answering meanwhile."""
        with self._load_lock:
            if self.status == "off":
                self.status = "loading"
            self.checked_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            try:
                with open(self._local("manifest.json"), encoding="utf-8") as fh:
                    manifest = json.load(fh)
                engines = dict(self.engines)
                only = {e.strip() for e in os.environ.get("IMAGE_SEARCH_ENGINES", "").split(",") if e.strip()}
                for name, entry in sorted(manifest.get("files", {}).items()):
                    if only and entry.get("engine") not in only:
                        continue        # IMAGE_SEARCH_ENGINES=fashion: load that index only (less memory)
                    version = entry["model"]
                    if version not in self.encoders:
                        model = manifest["models"][version]
                        card = load_card(self._local(model["card"]))
                        self.encoders[version] = self._encoder_factory(self._local(model["onnx"], card.get("sha256")), card, self.threads)
                    if self._hashes.get(name) != entry["sha256"]:
                        engines[entry["engine"]] = Engine(entry["engine"], store.load(self._local(name, entry["sha256"])))
                        self._hashes[name] = entry["sha256"]
                if manifest.get("labels"):
                    with open(self._local(manifest["labels"]["file"], manifest["labels"].get("sha256")), encoding="utf-8") as fh:
                        self.labels = json.load(fh)
                self._codes = {n: ocr.code_table(e.f.groups) for n, e in engines.items()} if self._read_text else {}
                self.engines = engines
                self.status = "ready" if engines else "empty"
                self.error = None
                self.loaded_at = self.checked_at
            except Exception as exc:                       # noqa: BLE001 — reported in /image/health, retried at the next check
                self.error = f"{type(exc).__name__}: {exc}"[:300]
                if not self.engines:
                    self.status = "error"

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="image-search", daemon=True)
            self._thread.start()

    def _run(self) -> None:
        while True:
            self.load()
            time.sleep(REFRESH_SECONDS if self.engines else 60)

    def health(self) -> dict:
        return {"status": self.status, "error": self.error, "loaded_at": self.loaded_at, "checked_at": self.checked_at,
                "source": self.source, "threads": self.threads, "searches": self.searches, "memory_mb": _rss_mb(),
                "engines": {n: {"products": e.f.products, "images": e.f.rows, "model": e.f.meta.get("model"),
                                "written": e.f.meta.get("written")} for n, e in sorted(self.engines.items())},
                "reads_text": self._read_text is not None, "labels": config.LABELS,
                "categories_with_found": {n: sorted(k for k, v in kinds.items() if "found" in v) for n, kinds in self.labels.items()},
                "categories_with_high": {n: sorted(k for k, v in kinds.items() if "high" in v and "found" not in v) for n, kinds in self.labels.items()}}

    # ── search ────────────────────────────────────────────────────────────────────────────────────────────────
    def lookup(self, store_key: str, sku: str) -> Optional[dict]:
        if self._lookup is None:
            from catalog import index
            self._lookup = index.get
        try:
            return self._lookup(store_key, sku)
        except Exception:                                  # noqa: BLE001 — one unreadable product must not fail the answer
            return None

    def _encode(self, version: str, image, box) -> np.ndarray:
        if self._waiting >= MAX_WAITING:
            raise Busy()
        self._waiting += 1
        try:
            with self._model_lock:                         # one photo at a time: the text search keeps its share of the CPU
                return self.encoders[version].encode([image], [box] if box else None)[0]
        finally:
            self._waiting -= 1

    def search(self, raw: bytes, vertical: str = "", hint: str = "", box=None) -> dict:
        if not self.engines:
            raise NotReady()
        started = time.perf_counter()
        try:
            image = open_image(raw)
        except Exception as exc:                           # noqa: BLE001 — not a picture, or one PIL cannot read
            raise BadImage() from exc
        decoded = time.perf_counter()
        wanted = config.engine_of(vertical)
        names = [wanted] if wanted in self.engines else sorted(self.engines)
        vectors: Dict[str, np.ndarray] = {}
        best = None
        for name in names:
            engine = self.engines[name]
            version = engine.f.meta["model"]
            if version not in vectors:
                vectors[version] = self._encode(version, image, box)
            hits = engine.search(vectors[version], top=40)
            if hits and (best is None or hits[0][1] > best[1][0][1]):
                best = (engine, hits)
        encoded = time.perf_counter()
        if best is None:
            return self._answer(names[0], "", [], started, decoded, encoded, encoded)
        engine, hits = best
        kind = recognised_kind(engine, hits)
        if kind:
            hits = [h for h in hits if engine.kind(h[0]) == kind]
        coded: List[int] = []
        if self._read_text is not None:                    # a code printed on the item or its box, when one is visible
            try:
                groups = ocr.codes_in(self._read_text(image), self._codes.get(engine.name, {}))
                coded = [p for g in groups[:3] for p in engine.products_of_group(g) if not kind or engine.kind(p) == kind]
            except Exception:                              # noqa: BLE001 — reading text is a bonus, never a failure
                coded = []
        del image
        cards = self._cards(engine, hits, hint, coded)
        return self._answer(engine.name, kind, cards, started, decoded, encoded, time.perf_counter())

    def label_of(self, engine: Engine, product: int, score: float) -> str:
        kind = engine.kind(product)
        if kind in config.SIMILAR_ONLY.get(engine.name, ()):
            return "similar"
        rules = (self.labels.get(engine.name) or {}).get(kind) or {}
        if "found" in rules and score >= rules["found"]:
            return "found"
        return "high" if "high" in rules and score >= rules["high"] else "similar"

    def _cards(self, engine: Engine, hits, hint: str, coded: Optional[List[int]] = None) -> List[dict]:
        coded_set = set(coded or [])
        if coded_set:                                      # the product whose code was read in the photo leads, whatever its picture scored
            scores = dict(hits)
            hits = [(p, scores.get(p, 0.0)) for p in coded or []] + [h for h in hits if h[0] not in coded_set]
        words = [w.lower() for w in _WORD.findall(hint or "")][:6]
        built: List[dict] = []
        for members, score in collapse(engine, hits)[: 24 if words else 12]:
            first = engine.f.key(members[0])
            offers = []
            for p in members[:12]:
                row = self.lookup(*engine.f.key(p))
                if row and row.get("price"):
                    offers.append(row)
            if not offers:
                continue
            seen = next((o for o in offers if (o["store"], o["sku"]) == first), None)
            if seen and engine.name != "fashion":          # a model code read from a title: keep only offers near the price of the item seen
                offers = [o for o in offers if 0.5 <= o["price"] / seen["price"] <= 2.0]
            offers.sort(key=lambda o: (o.get("condition") is not None, o["price"]))
            top = offers[0]
            label = self.label_of(engine, members[0], score)
            if coded_set & set(members) and label == "similar" and engine.kind(members[0]) not in config.SIMILAR_ONLY.get(engine.name, ()):
                label = "high"
            text = " ".join(str(o.get(k) or "") for o in offers for k in ("title", "brand")).lower()
            others = [self._offer(o) for o in offers[1:MAX_OFFERS]]
            built.append({
                "label": config.LABELS[label], "label_key": label, "code_seen_in_photo": bool(coded_set & set(members)) or None,
                **self._offer(top), "image": top.get("image"), "brand": top.get("brand") or None,
                "condition_text": top.get("condition_label"),
                "stores_count": len(offers) if len(offers) > 1 else None, "other_offers": others or None,
                "comparison_text": f"הזול ביותר מתוך {len(offers)} חנויות לפי מחיר המוצר" if len(offers) > 1 else None,
                "_hint": bool(words) and all(w in text for w in words)})
        if words and any(c["_hint"] for c in built):       # what the shopper typed goes first; the picture still decides the rest
            built.sort(key=lambda c: not c["_hint"])
        for card in built:
            del card["_hint"]
        return built[: config.MAX_RESULTS]

    @staticmethod
    def _offer(row: dict) -> dict:
        return {"nexus_id": f"catalog_{row['store']}_{row['sku']}", "site": row["store"], "provider_name": row.get("store_name") or row["store"],
                "title": row.get("title"), "price": row.get("price_text"), "price_value": row.get("price"), "url": row.get("url")}

    def _answer(self, engine: str, kind: str, cards: List[dict], started, decoded, encoded, done) -> dict:
        self.searches += 1
        keys = [c["label_key"] for c in cards]
        mode = "found" if keys[:1] == ["found"] else "candidates" if "high" in keys or "found" in keys else "similar"
        return {"status": "ok", "vertical": engine, "kind": kind or None, "mode": mode,
                "heading": {"found": "מצאנו את המוצר שבתמונה", "candidates": "אלה המועמדים הקרובים ביותר לתמונה",
                            "similar": "פריטים דומים לתמונה"}[mode],
                "message": None if cards else "לא מצאנו בקטלוג פריט שדומה לתמונה. נסו לצלם את המוצר לבדו, על רקע פשוט.",
                "results": cards,
                "took_ms": {"decode": round(1000 * (decoded - started)), "fingerprint_and_search": round(1000 * (encoded - decoded)),
                            "cards": round(1000 * (done - encoded)), "total": round(1000 * (done - started))}}
