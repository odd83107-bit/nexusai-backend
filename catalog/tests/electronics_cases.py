"""Electronics searches whose answer was changed on purpose after the golden set was frozen, with what is expected.

    python -m catalog.tests.electronics_cases --db <catalogue with the phone stores, e.g. the Tel Aviv il.db>

Each case: the query, how many of the first results are judged (`top`), words of which at least one must be in each of
those titles (`any`), words none of them may contain (`none`), and a minimum number of results (`min`).
Groups: product lines against their accessories; price / quality words that must not be required in a title; names
shoppers use that no store writes; brands written in Hebrew, words and specs a title may leave out, a price ceiling;
and products that are not in stock (`empty`), where the right answer is nothing. Exit code 0 = all as expected.
The `empty` and stock-dependent cases describe the Tel Aviv catalogue of 2026-12-09 and will need a look when stock changes.
"""
from __future__ import annotations

import os
import re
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
    ("אייפד", {"top": 5, "any": ["ipad"], "none": ["case", "עט ", "folio", "מקלדת"], "min": 5}),      # "iPad + כיסוי" is a bundle
    ("מקבוק", {"top": 5, "any": ["macbook"], "none": ACCESSORY, "min": 5}),
    ("apple watch", {"top": 5, "any": ["watch"], "none": ["רצועת", "מגן", "מטען"], "min": 5}),
    ("סאונדבר", {"top": 5, "any": ["סאונדבר", "סאונד בר", "מקרן קול", "soundbar"], "none": ["מתקן", "זרוע"]}),
    ("מכונת כביסה ומייבש", {"top": 5, "any": ["כביסה"], "none": ["עגלה", "מעמד"]}),
    # ── a shopper who wants the accessory still gets it ──
    ("כיסוי לאייפון 16", {"top": 6, "any": ["כיסוי", "case"], "min": 6}),
    ("מגן מסך לאייפון 16", {"top": 5, "any": ["מגן"], "min": 3}),
    ("מטען לאייפון", {"top": 3, "any": ["מטען", "charger"], "min": 2}),
    ("מעמד לטלוויזיה", {"top": 3, "any": ["מעמד", "זרוע", "מתקן תליה"], "min": 3}),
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
    ("מכונת לחם", {"top": 5, "any": ["אופה"], "min": 5}),
    ("מקפיא ארון", {"top": 5, "any": ["שוכב"], "min": 5}),
    ("מדיח קלים", {"top": 5, "any": ["מדיח כלים"], "min": 10}),
    ("מכונת קביסה", {"top": 5, "any": ["מכונת כביסה"], "min": 10}),
    ("מיבש כביסה", {"top": 5, "any": ["מייבש כביסה"], "min": 10}),
    ("פן לשיער", {"top": 5, "any": ["מייבש"], "min": 5}),
    ("פלטה חשמלית לשבת", {"top": 5, "any": ["פלט"], "min": 5}),
    ("קונבקטור", {"top": 1, "any": ["קונווקטור"]}),
    ("bosch washing machine 9kg", {"top": 3, "any": ["מכונת כביסה"], "min": 3}),
    ("תנור משולב 60 סמ", {"top": 5, "any": ["57 ס", "58 ס", "59 ס", "60", "61 ס", "62 ס", "63 ס"], "min": 5}),      # centimetres: within 5%
    ("מקרר", {"top": 3, "any": ["מקרר"], "none": ["משרדי", "יין", "ויטרינה", "לרכב"], "min": 10}),
    ("fridge", {"top": 3, "any": ["מקרר"], "none": ["משרדי", "יין", "ויטרינה", "לרכב"], "min": 10}),
    ("תנור", {"top": 3, "any": ["תנור"], "none": ["פיצ", "חימום"], "min": 10}),
    ("מקרר משרדי", {"top": 5, "any": ["משרדי", "מיני", "קובייה", "קוביה"], "min": 5}),
    ("תנור פיצה", {"top": 1, "any": ["פיצ"]}),
    # ── QA round 3 (2026-12-09): a brand written in Hebrew, one word or spec too many ──
    ("עכבר לוגיטק", {"top": 5, "any": ["logitech", "לוגיטק"], "min": 5}),                    # sounds like, no brand list
    ("מחשב נייד אסוס", {"top": 5, "any": ["asus"], "min": 5}),
    ("טאבלט לנובו", {"top": 5, "any": ["lenovo"], "min": 5}),
    ("גלאקסי s24", {"top": 1, "any": ["galaxy"], "none": ACCESSORY}),
    ("גופרו", {"top": 5, "any": ["gopro", "גופרו"], "min": 5}),
    ("נינטנדו סוויץ 2", {"top": 2, "any": ["switch 2", "סוויץ"], "none": ["כיסוי", "מגן", "נרתיק"], "min": 2}),   # accessories are not shown for a device (owner, 2026-12-11)
    ("אפל ווטש", {"top": 5, "any": ["watch"], "min": 5}),
    ("איירפודס פרו", {"top": 3, "any": ["airpods pro"], "min": 3}),
    ("apple tv 4k", {"top": 2, "any": ["apple tv"], "min": 2}),
    ("לפטופ", {"top": 5, "any": ["מחשב נייד", "מחשב גיימינג נייד", "מחשב נייד גיימינג"], "none": ["מעמד", "מטען", "כבל", "נרתיק"], "min": 10}),
    ("מחשב ניד", {"top": 5, "any": ["מחשב נייד", "מחשב גיימינג נייד", "מחשב נייד גיימינג"], "min": 10}),
    ("מחשב נייד לסטודנטים", {"top": 5, "any": ["מחשב נייד", "מחשב גיימינג נייד", "מחשב נייד גיימינג"], "min": 10}),           # who it is for: not required
    ("מחשב נייד לגיימינג", {"top": 5, "any": ["גיימינג", "gaming"], "min": 5}),     # "לגיימינג" = "גיימינג"
    ("מצלמת אבטחה לבית wifi", {"top": 1, "any": ["מצלמת אבטחה"]}),
    ("ראוטר wifi 6", {"top": 3, "any": ["נתב", "ראוטר", "router"], "min": 2}),
    ("מחשב נייד 15.6 i5", {"top": 2, "any": ["i5"], "min": 2}),                     # a spec narrows when titles state it
    ("samsung s24 ultra 256", {"top": 1, "any": ["s24"]}),                           # and is left out when they do not
    ("אייפון 15 128", {"top": 1, "any": ["iphone 15"]}),
    ("MFHP4ZM/A", {"top": 1, "any": ["airpods pro 3"]}),                              # a part number kept in the category
    ("סמארטפון עד 1000 שקל", {"top": 2, "any": ["סמארטפון", "טלפון"], "min": 3, "max_price": 1000}),
    ("מקרר עד 2000 שקל", {"top": 5, "any": ["מקרר"], "min": 5, "max_price": 2000}),
    # these had no stock in the morning's 48,000-product file and must then answer nothing; with 163 stores they exist
    ("לוח אם", {"top": 3, "any": ["לוח אם"]}), ("דל XPS", {"top": 3, "any": ["xps"]}), ("גוגל נסט", {"top": 2, "any": ["nest"]}),
    ("שיאומי 14T", {"top": 3, "any": ["14t"]}), ("זיכרון RAM 16GB DDR5", {"top": 3, "any": ["ddr5"]}),
    ("מחשב נייד HP 14", {"top": 3, "any": ["hp"]}),
    ("אייפון 16", {"top": 4, "none": ["החלפת", "תיקון"]}), ("גלקסי S24", {"top": 3, "none": ["החלפת", "תיקון"]}),
    # ── with catalog/taxonomy: lines and accessory words per product type, query words that are not products ──
    ("airtag", {"top": 3, "any": ["airtag", "אייר טאג"], "none": ["loop", "holder", "מחזיק"], "min": 5}),
    ("samsung galaxy", {"top": 5, "any": ["galaxy"], "none": ["כיסוי", "מגן"]}),
    ("אני מחפש מקרר זול", {"top": 5, "any": ["מקרר"], "min": 10}),
    ("כמה עולה אייפון 16", {"top": 3, "any": ["iphone 16", "אייפון 16"], "none": ["כיסוי", "מגן"], "min": 5}),
    ("איפה קונים מכונת כביסה", {"top": 5, "any": ["מכונת כביסה"], "min": 10}),
    ("מקרר עד 2000", {"top": 5, "any": ["מקרר"], "min": 5, "max_price": 2000}),
    ("טלוויזיה מעל 5000 שקל", {"top": 5, "any": ["טלוויזיה"], "min": 5, "min_price": 5000}),
    ("טלוויזיה עד 65 אינץ", {"top": 3, "any": ["65"], "min": 5}),                 # a size, not a price ceiling
    # ── condition: display / refurbished / used items are another offer, never the lead unless asked for ──
    ("אייפון 16", {"top": 5, "any": ["iphone 16", "אייפון 16"], "none": ["תצוגה", "מחודש", "מוחדש", "משומש"], "new_only": 5}),
    ("מחשב נייד HP", {"top": 5, "any": ["hp"], "none": ["מחודש", "מוחדש", "תצוגה"], "new_only": 5}),
    ("galaxy s24 ultra", {"top": 3, "any": ["s24"], "none": ["מחודש", "מוחדש", "משומש", "תצוגה"]}),
    ("מחשב נייד מחודש", {"top": 5, "any": ["מחודש"], "min": 10, "condition": "refurbished"}),
    ("מקרר תצוגה", {"top": 2, "any": ["תצוגה", "ויטרינה"], "new_only": 2}),                  # a display fridge is a product, not a condition
    # ── "same model in N stores": only the same product, same storage, same condition, prices within 2x ──
    ("אייפון 16", {"top": 0, "sane_groups": True}), ("iphone 16 256gb", {"top": 0, "sane_groups": True}),
    ("גלקסי S24", {"top": 0, "sane_groups": True}), ("ראוטר wifi 6", {"top": 0, "sane_groups": True}),
    ("נתב ax3000", {"top": 0, "sane_groups": True}), ("מכונת לחם", {"top": 0, "sane_groups": True}),
    ("טונר hp", {"top": 0, "sane_groups": True}), ("מחשב נייד", {"top": 0, "sane_groups": True}),
    ("מקרר", {"top": 0, "sane_groups": True, "grouped": True}), ("טלוויזיה 65 אינץ", {"top": 0, "sane_groups": True, "grouped": True}),
    ("זיכרון ddr5 16gb", {"top": 0, "sane_groups": True}), ("כרטיס מסך rtx", {"top": 0, "sane_groups": True}),
    # ── inspector's findings, 2026-12-10 ──
    ("W2190A", {"top": 0, "sane_groups": True, "condition_of": {"printerdeal": "compatible"}}),      # "תואם" only in its link
    ("WH-1000XM5", {"top": 0, "sane_groups": True, "lead_cheapest": True, "grouped_min": 4}),
    ("65QNED80A6A", {"top": 1, "any": ["65qned80a6a"], "new_only": 1, "grouped_min": 5, "sane_groups": True}),   # display after
    ("AirPods Pro 3", {"top": 0, "sane_groups": True, "grouped_min": 4}),
    # ── QA round 5 and the inspector's 60 groups ──
    ("מחשב נייד lenovo 256nvme", {"top": 0, "sane_groups": True}),                 # a drive size is not a model
    ("TN-248BK", {"top": 0, "lead_cheapest": True, "sane_groups": True}), ("RE1500", {"top": 0, "lead_cheapest": True}),
    ("ATL-729H", {"top": 0, "lead_cheapest": True}), ("Galaxy S24 FE 256GB", {"top": 0, "lead_cheapest": True, "sane_groups": True}),
    ("JBL Tune 530BT", {"top": 0, "lead_cheapest": True, "uniform_colour": True}),
    ("65E7KQ", {"top": 0, "uniform_word": "pro", "sane_groups": True}),               # 65E7KQ PRO is another model
    ("21QC003BIV", {"top": 0, "grouped_min": 4}),                                     # a full part number always joins
    ("M110w", {"top": 0, "grouped_min": 5}),                                          # model name and part number join
    ("WH-1000XM6", {"top": 0, "uniform_colour": True, "sane_groups": True}),
    ("Pixel 9 Pro", {"top": 0, "has_field": "import_type"}),
    # ── a console leads the games made for it; a single earbud is a part ──
    ("nintendo switch", {"top": 3, "any": ["קונסול", "console"], "min": 5}),
    ("ps5", {"top": 2, "any": ["קונסול", "ps5 slim", "playstation 5", "pro"], "none": ["משחק"], "min": 5}),
    ("xbox series x", {"top": 2, "any": ["series"], "none": ["משחק", "קוד", "gift", "game pass"], "min": 3}),
    ("AirPods Pro 3", {"top": 3, "any": ["airpods", "איירפודס"], "none": ["בודדת", "ימין", "שמאל"], "min": 3}),
    ("מזגן עילי 240NG", {"top": 0, "sane_groups": True, "one_family": ["solo", "apollo", "supreme", "alpha", "joy"]}),
    # ── the ordinary kind leads a bare type, with or without a cheapest-word ──
    ("המקרר הכי זול", {"top": 3, "any": ["מקרר"], "none": ["40 ליטר", "48 ליטר", "משרדי", "יין", "מיני"], "min": 10}),
    ("מקרר זול", {"top": 3, "any": ["מקרר"], "none": ["40 ליטר", "48 ליטר", "משרדי", "יין", "מיני"], "min": 10}),
    ("מקרר 40 ליטר", {"top": 3, "any": ["38 ליטר", "39 ליטר", "40 ליטר", "41 ליטר", "42 ליטר"], "min": 3}),                    # asked for by size: it leads
    ("מקפיא 9 מגירות", {"top": 5, "any": ["9 מגירות"], "min": 0}),
]


