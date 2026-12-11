"""grocery/basket.py - understand a free-Hebrew shopping list and price it per branch.

Pure functions over the SQLite database built by ingest.py + products.py.
No network, no AI: rules and the product catalogue.  Python 3.9.
"""
from __future__ import annotations

import difflib
import itertools
import json
import math
import os
import re
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# text normalisation
# --------------------------------------------------------------------------
STOP = {"של", "עם", "בבקשה", "אני", "רוצה", "צריך", "צריכה", "תביא", "קנה", "לקנות", "גם", "עוד", "או", "את", "x", "יח", "יחידות", "יחידה",
        "חבילות", "חבילה", "אריזות", "אריזה", "בקבוקים", "בקבוק", "קופסאות", "קופסה", "מארז"}
SYN = {  # query phrase -> replacement (applied on the normalised text)
    "נס קפה": "קפה נמס", "נסקפה": "קפה נמס נסקפה", "קפה שחור": "קפה טחון", "קוטג": "קוטג", "גבינת קוטג": "קוטג",
    "ביצי": "ביצים", "שמן זית": "שמן זית", "סוכר לבן": "סוכר", "נייר טואלט": "נייר טואלט", "טואלט": "נייר טואלט",
    "תפוא": "תפוח אדמה", "תפוחי אדמה": "תפוח אדמה", "מלפפונים": "מלפפון", "פתיתים": "פתיתים",
    "שוקו": "שוקו", "חלב שוקו": "שוקו", "לחם פרוס": "לחם פרוס", "פיתות": "פיתות", "מים מינרלים": "מים מינרלים",
    "עוף שלם": "עוף שלם", "חזה עוף": "חזה עוף", "שתיה אנרגיה": "משקה אנרגיה", "שתייה אנרגיה": "משקה אנרגיה", "מרגרינה": "מרגרינה", "טונה": "טונה", "אורז בסמטי": "אורז בסמטי",
}
BRANDS = {"עלית", "תנובה", "שטראוס", "אוסם", "טרה", "יטבתה", "זוגלובק", "טעמן", "סוגת", "אחוה", "נסקפה", "מגדים", "ויסוצקי",
          "קוקה", "פפסי", "דנונה", "שופרסל", "קרפור", "יד מרדכי", "פרי גליל", "תלמה", "אסם", "מאמא", "בייגל", "כרמית",
          "סנו", "פיניש", "אריאל", "לילי", "האגיס", "פמפרס", "דובל", "נביעות", "עדן", "מי עדן", "אנגל", "בן יהודה", "וילי פוד",
          "יוטבתה", "גד", "הרדוף", "צבר", "שמיר", "לבנה", "עוף טוב", "זוגלובק", "טבעול", "יכין", "ויטה", "נטורל", "מעדנות"}
BRAND_STEMS = set()
UNITW = {"גרם", "גר", "מל", "ליטר", "קג", "קילו", "יחידות", "יחידה", "גלילים", "גליל"}
UNIT_KG = r"(?:קילוגרם|קילו|ק\"ג|ק״ג|קג|kg)"


