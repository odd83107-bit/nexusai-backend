"""Step 3: the other images a store shows for a product (side, sole, on-foot, on a model) -> work/extra.jsonl.

    python -m image_search.extras <work dir>

Only for the products that have the same manufacturer style code in two or more stores (the ground truth), one
request per product to the store's own public product JSON: Shopify `<product url>.js`, WooCommerce Store API
`/wp-json/wc/store/products/<id>`. Two requests in parallel per store with a pause; a store is abandoned after
repeated refusals. At most four extra images per product are listed. They serve two tests: "several images per
product" and "photos that are not the clean shop photo".
"""
from __future__ import annotations

import asyncio
import glob
import json
import os
import sys

import httpx

from .common import HEADERS, read_jsonl, write_jsonl

MAX_EXTRA = 4
PARALLEL = 2
PAUSE = 0.5


def platforms() -> dict[str, dict]:
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalog", "stores")
    out = {}
    for path in glob.glob(os.path.join(here, "discovered*.json")):
        with open(path, encoding="utf-8") as fh:
            for e in json.load(fh):
                out[e["key"]] = e
    return out


def _same_picture(a: str, b: str) -> bool:
    return a.split("?")[0].rsplit("/", 1)[-1] == b.split("?")[0].rsplit("/", 1)[-1]


async def run(work: str) -> None:
    products = read_jsonl(os.path.join(work, "products.jsonl"))
    stores_of: dict[str, set] = {}
    for p in products:
        if p["identity"]:
            stores_of.setdefault(p["identity"], set()).add(p["store"])
    wanted = [p for p in products if p["identity"] and len(stores_of[p["identity"]]) > 1]
    known = platforms()
    by_store: dict[str, list] = {}
    for p in wanted:
        by_store.setdefault(p["store"], []).append(p)
    extra: list[dict] = []
    report: dict[str, dict] = {}

    async def one_store(store: str, items: list, client: httpx.AsyncClient) -> None:
        entry = known.get(store) or {}
        platform = entry.get("platform")
        queue = asyncio.Queue()
        for item in items:
            queue.put_nowait(item)
        state = {"refused": 0, "ok": 0, "failed": 0, "stopped": ""}

        async def worker() -> None:
            while not queue.empty() and not state["stopped"]:
                p = queue.get_nowait()
                urls: list[str] = []
                try:
                    if platform == "woocommerce":
                        r = await client.get(f"{entry['base_url'].rstrip('/')}/wp-json/wc/store/products/{p['sku']}")
                    else:
                        r = await client.get(p["url"].split("?")[0].rstrip("/") + ".js")
                    if r.status_code in (403, 429):
                        state["refused"] += 1
                        if state["refused"] >= 6:
                            state["stopped"] = f"refused {r.status_code}"
                        await asyncio.sleep(5)
                    elif r.status_code == 200:
                        state["refused"] = 0
                        data = r.json()
                        if platform == "woocommerce":
                            urls = [im.get("src") for im in data.get("images") or [] if im.get("src")]
                        else:
                            urls = [u if isinstance(u, str) else u.get("src") for u in data.get("images") or []]
                        state["ok"] += 1
                    else:
                        state["failed"] += 1
                except Exception:                           # noqa: BLE001
                    state["failed"] += 1
                urls = [u for u in urls if u and not _same_picture(u, p["image"])][:MAX_EXTRA]
                for k, u in enumerate(urls):
                    extra.append({"id": f"{p['i']}_{k}", "product": p["i"], "store": store, "url": u})
                await asyncio.sleep(PAUSE)

        await asyncio.gather(*[worker() for _ in range(PARALLEL)])
        report[store] = {"products": len(items), **state}
        print(store, report[store], flush=True)

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=25) as client:
        await asyncio.gather(*[one_store(s, items, client) for s, items in by_store.items()])
    extra.sort(key=lambda e: (e["product"], e["id"]))
    write_jsonl(os.path.join(work, "extra.jsonl"), extra)
    with open(os.path.join(work, "extras.json"), "w", encoding="utf-8") as fh:
        json.dump({"products_asked": len(wanted), "extra_images": len(extra), "per_store": report}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
