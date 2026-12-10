"""Builds `default_meanings.json` (what a bare query means) and `catalog/tests/bare_queries.json` (the control's data).

    python catalog/taxonomy/build_default_meanings.py <catalog.db>

Inputs: types.json, types_extra.json, brands.json, default_meanings_manual.py (hand-written decisions) and the
catalogue file (only to measure: products, stores and median price per reading). Not run at search time.
"""
from __future__ import annotations

import collections
import datetime
import json
import os
import re
import sqlite3
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from title_type import Classifier, load_types, norm  # noqa: E402
import default_meanings_manual as M  # noqa: E402

TESTS = os.path.join(os.path.dirname(HERE), "tests")
CAP_PER_TYPE = 3
MIN_BRAND_PRODUCTS = 120
MIN_LINE_PRODUCTS = 150
MIN_TITLE_FREQ = 25                         # a name nobody writes in a title is not a query a shopper types
LATIN_OK = {"laptop", "tv", "fridge", "freezer", "oven", "airfryer", "air fryer", "projector", "drone", "printer", "router", "tablet", "monitor", "keyboard", "mouse", "playstation", "smartwatch", "powerbank", "soundbar", "gopro"}
SKIP_NAMES = {"מולטי", "מיקרו"}                          # a name that is also an ordinary word of other products
SKIP_LINES = {"redmi", "the_frame"}                # a line that spans several product types
THIN = 8                                   # fewer products than this: reported, not scored


