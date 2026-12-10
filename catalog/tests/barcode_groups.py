"""One barcode is one item in every store: python -m catalog.tests.barcode_groups

Builds a small catalogue of made-up stores and checks how index.search(..., group_models=True) groups it:
the same barcode in five stores is one result comparing five stores, whatever each store calls the product; a UPC
and the EAN that only adds a leading zero are one item; a bundle, a refill and a tester under the same barcode stay
apart; an offer far from the others leaves the group; a made-up code (bad check digit, outside seller) groups
nothing; and in electronics the model code still decides. Exit code 0 = all as expected."""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile

ACAMOL, NUROFEN, SHAMPOO, UPC = "7290000000008", "7290000000015", "4006381333931", "036000291452"
COLUMNS = "store, store_name, sku, title, price, url, image, brand, category, vertical, in_stock, updated_at, specs, attrs"


def rows() -> list[tuple]:
    out = []

    def add(store, sku, title, price, vertical="pharma", specs="", attrs=""):
        out.append((store, "חנות " + store, sku, title, price, "https://x.test/" + store + "/" + sku, None, "", "", vertical, 1, 1765000000, specs, attrs))
    # the same barcode, five stores, five ways to write the name
    add("ph1", "a1", "אקמול 500 מ\"ג 20 קפליות", 14.9, specs="ean:" + ACAMOL)
    add("ph2", ACAMOL, "Acamol 500mg קפליות 20 יח'", 15.9)
    add("ph3", "x-77", "אקמול קפליות", 13.5, attrs='{"gtin13": "%s"}' % ACAMOL)
    add("ph4", "p4", "אקמול 20 קפליות 500 מג טבע", 16.0, specs="size:20 | ean:" + ACAMOL)
    add("ph5", "p5", "ACAMOL CAPLETS 20", 17.0, specs="barcode: " + ACAMOL)
    add("ph6", "p6", "מארז 3 אקמול 500 מ\"ג", 39.0, specs="ean:" + ACAMOL)                 # a store's bundle under the single's code
    add("ph7", "p7", "אקמול 500 מ\"ג 20 קפליות", 55.0, specs="ean:" + ACAMOL)              # far from the others
    add("ph1", "n1", "נורופן 200 מ\"ג 24 טבליות", 22.0, specs="ean:" + NUROFEN)            # another item
    add("ph2", "n2", "נורופן 200 מ\"ג 24 טבליות", 23.0)                                      # same title, no barcode
    # perfume: a tester and a refill are not the product
    add("ph1", "s1", "שמפו קרטין 500 מ\"ל", 40.0, specs="ean:" + SHAMPOO)
    add("ph2", "s2", "שמפו קרטין 500 מל", 42.0, specs="ean:" + SHAMPOO)
    add("ph3", "s3", "טסטר שמפו קרטין 500 מ\"ל", 30.0, specs="ean:" + SHAMPOO)
    add("ph4", "s4", "שמפו קרטין אריזת מילוי 500 מ\"ל", 33.0, specs="ean:" + SHAMPOO)
    # a UPC and its EAN-13
    add("ph1", UPC, "משחת שיניים לבנה 100 מ\"ל", 12.0)
    add("ph2", "0" + UPC, "משחת שיניים מלבינה", 12.9)
    # codes that are not barcodes
    add("ph1", "7290000000009", "קרם ידיים 75 מ\"ל", 20.0)                                  # bad check digit
    add("ph2", "7290000000009", "קרם ידיים לחות", 21.0)
    add("ph3", "m1", "מסכת פנים חימר", 30.0, specs="seller:external | ean:4006381333931")     # an outside seller's code
    # toy stores write the barcode inside a longer sku (games vertical only)
    add("toy1", "ISR-%s-A" % NUROFEN, "לגו סיטי תחנת משטרה", 199.0, vertical="games")
    add("toy2", "uz_%s" % NUROFEN, "LEGO City Police Station 60316", 189.0, vertical="games")
    add("ph8", "ISR-%s-A" % SHAMPOO, "קרם גוף וניל", 25.0)
    add("ph9", "uz_%s" % SHAMPOO, "קרם גוף וניל 250", 26.0)
    # electronics: the model code decides, a barcode-like sku changes nothing
    add("el1", "4006381333948", "מקרר Samsung RT42CG6004S9 סמסונג", 3000.0, vertical="electronics")
    add("el2", "e2", "מקרר סמסונג RT42CG6004S9 כסוף", 3100.0, vertical="electronics")
    return out


def main(argv: list[str]) -> int:
    work = tempfile.mkdtemp(prefix="barcode-groups-")
    db = os.path.join(work, "catalog.db")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE products (store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT, brand TEXT, "
                "category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT, attrs TEXT)")
    con.executemany("INSERT INTO products (%s) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)" % COLUMNS, rows())
    con.commit()
    con.close()
    from .. import index
    index.DB_PATH = db
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)
        if not ok:
            failed.append(name)

    def groups(query: str, vertical: str | None = "pharma") -> list[list[str]]:
        return [sorted([h["store"]] + [o["store"] for o in h.get("other_offers", [])])
                for h in index.search(query, 20, vertical=vertical, group_models=True)]
    try:
        check("the fixture loads", index.load() == len(rows()))
        g = groups("אקמול")
        check("one barcode in five stores is one result comparing five stores", ["ph1", "ph2", "ph3", "ph4", "ph5"] in g, str(g))
        check("a bundle under the same barcode stands alone", ["ph6"] in g, str(g))
        check("an offer far from the others leaves the group", ["ph7"] in g, str(g))
        g = groups(ACAMOL)
        check("the barcode itself, typed, finds the item", any("ph1" in x for x in g), str(g))
        g = groups("נורופן")
        check("the same title without a barcode is not joined to a barcode", sorted(g) == [["ph1"], ["ph2"]], str(g))
        g = groups("שמפו קרטין")
        check("two stores, one barcode: compared", ["ph1", "ph2"] in g, str(g))
        check("a tester and a refill under that barcode stay apart", ["ph3"] in g and ["ph4"] in g, str(g))
        g = groups("משחת שיניים")
        check("a UPC and the EAN with a leading zero are one item", g == [["ph1", "ph2"]], str(g))
        g = groups("קרם ידיים")
        check("a code with a wrong check digit groups nothing", sorted(g) == [["ph1"], ["ph2"]], str(g))
        g = groups("לגו", "games")
        check("games: a barcode inside a longer sku joins two toy stores", g == [["toy1", "toy2"]], str(g))
        g = groups("קרם גוף")
        check("elsewhere a barcode inside a longer sku is not read", sorted(g) == [["ph8"], ["ph9"]], str(g))
        g = groups("מקרר", "electronics")
        check("electronics: the model code still decides", g == [["el1", "el2"]], str(g))
    finally:
        index.DB_PATH = os.devnull
        try:
            index._drop() if hasattr(index, "_drop") else None
        except Exception:                                # noqa: BLE001
            pass
        shutil.rmtree(work, ignore_errors=True)
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
