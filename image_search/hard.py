"""A hard test of search by photo: shopper-like photos of fashion products, before and after cutting the item out.

Runs on a GitHub runner only (it runs two models).

    python -m image_search.hard collect <catalogue.db> <data dir> <folder> [per kind]
    python -m image_search.hard run <data dir> <folder> <parse.onnx> <parse.json> <out.json>

collect: shoes and clothing whose style code is sold in two stores or more. For each, the store's main image and,
where the store's own product JSON lists one, its second image (often the item worn by a model, or in a scene).
Fetched once, politely (one request at a time, 0.4 s apart).

run: every product is searched with photos made harder in eight ways: its second image as it is ("other photo"), and
the main image blurred, dark, tilted, cut off, small in a busy collage, as a phone screenshot, and all of these at
once. Each photo is searched three ways: as it is; cut to the largest item the parsing model finds ("automatic");
cut to the item of the right kind ("shopper picks the item", what the page offers). The product's own store is hidden;
a search is right when another store's listing of the same style code comes back first / among the first five.
"""
from __future__ import annotations

import io
import json
import os
import random
import sqlite3
import sys
import time
from typing import Dict, List
from urllib.parse import urljoin

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from . import config, store
from .encoder import Encoder, load_card, open_image
from .engine import Engine

KINDS = ("shoes", "clothing")
VARIANTS = ("other_photo", "blur", "dark", "tilt", "partial", "busy", "screenshot", "all_at_once")
MODES = ("as_is", "automatic", "shopper_picks")


def _wilson(k: int, n: int) -> List[float]:
    from .labels import wilson
    return wilson(k, n)


def _engine(data: str) -> Engine:
    return Engine("fashion", store.load(os.path.join(data, "vectors-fashion.npz")))


def collect(argv: List[str]) -> int:
    import httpx

    from .common import HEADERS
    from .download import tidy_url
    from .fetch import _same_picture, platforms
    db, data, folder = argv[0], argv[1], argv[2]
    per_kind = int(argv[3]) if len(argv) > 3 else 150
    os.makedirs(folder, exist_ok=True)
    engine = _engine(data)
    f = engine.f
    con = sqlite3.connect(db)
    by_key = {(s, str(k)): (u or "", i or "") for s, k, u, i in con.execute("SELECT store, sku, url, image FROM products")}
    con.close()
    known = platforms()
    listed: List[dict] = []
    got = {k: 0 for k in KINDS}
    per_store: Dict[str, int] = {}
    page_now = [""]
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        def fetch(url: str) -> bytes:
            try:
                r = client.get(urljoin(page_now[0], tidy_url(url)))
            except (httpx.HTTPError, ValueError):
                return b""
            finally:
                time.sleep(0.4)
            return r.content if r.status_code == 200 and len(r.content) > 2000 else b""

        for p in np.random.default_rng(11).permutation(f.products):
            p = int(p)
            kind = engine.kind(p)
            if kind not in KINDS or got[kind] >= per_kind:
                continue
            if all(v >= per_kind for v in got.values()):
                break
            store_key, sku = f.key(p)
            others = {f.key(m)[0] for m in engine.members(p)} - {store_key}
            if not others or per_store.get(store_key, 0) >= 12:
                continue
            page, main = by_key.get((store_key, sku), ("", ""))
            page_now[0] = page
            entry = known.get(store_key) or {}
            if entry.get("platform") == "woocommerce" and entry.get("base_url"):
                address = f"{entry['base_url'].rstrip('/')}/wp-json/wc/store/products/{sku}"
            elif "/products/" in page:
                address = page.split("?")[0].rstrip("/") + ".js"
            else:
                continue
            per_store[store_key] = per_store.get(store_key, 0) + 1
            try:
                r = client.get(urljoin(page, address))
                time.sleep(0.4)
                images = (r.json().get("images") or []) if r.status_code == 200 else []
            except (httpx.HTTPError, ValueError):
                continue
            urls = [u if isinstance(u, str) else (u or {}).get("src") for u in images]
            second = next((u for u in urls if u and not _same_picture(u, main)), "")
            a, b = fetch(main), fetch(second) if second else b""
            if not (a and b):
                continue
            n = len(listed)
            for name, raw in ((f"{n:04d}-main.img", a), (f"{n:04d}-second.img", b)):
                with open(os.path.join(folder, name), "wb") as fh:
                    fh.write(raw)
            listed.append({"n": n, "store": store_key, "sku": sku, "kind": kind})
            got[kind] += 1
    with open(os.path.join(folder, "hard.json"), "w", encoding="utf-8") as fh:
        json.dump(listed, fh, ensure_ascii=False, indent=1)
    print(got)
    return 0


