#!/usr/bin/env python3
"""The automatic shopper: searches the live site the way customers do and reports what is broken.

    python monitor/shopper.py [BASE_URL]        (or set ACTOLYX_API)

Reads   monitor/queries.json                 the searches and what a good answer is
Writes  monitor/reports/latest.md            the report, in Hebrew
        monitor/reports/latest.json          the same, machine-readable
        monitor/reports/history.jsonl        one summary line per run
        monitor/reports/state.json           what was failing last run (fault tracking)

Read-only towards the site and the stores: searches and page loads only.
Exit code 2 when the status is "תקלה חמורה" (so the GitHub job fails and the owner gets an email).
Standard library plus httpx.
"""
import argparse
import asyncio
import datetime as dt
import json
import os
import random
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

import httpx

HERE = Path(__file__).resolve().parent
DEFAULT_API = "https://nexusai-backend-osr6.onrender.com"

PARALLEL = 4               # searches in flight at once
PAUSE = 0.25               # seconds each worker rests between searches
SEARCH_TIMEOUT = 30        # a customer has left long before this
SEARCH_BUDGET = 400        # seconds for all searches; what does not fit is reported as not run
NOT_LIVE_PER_RUN = 40      # verticals not live yet: a rotating sample each run
LINKS_PER_RUN = 30
LINKS_PER_STORE = 2
LINK_RECHECKS = 8
STALE_HOURS = 12
SLOW_CUSTOMER_SECONDS = 5
HISTORY_LINES = 3000
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

# kind -> (harm rank: lower hurts the shopper more, Hebrew title, what it means)
KINDS = {
    "health":         (0, "השרת לא עונה", "בדיקת הבריאות של השרת נכשלה"),
    "search_error":   (1, "חיפוש נכשל", "הקונה מקבל שגיאה או מחכה בלי סוף"),
    "no_results":     (2, "אין תוצאות למוצר שאמור להיות", "הקונה רואה 'לא נמצאו מוצרים'"),
    "wrong_type":     (3, "מוצר לא נכון בראש התוצאות", "סוג מוצר אחר או אביזר מופיע בין הראשונים"),
    "link_dead":      (4, "קישור לחנות לא עובד", "הקונה לוחץ ומגיע לדף שבור או לדף אחר"),
    "link_price":     (5, "המחיר בחנות שונה מהמחיר אצלנו", "הקונה רואה אצלנו מחיר אחד ובחנות מחיר אחר"),
    "legacy":         (6, "נפל לחיפוש הישן (איטי, כרטיסי זאפ)", "אין התאמה בקטלוג, הקונה מחכה ומקבל 3 כרטיסים חלשים"),
    "wrong_model":    (7, "קוד דגם לא מוביל לדגם", "חיפוש לפי קוד דגם לא מחזיר את הדגם ראשון"),
    "wrong_size":     (8, "מידה לא נכונה", "התוצאות הראשונות לא במידה שהקונה ביקש"),
    "wrong_brand":    (9, "מותג לא נכון", "הקונה ביקש מותג ורוב התוצאות הראשונות ממותג אחר"),
    "picks":          (10, "הבחירות לא הגיוניות", "'הזול ביותר' אינו הזול, או 'רמה גבוהה' זולה מהאחרות"),
    "fields":         (11, "כרטיס חסר", "חסרים שם, מחיר, חנות, תמונה או קישור, או שהמחיר לא קריא"),
    "slow":           (12, "חיפוש איטי", "התשובה הגיעה אחרי יותר זמן מהמותר"),
    "few_results":    (13, "מעט מדי תוצאות", "פחות תוצאות מהמינימום שנקבע לחיפוש"),
    "comparison":     (14, "שורת ההשוואה לא תואמת את החנויות", "הטקסט 'הזול ביותר מתוך N חנויות' לא מסכים עם רשימת החנויות"),
    "duplicate":      (15, "אותו מוצר פעמיים", "אותו דגם מופיע בשני כרטיסים באותה תשובה"),
    "price_outlier":  (16, "מחיר חריג לסוג המוצר", "מחיר רחוק מאוד משאר התוצאות - לרוב אביזר או טעות"),
    "junk":           (17, "זבל בשמות מוצרים", "טקסט פרסומי או קוד HTML בשם המוצר"),
    "store_drop":     (4, "חנות איבדה מוצרים", "מספר המוצרים של החנות ירד ביותר משליש"),
    "store_stale":    (6, "נתוני חנות ישנים", "החנות לא עודכנה יותר מ-12 שעות - המחירים עלולים להיות לא נכונים"),
    "catalog_broken": (0, "הקטלוג ריק או לא נטען", "האתר עונה מקטלוג ריק, או שטעינת הקטלוג ורענונו נכשלים"),
    "catalog_stale":  (3, "הקטלוג כולו לא מתעדכן", "לא הייתה סריקה יותר מ-12 שעות"),
    "customer_error": (2, "חיפושים של לקוחות אמיתיים נכשלו", "לקוחות קיבלו שגיאה"),
    "monitor":        (18, "הבדיקה לא הושלמה", "חלק מהחיפושים לא רצו בזמן שהוקצב"),
}
HARD = {"search_error", "no_results"}
# faults that a deploy window can cause once; reported as "transient" until seen in two runs in a row
MAY_BE_TRANSIENT = {"search_error", "no_results", "slow", "legacy", "link_dead", "link_price", "few_results",
                    "customer_error", "monitor"}

QUOTES = "\"'`״׳“”‘’′″"
_Q_RE = re.compile("[" + re.escape(QUOTES) + "]")
_SEP_RE = re.compile(r"[-–—_/|,()\[\]+:;.!?*]+")
_HEB = "א-ת"


def norm(s):
    """Lower-case, drop quote marks, turn punctuation into spaces."""
    s = _Q_RE.sub("", (s or "").lower())
    s = _SEP_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def has_word(text_n, word, brand=False):
    """Is `word` in the normalised text? Latin words need word boundaries; Hebrew product words match as
    substrings (נעל matches נעלי); Hebrew brand names need a word boundary (דל must not match דלת)."""
    w = norm(word)
    if not w:
        return False
    if re.fullmatch(r"[a-z0-9 .]+", w):
        return re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text_n) is not None
    if brand:
        return re.search(r"(?<![%s])[בלמהושכ]?%s(?![%s])" % (_HEB, re.escape(w), _HEB), text_n) is not None
    return w in text_n