_GENERIC_MODEL = re.compile(r"^(?:\d+(?:GB|TB|MAH|HZ|MM|W|NVME|SSD|HDD)|(?:AX|AC|BE)\d+|DDR\d|[A-Z]\d{3}M?|I[3579]\d+[A-Z]*)$")
_STORAGE = re.compile(r"(\d+)\s?(gb|tb)", re.IGNORECASE)


def insane(results: list[dict]) -> list[str]:
    from .. import index
    """What is wrong with the store comparison of each result: a generic "model", offers of another storage size or
    another condition, or prices more than twice apart with a saving still claimed."""
    wrong = []
    for n, h in enumerate(results, 1):
        if h.get("model") and _GENERIC_MODEL.match(h["model"]):
            wrong.append(f"#{n} model \"{h['model']}\" is not a manufacturer's code")
        part = bool(h.get("model")) and index._is_part_number(h["model"])       # one configuration by definition
        own = sorted(set(m.group(1) + m.group(2).lower() for m in _STORAGE.finditer(h["title"])))
        prices = [h["price"]]
        for o in h["other_offers"]:
            prices.append(o["price"])
            other = sorted(set(m.group(1) + m.group(2).lower() for m in _STORAGE.finditer(o["title"])))
            if other != own and not part:
                wrong.append(f"#{n} {own} grouped with {other}: {o['title'][:50]}")
            if o.get("condition") != h.get("condition"):
                wrong.append(f"#{n} {h.get('condition')} grouped with {o.get('condition')}: {o['title'][:50]}")
        if h["saving"] and max(prices) > 2 * min(prices):
            wrong.append(f"#{n} claims a saving of {h['saving']} between prices {min(prices)} and {max(prices)}")
    return wrong


