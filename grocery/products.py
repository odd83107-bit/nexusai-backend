"""grocery/products.py - the product layer on top of ingest.

Key = barcode: the same EAN is the same product in every chain.  Builds table
`products` (clean name, brand, size, category, #chains, price range) and the
"equivalent" class for own-label / weighted items.

  python products.py --db grocery.db            # build
  python products.py --db grocery.db --coverage # coverage report
Python 3.9.
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- category tree (proposal): (path, keywords).  First match wins; order = specific first.
CATEGORIES = [
    ("חלב וביצים > חלב", ["חלב ", "חלב‏", "משקה סויה", "משקה שקדים", "משקה שיבולת"]),
    ("חלב וביצים > ביצים", ["ביצים", "ביצה"]),
    ("חלב וביצים > גבינות", ["קוטג", "גבינה", "גבינת", "לבנה", "מוצרלה", "צהובה", "שמנת", "בולגרית", "פטה", "ריקוטה", "גבינ"]),
    ("חלב וביצים > יוגורט ומעדנים", ["יוגורט", "מעדן", "דנונה", "דנונה", "אקטיביה", "מילקי", "גבי", "לבן ", "שוקו", "חמאה", "מרגרינה"]),
    ("מאפים ולחם > לחם", ["לחם", "פיתה", "פיתות", "לחמניות", "לחמנייה", "בגט", "חלה", "טורטייה", "מאפה"]),
    ("בשר ועוף ודגים > עוף והודו", ["עוף", "שניצל", "חזה ", "הודו", "כנפיים", "שוק "]),
    ("בשר ועוף ודגים > בשר", ["בקר", "אנטריקוט", "סטייק", "קבב", "נקניק", "נקניקיות", "המבורגר", "טחון", "כבש"]),
    ("בשר ועוף ודגים > דגים", ["דג ", "דגים", "סלמון", "טונה", "טילאפיה", "מושט", "הרינג", "סרדין", "פילה אמנון"]),
    ("פירות וירקות > ירקות", ["עגבני", "מלפפון", "גזר", "בצל", "תפוח אדמה", "פלפל", "חסה", "כרוב", "חציל", "קישוא", "ברוקולי", "כרובית", "סלק", "תירס טרי", "שום ", "פטרוזיליה", "כוסברה", "נענע", "שמיר", "בטטה"]),
    ("פירות וירקות > פירות", ["תפוח", "בננ", "תפוז", "אבטיח", "אבוקדו", "ענבים", "לימון", "אגס", "נקטרינ", "אפרסק", "מנגו", "אשכולית", "קלמנטינ", "רימון", "תות", "אננס", "מלון", "שזיף"]),
    ("שימורים ויבשים > אורז פסטה ודגנים", ["אורז", "פסטה", "ספגטי", "פוזילי", "פנה", "קוסקוס", "בורגול", "קמח", "קורנפלקס", "דגני", "גרנולה", "שיבולת שועל", "קינואה", "עדשים", "חומוס יבש", "אטריות"]),
    ("שימורים ויבשים > שימורים ורטבים", ["שימורי", "תירס", "טונה", "רסק", "רוטב", "קטשופ", "מיונז", "חרדל", "חומוס ", "טחינה", "זיתים", "מלפפונים חמוצים", "פולי", "פטריות"]),
    ("שימורים ויבשים > שמנים ותבלינים", ["שמן", "סוכר", "מלח", "פלפל שחור", "תבלין", "אבקת", "קינמון", "פפריקה", "כמון", "קורנפלור", "אבקת אפייה", "סילאן", "דבש", "ריבה"]),
    ("חטיפים וממתקים", ["חטיף", "במבה", "ביסלי", "שוקולד", "ממתק", "סוכריות", "עוגיות", "וופל", "פופקורן", "צ'יפס", "פיצוחים", "אגוזים", "שקדים", "גומי", "מסטיק", "עוגה", "ביסקוויט", "קרקר"]),
    ("שתייה > קפה ותה", ["קפה", "נס ", "נמס", "תה ", "תה‏", "נענע יבשה", "אספרסו", "קפסולות"]),
    ("שתייה > משקאות קלים ומים", ["קולה", "פפסי", "ספרייט", "פאנטה", "מיץ", "סודה", "מים ", "מי עדן", "נביעות", "משקה", "מלבין", "תרכיז", "אנרג'י", "שוופס"]),
    ("שתייה > אלכוהול", ["בירה", "יין ", "וודקה", "ויסקי", "ערק", "ברנדי", "קוניאק", "ג'ין", "רום "]),
    ("קפואים", ["קפוא", "גלידה", "גלידת", "פיצה קפואה", "ירקות קפואים", "בצק עלים", "קפואה"]),
    ("ניקיון ובית > ניקיון", ["אקונומיקה", "מרכך", "אבקת כביסה", "נוזל כלים", "נוזל ניקוי", "מנקה", "סבון כלים", "ג'ל כביסה", "מגבונ", "נייר טואלט", "נייר סופג", "שקיות", "אשפה", "כביסה", "ספוג", "מפיות", "נרות"]),
    ("טיפוח ובריאות", ["שמפו", "סבון", "משחת שיניים", "דאודורנט", "מברשת שיניים", "קרם", "תחבושות", "טמפונים", "חיתולים", "מוצץ", "מטרנה", "תמ\"ל", "וויטמין", "שיער", "גילוח"]),
    ("חיות מחמד", ["לכלב", "לחתול", "מזון לחתול", "מזון לכלב", "חול לחתולים"]),
]

SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ק\"ג|קילו|ק״ג|קג|גרם|גר'|גר|ג'|מ\"ל|מ״ל|מל|ליטר|ל'|ל|יח'|יחידות|יח|מ\"ר|ק\"ל)(?![א-ת])")
UNIT_NORM = {"ק\"ג": "kg", "קילו": "kg", "ק״ג": "kg", "קג": "kg", "גרם": "g", "גר'": "g", "גר": "g", "ג'": "g",
             "מ\"ל": "ml", "מ״ל": "ml", "מל": "ml", "ליטר": "l", "ל'": "l", "ל": "l", "יח'": "unit", "יחידות": "unit", "יח": "unit"}
CLEAN_WS = re.compile(r"\s+")


def clean_name(n):
    n = (n or "").replace("‏", "").replace("‎", "").replace('""', '"')
    n = CLEAN_WS.sub(" ", n).strip(" -,.")
    return n


def categorize(name):
    s = " " + (name or "") + " "
    for path, kws in CATEGORIES:
        for k in kws:
            if k in s:
                return path
    return "אחר"


def size_of(name, qty, unit):
    """-> (amount_in_base_unit, base_unit) ; g/ml/unit."""
    m = SIZE_RE.search(name or "")
    if m:
        v = float(m.group(1).replace(",", "."))
        u = UNIT_NORM.get(m.group(2))
        if u == "kg":
            return v * 1000, "g"
        if u == "l":
            return v * 1000, "ml"
        if u:
            return v, u
    u = (unit or "").strip()
    if qty:
        if u in ("גרם", "ג'", "גר"):
            return qty, "g"
        if u in ("מ\"ל", "מל", "מיליליטר"):
            return qty, "ml"
        if u in ("ק\"ג", "קג", "קילו", "ק״ג"):
            return qty * 1000, "g"
        if u in ("ליטר", "ל'"):
            return qty * 1000, "ml"
        if u.startswith("יח"):
            return qty, "unit"
    return None, None


def build(db):
    db.executescript("""
    DROP TABLE IF EXISTS products;
    CREATE TABLE products(item_id INTEGER PRIMARY KEY, barcode TEXT, name TEXT, brand TEXT, category TEXT,
        size REAL, size_unit TEXT, weighted INTEGER, own_label INTEGER, nchains INTEGER, nbranches INTEGER,
        min_price REAL, max_price REAL);
    CREATE INDEX products_cat ON products(category);
    """)
    n_ch = {r[0]: r[1] for r in db.execute(
        "SELECT p.item_id, COUNT(DISTINCT b.chain_id) FROM prices p JOIN branches b ON b.id=p.branch_id GROUP BY p.item_id")}
    stats = {r[0]: r[1:] for r in db.execute(
        "SELECT item_id, COUNT(*), MIN(price), MAX(price) FROM prices GROUP BY item_id")}
    rows = []
    for iid, key, bc, name, manu, unit, qty, w in db.execute(
            "SELECT id,key,barcode,name,manufacturer,unit,qty,weighted FROM items"):
        nm = clean_name(name)
        sz, su = size_of(nm, qty, unit)
        brand = clean_name(manu).strip(", ")
        nb, mn, mx = stats.get(iid, (0, None, None))
        rows.append((iid, bc, nm, brand if brand not in ("", ",", "לא ידוע") else None, categorize(nm), sz, su,
                     int(w or 0), 1 if bc is None else 0, n_ch.get(iid, 0), nb, mn, mx))
    db.executemany("INSERT INTO products VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.commit()
    return len(rows)


def coverage(db):
    out = []
    tot = db.execute("SELECT COUNT(*) FROM products WHERE barcode IS NOT NULL").fetchone()[0]
    out.append("ברקודים כלליים: %d" % tot)
    for k in (1, 2, 3, 4, 5):
        n = db.execute("SELECT COUNT(*) FROM products WHERE barcode IS NOT NULL AND nchains>=?", (k,)).fetchone()[0]
        out.append("  נמכרים ב-%d+ רשתות: %d (%.1f%%)" % (k, n, 100.0 * n / max(tot, 1)))
    own = db.execute("SELECT COUNT(*) FROM products WHERE barcode IS NULL").fetchone()[0]
    out.append("קודים פנימיים של רשת (שקילה, תוצרת עצמית, מאפייה): %d" % own)
    out.append("קטגוריות:")
    for c, n in db.execute("SELECT category, COUNT(*) FROM products GROUP BY 1 ORDER BY 2 DESC"):
        out.append("  %-34s %d" % (c, n))
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "grocery.db"))
    ap.add_argument("--coverage", action="store_true")
    a = ap.parse_args()
    d = sqlite3.connect(a.db)
    if not a.coverage:
        print("products:", build(d))
    print(coverage(d))
