"""Step 5: image -> fingerprint (embedding) with one model, on CPU.

    python -m image_search.embed <work dir> <model key> main|extra full|crop [--shard I/N]
    python -m image_search.embed <work dir> <model key> --bench          # speed and memory, as on a small server

Every image is first padded to a square on white (nothing is cut off), then resized the way the model expects.
"crop" first cuts the image to the foreground box found by `crop.py`. Only the image half of an image-text model
is kept in memory. Fingerprints are saved as float32, unit length.
"""
from __future__ import annotations

import gc
import json
import os
import resource
import sys
import time

import numpy as np
import psutil
import torch
from PIL import Image

from .common import MODELS, read_jsonl


def load(key: str):
    spec = MODELS[key]
    if spec["lib"] == "open_clip":
        import open_clip
        model, preprocess = open_clip.create_model_from_pretrained(
            "ViT-B-32-quickgelu" if key == "clip-b32" else spec["name"], pretrained=spec.get("pretrained"))
        visual = model.visual
        del model
    else:
        import timm
        from torchvision import transforms
        visual = timm.create_model(spec["name"], pretrained=True, num_classes=0, img_size=224)
        preprocess = transforms.Compose([
            transforms.Resize((224, 224), interpolation=transforms.InterpolationMode.BICUBIC),
            transforms.ToTensor(),
            transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))])
    visual.eval()
    gc.collect()
    return visual, preprocess


def square(image: Image.Image, box=None) -> Image.Image:
    image = image.convert("RGB")
    if box:
        w, h = image.size
        x0, y0, x1, y1 = box
        if (x1 - x0) * (y1 - y0) < 0.92 and x1 - x0 > 0.05 and y1 - y0 > 0.05:
            mx, my = 0.05 * (x1 - x0), 0.05 * (y1 - y0)
            image = image.crop((int(max(0, x0 - mx) * w), int(max(0, y0 - my) * h),
                                int(min(1, x1 + mx) * w), int(min(1, y1 + my) * h)))
    w, h = image.size
    side = max(w, h)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(image, ((side - w) // 2, (side - h) // 2))
    return canvas


@torch.inference_mode()
def forward(visual, batch: torch.Tensor) -> np.ndarray:
    out = visual(batch)
    if isinstance(out, (tuple, list)):
        out = out[0]
    out = torch.nn.functional.normalize(out.float(), dim=-1)
    return out.cpu().numpy().astype(np.float32)


def bench(work: str, key: str) -> None:
    process = psutil.Process()
    before = process.memory_info().rss
    t = time.perf_counter()
    visual, preprocess = load(key)
    load_seconds = time.perf_counter() - t
    after_load = process.memory_info().rss
    files = [os.path.join(work, "img", "main", r["id"] + ".jpg") for r in read_jsonl(os.path.join(work, "images-main.jsonl")) if r["ok"]][:45]
    result = {"model": key, "load_seconds": round(load_seconds, 2), "rss_before_mb": round(before / 2**20),
              "rss_loaded_mb": round(after_load / 2**20),
              "parameters_millions": round(sum(p.numel() for p in visual.parameters()) / 1e6, 1),
              "weights_mb_float32": round(sum(p.numel() * p.element_size() for p in visual.parameters()) / 2**20)}
    for threads in (2, 1):
        torch.set_num_threads(threads)
        took = []
        for n, path in enumerate(files[:35] if threads == 2 else files[:15]):
            t = time.perf_counter()
            with Image.open(path) as image:
                vector = forward(visual, preprocess(square(image))[None])
            if n >= 5:                                     # the first calls warm up
                took.append(time.perf_counter() - t)
        result[f"seconds_per_image_{threads}_threads"] = round(float(np.median(took)), 4)
        result["dimensions"] = int(vector.shape[1])
    result["rss_after_use_mb"] = round(process.memory_info().rss / 2**20)
    result["rss_peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    try:
        with open("/proc/cpuinfo") as fh:
            result["cpu"] = next(line.split(":", 1)[1].strip() for line in fh if line.startswith("model name"))
    except Exception:                                      # noqa: BLE001
        result["cpu"] = "?"
    result["runner_cores"] = os.cpu_count()
    os.makedirs(os.path.join(work, "emb", key), exist_ok=True)
    with open(os.path.join(work, "emb", key, "bench.json"), "w") as fh:
        json.dump(result, fh, indent=1)
    print(json.dumps(result, indent=1))


def main(argv: list[str]) -> int:
    work, key = argv[0], argv[1]
    if "--bench" in argv:
        bench(work, key)
        return 0
    which, variant = argv[2], argv[3]
    shard, shards = (int(x) for x in argv[argv.index("--shard") + 1].split("/")) if "--shard" in argv else (0, 1)
    ids = [r["id"] for r in read_jsonl(os.path.join(work, f"images-{which}.jsonl")) if r["ok"]]
    ids.sort(key=lambda s: tuple(int(x) for x in s.split("_")))
    ids = [x for n, x in enumerate(ids) if n % shards == shard]
    boxes = {}
    if variant == "crop":
        boxes = {r["id"]: r["box"] for r in read_jsonl(os.path.join(work, f"crops-{which}.jsonl"))}
    visual, preprocess = load(key)
    torch.set_num_threads(os.cpu_count() or 2)
    vectors, kept = [], []
    started = time.time()
    for start in range(0, len(ids), 32):
        tensors, names = [], []
        for x in ids[start:start + 32]:
            try:
                with Image.open(os.path.join(work, "img", which, x + ".jpg")) as image:
                    tensors.append(preprocess(square(image, boxes.get(x))))
                    names.append(x)
            except Exception as exc:                      # noqa: BLE001
                print("skip", x, exc)
        if tensors:
            vectors.append(forward(visual, torch.stack(tensors)))
            kept += names
        if (start // 32) % 20 == 0:
            done = start + 32
            print(f"{key} {which}.{variant} {done}/{len(ids)} {time.time() - started:.0f}s", flush=True)
    folder = os.path.join(work, "emb", key)
    os.makedirs(folder, exist_ok=True)
    name = f"{which}.{variant}" + (f".{shard}-of-{shards}" if shards > 1 else "")
    np.save(os.path.join(folder, name + ".npy"), np.concatenate(vectors) if vectors else np.zeros((0, 1), np.float32))
    with open(os.path.join(folder, name + ".ids.json"), "w") as fh:
        json.dump({"ids": kept, "seconds": round(time.time() - started), "threads": os.cpu_count()}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
