"""Keeps the running server's catalogue fresh without a redeploy.

The crawl publishes `catalog.db` to the `catalogue-data` branch; the server downloads it from there
every few minutes and swaps it in. A deploy is only needed for code changes.
"""
from __future__ import annotations

import asyncio
import gzip
import os
import shutil
import sqlite3
import time

import httpx

from . import index

DATA_URL = os.environ.get(
    "CATALOG_DATA_URL",
    "https://raw.githubusercontent.com/odd83107-bit/nexusai-backend/catalogue-data/catalog/catalog.db.gz",
)
CHECK_EVERY_SECONDS = 15 * 60
MIN_SHARE_OF_CURRENT = 0.6
STATE: dict = {"last_check": None, "last_update": None, "status": "not checked yet", "etag": None}


def _count(path: str) -> int:
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    finally:
        con.close()


def _gunzip(src: str, dst: str) -> None:
    with gzip.open(src, "rb") as fin, open(dst, "wb") as fout:
        shutil.copyfileobj(fin, fout, 1 << 20)
    os.remove(src)


async def refresh_once() -> str:
    STATE["last_check"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    headers = {"If-None-Match": STATE["etag"]} if STATE["etag"] else {}
    tmp = index.DB_PATH + ".new"
    # Stream straight to disk: the catalogue file grows to hundreds of MB and must never sit in memory.
    async with httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(30, read=600)) as client:
        async with client.stream("GET", DATA_URL, headers=headers) as r:
            if r.status_code == 304:
                return "unchanged"
            if r.status_code != 200:
                return f"download failed: HTTP {r.status_code}"
            etag = r.headers.get("etag")
            packed = tmp + ".gz" if DATA_URL.endswith(".gz") else tmp
            with open(packed, "wb") as fh:
                async for chunk in r.aiter_bytes(1 << 20):
                    fh.write(chunk)
    if packed != tmp:
        await asyncio.to_thread(_gunzip, packed, tmp)
    try:
        new_count = _count(tmp)
    except sqlite3.Error as exc:
        os.remove(tmp)
        return f"downloaded file is not a valid catalogue: {exc}"
    current = index.size()
    if new_count < current * MIN_SHARE_OF_CURRENT:
        os.remove(tmp)
        return f"rejected: {new_count} products vs {current} loaded"
    # Index the new file first and only then swap it in, so no search waits for the load.
    loaded = await asyncio.to_thread(index.install, tmp)
    STATE["etag"] = etag
    STATE["last_update"] = STATE["last_check"]
    return f"updated: {loaded} products"


async def run_forever() -> None:
    while True:
        try:
            STATE["status"] = await refresh_once()
        except Exception as exc:
            STATE["status"] = f"error: {type(exc).__name__}: {exc}"
        print(f"[Catalog] refresh: {STATE['status']}", flush=True)
        await asyncio.sleep(CHECK_EVERY_SECONDS)
