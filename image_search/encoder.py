"""Image -> fingerprint with the exported ONNX model. Needs numpy, pillow and onnxruntime only (no torch).

The same code runs when the catalogue is fingerprinted and when a shopper's photo arrives, so both sides see
exactly the same steps: orientation from EXIF, transparent areas on white, at most 448 pixels a side, padded to a
square on white (nothing is cut off), resized to the model's input, normalised.

    python -m image_search.encoder --check <model.onnx> <model.json>     # the file reproduces the vectors of its export
"""
from __future__ import annotations

import io
import json
import sys
from typing import List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageOps

MAX_SIDE = 448
MAX_PIXELS = 40_000_000
Box = Tuple[float, float, float, float]


def open_image(raw: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(raw))
    if image.size[0] * image.size[1] > MAX_PIXELS:
        raise ValueError("image too large")
    image.draft("RGB", (MAX_SIDE * 2, MAX_SIDE * 2))       # a large JPEG is decoded smaller straight away
    image.load()
    try:
        image = ImageOps.exif_transpose(image)
    except Exception:                                      # noqa: BLE001 — a broken EXIF block is not a broken photo
        pass
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, (255, 255, 255, 255))
        image = Image.alpha_composite(white, image)
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return image


def square(image: Image.Image, box: Optional[Box] = None) -> Image.Image:
    """Pad to a square on white. `box` (x0, y0, x1, y1 as shares of the image) first cuts to the part the shopper marked."""
    if box:
        w, h = image.size
        x0, y0, x1, y1 = [min(1.0, max(0.0, float(v))) for v in box]
        if x1 - x0 > 0.05 and y1 - y0 > 0.05:
            image = image.crop((int(x0 * w), int(y0 * h), max(int(x0 * w) + 1, int(x1 * w)), max(int(y0 * h) + 1, int(y1 * h))))
    w, h = image.size
    side = max(w, h)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(image, ((side - w) // 2, (side - h) // 2))
    return canvas


def tensor(image: Image.Image, card: dict) -> np.ndarray:
    size = int(card["size"])
    pixels = np.asarray(image.resize((size, size), Image.BICUBIC), np.float32) / 255.0
    pixels = (pixels - np.array(card["mean"], np.float32)) / np.array(card["std"], np.float32)
    return np.ascontiguousarray(pixels.transpose(2, 0, 1))


def check_images() -> List[Image.Image]:
    """Three fixed pictures built from arithmetic only, so every machine draws the same pixels."""
    out = []
    for w, h, k in ((320, 256, 3), (200, 448, 5), (448, 448, 7)):
        y, x = np.indices((h, w))
        r = (x * k + y * 2) % 256
        g = ((x // 16 + y // 16) % 2) * 200 + 20
        b = (x * y // (k * 8)) % 256
        out.append(Image.fromarray(np.stack([r, g, b], axis=2).astype(np.uint8), "RGB"))
    return out


class Encoder:
    def __init__(self, model_path: str, card: dict, threads: int = 2):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, int(threads))
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name
        self.card = card
        self.fixed_batch = card.get("batch")               # None: any number of images in one call
        self.dim = int(card["dim"])

    def encode(self, images: Sequence[Image.Image], boxes: Optional[Sequence[Optional[Box]]] = None) -> np.ndarray:
        if not len(images):
            return np.zeros((0, self.dim), np.float32)
        batch = np.stack([tensor(square(im, boxes[n] if boxes else None), self.card) for n, im in enumerate(images)])
        if self.fixed_batch:
            step = int(self.fixed_batch)
            parts = [self.session.run(None, {self.input: batch[i:i + step]})[0] for i in range(0, len(batch), step)]
            out = np.concatenate(parts)
        else:
            out = self.session.run(None, {self.input: batch})[0]
        out = out.astype(np.float32)
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def load_card(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def check(model_path: str, card_path: str) -> float:
    card = load_card(card_path)
    got = Encoder(model_path, card).encode(check_images())
    want = np.array(card["check"], np.float32)
    worst = float(np.min(np.sum(got * want, axis=1)))
    print(f"lowest cosine against the export's own vectors: {worst:.6f}")
    return worst


if __name__ == "__main__":
    sys.exit(0 if sys.argv[1] == "--check" and check(sys.argv[2], sys.argv[3]) >= 0.999 else 1)
