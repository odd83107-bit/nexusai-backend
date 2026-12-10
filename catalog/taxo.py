"""Read-only view of `catalog/taxonomy/` for the search: product types, brand lines, and query words that are not products.

The three JSON files belong to the taxonomy work and are never written here. If they are missing or broken the
tables below are simply empty and `index.py` falls back to its own short lists, so the search never depends on them
to run. Names are compared after `norm()` — the same normalisation the taxonomy's own check uses.
"""
from __future__ import annotations

import json
import os
import re

_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxonomy")
_QUOTES = re.compile("[\"'׳״`’‘]")
_NOT_NAME = re.compile(r"[^a-z0-9א-ת.+&]+")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", _NOT_NAME.sub(" ", _QUOTES.sub("", (text or "").lower()))).strip()


def _load(name: str) -> dict:
    try:
        with open(os.path.join(_HERE, name + ".json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_T, _B, _Q = _load("types"), _load("brands"), _load("query_words")

# type id -> its vertical, Hebrew name, and the first words of what counts as an accessory of it
TYPES: dict[str, dict] = {}
NAME_TO_TYPE: dict[str, str] = {}                       # normalised name or misspelling -> type id
GENERIC_ACCESSORY = frozenset(w for w in (norm(x) for x in _T.get("generic_accessory_words", [])) if w and " " not in w)
for _vertical in _T.get("verticals", []):
    for _group in _vertical.get("groups", []):
        for _type in _group.get("types", []):
            first_words = {norm(w).split(" ")[0] for w in _type.get("accessory_words", []) if norm(w)}
            TYPES[_type["id"]] = {"vertical": _vertical.get("id", ""), "name_he": _type.get("name_he", ""),
                                  "accessory": frozenset(first_words), "parent": _type.get("parent"),
                                  "nearest": frozenset(_type.get("nearest", []))}
            for _name in list(_type.get("names", [])) + list(_type.get("misspellings", [])):
                NAME_TO_TYPE.setdefault(norm(_name), _type["id"])
for _word in _T.get("ambiguous_words", []):             # a word several types share answers as its default type
    if _word.get("default") in TYPES:
        NAME_TO_TYPE[norm(_word.get("word", ""))] = _word["default"]
NAME_TO_TYPE.pop("", None)
_LONGEST_TYPE_NAME = max((n.count(" ") + 1 for n in NAME_TO_TYPE), default=1)
APPAREL_VERTICALS = ("fashion", "sports")

# brand lines ("iphone", "air force 1"): the line's names (one or two words), its brand and its product type
LINES: dict[str, dict] = {}
FORM_TO_LINE: dict[str, str] = {}
BRAND_NAMES: dict[str, tuple] = {}                      # brand id -> its spellings, Latin and Hebrew
for _brand in _B.get("brands", []):
    names = tuple(n for n in (norm(x) for x in list(_brand.get("latin", [])) + list(_brand.get("he", []))) if n)
    BRAND_NAMES[_brand["id"]] = names
    for _line in _brand.get("lines", []):
        forms = tuple(f for f in (norm(x) for x in _line.get("names", [])) if f and f.count(" ") <= 1)
        if not forms:
            continue
        key = _brand["id"] + ":" + _line["id"]
        LINES[key] = {"forms": forms, "brand": _brand["id"], "type": _line.get("type") or "",
                      "needs_brand": bool(_line.get("needs_brand")), "brand_names": names,
                      "verticals": tuple(_brand.get("verticals", []))}
        for form in forms:
            FORM_TO_LINE.setdefault(form, key)


def same_kind(a: str, b: str) -> bool:
    """Two type ids that may name one product: the same type, parent and child, or types the map lists as each
    other's nearest ("תנור" and "תנור משולב", "מכונת כביסה" and "מכונת כביסה ומייבש")."""
    if a == b:
        return True
    ta, tb = TYPES.get(a, {}), TYPES.get(b, {})
    return ta.get("parent") == b or tb.get("parent") == a or b in ta.get("nearest", ()) or a in tb.get("nearest", ())


BRAND_WORDS = frozenset(n for names in BRAND_NAMES.values() for n in names if " " not in n and len(n) >= 4)


def accessory_words(line: str) -> frozenset:
    """Words that mark an accessory of the product a line belongs to: its type's own, plus the generic ones."""
    kind = TYPES.get(LINES.get(line, {}).get("type", ""), {})
    return GENERIC_ACCESSORY | kind.get("accessory", frozenset())


def line_in(words: list[str]) -> str | None:
    """The brand line a list of words names ("אייפון", "air force"), or None. A line whose name is an ordinary word
    counts only together with its brand."""
    for size in (2, 1):
        for i in range(len(words) - size + 1):
            line = FORM_TO_LINE.get(" ".join(words[i:i + size]))
            if line and (not LINES[line]["needs_brand"] or any(n in words for n in LINES[line]["brand_names"])):
                return line
    return None


def type_of(query: str) -> str | None:
    """The product type a query names. The longest name wins, whether it is a type's ("תיק גב" before "תיק") or a
    brand line's ("אייר פורס" is the sneaker, although "פורס" alone is a slicer); between equals, the type's name."""
    words = norm(query).split(" ")
    for size in range(min(max(_LONGEST_TYPE_NAME, 2), len(words)), 0, -1):
        for i in range(len(words) - size + 1):
            name = " ".join(words[i:i + size])
            kind = NAME_TO_TYPE.get(name)
            if kind:
                return kind
            line = FORM_TO_LINE.get(name)
            if line and LINES[line]["type"] and (not LINES[line]["needs_brand"] or any(n in words for n in LINES[line]["brand_names"])):
                return LINES[line]["type"]
    return None


# query words that are not product words. Only the actions that mean "do not require it in a title".
_DROP = {"ignore", "sort_cheapest", "sort_expensive", "prefer_quality", "prefer_newest", "question", "store_name"}
_forms = [norm(f) for e in _Q.get("entries", []) if e.get("action") in _DROP for f in e.get("forms", [])]
IGNORED_WORDS = frozenset(f for f in _forms if f and " " not in f and not f.isdigit() and f not in NAME_TO_TYPE
                          and f not in FORM_TO_LINE)
_phrases = sorted({f for f in _forms if " " in f and f not in NAME_TO_TYPE and f not in FORM_TO_LINE}, key=len, reverse=True)
IGNORED_PHRASES = re.compile(r"(?<![a-zא-ת0-9])(?:" + "|".join(re.escape(p) for p in _phrases) + r")(?![a-zא-ת0-9])") if _phrases else None
_CURRENCY = r"\s*(שקלים|שקל|ש\"ח|ש״ח|שח|₪|nis|ils)?"
PRICE_MAX = re.compile(r"(?:עד|מתחת ל|פחות מ|לא יותר מ|בתקציב של|תקציב של|מקסימום|under|below|less than|up to|max)\s*-?\s*(\d[\d,]*)" + _CURRENCY,
                       re.IGNORECASE)
PRICE_MIN = re.compile(r"(?:מעל|יותר מ|החל מ|מינימום|over|above|more than)\s*-?\s*(\d[\d,]*)" + _CURRENCY, re.IGNORECASE)
