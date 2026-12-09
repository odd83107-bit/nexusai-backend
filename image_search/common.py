"""Shared pieces of the search-by-photo pilot: the models compared, file names, small helpers.

Everything here runs on GitHub Actions runners only (see .github/workflows/image-search-pilot.yml).
"""
from __future__ import annotations

import json
import os

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": USER_AGENT, "Accept": "image/avif,image/webp,image/*,application/json,*/*",
           "Accept-Language": "he-IL,he;q=0.9,en;q=0.8"}

# key -> how to load it. `hub` is the Hugging Face repository whose licence the run reads and records.
MODELS: dict[str, dict] = {
    "clip-b32": {"lib": "open_clip", "name": "ViT-B-32", "pretrained": "openai", "hub": "timm/vit_base_patch32_clip_224.openai",
                 "family": "CLIP (OpenAI), small", "licence_note": "MIT in github.com/openai/CLIP"},
    "siglip2-b32": {"lib": "open_clip", "name": "hf-hub:timm/ViT-B-32-SigLIP2-256", "hub": "timm/ViT-B-32-SigLIP2-256",
                    "family": "SigLIP 2 (Google), small"},
    "siglip2-b16": {"lib": "open_clip", "name": "hf-hub:timm/ViT-B-16-SigLIP2", "hub": "timm/ViT-B-16-SigLIP2",
                    "family": "SigLIP 2 (Google), base"},
    "siglip2-l16": {"lib": "open_clip", "name": "hf-hub:timm/ViT-L-16-SigLIP2-256", "hub": "timm/ViT-L-16-SigLIP2-256",
                    "family": "SigLIP 2 (Google), large"},
    "dinov2-s14": {"lib": "timm", "name": "vit_small_patch14_dinov2.lvd142m", "hub": "timm/vit_small_patch14_dinov2.lvd142m",
                   "family": "DINOv2 (Meta), small, self-supervised"},
    "dinov2-b14": {"lib": "timm", "name": "vit_base_patch14_dinov2.lvd142m", "hub": "timm/vit_base_patch14_dinov2.lvd142m",
                   "family": "DINOv2 (Meta), base, self-supervised"},
    "fashion-siglip": {"lib": "open_clip", "name": "hf-hub:Marqo/marqo-fashionSigLIP", "hub": "Marqo/marqo-fashionSigLIP",
                       "family": "Marqo FashionSigLIP, fashion-tuned"},
}

CLOTHING_TYPES = {"jeans", "pants", "shorts", "tights", "dress", "skirt", "tshirt", "shirt", "polo", "top", "hoodie", "sweater",
                  "jacket", "coat", "vest", "suit", "tracksuit", "swimwear", "underwear", "bra", "pajamas", "socks"}
SHOE_TYPES = {"shoes", "sneakers", "boots", "sandals", "flipflops", "slippers"}


def read_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(path: str, rows) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