# Titles as stores really write them (2026-12-10, from the published file), and the condition each must be read as.
# These need no database: a store that is not in the catalogue yet (Konimbo's xistore) is covered by its wordings.
CONDITION_TITLES: list[tuple[str, str | None]] = [
    ("שעון חכם Amazfit דגם CHEETAH ROUND GREY בצבע אפור אריזה פגומה", "open_box"),
    ("קומקום חשמלי בראון (אריזה פגומה מחיר מיוחד) | Braun WK-1100", "open_box"),
    ("מחשב נייד אריזה פתוחה HP Dragonfly G4 i7/32GB/1TB SSD", "open_box"),
    ("טלפון סלולרי Samsung Galaxy S25 מהחזרה", "open_box"),
    ("מכשיר החזרת לקוח Apple iPhone 15 128GB", "open_box"),
    ("טאבלט ילדים Blackview Tab 50 Kids ללא קופסה", "open_box"),
    ("מוצר שנפתח LG OLED65C4", "open_box"),
    ("Dior Homme Edt 100 ml Tester (Damaged/Open Packaging) טסטר", "tester"),
    ("Hugo Boss The Scent EDT Tester 100 ML טסטר", "tester"),
    ("ספק כוח 12 וולט 5 אמפר ללא אחריות", "no_warranty"),
    ("מציאון - אוזניות בלוטוס אלחוטיות סנהייזר", "surplus"),
    ("מציאות ועודפים-מקרר סמסונג 500 ליטר", "surplus"),                          # Azuri's deals label
    ("משקפי מציאות מדומה Meta Quest 3", None),                                    # "מציאות" alone is not a condition
    ("כיריים קרמיות דומינו SOL יבואן רשמי – דגם FQ3VT146 עודפים", "surplus"),
    ("מציאון - מקלדת גיימינג חוטית Logitech G213 RGB Prodigy - מוחדש", "refurbished"),
    ("מציאון - מחשב נייד 16 אינץ ASUS Vivobook 16 - מתוקן", "refurbished"),
    ("טלפון סלולרי Apple iPhone 14 Pro Max 128GB מתצוגה", "display"),
    ("טלוויזיה 77 חכמה LG OLED דגם OLED77C56LA מתצוגה עם פגם", "display"),
    ("טלפון סלולרי Samsung Galaxy A54 256GB משומש", "used"),
    # not a condition: what the word means in these titles is something else
    ("טסטר דו קוטבי T150 FLUKE", None), ("מברג טסטר 190 מ״מ", None), ("נס קפה טסטר צ'ויס מכסה אדום", None),
    ("הרחבת אחריות Acer מחשבי aspire איסוף והחזרה", None), ("בריסטול ממוחזר אקולוגי פרילייף", None),
    ("סרום לשיער יבש ופגום", None), ("מקרר תצוגה 156 ליטר בעיצוב רטרו", None), ("כיסוי ספר נפתח למעמד iPad", None),
    ("Samsung Galaxy S25 Ultra 256GB חדש באריזה", None), ("מזגן Tadiran Alpha Pro Inverter 240NG", None),
]


