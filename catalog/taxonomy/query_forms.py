"""Other ways to read what the shopper typed. Called by the engine before / instead of spelling repair; standard library only.

    from catalog.taxonomy import query_forms as qf

    qf.hebrew_to_latin("אוזניות סוני אקס אם 6")   -> ["אוזניות sony wh-1000xm6", "אוזניות sony xm6", "אוזניות sony xm 6"]
    qf.spacing_forms("jblflip6")                  -> ["jbl flip 6", "jbl flip6", ...]
    qf.keyboard_swap("nerr")                      -> "מקרר"          (Hebrew typed on an English layout, and the reverse)
    qf.singular("רמקולים")                        -> "רמקול"         (only when the singular is a known product name)
    qf.synonyms("פאוורבנק")                       -> {"type": "power_bank", "forms": [...]}
    qf.standard("מקרר")                           -> {"standard_subtype": "refrigerator", "by_name_only_title_words": [...], ...}
    qf.parse_budget("אוזניות בתקציב של 300")      -> ("אוזניות", {"max": 300.0})

When to call (ENGINE_SPEC.md section 10):
  1. parse_budget first: it removes the price words and returns the limits.
  2. synonyms / singular on the cleaned text, before the dictionary lookup.
  3. hebrew_to_latin whenever the query holds a brand or a letter-name in Hebrew: search each returned form, best first,
     and keep the first that finds products.
  4. spacing_forms when the query (or one of its words) matches nothing.
  5. keyboard_swap last, only when nothing at all matched.
Every function returns an empty list / None when it has nothing to offer, and never raises on odd input.
Data: query_forms.json, synonyms.json, standard_subtypes.json, price_words.json (built by build_query_forms.py).
"""
from __future__ import annotations

import itertools
import json
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_QUOTES = re.compile("[\"'׳״`’‘]")
_NOT_NAME = re.compile(r"[^a-z0-9א-ת.+&]+")
_HEB = re.compile("[א-ת]")
_NUM = re.compile(r"^\d+([.,]\d+)?$")
_cache: dict[str, dict] = {}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", _NOT_NAME.sub(" ", _QUOTES.sub("", (text or "").lower()))).strip()


def _data(name: str) -> dict:
    if name not in _cache:
        try:
            with open(os.path.join(_HERE, name + ".json"), encoding="utf-8") as fh:
                _cache[name] = json.load(fh)
        except (OSError, ValueError):
            _cache[name] = {}
    return _cache[name]


