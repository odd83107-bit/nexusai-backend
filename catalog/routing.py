"""Which vertical answers a query (catalog/taxonomy/VERTICALS_SPEC.md, section 1).

    route(text, live) -> Route(vertical, also, word, rule)

`text` is the query after the usual cleaning (price words out). `live` lists the verticals that are open. The rules,
in order:

1. the whole text is a word of taxonomy/verticals/vertical_words.json -> its `default` if live, else the first live
   vertical of its `verticals`;
2. the text is that word plus a clarifying word -> that clarification's vertical ("קונסולה לכניסה" -> furniture);
3. the text is known to exactly one vertical (an entry or a type name of one dictionary only) -> that vertical;
4. otherwise no decision (vertical None): the caller asks every live catalogue, as before.

`also` are the other live verticals where the word means something too ("גם ב: רהיטים"). Fashion and sports are one
family: a word of either routes to whichever of the two is live. A missing or broken file means "no decision", never
an error. Standard library only.
"""
from __future__ import annotations

import json
import os

from . import taxo

_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxonomy", "verticals")
_FAMILY = {"fashion": ("fashion", "sports"), "sports": ("sports", "fashion")}
_PREFIXES = "להבו"

NAMES_HE = {"electronics": "חשמל ואלקטרוניקה", "fashion": "אופנה", "sports": "ספורט", "pharma": "פארם וטיפוח",
            "games": "משחקים וצעצועים", "furniture": "רהיטים", "music": "כלי נגינה", "books": "ספרים"}


class Route:
    __slots__ = ("vertical", "also", "word", "rule", "not_live")

    def __init__(self, vertical=None, also=(), word="", rule=0, not_live=()) -> None:
        self.vertical = vertical          # the vertical that answers, or None: no decision
        self.also = tuple(also)           # other live verticals where the word means something too
        self.word = word                  # the dictionary word that decided
        self.rule = rule                  # 1, 2, 3 as above; 0 = no decision
        self.not_live = tuple(not_live)   # verticals that would answer but are not open: "אין לנו כרגע"

    def __repr__(self) -> str:
        return "Route(%r, also=%r, word=%r, rule=%d, not_live=%r)" % (self.vertical, self.also, self.word, self.rule, self.not_live)


def _load():
    words: dict[str, dict] = {}
    known: dict[str, set] = {}            # a name -> the verticals whose dictionary has it
    try:
        with open(os.path.join(_HERE, "vertical_words.json"), encoding="utf-8") as fh:
            for e in json.load(fh).get("words", []):
                for w in [e.get("word", "")] + list(e.get("aliases", [])):
                    k = taxo.norm(w)
                    if k and isinstance(e.get("verticals"), list):
                        words.setdefault(k, e)
    except (OSError, ValueError, AttributeError, TypeError):
        words = {}
    try:
        for name in os.listdir(_HERE):
            if not (name.startswith("default_meanings_") and name.endswith(".json")):
                continue
            try:
                with open(os.path.join(_HERE, name), encoding="utf-8") as fh:
                    data = json.load(fh)
                vertical = data.get("vertical") or name[len("default_meanings_"):-5]
                names = []
                for e in data.get("entries", []):
                    names += [e.get("q", "")] + list(e.get("aliases", []))
                for t in data.get("types", []):
                    names += [t.get("name_he", "")] + list(t.get("names", []))
                names += list((data.get("simple_names") or {}).keys())
                for n in names:
                    k = taxo.norm(n) if isinstance(n, str) else ""
                    if k:
                        known.setdefault(k, set()).add(vertical)
            except (OSError, ValueError, AttributeError, TypeError):
                continue
    except OSError:
        pass
    return words, known


_WORDS, _KNOWN = _load()
ENABLED = bool(_WORDS or _KNOWN)
_BY_VERTICAL: dict[str, set] = {}
for _name, _verts in _KNOWN.items():
    for _v in _verts:
        _BY_VERTICAL.setdefault(_v, set()).add(_name)


def knows_name(word: str) -> bool:
    """A word that is a product type, entry word or synonym of any vertical's dictionary ("כיסא", "שמפו"), also with a
    one-letter Hebrew prefix. Such a word is what it is: it is not read as the sound of a foreign brand."""
    k = taxo.norm(word)
    return bool(k) and (k in _KNOWN or (len(k) > 3 and k[0] in "הלבומכש" and k[1:] in _KNOWN))


