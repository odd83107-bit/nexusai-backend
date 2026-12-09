"""Build the sample database the fashion / sports tests run on. Never touches catalog/catalog.db.

    python -m catalog.tests.fashion_sample_crawl <sample.db> [electronics.db] [store_key ...]

Crawls the stores below (or the keys given) from `catalog/stores/discovered-fashion.json` and `discovered-sports.json`
with the ordinary crawlers and their own pacing, two WooCommerce and two Shopify stores at a time, at most 5,000
products and 25 minutes per store. A store already in the file is skipped, so an interrupted run can be resumed.
With an electronics database given, its rows are copied in afterwards, so the one search box is tested as on the site.
Then:  python -m catalog.tests.fashion_search --db <sample.db>
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import time

# multi-brand sneaker and sports stores (so the same item appears in several), brand sites, own-label fashion
SAMPLE = ["footlocker", "shoesonline", "megasport", "platinexpress", "saucony", "underarmour", "renuar", "cstyle", "nako", "xtazy",
          "eurosport", "newstar", "mallshoes", "vans", "stor75", "orangeclub", "ricco", "leejeans", "posh", "sneakersonline"]
CAP = 5000
MINUTES = 25


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    db = os.path.abspath(argv[0])
    here = os.path.dirname(os.path.abspath(__file__))
    real = os.path.abspath(os.path.join(here, "..", "catalog.db"))
    if db == real:
        print("Refusing to write into the real catalogue.")
        return 2
    os.environ["CATALOG_DB"] = db
    import httpx

    from .. import index
    from ..crawl import HEADERS
    from ..stores import ucp, woocommerce
    index.DB_PATH = db
    electronics = argv[1] if len(argv) > 1 and argv[1].endswith(".db") else None
    wanted = [a for a in argv[1:] if not a.endswith(".db")] or SAMPLE
    entries = {}
    for name in ("fashion", "sports"):
        with open(os.path.join(here, "..", "stores", f"discovered-{name}.json"), encoding="utf-8") as fh:
            for e in json.load(fh):
                entries[e["key"]] = (e, e.get("vertical") or name)

    async def one(key: str, gate: asyncio.Semaphore) -> None:
        e, vertical = entries[key]
        store = (woocommerce.WooStore(key, e["name"], e["base_url"].rstrip("/"), vertical) if e["platform"] == "woocommerce"
                 else ucp.UcpStore(key, e["name"], e["endpoint"], vertical))
        async with gate:
            started, products, problem = time.time(), [], ""
            try:
                async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=30,
                                             transport=httpx.AsyncHTTPTransport(retries=2)) as client:
                    async def collect() -> None:
                        async for p in store.crawl(client):
                            products.append(p)
                            if len(products) >= CAP:
                                break
                    await asyncio.wait_for(collect(), MINUTES * 60)
            except Exception as exc:                      # noqa: BLE001 — a store that fails keeps what it gave
                problem = f"{type(exc).__name__}: {exc}"
            if products:
                index.save(products, key)
            print(f"{key} ({e['platform']}, {vertical}): {len(products)} products in {time.time() - started:.0f}s {problem}", flush=True)

    async def crawl() -> None:
        gates = {"woocommerce": asyncio.Semaphore(2), "ucp": asyncio.Semaphore(2)}
        await asyncio.gather(*[one(k, gates[entries[k][0]["platform"]]) for k in wanted if k in entries and index.count(k) == 0])

    asyncio.run(crawl())
    if electronics:
        con = sqlite3.connect(db)
        con.execute("ATTACH ? AS e", (os.path.abspath(electronics),))
        columns = "store, store_name, sku, title, price, url, image, brand, category, vertical, in_stock, updated_at, specs"
        con.execute(f"INSERT OR IGNORE INTO products ({columns}, attrs) SELECT {columns}, '' FROM e.products")
        con.commit()
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