# ── 1. a model typed in Hebrew letters ─────────────────────────────────────────────────────────────────────────
def hebrew_to_latin(query: str, limit: int = 4) -> list[str]:
    """The query with Hebrew-spelled brands, model lines, model words and letter names turned into Latin.
    Product-type words stay as typed. Best form first; [] when nothing was turned."""
    d = _data("query_forms")
    if not d:
        return []
    toks = norm(query).split()
    letters, weak, syll = d["letters"], set(d["weak_letters"]), d["syllables"]
    brand_he, line_he, line_any, type_names = d["brand_he"], d["line_he"], d["line_he_any"], d["type_names"]
    keep = set(d.get("keep_phrases", []))
    out: list[tuple[str, list[str]]] = []          # (kind, alternatives)
    brand = None
    i, n, turned = 0, len(toks), False
    while i < n:
        hit = None
        for size in (4, 3, 2, 1):                  # the longest reading wins
            if i + size > n:
                continue
            piece = toks[i:i + size]
            if not any(_HEB.search(t) for t in piece):
                continue
            phrase, joined = " ".join(piece), "".join(piece)
            own = line_he.get(brand or "", {})
            if own.get(phrase) or own.get(joined):     # a line of the brand already named: "אמזפיט בייפ" is Bip, not the brand Bape
                hit = ("word", [own.get(phrase) or own.get(joined)], size)
                break
            bid = brand_he.get(phrase) or (brand_he.get(joined) if size > 1 else None)
            if size > 1 and not bid and (phrase in type_names or phrase in keep):
                hit = ("raw", [phrase], size)      # "סאונד בר", "מקרן קול": a product name, left as typed
                break
            all_letters = size > 1 and all(t in letters for t in piece)
            if bid:
                hit = ("brand", [d["brand_latin"][bid]], size)
                brand = bid
                break
            line = (line_he.get(brand or "", {}).get(phrase) or line_he.get(brand or "", {}).get(joined)
                    or line_any.get(phrase) or line_any.get(joined))
            if line and all_letters and phrase not in d.get("line_manual", ()) and line not in ("eos", "io", "se", "fe"):
                line = None                        # "אקס אם" is the letters x-m, not a line that happens to sound so
            if line and (size > 1 or phrase not in type_names):
                hit = ("word", [line], size)
                break
            if phrase in syll and (size > 1 or turned or brand or (i + 1 < n and (_NUM.match(toks[i + 1]) or toks[i + 1] in syll or toks[i + 1] in letters))):
                hit = ("word", [syll[phrase]], size)
                break
        if hit:
            out.append((hit[0], hit[1]))
            i += hit[2]
            turned = turned or hit[0] != "raw"
            continue
        t = toks[i]
        if t in letters:                           # a run of letter names: "אקס אם" -> xm
            j = i
            while j < n and toks[j] in letters:
                j += 1
            run = toks[i:j]
            prev_turned = bool(out) and out[-1][0] in ("brand", "word", "letters", "num")
            next_num = j < n and bool(_NUM.match(toks[j]))
            strong = len(run) >= 2 or run[0] not in weak or ((prev_turned and out[-1][0] != "num") and next_num) or (prev_turned and out[-1][0] in ("brand", "word", "letters")) or next_num and bool(brand)
            if strong:
                alts = ["".join(c) for c in itertools.islice(itertools.product(*[letters[r] for r in run]), 4)]
                out.append(("letters", alts))
                i = j
                turned = True
                continue
        out.append(("num" if _NUM.match(t) else "raw", [t]))
        i += 1
    if not turned:
        return []
    forms: list[str] = []

    def add(parts):
        s = " ".join(p for p in parts if p)
        if s and s not in forms and s != norm(query):
            forms.append(s)

    tails = d["tails"].get(brand or "", {})
    for combo in itertools.islice(itertools.product(*[alts for _k, alts in out]), 6):
        kinds = [k for k, _a in out]
        glued, spaced, coded = [], [], []
        k = 0
        while k < len(combo):
            if kinds[k] == "letters":              # letters + what follows them make one model code: xm + 6, zv + e + 10
                j = k
                chunk = ""
                while j < len(combo) and kinds[j] in ("letters", "num") and len(chunk) < 12:
                    chunk += combo[j]
                    j += 1
                glued.append(chunk)
                spaced += list(combo[k:j])
                coded.append((tails.get(chunk) or [chunk])[0])
                k = j
            else:
                for lst in (glued, spaced, coded):
                    lst.append(combo[k])
                k += 1
        add(coded)
        add(glued)
        add(spaced)
    return forms[:limit]


# ── 2. spacing and joining ───────────────────────────────────────────────────────────────────────────────────
def flat(text: str) -> str:
    """A model code without spaces and punctuation: 'WH-1000XM5' = 'wh 1000 xm5' = 'wh1000xm5'. Compare codes by this."""
    return re.sub("[^a-z0-9א-ת]", "", (text or "").lower())


def _segment(word: str, vocab: set) -> list[str] | None:
    """One typed word that is really two or three known words: 'jblflip', 'אוזניותבלוטוס'."""
    if word in vocab or len(word) < 5:
        return None
    for i in range(2, len(word) - 1):
        a, b = word[:i], word[i:]
        if a in vocab and len(a) >= 2 + (not a.isascii()) and (b in vocab and len(b) >= 3 or b.isdigit()):
            return [a, b]
    for i in range(2, len(word) - 3):
        if word[:i] in vocab:
            rest = _segment(word[i:], vocab)
            if rest:
                return [word[:i]] + rest
    return None


