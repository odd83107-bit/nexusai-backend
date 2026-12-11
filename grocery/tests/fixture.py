"""Small hand-made grocery database for tests (no live downloads)."""
from __future__ import annotations
import os, sqlite3, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ingest, products  # noqa: E402

GEO = {"תל אביב - יפו": [32.0853, 34.7818], "רמת גן": [32.0684, 34.8248], "חיפה": [32.794, 34.9896]}
NOW = int(time.mktime((2026, 12, 10, 12, 0, 0, 0, 0, -1)))
PRICES_AT = int(time.mktime((2026, 12, 10, 4, 30, 0, 0, 0, -1)))

# (barcode or None, name, base price, weighted, unit text, qty)
P = [
 ("7290000000001", "חלב תנובה 3% 1 ליטר", 6.9, 0), ("7290000000002", "חלב טרה 3% 1 ליטר", 6.5, 0),
 ("7290000000003", "חלב תנובה 1% 1 ליטר", 6.9, 0), ("7290000000004", "חלב שופרסל 3% 1 ליטר", 5.9, 0),
 ("7290000000005", "לחם אחיד פרוס 750 גרם", 7.5, 0), ("7290000000006", "לחם קמח מלא פרוס 750 גרם", 11.9, 0),
 ("7290000000007", "ביצים L תבנית 12 יחידות", 14.9, 0), ("7290000000008", "ביצים M תבנית 12 יחידות", 13.9, 0),
 ("7290000000009", "ביצים L תבנית 18 יחידות", 21.9, 0),
 ("7290000000010", "קוטג' תנובה 250 גרם", 5.9, 0), ("7290000000011", "קוטג' שטראוס 250 גרם", 5.5, 0),
 ("7290000000012", "קפה נמס עלית 200 גרם", 24.9, 0), ("7290000000013", "קפה נמס עלית 100 גרם", 14.9, 0),
 ("7290000000014", "קפה נמס נסקפה גולד 200 גרם", 29.9, 0), ("7290000000015", "קפה טחון עלית 200 גרם", 16.9, 0),
 ("7290000000016", "אורז בסמטי סוגת 1 ק\"ג", 12.9, 0), ("7290000000017", "אורז פרסי אוסם 1 ק\"ג", 9.9, 0),
 ("7290000000018", "שמן זית יד מרדכי 750 מ\"ל", 39.9, 0), ("7290000000019", "סוכר סוכנות 1 ק\"ג", 5.9, 0),
 ("7290000000020", "מים מינרלים נביעות 1.5 ליטר", 4.5, 0), ("7290000000021", "קולה קוקה קולה 1.5 ליטר", 8.9, 0),
 ("7290000000022", "נייר טואלט לילי 32 גלילים", 39.9, 0), ("7290000000023", "שוקולד חלב עלית 100 גרם", 6.5, 0),
 ("7290000000024", "טונה בשמן סטארקיסט 160 גרם", 9.9, 0), ("7290000000025", "פסטה ספגטי אסם 500 גרם", 6.9, 0),
 ("7290000000026", "קמח לבן שופרסל 1 ק\"ג", 4.9, 0), ("7290000000027", "יוגורט דנונה 150 גרם", 3.9, 0),
 ("7290000000028", "קפה נמס עלית 50 גרם", 9.9, 0),
 ("7290000000029", "קפה טחון שחור טורקי 200 גרם", 13.9, 0), ("7290000000030", "קפה טחון לנדוור 500 גרם", 31.9, 0),
 ("7290000000031", "פירורי לחם 500 גרם", 6.0, 0), ("7290000000032", "פורס ביצים 12 יחידות", 10.0, 0),
 ("7290000000033", "עגבניות מרוסקות 400 גרם", 3.5, 0), ("7290000000034", "קוטג' תנובה 5% 250 גרם", 6.2, 0),
 ("7290000000035", "לחם פרוס קל 500 גרם", 9.0, 0), ("7290000000036", "ביצים XL תבנית 12 יחידות", 16.9, 0),
 (None, "עגבניה", 7.9, 1), (None, "מלפפון", 6.9, 1), (None, "חזה עוף טרי", 39.9, 1), (None, "בננה", 7.5, 1),
]
CHAINS = [("111", "רשת א", "https://a.example/online", 1.00), ("222", "רשת ב", None, 0.95), ("333", "רשת ג", "https://c.example", 1.10)]
BRANCHES = [  # id, chain, store, name, city
 (1, "111", 1, "א תל אביב", "תל אביב - יפו"), (2, "111", 2, "א רמת גן", "רמת גן"), (3, "222", 1, "ב רמת גן", "רמת גן"),
 (4, "333", 1, "ג תל אביב", "תל אביב - יפו"), (5, "333", 2, "ג חיפה", "חיפה")]
MISSING = {3: {"7290000000007"}, 4: {"7290000000014"}}   # branch -> barcodes not carried


def build(path=":memory:"):
    db = ingest.open_db(path)
    for cid, name, online, _ in CHAINS:
        db.execute("INSERT INTO chains VALUES(?,?,?,?,?)", (cid, cid, name, "", online))
    for bid, cid, st, name, city in BRANCHES:
        db.execute("INSERT INTO branches(id,chain_id,sub_id,store_id,name,address,city,prices_at,promos_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (bid, cid, 1, st, name, "רחוב %d" % bid, city, PRICES_AT, PRICES_AT))
    mult = {c[0]: c[3] for c in CHAINS}
    for n, (bc, name, price, w) in enumerate(P, 1):
        key = bc or "chain:%d" % n
        db.execute("INSERT INTO items(id,key,barcode,name,manufacturer,unit,qty,weighted) VALUES(?,?,?,?,?,?,?,?)",
                   (n, key, bc, name, "", "1 ק\"ג" if w else "", 1.0 if w else None, w))
        for bid, cid, *_ in BRANCHES:
            if bc in MISSING.get(bid, ()):
                continue
            pr = round(price * mult[cid], 2)
            db.execute("INSERT INTO prices VALUES(?,?,?,?,?)", (bid, n, pr, pr if w else None, PRICES_AT))
    db.commit()
    products.build(db)
    return db


def add_promo(db, bid, pid, item_barcode, desc, min_qty, price=None, rate=None, club=0, coupon=0, gift=0, start=None, end=None):
    iid = db.execute("SELECT id FROM items WHERE barcode=?", (item_barcode,)).fetchone()[0]
    db.execute("INSERT INTO promos VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (bid, pid, desc, start, end, club, coupon, None, "", 0, "", ""))
    db.execute("INSERT INTO promo_items VALUES(?,?,?,?,?,?,?,?)", (bid, pid, iid, min_qty, price, rate, 1, gift))
    db.commit()
