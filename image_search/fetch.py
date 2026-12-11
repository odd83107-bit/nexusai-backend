"""Fetch product images politely, once, into memory: a few requests in parallel per store, a pause after each, a
browser User-Agent, and a store is left alone after repeated 403 / 429 answers. Nothing is written to disk."""
from __future__ import annotations

import asyncio
import time
import glob
import json
import os
from typing import Awaitable, Callable, Dict, List

import httpx

from .common import HEADERS
from .download import tidy_url
from .encoder import open_image

PARALLEL_PER_STORE = 3
PAUSE = 0.3
REFUSALS_BEFORE_STOP = 8
MAX_BYTES = 20_000_000


def platforms() -> Dict[str, dict]:
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalog", "stores")
    out: Dict[str, dict] = {}
    for path in glob.glob(os.path.join(here, "discovered*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                for e in json.load(fh):
                    out[e["key"]] = e
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return out


def _same_picture(a: str, b: str) -> bool:
    return a.split("?")[0].rsplit("/", 1)[-1] == b.split("?")[0].rsplit("/", 1)[-1]


async def _more_images(client: httpx.AsyncClient, job: dict, entry: dict) -> List[str]:
    """The other images a store's own product JSON lists (Shopify `<url>.js`, WooCommerce Store API)."""
    if entry.get("platform") == "woocommerce" and entry.get("base_url"):
        r = await client.get(f"{entry['base_url'].rstrip('/')}/wp-json/wc/store/products/{job['sku']}")
    elif "/products/" in (job.get("page") or ""):
        r = await client.get(job["page"].split("?")[0].rstrip("/") + ".js")
    else:
        return []
    if r.status_code != 200:
        return []
    data = r.json()
    urls = [u if isinstance(u, str) else (u or {}).get("src") for u in (data.get("images") or [])]
    return [u for u in urls if u and not _same_picture(u, job["url"])][: int(job.get("extra") or 0)]


# A shard that cannot finish inside the runner's time limit stops asking and hands in what it has; the rest is new
# work for the next run. Counted from the start of the process, so it covers every engine of the shard together.
DEADLINE = time.time() + float(os.environ.get("IMAGE_SEARCH_EMBED_MINUTES") or 300) * 60


async def fetch_all(jobs: List[dict], on_image: Callable[[dict, int, object], Awaitable[None]]) -> dict:
    """jobs: {store, sku, url, page, extra}. Calls on_image(job, n, image) with n = 0 for the main image, 1.. for
    the extra ones. Returns a report per store; a job whose main image did not arrive is listed in `failed`."""
    known = platforms()
    by_store: Dict[str, List[dict]] = {}
    for job in jobs:
        by_store.setdefault(job["store"], []).append(job)
    report: Dict[str, dict] = {}
    failed: List[dict] = []

    async def get_image(client: httpx.AsyncClient, url: str, state: dict):
        for _ in range(2):
            try:
                r = await client.get(tidy_url(url))
            except httpx.HTTPError:
                await asyncio.sleep(2)
                continue
            if r.status_code in (403, 429):
                state["refused"] += 1
                if state["refused"] >= REFUSALS_BEFORE_STOP:
                    state["stopped"] = f"{state['refused']} refusals in a row (last {r.status_code})"
                await asyncio.sleep(5)
                return None
            if r.status_code == 200 and len(r.content) <= MAX_BYTES:
                state["refused"] = 0
                try:
                    return open_image(r.content)
                except Exception:                          # noqa: BLE001 — not a picture
                    return None
            return None
        return None

    async def one_store(store: str, items: List[dict], client: httpx.AsyncClient) -> None:
        queue: asyncio.Queue = asyncio.Queue()
        for item in items:
            queue.put_nowait(item)
        state = {"asked": len(items), "ok": 0, "extra": 0, "refused": 0, "stopped": ""}

        async def worker() -> None:
            while not queue.empty():
                job = queue.get_nowait()
                if not state["stopped"] and time.time() > DEADLINE:
                    state["stopped"] = "the run's time budget ended; the rest waits for the next run"
                if state["stopped"]:
                    continue                               # left for a later run, not counted as a failed image
                image = await get_image(client, job["url"], state)
                if image is None:
                    if not state["stopped"]:
                        failed.append(job)
                else:
                    state["ok"] += 1
                    await on_image(job, 0, image)
                    if job.get("extra"):
                        try:
                            for n, url in enumerate(await _more_images(client, job, known.get(store) or {}), 1):
                                await asyncio.sleep(PAUSE)
                                extra = await get_image(client, url, state)
                                if extra is not None:
                                    state["extra"] += 1
                                    await on_image(job, n, extra)
                        except Exception:                  # noqa: BLE001 — extra images are a bonus
                            pass
                await asyncio.sleep(PAUSE)

        await asyncio.gather(*[worker() for _ in range(PARALLEL_PER_STORE)])
        report[store] = state
        print(f"{store}: {state['ok']} / {state['asked']} images, {state['extra']} extra {state['stopped']}", flush=True)

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        await asyncio.gather(*[one_store(s, items, client) for s, items in by_store.items()])
    return {"stores": report, "failed": failed}