def parse_price(p):
    if isinstance(p, (int, float)):
        return float(p)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(p or ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


UNITS = {
    "kg": r'(\d+(?:\.\d+)?)\s*(?:ק"?ג|קילו|kg)',
    "liter": r'(\d+(?:\.\d+)?)\s*(?:ליטר|ל\b|l\b|lt\b)',
    "inch": r'(\d{2,3}(?:\.\d)?)\s*(?:אינץ|אינטש|אינצ|"|inch|in\b)',
    "hp": r'(\d(?:\.\d+)?)\s*(?:כ"?ס|כוח סוס|כח סוס|hp\b)',
    "cm": r'(\d{2,3})\s*(?:ס"?מ|cm\b)',
    "drawers": r'(\d+)\s*מגירות',
    "burners": r'(\d)\s*להבות',
}
UNIT_HE = {"kg": 'ק"ג', "liter": "ליטר", "inch": "אינץ'", "hp": 'כ"ס', "cm": 'ס"מ', "drawers": "מגירות", "burners": "להבות"}
TV_SIZES = {24, 32, 40, 42, 43, 48, 50, 55, 58, 60, 65, 70, 75, 77, 83, 85, 86, 98, 100}


def size_values(title, unit):
    t = re.sub("[״“”″]|''|׳׳", '"', (title or "").lower())
    vals = [float(v) for v in re.findall(UNITS[unit], t)]
    if not vals and unit == "inch":
        vals = [float(v) for v in re.findall(r"(?<![\d.])(\d{2,3})(?![\d.])", t) if int(v) in TV_SIZES]
    return vals


JUNK_RE = re.compile(
    r"&#?\w{2,6};|<\/?[a-z][^>]*>|!!+|במלאי|משלוח מהיר|משלוח חינם|יבואן רשמי\s*\||\|\s*(?:אחריות )?יבואן רשמי|מבצע!|הכי זול|\s\|\s*$")


def shorten(s, n=70):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- searching

async def one_search(client, base, q):
    """POST the search, poll its status the way the page does. Returns (seconds, results, error)."""
    t0 = time.monotonic()
    try:
        r = await client.post(base + "/amazon/search", json={"query": q, "limit": 8})
        if r.status_code != 200:
            return time.monotonic() - t0, [], "HTTP %s בשליחת החיפוש" % r.status_code
        task = r.json().get("task_id")
        if not task:
            return time.monotonic() - t0, [], "התשובה בלי task_id"
        while True:
            s = await client.get(base + "/amazon/status/" + task)
            if s.status_code != 200:
                return time.monotonic() - t0, [], "HTTP %s בבדיקת הסטטוס" % s.status_code
            d = s.json()
            st = d.get("status")
            if st == "completed":
                return time.monotonic() - t0, d.get("results") or [], d.get("error")
            if st in ("failed", "error"):
                return time.monotonic() - t0, d.get("results") or [], d.get("error") or "status=%s" % st
            if time.monotonic() - t0 > SEARCH_TIMEOUT:
                return time.monotonic() - t0, [], "אין תשובה אחרי %d שניות" % SEARCH_TIMEOUT
            await asyncio.sleep(0.4)
    except (httpx.HTTPError, ValueError) as e:
        return time.monotonic() - t0, [], "%s: %s" % (type(e).__name__, shorten(e, 80))


def is_catalogue(results):
    return bool(results) and all(str(r.get("nexus_id") or "").startswith("catalog_") for r in results)


def evaluate(entry, cfg, seconds, results, error):
    """Run every check on one answer. Returns a list of (kind, expected, got)."""
    d = cfg["defaults"]
    typ = cfg["types"].get(entry.get("type"), {})
    any_of = entry.get("any_of", typ.get("any_of", []))
    not_lead = entry.get("not_lead", typ.get("not_lead", []))
    accessories = entry.get("accessories", typ.get("accessories", []))
    min_results = entry.get("min_results", d["min_results"])
    top_n = entry.get("top_n", d["top_n"])
    lead_n = entry.get("lead_n", d["lead_n"])
    max_seconds = entry.get("max_seconds", d["max_seconds"])
    fails = []

    if error:
        return [("search_error", "תשובה תקינה", shorten(error, 90))]
    if not results:
        return [("no_results", "לפחות %d תוצאות" % min_results, "0 תוצאות אחרי %.1f שניות" % seconds)]

    titles = [str(r.get("title") or "") for r in results]
    tn = [norm(t) for t in titles]
    catalogue = is_catalogue(results)

    if not catalogue:
        stores = sorted({str(r.get("provider_name") or r.get("site") or "?") for r in results})
        fails.append(("legacy", "תשובה מהקטלוג בתוך %g שניות" % max_seconds,
                      "%d תוצאות מ-%s אחרי %.1f שניות" % (len(results), ", ".join(stores)[:40], seconds)))

    # --- product type: one of the words in every one of the top results; nothing forbidden in the lead
    top = list(range(min(top_n, len(results))))
    if any_of:
        bad = [i for i in top if not any(has_word(tn[i], w) for w in any_of)]
        if bad:
            fails.append(("wrong_type", "בכל %d הראשונות: %s" % (len(top), " / ".join(any_of[:3])),
                          "מקום %d: %s" % (bad[0] + 1, shorten(titles[bad[0]], 60))
                          + (" (ועוד %d)" % (len(bad) - 1) if len(bad) > 1 else "")))
    if (not_lead or accessories) and not any(k == "wrong_type" for k, _, _ in fails):
        for i in range(min(lead_n, len(results))):
            hit = next((w for w in not_lead if has_word(tn[i], w)), None)
            if not hit:
                # an accessory word counts only when it comes before the product word ("מוט לשואב אבק"),
                # not after it ("שואב אבק עם מברשת")
                at = [tn[i].find(norm(w)) for w in any_of if has_word(tn[i], w)]
                first_type = min(at) if at else len(tn[i]) + 1
                hit = next((w for w in accessories if has_word(tn[i], w) and tn[i].find(norm(w)) < first_type), None)
            if hit:
                fails.append(("wrong_type", "בלי '%s' בשלוש הראשונות" % hit,
                              "מקום %d: %s" % (i + 1, shorten(titles[i], 60))))
                break
    if entry.get("must_contain"):
        first = norm(titles[0] + " " + str(results[0].get("model") or "")).replace(" ", "")
        miss = [w for w in entry["must_contain"] if norm(w).replace(" ", "") not in first]
        if miss:
            fails.append(("wrong_model", "התוצאה הראשונה היא %s" % " ".join(entry["must_contain"]),
                          shorten(titles[0], 60)))
    if entry.get("size"):
        sz = entry["size"]
        bad = []
        for i in top:
            vals = size_values(titles[i], sz["unit"])
            if vals and not any(sz["min"] <= v <= sz["max"] for v in vals):
                bad.append((i, vals[0]))
        if bad:
            rng = ("%g" % sz["min"]) if sz["min"] == sz["max"] else "%g–%g" % (sz["min"], sz["max"])
            fails.append(("wrong_size", "%s %s בכל %d הראשונות" % (rng, UNIT_HE[sz["unit"]], len(top)),
                          "מקום %d: %g %s – %s" % (bad[0][0] + 1, bad[0][1], UNIT_HE[sz["unit"]], shorten(titles[bad[0][0]], 45))
                          + (" (ועוד %d)" % (len(bad) - 1) if len(bad) > 1 else "")))
    if entry.get("brand"):
        b = entry["brand"]
        names = cfg["brands"].get(b["name"], [b["name"]])
        with_brand = [i for i in top if any(has_word(tn[i], w, brand=True) for w in names)]
        share = len(with_brand) / len(top)
        if share + 1e-9 < b["share"]:
            other = next(i for i in top if i not in with_brand)
            fails.append(("wrong_brand", "%d%% מ-%d הראשונות של %s" % (round(b["share"] * 100), len(top), names[-1]),
                          "%d מתוך %d; למשל: %s" % (len(with_brand), len(top), shorten(titles[other], 50))))

    if not catalogue:
        return fails        # the rest only makes sense for catalogue cards

    if len(results) < min_results:
        fails.append(("few_results", "לפחות %d תוצאות" % min_results, "%d תוצאות" % len(results)))
    if seconds > max_seconds:
        fails.append(("slow", "עד %g שניות" % max_seconds, "%.1f שניות" % seconds))

    # --- every card complete, price readable
    prices = []
    for i, r in enumerate(results):
        missing = [he for f, he in (("title", "שם"), ("price", "מחיר"), ("provider_name", "חנות"),
                                    ("image", "תמונה"), ("url", "קישור")) if not str(r.get(f) or "").strip()]
        p = parse_price(r.get("price"))
        if p is None or p <= 0:
            if "מחיר" not in missing:
                missing.append("מחיר לא קריא (%s)" % shorten(r.get("price"), 15))
        if str(r.get("url") or "").strip() and not str(r["url"]).startswith("http"):
            missing.append("קישור לא תקין")
        prices.append(p)
        if missing:      # collected per store by the caller: one fault per store, not one per search
            fails.append(("fields", str(r.get("provider_name") or r.get("site") or "?"),
                          "%s – %s" % (", ".join(missing), shorten(titles[i], 50))))

    # --- the three picks make sense
    picks = {r.get("pick"): prices[i] for i, r in enumerate(results) if r.get("pick") and prices[i]}
    if "cheapest" in picks and any(v < picks["cheapest"] - 0.5 for k, v in picks.items() if k != "cheapest"):
        fails.append(("picks", "'הזול ביותר' הוא הזול מבין הבחירות",
                      " · ".join("%s ₪%g" % (k, v) for k, v in picks.items())))
    elif "premium" in picks and any(v > picks["premium"] + 0.5 for k, v in picks.items() if k != "premium"):
        fails.append(("picks", "'רמה גבוהה' אינה זולה מהבחירות האחרות",
                      " · ".join("%s ₪%g" % (k, v) for k, v in picks.items())))

    # --- comparison_text agrees with other_offers
    for i, r in enumerate(results):
        why = comparison_problem(r, prices[i])
        if why:          # collected per cause by the caller
            fails.append(("comparison", why[0], "%s – %s" % (why[1], shorten(titles[i], 40))))

    # --- no product twice
    seen = {}
    for i, r in enumerate(results):
        keys = [("u", str(r.get("url") or "").split("?")[0])]
        m = re.sub(r"[^A-Z0-9]", "", str(r.get("model") or "").upper())
        if len(m) >= 5:
            keys.append(("m", m))
        keys.append(("t", tn[i] + "|" + str(r.get("provider_name"))))
        dup = next((k for k in keys if k[1] and k in seen), None)
        if dup:
            fails.append(("duplicate", "כל מוצר פעם אחת",
                          "מקומות %d ו-%d: %s" % (seen[dup] + 1, i + 1, shorten(titles[i], 50))))
            break
        for k in keys:
            seen[k] = i

    # --- price sane for the product type: far from the other results of the same search
    if any_of and len([p for p in prices if p]) >= 6:
        med = statistics.median([p for p in prices if p])
        for i, p in enumerate(prices):
            if p and (p < med / 12 or p > med * 20):
                fails.append(("price_outlier", "מחיר בסביבת ₪%s (החציון בתשובה)" % fmt_num(med),
                              "מקום %d: ₪%s – %s" % (i + 1, fmt_num(p), shorten(titles[i], 45))))
                break
    return fails


def comparison_problem(r, price):
    ct = r.get("comparison_text")
    offers = r.get("other_offers") or []
    sc = r.get("stores_count")
    """Returns (cause, detail) or None. The cause is the fault's stable name."""
    if not ct:
        if offers:
            return ("יש חנויות אחרות ואין שורת השוואה", "%d חנויות אחרות" % len(offers))
        return None
    m = re.search(r"מתוך (\d+) חנויות", ct)
    if m:
        n = int(m.group(1))
        if sc is not None and sc != n:
            return ("מספר החנויות בטקסט שונה מהנתונים", "בטקסט %d, בנתונים %s" % (n, sc))
        if len(offers) != n - 1:
            return ("מספר החנויות בטקסט שונה מהרשימה", "בטקסט %d חנויות, ברשימה %d אחרות" % (n, len(offers)))
    by_name = defaultdict(list)
    for o in offers:
        by_name[norm(o.get("store_name"))].append((parse_price(o.get("price")), parse_price(o.get("total"))))
    by_product_price = "לפי מחיר המוצר" in ct
    for seg in ct.split("·"):
        sm = re.match(r"\s*ב(.+?)\s*₪\s*([\d,]+(?:\.\d+)?)\s*$", seg)
        if not sm:
            continue
        name, p = norm(sm.group(1)), float(sm.group(2).replace(",", ""))
        if name not in by_name:
            return ("חנות בטקסט שאינה ברשימה", "'%s'" % sm.group(1))
        near = lambda x: x is not None and abs(x - p) < 1
        if any(near(pr) for pr, _ in by_name[name]):
            continue
        if any(near(tot) for _, tot in by_name[name]):
            if by_product_price:
                pr = by_name[name][0][0] or 0
                return ("כתוב 'לפי מחיר המוצר' אבל המחיר של החנות האחרת כולל משלוח (החיסכון מנופח)",
                        "%s: מוצג ₪%g, מחיר המוצר ₪%g" % (sm.group(1), p, pr))
            continue
        return ("מחיר בטקסט שונה מהמחיר ברשימה", "%s: בטקסט ₪%g, ברשימה ₪%g" % (sm.group(1), p, by_name[name][0][0] or 0))
    if by_product_price and price:
        others = [pr for v in by_name.values() for pr, _ in v if pr]
        if "הזול ביותר" in ct and others and min(others) < price - 0.5:
            return ("כתוב 'הזול ביותר' ויש חנות זולה יותר", "אצלנו ₪%g, חנות אחרת ₪%g" % (price, min(others)))
        sm = re.search(r"חיסכון עד ₪\s*([\d,]+(?:\.\d+)?)", ct)
        if sm and others:
            s = float(sm.group(1).replace(",", ""))
            if abs((max(others) - price) - s) > 1.5:
                return ("סכום החיסכון לא תואם את המחירים", "כתוב ₪%g, לפי מחירי המוצר ₪%g" % (s, max(others) - price))
    return None


def fmt_num(x):
    return "{:,.0f}".format(x) if abs(x - round(x)) < 0.005 else "{:,.2f}".format(x)


# ---------------------------------------------------------------- store links

def strip_tracking(url):
    """The monitor must not look like customers we sent: drop our utm tags before visiting the store."""
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


PRICE_PATTERNS = [
    r'"(?:price|lowPrice|highPrice)"\s*:\s*"?\s*([\d][\d,]*(?:\.\d+)?)',
    r'(?:product:price:amount|og:price:amount)["\']\s+content=["\']([\d][\d,]*(?:\.\d+)?)',
    r'content=["\']([\d][\d,]*(?:\.\d+)?)["\']\s+(?:property|name)=["\'](?:product:price:amount|og:price:amount)',
    r'itemprop=["\']price["\'][^>]*?content=["\']([\d][\d,]*(?:\.\d+)?)',
    r'content=["\']([\d][\d,]*(?:\.\d+)?)["\'][^>]*?itemprop=["\']price["\']',
    r'data-price(?:-amount)?=["\']([\d][\d,]*(?:\.\d+)?)["\']',
]
# Per store, only where a simple rule works better than the generic ones: {site: [regex with one price group]}
STORE_PRICE_PATTERNS = {}
BLOCK_MARKS = ("just a moment", "cf-challenge", "captcha", "access denied", "attention required", "incapsula",
               "are you a robot", "px-captcha")
GONE_MARKS = ("הדף לא נמצא", "העמוד לא נמצא", "המוצר לא נמצא", "page not found", "עמוד לא קיים", "404 not found",
              "המוצר אינו קיים", "מוצר זה אינו זמין")


def page_prices(body, site):
    found = set()
    for pat in STORE_PRICE_PATTERNS.get(site, []) + PRICE_PATTERNS:
        for m in re.findall(pat, body, flags=re.I):
            try:
                v = float(m.replace(",", ""))
            except ValueError:
                continue
            if v > 0:
                found.add(v)
    return found


async def check_link(client, item):
    """One GET to the store page. Returns the item with outcome: ok_price / ok_loaded / blocked /
    unreachable / dead / price."""
    out = dict(item)
    url = strip_tracking(item["url"])
    try:
        r = await client.get(url, follow_redirects=True, timeout=20,
                             headers={"User-Agent": UA, "Accept-Language": "he-IL,he;q=0.9,en;q=0.7",
                                      "Accept": "text/html,application/xhtml+xml"})
    except httpx.HTTPError as e:
        out.update(outcome="unreachable", detail="%s" % type(e).__name__)
        return out
    body = r.text[:2_000_000] if r.content else ""
    low = body.lower()
    out["http"] = r.status_code
    if r.status_code in (401, 403, 429, 503) or (len(body) < 20000 and any(m in low for m in BLOCK_MARKS)):
        out.update(outcome="blocked", detail="HTTP %s – החנות חוסמת בדיקה אוטומטית" % r.status_code)
        return out
    if r.status_code in (404, 410):
        out.update(outcome="dead", detail="HTTP %s" % r.status_code)
        return out
    if r.status_code >= 400:
        out.update(outcome="unreachable", detail="HTTP %s" % r.status_code)
        return out
    final = urlsplit(str(r.url))
    if urlsplit(url).path.strip("/") and not final.path.strip("/") and not final.query:
        out.update(outcome="dead", detail="הקישור מעביר לדף הבית של החנות")
        return out

    ours = item["price"]
    flat = norm(re.sub(r"<[^>]+>", " ", body))
    model = re.sub(r"[^a-z0-9]", "", str(item.get("model") or "").lower())
    has_model = len(model) >= 5 and model in re.sub(r"[^a-z0-9]", "", low)
    words = [w for w in norm(item.get("title")).split() if len(w) >= 3][:8]
    has_title = bool(words) and sum(1 for w in words if w in flat) >= max(2, int(len(words) * 0.6))
    structured = page_prices(body, item.get("site"))
    as_text = [fmt_num(ours), ("%g" % ours)]
    if abs(ours - round(ours)) > 0.005:
        as_text += ["{:,.2f}".format(ours), "%.2f" % ours, "{:,.1f}".format(ours)]
    in_text = any(re.search(r"(?<![\d,.])" + re.escape(t) + r"(?:\.0+)?(?![\d,]|\.\d)", body) for t in as_text)
    match = any(abs(v - ours) <= max(1.0, ours * 0.005) for v in structured)

    if match or in_text:
        out.update(outcome="ok_price", detail="המחיר בדף תואם")
    elif any(m in low for m in GONE_MARKS) and not has_model:
        out.update(outcome="dead", detail="הדף אומר שהמוצר לא נמצא")
    elif structured and (has_model or has_title):
        # several prices can sit on one page (related products); the closest one is the product's
        near = min(structured, key=lambda v: abs(v - ours))
        out.update(outcome="price", detail="אצלנו ₪%s, בדף החנות ₪%s" % (fmt_num(ours), fmt_num(near)), theirs=near)
    elif has_model or has_title:
        out.update(outcome="ok_loaded", detail="הדף נטען ומציג את המוצר; המחיר לא קריא אוטומטית")
    elif len(body) < 3000 or not structured:
        out.update(outcome="ok_loaded", detail="הדף נטען; התוכן נבנה בדפדפן ולא ניתן לבדיקה אוטומטית")
    else:
        out.update(outcome="dead", detail="הדף נטען אבל לא מציג את המוצר שלנו")
    return out


def pick_links(candidates, run_no, rechecks):
    """About 30 links, different stores each run, never more than a few per store."""
    rng = random.Random(run_no)
    by_store = defaultdict(list)
    for c in candidates.values():
        by_store[c["store"]].append(c)
    chosen, per_store = [], Counter()
    for c in rechecks:
        if per_store[c["store"]] < LINKS_PER_STORE + 1:
            chosen.append(dict(c, recheck=True))
            per_store[c["store"]] += 1
    stores = sorted(by_store)
    if stores:
        off = (run_no * 7) % len(stores)
        stores = stores[off:] + stores[:off]
    taken = {c["url"] for c in chosen}
    for _ in range(LINKS_PER_STORE):
        for s in stores:
            if len(chosen) >= LINKS_PER_RUN + len(rechecks):
                break
            pool = [c for c in by_store[s] if c["url"] not in taken]
            if pool and per_store[s] < LINKS_PER_STORE + 1:
                c = rng.choice(pool)
                chosen.append(c)
                taken.add(c["url"])
                per_store[s] += 1
    return chosen


# ---------------------------------------------------------------- the run

def israel_now():
    now = dt.datetime.now(dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo("Asia/Jerusalem"))
    except Exception:
        return now.astimezone(dt.timezone(dt.timedelta(hours=2)))


def he_time(iso):
    try:
        d = dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)
    return d.strftime("%d.%m %H:%M")