def norm(s):
    s = (s or "").lower()
    s = s.replace("‏", "").replace("‎", "")
    s = s.replace("״", '"').replace("׳", "'")
    s = re.sub(r"(?<=[א-ת])['\"](?=\s|$|[א-ת])", "", s)   # קוטג' / מע"מ -> no quote
    s = s.replace("'", "").replace('"', "")
    s = re.sub(r"[-–_/\\]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _brand_stems():
    if not BRAND_STEMS:
        BRAND_STEMS.update(stem(w) for b in BRANDS for w in norm(b).split() if len(w) > 2)
    return BRAND_STEMS


def stem(t):
    if t.endswith("%") or t.isdigit() or len(t) <= 3:
        return t
    if len(t) > 4 and t.endswith(("ים", "ות")):
        return t[:-2]
    if len(t) > 3 and t.endswith(("ה", "ת")):
        return t[:-1]
    return t


def tokens_of(s):
    out = []
    for w in re.findall(r"[א-תa-z0-9%.]+", norm(s)):
        if w in STOP:
            continue
        out.append(stem(w))
    return out


# --------------------------------------------------------------------------
# line parsing
# --------------------------------------------------------------------------
_VAV = re.compile(r"\s+ו(?=\d|קילו|קג|חצי|רבע|ליטר)")        # joining vav before a number / quantity word: "2 חלב וקילו מלפפון"


def _split_vav(part):
    """also split on a joining vav before a known grocery word ("חלב ולחם"); never inside a word ("וופל")."""
    try:
        from intent import STAPLES
    except Exception:
        try:
            from .intent import STAPLES
        except Exception:
            STAPLES = set()
    out = []
    for pc in _VAV.split(part):
        pos = 0
        for m in re.finditer(r"\s+ו([א-ת]{2,})", pc):
            w = m.group(1)
            if w in STAPLES or stem(w) in STAPLES:
                out.append(pc[pos:m.start()])
                pos = m.end() - len(w)
        out.append(pc[pos:])
    return out


def split_lines(text):
    parts = []
    for ln in re.split(r"[\n;]+", text):
        for p in re.split(r"(?<!\d),|,(?!\d)", ln):
            parts += _split_vav(p)
    return [p.strip(" .-•*\t") for p in parts if p and p.strip(" .-•*\t")]


def _num(s):
    return float(s.replace(",", "."))


def parse_line(raw):
    """-> dict(raw, tokens, qty, qty_unit('unit'|'kg'), size(None|(amount,'g'|'ml'|'unit')), pinned_brand(bool))"""
    s = norm(raw)
    qty, qunit, size = None, "unit", None
    # fractions of a kilo
    for pat, val in ((r"חצי\s+" + UNIT_KG, 0.5), (r"רבע\s+" + UNIT_KG, 0.25), (UNIT_KG + r"\s+ו?חצי", 1.5), (r"שלושת\s+רבעי\s+" + UNIT_KG, 0.75)):
        if re.search(pat, s):
            s = re.sub(pat, " ", s, count=1)
            qty, qunit = val, "kg"
            break
    if qty is None:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*" + UNIT_KG, s)
        if m:
            qty, qunit = _num(m.group(1)), "kg"
            s = s.replace(m.group(0), " ", 1)
        elif re.search(r"(?<![א-ת])" + UNIT_KG + r"(?![א-ת])", s):
            qty, qunit = 1.0, "kg"
            s = re.sub(r"(?<![א-ת])" + UNIT_KG + r"(?![א-ת])", " ", s, count=1)
    # pack/size: 500 גרם, 1.5 ליטר, 750 מל, חצי ליטר, ליטר
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(גרם|גר|מל|מיליליטר|ליטר|ל)(?![א-ת])", s)
    if m:
        v, u = _num(m.group(1)), m.group(2)
        size = (v, "g") if u in ("גרם", "גר") else ((v, "ml") if u in ("מל", "מיליליטר") else (v * 1000, "ml"))
        s = s.replace(m.group(0), " ", 1)
    elif re.search(r"חצי\s+ליטר", s):
        size = (500, "ml"); s = re.sub(r"חצי\s+ליטר", " ", s, count=1)
    elif re.search(r"(?<![א-ת\d])ליטר(?![א-ת])", s):
        size = (1000, "ml"); s = re.sub(r"(?<![א-ת\d])ליטר(?![א-ת])", " ", s, count=1)
    # explicit multiplier: 2x / x2 / 3 יחידות / 2 חבילות
    m = re.search(r"(?:^|\s)x?(\d+)\s*x(?:\s|$)|(?:^|\s)x(\d+)(?:\s|$)", s)
    if m:
        qty = float(m.group(1) or m.group(2)); s = s.replace(m.group(0), " ", 1)
    m = re.search(r"(\d+)\s*(?:יחידות|יחידה|יח|חבילות|חבילה|אריזות|בקבוקים|קופסאות)(?![א-ת])", s)
    if m:
        qty = float(m.group(1)); s = s.replace(m.group(0), " ", 1)
    # synonyms
    for k, v in SYN.items():
        if re.search(r"(?<![א-ת])" + re.escape(k) + r"(?![א-ת])", s):
            s = re.sub(r"(?<![א-ת])" + re.escape(k) + r"(?![א-ת])", " " + v + " ", s, count=1)
    toks = tokens_of(s)
    # bare integers (not a percent): eggs 12 => pack size; else quantity
    nums = [t for t in toks if t.isdigit()]
    for t in nums:
        n = int(t)
        text = [x for x in toks if not x.isdigit()]
        if any(x.startswith("ביצ") for x in text) and n in (6, 10, 12, 15, 18, 24, 30):
            size = (float(n), "unit")
        elif qty is None and n < 100:
            qty = float(n)
        toks.remove(t)
    toks = [t for t in toks if not re.fullmatch(r"\d+\.\d+", t)] if size else toks
    if qty is None:
        qty = 1.0
    brand = any(b in norm(raw) for b in BRANDS)
    return dict(raw=raw.strip(), tokens=toks, qty=qty, qty_unit=qunit, size=size, brand=brand)


# --------------------------------------------------------------------------
# catalogue index
# --------------------------------------------------------------------------
class Catalog:
    """in-memory inverted index over `products`; rebuilt when the db file changes."""

    def __init__(self, db):
        self.db = db
        self.by_id = {}
        self.post = {}
        for r in db.execute("SELECT item_id,barcode,name,brand,category,size,size_unit,weighted,nchains FROM products"):
            iid = r[0]
            toks = tokens_of(r[2])
            self.by_id[iid] = dict(id=iid, barcode=r[1], name=r[2], brand=r[3], category=r[4], size=r[5], size_unit=r[6],
                                   weighted=r[7], nchains=r[8], toks=set(toks), ntoks=len(toks), first=(toks[0] if toks else ""))
            for t in set(toks):
                self.post.setdefault(t, []).append(iid)
        self.vocab = list(self.post)

    def expand(self, tok):
        if tok in self.post:
            return [tok]
        if len(tok) < 4:
            return []
        near = difflib.get_close_matches(tok, [v for v in self.vocab if v[:1] == tok[:1] and abs(len(v) - len(tok)) <= 2], n=3, cutoff=(0.75 if len(tok) <= 5 else 0.82))
        return near

    def candidates(self, toks):
        sets = []
        for t in toks:
            exp = self.expand(t)
            if not exp:
                return set(), [t]
            ids = set()
            for e in exp:
                ids.update(self.post[e])
            sets.append(ids)
        if not sets:
            return set(), []
        return set.intersection(*sets), []


# --------------------------------------------------------------------------
# prices, promotions
# --------------------------------------------------------------------------
def per_kg(price, unit_price, unit_text):
    """price of 1 kg from a weighted item row."""
    u = (unit_text or "")
    if re.search(r"100\s*גרם", u):
        return (unit_price or 0) * 10 if unit_price else price * 10
    return unit_price or price


def promo_total(n, price, promos, include_club=False):
    """cheapest cost of n units with the best single promotion.  -> (total, promo|None).
    promo row: dict(min_qty, price, rate, reward, gift, club, coupon, min_purchase, days, hours, desc)"""
    best, bp = n * price, None
    for p in promos:
        if p["gift"] or p["min_purchase"]:
            continue
        if (p["club"] or p["coupon"]) and not include_club:
            continue
        m = int(p["min_qty"] or 1) or 1
        if n < m:
            continue
        groups, rest = divmod(int(n), m)
        if p["price"] and p["price"] > 0:
            unit = p["price"] / m
            if not (0.2 * price <= unit < price):    # sanity: a "promotion" dearer than shelf is not a discount
                continue
            tot = groups * p["price"] + rest * price + (n - int(n)) * price
        elif p["rate"] and 0 < p["rate"] < 100:
            tot = groups * m * price * (1 - p["rate"] / 100.0) + rest * price + (n - int(n)) * price
        else:
            continue
        if tot < best - 1e-9:
            best, bp = tot, p
    return round(best, 2), bp


def load_promos(db, bids, item_ids, now):
    out = {}
    if not bids or not item_ids:
        return out
    ph_b = ",".join("?" * len(bids))
    items = list(item_ids)
    for i in range(0, len(items), 400):
        chunk = items[i:i + 400]
        q = ("SELECT pi.branch_id,pi.item_id,pi.min_qty,pi.price,pi.discount_rate,pi.reward_type,pi.gift,p.description,p.start,p.end,"
             "p.club_only,p.coupon,p.min_purchase,p.hours,p.days FROM promo_items pi JOIN promos p ON p.branch_id=pi.branch_id AND p.promo_id=pi.promo_id "
             "WHERE pi.branch_id IN (%s) AND pi.item_id IN (%s)" % (ph_b, ",".join("?" * len(chunk))))
        for r in db.execute(q, list(bids) + chunk):
            if (r[8] and r[8] > now) or (r[9] and r[9] < now):
                continue
            if r[14]:        # restricted to certain weekdays/hours: not applied to the headline price
                continue
            out.setdefault((r[0], r[1]), []).append(dict(min_qty=r[2], price=r[3], rate=r[4], reward=r[5], gift=r[6], desc=r[7],
                                                         club=r[10], coupon=r[11], min_purchase=r[12], days=r[14], hours=r[13]))
    return out


def load_prices(db, bids, item_ids):
    out = {}
    ph_b = ",".join("?" * len(bids))
    items = list(item_ids)
    for i in range(0, len(items), 400):
        chunk = items[i:i + 400]
        q = ("SELECT p.branch_id,p.item_id,p.price,p.unit_price,i.unit FROM prices p JOIN items i ON i.id=p.item_id "
             "WHERE p.price >= 0.5 AND p.branch_id IN (%s) AND p.item_id IN (%s)" % (ph_b, ",".join("?" * len(chunk))))
        for r in db.execute(q, list(bids) + chunk):
            out[(r[0], r[1])] = (r[2], r[3], r[4])
    return out


# --------------------------------------------------------------------------
# resolving a line to a set of equivalent products
# --------------------------------------------------------------------------
def size_ok(prod, size):
    if not size or prod["size"] is None:
        return True
    return prod["size_unit"] == size[1] and abs(prod["size"] - size[0]) <= max(1.0, 0.02 * size[0])


# words that make a product a *different thing* from the plain staple ("פירורי לחם" is not bread)
NOT_PLAIN = {"פירורי", "פירור", "מרוסק", "מרוסקות", "רסק", "מיובש", "חטיף", "קרוטונים", "פורס", "מבושל", "מבושלות", "בטעם", "טעם", "בושם",
             "אבקת", "תחליף", "צעצוע", "משחק", "מארז", "קלוי", "קלויים", "חמוץ", "מחמצים", "ממרח", "עוגת", "עוגיות", "תבלין", "ריחן", "נוזל", "הימלאיה", "הימאליה", "פרימיום", "מעושן", "הודו", "ורוד", "לימון", "קטוגני", "קיטוגני"}
NOT_PLAIN_STEMS = {stem(w) for w in NOT_PLAIN}
PRODUCE = {"עגבני", "מלפפון", "בצל", "גזר", "פלפל", "חסה", "בננ", "תפוח", "תפוז", "לימון", "אבוקדו", "חציל", "קישוא", "כרוב", "ברוקולי",
           "כרובית", "בטטה", "סלק", "אגס", "ענבים", "אבטיח", "מלון", "נקטרינ", "שזיף", "אפרסק", "תפוח אדמה"}
# default meaning of a bare staple word: ordered preferences, each applied only if something matches
DEFAULTS = {"חלב": [{"3%"}], "לחם": [{"אחיד"}, {"פרוס"}], "ביצ": [{"l"}], "קוטג": [{"5%"}], "יוגורט": [], "גבינה": [],
            "בשר טחון": [{"בקר"}]}
SOFT_DEFAULTS = {"בשר טחון"}          # preferred kind first, any other kind in branches that do not have it
EGG_DEFAULT_PACK = (12.0, "unit")


def resolve_line(cat, line, avail, drop_brand=False):
    """avail: {item_id: n branches in region that carry it}.
    -> dict(status ok|missing, set=[prod], note, question)"""
    toks = list(line["tokens"])
    if drop_brand:
        bs = _brand_stems()
        toks = [t for t in toks if t not in bs] or toks
    if not toks:
        return dict(status="empty", set=[], line=line)
    ids, unknown = cat.candidates(toks)
    ids = {i for i in ids if avail.get(i)}
    note = None
    if not ids and len(toks) > 1:     # relax: drop the last token (usually a modifier)
        for k in range(len(toks) - 1, 0, -1):
            ids, unknown = cat.candidates(toks[:k])
            ids = {i for i in ids if avail.get(i)}
            if ids:
                note = "לא נמצא בדיוק; הותאם ל: " + " ".join(toks[:k])
                toks = toks[:k]
                break
    if not ids:
        return dict(status="missing", set=[], line=line, unknown=unknown)
    prods = [cat.by_id[i] for i in ids]
    qstems = set(toks)
    plain = [p for p in prods if not (p["toks"] & NOT_PLAIN_STEMS) or (p["toks"] & NOT_PLAIN_STEMS) <= qstems]
    prods = plain or prods
    if "חזה" in toks and "טחון" not in toks:          # chicken breast is not ground chicken
        prods = [p for p in prods if "טחון" not in p["toks"]] or prods
    bare = len([t for t in toks if not re.fullmatch(r"[\d.]+%?", t)]) == 1 and not any(t.endswith("%") for t in toks)
    if len(toks) <= 2:                                   # the staple must be the HEAD of the name: "פורס ביצים" is not eggs
        head = [p for p in prods if p["first"] == toks[0]]
        prods = head or prods
    if bare and toks[0] in PRODUCE and line["qty_unit"] != "kg" and any(p["weighted"] for p in prods):
        line["qty_unit"] = "kg"                          # fresh produce by the kilo
        note = (note or "") + " חושב לפי ק\"ג"
    if line["qty_unit"] == "kg":
        w = [p for p in prods if p["weighted"]]
        if w:
            prods = w
    elif any(not p["weighted"] for p in prods):
        prods = [p for p in prods if not p["weighted"]] or prods
    qset = set(toks)

    def extra(p):
        return len([t for t in p["toks"] if t not in qset and not t.isdigit() and not re.fullmatch(r"[\d.]+%?", t)
                    and not t.endswith("%") and len(t) > 1 and t not in UNITW])
    mn = min(extra(p) for p in prods)
    strict = line["qty_unit"] == "kg" or (bare and toks[0] in PRODUCE)
    prods = [p for p in prods if extra(p) <= (mn if strict else mn + 1)]
    tiers = None
    dkey = " ".join(toks) if " ".join(toks) in DEFAULTS else (toks[0] if bare and toks[0] in DEFAULTS else None)
    if dkey:
        for pref in DEFAULTS[dkey]:
            pick = [p for p in prods if p["toks"] & pref]
            if pick and dkey in SOFT_DEFAULTS:
                tiers = [pick, prods]
            elif pick:
                prods = pick
        if toks[0] == "ביצ" and not line["size"]:
            t12 = [p for p in prods if p["size"] == 12.0 and p["size_unit"] == "unit"]
            t30 = [p for p in prods if p["size"] == 30.0 and p["size_unit"] == "unit"]
            if t12 or t30:
                tiers = [t for t in (t12, t30) if t]      # a 12-tray first; a 30-tray only where there is no 12
                prods = t12 + t30
    question = None
    if len(toks) == 1 and len(prods) >= 5 and not tiers:
        freq = {}
        for p in prods:
            for t in p["toks"]:
                if t not in qset and not re.fullmatch(r"[\d.]+%?", t) and len(t) > 2 and not t.endswith("%") and t not in _brand_stems() and t not in UNITW:
                    freq[t] = freq.get(t, 0) + 1
        top = sorted(freq.items(), key=lambda kv: -kv[1])[:3]
        if len(top) >= 2 and top[0][1] < 0.7 * len(prods) and top[1][1] >= 0.2 * len(prods):
            question = "%s — איזה סוג? %s" % (line["raw"], " / ".join(t for t, _ in top))
    if line["size"]:
        sized = [p for p in prods if size_ok(p, line["size"])]
        if sized:
            prods = sized
        else:
            note = (note or "") + " אין בדיוק את הגודל שביקשת; מוצגים גדלים קרובים"
    elif line["qty_unit"] != "kg" and not tiers:
        cnt = {}
        for p in prods:
            if p["size"] is not None:
                cnt[(p["size"], p["size_unit"])] = cnt.get((p["size"], p["size_unit"]), 0) + avail.get(p["id"], 0)
        if cnt:
            top = max(cnt, key=cnt.get)
            prods = [p for p in prods if p["size"] is None or (p["size"], p["size_unit"]) == top]
    prods.sort(key=lambda p: (-avail.get(p["id"], 0), p["ntoks"]))
    return dict(status="ok", set=prods[:300], tiers=[[p["id"] for p in t] for t in tiers] if tiers else None, line=line, note=(note or "").strip() or None, question=question)


# --------------------------------------------------------------------------
# location
# --------------------------------------------------------------------------
def load_geo(db_path=None):
    d = os.path.dirname(os.path.abspath(db_path or os.environ.get("GROCERY_DB", ""))) if (db_path or os.environ.get("GROCERY_DB")) else None
    geo = {}
    for folder in (os.path.join(HERE, "data"), d):
        p = os.path.join(folder, "geo.json") if folder else None
        if p and os.path.exists(p):
            geo.update(json.load(open(p, encoding="utf-8")))
    return geo


def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(d))


