"""Keeps the running server's catalogue fresh without a redeploy.

The Tel Aviv server merges its crawl into the catalogue on its own timer (`deploy/jobs.sh merge`) and
publishes the file; every backend downloads it every few minutes and swaps it in. A deploy is only needed
for code changes.

Sources, tried in this order: `CATALOG_DATA_URL` when set (the Tel Aviv backend reads the file locally),
the Tel Aviv server's public copy, and the `catalogue-data` branch on GitHub (published by the manual
"Refresh catalogue" workflow, so it can be old). A later source is only used while this process has not
loaded any catalogue yet: an old file must never replace a newer one because of one failed download.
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

DEFAULT_URLS = (
    "https://51-17-133-113.sslip.io/data/catalog/catalog.db.gz",
    "https://raw.githubusercontent.com/odd83107-bit/nexusai-backend/catalogue-data/catalog/catalog.db.gz",
)
DATA_URLS = [u for u in (os.environ.get("CATALOG_DATA_URL", "").strip(), *DEFAULT_URLS) if u]
DATA_URL = DATA_URLS[0]
CHECK_EVERY_SECONDS = 15 * 60
MIN_SHARE_OF_CURRENT = 0.6
STATE: dict = {"last_check": None, "last_update": None, "status": "not checked yet", "etag": None, "source": None,
               "load_error": None}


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
    result = ""
    for url in DATA_URLS:
        try:
            result = await _refresh_from(url)
        except Exception as exc:
            result = f"error: {type(exc).__name__}: {exc}"
        if result == "unchanged" or result.startswith("updated") or STATE["last_update"]:
            break
    return result


async def _refresh_from(DATA_URL: str) -> str:
    headers = {"If-None-Match": STATE["etag"]} if STATE["etag"] and STATE["source"] == DATA_URL else {}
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
    # Index the new file first and only then swap it in, so no search waits for the load. If indexing
    # fails, the index already loaded keeps answering and the error is reported.
    try:
        loaded = await asyncio.to_thread(index.install, tmp)
    except Exception as exc:
        if os.path.exists(tmp):
            os.remove(tmp)
        STATE["load_error"] = f"{type(exc).__name__}: {exc}"[:300]
        return f"error: indexing the new file failed, kept {index.size()} products: {STATE['load_error']}"
    STATE["load_error"] = None
    STATE["etag"] = etag
    STATE["source"] = DATA_URL
    STATE["last_update"] = STATE["last_check"]
    return f"updated: {loaded} products"


async def run_forever() -> None:
    while True:
        try:
            STATE["status"] = await refresh_once()
        except Exception as exc:
            STATE["status"] = f"error: {type(exc).__name__}: {exc}"
        print(f"[Catalog] refresh: {STATE['status']}", flush=True)
        # Reading the file from this same machine costs nothing when it has not changed (HTTP 304), so the
        # Tel Aviv backend looks every two minutes; backends that download over the internet keep 15 minutes.
        local = (STATE.get("source") or DATA_URL).startswith(("http://127.0.0.1", "http://localhost"))
        await asyncio.sleep(120 if local else CHECK_EVERY_SECONDS)
