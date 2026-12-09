"""Electronics searches whose answer was changed on purpose after the golden set was frozen, with what is expected.

    python -m catalog.tests.electronics_cases --db <catalogue with the phone stores, e.g. the Tel Aviv il.db>

Each case: the query, how many of the first results are judged (`top`), words of which at least one must be in each of
those titles (`any`), words none of them may contain (`none`), and a minimum number of results (`min`).
Three groups: product lines against their accessories; price / quality words that must not be required in a title;
names shoppers use that no store writes. Exit code 0 = all as expected.
"""
from __future__ import annotations

import os
import sys

ACCESSORY = ["כיסוי", "מגן", "case", "glass", "מטען", "כבל", "מארז", "ערכ", "עמדת", "רצוע", "protector", "מעמד"]
CASES: list[tuple[str, dict]] = [
    # ── the product itself leads, not what is made for it ──
    ("אייפון 16", {"top": 4, "any": ["iphone 16", "אייפון 16"], "none": ACCESSORY, "min": 4}),
    ("iphone 16", {"top": 4, "any": ["iphone 16", "אייפון 16"], "none": ACCESSORY, "min": 4}),
    ("אייפון", {"top": 5, "any": ["iphone", "אייפון"], "none": ACCESSORY, "min": 8}),
    ("גלקסי S24", {"top": 1, "any": ["galaxy", "גלקסי"], "none": ACCESSORY}),
    ("גלקסי", {"top": 5, "any": ["galaxy", "גלקסי"], "none": ACCESSORY, "min": 8}),
    ("samsung galaxy", {"top": 5, "any": ["galaxy"], "none": ACCESSORY}),
    ("איירפודס", {"top": 3, "any": ["airpods"], "none": ACCESSORY, "min": 3}),
    ("airpods", {"top": 3, "any": ["airpods"], "none": ACCESSORY, "min": 3}),
    ("אייפד", {"top": 5, "any": ["ipad"], "none": ["כיסוי", "מגן", "case", "glass", "עט ", "folio", "מקלדת"], "min": 5}),
    ("מקבוק", {"top": 5, "any": ["macbook"], "none": ACCESSORY, "min": 5}),
    ("apple watch", {"top": 5, "any": ["apple watch"], "none": ["רצועת", "מגן", "מטען"], "min": 5}),
    ("סאונדבר", {"top": 5, "any": ["סאונדבר"], "none": ["מתקן", "זרוע"]}),
    ("מכונת כביסה ומייבש", {"top": 5, "any": ["כביסה"], "none": ["עגלה", "מעמד"]}),
    # ── a shopper who wants the accessory still gets it ──
    ("כיסוי לאייפון 16", {"top": 6, "any": ["כיסוי", "case"], "min": 6}),
    ("מגן מסך לאייפון 16", {"top": 5, "any": ["מגן"], "min": 3}),
    ("מטען לאייפון", {"top": 3, "any": ["מטען", "charger"], "min": 2}),
    ("מעמד לטלוויזיה", {"top": 3, "any": ["מעמד"], "min": 3}),
    # ── words about price and quality are never required ──
    ("מכונת כביסה זולה", {"top": 5, "any": ["מכונת כביסה"], "min": 10}),
    ("מכונת כביסה הכי זולה", {"top": 5, "any": ["מכונת כביסה"], "min": 10}),
    ("המקרר הכי זול", {"top": 5, "any": ["מקרר"], "min": 10}),
    ("טלוויזיה 55 אינץ במבצע", {"top": 5, "any": ["55"], "min": 5}),
    ("מדיח כלים מומלץ", {"top": 5, "any": ["מדיח"], "min": 10}),
    ("שואב אבק טוב", {"top": 5, "any": ["שואב"], "min": 10}),
    ("מזגן איכותי", {"top": 5, "any": ["מזגן"], "min": 10}),
    ("מיקרוגל חדש", {"top": 5, "any": ["מיקרו"], "min": 10}),
    ("cheap tv", {"top": 5, "any": ["טלוויזיה", "tv"], "min": 5}),
    # ── names shoppers use ──
    ("מכונת לחם", {"top": 5, "any": ["אופה לחם"], "min": 5}),
    ("מקפיא ארון", {"top": 5, "any": ["שוכב"], "min": 5}),
    ("מדיח קלים", {"top": 5, "any": ["מדיח כלים"], "min": 10}),
    ("מכונת קביסה", {"top": 5, "any": ["מכונת כביסה"], "min": 10}),
    ("מיבש כביסה", {"top": 5, "any": ["מייבש כביסה"], "min": 10}),
    ("פן לשיער", {"top": 5, "any": ["מייבש שיער"], "min": 5}),
    ("פלטה חשמלית לשבת", {"top": 5, "any": ["פלט"], "min": 5}),
    ("קונבקטור", {"top": 1, "any": ["קונווקטור"]}),
    ("bosch washing machine 9kg", {"top": 3, "any": ["מכונת כביסה"], "min": 3}),
    ("תנור משולב 60 סמ", {"top": 5, "any": ["57 ס", "58 ס", "59 ס", "60", "61 ס", "62 ס", "63 ס"], "min": 5}),      # centimetres: within 5%
    ("מקרר", {"top": 3, "any": ["מקרר"], "none": ["משרדי", "יין", "ויטרינה", "לרכב"], "min": 10}),
    ("fridge", {"top": 3, "any": ["מקרר"], "none": ["משרדי", "יין", "ויטרינה", "לרכב"], "min": 10}),
    ("תנור", {"top": 3, "any": ["תנור"], "none": ["פיצ", "חימום"], "min": 10}),
    ("מקרר משרדי", {"top": 5, "any": ["משרדי"], "min": 5}),
    ("תנור פיצה", {"top": 1, "any": ["פיצ"]}),
]


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if "--db" not in argv:
        print(__doc__)
        return 2
    os.environ["CATALOG_DB"] = os.path.abspath(argv[argv.index("--db") + 1])
    from .. import index
    index.DB_PATH = os.environ["CATALOG_DB"]
    index.load()
    failed = 0
    for query, want in CASES:
        results = index.search(query, 12, vertical="electronics", group_models=True)
        wrong = []
        if len(results) < want.get("min", 1):
            wrong.append(f"{len(results)} results, expected at least {want.get('min', 1)}")
        for n, h in enumerate(results[:want["top"]], 1):
            title = h["title"].lower()
            if want.get("any") and not any(w.lower() in title for w in want["any"]):
                wrong.append(f"#{n} \"{h['title'][:70]}\": none of {want['any']}")
            bad = [w for w in want.get("none", []) if w.lower() in title]
            if bad:
                wrong.append(f"#{n} \"{h['title'][:70]}\": has {bad}")
        if wrong:
            failed += 1
            print(f"FAIL  {query}")
            for w in wrong[:5]:
                print("        " + w)
    print(f"{len(CASES)} cases: {len(CASES) - failed} as expected, {failed} not")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