def names_of(vertical: str) -> set:
    """Every product-type name, entry word and synonym a vertical's dictionary knows (normalised)."""
    return _BY_VERTICAL.get(vertical, set())


def _live_of(vertical: str, live) -> str | None:
    """The live vertical that stands for `vertical`: itself, or its family's other member (fashion / sports)."""
    for v in _FAMILY.get(vertical, (vertical,)):
        if v in live:
            return v
    return None


def _clarified(entry: dict, rest: list[str]) -> str | None:
    text = " ".join(rest)
    best, hits = None, 0
    for c in entry.get("clarify", []) or []:
        n = 0
        for w in c.get("words", []) or []:
            k = taxo.norm(w)
            if not k:
                continue
            if " " in k:
                n += k in text
            else:
                n += any(r == k or (len(r) > 2 and r[0] in _PREFIXES and r[1:] == k) for r in rest)
        if n > hits and c.get("vertical"):
            best, hits = c["vertical"], n
    return best


def route(text: str, live, elsewhere=None, by_word=None) -> Route:
    """`elsewhere(text)` may name the verticals whose own engine knows the text (electronics dictionary, fashion types,
    a catalogue that matches it exactly): an iterable of vertical ids. It is asked only for rule 3. `by_word(word)` is
    the same for one word by the dictionaries alone: when the whole text is known to no vertical, the words that are
    known to exactly one vertical decide (rule 4: "כיסא איימס" is furniture, "גלקסי A56 256" electronics)."""
    live = tuple(live or ())
    words = taxo.norm(text or "").split()
    if not words:
        return Route()
    whole = " ".join(words)
    entry, rest, at = _WORDS.get(whole), [], whole
    if entry is None and len(words) > 1:                 # the word and something else: longest dictionary word first
        for size in range(len(words) - 1, 0, -1):
            for i in range(len(words) - size + 1):
                k = " ".join(words[i:i + size])
                if k in _WORDS:
                    entry, rest, at = _WORDS[k], words[:i] + words[i + size:], k
                    break
            if entry is not None:
                break
    if entry is not None:
        listed = [v for v in entry.get("verticals", []) if isinstance(v, str)]
        if rest:
            target = _clarified(entry, rest)
            if target is None:
                entry = None                             # other words, none of them clarifying: no decision by this word
            else:
                chosen = _live_of(target, live)
                others = [x for x in (_live_of(v, live) for v in listed) if x and x != chosen]
                if chosen:
                    return Route(chosen, dict.fromkeys(others), at, 2)
                return Route(None, dict.fromkeys(others), at, 2, (target,))
        if entry is not None:
            order = [entry.get("default")] + listed
            alive = list(dict.fromkeys(x for x in (_live_of(v, live) for v in order if isinstance(v, str)) if x))
            if alive:
                return Route(alive[0], alive[1:], at, 1)
            return Route(None, (), at, 1, [v for v in dict.fromkeys(order) if isinstance(v, str)])
    where = set(_KNOWN.get(whole, ()))
    if elsewhere is not None:
        try:
            where |= set(elsewhere(whole) or ())
        except Exception:                                # noqa: BLE001 — the other engines' opinion is optional
            pass
    families = {min(_FAMILY.get(v, (v,))) for v in where}
    if len(families) == 1:
        only = next(iter(where))
        chosen = _live_of(only, live)
        if chosen:
            return Route(chosen, (), whole, 3)
        return Route(None, (), whole, 3, (only,))
    if by_word is not None and len(words) > 1:
        votes: set = set()
        for w in words:
            if len(w) < 3 or any(c.isdigit() for c in w):
                continue
            try:
                votes |= set(_KNOWN.get(w, ())) | set(by_word(w) or ())
            except Exception:                            # noqa: BLE001
                continue
        if len({min(_FAMILY.get(v, (v,))) for v in votes}) == 1:
            only = next(iter(votes))
            chosen = _live_of(only, live)
            if chosen:
                return Route(chosen, (), whole, 4)
            return Route(None, (), whole, 4, (only,))
    return Route()