def spacing_forms(query: str, limit: int = 5) -> list[str]:
    d = _data("query_forms")
    vocab = set(d.get("vocab", [])) | set(d.get("type_names", {}))
    q = norm(query)
    forms: list[str] = []

    def add(s):
        s = re.sub(r"\s+", " ", s).strip()
        if s and s != q and s not in forms:
            forms.append(s)

    toks = q.split()
    parts = []
    for t in toks:                                 # a joined word -> its words; letters|digits and Hebrew|Latin boundaries
        seg = _segment(t, vocab)
        if not seg:
            m = re.fullmatch(r"([a-zא-ת]+?)(\d+[a-z]?)", t)
            if m and (m.group(1) in vocab or len(m.group(1)) >= 3):
                head = _segment(m.group(1), vocab) or [m.group(1)]
                seg = head + [m.group(2)]
            elif re.search("[א-ת][a-z]|[a-z][א-ת]", t):
                seg = re.sub("(?<=[א-ת])(?=[a-z0-9])|(?<=[a-z0-9])(?=[א-ת])", " ", t).split()
        parts.append(seg or [t])
    if any(len(p) > 1 for p in parts):
        add(" ".join(w for p in parts for w in p))
        add(" ".join(" ".join(p[:-1]) + p[-1] if len(p) > 1 and p[-1][0].isdigit() and len(p) > 2 else " ".join(p) for p in parts))
    brand = next((d["brand_he"].get(t) or next((b for b, l in d.get("brand_latin", {}).items() if l == t), None) for t in toks), None)
    if "codes" not in _cache:
        _cache["codes"] = {k for tails in d.get("tails", {}).values() for k in tails}
    for t in toks:                                 # a flat model code -> the catalogue's spelling of it
        if re.search(r"\d", t) and re.search("[a-z]", t):
            for i in range(1, len(t) - 2):         # "wh1000xm5" -> "wh 1000xm5": the tail is a code the catalogue has
                if t[i:] in _cache["codes"] and t[:i].isalpha() and (len(t[:i]) <= 3 or t[:i] in vocab) and t[i].isdigit():
                    add(q.replace(t, t[:i] + " " + t[i:]))
                    break
            for bid, tails in ([(brand, d["tails"].get(brand, {}))] if brand else d.get("tails", {}).items()):
                code = tails.get(flat(t))
                if code and code[0] != t:
                    add(q.replace(t, code[0]))
                    break
            add(q.replace(t, re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)))
    for i in range(len(toks) - 1):                 # two typed words that are one: "איר פודס", "אקס בוקס", "go pro"
        joined = toks[i] + toks[i + 1]
        known = joined in vocab or joined in d.get("brand_he", {}) or joined in d.get("line_he_any", {}) or joined in d.get("type_names", {})
        if known or (toks[i].isascii() and toks[i + 1].isdigit() and len(toks[i]) <= 4):
            add(" ".join(toks[:i] + [joined] + toks[i + 2:]))
    return forms[:limit]


# ── 3. the wrong keyboard layout ─────────────────────────────────────────────────────────────────────────────
_EN = "qwertyuiopasdfghjkl;zxcvbnm,./'"
_HE = "/'קראטוןםפשדגכעיחלךףזסבהנמצתץ.,"
_TO_HE = dict(zip(_EN, _HE))
_TO_EN = {h: e for e, h in zip(_EN, _HE)}


def keyboard_swap(query: str) -> str | None:
    """Hebrew typed with the keyboard on English, or English typed on Hebrew: 'nerr' -> 'מקרר', 'חנך' -> 'jbl'.
    Returns None when the text is mixed (then it was typed on purpose)."""
    q = (query or "").strip().lower()
    letters = [c for c in q if c.isalpha() or c in ",.;/'"]
    if not letters:
        return None
    if all("a" <= c <= "z" or c in ",.;/'" for c in letters) and any("a" <= c <= "z" for c in letters):
        return "".join(_TO_HE.get(c, c) for c in q)
    if all("א" <= c <= "ת" or c in ",.;/'" for c in letters):
        out = "".join(_TO_EN.get(c, c) for c in q)
        return out if out != q else None
    return None


# ── 4. synonyms, plural = singular ───────────────────────────────────────────────────────────────────────────
_FINAL = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}


def singular(word: str) -> str | None:
    """'רמקולים' -> 'רמקול', 'מצלמות' -> 'מצלמה', 'מטענים' -> 'מטען'. Only when the result is a known product name;
    'אוזניות' and 'כיריים' stay (they are the name)."""
    names = _data("query_forms").get("type_names", {})
    w = norm(word)
    if len(w) < 4 or w in set(_data("query_forms").get("type_primary", [])):
        return None
    cands = []
    if w.endswith("ים"):
        base = w[:-2]
        cands += [base[:-1] + _FINAL.get(base[-1], base[-1]) if base else base, base + "ה"]
    if w.endswith("ות"):
        base = w[:-2]
        cands += [base + "ה", base[:-1] + _FINAL.get(base[-1], base[-1]) if base else base, base + "ית"]
    if w.endswith("יות"):
        cands += [w[:-3] + "יה", w[:-3] + "ית"]
    if w.endswith("s") and w.isascii():
        cands.append(w[:-1])
    return next((c for c in cands if c in names), None)


