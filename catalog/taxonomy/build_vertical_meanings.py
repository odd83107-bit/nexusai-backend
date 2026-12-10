"""Builds `verticals/default_meanings_<vertical>.json` and `verticals/vertical_words.json` from
`vertical_meanings_manual.py`.

    python catalog/taxonomy/build_vertical_meanings.py

Checks every type id, refuses a word listed twice inside a vertical, and attaches the only measurement available before
these verticals are crawled into the published catalogue: in how many discovered stores (catalog/stores/discovered-*.json)
the word appears in a category name or a sample title. Re-measure on the real catalogue when it exists.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from title_type import norm  # noqa: E402
import vertical_meanings_manual as M  # noqa: E402

STORES = os.path.join(os.path.dirname(HERE), "stores")
OUT = os.path.join(HERE, "verticals")
EXISTING = ("electronics", "fashion", "sports")


def store_texts(name):
    """One normalised text per discovered store: its category names and sample titles."""
    if not name:
        return []
    try:
        with open(os.path.join(STORES, name), encoding="utf-8") as fh:
            stores = json.load(fh)
    except (OSError, ValueError):
        return []
    texts = []
    for s in stores:
        parts = []
        for key in ("categories", "sample_titles", "what_it_sells"):
            v = s.get(key)
            if isinstance(v, str):
                parts.append(v)
            elif isinstance(v, list):
                parts += [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v]
            elif isinstance(v, dict):
                parts.append(json.dumps(v, ensure_ascii=False))
        texts.append(" " + norm(" ".join(parts)) + " ")
    return texts


def seen(word, texts):
    w = " " + norm(word)
    return sum(1 for t in texts if w + " " in t or w in t and any(t[i + len(w):i + len(w) + 1] in " יו" for i in [t.find(w)]))


def main():
    os.makedirs(OUT, exist_ok=True)
    today = datetime.date.today().isoformat()
    errors, words_of, texts_of, files = [], {}, {}, []
    for vid, (name_he, types, entries, discovered) in M.VERTICALS.items():
        ids = [t["id"] for t in types]
        errors += ["%s: type id twice: %s" % (vid, i) for i in set(ids) if ids.count(i) > 1]
        known = set(ids)
        texts = texts_of[vid] = store_texts(discovered)
        used, out = {}, []
        for q, aliases, expect, also, forbid, clarify, reason in entries:
            for t in expect + also + forbid + [x for _p, ts, _w in clarify for x in ts]:
                if t not in known:
                    errors.append("%s / %s: unknown type %s" % (vid, q, t))
            for s in [q] + aliases:
                if norm(s) in used and used[norm(s)] != q:
                    errors.append("%s: '%s' listed under both '%s' and '%s'" % (vid, s, used[norm(s)], q))
                used[norm(s)] = q
            e = {"id": "w_" + norm(q).replace(" ", "_"), "q": q, "aliases": aliases,
                 "kind": "no_default" if not expect else "ambiguous" if len(expect) > 1 or also or forbid or clarify else "general",
                 "expect": expect, "also_ok": also, "forbid_lead": forbid,
                 "clarify": [{"phrase": p, "words": w, "expect": ts} for p, ts, w in clarify], "reason": reason}
            if texts:
                e["evidence"] = {"discovered_stores_with_word": seen(q, texts), "discovered_stores": len(texts)}
            out.append(e)
        words_of[vid] = used
        type_names = {}
        for t in types:
            for n in t["names"]:
                type_names.setdefault(norm(n), t["id"])
        doc = {"version": 1, "generated": today, "vertical": vid, "name_he": name_he,
               "about": "משמעות ברירת מחדל של מילה כללית בתוך הקטגוריה. אותו מבנה כמו default_meanings.json (entries); הסוגים מוגדרים כאן כי ל-types.json אין עדיין סוגים לקטגוריה הזו.",
               "basis": ("shopping knowledge + categories and sample titles of %d discovered stores; no crawled catalogue yet" % len(texts)) if texts
                        else "shopping knowledge only: no discovery file and no crawled catalogue for this vertical yet",
               "types": types, "entries": out, "simple_names": {k: v for k, v in type_names.items() if k not in used}}
        path = os.path.join(OUT, "default_meanings_%s.json" % vid)
        json.dump(doc, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        files.append((vid, len(types), len(out), sum(1 + len(e["aliases"]) for e in out), len(doc["simple_names"])))
    cross, taken = [], {}
    for word, aliases, verticals, clarify, reason in M.CROSS:
        for v in verticals + [v for _w, v in clarify]:
            if v not in M.VERTICALS and v not in EXISTING:
                errors.append("cross word '%s': unknown vertical %s" % (word, v))
        for _w, v in clarify:
            if v not in verticals:
                errors.append("cross word '%s': clarify points to %s, not in its verticals" % (word, v))
        for s in [word] + aliases:
            if norm(s) in taken:
                errors.append("cross word '%s' listed twice" % s)
            taken[norm(s)] = word
        for v in verticals:                                   # the word must have a meaning inside every new vertical it names
            if v in M.VERTICALS and norm(word) not in words_of[v] and not any(norm(word) == norm(n) for t in M.VERTICALS[v][1] for n in t["names"]):
                errors.append("cross word '%s': no entry or type name in the %s dictionary" % (word, v))
        cross.append({"word": word, "aliases": aliases, "verticals": verticals, "default": verticals[0],
                      "clarify": [{"words": w, "vertical": v} for w, v in clarify], "reason": reason,
                      "evidence": {v: seen(word, texts_of[v]) for v in verticals if texts_of.get(v)}})
    # words that sit in two new-vertical dictionaries and are not declared
    for a in M.VERTICALS:
        for b in M.VERTICALS:
            if a < b:
                for w in sorted(set(words_of[a]) & set(words_of[b])):
                    if w not in taken:
                        errors.append("'%s' is in the %s and %s dictionaries but not in CROSS" % (w, a, b))
    json.dump({"version": 1, "generated": today,
               "about": "מילים ששייכות ליותר מקטגוריה אחת וברירת המחדל שלהן. verticals לפי סדר סבירות; default הוא הראשון. clarify: מילה נוספת בשאילתה שמעבירה לקטגוריה אחרת.",
               "rule": "route to `default` if that vertical is live; otherwise to the first live vertical of `verticals`; a clarify word wins over both. Inside the vertical its own dictionary decides the product type.",
               "words": cross}, open(os.path.join(OUT, "vertical_words.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for f in files:
        print("%-10s types %3d, entries %3d (words %3d), other type names %3d" % f)
    print("cross-vertical words %d (with aliases %d)" % (len(cross), len(taken)))
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
