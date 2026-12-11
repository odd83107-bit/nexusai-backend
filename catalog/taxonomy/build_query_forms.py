"""Builds the data of the query-forms layer (`query_forms.py`):

    python catalog/taxonomy/build_query_forms.py <catalog.db>

  query_forms.json        letters, syllables, brand spellings (Hebrew -> Latin, incl. letter-spelled "ג'יי בי אל"),
                          model lines per brand with their Hebrew spellings, model-code tails ("xm6" -> "wh-1000xm6"),
                          and the word list used to split joined words.
  synonyms.json           the same product under different names (item 4).
  standard_subtypes.json  the everyday meaning of a bare word and the kinds that must be asked for by name (item 5).
  price_words.json        budget and price words (item 6).

Model lines are taken from the catalogue for every brand of brand_aliases.json (30+ products): a Latin word that stands
in at least 8 titles of the brand and mostly in that brand's titles ("charge", "flip", "tune" for JBL). Their Hebrew
spellings: query_forms_manual.LINE_SPELLINGS, then the transliteration rules of build_brand_aliases, then slips.
"""
from __future__ import annotations

import collections
import datetime
import itertools
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from title_type import norm, load_types  # noqa: E402
from build_brand_aliases import clean, to_hebrew, slips  # noqa: E402
import query_forms_manual as M  # noqa: E402

MIN_LINE_TITLES, LINE_SHARE, MAX_LINES = 8, 0.6, 40
CODE = re.compile(r"^(?=.*\d)(?=.*[a-z])[a-z0-9][a-z0-9\-/.]{2,17}$")
TAIL = re.compile(r"([a-z]{1,3}\d{1,4}[a-z]?)$")


def spelled(latin: str) -> list[str]:
    """'jbl' -> the ways to say its letters in Hebrew, joined: גייביאל, גיביאל …"""
    names = collections.defaultdict(list)
    for he, letters in M.LETTERS.items():
        for l in letters:
            names[l].append(he)
    per = [names.get(c) for c in latin]
    if not all(per) or not 2 <= len(latin) <= 4:
        return []
    return ["".join(c) for c in itertools.islice(itertools.product(*per), 60)]


