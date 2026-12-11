"""grocery/ingest.py - price-transparency files (חוק המזון) -> SQLite.

One chain at a time.  Only each chain's own public publishing page is used.
Polite: custom User-Agent, 1 s between requests, a file that was already loaded
(same name) is skipped, full price file once per branch per day.

  python ingest.py --chain shufersal --branches 4          # live, 4 branches
  python ingest.py --chain carrefour --branches 3 --db sample.db
  python ingest.py --chain hazihinam --branches 3
  python ingest.py --chains                                # list known chains

Python 3.9 compatible.  No network is used outside this module.
"""
from __future__ import annotations

import argparse
import gzip
import html
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(HERE, "grocery.db")
UA = "Mozilla/5.0 (compatible; ActolyxBot/1.0; +https://actolyx.com)"
PAUSE = 1.0

# --------------------------------------------------------------------------
# chain registry (adapters)
# --------------------------------------------------------------------------
CHAINS = {
    "shufersal": dict(id="7290027600007", name="שופרסל", home="https://prices.shufersal.co.il/", online="https://www.shufersal.co.il/online/he/A"),
    "carrefour": dict(id="7290055700007", name="קרפור", home="https://prices.carrefour.co.il/", online=None),
    "ramilevy": dict(id="7290058140886", name="רמי לוי", home="https://url.publishedprices.co.il/", online="https://www.rami-levy.co.il/he/online", pp_user="RamiLevi"),
    "yohananof": dict(id=None, name="יוחננוף", home="https://url.publishedprices.co.il/", online="https://yochananof.co.il/", pp_user="yohananof"),
    "osherad": dict(id=None, name="אושר עד", home="https://url.publishedprices.co.il/", online="https://osherad.co.il/", pp_user="osherad"),
    "tivtaam": dict(id=None, name="טיב טעם", home="https://url.publishedprices.co.il/", online="https://www.tivtaam.co.il/", pp_user="TivTaam"),
    "doralon": dict(id=None, name="דור אלון (AM:PM)", home="https://url.publishedprices.co.il/", online=None, pp_user="doralon"),
    "keshet": dict(id=None, name="קשת טעמים", home="https://url.publishedprices.co.il/", online=None, pp_user="Keshet"),
    "politzer": dict(id=None, name="פוליצר", home="https://url.publishedprices.co.il/", online=None, pp_user="politzer"),
    "freshmarket": dict(id=None, name="פרשמרקט", home="https://url.publishedprices.co.il/", online=None, pp_user="freshmarket"),
    # laibcatalog.co.il (Nibit) - public JSON used by the portal pages themselves
    "victory": dict(id="7290696200003", name="ויקטורי", home="https://laibcatalog.co.il/victory/index.html", online="https://www.victoryonline.co.il/", laib=True),
    "hcohen": dict(id="7290455000004", name="ח. כהן", home="https://laibcatalog.co.il/hcohen/index.html", online=None, laib=True),
    "mshuk": dict(id="7290661400001", name="מחסני השוק", home="https://laibcatalog.co.il/mshuk/index.html", online=None, laib=True),
    # binaprojects.com portals (same software, one sub-domain per chain)
    "kingstore": dict(id=None, name="קינג סטור", home="https://kingstore.binaprojects.com/Main.aspx", online=None, bina="kingstore"),
    "maayan2000": dict(id=None, name="מעיין אלפיים", home="https://maayan2000.binaprojects.com/Main.aspx", online=None, bina="maayan2000"),
    "zolvebegadol": dict(id=None, name="זול ובגדול", home="https://zolvebegadol.binaprojects.com/Main.aspx", online=None, bina="zolvebegadol"),
    "supersapir": dict(id=None, name="סופר ספיר", home="https://supersapir.binaprojects.com/Main.aspx", online=None, bina="supersapir"),
    "shukhayir": dict(id=None, name="שוק העיר", home="https://shuk-hayir.binaprojects.com/Main.aspx", online=None, bina="shuk-hayir"),
    "bareket": dict(id=None, name="ברקת (עוף והודו)", home="https://superbareket.binaprojects.com/Main.aspx", online=None, bina="superbareket"),
    "citymarketkg": dict(id=None, name="סיטי מרקט קרית גת", home="https://citymarketkiryatgat.binaprojects.com/Main.aspx", online=None, bina="citymarketkiryatgat"),
    "ktshivuk": dict(id=None, name="משנת יוסף (KT)", home="https://ktshivuk.binaprojects.com/Main.aspx", online=None, bina="ktshivuk"),
    "shefa": dict(id=None, name="שפע ברכת השם", home="https://shefabirkathashem.binaprojects.com/Main.aspx", online=None, bina="shefabirkathashem"),
    "hazihinam": dict(id="7290700100008", name="חצי חינם", home="https://shop.hazi-hinam.co.il/Prices", online="https://shop.hazi-hinam.co.il/"),
}


