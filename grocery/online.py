"""grocery/online.py - the "order online" engine: price + picture + delivery terms from the chains' own web shops.

Allowed sources only (owner decisions 11.12.2026; robots.txt respected, no login, no captcha/blocks bypassed):
  * Victory  - public server-rendered pages: category pages (first ~17 products each) and product pages from the site's sitemap.
               robots.txt disallows only /api.  Barcode = `sku` when it is a 13-digit EAN.
  * Tiv Taam - the guest catalogue interface the site itself calls (/v2/retailers/1062/branches/<id>/products), robots.txt allows
               it, Crawl-delay 4 s is honoured.  No barcode in the answer: matched to the catalogue by exact name.
  Hazi Hinam (401 without login), Rami Levy / Carrefour / Keshet / Mehadrin / Machsanei HaShuk / Shuk HaIr (blocked): not touched.
Everything is stored in online.db (next to grocery.db); /grocery/basket only reads it.  Python 3.9.

  python online.py --out online.db --chain victory --minutes 40
  python online.py --out online.db --chain tivtaam --minutes 20
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; ActolyxBot/1.0; +https://actolyx.com)"
SCHEMA = """
CREATE TABLE IF NOT EXISTS online_items(chain TEXT, ext_id TEXT, name TEXT, barcode TEXT, price REAL, sale TEXT, sale_until TEXT,
  image TEXT, brand TEXT, in_stock INTEGER, url TEXT, fetched_at INTEGER, PRIMARY KEY(chain, ext_id));
CREATE INDEX IF NOT EXISTS online_barcode ON online_items(barcode);
CREATE TABLE IF NOT EXISTS online_chains(chain TEXT PRIMARY KEY, name TEXT, site TEXT, delivery_fee REAL, min_order REAL,
  fee_note TEXT, credit TEXT, fetched_at INTEGER);
