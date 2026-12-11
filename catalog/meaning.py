"""What a shopper means by a short query, and what kind of product a title is.

Reads `catalog/taxonomy/` (types.json, types_extra.json, brands.json, default_meanings.json) and nothing else. If any
file is missing or malformed, `ENABLED` is False and `index.py` searches the way it did before: this module can never
stop a catalogue from loading or a search from answering.

Two jobs, both described in `catalog/taxonomy/ENGINE_SPEC.md`:

  * `Typer.classify(title, price)` -> (type id or None, "product" | "accessory" | "none"). Run once per product when the
    index is built. It follows the rules of the taxonomy's reference classifier (taxonomy/title_type.py, README section B)
    — the control `tests/bare_queries.py` reads titles with that classifier — but looks words up in a dictionary
    instead of running one regular expression of 5,000 names over every title.
  * `resolve(words)` -> Meaning or None: a bare word ("תנור"), a clarified phrase ("תנור חימום"), a brand ("סמסונג"), a
    brand line ("אייפון") or a type name ("מקרר אינטגרלי"), with the types to show first, the types that may follow,
    and the types that must come last.
"""
from __future__ import annotations

import json
import os
import re

from . import taxo

_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxonomy")
ENABLED = False

_PREFIXES = ("ול", "וה", "לה", "ל", "ב", "ה", "ו")                   # same order as the reference classifier's pattern
_FOR_PREFIXES = ("ל", "ול", "לה")
_FOR = re.compile(r"(עבור|תואם|תואמת|מתאים|מתאימה|compatible|for)\s*$")
_NOT_ACC_AFTER = re.compile(r"(כולל|עם|ללא|בלי|with|without|including|incl|\+)\s*$")
_NOT_THE_PRODUCT = re.compile(r"(מחיר למטר|לפי מטר|כבל פנדל|כבל פיקוד|כבל פלדה|גריל אלומיניום|רשת נגד חרקים|טאבלט ציור|לוח ציור|^החלפת |^השכרת |^שירות |^התקנת )")
_LATIN_TRAIL = re.compile(r"(?<![a-z])(case|cases|cover|protector|glass|strap|band|cable|charger|adapter|sleeve|folio|keyboard|pencil|wallet|stand|holder|mount|skin|film|bumper|dock|hub|shell|backcover)(?![a-z])")
_HEBREW = re.compile("[א-ת]")
_GLUE = re.compile(r"\.(?=\s|$)|\s{2,}")