def _match_city(n, pool):
    for c in pool:
        if norm(c) == n:
            return c
    for c in pool:
        if n and (norm(c).startswith(n) or n in norm(c).split(" - ")):
            return c
    m = difflib.get_close_matches(n, [norm(c) for c in pool], n=1, cutoff=0.8)
    if m:
        for c in pool:
            if norm(c) == m[0]:
                return c
    return None


def find_city(name, geo, cities=()):
    """prefer places that have coordinates (so distances work); fall back to any city name seen in the branch lists."""
    n = norm(name)
    with_xy = [c for c in geo if geo[c]]
    return _match_city(n, with_xy) or _match_city(n, [c for c in cities if c not in with_xy])


def region_branches(db, loc, radius_km, geo):
    """-> (center, [branch row dict]) ; raises ValueError with a Hebrew message."""
    cities = [r[0] for r in db.execute("SELECT DISTINCT city FROM branches WHERE city!='' AND city IS NOT NULL")]
    center, label = None, None
    if isinstance(loc, dict) and loc.get("lat") is not None:
        center, label = (float(loc["lat"]), float(loc["lon"])), "קואורדינטות"
    else:
        name = loc.get("city") if isinstance(loc, dict) else loc
        c = find_city(name or "", geo, cities)
        if not c:
            raise ValueError("לא זיהינו את המיקום '%s'. נסו שם עיר או יישוב." % name)
        label = c
        center = tuple(geo[c]) if geo.get(c) else None
    rows = db.execute("SELECT b.id,b.chain_id,c.name,c.online_url,b.name,b.address,b.city,b.prices_at,b.promos_at,b.lat,b.lon FROM branches b "
                      "JOIN chains c ON c.id=b.chain_id WHERE b.prices_at IS NOT NULL").fetchall()
    out = []
    for r in rows:
        d = None
        g = (r[9], r[10]) if r[9] is not None else (geo.get(r[6]) if r[6] else None)
        if center and g:
            d = haversine(center, g)
        elif r[6] == label:
            d = 0.0
        if d is not None and d <= radius_km:
            out.append(dict(id=r[0], chain_id=r[1], chain=r[2], online=r[3], name=r[4], address=r[5], city=r[6], prices_at=r[7],
                            promos_at=r[8], distance_km=round(d, 1)))
    return label, out