def synonyms(text: str) -> dict | None:
    """The group a word belongs to: {"type": "power_bank", "forms": [...]} — every form means the same product."""
    if "syn_index" not in _cache:
        _cache["syn_index"] = {norm(f): g for g in _data("synonyms").get("groups", []) for f in g["forms"]}
    q = norm(text)
    return _cache["syn_index"].get(q) or _cache["syn_index"].get(singular(q) or "")


# ── 5. the everyday meaning of a bare word ───────────────────────────────────────────────────────────────────
def standard(word: str) -> dict | None:
    if "std_index" not in _cache:
        _cache["std_index"] = {norm(w["word"]): w for w in _data("standard_subtypes").get("words", [])}
    q = norm(word)
    return _cache["std_index"].get(q) or _cache["std_index"].get(singular(q) or "")


def is_standard(word: str, title: str) -> bool:
    """False when the title carries a word that marks a kind to be asked for by name ("מקרר" + "קוביה")."""
    s = standard(word)
    if not s:
        return True
    t = " " + norm(title) + " "
    return not any((" " + norm(x) + " ") in t or (" ל" + norm(x) + " ") in t for x in s["by_name_only_title_words"])


# ── 6. budget and price words ────────────────────────────────────────────────────────────────────────────────
def _number(s: str) -> float:
    return float(s.replace(",", ""))


def parse_budget(query: str) -> tuple[str, dict]:
    """("אוזניות בתקציב של 300", ...) -> ("אוזניות", {"max": 300.0}).  Keys: max, min, around, sort ("cheapest" /
    "expensive"). A number followed by a unit of measure is not a price ("עד 500 ליטר" is left in the text)."""
    p = _data("price_words")
    if not p:
        return query, {}
    text = " " + re.sub(r"\s+", " ", (query or "").replace("־", "-").replace("₪", " ₪ ")).strip() + " "
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    cur = "|".join(re.escape(c) for c in sorted(p["currency"], key=len, reverse=True))
    units = "|".join(re.escape(u) for u in sorted(p["units_not_price"], key=len, reverse=True))
    num = r"(\d+(?:\.\d+)?)(?!\d)\s*(אלף|אלפים|k)?"
    not_unit = r"(?!\s*(?:%s)(?![א-תa-z]))" % units
    out: dict = {}

    def val(m, g=1):
        v = _number(m.group(g))
        return v * 1000 if m.group(g + 1) else v

    def words(role):
        return "|".join(re.escape(w) for w in sorted(p[role], key=len, reverse=True) if len(w) > 1)

    m = re.search(r"(?<![א-תa-z])(?:%s)\s+%s\s*(?:ל|עד|-|ו)\s*-?\s*%s%s(?:\s*(?:%s))?" % (words("range") + "|מ", num, num, not_unit, cur), text)
    if m and (m.group(0).strip().startswith(tuple(p["range"])) or re.search(cur, m.group(0))):
        out["min"], out["max"] = val(m, 1), val(m, 3)
        text = text.replace(m.group(0), " ")
    for role in ("max", "min", "around"):
        if role in out or (role == "around" and ("max" in out or "min" in out)):
            continue
        m = re.search(r"(?<![א-תa-z])(?:%s)\s*-?\s*(?:כ-?\s*)?(?:₪\s*)?%s%s(?:\s*(?:%s))?" % (words(role), num, not_unit, cur), text)
        if m:
            out[role] = val(m)
            text = text.replace(m.group(0), " ")
    if not any(k in out for k in ("max", "min", "around")):
        m = re.search(r"(?<![א-תa-z])ב-?\s*%s\s*(?:%s)" % (num, cur), text) or re.search(r"(?:^|\s)₪\s*%s" % num, text) or re.search(r"(?<![א-תa-z\d])%s\s*(?:%s)(?![א-תa-z])" % (num, cur), text)
        if m:
            out["around"] = val(m)
            text = text.replace(m.group(0), " ")
    m = re.search(r"(?<![א-תa-z])(?:בתקציב|תקציב נמוך|בתקציב נמוך|תקציבי|תקציבית)(?![א-תa-z])", text)
    if m and not out:
        out["sort"] = "cheapest"
        text = text.replace(m.group(0), " ")
    for role, key in (("expensive", "expensive"), ("cheap", "cheapest")):
        m = re.search(r"(?<![א-תa-z])(?:%s)(?![א-תa-z])" % words(role), text)
        if m and "sort" not in out:
            out["sort"] = key
            text = text.replace(m.group(0), " ")
    return re.sub(r"\s+", " ", text).strip(), out