def _json(name: str) -> dict:
    try:
        with open(os.path.join(_HERE, name), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class Meaning:
    """The reading of one query. `expect` are shown first, `also_ok` after them, `forbid` last; `accessory_ok` types
    (OtterBox …) count their accessories as products."""
    __slots__ = ("kind", "entry", "expect", "also_ok", "forbid", "name_he", "brand", "main_types", "accessory_brand",
                 "clarified", "whole", "other_words", "rest")

    def __init__(self, kind: str, expect=(), also_ok=(), forbid=(), name_he: str = "", entry: str = "", brand: str = "",
                 main_types=(), accessory_brand: bool = False, clarified: bool = False, whole: bool = False) -> None:
        self.kind, self.entry, self.expect, self.also_ok, self.forbid = kind, entry, tuple(expect), tuple(also_ok), tuple(forbid)
        self.name_he, self.brand, self.main_types = name_he, brand, tuple(main_types)
        self.accessory_brand, self.clarified = accessory_brand, clarified
        self.whole = whole                               # the meaning accounts for every word of the query
        self.other_words: tuple = ()                     # words that would have switched the entry to another type
        self.rest: tuple = ()                            # the query's words that the meaning does not account for


class _Names:
    """Names of types by their words: a dictionary lookup per title word instead of a pattern over the whole title."""

    def __init__(self, names: dict[str, list[str]]) -> None:
        self.names = names
        self.longest = max((n.count(" ") + 1 for n in names), default=1)

    def find(self, tokens: list[str]) -> list[tuple[int, int, str, str]]:
        """Every match, left to right and not overlapping: (first token, after the last token, prefix, name). A Hebrew
        one-letter prefix on the first word is looked through ("למקרר" is "מקרר" with the prefix "ל")."""
        found = []
        names, longest = self.names, self.longest
        i, n = 0, len(tokens)
        while i < n:
            token = tokens[i]
            options = []
            if len(token) > 2 and "א" <= token[0] <= "ת":
                options = [(p, token[len(p):]) for p in _PREFIXES if token.startswith(p) and len(token) > len(p)
                           and "א" <= token[len(p)] <= "ת"]
            options.append(("", token))
            hit = None
            for prefix, first in options:
                for size in range(min(longest, n - i), 0, -1):
                    name = first if size == 1 else first + " " + " ".join(tokens[i + 1:i + size])
                    if name in names:
                        hit = (i, i + size, prefix, name)
                        break
                if hit:
                    break
            if hit:
                found.append(hit)
                i = hit[1]
            else:
                i += 1
        return found


class Typer:
    """A title's product type and whether it is the product itself or an accessory / part of one."""

    def __init__(self) -> None:
        base = _json("types.json")
        self.types: dict[str, dict] = {}
        for filename in ("types.json", "types_extra.json"):
            data = base if filename == "types.json" else _json(filename)
            for vertical in data.get("verticals", []):
                if vertical.get("id") != "electronics":
                    continue
                for group in vertical.get("groups", []):
                    for t in group.get("types", []):
                        self.types[t["id"]] = t
        self.generic = {taxo.norm(w) for w in base.get("generic_accessory_words", [])}
        self.default_of = {taxo.norm(a["word"]): a["default"] for a in base.get("ambiguous_words", [])}
        names: dict[str, list[str]] = {}
        for tid, t in self.types.items():
            for n in list(t.get("names", [])) + list(t.get("misspellings", [])):
                k = taxo.norm(n)
                if k and tid not in names.setdefault(k, []):
                    names[k].append(tid)
        self.line_names: set[str] = set()                                # names that are a brand's line, not a type's own name
        for brand in _json("brands.json").get("brands", []):              # brand lines: "iphone" is a smartphone
            for line in brand.get("lines", []):
                tid = line.get("type")
                if tid in self.types and not line.get("needs_brand"):
                    for n in line.get("names", []):
                        k = taxo.norm(n)
                        if k and len(k) > 2 and k not in names:
                            names[k] = [tid]
                            self.line_names.add(k)
        self.index = _Names(names)
        self.acc_words = {tid: {taxo.norm(w) for w in t.get("accessory_words", [])} for tid, t in self.types.items()}
        self.ids = sorted(self.types)                                    # a type's number in the index's arrays: ids.index + 1
        self.number = {tid: i + 1 for i, tid in enumerate(self.ids)}
        self.accessory_like = frozenset(tid for tid, t in self.types.items() if t.get("accessory_for"))
        self.low = {tid: (t.get("price_range") or {}).get("low") or 0 for tid, t in self.types.items()}
        self.lead, self.next = (), ""
        self.ref = None
        try:                                                             # taxonomy/title_type.py is a script, not a package module
            import importlib.util
            spec = importlib.util.spec_from_file_location("catalog_taxonomy_title_type", os.path.join(_HERE, "title_type.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            ref = module.Classifier()
            ref.classify("מקרר 500 ליטר", 3000.0)
            self.ref = ref
        except Exception:                                                # noqa: BLE001 — missing or broken: this file's own rules
            self.ref = None

    def resolve(self, name: str) -> str:
        ids = self.index.names[name]
        if len(ids) == 1:
            return ids[0]
        d = self.default_of.get(name)
        return d if d in ids else ids[0]

    def classify(self, title: str, price: float = 0.0) -> tuple[str | None, str]:
        """The taxonomy's own classifier (taxonomy/title_type.py) when it is there, so that the engine and the
        controls read a title the same way; this file's copy of its rules otherwise."""
        ref = self.ref
        if ref is None:
            return self._classify_own(title, price)
        self.lead, self.next = (), ""
        tid, role = ref.classify(title, price)
        if tid not in self.types:
            return None, "none"
        if role == "product":                                          # where the type's name stands: for doubtful()
            tokens = _GLUE.sub(" ", taxo.norm(title).replace("+", " + ").replace("&", " & ")).split()
            for first, after, _, name in self.index.find(tokens):
                if tid in self.index.names[name]:
                    self.lead = tokens[:first]
                    self.next = tokens[after] if after < len(tokens) and not self.types[tid].get("accessory_for") else ""
                    break
        return tid, role

    def _classify_own(self, title: str, price: float = 0.0) -> tuple[str | None, str]:
        t = taxo.norm(title)
        if _NOT_THE_PRODUCT.search(t):
            return None, "none"
        t = _GLUE.sub(" ", t.replace("+", " + ").replace("&", " & "))       # "מטען+כבל": two words; "Mic." is "mic"
        tokens = t.split()
        ms = self.index.find(tokens)
        if not ms:
            return None, "none"
        first, after_first, prefix0, name0 = ms[0]
        tid = self.resolve(name0)
        typ = self.types[tid]
        before = " ".join(tokens[:first]) + (" " if first else "")
        btoks = tokens[:first]
        self.lead = btoks                                              # read by doubtful() right after this call
        self.next = tokens[after_first] if after_first < len(tokens) and not typ.get("accessory_for") else ""
        accw = self.acc_words[tid]
        if prefix0 in _FOR_PREFIXES or _FOR.search(before):
            return tid, "accessory"
        if any(w in self.generic or w in accw for w in btoks) or any(w in before for w in accw if " " in w):
            return tid, "accessory"
        if typ.get("accessory_for"):
            return tid, "product"
        for _, _, prefix, name in ms[1:]:                              # "מסך מגע למחשב נייד": a part, said by the device it is for
            if prefix in _FOR_PREFIXES:
                other = self.resolve(name)
                if other != tid and tid not in self.types[other].get("nearest", []):
                    return tid, "accessory"
        low = self.low.get(tid, 0)
        if name0 in self.generic and len(ms) > 1:                      # "כבל למטען"
            for _, _, prefix, name in ms[1:]:
                if prefix in _FOR_PREFIXES:
                    return self.resolve(name), "accessory"
        if low and price:
            for _, _, _, name in ms[1:]:                               # "מגן מסך לאייפון": a cheap item naming another type later
                other = self.resolve(name)
                if tid in self.types[other].get("accessory_for", []):
                    return other, "accessory"
            after = " ".join(tokens[after_first:])
            mt = _LATIN_TRAIL.search(after)
            if mt and not _NOT_ACC_AFTER.search(after[:mt.start()]) and price < low * 0.5:
                return tid, "accessory"
            if not _HEBREW.search(t) and price < low * 0.25:           # a Latin-only title far under the type's floor
                return tid, "accessory"
        return tid, "product"


class _Dictionary:
    """default_meanings.json read once: entries by word, brands by name, lines by name, synonyms, type names."""

    def __init__(self, typer: Typer) -> None:
        data = _json("default_meanings.json")
        self.entries: dict[str, dict] = {}
        for e in data.get("entries", []):
            for q in [e.get("q", "")] + list(e.get("aliases", [])):
                k = taxo.norm(q)
                if k:
                    self.entries.setdefault(k, e)
        self.entry_words = sorted({k for k in self.entries}, key=lambda k: -len(k))
        self.brands: dict[str, dict] = {}
        for b in data.get("brand_entries", []):
            for n in b.get("names", []):
                k = taxo.norm(n)
                if k:
                    self.brands.setdefault(k, b)
        for b in _json("brands.json").get("brands", []):                # misspelt and Hebrew spellings resolve to the same brand
            entry = next((self.brands[taxo.norm(n)] for n in list(b.get("latin", [])) + list(b.get("he", [])) if taxo.norm(n) in self.brands), None)
            if entry:
                for n in list(b.get("latin", [])) + list(b.get("he", [])) + list(b.get("misspellings", [])):
                    k = taxo.norm(n)
                    if k and k not in self.brands and " " not in k:
                        self.brands[k] = entry
        self.lines: dict[str, dict] = {}
        for ln in data.get("line_entries", []):
            for n in ln.get("names", []):
                k = taxo.norm(n)
                if k:
                    self.lines.setdefault(k, ln)
        self.synonyms: dict[str, str] = {}
        for word, target in (data.get("synonyms") or {}).items():
            t = typer.types.get(target)
            self.synonyms[taxo.norm(word)] = taxo.norm(t["name_he"]) if t and t.get("name_he") else taxo.norm(target)
        self.thin = set(data.get("thin_types") or [])
        self.type_names: dict[str, str] = {}
        for name, ids in typer.index.names.items():
            if name not in typer.line_names:                             # "airpods pro" asks for that product, not for headphones
                self.type_names[name] = typer.resolve(name)
        for tid, names in (data.get("name_additions") or {}).items():
            for n in names:
                self.type_names.setdefault(taxo.norm(n), tid)


TYPER: Typer | None = None
_DICT: _Dictionary | None = None
try:
    if os.path.exists(os.path.join(_HERE, "types.json")):
        TYPER = Typer()
        _DICT = _Dictionary(TYPER)
        ENABLED = bool(TYPER.types) and bool(_DICT.entries)
except Exception:                                                        # noqa: BLE001 — never a reason to stop a load
    TYPER, _DICT, ENABLED = None, None, False


def type_name(tid: str) -> str:
    t = TYPER.types.get(tid) if TYPER else None
    return (t or {}).get("name_he", "") or ""


def synonyms(words: list[str]) -> list[str]:
    """Words the catalogue writes another way ("מחולל" is a power station, "מיבש" is "מייבש"), before searching."""
    if not ENABLED:
        return words
    out: list[str] = []
    for w in words:
        out.extend(_DICT.synonyms.get(w, w).split(" "))
    return out


def _without_prefix(word: str) -> str:
    # only the article: "לטלפון" is something for a phone, not a phone, and "מסיר" is not a "סיר"
    if len(word) > 3 and word[0] == "ה" and word[1:] in _DICT.entries:
        return word[1:]
    return word


def resolve(words: list[str]) -> Meaning | None:
    """The meaning of a query made of `words` (already cleaned of price, sort and filler words), or None."""
    if not ENABLED or not words:
        return None
    d, typer = _DICT, TYPER
    words = [_without_prefix(w) for w in words]
    text = " ".join(words)
    entry = d.entries.get(text)
    rest: list[str] = []
    if entry is None:
        if text in d.brands:
            b = d.brands[text]
            main = [m["type"] for m in b.get("main_types", []) if m.get("type") in typer.types]
            return Meaning("brand", entry=b.get("brand", ""), brand=b.get("brand", ""), main_types=main,
                           accessory_brand=bool(b.get("accessory_brand")))
        if text in d.lines:
            ln = d.lines[text]
            expect = [t for t in ln.get("expect", []) if t in typer.types]
            if expect:
                return Meaning("line", expect=expect, name_he=type_name(expect[0]), entry=ln.get("line", ""))
        tid = d.type_names.get(text)                                      # a type's own name, as written: "מסך מחשב"
        if tid and tid in typer.types:
            return _type_meaning(tid)
        # an entry's word and other words: a clarifying word switches it, anything else is left to the text search.
        # Of several entries in one query, the one whose clarifying words the rest matches; then the earlier one.
        best_key = None
        for k in d.entry_words:
            parts = k.split(" ")
            for i in range(len(words) - len(parts) + 1):
                if words[i:i + len(parts)] == parts:
                    others = words[:i] + words[i + len(parts):]
                    key = (max((_clarify_hits(c, others) for c in d.entries[k].get("clarify", [])), default=0), len(parts), -i)
                    if best_key is None or key > best_key:
                        best_key, entry, rest = key, d.entries[k], others
                    break
    if entry is not None:
        expect = [t for t in entry.get("expect", []) if t in typer.types]
        also = [t for t in entry.get("also_ok", []) if t in typer.types]
        forbid = [t for t in entry.get("forbid_lead", []) if t in typer.types]
        if rest:
            best, hit = None, 0
            for c in entry.get("clarify", []):
                n = _clarify_hits(c, rest)
                if n > hit:
                    best, hit = c, n
            if best is None:
                pass
            else:
                swapped = [t for t in best.get("expect", []) if t in typer.types]
                if swapped:
                    forbid = list(dict.fromkeys(forbid + expect))
                    expect, also = swapped, []
                    return Meaning("clarified", expect=expect, also_ok=also, forbid=[f for f in forbid if f not in expect],
                                   name_he=type_name(expect[0]), entry=entry.get("id", ""), clarified=True,
                                   whole=hit >= len(rest))
        if expect:
            m = Meaning(entry.get("kind", "ambiguous"), expect=expect, also_ok=also, forbid=forbid,
                        name_he=type_name(expect[0]), entry=entry.get("id", ""), whole=not rest)
            m.rest = tuple(rest)
            # "תנור" is a cooking oven: a title that says "הלוגן" or "חימום" is probably the other reading
            m.other_words = tuple(sorted({taxo.norm(w) for c in entry.get("clarify", []) if not set(c.get("expect", [])) & set(expect)
                                          for w in c.get("words", []) if " " not in w} | set(_OTHER_READING.get(entry.get("id", ""), ()))))
            return m
        return None
    tid = d.type_names.get(text)                                          # a type's own name, as written
    if tid and tid in typer.types:
        return _type_meaning(tid)
    return None


# Words that make a title the entry's other reading, until the dictionary's own clarify lists have them (reported to
# the query-meaning session on 2026-12-10): "מקרר מעבד" is a CPU cooler, not a refrigerator.
_OTHER_READING = {"w_מסך": ("pin", "30pin", "40pin", "edp", "lvds", "פאנל", "מפירוק", "להחלפה", "החלפה", "חלופי", "lcd+מגע", "מכלול"),
                  "w_מקרר": ("מעבד", "מעבדים", "cpu", "מעבדי", "מארז", "corsair", "noctua", "antec", "jonsbo", "deepcool", "nzxt",
                             "argb", "rgb", "lga1700", "lga1200", "am4", "am5", "socket", "radiator", "אינסולין")}


def _type_meaning(tid: str) -> Meaning:
    t = TYPER.types[tid]
    return Meaning("type", expect=[tid], also_ok=[x for x in t.get("nearest", []) if x in TYPER.types],
                   name_he=type_name(tid), entry="type_" + tid, whole=True)


def _clarify_hits(clarify: dict, rest: list[str]) -> int:
    """How many of the query's other words are this clarification's words ("לרכב" counts as "רכב")."""
    cw = {taxo.norm(w) for w in clarify.get("words", [])}
    n = 0
    for w in rest:
        if w in cw or (len(w) > 2 and w[0] in "הלבומכשו" and w[1:] in cw):
            n += 1
    text = " ".join(rest)
    return n + sum(1 for w in cw if " " in w and w in text)


_LEAD_OK = frozenset("מבצע חדש חדשה דגם מקורי מקורית יבואן רשמי מכשיר".split())


def doubtful() -> int:
    """After TYPER.classify() said "product": 1 when a Hebrew word that is not a brand stands before the type's
    name ("דלת מייבש כביסה", "גלגל … פלטה") — the title's own noun is something else; 2 when the name is followed
    by what it is for ("פלטה לראש", "פלטה לקופסא") — often a part by that name. Neither is ever a top pick."""
    for w in getattr(TYPER, "lead", ()) or ():
        if "א" <= w[0] <= "ת" and w not in _LEAD_OK and w not in _DICT.brands:
            return 1
    nxt = getattr(TYPER, "next", "")
    if len(nxt) > 2 and nxt[0] == "ל" and "א" <= nxt[1] <= "ת":
        return 2
    return 0


def brands_of(title: str, brand_field: str | None = None) -> list[str]:
    """The ids of the brands (default_meanings.json `brand_entries`) that a product's title or brand field names."""
    if not ENABLED:
        return []
    tokens = taxo.norm((title or "") + " " + (brand_field or "")).split()
    out: list[str] = []
    for gram in set(tokens) | {a + " " + b for a, b in zip(tokens, tokens[1:])}:
        entry = _DICT.brands.get(gram)
        if entry and entry.get("brand") and entry["brand"] not in out:
            out.append(entry["brand"])
    return out


def cheap_for_type(tid: str | None, price: float) -> bool:
    """A product priced under 40% of its type's usual floor (a ₪19 "phone", a ₪1 steel cable)."""
    low = TYPER.low.get(tid or "", 0) if TYPER else 0
    return bool(low) and price < low * 0.4
