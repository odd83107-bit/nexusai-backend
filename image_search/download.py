"""Step 2: download each product image once, politely, and keep a small copy on the runner's disk.

    python -m image_search.download <work dir> main            # the main image of every product
    python -m image_search.download <work dir> extra           # the extra images listed in work/extra.jsonl

Politeness: a few requests in parallel per store, a pause after each, a normal browser User-Agent, and a store is
abandoned after repeated 403 / 429 answers. The image is reduced to at most 448 pixels a side (JPEG) and the
original is discarded. Nothing here is committed to the repository.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import time
from urllib.parse import quote, urlsplit, urlunsplit

import httpx
from PIL import Image

from .common import HEADERS, read_jsonl, write_jsonl

PARALLEL_PER_STORE = 3
PAUSE = 0.3
MAX_SIDE = 448
REFUSALS_BEFORE_STOP = 8
MAX_BYTES = 20_000_000


def tidy_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    path = quote(parts.path, safe="/%:@!$&'()*+,;=~-._")
    query = parts.query
    if parts.netloc.endswith("cdn.shopify.com") and "width=" not in query:      # Shopify's CDN resizes on request
        query = (query + "&" if query else "") + "width=640"
    return urlunsplit((parts.scheme or "https", parts.netloc, path, query, ""))


def dhash(image: Image.Image) -> str:
    """64-bit difference hash: two files of the same photograph differ in a few bits at most."""
    small = image.convert("L").resize((9, 8), Image.BILINEAR)
    px = list(small.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def shrink(raw: bytes) -> tuple[bytes, int, int, str]:
    image = Image.open(io.BytesIO(raw))
    image.load()
    width, height = image.size
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, (255, 255, 255, 255))
        image = Image.alpha_composite(white, image)
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue(), width, height, dhash(image)


async def run(work: str, which: str) -> None:
    if which == "main":
        jobs = [(p["store"], str(p["i"]), p["image"]) for p in read_jsonl(os.path.join(work, "products.jsonl"))]
    else:
        jobs = [(e["store"], e["id"], e["url"]) for e in read_jsonl(os.path.join(work, "extra.jsonl"))]
    folder = os.path.join(work, "img", which)
    os.makedirs(folder, exist_ok=True)
    by_store: dict[str, list] = {}
    for job in jobs:
        by_store.setdefault(job[0], []).append(job)
    results: list[dict] = []
    stopped: dict[str, str] = {}
    started = time.time()

    async def one_store(store: str, items: list, client: httpx.AsyncClient) -> None:
        queue = asyncio.Queue()
        for item in items:
            queue.put_nowait(item)
        refused = 0

        async def worker() -> None:
            nonlocal refused
            while not queue.empty() and store not in stopped:
                _, key, url = queue.get_nowait()
                record = {"id": key, "store": store, "ok": False}
                try:
                    r = None
                    for attempt in range(2):
                        try:
                            r = await client.get(tidy_url(url))
                            break
                        except httpx.HTTPError as exc:
                            record["error"] = type(exc).__name__
                            await asyncio.sleep(2)
                    if r is not None:
                        record["status"] = r.status_code
                        if r.status_code in (403, 429):
                            refused += 1
                            if refused >= REFUSALS_BEFORE_STOP:
                                stopped[store] = f"{refused} refusals in a row (last {r.status_code})"
                            await asyncio.sleep(5)
                        elif r.status_code == 200 and len(r.content) <= MAX_BYTES:
                            refused = 0
                            data, width, height, h = shrink(r.content)
                            with open(os.path.join(folder, key + ".jpg"), "wb") as fh:
                                fh.write(data)
                            record.update(ok=True, w=width, h=height, dhash=h, bytes=len(r.content))
                            record.pop("error", None)
                except Exception as exc:                  # noqa: BLE001 — a broken image is recorded, not fatal
                    record["error"] = f"{type(exc).__name__}: {exc}"[:120]
                results.append(record)
                await asyncio.sleep(PAUSE)

        await asyncio.gather(*[worker() for _ in range(PARALLEL_PER_STORE)])
        done = sum(1 for r in results if r["store"] == store and r["ok"])
        print(f"{store}: {done} / {len(items)} images, {time.time() - started:.0f}s {stopped.get(store, '')}", flush=True)

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        await asyncio.gather(*[one_store(s, items, client) for s, items in by_store.items()])

    write_jsonl(os.path.join(work, f"images-{which}.jsonl"), results)
    summary = {"asked": len(jobs), "ok": sum(1 for r in results if r["ok"]), "stopped_stores": stopped,
               "seconds": round(time.time() - started), "megabytes_fetched": round(sum(r.get("bytes", 0) for r in results) / 1e6)}
    with open(os.path.join(work, f"download-{which}.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], sys.argv[2]))
