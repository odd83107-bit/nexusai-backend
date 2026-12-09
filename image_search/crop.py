"""Step 4: where the product is inside each image (background removal with the small U2-Net, CPU) -> work/crops-<set>.jsonl.

    python -m image_search.crop <work dir> main|extra <u2netp.onnx>

For every image: the bounding box of the foreground (fractions of width / height), the share of the image the
foreground covers, and whether the background is plain (a clean shop photo) or a scene (street, floor, a room).
Also reports seconds per image, because the same step would run on a shopper's photo.
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import onnxruntime as ort
from PIL import Image

from .common import read_jsonl, write_jsonl

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def foreground(session: ort.InferenceSession, image: Image.Image) -> np.ndarray:
    x = np.asarray(image.convert("RGB").resize((320, 320), Image.BILINEAR), dtype=np.float32)
    x = x / max(float(x.max()), 1e-6)
    x = ((x - MEAN) / STD).transpose(2, 0, 1)[None]
    out = session.run(None, {session.get_inputs()[0].name: x})[0][0, 0]
    low, high = float(out.min()), float(out.max())
    return (out - low) / max(high - low, 1e-6)


def describe(session: ort.InferenceSession, image: Image.Image) -> dict:
    mask = foreground(session, image) > 0.5
    rows, cols = np.where(mask.any(axis=1))[0], np.where(mask.any(axis=0))[0]
    box = [0.0, 0.0, 1.0, 1.0]
    if len(rows) and len(cols):
        box = [round(float(cols[0]) / 320, 4), round(float(rows[0]) / 320, 4),
               round(float(cols[-1] + 1) / 320, 4), round(float(rows[-1] + 1) / 320, 4)]
    # the outer frame of the picture: a shop photo has one flat colour there, a real-life photo does not
    px = np.asarray(image.convert("RGB").resize((96, 96), Image.BILINEAR), dtype=np.float32)
    frame = np.concatenate([px[:5].reshape(-1, 3), px[-5:].reshape(-1, 3), px[:, :5].reshape(-1, 3), px[:, -5:].reshape(-1, 3)])
    spread = float(frame.std(axis=0).mean())
    return {"box": box, "covered": round(float(mask.mean()), 4), "frame_spread": round(spread, 2),
            "frame_light": round(float(frame.mean()), 1), "plain": bool(spread < 14.0)}


def main(argv: list[str]) -> int:
    work, which, weights = argv[0], argv[1], argv[2]
    options = ort.SessionOptions()
    options.intra_op_num_threads = os.cpu_count() or 2
    session = ort.InferenceSession(weights, options, providers=["CPUExecutionProvider"])
    images = [r for r in read_jsonl(os.path.join(work, f"images-{which}.jsonl")) if r["ok"]]
    out = []
    started = time.time()
    for n, r in enumerate(images):
        try:
            with Image.open(os.path.join(work, "img", which, r["id"] + ".jpg")) as image:
                out.append({"id": r["id"], **describe(session, image)})
        except Exception as exc:                          # noqa: BLE001
            print("skip", r["id"], exc)
        if n % 2000 == 0:
            print(n, len(images), f"{time.time() - started:.0f}s", flush=True)
    seconds = time.time() - started
    write_jsonl(os.path.join(work, f"crops-{which}.jsonl"), out)

    # what it would cost on the small server: one image at a time on two threads
    timing = {}
    if which == "main" and images:
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        small = ort.InferenceSession(weights, options, providers=["CPUExecutionProvider"])
        took = []
        for r in images[:40]:
            with Image.open(os.path.join(work, "img", which, r["id"] + ".jpg")) as image:
                t = time.perf_counter()
                describe(small, image)
                took.append(time.perf_counter() - t)
        timing = {"seconds_per_image_2_threads": round(float(np.median(took)), 4)}
    with open(os.path.join(work, f"crop-{which}.json"), "w", encoding="utf-8") as fh:
        json.dump({"images": len(out), "seconds": round(seconds), "threads": os.cpu_count(),
                   "plain_background": sum(1 for o in out if o["plain"]), **timing}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
