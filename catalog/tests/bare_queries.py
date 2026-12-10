"""Control for short, general queries ("תנור", "מייבש", "סמסונג"): does the search answer with what a shopper means?

    python catalog/tests/bare_queries.py [catalog.db] [--md report.md] [--out results.json] [--only text]
    python catalog/tests/bare_queries.py --live https://51-17-133-113.sslip.io        (GET /catalog/search, first 8)
    python catalog/tests/bare_queries.py --shopper https://51-17-133-113.sslip.io     (the whole live path, see below)

The catalogue file is the first argument or $CATALOG_DB. Each query of `bare_queries.json` (built from
`catalog/taxonomy/default_meanings.json`) is run through `index.search(q, 12, vertical="electronics", group_models=True)`
and the first 8 results are read the way the taxonomy reads a title (`taxonomy/title_type.py`: type + product / accessory).

A query PASSES when
  * at least 2 of the first 3 results (all of them when fewer come back) are the expected product types;
  * at least 60% of the first 8 are expected or tolerated ("also_ok") types;
  * the first result is not an accessory, not an accessory-like type, and not a type listed in `forbid_lead`.
A brand query passes when at least 75% of the first 8 carry the brand and none of the first 3 is an accessory.

--shopper asks the site the way the page does (POST /amazon/search, then GET /amazon/status/<id>), at most about two
requests a second, and judges only the three top cards the shopper sees: at least 2 of the 3 are the expected type
(or carry the brand), and none of the 3 is an accessory, a spare part or a `forbid_lead` type.

Exit code 1 when the pass rate is below THRESHOLD (90%): the bar a bare query must clear before the engine counts as done.
Queries of types with almost no stock are not scored. Nothing here writes to the repository except --md / --out.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

THRESHOLD = 0.90
PICKS_THRESHOLD = 0.93     # of the queries with results: the first card and every pick are the expected product
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def load_queries(only: str | None):
    with open(os.path.join(HERE, "bare_queries.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    qs = data["queries"]
    if only:
        qs = [q for q in qs if only in q["q"]]
    return qs


def judge(q: dict, results: list[dict], clf, acc_like: set, norm) -> dict:
    top = results[:8]
    cls = [clf.classify(r.get("title", ""), r.get("price") or 0) for r in top]
    names = [(t or "-") + ("*" if role in ("accessory", "part") else "") for t, role in cls]
    out = {"q": q["q"], "kind": q["kind"], "category": q["category"], "n": len(top), "types": names,
           "titles": [r.get("title", "")[:70] for r in top[:3]]}
    if not top:
        out.update(ok=False, why="אין תוצאות", top3=0.0, share8=0.0)
        return out
    if q["kind"] == "brand":
        brand = set(q.get("brand_names", []))
        hits = []
        for r in top:
            toks = norm((r.get("title", "") + " " + (r.get("brand") or ""))).split()
            grams = set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])}
            hits.append(bool(brand & grams))
        share = sum(hits) / len(top)
        bad = [] if q.get("accessory_brand") else [i for i, (t, role) in enumerate(cls[:3]) if role in ("accessory", "part") or t in acc_like]
        mains = set(q.get("main_types", []))
        in_main = sum(1 for (t, role), h in zip(cls[:3], hits[:3]) if h and role == "product" and (t in mains or not mains))
        main_ok = q.get("accessory_brand") or in_main >= min(2, len(top[:3]))
        out.update(top3=in_main / max(1, len(top[:3])), share8=share, ok=share >= 0.75 and not bad and bool(main_ok))
        out["why"] = "" if out["ok"] else ("%d מ-%d עם המותג" % (sum(hits), len(top)) if share < 0.75 else "אביזר בשלוש הראשונות" if bad else "השלוש הראשונות לא ממוצרי המותג העיקריים")
        return out
    expect, also, forbid = set(q["expect"]), set(q.get("also_ok", [])), set(q.get("forbid_lead", []))
    good = [role == "product" and t in expect for t, role in cls]
    tol = [role == "product" and t in also for t, role in cls]
    top3 = sum(good[:3]) / max(1, len(top[:3]))
    share8 = (sum(good) + sum(tol)) / len(top)
    t0, r0 = cls[0]
    lead_bad = r0 in ("accessory", "part") or (t0 in acc_like and t0 not in expect) or (t0 in forbid)
    need3 = min(2, len(top[:3]))
    ok = sum(good[:3]) >= need3 and share8 >= 0.6 and not lead_bad
    why = ""
    if not ok:
        why = ("הראשונה: %s" % names[0]) if lead_bad else ("%d מ-%d הראשונות מהסוג" % (sum(good[:3]), len(top[:3])) if sum(good[:3]) < need3 else "%d%% מ-8 מהסוג" % int(share8 * 100))
    out.update(ok=ok, why=why, top3=top3, share8=share8)
    return out


def judge_picks(q: dict, results: list[dict], clf, acc_like: set, norm) -> list[str]:
    """What the shopper sees first: the cards marked cheapest / popular / premium, and the first card whatever it is.
    Each must be a product (not a part or an accessory) of an expected type; for a brand, a product that is not an
    accessory. And its title's first Hebrew word must open a name of that type: "דלת מייבש כביסה" is a door.
    Returns the faults, empty when all is well."""
    shown = [r for r in results[:1]] + [r for r in results[1:] if r.get("pick")]
    faults = []
    expect = set(q.get("expect", []))
    for r in shown:
        title = r.get("title", "")
        t, role = clf.classify(title, r.get("price") or 0)
        label = r.get("pick") or "first"
        if q["kind"] == "brand":
            if not q.get("accessory_brand") and (role in ("accessory", "part") or t in acc_like):
                faults.append("%s: %s | %s" % (label, (t or "-") + "*", title[:50]))
            continue
        if role != "product" or t not in expect:
            faults.append("%s: %s%s | %s" % (label, t or "-", "*" if role in ("accessory", "part") else "", title[:50]))
            continue
        heads = {norm(n).split()[0] for n in clf.types[t].get("names", []) if norm(n)}
        first_he = next((w for w in norm(title).split() if "א" <= w[0] <= "ת" and w not in ("יבואן", "רשמי", "דגם", "מכשיר", "חדש", "מבצע", "ערכה", "ערכת", "סט", "זוג", "מארז", "מיני")), None)
        opens_hebrew = bool(norm(title).split()) and "א" <= norm(title).split()[0][0] <= "ת"   # a Latin title names no head noun
        if q["kind"] != "line" and opens_hebrew and first_he and first_he != norm(q["q"]).split()[0] and first_he not in heads and not (first_he[0] == "ה" and first_he[1:] in heads):
            brand_like = first_he in getattr(clf, "brand_words", ())
            if not brand_like and not any(h in norm(title).split()[:1] for h in heads):
                faults.append("%s: opens with \"%s\" | %s" % (label, first_he, title[:50]))
    return faults


def judge_cards(q: dict, results: list[dict], clf, acc_like: set, norm) -> dict:
    """The three top cards of the live page."""
    top = results[:3]
    cls = [clf.classify(r.get("title", ""), r.get("price") or 0) for r in top]
    names = [(t or "-") + ("*" if role in ("accessory", "part") else "") for t, role in cls]
    out = {"q": q["q"], "kind": q["kind"], "category": q["category"], "n": len(top), "types": names, "titles": [r.get("title", "")[:70] for r in top]}
    if not top:
        out.update(ok=False, why="אין תוצאות", top3=0.0, share8=0.0)
        return out
    expect, forbid = set(q["expect"]), set(q.get("forbid_lead", []))
    if q["kind"] == "brand":
        brand = set(q.get("brand_names", []))
        good = []
        for r in top:
            toks = norm((r.get("title", "") + " " + (r.get("brand") or ""))).split()
            good.append(bool(brand & (set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])})))
        bad = [] if q.get("accessory_brand") else [n for n, (t, role) in zip(names, cls) if role in ("accessory", "part") or t in acc_like]
    else:
        good = [role == "product" and t in expect for t, role in cls]
        bad = [n for n, (t, role) in zip(names, cls) if role in ("accessory", "part") or t in forbid or (t in acc_like and t not in expect)]
    ok = sum(good) >= min(2, len(top)) and not bad
    why = "" if ok else ("בשלוש הראשונות: %s" % bad[0] if bad else "%d מ-%d מהסוג" % (sum(good), len(top)))
    out.update(ok=ok, why=why, top3=sum(good) / len(top), share8=sum(good) / len(top))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db", nargs="?")
    ap.add_argument("--md")
    ap.add_argument("--out")
    ap.add_argument("--only")
    ap.add_argument("--live", help="base URL of the running API instead of the local engine, e.g. https://51-17-133-113.sslip.io")
    ap.add_argument("--shopper", help="base URL: the whole live path (POST /amazon/search), judged on the three top cards")
    ap.add_argument("--worst", type=int, default=30)
    ap.add_argument("--picks", action="store_true", help="also judge the first card and the three picks (cheapest / popular / "
                    "premium) of each query, as server._catalog_search asks for them: limit 12, vertical electronics, grouped")
    a = ap.parse_args()
    db = a.db or os.environ.get("CATALOG_DB")
    if db:
        os.environ["CATALOG_DB"] = os.path.abspath(db)
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "catalog", "taxonomy"))
    from title_type import Classifier, norm
    clf = Classifier()
    acc_like = {k for k, v in clf.types.items() if v.get("accessory_for")}
    queries = load_queries(a.only)
    if a.shopper:
        import re
        import time
        import urllib.request
        base = a.shopper.rstrip("/")

        def call(url, body=None):
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=40))

        def run(q):
            for _ in range(2):
                try:
                    time.sleep(0.5)                          # with the status call: about two requests a second
                    task = call(base + "/amazon/search", {"query": q, "limit": 8})
                    for _wait in range(20):
                        time.sleep(0.5)
                        s = call(base + "/amazon/status/" + task["task_id"])
                        if s.get("status") in ("completed", "failed", "error"):
                            break
                    res = s.get("results") or []
                    for r in res:                            # the card shows "₪606": the classifier wants a number
                        m = re.search(r"[\d,.]+", str(r.get("price") or ""))
                        r["price"] = float(m.group(0).replace(",", "")) if m else 0
                    return res
                except (OSError, KeyError, ValueError):
                    pass
            return []
    elif a.live:
        import urllib.parse
        import urllib.request

        def run(q):
            url = a.live.rstrip("/") + "/catalog/search?" + urllib.parse.urlencode({"q": q, "vertical": "electronics", "limit": 12})
            for _ in range(3):
                try:
                    return json.load(urllib.request.urlopen(url, timeout=30)).get("results", [])
                except OSError:
                    pass
            return []
    else:
        from catalog import index
        index.load()

        def run(q):
            return index.search(q, 12, vertical="electronics", group_models=True)
    rows = []
    pick_faults = []
    for q in queries:
        results = run(q["q"])
        rows.append((judge_cards if a.shopper else judge)(q, results, clf, acc_like, norm))
        if a.picks and results:
            faults = judge_picks(q, results, clf, acc_like, norm)
            rows[-1]["pick_faults"] = faults
            if faults:
                pick_faults.append((q["q"], faults))
    n = len(rows)
    passed = sum(r["ok"] for r in rows)
    rate = passed / n if n else 0.0
    by = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["category"]][0] += r["ok"]
        by[r["category"]][1] += 1
    print("bare queries: %d of %d pass (%.1f%%), threshold %.0f%%" % (passed, n, rate * 100, THRESHOLD * 100))
    for c, (p, t) in sorted(by.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        print("  %-22s %4d / %-4d %5.1f%%" % (c, p, t, 100 * p / t))
    bad = sorted((r for r in rows if not r["ok"]), key=lambda r: (r["top3"] + r["share8"], r["q"]))
    print("worst %d:" % min(a.worst, len(bad)))
    for r in bad[:a.worst]:
        print("  %-18s %-10s %s | %s" % (r["q"], r["category"][:10], r["why"], " ".join(r["types"][:5])))
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write("# bare queries — %d of %d pass (%.1f%%)\n\n| category | pass | total | rate |\n|---|---|---|---|\n" % (passed, n, rate * 100))
            for c, (p, t) in sorted(by.items(), key=lambda kv: kv[1][0] / kv[1][1]):
                fh.write("| %s | %d | %d | %.1f%% |\n" % (c, p, t, 100 * p / t))
            fh.write("\n## worst %d\n\n| query | category | why | first types (* = accessory) | first titles |\n|---|---|---|---|---|\n" % a.worst)
            for r in bad[:a.worst]:
                fh.write("| %s | %s | %s | %s | %s |\n" % (r["q"], r["category"], r["why"], " ".join(r["types"][:5]), " ; ".join(t[:40] for t in r["titles"][:2]).replace("|", "/")))
            fh.write("\n## all failures\n\n")
            for r in bad:
                fh.write("- %s (%s): %s — %s\n" % (r["q"], r["category"], r["why"], " ".join(r["types"][:5])))
    if a.picks:
        with_results = sum(1 for r in rows if r["n"])
        good = with_results - len(pick_faults)
        print("first card and picks: %d of %d queries clean (%.1f%%), threshold %.0f%%"
              % (good, with_results, 100 * good / max(1, with_results), PICKS_THRESHOLD * 100))
        for name, faults in pick_faults[:a.worst]:
            print("  %-18s %s" % (name, " ; ".join(faults)))
        if good < PICKS_THRESHOLD * with_results:
            return 1
    return 0 if rate >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