CREATE TABLE IF NOT EXISTS online_done(chain TEXT, what TEXT, at INTEGER, PRIMARY KEY(chain, what));
"""


def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def _get(url, tries=2, binary=False):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=60) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):      # blocked / needs login / too many requests: stop, never work around
                raise Blocked("%s %s" % (e.code, url))
            last = e
        except Exception as e:  # noqa
            last = e
        time.sleep(3)
    raise RuntimeError("GET failed %s: %s" % (url, last))


class Blocked(Exception):
    pass


# --------------------------------------------------------------------- Victory
V_BASE = "https://www.victoryonline.co.il"
_V_START = re.compile(r'\{\\"id\\":\\"(\d+)\\",\\"name\\":\\"')
_V_NAME = re.compile(r'^(.*?)\\",\\"slug\\":\\"(.*?)\\"')
_V_IMG = re.compile(r'\\"featuredImage\\":\\"(.*?)\\"')
_V_PRICE = re.compile(r'\\"price\\":([\d.]+),')
_V_SKU = re.compile(r'\\"sku\\":\\"(.*?)\\"')
_V_BRAND = re.compile(r'\\"brand\\":\\"(.*?)\\"')
_V_STOCK = re.compile(r'\\"inStock\\":(true|false)')
_V_SALE = re.compile(r'\\"sales\\":\[\{\\"name\\":\\"(.*?)\\",.*?\\"expiresAt\\":\\"(.*?)\\"')


def _unesc(s):
    try:
        return json.loads('"%s"' % s.replace('\\\\"', '\\"')) if "\\" in s else s
    except Exception:
        return s.replace('\\"', '"')


def parse_victory_listing(html):
    """product cards embedded in a category page -> list of dicts (linear-time: each card is cut at the next card start)."""
    starts = list(_V_START.finditer(html))
    out = []
    for k, m in enumerate(starts):
        end = starts[k + 1].start() if k + 1 < len(starts) else min(len(html), m.end() + 4000)
        chunk = html[m.end():min(end, m.end() + 4000)]
        nm, pr, sk = _V_NAME.match(chunk), _V_PRICE.search(chunk), _V_SKU.search(chunk)
        if not (nm and pr and sk):
            continue
        img, br, st, sa = _V_IMG.search(chunk), _V_BRAND.search(chunk), _V_STOCK.search(chunk), _V_SALE.search(chunk)
        sku = sk.group(1)
        out.append(dict(ext_id=m.group(1), name=_unesc(nm.group(1)), barcode=sku if re.fullmatch(r"\d{12,14}", sku or "") else None,
                        price=float(pr.group(1)), sale=_unesc(sa.group(1)).replace("\\", "") if sa else None,
                        sale_until=sa.group(2) if sa else None, image=img.group(1) if img else None,
                        brand=_unesc(br.group(1)) if br else None, in_stock=bool(st and st.group(1) == "true"),
                        url=V_BASE + "/product/" + urllib.parse.quote(_unesc(nm.group(2)))))
    return out


def parse_victory_product(html, url):
    """a product page: JSON-LD Product (price, image) + sku."""
    for blk in re.findall(r'application/ld\+json">(.*?)</script>', html, re.S):
        try:
            d = json.loads(blk)
        except Exception:
            continue
        if d.get("@type") == "Product":
            off = d.get("offers") or {}
            if isinstance(off, list):
                off = off[0] if off else {}
            img = d.get("image")
            sku = str(d.get("sku") or "")
            price = off.get("price")
            if price is None:
                return None
            return dict(ext_id=sku or url, name=d.get("name"), barcode=sku if re.fullmatch(r"\d{12,14}", sku) else None, price=float(price),
                        sale=None, sale_until=None, image=(img[0] if isinstance(img, list) and img else img), brand=None,
                        in_stock="InStock" in str(off.get("availability", "InStock")), url=url)
    return None


def _save(db, chain, rows):
    now = int(time.time())
    db.executemany("INSERT OR REPLACE INTO online_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   [(chain, r["ext_id"], r["name"], r["barcode"], r["price"], r["sale"], r["sale_until"], r["image"], r["brand"],
                     1 if r["in_stock"] else 0, r["url"], now) for r in rows])
    db.commit()


def crawl_victory(db, minutes=40, pause=3.0, product_pages=1500):
    stop = time.time() + minutes * 60
    robots = _get(V_BASE + "/robots.txt")
    assert "/api" in robots                      # we only ever read /category and /product pages
    home = _get(V_BASE + "/")
    fee = re.search(r'defaultDeliveryFee\\":([\d.]+)', home)
    mino = re.search(r'defaultMinOrder\\":([\d.]+)', home)
    db.execute("INSERT OR REPLACE INTO online_chains VALUES(?,?,?,?,?,?,?,?)",
               ("victory", "ויקטורי אונליין", V_BASE + "/", float(fee.group(1)) if fee else None, float(mino.group(1)) if mino else None,
                "ברירת מחדל מהאתר; דמי משלוח בפועל לפי כתובת והזמנה", "ויקטורי אונליין", int(time.time())))
    cats = re.findall(r"<loc>([^<]+)", _get(V_BASE + "/sitemap/categories.xml"))
    n = 0
    for u in cats:
        if time.time() > stop:
            return n
        try:
            rows = parse_victory_listing(_get(u))
        except Blocked:
            return n
        _save(db, "victory", rows)
        n += len(rows)
        time.sleep(pause)
    # rolling product pages: the ones we know least first (never fetched, then oldest)
    prods = re.findall(r"<loc>([^<]+)", _get(V_BASE + "/sitemap/products.xml"))
    known = {r[0]: r[1] for r in db.execute("SELECT url,fetched_at FROM online_items WHERE chain='victory'")}
    prods.sort(key=lambda u: known.get(u, 0))
    for u in prods[:product_pages]:
        if time.time() > stop:
            break
        try:
            r = parse_victory_product(_get(u), u)
        except Blocked:
            break
        if r:
            _save(db, "victory", [r])
            n += 1
        time.sleep(pause)
    return n


# --------------------------------------------------------------------- Tiv Taam
T_BASE = "https://www.tivtaam.co.il/v2/retailers/1062"
T_BRANCH = 924
T_FILTER = {"must": {"exists": ["family.id", "branch.regularPrice"], "term": {"branch.isActive": True, "branch.isVisible": True}},
            "mustNot": {"term": {"branch.regularPrice": 0}}}


def parse_tivtaam(products):
    out = []
    for p in products:
        br = p.get("branch") or {}
        price = br.get("regularPrice")
        name = p.get("localName") or ((p.get("names") or {}).get("1") or {}).get("long")
        if not price or not name:
            continue
        img = (p.get("image") or {}).get("url") or ""
        img = img.replace("{{size}}", "400").replace("{{extension||'jpg'}}", "jpg")
        out.append(dict(ext_id=str(p["id"]), name=name, barcode=None, price=float(price), sale=None, sale_until=None, image=img or None,
                        brand=None, in_stock=not br.get("isOutOfStock"), url="https://www.tivtaam.co.il/"))
    return out


def crawl_tivtaam(db, minutes=20, pause=4.0, page=100):
    stop = time.time() + minutes * 60
    robots = _get("https://www.tivtaam.co.il/robots.txt")
    if re.search(r"(?im)^disallow:\s*/v2", robots):
        return 0
    db.execute("INSERT OR REPLACE INTO online_chains VALUES(?,?,?,?,?,?,?,?)",
               ("tivtaam", "טיב טעם", "https://www.tivtaam.co.il/", None, None, "דמי משלוח לא נקראו (תלוי כתובת)", "טיב טעם", int(time.time())))
    n, frm = 0, 0
    start = db.execute("SELECT at FROM online_done WHERE chain='tivtaam' AND what='offset'").fetchone()
    while time.time() < stop:
        q = urllib.parse.urlencode({"appId": 4, "filters": json.dumps(T_FILTER, separators=(",", ":")), "from": frm, "size": page})
        try:
            d = json.loads(_get("%s/branches/%d/products?%s" % (T_BASE, T_BRANCH, q)))
        except Blocked:
            break
        rows = parse_tivtaam(d.get("products") or [])
        if not rows:
            break
        _save(db, "tivtaam", rows)
        n += len(rows)
        frm += page
        if frm >= int(d.get("total") or 0) or frm >= 10000:
            break
        time.sleep(pause)
    return n


# --------------------------------------------------------------------- matching for the basket
def norm_key(name, tokens_of):
    toks = [t for t in tokens_of(name) if t]
    return frozenset(toks)


def offers(online_db_path, resolved, lines, tokens_of, now=None):
    """-> list of per-chain online offers for the basket.
    A line is matched by barcode (Victory `sku`) or by EXACT normalised name (token set) against one of the products the
    line resolved to; the cheapest in-stock match wins.  Nothing is guessed: no match = 'לא נמצא באתר'."""
    if not online_db_path or not os.path.exists(online_db_path):
        return []
    db = sqlite3.connect("file:%s?mode=ro" % online_db_path.replace("\\", "/"), uri=True)
    chains = {r[0]: r for r in db.execute("SELECT chain,name,site,delivery_fee,min_order,fee_note,credit,fetched_at FROM online_chains")}
    out = []
    for chain, (_, cname, site, fee, minord, fee_note, credit, fetched) in chains.items():
        by_bc, by_key = {}, {}
        for r in db.execute("SELECT ext_id,name,barcode,price,sale,sale_until,image,in_stock,url FROM online_items WHERE chain=?", (chain,)):
            if not r[7]:
                continue
            if r[2]:
                by_bc.setdefault(r[2], []).append(r)
            by_key.setdefault(norm_key(r[1], tokens_of), []).append(r)
        items, total, missing = [], 0.0, []
        for res, ln in zip(resolved, lines):
            best = None
            for p in res["set"]:
                cands = list(by_bc.get(p["barcode"], [])) if p.get("barcode") else []
                if not cands:
                    cands = list(by_key.get(norm_key(p["name"], tokens_of), []))
                for r in cands:
                    if best is None or r[3] < best[0][3]:
                        best = (r, p)
            if not best:
                missing.append(ln["raw"])
                items.append(dict(line=ln["raw"], found=False, text="לא נמצא באתר"))
                continue
            r, p = best
            cost = round(r[3] * ln["qty"], 2) if ln["qty_unit"] != "kg" else None
            items.append(dict(line=ln["raw"], found=True, name=r[1], unit_price=r[3], qty=ln["qty"], qty_unit=ln["qty_unit"], total=cost,
                              sale=r[4], sale_until=r[5], image=r[6], url=r[8], match="barcode" if p.get("barcode") and r[2] == p["barcode"] else "name"))
            total += cost or 0
        found = [i for i in items if i["found"]]
        out.append(dict(chain=cname, site=site, items_total=round(total, 2), missing=missing, items=items, delivery_fee=fee, min_order=minord,
                        fee_note=fee_note, grand_total=round(total + (fee or 0), 2) if fee is not None else None,
                        below_min_order=bool(minord and total < minord), found=len(found), credit=credit,
                        prices_as_of=fetched))
    out.sort(key=lambda o: (len(o["missing"]), o["items_total"]))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--chain", choices=["victory", "tivtaam"], required=True)
    ap.add_argument("--minutes", type=int, default=30)
    a = ap.parse_args()
    d = open_db(a.out)
    n = crawl_victory(d, a.minutes) if a.chain == "victory" else crawl_tivtaam(d, a.minutes)
    print(json.dumps({"chain": a.chain, "rows": n, "total_in_db": d.execute("SELECT COUNT(*) FROM online_items WHERE chain=?", (a.chain,)).fetchone()[0]}))
