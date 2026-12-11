"""grocery/intent.py - is the text in the main search box a SHOPPING LIST (-> basket page) or a product search?

    from grocery.intent import shopping_list_intent
    r = shopping_list_intent(q)      # {"is_list": bool, "items": "חלב, לחם, ביצים", "reason": "..."}
    if r["is_list"]: redirect to  /basket?items=<r["items"]>

Rules only (no AI, no database).  Python 3.9."""
from __future__ import annotations

import re

PREFIX = re.compile(r"^\s*(?:(?:סל|סלים)\s+(?:קניות|קניה|קנייה|סופר)|רשימת\s+קניות|קניות\s+לסופר|קניות\s+בסופר|סל\s+מכולת)\s*[:\-–]?\s*", re.I)
STAPLES = {  # grocery basics: a line made of these is a food-shopping line
    "חלב", "לחם", "ביצים", "ביצה", "קוטג", "גבינה", "יוגורט", "חמאה", "שמנת", "עגבניות", "עגבניה", "מלפפון", "מלפפונים", "בצל", "תפוחי אדמה",
    "גזר", "פלפל", "חסה", "בננה", "בננות", "תפוח", "תפוחים", "תפוז", "תפוזים", "לימון", "אבוקדו", "עוף", "חזה", "שניצל", "בשר", "טחון", "דג", "טונה",
    "אורז", "פסטה", "ספגטי", "קמח", "סוכר", "מלח", "שמן", "קפה", "תה", "נס", "שוקולד", "במבה", "ביסלי", "מים", "קולה", "מיץ", "בירה", "יין",
    "פיתה", "פיתות", "לחמניות", "חומוס", "טחינה", "קטשופ", "מיונז", "נייר", "טואלט", "סבון", "שמפו", "אקונומיקה", "חיתולים", "דבש", "ריבה", "קורנפלקס",
    "שקדים", "אגוזים", "עדשים", "קוסקוס", "שוקו", "גלידה", "מרגרינה", "זיתים", "מלפפונים חמוצים", "פופקורן", "עוגיות", "סודה", "מרק", "נקניק",
}
QTY = re.compile(r"\d+\s*(?:ק\"ג|קילו|קג|גרם|ליטר|מ\"ל|מל|יח|יחידות|%)|\b\d{1,2}\b")
SPLIT = re.compile(r"[,\n;،]+|\s+ו(?=[א-ת]{2,})")


def _stem(w):
    w = w.strip("'\"׳״")
    for suf in ("ים", "ות"):
        if len(w) > 4 and w.endswith(suf):
            return w[:-2]
    return w


def shopping_list_intent(q):
    text = (q or "").strip()
    if not text or len(text) > 600:
        return dict(is_list=False, items="", reason="empty/long")
    m = PREFIX.match(text)
    body = text[m.end():] if m else text
    parts = [p.strip() for p in SPLIT.split(body) if p and p.strip()]
    if m and len(parts) >= 1 and body.strip():
        return dict(is_list=True, items=", ".join(parts), reason="prefix: " + m.group(0).strip())
    def known(p):
        ws = [_stem(w) for w in re.findall(r"[א-ת'\"]+", p)]
        return any(w in STAPLES or _stem(w) in STAPLES for w in ws)
    short = [p for p in parts if len(p.split()) <= 5]
    hits = [p for p in short if known(p)]
    if len(parts) >= 3 and len(short) == len(parts) and len(hits) >= 2:
        return dict(is_list=True, items=", ".join(parts), reason="%d items, %d grocery words" % (len(parts), len(hits)))
    if len(parts) >= 2 and len(hits) == len(parts) and all(len(p.split()) <= 3 for p in parts) and ("," in body or "\n" in body):
        return dict(is_list=True, items=", ".join(parts), reason="comma list of grocery words")
    return dict(is_list=False, items="", reason="single product search")
