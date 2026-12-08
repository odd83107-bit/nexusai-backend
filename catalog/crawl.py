"""Background crawl: python -m catalog.crawl [vertical] [store_key ...]"""
from __future__ import annotations

import asyncio
import sys
import time

import httpx

from . import index
from .stores import STORES_BY_VERTICAL

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/json,*/*",
    "Accept-Language": "he-IL,he;q=0.9,en;q=0.8",
}


async def crawl_store(module) -> int:
    started = time.time()
    products = []
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=30) as client:
        async for product in module.crawl(client):
            products.append(product)
    if not products:
        print(f"[crawl] {module.KEY}: nothing collected, keeping previous data", flush=True)
        return 0
    index.save(products, module.KEY)
    print(f"[crawl] {module.KEY}: {len(products)} products in {time.time() - started:.0f}s", flush=True)
    return len(products)


async def main(vertical: str, only: list[str]) -> None:
    modules = [m for m in STORES_BY_VERTICAL[vertical] if not only or m.KEY in only]
    results = await asyncio.gather(*[crawl_store(m) for m in modules], return_exceptions=True)
    for module, result in zip(modules, results):
        if isinstance(result, Exception):
            print(f"[crawl] {module.KEY}: FAILED {type(result).__name__}: {result}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "electronics", sys.argv[2:]))