# --------------------------------------------------------------------------
# pricing a basket
# --------------------------------------------------------------------------
def line_cost(prod, price_row, qty, qunit, promos, include_club=False):
    """-> (cost, promo|None, shown_price_per_unit)"""
    price, uprice, unit_text = price_row
    if prod["weighted"] or (qunit == "kg" and prod["size"] and prod["size_unit"] == "g"):
        if prod["weighted"]:
            pk = per_kg(price, uprice, unit_text)
            return round(pk * qty, 2), None, pk
        pk = price / (prod["size"] / 1000.0)
        return round(pk * qty, 2), None, pk
    tot, p = promo_total(qty, price, promos, include_club)
    return tot, p, price


def type_options(cat, raw, limit=8):
    """kinds of a generic product ("אורז" -> בסמטי / פרסי / יסמין ...): the commonest extra words in the names, brands and units left out."""
    toks = parse_line(raw)["tokens"]
    if not toks:
        return []
    ids, _ = cat.candidates(toks)
    qset, bs, freq = set(toks), _brand_stems(), {}
    for i in ids:
        p = cat.by_id[i]
        if p["first"] != toks[0] or (p["toks"] & NOT_PLAIN_STEMS):
            continue                                   # "שוקולד חלב", "פירורי לחם" are other things
        for t in p["toks"]:
            if t in qset or t in bs or t in UNITW or len(t) < 3 or re.fullmatch(r"[\d.]+%?", t) or t.endswith("%"):
                continue
            freq[t] = freq.get(t, 0) + p["nchains"]
    top = sorted(freq.items(), key=lambda kv: -kv[1])
    return [dict(label=t, choice=t, weight=n) for t, n in top[:limit] if n >= 3]


