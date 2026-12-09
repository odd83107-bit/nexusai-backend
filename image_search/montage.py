"""Contact sheets for the reviewer (uploaded as a workflow artifact, never committed): rows of small pictures."""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

TILE = 150


def sheet(work: str, groups: list[list[tuple[str, str]]], path: str, per_row: int = 5) -> None:
    """groups: each a list of (image set, id) shown side by side, numbered from 1; `per_row` groups in a row."""
    if not groups:
        return
    width = max(len(g) for g in groups)
    cell_w, cell_h = width * TILE + 14, TILE + 18
    rows = (len(groups) + per_row - 1) // per_row
    canvas = Image.new("RGB", (per_row * cell_w, rows * cell_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    for n, group in enumerate(groups):
        x0, y0 = (n % per_row) * cell_w, (n // per_row) * cell_h
        draw.text((x0 + 2, y0 + 2), str(n + 1), fill=(200, 0, 0))
        for k, (which, key) in enumerate(group):
            try:
                with Image.open(os.path.join(work, "img", which, key + ".jpg")) as image:
                    image = image.convert("RGB")
                    image.thumbnail((TILE - 4, TILE - 4))
                    canvas.paste(image, (x0 + k * TILE + 2, y0 + 16))
            except Exception:                              # noqa: BLE001
                pass
        draw.rectangle((x0, y0, x0 + cell_w - 4, y0 + cell_h - 2), outline=(170, 170, 170))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    canvas.save(path, "JPEG", quality=80)