async def get_json(client, url, tries=1, **kw):
    last = None
    for i in range(tries):
        try:
            r = await client.get(url, **kw)
            if r.status_code == 200:
                return r.json(), None
            last = "HTTP %s" % r.status_code
        except (httpx.HTTPError, ValueError) as e:
            last = "%s" % type(e).__name__
        if i + 1 < tries:
            await asyncio.sleep(5)
    return None, last


async def run(base, out_dir, only_vertical=None, limit=None):
    cfg = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "state.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    first_ever = not state
    run_no = int(state.get("run_no", 0)) + 1
    started = israel_now()
    now_iso = started.isoformat(timespec="minutes")
    found = {}            # fault key -> {kind, subject, expected, got}
    tested = set()        # fault keys / subjects that were actually re-tested this run

    def fault(kind, subject, expected, got, **extra):
        found[kind + "|" + subject] = dict(kind=kind, subject=subject, expected=expected, got=got, **extra)

    limits = httpx.Limits(max_connections=PARALLEL + 4)
    async with httpx.AsyncClient(timeout=httpx.Timeout(SEARCH_TIMEOUT, connect=15), limits=limits,
                                 headers={"User-Agent": "actolyx-monitor/1.0 (automatic shopper)"}) as client:
        # ---- is the server there at all (three tries, so a restart is not an alarm)
        health, herr = await get_json(client, base + "/health", tries=3, timeout=40)
        build = (health or {}).get("build")
        tested.add("health|server")
        if not health or health.get("status") != "ok":
            fault("health", "server", "/health מחזיר ok", herr or json.dumps(health, ensure_ascii=False)[:80])

        # ---- the searches
        queries = [q for q in cfg["queries"] if not only_vertical or q["vertical"] == only_vertical]
        live = [q for q in queries if q.get("expected_today")]
        notlive = [q for q in queries if not q.get("expected_today")]
        if notlive:
            k = min(NOT_LIVE_PER_RUN, len(notlive))
            off = ((run_no - 1) * k) % len(notlive)
            notlive = (notlive + notlive)[off: off + k]
        todo = live + notlive
        if limit:
            todo = todo[:limit]
        answers = {}
        queue = asyncio.Queue()
        for q in todo:
            queue.put_nowait(q)
        deadline = time.monotonic() + SEARCH_BUDGET

        async def worker():
            while not queue.empty():
                entry = queue.get_nowait()
                if time.monotonic() > deadline or "health|server" in found:
                    continue
                sec, results, err = await one_search(client, base, entry["q"])
                answers[entry["q"]] = (entry, sec, results, err)
                await asyncio.sleep(PAUSE)

        t_search = time.monotonic()
        await asyncio.gather(*[worker() for _ in range(PARALLEL)])
        search_wall = time.monotonic() - t_search

        rows, junk, candidates, grouped = [], defaultdict(list), {}, defaultdict(list)
        notlive_state = dict(state.get("notlive", {}))
        for entry in todo:
            if entry["q"] not in answers:
                continue
            _, sec, results, err = answers[entry["q"]]
            fails = evaluate(entry, cfg, sec, results, err)
            # card-level findings are one fault per store / per cause, not one per search
            for k, subj, got in fails:
                if k in ("fields", "comparison") and entry.get("expected_today"):
                    grouped[(k, subj)].append((entry["q"], got))
            fails = [f for f in fails if f[0] not in ("fields", "comparison")]
            cat = is_catalogue(results)
            row = {"q": entry["q"], "vertical": entry["vertical"], "expected_today": bool(entry.get("expected_today")),
                   "seconds": round(sec, 2), "results": len(results),
                   "source": "catalog" if cat else ("legacy" if results else "none"),
                   "fails": [{"kind": k, "expected": e, "got": g} for k, e, g in fails]}
            if results:
                row["first"] = shorten(results[0].get("title"), 60)
            rows.append(row)
            if entry.get("expected_today"):
                for kname in KINDS:
                    tested.add(kname + "|" + entry["q"])
                for k, e, g in fails:
                    fault(k, entry["q"], e, g, note=entry.get("note"))
            else:
                notlive_state[entry["q"]] = {"vertical": entry["vertical"], "ok": not fails, "at": now_iso,
                                             "why": KINDS[fails[0][0]][1] if fails else ""}
            if cat:
                for r in results:
                    t = str(r.get("title") or "")
                    m = JUNK_RE.search(t)
                    if m:
                        junk[str(r.get("provider_name"))].append((m.group(0).strip(), t))
                    p = parse_price(r.get("price"))
                    if p and str(r.get("url") or "").startswith("http"):
                        candidates.setdefault(r["url"], {"url": r["url"], "price": p, "title": t, "site": r.get("site"),
                                                         "model": r.get("model"), "store": str(r.get("provider_name")),
                                                         "q": entry["q"]})
                    for o in r.get("other_offers") or []:
                        op = parse_price(o.get("price"))
                        if op and str(o.get("url") or "").startswith("http"):
                            candidates.setdefault(o["url"], {"url": o["url"], "price": op, "title": t, "site": o.get("store"),
                                                             "model": r.get("model"), "store": str(o.get("store_name")),
                                                             "q": entry["q"]})
        for store, items in junk.items():
            kinds_ = Counter(j for j, _ in items)
            fault("junk", store, "שמות נקיים", "%d שמות; למשל '%s' ב: %s" % (
                len({t for _, t in items}), kinds_.most_common(1)[0][0], shorten(items[0][1], 50)))
        for (k, subj), items in grouped.items():
            cards = {g for _, g in items}
            fault(k, subj, "כל כרטיס שלם" if k == "fields" else "שורת ההשוואה תואמת את רשימת החנויות",
                  "%d כרטיסים ב-%d חיפושים; למשל `%s`: %s" % (len(cards), len({q for q, _ in items}), items[0][0], items[0][1]))
        ran_live = [r for r in rows if r["expected_today"]]
        for kname in ("junk", "fields", "comparison"):
            for s in state.get("faults", {}):
                if s.startswith(kname + "|") and ran_live:
                    tested.add(s)
        not_run = len(todo) - len(rows)
        tested.add("monitor|run")
        if not_run and "health|server" not in found:
            fault("monitor", "run", "כל %d החיפושים בתוך %d שניות" % (len(todo), SEARCH_BUDGET), "%d לא רצו" % not_run)

        # ---- store links: a sample, plus the ones that failed last run
        rechecks = []
        for c in state.get("recheck_links", [])[:LINK_RECHECKS]:
            cur = candidates.get(c["url"])
            if cur is None and c.get("model"):
                d, _ = await get_json(client, base + "/catalog/search", params={"q": c["model"], "limit": 20})
                hit = next((x for x in (d or {}).get("results", []) if x.get("url") == c["url"]), None)
                if hit:
                    cur = dict(c, price=float(hit["price"]))
            if cur is None:
                tested.update(("link_dead|" + c["url"], "link_price|" + c["url"]))   # left the catalogue: closed
            else:
                rechecks.append(dict(cur, q=c.get("q", cur.get("q"))))
        chosen = pick_links(candidates, run_no, rechecks) if "health|server" not in found else []
        sem = asyncio.Semaphore(5)

        async def guarded(c):
            async with sem:
                return await check_link(client, c)

        # shuffle so two links of one store are not requested back to back
        random.Random(run_no).shuffle(chosen)
        links = await asyncio.gather(*[guarded(c) for c in chosen])
        next_rechecks = []
        for l in links:
            tested.update(("link_dead|" + l["url"], "link_price|" + l["url"]))
            if l["outcome"] in ("dead", "price"):
                kind = "link_dead" if l["outcome"] == "dead" else "link_price"
                fault(kind, l["url"], "הדף נטען והמחיר ₪%s" % fmt_num(l["price"]), l["detail"],
                      store=l["store"], title=shorten(l["title"], 60), q=l["q"])
                next_rechecks.append({k: l.get(k) for k in ("url", "price", "title", "site", "model", "store", "q")})

        # ---- the catalogue: stores that shrank, stores that went stale
        stats, serr = await get_json(client, base + "/catalog/stats", tries=2)
        baseline = dict(state.get("store_baseline", {}))
        store_rows = []
        freshest = {}
        if stats:
            for q in ("מקרר", "טלוויזיה", "שואב", "מיקרוגל", "מכונת", "מזגן", "תנור", "מדיח", "בלנדר", "קומקום", "תדיראן", "miele"):
                d, _ = await get_json(client, base + "/catalog/search", params={"q": q, "limit": 200})
                for x in (d or {}).get("results", []):
                    if x.get("updated_at"):
                        n = x.get("store_name")
                        freshest[n] = max(freshest.get(n, 0), x["updated_at"])
                await asyncio.sleep(0.2)
            by_store = stats.get("by_store") or {}
            now_ts = time.time()
            for s in sorted(set(by_store) | set(baseline)):
                n = by_store.get(s, 0)
                b = baseline.get(s, {})
                base_n = b.get("n", n)
                age = round((now_ts - freshest[s]) / 3600, 1) if s in freshest else None
                store_rows.append({"store": s, "products": n, "was": base_n, "age_hours": age})
                tested.update(("store_drop|" + s, "store_stale|" + s))
                if base_n and n < base_n * 2 / 3:
                    fault("store_drop", s, "כ-%d מוצרים" % base_n, "%d מוצרים" % n)
                    since = b.get("drop_since") or now_iso
                    # after a week accept the new size as normal
                    if (started - dt.datetime.fromisoformat(since)).days >= 7:
                        baseline[s] = {"n": n}
                    else:
                        baseline[s] = {"n": base_n, "drop_since": since}
                elif n:
                    baseline[s] = {"n": n}
                else:
                    baseline.pop(s, None)
                if age is not None and age > STALE_HOURS:
                    fault("store_stale", s, "עדכון בתוך %d שעות" % STALE_HOURS, "עודכן לפני %.0f שעות" % age)
            # A backend that serves an empty catalogue, or whose load or refresh is failing, is severe at once.
            tested.add("catalog_broken|catalog")
            ref = stats.get("refresh") or {}
            if not stats.get("products"):
                fault("catalog_broken", "catalog", "קטלוג מלא", "הקטלוג ריק (0 מוצרים)")
            elif ref.get("load_error") or stats.get("healthy") is False:
                fault("catalog_broken", "catalog", "קטלוג שמתעדכן",
                      "טעינת הקטלוג או רענונו נכשלו: " + str(ref.get("load_error") or ref.get("status"))[:120])
            tested.add("catalog_stale|catalog")
            lc = stats.get("last_crawl")
            if lc and (now_ts - lc) / 3600 > STALE_HOURS:
                fault("catalog_stale", "catalog", "סריקה בתוך %d שעות" % STALE_HOURS,
                      "הסריקה האחרונה לפני %.0f שעות" % ((now_ts - lc) / 3600))

        # ---- what real customers searched (everything that is not one of our own searches)
        mon, _ = await get_json(client, base + "/monitor/searches", tries=2)
        mine = {norm(q["q"]) for q in cfg["queries"]}
        water = state.get("rows_watermark", "")
        empty_counts = Counter(state.get("empty_counts", {}))
        legacy_counts = Counter(state.get("legacy_counts", {}))
        customers = {"seen": 0, "new": 0, "failed": [], "slow": [], "empty": []}
        if mon:
            theirs = [r for r in mon.get("rows", []) if norm(r.get("query")) not in mine and str(r.get("query") or "").strip()]
            customers["seen"] = len(theirs)
            new = [r for r in theirs if str(r.get("at") or "") > water]
            customers["new"] = len(new)
            for r in new:
                q = shorten(r.get("query"), 60)
                if r.get("error"):
                    customers["failed"].append({"at": r.get("at"), "q": q, "error": shorten(r["error"], 80)})
                elif not r.get("results"):
                    customers["empty"].append({"at": r.get("at"), "q": q, "seconds": r.get("seconds")})
                    empty_counts[norm(q)] += 1
                elif r.get("source") != "catalog":
                    legacy_counts[norm(q)] += 1
                if not r.get("error") and (r.get("seconds") or 0) > SLOW_CUSTOMER_SECONDS:
                    customers["slow"].append({"at": r.get("at"), "q": q, "seconds": r.get("seconds"), "source": r.get("source")})
            if mon.get("rows"):
                water = max(water, max(str(r.get("at") or "") for r in mon["rows"]))
            tested.add("customer_error|customers")
            if len(customers["failed"]) >= 2:
                fault("customer_error", "customers", "אף חיפוש של לקוח לא נכשל",
                      "%d נכשלו; למשל '%s': %s" % (len(customers["failed"]), customers["failed"][0]["q"], customers["failed"][0]["error"]))

    # ---------------- fault tracking: same key run after run, transient until seen twice in a row
    old = state.get("faults", {})
    faults, recovered = {}, []
    for key, f in found.items():
        prev = old.get(key)
        f["first_seen"] = prev["first_seen"] if prev else now_iso
        f["runs"] = (prev["runs"] if prev else 0) + 1
        f["transient"] = (f["runs"] == 1 and not first_ever and f["kind"] in MAY_BE_TRANSIENT)
        faults[key] = f
    live_q = {q["q"] for q in cfg["queries"] if q.get("expected_today")}
    per_query = {"search_error", "no_results", "wrong_type", "legacy", "wrong_model", "wrong_size", "wrong_brand",
                 "picks", "slow", "few_results", "duplicate", "price_outlier"}
    for key, prev in old.items():
        if key in found:
            continue
        if prev.get("kind") not in KINDS or (prev["kind"] in per_query and prev.get("subject") not in live_q):
            continue                                    # the expectation was removed from queries.json
        if key in tested:
            if prev.get("runs", 1) >= 2 or prev.get("kind") not in MAY_BE_TRANSIENT:
                recovered.append(prev)
        else:
            faults[key] = dict(prev, carried=True)      # not re-tested this run: keep it open
    confirmed = [f for f in faults.values() if not f.get("transient")]
    transient = [f for f in faults.values() if f.get("transient")]

    secs = [r["seconds"] for r in ran_live]
    failed_q = {f["subject"] for f in confirmed if f["kind"] in KINDS and (f["kind"] + "|" + f["subject"]) in found
                and any(r["q"] == f["subject"] for r in ran_live)}
    transient_q = {f["subject"] for f in transient if any(r["q"] == f["subject"] for r in ran_live)} - failed_q
    hard_now = [r for r in ran_live if any(x["kind"] in HARD for x in r["fails"])]
    hard_confirmed = [f for f in confirmed if f["kind"] in HARD and not f.get("carried")]
    severe_why = []
    if "health|server" in found:
        severe_why.append("השרת לא עונה")
    if "catalog_broken|catalog" in found:
        severe_why.append("הקטלוג ריק או שטעינתו נכשלת")
    if ran_live and len(hard_now) >= max(5, 0.25 * len(ran_live)):
        severe_why.append("%d מתוך %d חיפושים נכשלו או חזרו ריקים" % (len(hard_now), len(ran_live)))
    if len(hard_confirmed) >= 10:
        severe_why.append("%d חיפושים נכשלים או ריקים שתי ריצות ברצף" % len(hard_confirmed))
    if any(f["kind"] in ("catalog_stale", "customer_error") for f in confirmed):
        severe_why.append("הקטלוג לא מתעדכן או שלקוחות מקבלים שגיאות")
    drops = [f for f in confirmed if f["kind"] == "store_drop"]
    if len(drops) >= 3:
        severe_why.append("%d חנויות איבדו יותר משליש מהמוצרים" % len(drops))
    status = "תקלה חמורה" if severe_why else ("יש תקלות" if confirmed else "תקין")

    link_counts = Counter(l["outcome"] for l in links)
    summary = {
        "at": now_iso, "run": run_no, "status": status, "severe_why": severe_why, "build": build, "api": base,
        "searches": len(ran_live), "passed": len(ran_live) - len(failed_q) - len(transient_q),
        "failed": len(failed_q), "transient": len(transient_q), "not_run": not_run,
        "median_seconds": round(statistics.median(secs), 2) if secs else None,
        "worst_seconds": max(secs) if secs else None,
        "worst_query": max(ran_live, key=lambda r: r["seconds"])["q"] if ran_live else None,
        "search_wall_seconds": round(search_wall),
        "not_live_checked": len(rows) - len(ran_live),
        "faults": len(confirmed), "transient_faults": len(transient), "recovered": len(recovered),
        "links": dict(link_counts), "products": (stats or {}).get("products"),
        "stores": len((stats or {}).get("by_store") or {}),
        "fault_kinds": dict(Counter(f["kind"] for f in confirmed)),
    }
    order = lambda f: (KINDS.get(f["kind"], (99,))[0], f["first_seen"], f["subject"])
    report = {
        "summary": summary,
        "faults": sorted(confirmed, key=order), "transient": sorted(transient, key=order),
        "recovered": sorted(recovered, key=order),
        "searches": rows, "links": links, "stores": store_rows,
        "customers": dict(customers, top_empty=empty_counts.most_common(20), top_not_in_catalogue=legacy_counts.most_common(20)),
        "not_live": notlive_state,
    }
    (out_dir / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out_dir / "latest.md").write_text(render(report, cfg), encoding="utf-8", newline="\n")
    hist = out_dir / "history.jsonl"
    lines = hist.read_text(encoding="utf-8").splitlines() if hist.exists() else []
    lines.append(json.dumps(summary, ensure_ascii=False))
    hist.write_text("\n".join(lines[-HISTORY_LINES:]) + "\n", encoding="utf-8", newline="\n")
    trim = lambda c: dict(c.most_common(300))
    state_path.write_text(json.dumps({
        "run_no": run_no, "last_run": now_iso,
        "faults": {k: {x: v for x, v in f.items() if x not in ("transient", "carried")} for k, f in faults.items()},
        "store_baseline": baseline, "rows_watermark": water, "empty_counts": trim(empty_counts),
        "legacy_counts": trim(legacy_counts), "recheck_links": next_rechecks[:LINK_RECHECKS], "notlive": notlive_state,
    }, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return report


# ---------------------------------------------------------------- the Hebrew report

def cell(s):
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ")


def render(rep, cfg):
    s = rep["summary"]
    icon = {"תקין": "🟢", "יש תקלות": "🟡", "תקלה חמורה": "🔴"}[s["status"]]
    L = ['<div dir="rtl">', "", "# %s מצב האתר: %s" % (icon, s["status"]), ""]
    if s["severe_why"]:
        L += ["**למה חמור:** " + "; ".join(s["severe_why"]) + ".", ""]
    L += ["נבדק ב-%s (שעון ישראל) · גרסת שרת `%s` · ריצה מס' %d" % (he_time(s["at"]), s["build"], s["run"]), ""]
    L += ["| | |", "|---|---|",
          "| חיפושים שנבדקו | **%d** |" % s["searches"],
          "| עברו | **%d** |" % s["passed"],
          "| נכשלו | **%d** |" % s["failed"],
          "| נכשלו רק בריצה הזו (חד-פעמי) | %d |" % s["transient"],
          "| זמן חציוני | %s שניות |" % s["median_seconds"],
          "| הזמן הגרוע ביותר | %s שניות (%s) |" % (s["worst_seconds"], cell(s["worst_query"])),
          "| קטלוג | %s מוצרים ב-%s חנויות |" % ("{:,}".format(s["products"] or 0), s["stores"])]
    lk = s["links"]
    if lk:
        L.append("| קישורים לחנויות | %d נבדקו: %d עם מחיר תואם, %d נטענו בלי מחיר קריא, %d חסומים לבדיקה, %d תקלות |" % (
            sum(lk.values()), lk.get("ok_price", 0), lk.get("ok_loaded", 0),
            lk.get("blocked", 0) + lk.get("unreachable", 0), lk.get("dead", 0) + lk.get("price", 0)))
    L.append("")

    def table(items, with_since=True):
        by_kind = defaultdict(list)
        for f in items:
            by_kind[f["kind"]].append(f)
        out, n = [], 0
        for kind in sorted(by_kind, key=lambda k: KINDS[k][0]):
            n += 1
            fs = by_kind[kind]
            out += ["### %d. %s (%d)" % (n, KINDS[kind][1], len(fs)), "", KINDS[kind][2] + ".", ""]
            head = ("חנות / קישור" if kind.startswith("link_") else "חנות" if kind in ("junk", "fields", "store_drop", "store_stale")
                    else "מה לא תואם" if kind == "comparison" else "חיפוש")
            out += ["| %s | ציפינו | קיבלנו |%s" % (head, " נכשל מאז |" if with_since else ""),
                    "|---|---|---|%s" % ("---|" if with_since else "")]
            for f in fs:
                subj = f["subject"]
                if kind.startswith("link_"):
                    subj = "%s – [%s](%s)" % (f.get("store"), cell(f.get("title")), f["subject"])
                elif kind in ("health", "monitor", "catalog_stale", "customer_error"):
                    subj = "—"
                elif kind in ("comparison", "junk", "fields", "store_drop", "store_stale"):
                    subj = cell(subj)
                else:
                    subj = "`%s`" % cell(subj)
                since = ""
                if with_since:
                    since = " %s (%d ריצות)%s |" % (he_time(f["first_seen"]), f.get("runs", 1),
                                                    " · לא נבדק שוב בריצה הזו" if f.get("carried") else "")
                out.append("| %s | %s | %s |%s" % (subj, cell(f["expected"]), cell(f["got"]), since))
            out.append("")
        return out

    if rep["faults"]:
        L += ["## תקלות, לפי הנזק לקונה", ""] + table(rep["faults"])
    else:
        L += ["## אין תקלות מאושרות", ""]
    if rep["transient"]:
        L += ["## נכשל רק בריצה הזו (חד-פעמי)", "",
              "ייתכן שזה חלון של העלאת גרסה. אם ייכשל גם בריצה הבאה – יעבור לרשימת התקלות.", ""] + table(rep["transient"], False)
    if rep["recovered"]:
        L += ["## חזר לתקין מאז הריצה הקודמת", "", "| מה | איפה | נכשל מאז |", "|---|---|---|"]
        for f in rep["recovered"]:
            L.append("| %s | `%s` | %s |" % (KINDS[f["kind"]][1], cell(shorten(f["subject"], 60)), he_time(f["first_seen"])))
        L.append("")

    c = rep["customers"]
    L += ["## חיפושים של לקוחות אמיתיים", "",
          "מתוך יומן החיפושים של השרת, בלי החיפושים של הבדיקה עצמה. %d חיפושים ביומן, %d חדשים מאז הריצה הקודמת: "
          "%d נכשלו, %d איטיים (מעל %d שניות), %d חזרו ריקים." % (
              c["seen"], c["new"], len(c["failed"]), len(c["slow"]), SLOW_CUSTOMER_SECONDS, len(c["empty"])), ""]
    if c["top_empty"]:
        L += ["**מה לקוחות חיפשו ולא קיבלו כלום** (מצטבר – מוצרים שרוצים ואין לנו):", ""]
        L += ["- `%s` – %d פעמים" % (cell(q), n) for q, n in c["top_empty"][:15]] + [""]
    if c["top_not_in_catalogue"]:
        L += ["**מה לקוחות חיפשו ולא היה בקטלוג** (קיבלו תשובה איטית מהחיפוש הישן; מצטבר):", ""]
        L += ["- `%s` – %d פעמים" % (cell(q), n) for q, n in c["top_not_in_catalogue"][:15]] + [""]
    for title, key in (("נכשלו", "failed"), ("איטיים", "slow")):
        if c[key]:
            L += ["**%s בריצה הזו:** " % title + " · ".join(
                "`%s`%s" % (cell(x["q"]), " (%s ש')" % x["seconds"] if x.get("seconds") else "") for x in c[key][:12]), ""]

    nl = rep["not_live"]
    if nl:
        L += ["## תחומים שעדיין לא פעילים (לא נספרים כתקלות)", "", "| תחום | נבדקו עד היום | כבר עובדים | עוד לא |", "|---|---|---|---|"]
        names = {"computers": "מחשבים, טלפונים, קונסולות ומצלמות", "fashion": "אופנה, ספורט ונעליים",
                 "appliances": "מוצרי חשמל שאין בקטלוג היום"}
        for v in sorted({x["vertical"] for x in nl.values()}):
            xs = [x for x in nl.values() if x["vertical"] == v]
            L.append("| %s | %d | %d | %d |" % (names.get(v, v), len(xs), sum(1 for x in xs if x["ok"]), sum(1 for x in xs if not x["ok"])))
        okq = [q for q, x in nl.items() if x["ok"]]
        if okq:
            L += ["", "כבר עובדים: " + " · ".join("`%s`" % cell(q) for q in okq[:25])]
        L += ["", "כשתחום עולה לאוויר משנים ב-`monitor/queries.json` את `expected_today` ל-`true`, ומאותו רגע כל כישלון בו הוא תקלה.", ""]

    stale = [x for x in rep["stores"] if x["age_hours"] is not None]
    if rep["stores"]:
        L += ["## החנויות בקטלוג", "", "| חנות | מוצרים | עודכנה לפני |", "|---|---|---|"]
        for x in sorted(rep["stores"], key=lambda x: -x["products"]):
            L.append("| %s | %s | %s |" % (cell(x["store"]), "{:,}".format(x["products"]),
                                           ("%.0f שעות" % x["age_hours"]) if x["age_hours"] is not None else "לא נדגמה"))
        L.append("")

    L += ["## איך קוראים את הדוח", "",
          "- **השורה הראשונה** היא העיקר: 🟢 תקין, 🟡 יש תקלות (לטפל כשנוח), 🔴 תקלה חמורה (GitHub שולח מייל).",
          "- **התקלות מסודרות לפי הנזק לקונה** – מה שלמעלה כואב יותר. בכל שורה: מה חיפשנו, מה ציפינו לקבל, מה קיבלנו, וממתי זה נכשל.",
          "- תקלה שמופיעה **פעם אחת בלבד** נרשמת כ\"חד-פעמי\" ולא נספרת, כדי שהעלאת גרסה לא תקפיץ אזעקה. אם היא חוזרת בריצה הבאה היא הופכת לתקלה.",
          "- **\"חזר לתקין\"** – מה שתוקן מאז הריצה הקודמת.",
          "- הבדיקה רצה כל שעה. הדוח הזה תמיד מתאר את הריצה האחרונה; ההיסטוריה בקובץ `history.jsonl`.",
          "- אם תקלה ברשימה היא בעצם ציפייה לא נכונה של הבדיקה – מתקנים את השורה ב-`monitor/queries.json`.",
          "", "</div>", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Search the live site like a customer and report what is broken.")
    ap.add_argument("base", nargs="?", default=os.environ.get("ACTOLYX_API") or DEFAULT_API, help="backend base URL")
    ap.add_argument("--out", default=str(HERE / "reports"))
    ap.add_argument("--vertical", help="run one vertical only")
    ap.add_argument("--limit", type=int, help="run only the first N searches (for trying things out)")
    a = ap.parse_args()
    rep = asyncio.run(run(a.base.rstrip("/"), Path(a.out), a.vertical, a.limit))
    s = rep["summary"]
    line = "%s | %d searches: %d passed, %d failed, %d transient | median %ss worst %ss | %d faults" % (
        s["status"], s["searches"], s["passed"], s["failed"], s["transient"], s["median_seconds"], s["worst_seconds"], s["faults"])
    sys.stdout.buffer.write((line + "\n").encode("utf-8"))
    return 2 if s["status"] == "תקלה חמורה" else 0


if __name__ == "__main__":
    sys.exit(main())