# ── the eight harder photos ─────────────────────────────────────────────────────────────────────────────────────

def _blur(im: Image.Image, rng) -> Image.Image:
    small = im.resize((max(1, im.width // 3), max(1, im.height // 3)), Image.BILINEAR)
    return small.resize(im.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(2))


def _dark(im: Image.Image, rng) -> Image.Image:
    out = ImageEnhance.Brightness(im).enhance(0.35)
    out = ImageEnhance.Color(out).enhance(0.7)
    noise = np.asarray(out, np.float32) + rng.normal(0, 10, (im.height, im.width, 3))
    warm = noise * np.array([1.08, 1.0, 0.85], np.float32)                     # a yellow indoor bulb
    return Image.fromarray(np.clip(warm, 0, 255).astype(np.uint8))


def _tilt(im: Image.Image, rng) -> Image.Image:
    angle = float(rng.choice([-1, 1]) * rng.uniform(15, 25))
    out = im.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(200, 196, 190))
    w, h = out.size
    return out.crop((int(w * 0.08), int(h * 0.08), int(w * 0.92), int(h * 0.92)))


def _partial(im: Image.Image, rng) -> Image.Image:
    w, h = im.size
    side = 0.65
    x0, y0 = rng.uniform(0, 1 - side), rng.uniform(0, 1 - side)
    return im.crop((int(x0 * w), int(y0 * h), int((x0 + side) * w), int((y0 + side) * h)))


def _busy(im: Image.Image, rng, others: List[Image.Image]) -> Image.Image:
    w, h = 640, 640
    canvas = Image.new("RGB", (w, h), (120, 110, 100))
    for k, other in enumerate(others[:4]):                  # other products and scenes all around
        tile = other.copy()
        tile.thumbnail((w // 2, h // 2))
        canvas.paste(tile, ((k % 2) * w // 2, (k // 2) * h // 2))
    draw = ImageDraw.Draw(canvas)
    for _ in range(25):
        x, y = rng.integers(0, w), rng.integers(0, h)
        draw.rectangle((x, y, x + rng.integers(10, 60), y + rng.integers(10, 60)), fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    item = im.copy()
    item.thumbnail((int(w * 0.45), int(h * 0.45)))
    canvas.paste(item, (int(rng.uniform(0, w - item.width)), int(rng.uniform(0, h - item.height))))
    return canvas


def _screenshot(im: Image.Image, rng) -> Image.Image:
    item = im.copy()
    item.thumbnail((300, 300))
    w, h = 360, 760
    canvas = Image.new("RGB", (w, h), (250, 250, 250))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, w, 60), fill=(30, 30, 30))                          # status bar and app header
    draw.rectangle((0, 60, w, 110), fill=(235, 235, 235))
    canvas.paste(item, ((w - item.width) // 2, 130))
    y = 140 + item.height
    for k in range(9):                                                     # lines of text under the picture
        draw.rectangle((20, y + k * 26, 20 + int(rng.uniform(120, 320)), y + k * 26 + 12), fill=(90, 90, 90))
    draw.rectangle((0, h - 70, w, h), fill=(245, 245, 245))
    buffer = io.BytesIO()
    canvas.save(buffer, "JPEG", quality=35)
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")


def variants(main: Image.Image, second: Image.Image, others: List[Image.Image], seed: int) -> Dict[str, Image.Image]:
    rng = np.random.default_rng(seed)
    out = {"other_photo": second, "blur": _blur(main, rng), "dark": _dark(main, rng), "tilt": _tilt(main, rng),
           "partial": _partial(main, rng), "busy": _busy(main, rng, others), "screenshot": _screenshot(main, rng)}
    out["all_at_once"] = _screenshot(_dark(_blur(_tilt(_busy(main, rng, others), rng), rng), rng), rng)
    return out


def run(argv: List[str]) -> int:
    from .parse import load_parser, pick
    data, folder, parse_onnx, parse_card, out_path = argv[:5]
    engine = _engine(data)
    f = engine.f
    version = f.meta["model"]
    encoder = Encoder(os.path.join(data, f"model-{version}.onnx"), load_card(os.path.join(data, f"model-{version}.json")), 2)
    parser = load_parser(parse_onnx, parse_card, 2)
    with open(os.path.join(folder, "hard.json"), encoding="utf-8") as fh:
        listed = json.load(fh)
    index = {f.key(p): p for p in range(f.products)}
    seconds = {}
    for e in listed:
        with open(os.path.join(folder, f"{e['n']:04d}-second.img"), "rb") as fh:
            seconds[e["n"]] = open_image(fh.read())
    rows, parse_ms, encode_ms = [], [], []
    for e in listed:
        p = index.get((e["store"], e["sku"]))
        if p is None:
            continue
        group = int(f.p_group[p])
        hide = np.zeros(f.products, bool)
        hide[[m for m in engine.members(p) if f.key(m)[0] == e["store"]]] = True
        with open(os.path.join(folder, f"{e['n']:04d}-main.img"), "rb") as fh:
            main = open_image(fh.read())
        others = [seconds[k] for k in random.Random(e["n"]).sample(sorted(seconds), 5) if k != e["n"]][:4]
        for name, photo in variants(main, seconds[e["n"]], others, e["n"]).items():
            started = time.perf_counter()
            items = parser.items(photo)
            parse_ms.append(1000 * (time.perf_counter() - started))
            boxes = {"as_is": None,
                     "automatic": (pick(items) or {}).get("box"),
                     "shopper_picks": (pick(items, kind=e["kind"]) or {}).get("box") if any(i["kind"] == e["kind"] for i in items) else None}
            row = {"n": e["n"], "kind": e["kind"], "variant": name, "items": [i["item"] for i in items]}
            for mode, box in boxes.items():
                if mode != "as_is" and box is None:
                    box = None                                 # nothing found: the photo is searched as it is
                started = time.perf_counter()
                vector = encoder.encode([photo], [box] if box else None)[0]
                encode_ms.append(1000 * (time.perf_counter() - started))
                hits = engine.search(vector, top=5, skip=hide)
                groups = [int(f.p_group[h[0]]) for h in hits]
                row[mode] = {"first": bool(groups) and groups[0] == group, "five": group in groups,
                             "type_five": sum(1 for h in hits if engine.kind(h[0]) == e["kind"]) / max(1, len(hits)), "cut": box is not None}
            rows.append(row)
    summary: Dict[str, dict] = {}
    for kind in KINDS + ("all",):
        for variant in VARIANTS + ("all",):
            part = [r for r in rows if kind in (r["kind"], "all") and variant in (r["variant"], "all")]
            if not part:
                continue
            s = {"photos": len(part)}
            for mode in MODES:
                k1 = sum(1 for r in part if r[mode]["first"])
                k5 = sum(1 for r in part if r[mode]["five"])
                s[mode] = {"first": round(k1 / len(part), 4), "first_ci": _wilson(k1, len(part)),
                           "five": round(k5 / len(part), 4), "five_ci": _wilson(k5, len(part)),
                           "type_in_five": round(sum(r[mode]["type_five"] for r in part) / len(part), 4),
                           "cut_share": round(sum(1 for r in part if r[mode]["cut"]) / len(part), 4)}
            summary[f"{kind}/{variant}"] = s
    timing = {"parse_ms_median": round(float(np.median(parse_ms)), 1), "parse_ms_p95": round(float(np.percentile(parse_ms, 95)), 1),
              "encode_ms_median": round(float(np.median(encode_ms)), 1)}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"products": len({r["n"] for r in rows}), "timing_2_threads": timing, "summary": summary, "rows": rows},
                  fh, ensure_ascii=False, indent=1)
    print(json.dumps({"timing": timing, "summary": {k: v for k, v in summary.items() if k.endswith("/all")}}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit({"collect": collect, "run": run}[sys.argv[1]](sys.argv[2:]))
