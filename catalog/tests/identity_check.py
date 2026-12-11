"""python -m catalog.tests.identity_check   (builds a tiny catalogue in a temporary folder; no real data needed)"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from array import array

from catalog import identity as I

folder = tempfile.mkdtemp()
db = os.path.join(folder, "c.db")
con = sqlite3.connect(db)
con.execute("CREATE TABLE products (store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT,"
            " brand TEXT, category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT DEFAULT '', attrs TEXT DEFAULT '')")


def add(store, sku, title, price, vertical="pharma", specs=""):
    con.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,1,0,?,'')", (store, store, sku, title, price, "", "", "", "", vertical, specs))


GOOD = "7290001234563"            # valid GS1 check digits
GOOD2 = "7290001234570"
add("s1", "a1", "שמפו חיזוק הרבליסטה 500 מ״ל", 40, specs="ean:" + GOOD)
add("s2", "b1", "Herbaliste shampoo 500ML", 45, specs="ean:" + GOOD)                            # barcode joins, titles differ
add("s1", "a2", "קרם גוף לבידו 400 מ״ל", 50, specs="ean:" + GOOD2)
add("s2", "b2", "קרם גוף לבידו 250 מ״ל", 35, specs="ean:" + GOOD2)                              # same barcode, size differs: not joined
add("s1", "a3", "בושם ורסצה ארוס בלאק לגבר אדט 100 מ״ל", 250)
add("s2", "b3", "ורסצה ארוס בלאק לגבר 100 מל אדט", 240)                                              # same title after normalising: joined
add("s3", "c3", "ורסצה ארוס בלאק לגבר 200 מל אדט", 330)                                              # other size: not joined
add("s3", "c4", "מארז ורסצה ארוס בלאק לגבר 100 מל אדט", 300)                                        # pack word: not joined
add("s1", "a4", "משחת שיניים סנסודיין פרשמינט מקורי", 20)
add("s2", "b4", "משחת שיניים סנסודיין פרשמינט מקורי", 90)
add("s3", "c5", "משחת שיניים סנסודיין פרשמינט מקורי", 22)                                       # price outlier (90) is left out
add("s1", "l1", "לגו סיטי כבאית 60482", 40, "games")
add("s2", "l2", "LEGO City Fire 60482 לגו", 49, "games")                                        # set number joins
add("s1", "e1", "טלוויזיה Samsung QE85Q60D 85 אינץ", 8000, "electronics")
add("s2", "e2", "טלוויזיה Samsung QE85Q60D 85 אינץ", 8100, "electronics")                       # electronics is not this module's
add("s1", "f1", "0000006007724", 10, "games", "")
add("s1", "d1", "מסכה לשיער אולייר 300 מל", 80)
add("s1", "d2", "מסכה לשיער אולייר 300 מל", 82)
add("s2", "d3", "מסכה לשיער אולייר 300 מל", 81)                                                 # two rows of one store: that store is left out
con.commit()
con.close()

ok = True


def check(name, cond):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    ok = ok and bool(cond)


ident, report = I.build(db)


def together(*keys):
    ids = {ident.get(k, (None,))[0] for k in keys}
    return None not in ids and len(ids) == 1


check("barcode joins whatever the titles say", together(("s1", "a1"), ("s2", "b1")))
check("same barcode, different size is not joined", ("s1", "a2") not in ident)
check("same title after normalising is joined", together(("s1", "a3"), ("s2", "b3")))
check("another size is not joined", ("s3", "c3") not in ident)
check("a pack word on one side is not joined", ("s3", "c4") not in ident)
check("price outlier stays out, the others join", together(("s1", "a4"), ("s3", "c5")) and ("s2", "b4") not in ident)
check("LEGO set number joins", together(("s1", "l1"), ("s2", "l2")))
check("electronics is left to its own engine", ("s1", "e1") not in ident)
check("a store with two rows under one key is left out", not any(k in ident for k in (("s1", "d1"), ("s1", "d2"), ("s2", "d3"))))
check("rung is recorded", ident[("s1", "a1")][1] == "barcode" and ident[("s1", "a3")][1] == "title" and ident[("s1", "l1")][1] == "code")

core, size, conc, gender, pack = I.parse_title("בושם לאישה 100 מ״ל או דה פרפיום")
check("parse: size, concentration, gender", (100.0, "ml") in size and conc == {"edp"} and gender == {"f"} and not pack)
check("parse: litres become ml", (1500.0, "ml") in I.parse_title("שמפו 1.5 ליטר")[1])
check("parse: tablets are not capsules", I.parse_title("ויטמין 60 טבליות")[1] != I.parse_title("ויטמין 60 כמוסות")[1])
check("parse: tester is a pack", I.parse_title("טסטר ורסצה")[4])

out = os.path.join(folder, "identity.db")
I.write(ident, out)
loaded = I.load(out)
check("sidecar round trip", loaded[("s1", "a3")] == ident[("s1", "a3")][0])
check("missing sidecar is an empty answer", I.load(os.path.join(folder, "nope.db")) == {})

g = array("i", [1, 1, 2, 3, 4, 4])
merged = I.union_groups(g, {0: 99, 2: 99, 5: 77, 3: 77})
check("union_groups joins groups and keeps old ones together", len({g[0], g[1], g[2]}) == 1 and len({g[3], g[4], g[5]}) == 1 and g[0] != g[3] and merged == 2)
sys.exit(0 if ok else 1)
