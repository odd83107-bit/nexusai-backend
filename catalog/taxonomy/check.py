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
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0
if __name__ == "__main__":
    sys.exit(main())
