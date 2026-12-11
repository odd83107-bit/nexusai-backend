"""grocery/images.py - product pictures from Open Food Facts (open data), by barcode, slowly, with a permanent cache.

Licence: Open Food Facts data is ODbL and its photos are CC BY-SA - every picture is shown with the credit
"Open Food Facts" and a link to the product page.  Nothing is copied from retailers' web sites.

  python images.py --db grocery.db --images images.db --limit 1500 --minutes 55
The cache (images.db) lives next to grocery.db and survives the daily database swap.  Most-sold barcodes first;
a barcode with no picture is re-asked after 30 days.  Max one request every 2 seconds, stops after repeated 429.
Python 3.9."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request

UA = "ActolyxBot/1.0 (+https://actolyx.com; product pictures cache)"
API = "https://world.openfoodfacts.org/api/v2/product/%s.json?fields=code,image_front_url,image_front_small_url,image_front_thumb_url"
CREDIT = "Open Food Facts (CC BY-SA)"
RETRY_MISS_DAYS = 30


def open_cache(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS images(barcode TEXT PRIMARY KEY, url TEXT, thumb TEXT, checked_at INTEGER)")
    return db


def lookup(images_db_path, barcodes):
    """-> {barcode: {url, thumb, credit, source_url}} for the barcodes that have a picture (read only)."""
    if not images_db_path or not os.path.exists(images_db_path) or not barcodes:
        return {}
    db = sqlite3.connect("file:%s?mode=ro" % images_db_path.replace("\\", "/"), uri=True)
    out = {}
    bcs = [b for b in barcodes if b]
    for i in range(0, len(bcs), 400):
        ch = bcs[i:i + 400]
        for b, u, t in db.execute("SELECT barcode,url,thumb FROM images WHERE url IS NOT NULL AND barcode IN (%s)" % ",".join("?" * len(ch)), ch):
            out[b] = dict(url=u, thumb=t or u, credit=CREDIT, source_url="https://world.openfoodfacts.org/product/" + b)
    return out


def fetch_one(barcode):
    """-> (url, thumb) | (None, None) when OFF has no picture; raises on 429/network."""
    req = urllib.request.Request(API % barcode, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        d = json.loads(r.read())
    p = d.get("product") or {}
    return p.get("image_front_url"), (p.get("image_front_small_url") or p.get("image_front_thumb_url"))


def run(grocery_db, images_db, limit=1500, minutes=55, pause=2.0):
    g = sqlite3.connect(grocery_db)
    c = open_cache(images_db)
    now = int(time.time())
    have = {b: t for b, u, t in c.execute("SELECT barcode,url,checked_at FROM images")}
    todo = []
    for (b,) in g.execute("SELECT barcode FROM products WHERE barcode IS NOT NULL AND length(barcode)>=8 AND barcode NOT LIKE '2%' "
                          "ORDER BY nchains DESC, nbranches DESC"):
        t = have.get(b)
        if t is None or (c.execute("SELECT url FROM images WHERE barcode=?", (b,)).fetchone()[0] is None and now - t > RETRY_MISS_DAYS * 86400):
            todo.append(b)
        if len(todo) >= limit:
            break
    stop = time.time() + minutes * 60
    done = hit = bad = 0
    for b in todo:
        if time.time() > stop or bad >= 3:
            break
        try:
            u, t = fetch_one(b)
            bad = 0
        except urllib.error.HTTPError as e:
            if e.code == 429:
                bad += 1
                time.sleep(60)
                continue
            u = t = None
        except Exception:
            bad += 1
            time.sleep(10)
            continue
        c.execute("INSERT OR REPLACE INTO images VALUES(?,?,?,?)", (b, u, t, int(time.time())))
        done += 1
        hit += 1 if u else 0
        if done % 50 == 0:
            c.commit()
        time.sleep(pause)
    c.commit()
    cov = c.execute("SELECT COUNT(*),SUM(url IS NOT NULL) FROM images").fetchone()
    return dict(asked=done, with_picture=hit, cache_total=cov[0], cache_with_picture=cov[1] or 0, stopped_on_429=bad >= 3)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--images")
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--minutes", type=int, default=55)
    a = ap.parse_args()
    print(json.dumps(run(a.db, a.images or os.path.join(os.path.dirname(os.path.abspath(a.db)), "images.db"), a.limit, a.minutes)))