def parse_name(name):
    """-> dict(kind, chain, sub, store, ts) or None."""
    m = re.match(r"^(PriceFull|Price|PromoFull|Promo|StoresFull|Stores)(\d{13})-(\d+)(?:-(\d+))?-(\d{8})-?(\d{6})?", name, re.I)
    if not m:
        return None
    kind = m.group(1).lower()
    sub, store = m.group(3), m.group(4)
    if kind.startswith("stores"):
        sub, store = None, None
    ts = m.group(5) + (m.group(6) or "000000")
    return dict(kind=kind, chain=m.group(2), sub=int(sub) if sub is not None else None,
                store=int(store) if store is not None else None, ts=ts)


def http_get(url, binary=True, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            time.sleep(PAUSE)
            return data if binary else data.decode("utf-8", "replace")
        except Exception as e:  # noqa
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError("GET failed %s: %s" % (url, last))


def _abs(base, href):
    return urllib.parse.urljoin(base, html.unescape(href))


def list_shufersal(store_ids, kinds=("PriceFull", "PromoFull")):
    """Shufersal: server-side filter by category and store; first row = newest."""
    cat = {"PriceFull": 2, "PromoFull": 4, "Stores": 5}
    out = []
    for kind in list(kinds) + ["Stores"]:
        sids = [0] if kind == "Stores" else store_ids
        for sid in sids:
            u = "https://prices.shufersal.co.il/FileObject/UpdateCategory?catID=%d&storeId=%d&sort=Time&sortdir=DESC" % (cat[kind], sid)
            page = http_get(u, binary=False)
            n = 0
            for href in re.findall(r'href="(https://[^"]*blob\.core[^"]*)"', page):
                url = html.unescape(href)
                fname = url.split("?")[0].rsplit("/", 1)[-1]
                info = parse_name(fname)
                if info and (kind == "Stores" or info["store"] == sid):
                    out.append(dict(name=fname, url=url, **info))
                    n += 1
                    if n >= 1:
                        break
    return out


def list_carrefour(store_ids, kinds=("PriceFull", "PromoFull")):
    page = http_get("https://prices.carrefour.co.il/", binary=False)
    m = re.search(r"const path = '(\d{8})'", page)
    day = m.group(1)
    m = re.search(r"const files = (\[.*?\]);\s*\n", page, re.S)
    files = json.loads(m.group(1))
    out = []
    for f in files:
        info = parse_name(f["name"])
        if not info:
            continue
        want = info["kind"] == "stores" or (info["kind"] in [k.lower() for k in kinds] and info["store"] in store_ids)
        if want:
            out.append(dict(name=f["name"], url="https://prices.carrefour.co.il/%s/%s" % (day, f["name"]), size=f.get("size"), **info))
    return out


def list_hazihinam(store_ids, kinds=("PriceFull", "PromoFull"), max_pages=40):
    out, seen = [], set()
    for p in range(1, max_pages + 1):
        page = http_get("https://shop.hazi-hinam.co.il/Prices?p=%d&s=&f=&t=&d=" % p, binary=False)
        links = re.findall(r'href="(https://hazihinamprod01[^"]*\.gz)"', page)
        if not links:
            break
        for url in links:
            fname = url.rsplit("/", 1)[-1]
            info = parse_name(fname)
            if not info:
                continue
            key = (info["kind"], info["store"])
            if key in seen:
                continue
            if info["kind"].startswith("stores") or (info["kind"] in [k.lower() for k in kinds] and info["store"] in store_ids):
                seen.add(key)
                out.append(dict(name=fname, url=url, **info))
        need = len(store_ids) * len(kinds)
        if len([o for o in out if not o["kind"].startswith("stores")]) >= need and any(o["kind"].startswith("stores") for o in out):
            break
    return out


class PublishedPrices:
    """Cerberus portal shared by several chains.  Login uses only the user name the
    state's page (gov.il/he/pages/cpfta_prices_regulations) publishes for public
    access; the password is empty by design."""
    BASE = "https://url.publishedprices.co.il"

    def __init__(self, user):
        import http.cookiejar
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.op.addheaders = [("User-Agent", UA)]
        tok = self._tok(self._get("/login"))
        body = urllib.parse.urlencode(dict(username=user, password="", csrftoken=tok, r="")).encode()
        self.op.open(urllib.request.Request(self.BASE + "/login/user", data=body), timeout=60).read()
        time.sleep(PAUSE)
        self.tok = self._tok(self._get("/file"))

    def _get(self, path):
        d = self.op.open(self.BASE + path, timeout=90).read().decode("utf-8", "replace")
        time.sleep(PAUSE)
        return d

    @staticmethod
    def _tok(page):
        return re.search(r'csrftoken" content="([^"]+)', page).group(1)

    def listing(self):
        body = ("sEcho=1&iColumns=5&sColumns=,,,,&iDisplayStart=0&iDisplayLength=5000&mDataProp_0=fname&sSearch="
                "&iSortingCols=0&cd=%2F&csrftoken=" + self.tok).encode()
        d = json.loads(self.op.open(urllib.request.Request(self.BASE + "/file/json/dir", data=body), timeout=90).read())
        time.sleep(PAUSE)
        return d["aaData"]

    def fetch(self, name):
        for i in range(3):
            try:
                data = self.op.open(self.BASE + "/file/d/" + urllib.parse.quote(name), timeout=120).read()
                time.sleep(PAUSE)
                return data
            except Exception:
                time.sleep(2 * (i + 1))
        raise RuntimeError("download failed " + name)


def http_post(url, data, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                out = r.read()
            time.sleep(PAUSE)
            return out
        except Exception as e:  # noqa
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError("POST failed %s: %s" % (url, last))


def list_laib(chain_key):
    def lister(store_ids, kinds=("PriceFull", "PromoFull")):
        c = CHAINS[chain_key]
        files = json.loads(http_get("https://laibcatalog.co.il/webapi/api/getfiles?edi=" + c["id"], binary=False))
        out = []
        for f in files:
            info = parse_name(f["fileName"])
            if not info or info["chain"] != c["id"]:
                continue
            if info["kind"].startswith("stores") or (info["kind"] in [k.lower() for k in kinds] and info["store"] in store_ids):
                out.append(dict(name=f["fileName"], url="https://laibcatalog.co.il/webapi/%s/%s" % (c["id"], urllib.parse.quote(f["fileName"])), **info))
        return out
    return lister


def list_bina(chain_key):
    def lister(store_ids, kinds=("PriceFull", "PromoFull")):
        c = CHAINS[chain_key]
        base = "https://%s.binaprojects.com" % c["bina"]
        want = {"PriceFull": 4, "PromoFull": 5}
        out = []
        for ftype in [1] + [want[k] for k in kinds if k in want]:
            rows = json.loads(http_post(base + "/MainIO_Hok.aspx", {"WStore": 0, "WDate": "", "WFileType": ftype}).decode("utf-8", "replace"))
            for r in rows:
                info = parse_name(r["FileNm"])
                if not info:
                    continue
                if not c["id"]:
                    c["id"] = info["chain"]
                if info["chain"] != c["id"]:
                    continue
                if info["kind"].startswith("stores") or info["store"] in store_ids:
                    out.append(dict(name=r["FileNm"], url=base + "/Download/" + r["FileNm"], **info))
        return out
    return lister


def list_pp(chain_key):
    def lister(store_ids, kinds=("PriceFull", "PromoFull")):
        pp = PublishedPrices(CHAINS[chain_key]["pp_user"])
        out = []
        lst = pp.listing()
        if not CHAINS[chain_key]["id"]:
            import collections
            CHAINS[chain_key]["id"] = collections.Counter(
                (parse_name(f["fname"]) or {}).get("chain") for f in lst).most_common(1)[0][0]
        for f in lst:
            info = parse_name(f["fname"])
            if not info or info["chain"] != CHAINS[chain_key]["id"]:
                continue
            if info["kind"].startswith("stores") or (info["kind"] in [k.lower() for k in kinds] and info["store"] in store_ids):
                out.append(dict(name=f["fname"], url=None, fetch=(lambda n=f["fname"]: pp.fetch(n)), **info))
        return out
    return lister


LISTERS = {**{k: list_pp(k) for k in CHAINS if CHAINS[k].get("pp_user")},
           **{k: list_laib(k) for k in CHAINS if CHAINS[k].get("laib")},
           **{k: list_bina(k) for k in CHAINS if CHAINS[k].get("bina")}, "shufersal": list_shufersal, "carrefour": list_carrefour, "hazihinam": list_hazihinam}

# --------------------------------------------------------------------------
# database
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS chains(
  id TEXT PRIMARY KEY, key TEXT, name TEXT, home TEXT, online_url TEXT);
CREATE TABLE IF NOT EXISTS branches(
  id INTEGER PRIMARY KEY, chain_id TEXT, sub_id INTEGER, store_id INTEGER,
  name TEXT, address TEXT, city_code TEXT, city TEXT, zip TEXT, store_type INTEGER,
  lat REAL, lon REAL, prices_at INTEGER, promos_at INTEGER,
  UNIQUE(chain_id, sub_id, store_id));
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, key TEXT UNIQUE, barcode TEXT, chain_id TEXT, name TEXT,
  manufacturer TEXT, unit TEXT, qty REAL, weighted INTEGER, nchains INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS prices(
  branch_id INTEGER, item_id INTEGER, price REAL, unit_price REAL, upd INTEGER,
  PRIMARY KEY(branch_id, item_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS promos(
  branch_id INTEGER, promo_id TEXT, description TEXT, start INTEGER, end INTEGER,
  club_only INTEGER, coupon INTEGER, min_purchase REAL, restrictions TEXT,
  multi_ok INTEGER, hours TEXT, days TEXT,
  PRIMARY KEY(branch_id, promo_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS promo_items(
  branch_id INTEGER, promo_id TEXT, item_id INTEGER, min_qty REAL, price REAL,
  discount_rate REAL, reward_type INTEGER, gift INTEGER);
CREATE INDEX IF NOT EXISTS promo_items_k ON promo_items(branch_id, item_id);
CREATE TABLE IF NOT EXISTS files(
  name TEXT PRIMARY KEY, kind TEXT, branch_id INTEGER, bytes INTEGER, rows INTEGER,
  loaded_at INTEGER, secs REAL);
"""


def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def to_epoch(s):
    if not s:
        return None
    s = s.strip().replace("T", " ")[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            d = datetime.strptime(s, fmt)
            if d.year < 1975 or d.year > 2100:      # placeholders like 0001-01-01
                return None
            return int(d.timestamp())
        except (ValueError, OverflowError, OSError):
            pass
    return None


def ffloat(s):
    try:
        return float(str(s).strip().replace(",", ""))
    except Exception:
        return None


# --------------------------------------------------------------------------
# XML helpers (tag-name tolerant, streaming)
# --------------------------------------------------------------------------
def read_gz(data):
    if data[:2] == b"\x1f\x8b":
        return gzip.decompress(data)
    return data


def child_map(el):
    d = {}
    for c in el:
        if len(c) == 0:
            d[c.tag.strip().lower()] = (c.text or "").strip()
    return d


def pick(d, *names, default=""):
    for n in names:
        v = d.get(n.lower())
        if v not in (None, ""):
            return v
    return default


def iter_elems(raw, tag):
    """stream elements called `tag` (case-insensitive) from raw xml bytes."""
    tag = tag.lower()
    for ev, el in ET.iterparse(io.BytesIO(raw), events=("end",)):
        if el.tag.strip().lower() == tag:
            yield el
            el.clear()


def header_ids(raw):
    """ChainID / SubChainID / StoreID from the first lines of a price/promo file."""
    head = raw[:3000].decode("utf-8", "ignore")
    g = lambda t: (re.search(r"<%s>\s*(\d+)\s*</%s>" % (t, t), head, re.I) or [None, None])[1]
    return g("ChainID"), g("SubChainID"), g("StoreID")


def item_key(chain_id, code, itype, weighted):
    code = re.sub(r"\D", "", code or "") if re.fullmatch(r"[\d\s]+", code or "") else (code or "").strip()
    if not code:
        return None, None
    if code.isdigit() and len(code) >= 8 and itype in ("1", "") and not code.startswith("2") and weighted != "1":
        bc = code.lstrip("0").zfill(13) if len(code.lstrip("0")) <= 13 else code
        return bc, bc
    return "%s:%s" % (chain_id, code), None


# --------------------------------------------------------------------------
# loaders
# --------------------------------------------------------------------------
def load_stores(db, chain_id, raw, localities):
    n = 0
    cur = db.cursor()
    root = ET.fromstring(raw)
    for sc in root.iter():
        if sc.tag.strip().lower() != "subchain":
            continue
        subd = child_map(sc)
        sub_id = int(pick(subd, "SubChainID", default="0") or 0)
        for st in sc.iter():
            if st.tag.strip().lower() != "store":
                continue
            d = child_map(st)
            sid = pick(d, "StoreID")
            if not sid.isdigit():
                continue
            city_code = pick(d, "City")
            city = localities.get(city_code.strip().zfill(4), "") if city_code.strip().isdigit() else city_code
            cur.execute(
                "INSERT INTO branches(chain_id,sub_id,store_id,name,address,city_code,city,zip,store_type) VALUES(?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(chain_id,sub_id,store_id) DO UPDATE SET name=excluded.name,address=excluded.address,"
                "city_code=excluded.city_code,city=excluded.city,zip=excluded.zip,store_type=excluded.store_type",
                (chain_id, sub_id, int(sid), pick(d, "StoreName"), pick(d, "Address"), city_code, city,
                 pick(d, "ZIPCode"), int(pick(d, "StoreType", default="0") or 0)))
            n += 1
    db.commit()
    return n


def branch_id(db, chain_id, sub, store):
    r = db.execute("SELECT id FROM branches WHERE chain_id=? AND sub_id=? AND store_id=?", (chain_id, sub, store)).fetchone()
    if r:
        return r[0]
    db.execute("INSERT INTO branches(chain_id,sub_id,store_id,name) VALUES(?,?,?,?)", (chain_id, sub, store, ""))
    return db.execute("SELECT id FROM branches WHERE chain_id=? AND sub_id=? AND store_id=?", (chain_id, sub, store)).fetchone()[0]


class ItemCache:
    def __init__(self, db):
        self.db = db
        self.map = dict(db.execute("SELECT key,id FROM items"))

    def get(self, key, barcode, chain_id, d):
        i = self.map.get(key)
        if i is not None:
            return i
        cur = self.db.execute(
            "INSERT INTO items(key,barcode,chain_id,name,manufacturer,unit,qty,weighted) VALUES(?,?,?,?,?,?,?,?)",
            (key, barcode, None if barcode else chain_id, pick(d, "ItemName", "ItemNm"),
             pick(d, "ManufacturerName", "ManufactureName"),
             pick(d, "UnitOfMeasure", "UnitQty").strip(), ffloat(pick(d, "Quantity")),
             1 if pick(d, "bIsWeighted") == "1" else 0))
        self.map[key] = cur.lastrowid
        return cur.lastrowid


def load_prices(db, cache, raw, chain_id, bid):
    rows = []
    for el in iter_elems(raw, "Item"):
        d = child_map(el)
        key, bc = item_key(chain_id, pick(d, "ItemCode"), pick(d, "ItemType"), pick(d, "bIsWeighted"))
        price = ffloat(pick(d, "ItemPrice"))
        if not key or price is None or price <= 0:
            continue
        iid = cache.get(key, bc, chain_id, d)
        rows.append((bid, iid, price, ffloat(pick(d, "UnitOfMeasurePrice")), to_epoch(pick(d, "PriceUpdateTime"))))
    db.execute("DELETE FROM prices WHERE branch_id=?", (bid,))
    db.executemany("INSERT OR REPLACE INTO prices VALUES(?,?,?,?,?)", rows)
    return len(rows)


def load_promos(db, cache, raw, chain_id, bid):
    db.execute("DELETE FROM promos WHERE branch_id=?", (bid,))
    db.execute("DELETE FROM promo_items WHERE branch_id=?", (bid,))
    n = 0
    for el in iter_elems(raw, "Promotion"):
        d = child_map(el)
        pid = pick(d, "PromotionID")
        if not pid:
            continue
        clubs = [(c.text or "").strip() for c in el.iter() if c.tag.strip().lower() == "clubid"]
        club_only = 1 if any(c not in ("", "0") for c in clubs) else 0
        minp = None
        items = []
        for g in el.iter():
            if g.tag.strip().lower() != "group":
                continue
            gd = child_map(g)
            gmin = ffloat(pick(gd, "MinPurchaseAmount"))
            if gmin:
                minp = gmin
            for pi in g.iter():
                if pi.tag.strip().lower() != "promotionitem":
                    continue
                p = child_map(pi)
                key, bc = item_key(chain_id, pick(p, "ItemCode"), pick(p, "ItemType"), pick(p, "bIsWeighted"))
                if not key:
                    continue
                iid = cache.map.get(key)
                if iid is None:        # promo on an item with no price here: ignore
                    continue
                items.append((bid, pid, iid, ffloat(pick(p, "MinQty")), ffloat(pick(p, "DiscountedPrice")),
                              ffloat(pick(p, "DiscountRate")), int(ffloat(pick(p, "RewardType")) or 0),
                              1 if pick(d, "IsGiftItem") == "1" else 0))
        if not items:
            continue
        db.execute("INSERT OR REPLACE INTO promos VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (bid, pid, pick(d, "PromotionDescription"), to_epoch(pick(d, "PromotionStartDateTime")),
                    to_epoch(pick(d, "PromotionEndDateTime")), club_only, 1 if pick(d, "AdditionalIsCoupon") == "1" else 0,
                    minp, pick(d, "AdditionalRestrictions") or pick(d, "Remarks"),
                    1 if pick(d, "AllowMultipleDiscounts") == "1" else 0,
                    (pick(d, "PromotionStartHour") + "-" + pick(d, "PromotionEndHour")).strip("-"), pick(d, "PromotionDays")))
        db.executemany("INSERT INTO promo_items VALUES(?,?,?,?,?,?,?,?)", items)
        n += 1
    return n


def load_localities():
    p = os.path.join(HERE, "data", "localities_il.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return {}


def ingest_file(db, cache, chain_key, f, raw, localities):
    """load one downloaded file (bytes already decompressed)."""
    cid = CHAINS[chain_key]["id"]
    t0 = time.time()
    kind = f["kind"]
    if kind.startswith("stores"):
        rows = load_stores(db, cid, raw, localities)
        bid = None
    else:
        _, sub, store = header_ids(raw)
        # the file NAME is canonical (Carrefour headers sometimes carry another StoreID)
        sub = f["sub"] if f["sub"] is not None else int(sub)
        store = f["store"] if f["store"] is not None else int(store)
        bid = branch_id(db, cid, sub, store)
        if kind.startswith("price"):
            rows = load_prices(db, cache, raw, cid, bid)
            db.execute("UPDATE branches SET prices_at=? WHERE id=?", (to_epoch(f["ts"][:8] + " " + f["ts"][8:10] + ":" + f["ts"][10:12]) or int(time.time()), bid))
        else:
            rows = load_promos(db, cache, raw, cid, bid)
            db.execute("UPDATE branches SET promos_at=? WHERE id=?", (to_epoch(f["ts"][:8] + " " + f["ts"][8:10] + ":" + f["ts"][10:12]) or int(time.time()), bid))
    db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?)",
               (f["name"], kind, bid, len(raw), rows, int(time.time()), round(time.time() - t0, 2)))
    db.commit()
    return rows


def run_chain(db, chain_key, n_branches, localities, store_ids=None):
    c = CHAINS[chain_key]
    if not c["id"]:
        LISTERS[chain_key]([], kinds=())
    db.execute("INSERT OR REPLACE INTO chains VALUES(?,?,?,?,?)", (c["id"], chain_key, c["name"], c["home"], c["online"]))
    # 1. stores first, to choose branches that have real data
    lister = LISTERS[chain_key]
    if not store_ids:
        # stores file gives the branch list; pick the first n_branches that have a PriceFull listing
        stores_f = [f for f in lister([], kinds=()) if f["kind"].startswith("stores")] if chain_key != "carrefour" else \
                   [f for f in lister([], kinds=()) if f["kind"] == "stores"]
        if not stores_f:
            raise SystemExit("no stores file for " + chain_key)
        newest = max(stores_f, key=lambda f: f["ts"])
        stores_f = [newest]
        raw = read_gz(newest["fetch"]() if newest.get("fetch") else http_get(newest["url"]))
        cache = ItemCache(db)
        ingest_file(db, cache, chain_key, stores_f[0], raw, localities)
        cand = [r[0] for r in db.execute("SELECT store_id FROM branches WHERE chain_id=? ORDER BY store_type!=1, store_id", (c["id"],))]
        if n_branches >= len(cand):
            store_ids = sorted(set(cand))
        else:                                  # a sample: spread across the list (different cities)
            step = max(1, len(cand) // n_branches)
            store_ids = cand[::step][:n_branches]
    print("[%s] branches picked: %s" % (chain_key, store_ids))
    latest = {}
    for f in lister(store_ids):          # newest file per (kind, branch): the full file is the truth
        k = (f["kind"], f["store"])
        if k not in latest or f["ts"] > latest[k]["ts"]:
            latest[k] = f
    files = sorted(latest.values(), key=lambda f: (f["kind"], f["store"] or 0))
    cache = ItemCache(db)
    totals = dict(files=0, bytes=0, price_rows=0, promo_rows=0, secs=0.0)
    t_all = time.time()
    for f in files:
        if f["kind"].startswith("stores"):
            continue
        if db.execute("SELECT 1 FROM files WHERE name=?", (f["name"],)).fetchone():
            print("  skip (already loaded)", f["name"])
            continue
        gz = f["fetch"]() if f.get("fetch") else http_get(f["url"])
        raw = read_gz(gz)
        rows = ingest_file(db, cache, chain_key, f, raw, localities)
        totals["files"] += 1
        totals["bytes"] += len(gz)
        totals["price_rows" if f["kind"].startswith("price") else "promo_rows"] += rows
        print("  %-60s gz=%7d raw=%8d rows=%d" % (f["name"], len(gz), len(raw), rows))
    totals["secs"] = round(time.time() - t_all, 1)
    return totals


def ingest_dir(db, chain_key, d, localities):
    """offline: load already-downloaded files (used by tests / fixtures)."""
    cache = ItemCache(db)
    c = CHAINS[chain_key]
    db.execute("INSERT OR REPLACE INTO chains VALUES(?,?,?,?,?)", (c["id"], chain_key, c["name"], c["home"], c["online"]))
    names = sorted(os.listdir(d), key=lambda n: (0 if n.lower().startswith("stores") else 1, n))
    for n in names:
        info = parse_name(n)
        if not info:
            continue
        raw = read_gz(open(os.path.join(d, n), "rb").read())
        ingest_file(db, cache, chain_key, dict(name=n, **info), raw, localities)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chain", choices=sorted(CHAINS))
    ap.add_argument("--branches", type=int, default=3)
    ap.add_argument("--stores", help="comma list of store ids (overrides --branches)")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--chains", action="store_true")
    a = ap.parse_args()
    if a.chains or not a.chain:
        for k, v in CHAINS.items():
            print(k, v["id"], v["name"], v["home"])
        return
    db = open_db(a.db)
    ids = [int(x) for x in a.stores.split(",")] if a.stores else None
    t = run_chain(db, a.chain, a.branches, load_localities(), ids)
    print("[%s] %s" % (a.chain, json.dumps(t)))


if __name__ == "__main__":
    main()