CAND_CAP = 400


def price_basket(db, cat, lines, branches, now=None, drop_brand=False):
    now = now or int(time.time())
    bids = [b["id"] for b in branches]
    # availability per item over the region (for the candidate sets)
    all_ids = set()
    pre = []
    for ln in lines:
        variants = [list(ln["tokens"])]
        if drop_brand:
            bs = _brand_stems()
            variants.append([t for t in ln["tokens"] if t not in bs] or list(ln["tokens"]))
        for toks in variants:
            ids, _ = cat.candidates(toks)
            if not ids and len(toks) > 1:
                for k in range(len(toks) - 1, 0, -1):
                    ids, _ = cat.candidates(toks[:k])
                    if ids:
                        break
            ids = set(sorted(ids, key=lambda i: -cat.by_id[i]["nchains"])[:CAND_CAP])    # most widely sold first
            pre.append(ids)
            all_ids |= ids
    avail = {}
    if bids and all_ids:
        ph = ",".join("?" * len(bids))
        ids = list(all_ids)
        for i in range(0, len(ids), 400):
            ch = ids[i:i + 400]
            for iid, n in db.execute("SELECT item_id,COUNT(*) FROM prices WHERE branch_id IN (%s) AND item_id IN (%s) GROUP BY item_id"
                                     % (ph, ",".join("?" * len(ch))), bids + ch):
                avail[iid] = n
    resolved = [resolve_line(cat, ln, avail, drop_brand=drop_brand and ln["brand"]) for ln in lines]
    set_ids = {p["id"] for r in resolved for p in r["set"]}
    prices = load_prices(db, bids, set_ids) if bids else {}
    promos = load_promos(db, bids, set_ids, now)
    results = {}
    for b in branches:
        tot, missing, items, club_saving = 0.0, [], [], 0.0
        for r in resolved:
            ln = r["line"]
            best = None
            opts = []
            allowed = None
            if r.get("tiers"):
                for t in r["tiers"]:
                    if any((b["id"], i) in prices for i in t):
                        allowed = set(t)
                        break
            for p in r["set"]:
                if allowed is not None and p["id"] not in allowed:
                    continue
                pr = prices.get((b["id"], p["id"]))
                if not pr:
                    continue
                cost, promo, unit = line_cost(p, pr, ln["qty"], ln["qty_unit"], promos.get((b["id"], p["id"]), []))
                opts.append((cost, p["name"]))
                if best is None or cost < best[0]:
                    best = (cost, p, promo, unit, pr)
            if best is None:
                missing.append(ln["raw"])
                items.append(dict(line=ln["raw"], found=False, text="לא נמצא בסניף הזה"))
                continue
            cost, p, promo, unit, pr = best
            ccost, cpromo, _ = line_cost(p, pr, ln["qty"], ln["qty_unit"], promos.get((b["id"], p["id"]), []), include_club=True)
            it = dict(line=ln["raw"], found=True, name=p["name"], barcode=p["barcode"], qty=ln["qty"], qty_unit=ln["qty_unit"],
                      unit_price=round(unit, 2), shelf_total=round(unit * ln["qty"], 2), total=cost)
            if len(opts) >= 3:       # cheapest is the one shown; also the middle and the dearest of the same kind
                opts.sort()
                it["options"] = [dict(label=l, name=o[1], total=round(o[0], 2)) for l, o in
                                 (("זול", opts[0]), ("בינוני", opts[len(opts) // 2]), ("יקר", opts[-1]))]
            if promo:
                it["promo"] = dict(description=promo["desc"], saving=round(unit * ln["qty"] - cost, 2), club_only=False)
            if ccost < cost - 0.005 and cpromo:
                it["club_note"] = dict(description=cpromo["desc"], total_with_club=ccost, needs_club=bool(cpromo["club"]), coupon=bool(cpromo["coupon"]))
                club_saving += cost - ccost
            tot += cost
            items.append(it)
        results[b["id"]] = dict(branch=b, total=round(tot, 2), missing=missing, items=items, club_saving=round(club_saving, 2))
    return resolved, results


def rank(results):
    """sort: fewest missing first, then total.  estimated_total fills a missing line with the median found elsewhere."""
    line_prices = {}
    for r in results.values():
        for it in r["items"]:
            if it.get("found"):
                line_prices.setdefault(it["line"], []).append(it["total"])
    med = {k: sorted(v)[len(v) // 2] for k, v in line_prices.items()}
    for r in results.values():
        r["estimated_total"] = round(r["total"] + sum(med.get(m, 0) for m in r["missing"]), 2)
    return sorted(results.values(), key=lambda r: (len(r["missing"]), r["total"]))


def best_split(ranked, nlines):
    """cheapest way to buy the basket in 2 branches (of the 12 best-covered)."""
    pool = ranked[:12]
    best = None
    for a, b in itertools.combinations(pool, 2):
        tot, ok, pick = 0.0, True, []
        for k in range(nlines):
            ia, ib = a["items"][k], b["items"][k]
            c = [(x["total"], w) for x, w in ((ia, a), (ib, b)) if x.get("found")]
            if not c:
                ok = False
                break
            m = min(c, key=lambda t: t[0])
            tot += m[0]
            pick.append(m[1]["branch"]["id"])
        if ok and (best is None or tot < best[0]):
            best = (round(tot, 2), a, b, pick)
    return best


def fmt_time(ts):
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else None


def compare(db, cat, items_text, location, radius_km=10, now=None, geo=None, max_results=10, images=None, online_db=None):
    geo = geo if geo is not None else load_geo()
    if isinstance(items_text, (list, tuple)):
        raw_lines = []
        for x in items_text:
            raw_lines += split_lines(x) if isinstance(x, str) else [str(x)]
    else:
        raw_lines = split_lines(items_text or "")
    lines = [parse_line(x) for x in raw_lines][:60]
    if not lines:
        raise ValueError("הרשימה ריקה")
    label, branches = region_branches(db, location, radius_km, geo)
    if not branches:
        return dict(location=label, radius_km=radius_km, lines=[], branches=[], message="לא נמצאו סניפים עם מחירים ברדיוס הזה. הגדילו את הרדיוס.")
    resolved, results = price_basket(db, cat, lines, branches, now)
    ranked = rank(results)
    comp = [r for r in ranked if not r["missing"]] or ranked
    tots = [r["estimated_total"] for r in comp]
    avg = sum(tots) / len(tots)
    dearest = max(tots)
    out_b = []
    for r in ranked[:max_results]:
        b = r["branch"]
        out_b.append(dict(chain=b["chain"], branch=b["name"], address=b["address"], city=b["city"], distance_km=b["distance_km"],
                          total=r["total"], estimated_total=r["estimated_total"], missing=r["missing"],
                          saving_vs_dearest=round(dearest - r["estimated_total"], 2), saving_vs_average=round(avg - r["estimated_total"], 2),
                          prices_as_of=fmt_time(b["prices_at"]), opening_hours=None, order_online=b["online"], items=r["items"],
                          club_extra_saving=r["club_saving"]))
    variants = {}
    if ranked:
        top = ranked[0]
        full = [r for r in ranked if not r["missing"]] or ranked
        nb = min(full, key=lambda r: r["estimated_total"] + 1.0 * (r["branch"]["distance_km"] or 0))   # each km costs ~1 shekel
        variants["cheap_and_near"] = dict(chain=nb["branch"]["chain"], branch=nb["branch"]["name"], total=nb["total"],
                                          distance_km=nb["branch"]["distance_km"], text="הסל הכי זול והכי קרוב (כל ק\"מ נחשב ₪1)")
        variants["best_single"] = dict(chain=top["branch"]["chain"], branch=top["branch"]["name"], total=top["total"])
        sp = best_split(ranked, len(lines))
        if sp:
            tot, a, b, pick = sp
            gain = round(top["total"] - tot, 2) if not top["missing"] else None
            worth = gain is not None and (gain >= 15 or gain >= 0.08 * top["total"])
            variants["split_two"] = dict(total=tot, stores=[a["branch"]["chain"] + " " + (a["branch"]["name"] or ""), b["branch"]["chain"] + " " + (b["branch"]["name"] or "")],
                                         saving_vs_single=gain, worth_it=worth,
                                         advice=("שווה: חיסכון של ₪%.0f" % gain if worth else "לא שווה את הנסיעה הנוספת") if gain is not None else None)
        pinned = [ln for ln in lines if ln["brand"]]
        if pinned:
            _, res2 = price_basket(db, cat, lines, [top["branch"]], now, drop_brand=True)
            r2 = list(res2.values())[0]
            gain = round(top["total"] - r2["total"], 2)
            if gain > 0.5 and not r2["missing"]:
                swaps = [dict(was=a_["name"], now=b_["name"]) for a_, b_ in zip(top["items"], r2["items"])
                         if a_.get("found") and b_.get("found") and a_["name"] != b_["name"]]
                variants["cheaper_equivalents"] = dict(total=r2["total"], saving=gain, swaps=swaps,
                                                       text="אותו סל, מותגים זולים יותר: חיסכון ₪%.0f" % gain)
    if images:                       # {barcode: {url, thumb, credit, source_url}} from the Open Food Facts cache
        for bo in out_b:
            for it in bo["items"]:
                it["image"] = images.get(it.get("barcode")) if it.get("found") else None
    qs = [r["question"] for r in resolved if r.get("question")][:2]
    lines_out = []
    for r in resolved:
        ln = r["line"]
        lines_out.append(dict(line=ln["raw"], qty=ln["qty"], qty_unit=ln["qty_unit"], status=r["status"], note=r.get("note"),
                              matches=[p["name"] for p in r["set"][:5]], question=r.get("question")))
    oldest = min((b["prices_at"] for b in branches if b["prices_at"]), default=None)
    online = None
    if online_db:
        try:
            try:
                from . import online as _online
            except ImportError:
                import online as _online  # type: ignore
            online = _online.offers(online_db, resolved, lines, tokens_of)
            if images:
                pass
        except Exception:
            online = None
    return dict(location=label, radius_km=radius_km, branches_considered=len(branches), lines=lines_out, questions=qs, online=online,
                branches=out_b, variants=variants, average_total=round(avg, 2),
                prices_as_of=("מחירים מעודכנים ל-" + fmt_time(oldest)) if oldest else None,
                disclaimer="מחירי מדף כולל מע\"מ מקובצי השקיפות של הרשתות. מחיר מועדון/קופון מוצג בנפרד. המרחק משוער (מרכז העיר).")