def main(db_path):
    db = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
    aliases = json.load(open(os.path.join(HERE, "brand_aliases.json"), encoding="utf-8"))
    types = load_types()
    extra = json.load(open(os.path.join(HERE, "types_extra.json"), encoding="utf-8"))
    type_names = {}
    for tid, t in types.items():
        for n in list(t.get("names", [])) + list(t.get("misspellings", [])) + extra.get("name_additions", {}).get(tid, []):
            type_names.setdefault(norm(n), tid)

    # brands: Hebrew (and letter-spelled) -> the Latin name titles use
    brand_he, brand_latin, latin_tok = {}, {}, {}
    for b in aliases["brands"]:
        if not b["latin"]:
            continue
        main_l = b["latin"][0]
        brand_latin[b["id"]] = main_l
        for l in b["latin"]:
            latin_tok.setdefault(l, b["id"])
            latin_tok.setdefault(l.replace(" ", ""), b["id"])
        for h in b["he"] + b["misspellings"] + b.get("joined", []):
            if re.search("[א-ת]", h):
                brand_he.setdefault(h, b["id"])
                brand_he.setdefault(h.replace(" ", ""), b["id"])
        short = main_l.replace(" ", "").replace("-", "")
        if short.isalpha() and len(short) <= 4:
            for s in spelled(short):
                brand_he.setdefault(s, b["id"])
        if " " in main_l or "-" in main_l:                       # "tp link": letters + a word
            head, _, rest = main_l.replace("-", " ").partition(" ")
            if head.isalpha() and len(head) <= 3 and rest.isalpha():
                for s in spelled(head):
                    for r in (M.LINE_SPELLINGS.get(rest, []) + to_hebrew(rest)[:3]):
                        brand_he.setdefault(s + clean(r).replace(" ", ""), b["id"])

    # model lines and model codes, from the titles
    in_brand = collections.defaultdict(collections.Counter)
    everywhere = collections.Counter()
    codes = collections.defaultdict(collections.Counter)
    longest = 2
    for (title,) in db.execute("select title from products"):
        toks = clean(title).split()
        grams = set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])}
        bids = {latin_tok[g] for g in grams if g in latin_tok}
        words = {t for t in toks if t.isalpha() and t.isascii() and len(t) >= 3 and t not in M.GENERIC_LATIN and t not in latin_tok}
        everywhere.update(words)
        for bid in bids:
            in_brand[bid].update(words)
            for t in toks:
                if CODE.match(t):
                    codes[bid][t] += 1
    letter_names = {norm(k) for k in M.LETTERS}
    manual_he = {clean(h) for hs in M.LINE_SPELLINGS.values() for h in hs}
    lines, line_he, global_he = {}, {}, collections.defaultdict(set)
    for bid, c in in_brand.items():
        mine = [w for w, n in c.most_common(400) if n >= MIN_LINE_TITLES and n / everywhere[w] >= LINE_SHARE][:MAX_LINES]
        mine += [w for w in M.LINE_SPELLINGS if " " not in w and c.get(w, 0) >= 3 and w not in mine]
        if not mine:
            continue
        lines[bid] = {}
        for w in mine:
            forms = [clean(x) for x in M.LINE_SPELLINGS.get(w, [])]
            for h in to_hebrew(w)[:6]:
                if h not in forms:
                    forms.append(h)
            for h in list(forms):
                forms += [s for s in slips(h) if s not in forms]
            forms = [f for f in forms if f and f not in type_names and not (f not in manual_he and all(x in letter_names for x in f.split()))]
            lines[bid][w] = {"titles": c[w], "he": forms}
            for f in forms:
                line_he.setdefault(bid, {}).setdefault(f, w)
                global_he[f].add(w)
    global_he = collections.defaultdict(set, {h: ws for h, ws in global_he.items() if len(ws) == 1 and len(h) >= 4})
    for w, hs in M.LINE_SPELLINGS.items():                       # hand-given lines are known even without a brand in the query
        for h in hs:
            global_he[clean(h)] = {w}
    for bid, dd in line_he.items():                              # a hand-given spelling wins inside every brand that has the line
        for w in lines[bid]:
            for h in M.LINE_SPELLINGS.get(w, []):
                dd[clean(h)] = w
    tails = {}
    for bid, c in codes.items():
        d = collections.defaultdict(list)
        for code, n in c.most_common(3000):
            if n < 2:
                break
            flat = re.sub("[^a-z0-9]", "", code)
            keys = {flat}
            m = TAIL.search(flat)
            if m and m.group(1) != flat and re.search(r"[\-/.]|\d[a-z]", code):
                keys.add(m.group(1))
            for k in keys:
                if code not in d[k] and len(d[k]) < 4:
                    d[k].append(code)
        if d:
            tails[bid] = dict(d)

    vocab = set()
    for n in type_names:
        vocab.update(w for w in n.split() if len(w) >= 3)
    vocab.update(l for l in latin_tok if " " not in l and len(l) >= 2)
    vocab.update(w for d in lines.values() for w in d)
    vocab.update(h for h in brand_he if " " not in h and len(h) >= 3)
    vocab.update(w for _t, forms in M.SYNONYMS for f in forms for w in norm(f).split() if len(w) >= 3)
    today = datetime.date.today().isoformat()
    doc = {"version": 1, "generated": today,
           "about": "שכבת צורות השאילתה: דגם שנכתב באותיות עבריות -> הקוד הלטיני, פיצול וחיבור מילים. נקרא על ידי catalog/taxonomy/query_forms.py.",
           "letters": {norm(k): v for k, v in M.LETTERS.items()}, "weak_letters": sorted(norm(w) for w in M.WEAK_LETTERS),
           "syllables": {norm(k): v for k, v in M.SYLLABLES.items()},
           "brand_latin": brand_latin, "brand_he": brand_he, "lines": lines,
           "line_he": line_he, "line_he_any": {h: sorted(ws)[0] for h, ws in global_he.items() if len(ws) == 1},
           "tails": tails, "type_names": type_names, "type_primary": sorted({norm(t.get("name_he", "")) for t in types.values()} - {""}),
           "keep_phrases": sorted({norm(f) for _t, forms in M.SYNONYMS for f in forms if " " in norm(f)}), "vocab": sorted(vocab)}
    json.dump(doc, open(os.path.join(HERE, "query_forms.json"), "w", encoding="utf-8"), ensure_ascii=False)

    errors = []
    syn = []
    for tid, forms in M.SYNONYMS:
        if tid not in types:
            errors.append("synonyms: unknown type %s" % tid)
        syn.append({"type": tid, "name_he": types.get(tid, {}).get("name_he", ""), "forms": list(dict.fromkeys(forms))})
    json.dump({"version": 1, "generated": today, "about": "אותו מוצר בשמות שונים: כל הצורות בקבוצה שוות לחיפוש ומובילות לאותו סוג. רבים = יחיד נעשה בקוד (query_forms.singular).",
               "groups": syn}, open(os.path.join(HERE, "synonyms.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    known_types = set(types)
    vdir = os.path.join(HERE, "verticals")
    for f in os.listdir(vdir) if os.path.isdir(vdir) else []:
        if f.startswith("default_meanings_"):
            known_types |= {t["id"] for t in json.load(open(os.path.join(vdir, f), encoding="utf-8"))["types"]}
    dm = json.load(open(os.path.join(HERE, "default_meanings.json"), encoding="utf-8"))
    by_word = {}
    for e in dm["entries"]:
        for q in [e["q"]] + e["aliases"]:
            by_word[norm(q)] = e
    std = []
    for word, (tid, exclude, note) in M.STANDARD.items():
        if tid not in known_types:
            errors.append("standard: unknown type %s for '%s'" % (tid, word))
        e = by_word.get(norm(word), {})
        std.append({"word": word, "standard_subtype": tid, "by_name_only_types": e.get("forbid_lead", []),
                    "by_name_only_title_words": exclude, "note": note})
    for e in dm["entries"]:                                      # every other dictionary word with one expected type
        if norm(e["q"]) not in {norm(s["word"]) for s in std} and len(e["expect"]) == 1 and e["forbid_lead"]:
            std.append({"word": e["q"], "standard_subtype": e["expect"][0], "by_name_only_types": e["forbid_lead"], "by_name_only_title_words": [], "note": e["reason"]})
    json.dump({"version": 1, "generated": today,
               "about": "פסיקת הבעלים: מילה כללית = המוצר היומיומי של הסוג. standard_subtype הוא הסוג; מוצר שכותרתו מכילה מילה מ-by_name_only_title_words, או ששייך לסוג מ-by_name_only_types, מוצג רק כשהקונה כותב את המילה הזו.",
               "words": std}, open(os.path.join(HERE, "standard_subtypes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"version": 1, "generated": today,
               "about": "מילות תקציב ומחיר לניתוח השאילתה. query_forms.parse_budget מיישם אותן; מספר שאחריו יחידת מידה אינו מחיר.",
               **M.PRICE_WORDS}, open(os.path.join(HERE, "price_words.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bad = [t for t in M.NUMBER_MUST_MATCH["types"] if t not in types]
    errors += ["number_must_match: unknown type %s" % t for t in bad]
    json.dump({"version": 1, "generated": today,
               "about": "מוצרים מתכלים וחלקים: מספר דגם בשאילתה חייב להימצא בדיוק, או שהתשובה אומרת שלא נמצא. query_forms.number_must_match / exact_number_ok.",
               **M.NUMBER_MUST_MATCH}, open(os.path.join(HERE, "exact_number.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"version": 1, "generated": today,
               "about": "מילות מצב: יד שנייה = משומש, מחודש = refurbished, אריזה פתוחה, מוצר תצוגה. query_forms.parse_condition מוציא אותן מהשאילתה, title_condition קורא אותן מכותרת.",
               "conditions": M.CONDITION, "not_in_title": M.CONDITION_NOT_IN_TITLE},
              open(os.path.join(HERE, "condition_words.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("brands with a Hebrew spelling %d (forms %d), brands with model lines %d (lines %d), code tails %d, synonym groups %d, standard words %d"
          % (len(set(brand_he.values())), len(brand_he), len(lines), sum(len(v) for v in lines.values()), sum(len(v) for v in tails.values()), len(syn), len(std)))
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
