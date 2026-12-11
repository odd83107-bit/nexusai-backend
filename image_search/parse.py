"""Find the garments in a shopper's photo before searching: a small clothes-parsing model, run locally with onnxruntime.

A photo of a person in a street becomes separate items: top, trousers, skirt, dress, shoes, bag, hat. Each item is a
box (shares of the image) the search can cut to, and the page can offer the shopper to pick one.

Licence: the model card points to NVIDIA's SegFormer licence, which allows research and evaluation only. It is used
here to MEASURE whether cutting helps; it must not be switched on for shoppers.

Model: SegFormer-B2 fine-tuned on ATR clothes parsing (Hugging Face `mattmdjaga/segformer_b2_clothes`), exported to
ONNX on a GitHub runner by `python -m image_search.parse --export <dir>` (needs torch and transformers there only).
The server needs only onnxruntime, numpy and pillow.

    python -m image_search.parse --export <dir>                # runner only: writes parse-clothes.onnx and parse-clothes.json
    python -m image_search.parse <onnx> <json> <photo>         # prints the items found
"""
from __future__ import annotations

import json
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

REPO = "mattmdjaga/segformer_b2_clothes"
SIZE = 512
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
# ATR labels of the model -> the item the shopper would name. Body parts, hair and face are not items.
ITEMS: Dict[int, str] = {1: "hat", 4: "top", 5: "skirt", 6: "trousers", 7: "dress", 9: "shoes", 10: "shoes", 16: "bag", 17: "scarf"}
KIND_OF_ITEM = {"shoes": "shoes", "top": "clothing", "skirt": "clothing", "trousers": "clothing", "dress": "clothing",
                "hat": "other", "bag": "other", "scarf": "other"}
HEBREW = {"top": "חולצה", "trousers": "מכנסיים", "skirt": "חצאית", "dress": "שמלה", "shoes": "נעליים", "bag": "תיק",
          "hat": "כובע", "scarf": "צעיף"}
MIN_SHARE = 0.01           # an item must cover at least 1% of the photo
MARGIN = 0.06              # the box is widened by 6% of its size on each side, so the item's edges are kept
Box = Tuple[float, float, float, float]


class Parser:
    def __init__(self, model_path: str, card_path: str, threads: int = 2):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
        with open(card_path, encoding="utf-8") as fh:
            self.card = json.load(fh)
        self.input = self.session.get_inputs()[0].name

    def labels(self, image: Image.Image) -> np.ndarray:
        size = int(self.card.get("size") or SIZE)
        pixels = np.asarray(image.convert("RGB").resize((size, size), Image.BILINEAR), np.float32) / 255.0
        pixels = (pixels - np.array(MEAN, np.float32)) / np.array(STD, np.float32)
        logits = self.session.run(None, {self.input: pixels.transpose(2, 0, 1)[None]})[0][0]
        return logits.argmax(0)

    def items(self, image: Image.Image) -> List[dict]:
        return items_of(self.labels(image))


def items_of(labels: np.ndarray) -> List[dict]:
    """[{item, kind, name, box, share}] largest first; one entry per item (both shoes are one item)."""
    h, w = labels.shape
    masks: Dict[str, np.ndarray] = {}
    for label, item in ITEMS.items():
        hit = labels == label
        if hit.any():
            masks[item] = masks[item] | hit if item in masks else hit
    out = []
    for item, mask in masks.items():
        share = float(mask.mean())
        if share < MIN_SHARE:
            continue
        ys, xs = np.nonzero(mask)
        x0, x1, y0, y1 = float(xs.min() / w), float((xs.max() + 1) / w), float(ys.min() / h), float((ys.max() + 1) / h)
        dx, dy = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
        box = (max(0.0, x0 - dx), max(0.0, y0 - dy), min(1.0, x1 + dx), min(1.0, y1 + dy))
        out.append({"item": item, "kind": KIND_OF_ITEM[item], "name": HEBREW[item], "share": round(share, 4),
                    "box": [round(float(v), 4) for v in box]})
    out.sort(key=lambda e: -e["share"])
    return out


def worth_cutting(items: List[dict]) -> bool:
    """Cut only when the photo is more than one garment on white: a person, a scene, or a garment that fills little of it."""
    if not items:
        return False
    if len(items) >= 2:
        return True
    x0, y0, x1, y1 = items[0]["box"]
    return (x1 - x0) * (y1 - y0) < 0.6


def pick(items: List[dict], kind: str = "", item: str = "") -> Optional[dict]:
    """The item the shopper chose, else the largest of the wanted kind, else the largest."""
    for wanted in ([lambda e: e["item"] == item] if item else []) + ([lambda e: e["kind"] == kind] if kind else []) + [lambda e: True]:
        for e in items:
            if wanted(e):
                return e
    return None


def export(folder: str) -> None:
    """Runner only. Writes parse-clothes.onnx and parse-clothes.json (size, labels, source, licence, sha256)."""
    import hashlib
    import os

    import torch
    from huggingface_hub import hf_hub_download
    from transformers import SegformerForSemanticSegmentation

    os.makedirs(folder, exist_ok=True)
    model = SegformerForSemanticSegmentation.from_pretrained(REPO).eval()

    class Wrap(torch.nn.Module):
        def __init__(self, inner):
            super().__init__()
            self.inner = inner

        def forward(self, pixels):
            return self.inner(pixel_values=pixels).logits

    path = os.path.join(folder, "parse-clothes.onnx")
    dummy = torch.zeros(1, 3, SIZE, SIZE)
    torch.onnx.export(Wrap(model), (dummy,), path, input_names=["pixels"], output_names=["logits"], opset_version=17,
                      dynamo=False)
    import onnxruntime as ort

    from .encoder import check_images
    session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    worst, agree = 0.0, []
    for image in check_images():                           # real-looking pictures, not zeros
        pixels = np.asarray(image.convert("RGB").resize((SIZE, SIZE), Image.BILINEAR), np.float32) / 255.0
        pixels = ((pixels - np.array(MEAN, np.float32)) / np.array(STD, np.float32)).transpose(2, 0, 1)[None]
        with torch.no_grad():
            want = Wrap(model)(torch.from_numpy(pixels)).numpy()
        got = session.run(None, {"pixels": pixels})[0]
        worst = max(worst, float(np.abs(want - got).max()))
        agree.append(float((want.argmax(1) == got.argmax(1)).mean()))
    want, got = np.zeros(1), np.zeros(1)
    readme = open(hf_hub_download(REPO, "README.md"), encoding="utf-8").read()
    licence = next((line.split(":", 1)[1].strip() for line in readme.splitlines() if line.lower().startswith("license:")), "unknown")
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    card = {"source": REPO, "licence": licence, "size": SIZE, "mean": MEAN, "std": STD, "labels": model.config.id2label,
            "max_abs_difference": worst, "label_agreement_min": min(agree),
            "licence_note": "model card: SegFormer licence (NVIDIA Source Code License: non-commercial, research or evaluation only); training data ATR", "sha256": sha, "bytes": os.path.getsize(path)}
    with open(os.path.join(folder, "parse-clothes.json"), "w", encoding="utf-8") as fh:
        json.dump(card, fh, ensure_ascii=False, indent=1)
    print(json.dumps(card, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "--export":
        export(sys.argv[2])
    else:
        from .encoder import open_image
        parser = Parser(sys.argv[1], sys.argv[2])
        with open(sys.argv[3], "rb") as fh:
            print(json.dumps(parser.items(open_image(fh.read())), ensure_ascii=False, indent=1))