def line_rules(db_path):
    """Which brand lines sit on several product types ("rog strix": laptops, motherboards, monitors). Measured on titles
    that also carry a type name: a line whose own type is under 70% of them never decides a type."""
    clf = Classifier()
    db = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
    seen = collections.defaultdict(collections.Counter)
    longest = max((n.count(" ") + 1 for n in clf.all_lines), default=1)
    for title, price in db.execute("select title, price from products where vertical='electronics'"):
        t = norm(title)
        if not clf._rx.search(t):
            continue
        tid, role = clf.classify(title, price or 0)
        if role != "product" or clf.types[tid].get("accessory_for"):
            continue                                   # a case "for AirPods" says nothing about what AirPods are
        toks = t.split()
        for size in range(1, longest + 1):
            for i in range(len(toks) - size + 1):
                k = " ".join(toks[i:i + size])
                if k in clf.all_lines:
                    seen[k][tid] += 1
    spanning, detail = sorted({norm(x) for x in M.SPANNING_LINES}), {}
    for k in spanning:
        c = seen.get(k)
        if c and k in clf.all_lines:
            n = sum(c.values())
            detail[k] = {"line_type": clf.all_lines[k], "titles": n, "share_of_line_type": round(c[clf.all_lines[k]] / n, 2), "found_on": dict(c.most_common(4))}
    json.dump({"about": "brand lines that span several product types (list decided by hand in default_meanings_manual.py SPANNING_LINES): the classifier never lets them decide a type. `detail` is what the catalogue shows for each, among titles that also carry a type name.",
               "spanning": spanning, "detail": detail}, open(os.path.join(HERE, "line_rules.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return spanning


def measure(db_path):
    print("spanning lines:", line_rules(db_path))
    clf = Classifier()
    db = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
    rows = []
    for store, title, price, brand in db.execute("select store, title, price, brand from products where vertical='electronics'"):
        tid, role = clf.classify(title, price or 0)
        rows.append((store, title, price or 0, brand or "", tid, role))
    return clf, rows


def evidence(rows):
    by = collections.defaultdict(lambda: {"p": [], "stores": set(), "acc": 0})
    for store, _t, price, _b, tid, role in rows:
        if tid is None:
            continue
        if role == "product":
            by[tid]["p"].append(price)
            by[tid]["stores"].add(store)
        else:
            by[tid]["acc"] += 1                # accessories and spare parts together
    return {tid: {"products": len(d["p"]), "stores": len(d["stores"]),
                  "median_price": int(statistics.median([x for x in d["p"] if x] or [0])), "accessories": d["acc"]}
            for tid, d in by.items()}


def main(db_path):
    types = load_types()
    types = {k: v for k, v in types.items() if v["vertical"] == "electronics"}
    clf, rows = measure(db_path)
    ev = evidence(rows)
    with open(os.path.join(HERE, "brands.json"), encoding="utf-8") as fh:
        brands = json.load(fh)["brands"]

    # fill the extra type's counts
    path = os.path.join(HERE, "types_extra.json")
    extra = json.load(open(path, encoding="utf-8"))
    for v in extra["verticals"]:
        for g in v["groups"]:
            for t in g["types"]:
                e = ev.get(t["id"], {})
                t["catalog"] = {"products": e.get("products", 0), "stores": e.get("stores", 0), "accessories": e.get("accessories", 0), "accessory_stores": 0}
    json.dump(extra, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    unknown = collections.Counter()

    def known(ids):
        out = []
        for t in ids:
            if t in types:
                out.append(t)
            else:
                unknown[t] += 1
        return out

    all_brand_names = {norm(x) for br in brands for x in br.get("latin", []) + br.get("he", [])}
    grams = collections.Counter()                   # how often a name is a word / word pair in a catalogue title
    for _s, title, *_ in rows:
        toks = norm(title).split()
        grams.update(set(toks))
        grams.update({a + " " + b for a, b in zip(toks, toks[1:])})
    taken = set()                                   # every query string already given to a manual entry
    entries, queries = [], []
    for q, aliases, expect, also, forbid, clarify, reason in M.AMBIGUOUS:
        expect, also, forbid = known(expect), known(also), known(forbid)
        for s in [q] + list(aliases):
            taken.add(norm(s))
        eid = "w_" + re.sub(r"\W+", "_", q)
        entry = {"id": eid, "q": q, "aliases": aliases, "kind": "ambiguous" if len(expect) != 1 or forbid or also else "general",
                 "expect": expect, "also_ok": also, "forbid_lead": forbid, "clarify": [], "reason": reason,
                 "evidence": {t: ev[t] for t in expect + also + forbid if t in ev}}
        if not expect:
            entry["kind"] = "no_default"
            entry["note"] = "no single meaning: group the results by type, biggest first; not scored"
        for phrase, ctypes, words in clarify:
            ctypes = known(ctypes)
            entry["clarify"].append({"phrase": phrase, "words": words, "expect": ctypes})
            taken.add(norm(phrase))
        entries.append(entry)
        if expect:
            for s in [q] + list(aliases):
                queries.append({"q": s, "entry": eid, "kind": entry["kind"], "category": "ambiguous words" if entry["kind"] == "ambiguous" else "general words",
                                "expect": expect, "also_ok": also, "forbid_lead": forbid})
        for c in entry["clarify"]:
            if c["expect"]:
                queries.append({"q": c["phrase"], "entry": eid, "kind": "clarified", "category": "clarified phrases", "expect": c["expect"], "also_ok": [],
                                "forbid_lead": [t for t in expect if t not in c["expect"]]})

    # every other product type by its own names
    simple = {}
    for tid, t in types.items():
        e = ev.get(tid, {})
        names, latin = [], 0
        cands = sorted({norm(n): n for n in [t["name_he"]] + list(t.get("names", []))}.items(), key=lambda kv: -grams[kv[0]])
        for k, n in cands:
            if not k or k in taken or k in SKIP_NAMES or k in all_brand_names or len(k.split()) > 2 or grams[k] < MIN_TITLE_FREQ:
                continue
            if len(clf.names.get(k, [tid])) > 1 or clf.names.get(k, [tid])[0] != tid:
                continue                           # the name belongs to another type, or to several
            if re.fullmatch(r"[a-z0-9 .+&]+", k):
                if latin or k not in LATIN_OK:
                    continue
                latin += 1
            names.append(n)
            if len(names) >= CAP_PER_TYPE + 1:
                break
        for n in names:
            simple[norm(n)] = tid
            taken.add(norm(n))
            if e.get("products", 0) < THIN:
                continue
            queries.append({"q": n, "entry": "type_" + tid, "kind": "type", "category": t["group"], "expect": [tid],
                            "also_ok": [x for x in t.get("nearest", []) if x in types and x != tid], "forbid_lead": []})

    # brands alone
    names_of = {}
    for b in brands:
        if "electronics" in b.get("verticals", []) and b["catalog"].get("electronics_products", 0) >= MIN_BRAND_PRODUCTS:
            ns = [norm(x) for x in b.get("latin", []) + b.get("he", [])]
            names_of[b["id"]] = [n for n in ns if n]
    token_brand = collections.defaultdict(set)
    for bid, ns in names_of.items():
        for n in ns:
            token_brand[n].add(bid)
    per_brand = collections.defaultdict(collections.Counter)
    price_of = collections.defaultdict(list)
    for _s, title, price, br, tid, role in rows:
        toks = norm(title + " " + br).split()
        seen = set()
        for i, w in enumerate(toks):
            for cand in (w, w + " " + toks[i + 1] if i + 1 < len(toks) else w):
                for bid in token_brand.get(cand, ()):
                    seen.add(bid)
        for bid in seen:
            if tid and role == "product":
                per_brand[bid][tid] += 1
    brand_entries = []
    for b in brands:
        bid = b["id"]
        if bid not in names_of:
            continue
        main = [{"type": t, "products": n} for t, n in per_brand[bid].most_common(4)]
        acc_brand = bool(main) and all(types[m["type"]].get("accessory_for") for m in main[:2])
        brand_entries.append({"brand": bid, "accessory_brand": acc_brand, "names": names_of[bid], "electronics_products": b["catalog"]["electronics_products"], "stores": b["catalog"]["stores"],
                              "main_types": main})
        qs = []
        for n in [norm((b.get("latin") or [""])[0]), norm((b.get("he") or [""])[0])]:
            if n and n not in qs and n not in taken:
                qs.append(n)
        for n in qs:
            taken.add(n)
            queries.append({"q": n, "entry": "brand_" + bid, "kind": "brand", "category": "brands", "brand_names": names_of[bid], "expect": [], "also_ok": [],
                            "forbid_lead": [], "accessory_brand": acc_brand,
                            "main_types": [t for t, _n in per_brand[bid].most_common() if not types[t].get("accessory_for")][:5]})

    # brand lines that name a product ("אייפון", "airpods")
    line_entries = []
    for b in brands:
        for l in b.get("lines", []):
            if l.get("type") in types and not l.get("needs_brand") and l.get("products", 0) >= MIN_LINE_PRODUCTS and l["id"] not in SKIP_LINES:
                he = [n for n in l["names"] if re.search("[א-ת]", n) and len(n.split()) <= 2][:1]
                la = [n for n in l["names"] if not re.search("[א-ת]", n) and len(n.split()) <= 2][:1]
                line_entries.append({"line": l["id"], "brand": b["id"], "names": l["names"], "type": l["type"], "products": l["products"],
                                     "expect": [l["type"]], "reason": "a brand line names a product type: it is that product, never its case or charger"})
                for n in he + la:
                    if norm(n) in taken or grams[norm(n)] < MIN_TITLE_FREQ:
                        continue
                    taken.add(norm(n))
                    queries.append({"q": n, "entry": "line_" + l["id"], "kind": "line", "category": "brand lines", "expect": [l["type"]], "also_ok": [], "forbid_lead": [],
                                    "brand_names": [norm(x) for x in b.get("latin", []) + b.get("he", [])]})

    for name, tids in M.LINE_MEANINGS.items():
        k = norm(name)
        if k in taken or any(t not in types for t in tids):
            continue
        taken.add(k)
        line_entries.append({"line": k, "names": [name], "type": tids[0], "expect": tids, "reason": "a famous product name: it is that product, never its case or charger"})
        queries.append({"q": name, "entry": "line_" + k, "kind": "line", "category": "brand lines", "expect": tids, "also_ok": [], "forbid_lead": []})

    thin = sorted(t for t in types if ev.get(t, {}).get("products", 0) < THIN)
    out = {
        "version": 1,
        "generated": datetime.date.today().isoformat(),
        "about": "מה קונה מתכוון אליו כשהוא כותב מילה כללית אחת. הכללים לשימוש המנוע ב-ENGINE_SPEC.md; הסכמה ב-README.md סעיף 'משמעות ברירת מחדל'.",
        "schema": {
            "entries[].q": "the whole query text after query-words are stripped (normalised as taxo.norm); `aliases` are other spellings with the same meaning",
            "entries[].kind": "ambiguous | general | no_default",
            "entries[].expect": "type ids, ordered: the first is preferred; several are equally likely and keep the engine's usual order among themselves",
            "entries[].also_ok": "type ids that may follow the expected ones, never lead",
            "entries[].forbid_lead": "type ids that must come last (or in a separate 'maybe you meant' group) — niche, commercial or a different thing sharing the word",
            "entries[].clarify": "[{phrase, words, expect}]: a query that contains one of `words` besides q switches to `expect`; `phrase` is a typical full query",
            "entries[].evidence": "measured on the catalogue: products, stores, median_price, accessories per type",
            "brand_entries": "a brand alone: show the brand's own main products grouped by type, biggest group first, accessories last",
            "line_entries": "a brand line alone ('אייפון'): the product type of the line, accessories last",
            "simple_names": "other product names (1-2 words) and the one type each means; no decision, listed so the control covers them",
            "thin_types": "types with fewer than %d products: answer 'אין לנו כרגע' / nearest, not scored" % THIN,
        },
        "entries": entries,
        "brand_entries": brand_entries,
        "line_entries": line_entries,
        "synonyms": {"מחולל": "power_station", "גנרטור": "power_station", "מדחס": "air_compressor", "קומפרסור": "air_compressor", "מיבש": "מייבש", "כרטיס מתנה": "gift_card", "גיפט קארד": "gift_card",
                     "כירים": "כיריים", "תחנת כח": "power_station", "תחנת כוח": "power_station"},
        "name_additions": extra.get("name_additions", {}),
        "simple_names": simple,
        "thin_types": thin,
        "unknown_type_ids_dropped": dict(unknown),
    }
    json.dump(out, open(os.path.join(HERE, "default_meanings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # the control: type group, accessory-like types and the words of each type, from types.json
    control = {"version": 1, "generated": out["generated"], "queries": queries, "thin_types": thin}
    json.dump(control, open(os.path.join(TESTS, "bare_queries.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    cats = collections.Counter(q["category"] for q in queries)
    print(len(entries), "entries;", len(queries), "queries;", dict(cats), "unknown ids:", dict(unknown), "thin:", thin)


if __name__ == "__main__":
    main(sys.argv[1])
