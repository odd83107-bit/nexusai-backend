"""Control for fashion queries the way shoppers type them: bare types, brands, brand + model, colour and size, gender and age,
typos, filler words, price words, types nobody stocks.

    python -m catalog.tests.fashion_bare_queries [catalog.db] [--md report.md] [--out results.json] [--only text] [--live URL] [--worst 40]

Each query of `fashion_bare_queries.json` is run through `index.search(q, 12, group_models=True)` (no vertical: the engine routes)
and the first 8 results are read by `fashion_judge.py` (independent of the engine's own reading of the product).

Per result, per stated property (type, brand, colour, gender, size, model, price): right / wrong / unknown. A result is GOOD when
nothing is wrong and the type is right; BAD when something is wrong.
A query PASSES when
  * at least one result comes back, the first result is a main type (not merely tolerated), not an accessory, and not BAD;
  * none of the first 3 is BAD, at least 2 of the first 3 are GOOD or a tolerated neighbouring type (all when fewer come back);
  * at most 1 of the first 8 is BAD and at least 60% of them are GOOD or tolerated.
A query whose stated properties no product in stock meets (`stock` = 0, counted when the file was built) passes with an empty answer,
or when the first three results break no stated property.
A query of a type nobody stocks ("unstocked") passes when nothing comes back and the engine can name the type
(`known_type_not_stocked`) - the page then says "אין לנו כרגע X"; or when nothing comes back and the type is unknown to the taxonomy
(reported apart as 'no words').
Size: the first result must have size_status 'in_stock'; 'not_confirmed' is reported but does not fail (the stores' per-size stock
is partial). Exit code 1 when the pass rate is below THRESHOLD.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys

THRESHOLD = 0.90
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fashion_judge as J  # noqa: E402

_COLOUR_WORDS = {
    "black": r"שחור|שחורה|שחורים|שחורות|black|\bblk\b|noir|שחורי",
    "white": r"לבן|לבנה|לבנים|לבנות|white|\bwht\b|שמנת|\bcream\b|\bivory\b|אוף ווייט|off white",
    "grey": r"אפור|אפורה|אפורים|אפורות|grey|gray|פחם|\bcharcoal\b|כסוף|silver|anthracite",
    "blue": r"כחול|כחולה|כחולים|כחולות|\bblue\b|navy|נייבי|תכלת|denim|ג'ינס כהה|\bindigo\b|royal",
    "red": r"אדום|אדומה|אדומים|אדומות|\bred\b|בורדו|burgundy|bordeaux|maroon",
    "green": r"ירוק|ירוקה|ירוקים|ירוקות|green|olive|זית|חאקי|khaki|\bmint\b|מנטה",
    "yellow": r"צהוב|צהובה|צהובים|צהובות|yellow|חרדל|mustard",
    "pink": r"ורוד|ורודה|ורודים|ורודות|\bpink\b|\brose\b|פוקסיה",
    "beige": r"בז'|בז׳|\bבז\b|beige|\bsand\b|חול\b|nude|ניוד|taupe|\bstone\b",
    "brown": r"חום|חומה|חומים|חומות|brown|\btan\b|camel|קאמל|שוקולד",
    "purple": r"סגול|סגולה|סגולים|סגולות|purple|lilac|לילך|violet",
    "orange": r"כתום|כתומה|כתומים|כתומות|orange|coral|קורל",
}
_BRAND_WORDS = {
    "nike": r"nike|נייקי|נייק\b|jordan|ג'ורדן|ג׳ורדן", "adidas": r"adidas|אדידס|adilette|samba|gazelle|superstar|ultraboost", "puma": r"puma|פומה",
    "skechers": r"skechers|סקצ|סקטש", "crocs": r"crocs|קרוקס", "new balance": r"new balance|ניו באלאנס|ניו בלאנס|\bnb\b", "asics": r"asics|אסיקס",
    "reebok": r"reebok|ריבוק", "vans": r"\bvans|ואנס|וואנס", "converse": r"converse|קונברס|chuck taylor|all star", "hoka": r"hoka|הוקה",
    "saucony": r"saucony|סאקוני|סקוני", "under armour": r"under armou?r|אנדר ארמור", "steve madden": r"steve madden|סטיב מאדן",
    "jordan": r"jordan|ג'ורדן|ג׳ורדן", "lacoste": r"lacoste|lacsote|לקוסט", "tommy hilfiger": r"tommy|טומי", "calvin klein": r"calvin|קלווין",
    "levis": r"levi|לוי|ליוויס", "columbia": r"columbia|קולומביה", "hugo": r"hugo|boss|בוס", "ralph lauren": r"ralph lauren|polo ralph|ראלף", "birkenstock": r"birkenstock|בירקנשטוק",
    "dr martens": r"martens|מרטינס|מרטנס", "timberland": r"timberland|טימברלנד", "fila": r"\bfila\b|פילה", "mizuno": r"mizuno|מיזונו", "brooks": r"brooks|ברוקס",
    "salomon": r"salomon|סלומון", "umbro": r"umbro|אומברו", "kappa": r"kappa|קאפה", "oakley": r"oakley|אוקלי", "kenneth cole": r"kenneth cole|קנת קול",
    "diesel": r"diesel|דיזל", "gant": r"gant|גאנט", "ellesse": r"ellesse|אלסה", "speedo": r"speedo|ספידו",
}
_PRICE_CAP = re.compile(r"(?:עד|מתחת ל-?)\s*(\d+)")


def load_queries(only):
    with open(os.path.join(HERE, "fashion_bare_queries.json"), encoding="utf-8") as fh:
        qs = json.load(fh)["queries"]
    return [q for q in qs if not only or only in q["q"]]


import functools  # noqa: E402


@functools.lru_cache(maxsize=None)
def _cls(title, category, store):
    return J.classify(title, category, store)


@functools.lru_cache(maxsize=None)
def _aud(title, gender):
    return J.audience(title, list(gender))


@functools.lru_cache(maxsize=None)
def _has_l(pattern: str, lowered: str) -> bool:
    return bool(re.search(pattern, lowered))


def _has(pattern: str, text: str) -> bool:
    return _has_l(pattern, text.lower())


def judge_result(q: dict, rank: int, r: dict) -> dict:
    """{'status': good|bad|tolerated|unknown, 'type': id, 'why': str, 'accessory': bool}"""
    title = r.get("title", "") or ""
    tid, acc = _cls(title, r.get("category", "") or "", r.get("store_name", "") or "")
    aud = _aud(title, tuple(r.get("gender") or ()))
    why: list[str] = []
    unknown = False
    tolerated = False
    wanted = q.get("types") or []
    if wanted:
        mains, also = set(), set()
        for w in wanted:
            m, a = J.FAMILY.get(w, ({w}, set()))
            mains |= m
            also |= a
        if acc:
            why.append("אביזר")
        elif tid in mains:
            pass
        elif tid in also:
            tolerated = True
        elif tid is None:
            unknown = True
        else:
            why.append("סוג %s" % tid)
    elif acc:
        why.append("אביזר")
    if q.get("brand"):
        b = q["brand"]
        pat = _BRAND_WORDS.get(b, re.escape(b))
        text = title + " " + (r.get("brand") or "") + " " + (r.get("brand_key") or "")
        if not _has(pat, text) and r.get("brand_key") != b:
            why.append("מותג %s" % (r.get("brand_key") or "-"))
    if q.get("store"):
        if q["store"] not in (r.get("store_name") or "") and not any(q["store"] in (o.get("store_name") or "") for o in r.get("other_offers") or []):
            why.append("חנות")
    if q.get("model"):
        if not any(_has(m, title) for m in q["model"]):
            why.append("דגם")
    if q.get("colour"):
        c = q["colour"]
        cols = r.get("colours") or []
        if c in cols or _has(_COLOUR_WORDS.get(c, c), title):
            pass
        elif cols or any(_has(p, title) for k, p in _COLOUR_WORDS.items()):
            why.append("צבע %s" % ("/".join(cols) or "בכותרת"))
        else:
            unknown = True
    g = q.get("gender")
    if g == "kids":
        if aud and aud != "kids":
            why.append("לא לילדים")
        elif not aud:
            unknown = True
    elif g in ("men", "women"):
        if aud == "kids" or (aud in ("men", "women") and aud != g):
            why.append("מגדר %s" % aud)
        elif not aud:
            unknown = True
    elif not wanted or True:
        if aud == "kids" and q.get("group") != "unstocked":
            why.append("ילדים בשאילתה כללית")
    if q.get("size"):
        st = r.get("size_status")
        if st != "in_stock":
            unknown = True
    if q.get("price_max") and (r.get("price") or 0) > q["price_max"] * 1.0001:
        why.append("מחיר %s" % r.get("price"))
    status = "bad" if why else ("tolerated" if tolerated else ("unknown" if unknown else "good"))
    return {"status": status, "type": tid, "why": ",".join(why), "acc": acc}


def judge_query(q: dict, results: list[dict], not_stocked: str | None) -> dict:
    top = results[:8]
    out = {"q": q["q"], "group": q["group"], "n": len(top)}
    if q.get("unstocked"):
        ok = not top
        out.update(ok=ok, why="" if ok else "יש תוצאות לסוג שאין: %s" % (top[0].get("title", "")[:40]), top3=0, good8=0,
                   types=[], note="named" if not_stocked else "unnamed")
        if ok and not not_stocked:
            out["ok"] = False
            out["why"] = "אין תוצאות, אבל המנוע לא יודע לומר מה חסר"
        return out
    if not top:
        if q.get("stock") == 0:        # nothing in stock matches every stated property: an empty answer is right
            out.update(ok=True, why="", top3=1, good8=1, types=[], note="nostock")
        else:
            out.update(ok=False, why="אין תוצאות (במלאי: %s)" % q.get("stock", "?"), top3=0, good8=0, types=[])
        return out
    js = [judge_result(q, i, r) for i, r in enumerate(top)]
    st = [j["status"] for j in js]
    if q.get("stock") == 0:            # nothing matches in full: showing near answers is fine as long as the first three break nothing
        names = [(j["type"] or "-") + ("*" if j["acc"] else "") for j in js]
        ok = "bad" not in st[:3] and not js[0]["acc"]
        out.update(ok=ok, why="" if ok else "אין התאמה מלאה, והראשונות שגויות: %s" % js[st.index("bad")]["why"], top3=0, good8=0, types=names,
                   titles=[r.get("title", "")[:70] for r in top[:3]], note="nostock")
        return out
    names = [(j["type"] or "-") + ("*" if j["acc"] else "") + {"bad": "!", "tolerated": "~", "unknown": "?", "good": ""}[j["status"]] for j in js]
    good = st.count("good")
    bad = st.count("bad")
    need3 = min(2, len(top[:3]))
    ok = True
    why = ""
    if st[0] in ("bad", "tolerated") or js[0]["acc"]:
        ok, why = False, "הראשונה: %s %s" % (names[0], js[0]["why"])
    elif "bad" in st[:3]:
        i = st[:3].index("bad")
        ok, why = False, "פסולה במקום %d: %s" % (i + 1, js[i]["why"])
    elif st[:3].count("good") + st[:3].count("tolerated") + (st[:3].count("unknown") if q.get("colour") or q.get("gender") or q.get("size") else 0) < need3:
        ok, why = False, "%d מ-%d הראשונות מתאימות" % (st[:3].count("good"), len(top[:3]))
    elif bad > 1:
        ok, why = False, "%d פסולות מתוך %d: %s" % (bad, len(top), ",".join(sorted({j["why"] for j in js if j["why"]}))[:60])
    elif good + st.count("tolerated") < 0.6 * len(top) and not (q.get("colour") or q.get("gender") or q.get("size")):
        ok, why = False, "%d%% מתאימות" % int(100 * (good + st.count("tolerated")) / len(top))
    elif good + st.count("tolerated") + st.count("unknown") < 0.6 * len(top):
        ok, why = False, "%d%% מתאימות" % int(100 * (good + st.count("tolerated") + st.count("unknown")) / len(top))
    if ok and q.get("size") and top[0].get("size_status") != "in_stock":
        out["size_unconfirmed"] = True
    out.update(ok=ok, why=why, top3=st[:3].count("good") / max(1, len(top[:3])), good8=good / len(top), types=names,
               titles=[r.get("title", "")[:70] for r in top[:3]])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db", nargs="?")
    ap.add_argument("--md")
    ap.add_argument("--out")
    ap.add_argument("--only")
    ap.add_argument("--live", help="base URL of the running API instead of the local engine")
    ap.add_argument("--worst", type=int, default=40)
    ap.add_argument("--spec-ranking", action="store_true",
                    help="PROTOTYPE of FASHION_ENGINE_SPEC rule 1: take the 300 best hits and sort them with apparel.rank_key (needs no engine change)")
    a = ap.parse_args()
    db = a.db or os.environ.get("CATALOG_DB")
    if db:
        os.environ["CATALOG_DB"] = os.path.abspath(db)
    sys.path.insert(0, ROOT)
    queries = load_queries(a.only)
    if a.live:
        import urllib.parse
        import urllib.request

        def run(qtext):
            url = a.live.rstrip("/") + "/catalog/search?" + urllib.parse.urlencode({"q": qtext, "limit": 12})
            for _ in range(3):
                try:
                    return json.load(urllib.request.urlopen(url, timeout=30)).get("results", []), None
                except OSError:
                    pass
            return [], None
    else:
        from catalog import index
        index.load()

        from catalog import apparel

        def run(qtext):
            if a.spec_ranking:
                res = index.search(qtext, 300, group_models=True)
                asked = apparel.understand(qtext)
                keyed = []
                for i, r in enumerate(res):
                    f = apparel.describe(r.get("title", ""), "", r.get("category", "") or "", "")
                    f.kids = f.kids or "kids" in (r.get("gender") or [])      # the engine's reading has the store's attributes too
                    keyed.append((apparel.rank_key(asked, f, r.get("price") or 0, r.get("size_status") == "in_stock"), i, r))
                keyed.sort(key=lambda e: e[:2])
                res = [e[2] for e in keyed[:12]]
            else:
                res = index.search(qtext, 12, group_models=True)
            return res, (index.known_type_not_stocked(qtext) if not res else None)
    rows = []
    for q in queries:
        res, ns = run(q["q"])
        rows.append(judge_query(q, res, ns))
    n = len(rows)
    passed = sum(r["ok"] for r in rows)
    rate = passed / n if n else 0.0
    by = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["group"]][0] += r["ok"]
        by[r["group"]][1] += 1
    print("fashion bare queries: %d of %d pass (%.1f%%), threshold %.0f%%" % (passed, n, rate * 100, THRESHOLD * 100))
    for c, (p, t) in sorted(by.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        print("  %-14s %4d / %-4d %5.1f%%" % (c, p, t, 100 * p / t))
    bad = sorted((r for r in rows if not r["ok"]), key=lambda r: (r["top3"] + r["good8"], r["q"]))
    print("worst %d:" % min(a.worst, len(bad)))
    for r in bad[:a.worst]:
        print("  %-26s %-12s %s | %s" % (r["q"], r["group"], r["why"], " ".join(r["types"][:6])))
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write("# fashion bare queries — %d of %d pass (%.1f%%)\n\n| group | pass | total | rate |\n|---|---|---|---|\n" % (passed, n, rate * 100))
            for c, (p, t) in sorted(by.items(), key=lambda kv: kv[1][0] / kv[1][1]):
                fh.write("| %s | %d | %d | %.1f%% |\n" % (c, p, t, 100 * p / t))
            fh.write("\n## worst %d\n\n| query | group | why | first types (* accessory, ! wrong, ~ tolerated, ? unknown) | first titles |\n|---|---|---|---|---|\n" % a.worst)
            for r in bad[:a.worst]:
                fh.write("| %s | %s | %s | %s | %s |\n" % (r["q"], r["group"], r["why"], " ".join(r["types"][:6]), " ; ".join(t[:40] for t in r.get("titles", [])[:2]).replace("|", "/")))
            fh.write("\n## all failures\n\n")
            for r in bad:
                fh.write("- %s (%s): %s — %s\n" % (r["q"], r["group"], r["why"], " ".join(r["types"][:6])))
    return 0 if rate >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
