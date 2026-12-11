"""Which vertical answers a query when several are open: python -m catalog.tests.routing_check

Builds a small catalogue of made-up stores in four verticals and checks index.search_live(query, limit, live):
the word decides the vertical, a clarifying word switches it, a vertical that is not open never answers, results of
two verticals are never mixed, and with only electronics open the answers are those of search(vertical="electronics").
Exit code 0 = all as expected."""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile

COLUMNS = "store, store_name, sku, title, price, url, image, brand, category, vertical, in_stock, updated_at, specs, attrs"
ALL = ("electronics", "pharma", "games", "furniture")


def rows() -> list[tuple]:
    out = []

    def add(vertical, sku, title, price, store="s1"):
        out.append((store + vertical, "חנות", sku, title, price, "https://x.test/" + sku, None, "", "", vertical, 1, 1765000000, "", ""))
    add("electronics", "e1", "קונסולת משחק Sony PlayStation 5 Slim 1TB", 2400.0)
    add("electronics", "e2", "מקרר Samsung RT42CG6004S9 סמסונג 420 ליטר", 3000.0)
    add("electronics", "e3", "משחק PS5 Astro Bot", 220.0)
    add("electronics", "e4", "שולחן גיימינג חשמלי מתכוונן", 900.0)
    add("furniture", "f1", "קונסולה לכניסה מעץ אלון", 700.0)
    add("furniture", "f2", "ספה תלת מושבית אפורה", 2500.0)
    add("furniture", "f3", "שולחן אוכל נפתח 160", 1800.0)
    add("games", "g1", "לגו סיטי תחנת משטרה 60316", 199.0)
    add("games", "g2", "משחק קופסה מונופול", 120.0)
    add("electronics", "e5", "שעון חכם Apple Watch SE 44mm", 1100.0)
    add("electronics", "e6", "כפפות גיימינג לאצבעות", 40.0)
    add("home", "h1", "מנורת לילה לחדר ילדים", 89.0)
    add("home", "h2", "כרית נוי רקומה", 59.0)
    add("office", "o1", "כיסא ארגונומי למשרד עם משענת ראש", 690.0)
    add("office", "o2", "ארון תיקים 4 מגירות", 450.0)
    add("pharma", "p1", "אקמול 500 מ\"ג 20 קפליות", 15.0)
    add("pharma", "p2", "שמפו קרטין 500 מ\"ל", 40.0)
    return out


def main(argv: list[str]) -> int:
    work = tempfile.mkdtemp(prefix="routing-check-")
    db = os.path.join(work, "catalog.db")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE products (store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT, brand TEXT, "
                "category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT, attrs TEXT)")
    con.executemany("INSERT INTO products (%s) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)" % COLUMNS, rows())
    con.commit()
    con.close()
    from .. import index, routing
    index.DB_PATH = db
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)
        if not ok:
            failed.append(name)

    def ask(query: str, live=ALL):
        a = index.search_live(query, 12, live, group_models=True)
        return a["vertical"], [h["sku"] for h in a["results"]], [x["vertical"] for x in a["also_in"]], a["not_stocked"]
    try:
        check("the routing tables are read", routing.ENABLED)
        check("the fixture loads", index.load() == len(rows()))
        for query, vertical, first in (("אקמול", "pharma", "p1"), ("לגו", "games", "g1"), ("ספה", "furniture", "f2"),
                                       ("מקרר", "electronics", "e2"), ("שמפו", "pharma", "p2")):
            got = ask(query)
            check(f"\"{query}\" is answered by {vertical}", got[0] == vertical and got[1][:1] == [first], str(got))
        got = ask("קונסולה")
        check("\"קונסולה\": the games console, and furniture is named beside it", got[0] == "electronics" and got[1][:1] == ["e1"] and "furniture" in got[2], str(got))
        got = ask("קונסולה לכניסה")
        check("\"קונסולה לכניסה\": the clarifying word switches to furniture", got[0] == "furniture" and got[1] == ["f1"], str(got))
        got = ask("משחק")
        check("\"משחק\": board games, video games named beside", got[0] == "games" and "g2" in got[1] and "e3" not in got[1] and "electronics" in got[2], str(got))
        got = ask("משחק ps5")
        check("\"משחק ps5\": electronics", got[0] == "electronics" and "e3" in got[1] and "g2" not in got[1], str(got))
        got = ask("שולחן")
        check("\"שולחן\": furniture first, never mixed with the gaming desk", got[0] == "furniture" and got[1] == ["f3"], str(got))
        got = ask("שולחן גיימינג")
        check("\"שולחן גיימינג\": electronics", got[0] == "electronics" and got[1][:1] == ["e4"], str(got))
        got = ask("אקמול", ("electronics",))
        check("a vertical that is not open never answers", got[0] is None and got[1] == [] and bool(got[3]), str(got))
        got = ask("ספה", ("electronics", "games"))
        check("a furniture word while furniture is closed: nothing, and the page can say so", got[1] == [] and got[3] == "ספה", str(got))
        held = index.search_live("ספה", 12, ("electronics", "games"), True)["held_in"]
        check("…and it names the vertical that holds it", [x["vertical"] for x in held] == ["furniture"], str(held))
        for query, live, first in (("מנורה", ("home",), "h1"), ("כרית", ("home",), "h2"), ("כיסא ארגונומי", ("office",), "o1"),
                                   ("ארון תיקים", ("office",), "o2")):
            got = ask(query, live)
            check(f"\"{query}\" with {live[0]} open: its own products, though the word is furniture's", got[1][:1] == [first], str(got))
        for query, first in (("Apple Watch SE", "e5"), ("כפפות גיימינג", "e6")):
            got = ask(query, ("electronics",))
            check(f"\"{query}\": a fashion word inside an electronics product's name still answers from electronics",
                  got[0] == "electronics" and got[1][:1] == [first], str(got))
        got = ask("שמלה", ("electronics",))
        check("\"שמלה\" with fashion closed and no such product: nothing", got[1] == [] and bool(got[3]), str(got))
        got = ask("משחק", ("electronics",))
        check("\"משחק\" with only electronics open: the video game", got[0] == "electronics" and "e3" in got[1] and "g2" not in got[1], str(got))
        same = all(index.search_live(q, 12, ("electronics",), True)["results"] == index.search(q, 12, "electronics", True)
                   for q in ("מקרר", "קונסולה", "samsung", "RT42CG6004S9", "פלייסטיישן"))
        check("with only electronics open the answers are those of search(vertical='electronics')", same)
        got = ask("", ALL)
        check("an empty query is an empty answer", got[1] == [], str(got))
        check("no open vertical is an empty answer", ask("מקרר", ())[1] == [])
    finally:
        index.DB_PATH = os.devnull
        shutil.rmtree(work, ignore_errors=True)
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