def check_condition_titles() -> list[str]:
    from .. import index
    wrong = []
    for title, want in CONDITION_TITLES:
        got = index._condition_of(index._words(title), None, None)
        if got != want:
            wrong.append(f"{title[:60]!r}: read as {got}, expected {want}")
        if want and not index.CONDITION_LABELS.get(want):
            wrong.append(f"no Hebrew label for {want}")
    url = "https://shop.test/product/%d7%9e%d7%97%d7%a9%d7%91-dell-%d7%90%d7%a8%d7%99%d7%96%d7%94-%d7%a4%d7%92%d7%95%d7%9e%d7%94/"
    if index._condition_of(index._words("מחשב נייד Dell"), url, None) != "open_box":
        wrong.append("a damaged package named only in the product link is not read")
    return wrong


def check_console_rule() -> list[str]:
    """On a small database of its own: a console leads games and controllers made for it; with no console in stock the
    answer still lists them, but every result says which product type is missing."""
    import shutil
    import sqlite3
    import tempfile
    from .. import index
    work = tempfile.mkdtemp(prefix="console-rule-")
    wrong = []
    rows = [("shopA", "1", "PS5 Ghost of Yotei", 199.0), ("shopA", "2", "PS5 GTA V", 73.0), ("shopB", "3", "Payday 3 – PS5 משחק", 80.0),
            ("shopB", "4", "בקר אלחוטי DualSense ל-PS5 שחור", 299.0), ("shopC", "5", "אוזניות גיימינג Sony INZONE H9 ל PS5 ולמחשב", 1499.0),
            ("shopC", "6", "הגה מרוצים Thrustmaster T248 PS4/PS5", 1279.0)]
    console = ("shopD", "7", "קונסולת Sony PlayStation 5 Slim 1TB דיסק", 2390.0)
    keep, keep_path = index.DB_PATH, index.DB_PATH
    try:
        for with_console in (True, False):
            path = os.path.join(work, f"c{int(with_console)}.db")
            con = sqlite3.connect(path)
            con.execute(index._SCHEMA)
            for store, sku, title, price in rows + ([console] if with_console else []):
                con.execute("INSERT INTO products (store, store_name, sku, title, price, url, vertical, in_stock, updated_at) "
                            "VALUES (?,?,?,?,?,?, 'electronics', 1, 0)", (store, store, sku, title, price, "https://x.test/" + sku))
            con.commit()
            con.close()
            index.DB_PATH = path
            index.load()
            found = index.search("ps5", 12, vertical="electronics", group_models=True)
            if with_console and (not found or "קונסולת" not in found[0]["title"] or found[0].get("product_missing")):
                wrong.append(f"console in stock: leads with {found[0]['title'] if found else None}")
            if not with_console and not (found and all(h.get("product_missing") == "קונסולת משחקים" for h in found)):
                wrong.append("no console in stock: results do not say the console is missing")
    finally:
        index.DB_PATH = keep_path
        shutil.rmtree(work, ignore_errors=True)
    return wrong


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
    for line in check_console_rule():
        failed += 1
        print("FAIL  console rule: " + line)
    index.DB_PATH = os.environ["CATALOG_DB"]
    index.load()
    for line in check_condition_titles():
        failed += 1
        print("FAIL  condition: " + line)
    for query, want in CASES:
        results = index.search(query, 12, vertical="electronics", group_models=True)
        wrong = []
        if want.get("empty"):
            if results:
                failed += 1
                print(f"FAIL  {query}")
                print(f"        expected nothing (not in stock), got {len(results)}: {results[0]['title'][:60]}")
            continue
        wrong += [f"{h['title'][:60]} costs {h['price']}" for h in results if want.get("max_price") and h["price"] > want["max_price"]]
        wrong += [f"{h['title'][:60]} costs {h['price']}" for h in results if want.get("min_price") and h["total"] < want["min_price"]]
        if len(results) < want.get("min", 1):
            wrong.append(f"{len(results)} results, expected at least {want.get('min', 1)}")
        wrong += [f"#{n} {h['title'][:60]}: condition is {h.get('condition')}" for n, h in enumerate(results[:want.get("new_only", 0)], 1)
                  if h.get("condition")]
        wrong += [f"#{n} {h['title'][:60]}: condition is {h.get('condition')}, not {want['condition']}"
                  for n, h in enumerate(results[:want["top"]], 1) if want.get("condition") and h.get("condition") != want["condition"]]
        if want.get("sane_groups"):
            wrong += insane(results)
        for n, h in enumerate(results, 1):
            offers = [h] + h["other_offers"]
            if want.get("lead_cheapest") and len(offers) > 1:
                on = "total" if h["shipping_all_known"] else "price"      # the measure the comparison line names
                if h[on] > min(o[on] for o in offers):
                    wrong.append(f"#{n} lead {h['store']} {h[on]} is not the cheapest {on} of its group")
            if want.get("one_family") and len(offers) > 1:
                families = {next((f for f in want["one_family"] if f in o["title"].lower()), "") for o in offers} - {""}
                if len(families) > 1:
                    wrong.append(f"#{n} groups different models: {sorted(families)}")
            if want.get("uniform_word") and len(offers) > 1:
                has = {want["uniform_word"] in o["title"].lower().split() for o in offers}
                if len(has) > 1:
                    wrong.append(f"#{n} groups titles with and without \"{want['uniform_word']}\"")
            if want.get("uniform_colour") and len(offers) > 1:
                named = {frozenset(index._COLOUR_OF[w] for w in index._words(o["title"]) if w in index._COLOUR_OF) for o in offers}
                named.discard(frozenset())
                if len(named) > 1:
                    wrong.append(f"#{n} groups different colours: {sorted(sorted(c) for c in named)}")
            if want.get("has_field") and any(want["has_field"] not in o for o in offers):
                wrong.append(f"#{n} an offer has no {want['has_field']}")
            for o in offers:
                if o["store"] in want.get("condition_of", {}) and o.get("condition") != want["condition_of"][o["store"]]:
                    wrong.append(f"#{n} {o['store']} has condition {o.get('condition')}, expected {want['condition_of'][o['store']]}")
        if want.get("grouped_min") and not any(h["stores_count"] >= want["grouped_min"] for h in results):
            wrong.append(f"no result compares {want['grouped_min']} stores or more")
        if want.get("grouped") and not any(h["stores_count"] >= 2 for h in results):
            wrong.append("no result compares two stores")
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
    print(f"{len(CASES)} search cases and {len(CONDITION_TITLES) + 1} condition titles: {failed} not as expected")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
