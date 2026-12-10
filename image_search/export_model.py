"""One-time step per model (GitHub runner, torch): write the image half of the model as an ONNX file plus a card.

    python -m image_search.export_model <model key> <out dir>

The card records how images are prepared (size, mean, std), the file's SHA-256, the licence as published on Hugging
Face, how closely the ONNX file follows the torch model on test pictures, and the vectors of three fixed pictures so
any machine can prove it runs the file the same way (`python -m image_search.encoder --check`).
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

from . import config
from .common import MODELS
from .encoder import Encoder, check_images, square, tensor
from .store import sha256


def main(argv: list) -> int:
    import onnxruntime
    import open_clip
    import torch
    key, out = argv[0], argv[1]
    spec = MODELS[key]
    os.makedirs(out, exist_ok=True)
    model, preprocess = open_clip.create_model_from_pretrained(spec["name"], pretrained=spec.get("pretrained"))
    visual = model.visual.eval()
    cfg = getattr(visual, "preprocess_cfg", None) or getattr(model, "preprocess_cfg", None) or {}
    size = cfg.get("size", getattr(visual, "image_size", 224))
    size = int(size[0] if isinstance(size, (tuple, list)) else size)
    card = {"version": config.model_version(key), "key": key, "hub": spec["hub"], "size": size,
            "mean": [float(v) for v in cfg.get("mean", (0.5, 0.5, 0.5))], "std": [float(v) for v in cfg.get("std", (0.5, 0.5, 0.5))],
            "torch": torch.__version__, "onnxruntime": onnxruntime.__version__}

    class Wrap(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.visual = visual

        def forward(self, image):
            out = self.visual(image)
            if isinstance(out, (tuple, list)):
                out = out[0]
            return torch.nn.functional.normalize(out.float(), dim=-1)

    wrap = Wrap().eval()
    pictures = check_images()
    with torch.inference_mode():
        want = wrap(torch.stack([preprocess(square(p)) for p in pictures])).numpy()
    card["dim"] = int(want.shape[1])
    version = card["version"]
    path = os.path.join(out, f"model-{version}.onnx")
    example = torch.randn(2, 3, size, size)

    def attempts():
        yield "torchscript exporter, any batch", None, lambda: torch.onnx.export(
            wrap, (example,), path, input_names=["image"], output_names=["vector"], opset_version=17, dynamo=False,
            dynamic_axes={"image": {0: "n"}, "vector": {0: "n"}})
        yield "dynamo exporter, any batch", None, lambda: torch.onnx.export(
            wrap, (example,), path, input_names=["image"], output_names=["vector"], dynamo=True, external_data=False,
            dynamic_shapes={"image": {0: torch.export.Dim("n", min=1, max=64)}})
        yield "torchscript exporter, one image at a time", 1, lambda: torch.onnx.export(
            wrap, (example[:1],), path, input_names=["image"], output_names=["vector"], opset_version=17, dynamo=False)
        yield "dynamo exporter, one image at a time", 1, lambda: torch.onnx.export(
            wrap, (example[:1],), path, input_names=["image"], output_names=["vector"], dynamo=True, external_data=False)

    for name, batch, run in attempts():
        try:
            for stale in (path, path + ".data"):
                if os.path.exists(stale):
                    os.remove(stale)
            run()
            if os.path.exists(path + ".data"):
                raise RuntimeError("the exporter wrote the weights to a second file")
            card["batch"] = batch
            got = Encoder(path, card, os.cpu_count() or 2).encode(pictures)
            one = Encoder(path, card, 1).encode(pictures[:1])
            closeness = float(np.min(np.sum(got * want, axis=1)))
            if closeness < 0.999 or float(np.sum(one[0] * want[0])) < 0.999:
                raise RuntimeError(f"the ONNX file differs from the torch model (cosine {closeness:.5f})")
            card.update(exporter=name, parity_cosine_min=round(closeness, 6), check=[[round(float(v), 6) for v in row] for row in got])
            break
        except Exception as exc:                           # noqa: BLE001 — try the next way to export
            print(f"{name}: FAILED: {type(exc).__name__}: {str(exc)[:400]}", flush=True)
    else:
        raise SystemExit("no export passed")

    try:
        import httpx
        r = httpx.get(f"https://huggingface.co/api/models/{spec['hub']}", timeout=30)
        card["licence"] = ((r.json().get("cardData") or {}).get("license")) if r.status_code == 200 else None
    except Exception:                                      # noqa: BLE001
        card["licence"] = None
    card.update(bytes=os.path.getsize(path), sha256=sha256(path))
    with open(os.path.join(out, f"model-{version}.json"), "w", encoding="utf-8") as fh:
        json.dump(card, fh, indent=1)
    print(json.dumps({k: v for k, v in card.items() if k != "check"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
