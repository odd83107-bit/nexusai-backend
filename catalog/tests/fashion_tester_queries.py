"""The independent tester's fashion / sports queries (qa/testers/fashion.jsonl), judged by rule the way the tester judged by eye.

    python catalog/tests/fashion_tester_queries.py --build                 read qa/testers/fashion*.jsonl -> fashion_tester_queries.json
    python catalog/tests/fashion_tester_queries.py --replay                judge the tester's own recorded cards (calibration: how
                                                                           closely these rules reproduce the tester's verdicts)
    python catalog/tests/fashion_tester_queries.py <catalog.db> [--md f]   judge the engine as it is on disk
    python catalog/tests/fashion_tester_queries.py --live URL              judge the deployed engine through /qa/search

Only what a shopper sees is read: the title, price and store of the first five cards. One cause per failing query, in the tester's
order of severity:
  nothing found      no card, and the tester did not get an empty answer marked right
  wrong type         the first card is a spare part / add-on, or (when the query names a type) a thing of another type; or an
                     add-on sits in the first three
  brand              the query names a brand and the first card plainly shows another brand
  attribute ignored  the query names a colour and the first card names another; a children's query led by an adult item, or the reverse
  not merged         two of the first five cards have the same title and price (colour variants of one style as separate cards)
Exit code 1 below THRESHOLD (95 %, the tester's bar).
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import sys

THRESHOLD = 0.95
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fashion_judge as J  # noqa: E402
import fashion_bare_queries as B  # noqa: E402

SET = os.path.join(HERE, "fashion_tester_queries.json")
# add-ons the catalogue files next to the real thing; never what a brand / model / type query wants first
_ADDON = re.compile(
    r"lego|לגו|sticker|מדבק|קישוט ל|charm|קיט שרוך|שרוכ|shoe ?laces?\b|תרסיס|spray|ניקוי|cleaner|אבן סוויד|כף נעל|shoe horn|ווקס|wax\b|"
    r"shoe bag|תיק נעליים|תיק לנעל|card wallet|keychain|מחזיק מפתחות|מדרס|insole|ג'יביט|jibbitz|כיסוי ל|מגן ל|חלק חילוף|גלגל שיניים")
_APPAREL_TO_FAMILY = {"shoes": "shoes", "sneakers": "sneakers", "boots": "boots", "sandals": "sandals", "flipflops": "flipflops",
                      "slippers": "slippers", "heels": "heels", "flats": "flats", "loafers": "loafers", "clog": "clog", "jeans": "jeans",
                      "pants": "pants", "shorts": "shorts", "tights": "tights", "dress": "dress", "skirt": "skirt", "tshirt": "tshirt",
                      "shirt": "shirt", "polo": "polo", "top": "top", "hoodie": "hoodie", "sweater": "sweater", "jacket": "jacket",
                      "coat": "coat", "vest": "vest", "jumpsuit": "jumpsuit", "suit": "suit", "tracksuit": "tracksuit",
                      "swimwear": "swimwear", "underwear": "underwear", "bra": "bra", "pajamas": "pajamas", "socks": "socks",
                      "backpack": "backpack", "bag": "bag", "suitcase": "suitcase", "wallet": "wallet", "hat": "hat", "belt": "belt",
                      "scarf": "scarf", "gloves": "gloves", "sunglasses": "sunglasses", "ball": "ball"}
_USE_SHOES = {"running": "running_shoes", "football": "football_shoes", "basketball": "basketball_shoes", "tennis": "tennis_shoes",
              "hiking": "hiking_shoes", "training": "training_shoes"}
# readings corrected by hand: football boots are "מגפי כדורגל"; a sleeping bag is not a bag
_BY_HAND = {"מגפי כדורגל": {"type": "football_shoes"}, "שק שינה": {"type": None}, "אופני כושר": {"type": None}}
_NOUN_ORDER = ["tshirt", "polo", "jeans", "backpack", "sneakers", "boots", "sandals", "flipflops", "slippers", "heels", "flats", "loafers"]


def build() -> int:
    sys.path.insert(0, ROOT)
    from catalog import apparel
    seen, out = set(), []
    for path in sorted(glob.glob(os.path.join(ROOT, "qa", "testers", "fashion*.jsonl"))):
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r["query"] in seen:
                continue
            seen.add(r["query"])
            a = apparel.understand(r["query"])
            nouns = [t for t in a.types if t in _APPAREL_TO_FAMILY]
            specific = [t for t in _NOUN_ORDER if t in nouns] or nouns
            kind = None
            if specific:
                kind = _APPAREL_TO_FAMILY[specific[0]]
                if kind in ("shoes", "sneakers"):
                    kind = next((_USE_SHOES[u] for u in a.types if u in _USE_SHOES), kind)
            d = {"q": r["query"], "vertical": r.get("vertical") or "fashion", "round": r.get("round"), "tester": r["verdict"],
                 "tester_note": r.get("detail") or ""}
            if kind:
                d["type"] = kind
            if a.brands:
                d["brand"] = a.brands[0]
            if a.colours:
                d["colour"] = a.colours[0]
            if a.genders:
                d["gender"] = a.genders[0]
            d.update(_BY_HAND.get(r["query"], {}))
            d = {k: v for k, v in d.items() if v is not None}
            if r["verdict"] == "right" and not r.get("count"):
                d["empty_is_right"] = True
            out.append(d)
    json.dump({"note": "built from qa/testers/fashion*.jsonl by fashion_tester_queries.py --build; type / brand / colour / gender are "
                       "apparel.understand's reading of the query and may be corrected by hand", "queries": out},
              open(SET, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(out), "queries;", collections.Counter(q["tester"] for q in out).most_common())
    return 0


def judge(q: dict, cards: list[dict]) -> str:
    """'' when right, otherwise the cause."""
    top = cards[:5]
    if not top:
        return "" if q.get("empty_is_right") else "nothing found"
    titles = [(c.get("title") or "") for c in top]
    lows = [t.lower() for t in titles]
    asked = q["q"].lower()

    def addon(t: str) -> bool:
        m = _ADDON.search(t)
        return bool(m) and m.group(0) not in asked
    kinds = [J.classify(t, "", c.get("store") or c.get("store_name") or "") for t, c in zip(titles, top)]
    if any(addon(t) for t in lows[:3]):
        return "wrong type"
    if q.get("type"):
        mains, also = J.FAMILY.get(q["type"], ({q["type"]}, set()))
        tid = kinds[0][0]
        if tid is not None and tid not in mains and tid not in also:
            return "wrong type"
    if q.get("brand"):
        pat = B._BRAND_WORDS.get(q["brand"], re.escape(q["brand"]))
        shop = (top[0].get("store") or top[0].get("store_name") or "").lower()
        other = any(re.search(p, lows[0]) for k, p in B._BRAND_WORDS.items() if k != q["brand"])
        known = top[0].get("brand_key")
        if not re.search(pat, lows[0]) and not re.search(pat, shop) and (other or (known and known != q["brand"])):
            return "brand"                      # the card plainly shows another brand
    if q.get("colour"):
        want = B._COLOUR_WORDS.get(q["colour"])
        if want and not re.search(want, lows[0]) and any(re.search(p, lows[0]) for k, p in B._COLOUR_WORDS.items() if k != q["colour"]):
            return "attribute ignored"
    aud = J.audience(titles[0], None)
    if q.get("gender") == "kids" and aud in ("men", "women"):
        return "attribute ignored"
    if q.get("gender") in ("men", "women") and aud == "kids":
        return "attribute ignored"
    pairs = [(t.strip(), round(float(c.get("price") or 0), 2)) for t, c in zip(lows, top)]
    if len(set(pairs)) < len(pairs):
        return "not merged"
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db", nargs="?")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--live")
    ap.add_argument("--md")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.build:
        return build()
    queries = json.load(open(SET, encoding="utf-8"))["queries"]
    if a.replay:
        recorded = {}
        for path in sorted(glob.glob(os.path.join(ROOT, "qa", "testers", "fashion*.jsonl"))):
            for line in open(path, encoding="utf-8"):
                r = json.loads(line)
                recorded.setdefault(r["query"], r["top5"])

        def run(q):
            return recorded.get(q["q"], [])
    elif a.live:
        import urllib.parse
        import urllib.request

        def run(q):
            url = a.live.rstrip("/") + "/qa/search?" + urllib.parse.urlencode({"q": q["q"], "vertical": q["vertical"], "limit": 12})
            for _ in range(3):
                try:
                    return json.load(urllib.request.urlopen(url, timeout=30)).get("results", [])
                except OSError:
                    pass
            return []
    else:
        db = a.db or os.environ.get("CATALOG_DB")
        if db:
            os.environ["CATALOG_DB"] = os.path.abspath(db)
        sys.path.insert(0, ROOT)
        from catalog import index
        index.load()

        def run(q):
            return index.search(q["q"], 12, vertical=q["vertical"], group_models=True)
    rows = []
    for q in queries:
        cards = run(q)
        why = judge(q, cards)
        rows.append({"q": q["q"], "vertical": q["vertical"], "ok": not why, "why": why, "tester": q["tester"],
                     "first": [(c.get("title") or "")[:70] for c in cards[:3]]})
    n, good = len(rows), sum(r["ok"] for r in rows)
    print("tester's fashion queries: %d of %d pass (%.1f%%), bar %.0f%%" % (good, n, 100 * good / n, THRESHOLD * 100))
    for cause, k in collections.Counter(r["why"] for r in rows if not r["ok"]).most_common():
        print("  %4d  %s" % (k, cause))
    agree = sum((r["tester"] == "right") == r["ok"] for r in rows)
    print("same verdict as the tester recorded (right / not right): %d of %d" % (agree, n))
    for r in rows:
        if not r["ok"]:
            print("  %-34s %-18s %s" % (r["q"], r["why"], (r["first"] or ["-"])[0][:60]))
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write("# tester's fashion queries — %d of %d pass (%.1f%%)\n\n| query | cause | first card | tester said |\n|---|---|---|---|\n" % (good, n, 100 * good / n))
            for r in rows:
                if not r["ok"]:
                    fh.write("| %s | %s | %s | %s |\n" % (r["q"], r["why"], (r["first"] or ["-"])[0].replace("|", "/"), r["tester"]))
    return 0 if good / n >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