# ── 7. a brand typed in Hebrew, for every Latin brand of the catalogue ───────────────────────────────────────
_SK_H = {"ב": "B", "פ": "P", "ף": "P", "ג": "G", "ד": "T", "ט": "T", "ת": "T", "ז": "S", "ס": "S", "ש": "S", "צ": "S", "ץ": "S", "כ": "K", "ך": "K",
         "ק": "K", "ל": "L", "מ": "M", "ם": "M", "נ": "N", "ן": "N", "ר": "R"}
_SK_L = {"b": "B", "v": "B", "p": "P", "f": "P", "g": "G", "j": "G", "d": "T", "t": "T", "s": "S", "z": "S", "k": "K", "q": "K", "l": "L", "m": "M",
         "n": "N", "r": "R", "c": "K"}


def _key_he(s: str) -> tuple[str, str]:
    """(consonants, consonants with vowel marks) of a Hebrew spelling: סאנדיסק -> ("SNTSK", "SVNTVSK")."""
    s = s.replace(" ", "").replace("וו", "ב")
    cons, full = "", ""
    for i, c in enumerate(s):
        if c in _SK_H:
            cons += _SK_H[c]
            full += _SK_H[c]
        elif c in "הח" and 0 < i < len(s) - 1:
            full += "H"
        elif c in "אהויע" and not full.endswith("V"):
            full += "V"
    return cons, full.rstrip("V")


def _key_la(s: str) -> tuple[str, str]:
    s = re.sub("[^a-z]", "", s.lower())
    s = s.replace("x", "ks").replace("ph", "f").replace("ck", "k").replace("sch", "s").replace("sh", "s").replace("ch", "s").replace("th", "t")
    s = re.sub("c(?=[eiy])", "s", s)
    s = re.sub(r"(.)\1", r"\1", s)
    cons, full = "", ""
    for i, c in enumerate(s):
        if c in _SK_L:
            cons += _SK_L[c]
            full += _SK_L[c]
        elif c == "h" and 0 < i < len(s) - 1 and s[i - 1] in "aeiouy":
            full += "H"
        elif c in "aeiouyw" and not full.endswith("V"):
            full += "V"
    if s.endswith("e") and full.endswith("V"):
        full = full[:-1]
    return cons, full.rstrip("V")


def _brands() -> dict:
    if "brands" not in _cache:
        doc = _data("brand_aliases")
        exact, sound = {}, {}
        rows = [(b["id"], b["latin"], b["he"] + b.get("misspellings", []) + b.get("joined", []), b["products"]) for b in doc.get("brands", [])]
        rows += [(re.sub("[^a-z0-9]+", "_", b["latin"][0]), b["latin"], b["he"], b["products"]) for b in doc.get("more_brands", []) if b.get("latin")]
        for bid, latin, he, n in rows:
            if not latin:
                continue
            rec = {"id": bid, "latin": latin[0], "products": n}
            for f in latin + he:
                for k in {f, f.replace(" ", "")}:
                    if rec not in exact.setdefault(k, []):
                        exact[k].append(rec)
            for l in latin[:2]:
                cons, full = _key_la(l)
                if len(cons) >= 3:
                    sound.setdefault("c:" + cons, []).append(rec)
                if len(full) >= 3:
                    sound.setdefault("f:" + full, []).append(rec)
        for st in doc.get("stores", []):          # a shop that is its own brand: "קארה" = KARE (3,681), not the brand Kira (5)
            rec = {"id": "store:" + st["store"], "latin": st["store"], "products": st["products"], "store": st["store"], "how_store": True}
            for f in st["names"]:
                for k in {f, f.replace(" ", "")}:
                    exact.setdefault(k, []).append(rec)
        for e in doc.get("not_stocked", []):
            for f in e["latin"] + e["he"] + e["misspellings"]:
                exact.setdefault(f, [{"id": e["id"], "latin": (e["latin"] or [f])[0], "products": 0}])
        _cache["brands"] = {"exact": exact, "sound": sound}
    return _cache["brands"]


