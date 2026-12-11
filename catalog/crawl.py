"""Background crawl: python -m catalog.crawl [vertical] [store_key ...]

Safe to run unattended: a store whose crawl fails or comes back much smaller than last time
keeps its previous data, so one bad run never empties the catalogue.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time

import httpx

from . import index
from .stores import STORES_BY_VERTICAL, konimbo

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/json,*/*",
    "Accept-Language": "he-IL,he;q=0.9,en;q=0.8",
}
STORE_TIME_LIMIT_SECONDS = int(os.environ.get("CRAWL_STORE_MINUTES", "40")) * 60
PARALLEL_STORES = int(os.environ.get("CRAWL_PARALLEL", "8"))
# Konimbo shops are slow because each honours its own robots.txt Crawl-delay, not because they are heavy:
# they wait most of the time. They get their own limit, outside PARALLEL_STORES, so the general stores
# are not held up behind them. Each shop is still crawled by one sequential crawler, so no shop ever sees
# more than one request at a time. Memory is the real cost (each shop holds its products until it ends).
KONIMBO_PARALLEL = int(os.environ.get("CRAWL_KONIMBO_PARALLEL", "8"))
# Stores whose last crawl took 45 minutes or more spend that time waiting between requests (their own politeness
# delay), not working. They get a lane of their own so all of them start at once: otherwise, with more long stores
# than slots, the second wave starts hours late and the round takes twice as long. 0 = no separate lane.
SLOW_PARALLEL = int(os.environ.get("CRAWL_SLOW_PARALLEL", "0"))
SLOW_SECONDS = 45 * 60
# Slow stores (last crawl 45 minutes or more) are crawled only in every SLOW_EVERY-th round (ROUND_NO counts rounds);
# the rounds in between are fast and finish in about half the time. 0 or 1 = every round. A skipped store keeps its rows.
SLOW_EVERY = int(os.environ.get("CRAWL_SLOW_EVERY", "0"))
ROUND_NO = int(os.environ.get("CRAWL_ROUND_NO", "0"))
# Seconds each store took last time (JSON {key: seconds}). The longest stores start first, so a round is not
# left waiting on one long store that happened to start last; a store never seen before counts as long.
TIMES_FILE = os.environ.get("CRAWL_TIMES", "")
# Two crawls of the same store never run at once (politeness): a crawl lists the stores it is crawling right now
# in CRAWL_RUNNING_FILE and skips any store listed in CRAWL_SKIP_FILE (the other crawl's running file).
RUNNING_FILE = os.environ.get("CRAWL_RUNNING_FILE", "")
SKIP_FILE = os.environ.get("CRAWL_SKIP_FILE", "")


def _read_keys(path: str) -> set[str]:
    try:
        with open(path, encoding="utf-8") as fh:
            return {line.strip() for line in fh if line.strip()}
    except OSError:
        return set()


def _write_keys(path: str, keys: set[str]) -> None:
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("".join(k + "\n" for k in sorted(keys)))
    os.replace(path + ".tmp", path)
MIN_SHARE_OF_PREVIOUS = 0.6      # a crawl that finds under 60% of last time's products is treated as broken


async def crawl_store(module) -> tuple[str, int, str]:
    started = time.time()
    products = []
    problem = ""

    async def collect() -> None:
        transport = httpx.AsyncHTTPTransport(retries=3)
        async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=30, transport=transport) as client:
            async for product in module.crawl(client):
                products.append(product)

    try:
        await asyncio.wait_for(collect(), STORE_TIME_LIMIT_SECONDS)
    except asyncio.TimeoutError:
        problem = "time limit reached"
    except Exception as exc:
        problem = f"{type(exc).__name__}: {exc}"

    previous = index.count(module.KEY)
    took = f"{time.time() - started:.0f}s"
    if not products or len(products) < previous * MIN_SHARE_OF_PREVIOUS:
        status = f"KEPT OLD ({len(products)} found vs {previous} stored{', ' + problem if problem else ''})"
        print(f"[crawl] {module.KEY}: {status} in {took}", flush=True)
        return module.KEY, 0, status
    index.save(products, module.KEY)
    status = f"saved {len(products)}" + (f" (partial: {problem})" if problem else "")
    print(f"[crawl] {module.KEY}: {status} in {took}", flush=True)
    return module.KEY, len(products), status


async def main(vertical: str, only: list[str]) -> int:
    verticals = list(STORES_BY_VERTICAL) if vertical == "all" else [vertical]
    modules = [m for v in verticals for m in STORES_BY_VERTICAL[v] if not only or m.KEY in only]
    times: dict[str, float] = {}
    if TIMES_FILE and os.path.exists(TIMES_FILE):
        try:
            with open(TIMES_FILE, encoding="utf-8") as fh:
                times = {k: float(v) for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            times = {}
    unknown = max(times.values(), default=0) + 1
    if times or not only:
        modules.sort(key=lambda m: -times.get(m.KEY, unknown))
    else:
        # No timings and an explicit list (the new-store lane): keep the caller's order, which alternates verticals.
        seen: set[str] = set()
        modules = [m for m in modules if not (m.KEY in seen or seen.add(m.KEY))]
        modules.sort(key=lambda m: only.index(m.KEY))
    gate = asyncio.Semaphore(PARALLEL_STORES)
    konimbo_gate = asyncio.Semaphore(KONIMBO_PARALLEL)
    slow_gate = asyncio.Semaphore(SLOW_PARALLEL) if SLOW_PARALLEL > 0 else None

    def lane(module):
        if isinstance(getattr(module, "inner", module), konimbo.KonimboStore):
            return konimbo_gate
        if slow_gate is not None and times.get(module.KEY, 0) >= SLOW_SECONDS:
            return slow_gate
        return gate
    running: set[str] = set()

    async def limited(module) -> tuple[str, int, str]:
        if SLOW_EVERY > 1 and ROUND_NO % SLOW_EVERY != 0 and times.get(module.KEY, 0) >= SLOW_SECONDS:
            print(f"[crawl] {module.KEY}: skipped, slow store (crawled every {SLOW_EVERY}th round)", flush=True)
            return module.KEY, 0, "skipped"
        async with lane(module):
            if SKIP_FILE and module.KEY in _read_keys(SKIP_FILE):
                print(f"[crawl] {module.KEY}: skipped, being crawled separately right now", flush=True)
                return module.KEY, 0, "skipped"
            running.add(module.KEY)
            if RUNNING_FILE:
                _write_keys(RUNNING_FILE, running)
            started = time.time()
            try:
                result = await crawl_store(module)
            finally:
                running.discard(module.KEY)
                if RUNNING_FILE:
                    _write_keys(RUNNING_FILE, running)
            times[module.KEY] = round(time.time() - started)
            if TIMES_FILE:
                with open(TIMES_FILE + ".tmp", "w", encoding="utf-8") as fh:
                    json.dump(times, fh)
                os.replace(TIMES_FILE + ".tmp", TIMES_FILE)
            return result

    results = await asyncio.gather(*[limited(m) for m in modules])
    updated = sum(1 for _, n, _ in results if n)
    print(f"[crawl] done: {updated}/{len(results)} stores updated, {sum(n for _, n, _ in results)} products", flush=True)
    return 0 if updated else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "electronics", sys.argv[2:])))
