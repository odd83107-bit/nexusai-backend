"""The engine's door to taxonomy/query_forms.py (the dictionary session's "other ways to read what the shopper typed").

query_forms.py is a script-like module in a data folder, so it is loaded by path. Every function here returns an empty
answer (None, [], False, the text unchanged) when the file is missing, broken, or raises: the engine then works as if
this layer did not exist. Standard library only.
"""
from __future__ import annotations

import importlib.util
import os

_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxonomy")
_qf = None
try:
    _spec = importlib.util.spec_from_file_location("catalog_taxonomy_query_forms", os.path.join(_HERE, "query_forms.py"))
    _qf = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_qf)
    _qf.keyboard_swap("nerr")                            # a call that must work, or the layer is off
    _qf.parse_budget("מקרר עד 3000")
except Exception:                                        # noqa: BLE001 — never a reason to stop a load
    _qf = None

ENABLED = _qf is not None


def _call(name: str, default, *args):
    if _qf is None:
        return default
    try:
        out = getattr(_qf, name)(*args)
        return default if out is None else out
    except Exception:                                    # noqa: BLE001
        return default


def budget(query: str) -> tuple[str, tuple[float, float] | None]:
    """(the query without its price words, (lowest, highest) or None)."""
    text, limits = _call("parse_budget", (query, {}), query)
    if not limits:
        return query, None
    low, high = float(limits.get("min", 0.0) or 0.0), float(limits.get("max", float("inf")) or float("inf"))
    return text, ((low, high) if (low, high) != (0.0, float("inf")) else None)


def keyboard(query: str) -> str | None:
    """The text as typed with the keyboard on the other language ("nerr" -> "מקרר"), or None."""
    return _call("keyboard_swap", None, query)


def singular(word: str) -> str | None:
    return _call("singular", None, word)


def synonym_forms(word: str) -> list[str]:
    group = _call("synonyms", None, word)
    return [f for f in (group or {}).get("forms", []) if f] if isinstance(group, dict) else []


def latin_forms(query: str) -> list[str]:
    """A model or a letter-name written in Hebrew, as the Latin forms a title would carry ("אקס אם 6" -> "xm6")."""
    return list(_call("hebrew_to_latin", [], query))


def spacing_forms(query: str) -> list[str]:
    return list(_call("spacing_forms", [], query))


def standard_marks(word: str) -> list[str]:
    """Title words that mark a kind the bare word does not mean ("מקרר" -> קוביה, מיני, משרדי …), [] when none."""
    s = _call("standard", None, word)
    return [str(x) for x in (s or {}).get("by_name_only_title_words", [])] if isinstance(s, dict) else []


def brand_of(text: str) -> list[dict]:
    """The brand(s) the whole text is a spelling of: [{"id", "latin", "products", "how"}], best first."""
    return list(_call("resolve_brand", [], text))


_SPELLINGS: dict | None = None


def brand_spellings(word: str) -> list[str]:
    """Every spelling of the brand whose spellings include `word` (brand_aliases.json): "pampers" -> ["pampers",
    "פמפרס", …]. [] when the word is no listed spelling."""
    global _SPELLINGS
    if _SPELLINGS is None:
        _SPELLINGS = {}
        try:
            import json
            with open(os.path.join(_HERE, "brand_aliases.json"), encoding="utf-8") as fh:
                for b in json.load(fh).get("brands", []):
                    forms = [f.lower() for f in list(b.get("latin", [])) + list(b.get("he", [])) if isinstance(f, str) and f]
                    for f in forms + [m.lower() for m in b.get("misspellings", []) if isinstance(m, str)]:
                        _SPELLINGS.setdefault(f, forms)
        except Exception:                                # noqa: BLE001
            _SPELLINGS = {}
    return list(_SPELLINGS.get((word or "").lower().strip(), []))


def numbers_must_match(text: str) -> bool:
    return bool(_call("number_must_match", False, text))


def model_numbers(text: str) -> list[str]:
    return list(_call("model_numbers", [], text))


def number_ok(query: str, title: str) -> bool:
    return bool(_call("exact_number_ok", True, query, title))
