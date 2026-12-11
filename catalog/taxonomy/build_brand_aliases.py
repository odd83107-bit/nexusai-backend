"""Builds `brand_aliases.json`: every brand of the catalogue with 30+ products, with the ways shoppers type it —
Latin, Hebrew, and common slips.

    python catalog/taxonomy/build_brand_aliases.py <catalog.db>

Where a spelling comes from (kept per form in `sources`):
  field      the stores' own brand field. Many stores write both spellings ("וישי - VICHY", "Al Haramain - אל הרמין");
             values that share a spelling are one brand.
  brands     brands.json (the hand-checked electronics / sports list), when the brand is in the catalogue.
  title      a Hebrew word (or pair) that stands in the titles of that brand's products, is rare elsewhere, and sounds
             like the Latin name.
  rule       transliteration of the Latin name by rule (several candidates: "chanel" -> שאנל, שנל, צ'אנל),
             dropped when it is an ordinary catalogue word, a product-type name or another brand.
  slip       mechanical slips of a Hebrew form: no geresh (גוצי), צ' typed as טש (גוטשי), a dropped / added א,
             ד"ר / דר / דוקטור, words joined.
  exception  brand_aliases_manual.py: the few pronunciations no rule gives.
  not_stocked  a known brand with fewer than 30 titles in the catalogue: the engine must say "אין לנו כרגע <brand>" and
             never repair the word to something that sounds alike ("סטיב מדן", "אקמול").
  store      a shop that is its own brand (furniture has almost no brand field): the store name.

The engine should compare the query with every form after taxo.norm, and also with the spaces removed
(`joined`): "פליי מוביל" = "פליימוביל", "אקס בוקס" = "אקסבוקס".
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
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from title_type import norm, load_types  # noqa: E402
import brand_aliases_manual as M  # noqa: E402

MIN_PRODUCTS = 30
MIN_SMALL = 5                                  # smaller brands: listed (more_brands) so a Hebrew spelling can still find them by sound
HEB = re.compile("[א-ת]")
LAT = re.compile("[a-z]")
SPLIT = re.compile(r"\s+[-–—|/]\s+|\s*[|]\s*|\s+-|-\s+")
FINALS = {"כ": "ך", "מ": "ם", "נ": "ן", "צ": "ץ"}
UNFINAL = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}


def clean(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return norm(s.replace("״", '"').replace("׳", "'"))


def parts_of(value: str) -> tuple[list[str], list[str]]:
    """A brand-field value -> its Latin spellings and its Hebrew spellings."""
    lat, heb = [], []
    for piece in SPLIT.split(value):
        p = clean(piece)
        if not p:
            continue
        if HEB.search(p) and LAT.search(p):                       # "TINC טינק": split by script
            l = " ".join(w for w in p.split() if not HEB.search(w))
            h = " ".join(w for w in p.split() if HEB.search(w))
            if len(l) > 1:
                lat.append(l)
            if len(h) > 1:
                heb.append(h)
        elif HEB.search(p):
            heb.append(p)
        elif LAT.search(p):
            lat.append(p)
    return lat, heb


# ── Latin -> Hebrew by rule ──────────────────────────────────────────────────────────────────────────────────
GRAPHEMES = [("sch", ["ש"]), ("tch", ["צ'"]), ("cci", ["צ'י"]), ("dj", ["ג'", "דג'"]), ("ch", ["ש", "צ'", "כ"]), ("sh", ["ש"]), ("th", ["ת"]),
             ("ph", ["פ"]), ("ck", ["ק"]), ("qu", ["קו"]), ("ee", ["י"]), ("ea", ["י"]), ("oo", ["ו"]), ("ou", ["ו", "או"]), ("ai", ["יי"]),
             ("ay", ["יי"]), ("ey", ["י", "יי"]), ("ie", ["י"]), ("au", ["או"]), ("kn", ["נ"]), ("x", ["קס"]), ("j", ["ג'"]), ("k", ["ק"]),
             ("q", ["ק"]), ("z", ["ז"]), ("t", ["ט"]), ("d", ["ד"]), ("b", ["ב"]), ("v", ["ו", "ב"]), ("w", ["וו", "ו"]), ("f", ["פ"]),
             ("p", ["פ"]), ("l", ["ל"]), ("m", ["מ"]), ("n", ["נ"]), ("r", ["ר"]), ("y", ["י"])]
VOWELS = "aeiouy"


def word_to_hebrew(w: str, cap: int = 12) -> list[str]:
    if not re.fullmatch("[a-z]+", w) or len(w) < 2:
        return []
    w = re.sub(r"([bdfgklmnprstz])\1", r"\1", w)                  # "madden" -> "maden"
    options: list[list[str]] = []
    i, n = 0, len(w)
    while i < n:
        rest = w[i:]
        magic = i + 2 == n - 1 and w[-1] == "e" and w[i + 1] not in VOWELS      # vowel + consonant + final e: "nike", "face", "bose"
        hit = next(((g, o) for g, o in GRAPHEMES if rest.startswith(g)), None)
        if rest.startswith("ay") and i + 2 == n:
            options.append(["יי", "ה"]); i += 2
        elif hit and not (hit[0] == "y" and i > 0 and i == n - 1):
            g, o = hit
            if g == "x" and i == 0:
                o = ["אקס"]
            options.append(list(o)); i += len(g)
        elif w[i] == "c":
            options.append(["ס"] if rest[1:2] in ("e", "i", "y") else ["ק"]); i += 1
        elif w[i] == "g":
            options.append(["ג'", "ג"] if rest[1:2] in ("e", "i") else ["ג"]); i += 1
        elif w[i] == "s":
            between = 0 < i < n - 1 and w[i - 1] in VOWELS and w[i + 1] in VOWELS
            options.append(["ס", "ז"] if between else ["ס"]); i += 1
        elif w[i] == "h":
            options.append(["ה"] if i < n - 1 else [""]); i += 1
        elif w[i] == "a":
            options.append(["יי"] if magic else ["א"] if i == 0 else ["ה", "א"] if i == n - 1 else ["", "א"]); i += 1
        elif w[i] == "e":
            options.append(["י"] if magic else ["א"] if i == 0 else (["", "ה"] if n <= 4 else [""]) if i == n - 1 else [""]); i += 1
        elif w[i] == "i":
            options.append(["יי"] if magic else ["אי"] if i == 0 else ["י"]); i += 1
        elif w[i] == "o":
            options.append(["או"] if i == 0 else ["ו"]); i += 1
        elif w[i] == "u":
            options.append(["או", "יו"] if i == 0 else ["ו"]); i += 1
        elif w[i] == "y":
            options.append(["י"]); i += 1
        else:
            return []
    out = []
    for combo in itertools.islice(itertools.product(*options), 64):
        h = "".join(combo)
        if len(h) < 2:
            continue
        if h[-1] in FINALS:
            h = h[:-1] + FINALS[h[-1]]
        elif h[-1] == "פ" and w[-1] in "f" or w.endswith("ph") and h[-1] == "פ":
            h = h[:-1] + "ף"
        if h not in out:
            out.append(h)
        if len(out) >= cap:
            break
    return [clean(h) for h in out]


def to_hebrew(latin: str) -> list[str]:
    words = latin.replace("&", " ").replace("-", " ").split()
    if not words or len(words) > 3:
        return []
    per = [word_to_hebrew(w, 6 if len(words) > 1 else 12) for w in words]
    if not all(per):
        return []
    return [" ".join(c) for c in itertools.islice(itertools.product(*per), 16)]


def slips(h: str) -> set[str]:
    """Mechanical slips of one Hebrew spelling."""
    out = set()
    raw = h
    if "צ" in raw:                                              # גוצ'י typed גוטשי (norm already drops the geresh: גוצי)
        out.add(raw.replace("צ", "טש", 1))
    words = raw.split()
    if len(words) > 1:
        out.add("".join(UNFINAL.get(w[-1], w[-1]).join([w[:-1], ""]) if i < len(words) - 1 else w for i, w in enumerate(words)))
    if words and words[0] in ("דר", "דוקטור"):
        out.add(" ".join(["דוקטור" if words[0] == "דר" else "דר"] + words[1:]))
    for base in [raw] + list(out):
        for m in re.finditer("(?<=[א-ת])א(?=[א-ת])", base):      # שאנל -> שנל, קארה -> קרה
            out.add(base[:m.start()] + base[m.end():])
        out.add(base.replace("יי", "י"))
        out.add(base.replace("וו", "ו"))
    out.discard(raw)
    return {clean(x) for x in out if len(x.replace(" ", "")) >= 3}


SK_H = {"ב": "B", "פ": "P", "ף": "P", "ג": "G", "ד": "T", "ט": "T", "ת": "T", "ז": "S", "ס": "S", "ש": "S", "צ": "S", "ץ": "S", "כ": "K", "ך": "K",
        "ק": "K", "ח": "K", "ל": "L", "מ": "M", "ם": "M", "נ": "N", "ן": "N", "ר": "R"}
SK_L = {"b": "B", "v": "B", "p": "P", "f": "P", "g": "G", "j": "G", "d": "T", "t": "T", "s": "S", "z": "S", "k": "K", "q": "K", "l": "L", "m": "M",
        "n": "N", "r": "R"}


def skel_h(s):
    return "".join(SK_H.get(c, "") for c in s)


def skel_l(s):
    s = re.sub("c(?=[eiy])", "s", s.replace("x", "ks").replace("ch", "s").replace("ph", "f").replace("ck", "k"))
    return "".join(SK_L.get(c, "K" if c == "c" else "") for c in s)


def near(a, b):
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 2:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1 and len(a) >= 3
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l))) and len(s) >= 3


def main(db_path):
    db = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
    # ordinary words a brand spelling must not be: type names and dictionary words
    plain = set()
    for t in load_types().values():
        plain.update(norm(n) for n in t.get("names", []))
    vdir = os.path.join(HERE, "verticals")
    for f in os.listdir(vdir) if os.path.isdir(vdir) else []:
        if f.startswith("default_meanings_"):
            doc = json.load(open(os.path.join(vdir, f), encoding="utf-8"))
            plain.update(norm(n) for t in doc["types"] for n in t["names"])
            plain.update(norm(q) for e in doc["entries"] for q in [e["q"]] + e["aliases"])
    plain.update(norm(w) for w in M.NOT_A_BRAND)

    # 1. the brand field: values that share a spelling are one brand
    parent: dict[str, str] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    value_forms, value_rows = {}, collections.Counter()
    vert_of = collections.defaultdict(collections.Counter)
    stores_of = collections.defaultdict(set)
    for brand, vertical, store, n in db.execute("select brand, vertical, store, count(*) from products where brand<>'' group by 1,2,3"):
        if M.NOT_A_BRAND_RX.search(clean(brand)):
            continue
        lat, heb = parts_of(brand)
        lat, heb = [f for f in lat if f not in plain], [f for f in heb if f not in plain]
        forms = [f for f in lat + heb if len(f) > 1 and not f.isdigit()]
        if not forms:
            continue
        value_forms[brand] = (lat, heb)
        value_rows[brand] += n
        for f in forms:
            parent[find("f:" + f)] = find("f:" + forms[0])
        vert_of[brand][vertical] += n
        stores_of[brand].add(store)
    seeds = json.load(open(os.path.join(HERE, "brands.json"), encoding="utf-8"))["brands"]
    seed_of = {}
    for b in seeds:                                              # the hand-checked list joins spellings the stores keep apart
        forms = [clean(x) for x in b.get("latin", []) + b.get("he", []) if clean(x)]
        known = [f for f in forms if "f:" + f in parent]
        for f in known:
            parent[find("f:" + f)] = find("f:" + known[0])
        for f in forms:
            seed_of[f] = b
    groups = collections.defaultdict(lambda: {"lat": collections.Counter(), "heb": collections.Counter(), "n": 0, "v": collections.Counter(), "stores": set(), "values": []})
    for brand, (lat, heb) in value_forms.items():
        key = find("f:" + next(f for f in lat + heb if "f:" + f in parent))
        g = groups[key]
        for f in lat:
            g["lat"][f] += value_rows[brand]
        for f in heb:
            g["heb"][f] += value_rows[brand]
        g["n"] += value_rows[brand]
        g["v"].update(vert_of[brand])
        g["stores"] |= stores_of[brand]
        g["values"].append(brand)
    more = [{"latin": [f for f, _ in g["lat"].most_common()], "he": [f for f, _ in g["heb"].most_common()], "products": g["n"]}
            for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["n"]) if MIN_SMALL <= g["n"] < MIN_PRODUCTS and g["lat"]]
    groups = {k: g for k, g in groups.items() if g["n"] >= MIN_PRODUCTS}

    # 2. titles of each brand's products: which Hebrew words stand there, and how common they are elsewhere
    value_group = {v: k for k, g in groups.items() for v in g["values"]}
    seed_forms = {}                                              # spellings of known brands, to count in titles
    for b in seeds:
        for f in [clean(x) for x in b.get("latin", []) + b.get("he", [])]:
            if len(f) > 2 and f not in plain:
                seed_forms.setdefault(f, b["id"])
    for l, hs in M.EXCEPTIONS.items():
        for f in [clean(l)] + [clean(h) for h in hs]:
            if len(f) > 2:
                seed_forms.setdefault(f, clean(l))
    seed_titles = collections.Counter()
    seed_vert = collections.defaultdict(collections.Counter)
    total = collections.Counter()
    inside = collections.defaultdict(collections.Counter)
    titles_n = collections.Counter()
    for title, brand, vertical in db.execute("select title, brand, vertical from products"):
        alltoks = clean(title).split()
        hit = {seed_forms[g] for size in (1, 2, 3) for g in (" ".join(alltoks[i:i + size]) for i in range(len(alltoks) - size + 1)) if g in seed_forms}
        for sid in hit:
            seed_titles[sid] += 1
            seed_vert[sid][vertical] += 1
        toks = [t for t in alltoks if HEB.search(t)]
        seen = set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])}
        total.update(t for t in seen if " " not in t)
        k = value_group.get(brand)
        if k:
            titles_n[k] += 1
            inside[k].update(seen)

    out, owner = [], {}
    for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["n"]):
        lat = [f for f, _ in g["lat"].most_common()]
        heb = [f for f, _ in g["heb"].most_common()]
        sources = {f: "field" for f in lat + heb}
        seed = next((seed_of[f] for f in lat + heb if f in seed_of), None)
        if seed:
            for f in [clean(x) for x in seed.get("latin", [])]:
                if f and f not in sources:
                    lat.append(f); sources[f] = "brands"
            for f in [clean(x) for x in seed.get("he", [])]:
                if f and f not in sources:
                    heb.append(f); sources[f] = "brands"
        for f in [clean(x) for l in lat for x in M.EXCEPTIONS.get(l, [])]:
            if f not in sources:
                heb.append(f); sources[f] = "exception"
        rule = []
        for l in [x for x in lat[:2] if " " not in x and len(x) <= 10]:   # by rule only for one short word: longer names come out wrong
            for h in to_hebrew(l):
                if h not in rule:
                    rule.append(h)
        sk = {skel_l(l.replace(" ", "")) for l in lat}
        n = titles_n[k] or 1
        for cand, c in inside[k].most_common(400):               # a word of the brand's own titles that sounds like the name
            if c < max(5, 0.12 * n) or cand in sources or cand in plain or re.search(r"\d", cand):
                continue
            words = cand.split()
            if any(total[w] and inside[k][w] / total[w] < 0.5 for w in words):
                continue
            if lat and (cand in rule or any(near(skel_h(cand.replace(" ", "")), s) for s in sk if len(s) >= 2)):
                heb.append(cand); sources[cand] = "title"
        for h in ([] if heb else rule[:3]):                       # rule spellings only when nobody gave a Hebrew one
            if h in sources or h in plain:
                continue
            words = h.split()
            if len(words) == 1 and total[h] >= 20 and inside[k][h] / total[h] < 0.5:
                continue                                         # an ordinary catalogue word ("בוס")
            heb.append(h); sources[h] = "rule"
        slip = set()
        for h in heb:
            for s in slips(h):
                if s not in sources and s not in plain and not (" " not in s and total[s] >= 20 and inside[k][s] / total[s] < 0.5):
                    slip.add(s)
        if seed:
            for s in [clean(x) for x in seed.get("misspellings", [])]:
                if s and s not in sources:
                    slip.add(s)
        canonical = (seed or {}).get("id") or (lat[0] if lat else heb[0])
        entry = {"id": re.sub(r"[^a-z0-9א-ת]+", "_", canonical).strip("_"), "latin": lat, "he": heb, "misspellings": sorted(slip),
                 "products": g["n"], "stores": len(g["stores"]), "verticals": dict(g["v"].most_common()),
                 "sources": sources, "field_values": sorted(g["values"], key=lambda v: -value_rows[v])[:6]}
        out.append(entry)
    # 2b. known brands that the stores name only in titles ("The North Face", "ברבי"), and those we do not stock at all
    have = {f for e in out for f in e["latin"] + e["he"]}
    not_stocked = []
    by_seed = collections.defaultdict(lambda: {"latin": [], "he": []})
    for b in seeds:
        by_seed[b["id"]]["latin"] += [clean(x) for x in b.get("latin", [])]
        by_seed[b["id"]]["he"] += [clean(x) for x in b.get("he", [])]
    for l, hs in M.EXCEPTIONS.items():
        d = by_seed[seed_forms.get(clean(l), clean(l))]
        d["latin"] += [clean(l)]
        d["he"] += [clean(h) for h in hs]
    for sid, d in by_seed.items():
        lat, heb = list(dict.fromkeys(f for f in d["latin"] if f)), list(dict.fromkeys(f for f in d["he"] if f))
        if any(f in have for f in lat + heb) or not lat + heb:
            continue
        entry = {"id": re.sub(r"[^a-z0-9א-ת]+", "_", sid).strip("_"), "latin": lat, "he": heb,
                 "misspellings": sorted({x for h in heb for x in slips(h)} - set(heb) - plain)}
        if seed_titles[sid] >= MIN_PRODUCTS:
            entry.update(products=seed_titles[sid], stores=0, verticals=dict(seed_vert[sid].most_common()), sources={f: "brands" for f in lat + heb},
                         field_values=[], counted_in="titles")
            out.append(entry)
        else:
            entry["titles_in_catalogue"] = seed_titles[sid]
            not_stocked.append(entry)
    out.sort(key=lambda e: -e["products"])
    used_ids = collections.Counter()
    for e in out:                                               # "b&w" and "b+w" must not share an id
        used_ids[e["id"]] += 1
        if used_ids[e["id"]] > 1:
            e["id"] = "%s_%d" % (e["id"], used_ids[e["id"]])
    # 3. a spelling claimed by two brands stays with the bigger one (field / brands / exception spellings are never dropped)
    for e in out:                                                # `out` is sorted by products, biggest first
        for key in ("latin", "he", "misspellings"):
            keep = []
            for f in e[key]:
                strong = e["sources"].get(f) in ("field", "brands", "exception")
                if f in owner and owner[f] != e["id"] and not strong:
                    e["sources"].pop(f, None)
                    continue
                owner.setdefault(f, e["id"])
                keep.append(f)
            e[key] = keep
        e["joined"] = sorted({f.replace(" ", "") for f in e["latin"] + e["he"] + e["misspellings"] if " " in f})
    # 4. shops that are their own brand
    stores = []
    for store, name, vertical, n in db.execute("select store, store_name, vertical, count(*) from products group by 1,2,3 having count(*)>=?", (MIN_PRODUCTS,)):
        nm = clean(name)
        if nm and nm not in plain and nm not in owner:
            stores.append({"store": store, "names": sorted({nm, clean(store)} | {clean(x) for x in M.STORE_NAMES.get(store, [])} - {""}), "vertical": vertical, "products": n})
    doc = {"version": 1, "generated": datetime.date.today().isoformat(),
           "about": "כל מותג עם 30 מוצרים ומעלה בשדה המותג של הקטלוג, והדרכים שבהן קונים כותבים אותו: לטינית, עברית ושגיאות נפוצות. sources אומר מאין כל צורה. המנוע משווה אחרי taxo.norm, וגם בלי רווחים (joined).",
           "catalogue": {"products_with_brand_field": sum(value_rows.values()), "brands": len(out)},
           "brands": out, "brand_groups": {w: [e["id"] for e in out if any(l in names for l in e["latin"])] for w, names in M.BRAND_GROUPS.items()},
           "more_brands": more, "not_stocked": not_stocked, "stores": stores, "lines": M.LINES, "type_misspellings": M.TYPE_MISSPELLINGS}
    json.dump(doc, open(os.path.join(HERE, "brand_aliases.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    src = collections.Counter(s for e in out for s in e["sources"].values())
    print("brands %d, spellings by source %s, slips %d, stores %d" % (len(out), dict(src), sum(len(e["misspellings"]) for e in out), len(stores)))
    return doc


def lookup(doc):
    table = {}
    for e in doc["brands"]:
        for f in e["latin"] + e["he"] + e["misspellings"] + e["joined"]:
            table.setdefault(f, e["id"])
            table.setdefault(f.replace(" ", ""), e["id"])
    for e in doc["not_stocked"]:
        for f in e["latin"] + e["he"] + e["misspellings"]:
            table.setdefault(f, "not stocked:" + e["id"])
            table.setdefault(f.replace(" ", ""), "not stocked:" + e["id"])
    for s in doc["stores"]:
        for f in s["names"]:
            table.setdefault(f, "store:" + s["store"])
            table.setdefault(f.replace(" ", ""), "store:" + s["store"])
    for line, names in doc["lines"].items():
        for f in names:
            table.setdefault(clean(f), "line:" + line)
    for tid, names in doc["type_misspellings"].items():
        for f in names:
            table.setdefault(clean(f), "type:" + tid)
    return table


if __name__ == "__main__":
    d = main(sys.argv[1])
    t = lookup(d)
    for q in M.CASES:
        c = clean(q)
        print("  %-16s -> %s" % (q, t.get(c) or t.get(c.replace(" ", "")) or "—"))
