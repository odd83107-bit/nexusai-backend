"""Checks the taxonomy files: JSON parses, ids are unique, every name maps to one type or is a declared ambiguous word.
Run: python catalog/taxonomy/check.py"""
import json, os, re, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
def norm(s):
    s = re.sub("[\"'׳״`’‘]", "", s.lower())
    return re.sub(r"\s+", " ", re.sub("[^a-z0-9א-ת.+&]+", " ", s)).strip()
def main():
    data = {f: json.load(open(os.path.join(HERE, f + ".json"), encoding="utf-8")) for f in ("types", "brands", "query_words")}
    errors = []
    types = [t for v in data["types"]["verticals"] for g in v["groups"] for t in g["types"]]
    for label, ids in (("type", [t["id"] for t in types]), ("brand", [b["id"] for b in data["brands"]["brands"]]),
                       ("query entry", [e["id"] for e in data["query_words"]["entries"]])):
        errors += ["duplicate %s id: %s" % (label, i) for i, n in collections.Counter(ids).items() if n > 1]
    known = {t["id"] for t in types}
    owners = collections.defaultdict(set)
    for t in types:
        for n in t["names"] + t["misspellings"]:
            owners[norm(n)].add(t["id"])
        errors += ["%s: unknown type %s" % (t["id"], x) for x in t.get("nearest", []) + t.get("accessory_for", []) if x not in known]
        errors += ["%s: unknown attribute %s" % (t["id"], a) for a in t["attributes"] if a not in data["types"]["attributes"]]
    declared = {norm(a["word"]): a for a in data["types"]["ambiguous_words"]}
    for name, ids in sorted(owners.items()):
        if len(ids) > 1 and name not in declared:
            errors.append("name '%s' belongs to %s and is not declared ambiguous" % (name, sorted(ids)))
    forms = collections.Counter(norm(f) for e in data["query_words"]["entries"] for f in e["forms"])
    errors += ["query form listed twice: %s" % f for f, n in forms.items() if n > 1 and f]
    print("types %d, names %d, brands %d, query entries %d (forms %d)" % (len(types), sum(len(t["names"]) + len(t["misspellings"]) for t in types),
          len(data["brands"]["brands"]), len(data["query_words"]["entries"]), sum(forms.values())))
    print("ambiguous words (%d):" % len(declared))
    for a in data["types"]["ambiguous_words"]:
        print("  %s -> %s (default %s)" % (a["word"], ", ".join(a["types"]), a["default"]))
    try:                                                     # the reference classifier against its written cases
        sys.path.insert(0, HERE)
        from title_type import Classifier
        clf = Classifier()
        cases = json.load(open(os.path.join(HERE, "title_type_cases.json"), encoding="utf-8"))["cases"]
        for title, price, tid, role in cases:
            got = clf.classify(title, price)
            if got != (tid, role):
                errors.append("title case '%s': expected %s / %s, got %s / %s" % (title, tid, role, got[0], got[1]))
        print("title cases %d" % len(cases))
    except (OSError, ValueError, KeyError) as exc:
        errors.append("title cases could not run: %s" % exc)
    vdir = os.path.join(HERE, "verticals")                   # dictionaries of the verticals being filled
    if os.path.isdir(vdir):
        try:
            names = sorted(f for f in os.listdir(vdir) if f.startswith("default_meanings_") and f.endswith(".json"))
            live = {"electronics", "fashion", "sports"}
            for f in names:
                doc = json.load(open(os.path.join(vdir, f), encoding="utf-8"))
                live.add(doc["vertical"])
                ids = {t["id"] for t in doc["types"]}
                seen = {}
                for e in doc["entries"]:
                    for t in e["expect"] + e["also_ok"] + e["forbid_lead"] + [x for cl in e["clarify"] for x in cl["expect"]]:
                        if t not in ids:
                            errors.append("%s: '%s' refers to unknown type %s" % (f, e["q"], t))
                    for q in [e["q"]] + e["aliases"]:
                        if seen.setdefault(norm(q), e["q"]) != e["q"]:
                            errors.append("%s: '%s' is listed twice" % (f, q))
            words = json.load(open(os.path.join(vdir, "vertical_words.json"), encoding="utf-8"))["words"]
            for w in words:
                if w["default"] != w["verticals"][0] or any(v not in live for v in w["verticals"] + [cl["vertical"] for cl in w["clarify"]]):
                    errors.append("vertical_words: '%s' has a bad default or an unknown vertical" % w["word"])
            print("vertical dictionaries %d, cross-vertical words %d" % (len(names), len(words)))
        except (OSError, ValueError, KeyError) as exc:
            errors.append("vertical dictionaries could not be read: %s" % exc)
    if os.path.exists(os.path.join(HERE, "brand_aliases.json")):   # the spellings shoppers typed must each resolve
        try:
            import build_brand_aliases as bb
            import brand_aliases_manual as bm
            doc = json.load(open(os.path.join(HERE, "brand_aliases.json"), encoding="utf-8"))
            table = bb.lookup(doc)
            for q in bm.CASES:
                k = bb.clean(q)
                if not (table.get(k) or table.get(k.replace(" ", ""))):
                    errors.append("brand spelling '%s' resolves to nothing" % q)
            ids = [e["id"] for e in doc["brands"]]
            errors += ["brand_aliases: id twice: %s" % i for i, n in collections.Counter(ids).items() if n > 1]
            print("brand table %d brands, %d not stocked, %d spellings checked" % (len(ids), len(doc["not_stocked"]), len(bm.CASES)))
        except (OSError, ValueError, KeyError, ImportError) as exc:
            errors.append("brand table could not be read: %s" % exc)
    if os.path.exists(os.path.join(HERE, "query_cases.json")):  # the query-forms layer against its written cases
        try:
            import query_forms as qf
            qc = json.load(open(os.path.join(HERE, "query_cases.json"), encoding="utf-8"))
            n = 0
            for q, want in qc["hebrew_to_latin"]:
                n += 1
                if want not in qf.hebrew_to_latin(q):
                    errors.append("hebrew_to_latin '%s': %s not in %s" % (q, want, qf.hebrew_to_latin(q)))
            for q in qc["hebrew_to_latin_unchanged"]:
                n += 1
                if qf.hebrew_to_latin(q):
                    errors.append("hebrew_to_latin '%s' should stay, got %s" % (q, qf.hebrew_to_latin(q)))
            for q, want in qc["spacing_forms"]:
                n += 1
                if want not in qf.spacing_forms(q):
                    errors.append("spacing_forms '%s': %s not in %s" % (q, want, qf.spacing_forms(q)))
            for name in ("keyboard_swap", "singular"):
                for q, want in qc[name]:
                    n += 1
                    if getattr(qf, name)(q) != want:
                        errors.append("%s '%s': expected %s, got %s" % (name, q, want, getattr(qf, name)(q)))
            for q, want in qc["synonyms"]:
                n += 1
                if (qf.synonyms(q) or {}).get("type") != want:
                    errors.append("synonyms '%s': expected %s" % (q, want))
            for word, tid, title, want in qc["standard"]:
                n += 1
                if (qf.standard(word) or {}).get("standard_subtype") != tid or qf.is_standard(word, title) != want:
                    errors.append("standard '%s' / '%s': expected %s, %s" % (word, title, tid, want))
            for q, rest, want in qc["parse_budget"]:
                n += 1
                got = qf.parse_budget(q)
                if got[0] != rest or {k: (float(v) if not isinstance(v, str) else v) for k, v in want.items()} != got[1]:
                    errors.append("parse_budget '%s': expected (%s, %s), got %s" % (q, rest, want, got))
            for q, want in qc.get("resolve_brand", []):
                n += 1
                if want not in [r["latin"] for r in qf.resolve_brand(q)]:
                    errors.append("resolve_brand '%s': expected %s, got %s" % (q, want, [r["latin"] for r in qf.resolve_brand(q)]))
            for q in qc.get("resolve_brand_none", []):
                n += 1
                if qf.resolve_brand(q):
                    errors.append("resolve_brand '%s' is not a brand, got %s" % (q, qf.resolve_brand(q)[0]["latin"]))
            for q, title, want in qc.get("exact_number", []):
                n += 1
                if qf.exact_number_ok(q, title) != want:
                    errors.append("exact_number_ok '%s' / '%s': expected %s" % (q, title, want))
            for q, want in qc.get("number_must_match", []):
                n += 1
                if qf.number_must_match(q) != want:
                    errors.append("number_must_match '%s': expected %s" % (q, want))
            for q, rest, want in qc.get("parse_condition", []):
                n += 1
                if qf.parse_condition(q) != (rest, want):
                    errors.append("parse_condition '%s': expected (%s, %s), got %s" % (q, rest, want, qf.parse_condition(q)))
            for title, want in qc.get("title_condition", []):
                n += 1
                if qf.title_condition(title) != want:
                    errors.append("title_condition '%s': expected %s, got %s" % (title, want, qf.title_condition(title)))
            print("query-forms cases %d" % n)
        except (OSError, ValueError, KeyError, ImportError) as exc:
            errors.append("query-forms cases could not run: %s" % exc)
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0
if __name__ == "__main__":
    sys.exit(main())