def resolve_brand(text: str) -> list[dict]:
    """The brand(s) a query names, when the WHOLE text is a brand spelling. Call before any fuzzy repair.
    [{"id", "latin", "products", "how"}], best first. how = "alias" (a listed spelling), "sound" (a Hebrew spelling that
    sounds like the Latin name: מיראקייס -> miracase, דאהואה -> dahua). products = 0 means a known brand we do not
    stock: say "אין לנו כרגע". [] when the text is a product-type word or sounds like no brand."""
    q = norm(text)
    b = _brands()
    hit = b["exact"].get(q) or b["exact"].get(q.replace(" ", ""))
    line = _data("query_forms").get("line_he_any", {}).get(q) or _data("query_forms").get("line_he_any", {}).get(q.replace(" ", ""))
    if line and not any(r["latin"] == line for r in (hit or [])):
        return []                                  # "אייפון" is the iPhone line, never the brand Ippon
    if hit:                                        # one spelling, two brands ("בוס": Hugo Boss, Bose): all of them, the caller's vertical decides
        return [dict(r, how="alias") for r in sorted(hit, key=lambda r: -r["products"])][:3]
    if not q or not _HEB.search(q) or re.search("[a-z0-9]", q) or q in _data("query_forms").get("type_names", {}):
        return []
    cons, full = _key_he(q)
    found = []
    if len(cons) >= 4 or (len(cons) == 3 and len(q.replace(" ", "")) >= 5):
        found += b["sound"].get("c:" + cons, [])
    if len(full) >= 3:
        found += [r for r in b["sound"].get("f:" + full, []) if r not in found]
    out, seen = [], set()
    for r in sorted(found, key=lambda r: -r["products"]):
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(dict(r, how="sound"))
    return out[:3]


# ── 8. consumables: the model number is exact or the answer says so ──────────────────────────────────────────
def number_must_match(text: str = "", type_id: str | None = None, role: str | None = None) -> bool:
    """True when the query asks for a consumable / part by number: ink, toner, drum, filter, battery code, spare part."""
    d = _data("exact_number")
    if not d:
        return False
    if type_id in d["types"] or role in d["roles"]:
        return bool(model_numbers(text)) if text else True
    t = " " + norm(text) + " "
    return bool(model_numbers(text)) and any((" " + norm(w) + " ") in t or (" ל" + norm(w) + " ") in t for w in d["words"])


def model_numbers(text: str) -> list[str]:
    """The numbers / codes of a query that name a model: "דיו hp 62" -> ["62"], "סוללה cr2032" -> ["cr2032"]."""
    out = []
    for t in norm(text).split():
        if re.fullmatch(r"\d{2,6}[a-z]{0,3}", t) or (re.search(r"\d", t) and re.fullmatch(r"[a-z]{1,4}\d{1,5}[a-z]{0,3}", t)):
            out.append(t)
    return out


def exact_number_ok(query: str, title: str) -> bool:
    """Does the title carry every model number of the query? "62" is found in "62", "62XL", "HP62" — not in "GT52", "123", "620"."""
    suffixes = set(_data("exact_number").get("same_number_suffixes", []))
    toks = norm(title).split()
    flat_title = {flat(t) for t in toks}
    for n in model_numbers(query):
        ok = False
        for t in flat_title:
            if t == n:
                ok = True
            elif n.isdigit():
                m = re.fullmatch(r"([a-z]{0,3})(\d+)([a-z]*)", t)
                ok = bool(m and m.group(2) == n and (not m.group(3) or m.group(3) in suffixes) and len(m.group(1)) <= 2)
            if ok:
                break
        if not ok:
            return False
    return True



# ── 9. condition words ───────────────────────────────────────────────────────────────────────────────────────
def _conditions():
    if "cond" not in _cache:
        d = _data("condition_words")
        forms = sorted(((norm(f), c) for c, fs in d.get("conditions", {}).items() for f in fs), key=lambda x: -len(x[0]))
        _cache["cond"] = (forms, [norm(x) for x in d.get("not_in_title", [])])
    return _cache["cond"]


def parse_condition(query: str) -> tuple[str, str | None]:
    """("אייפון 15 יד שנייה") -> ("אייפון 15", "used"). Conditions: used, refurbished, open_box, display, new."""
    forms, _ = _conditions()
    t = " " + norm(query) + " "
    for f, c in forms:
        if " " + f + " " in t:
            return re.sub(r"\s+", " ", t.replace(" " + f + " ", " ")).strip(), c
    return norm(query), None


def title_condition(title: str) -> str | None:
    """The condition a title states ("… (יד שנייה)", "OPEN BOX", "*מוצר תצוגה"); None for a new product. "הוצאה מחודשת"
    (a reissued record) and "ריפוד מחודש" are not a condition."""
    forms, not_in = _conditions()
    t = " " + norm(title) + " "
    for x in not_in:
        t = t.replace(" " + x + " ", " ")
    for f, c in forms:
        if c != "new" and " " + f + " " in t:
            return c
    return None
