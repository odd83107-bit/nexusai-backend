"""Reads a product title and says which product type of `types.json` it is, and whether it is the product itself or an
accessory / part of one. Used by `tests/bare_queries.py` and by the tools that built `default_meanings.json`.
It is deliberately simple (the taxonomy README, section B, describes the same rules) and never used at search time.

    from catalog.taxonomy.title_type import Classifier
    c = Classifier()
    c.classify("תנור בנוי אלקטרה 70 ליטר", 2400)   ->  ("oven", "product")
    c.classify("מדף למקרר", 30)                    ->  ("refrigerator", "accessory")
"""
from __future__ import annotations

import json
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_QUOTES = re.compile("[\"'׳״`’‘]")
_NOT_NAME = re.compile(r"[^a-z0-9א-ת.+&]+")
_FOR = re.compile(r"(עבור|תואם|תואמת|מתאים|מתאימה|compatible|for)\s*$")
_NOT_ACC_AFTER = re.compile(r"(כולל|עם|ללא|בלי|with|without|including|incl|\+)\s*$")
# things sold under a product's name that are not that product: electrical wire by the metre, ventilation grilles,
# toy writing pads, "service" listings (repair, rental, installation)
_NOT_THE_PRODUCT = re.compile(r"(מחיר למטר|לפי מטר|כבל פנדל|כבל פיקוד|כבל פלדה|גריל אלומיניום|רשת נגד חרקים|טאבלט ציור|לוח ציור|^החלפת |^השכרת |^שירות |^התקנת )")
_LATIN_TRAIL = re.compile(r"(?<![a-z])(case|cases|cover|protector|glass|strap|band|cable|charger|adapter|sleeve|folio|keyboard|pencil|wallet|stand|holder|mount|skin|film|bumper|dock|hub|shell|backcover)(?![a-z])")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", _NOT_NAME.sub(" ", _QUOTES.sub("", (text or "").lower()))).strip()


def load_types(extra: bool = True) -> dict:
    """type id -> its record from types.json (plus types_extra.json when present), with `vertical` added."""
    out = {}
    files = ["types.json"] + (["types_extra.json"] if extra else [])
    for name in files:
        path = os.path.join(_HERE, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for vertical in data.get("verticals", []):
            for group in vertical.get("groups", []):
                for t in group.get("types", []):
                    t = dict(t)
                    t["vertical"] = vertical.get("id", "")
                    t["group"] = group.get("id", "")
                    out[t["id"]] = t
    return out


class Classifier:
    def __init__(self, verticals=("electronics",)):
        with open(os.path.join(_HERE, "types.json"), encoding="utf-8") as fh:
            base = json.load(fh)
        self.types = {k: v for k, v in load_types().items() if v["vertical"] in verticals}
        self.generic = {norm(w) for w in base.get("generic_accessory_words", [])}
        self.default_of = {norm(a["word"]): a["default"] for a in base.get("ambiguous_words", [])}
        names: dict[str, list[str]] = {}
        for tid, t in self.types.items():
            for n in list(t.get("names", [])) + list(t.get("misspellings", [])):
                k = norm(n)
                if k and tid not in names.setdefault(k, []):
                    names[k].append(tid)
        with open(os.path.join(_HERE, "brands.json"), encoding="utf-8") as fh:        # brand lines: "iphone" is a smartphone
            for brand in json.load(fh).get("brands", []):
                for line in brand.get("lines", []):
                    tid = line.get("type")
                    if tid in self.types and not line.get("needs_brand"):
                        for n in line.get("names", []):
                            k = norm(n)
                            if k and len(k) > 2 and k not in names:
                                names[k] = [tid]
        self.names = names
        alts = sorted(names, key=lambda s: (-len(s), s))
        self._rx = re.compile(r"(?<![a-z0-9א-ת])(?:(ול|וה|לה|ל|ב|ה|ו)(?=[א-ת]))?(" + "|".join(re.escape(a) for a in alts) + r")(?![a-z0-9א-ת])")
        self.acc_words = {tid: {norm(w) for w in t.get("accessory_words", [])} for tid, t in self.types.items()}

    def resolve(self, name: str) -> str:
        ids = self.names[name]
        if len(ids) == 1:
            return ids[0]
        d = self.default_of.get(name)
        return d if d in ids else ids[0]

    def classify(self, title: str, price: float = 0.0) -> tuple[str | None, str]:
        t = norm(title)
        if _NOT_THE_PRODUCT.search(t):
            return None, "none"
        ms = list(self._rx.finditer(t))
        if not ms:
            return None, "none"
        m0 = ms[0]
        tid = self.resolve(m0.group(2))
        typ = self.types[tid]
        before = t[:m0.start()]
        btoks = before.split()
        accw = self.acc_words[tid]
        if m0.group(1) in ("ל", "ול", "לה") or _FOR.search(before):
            return tid, "accessory"
        if any(w in self.generic or w in accw for w in btoks) or any(w in before for w in accw if " " in w):
            return tid, "accessory"
        if typ.get("accessory_for"):
            return tid, "product"
        for m in ms[1:]:                                          # "מסך מגע למחשב נייד": a part, said by the device it is for
            if m.group(1) in ("ל", "ול", "לה") and self.resolve(m.group(2)) != tid and tid not in self.types[self.resolve(m.group(2))].get("nearest", []):
                return tid, "accessory"
        low = (typ.get("price_range") or {}).get("low") or 0
        if m0.group(2) in self.generic and len(ms) > 1:           # "כבל למטען"
            for m in ms[1:]:
                if m.group(1) in ("ל", "ול", "לה"):
                    return self.resolve(m.group(2)), "accessory"
        if low and price:
            for m in ms[1:]:                                      # "מגן מסך לאייפון": a cheap item naming another type later
                other = self.resolve(m.group(2))
                if tid in self.types[other].get("accessory_for", []) :
                    return other, "accessory"
            after = t[m0.end():]
            mt = _LATIN_TRAIL.search(after)
            if mt and not _NOT_ACC_AFTER.search(after[:mt.start()]) and price < low * 0.5:
                return tid, "accessory"
            if not re.search("[א-ת]", t) and price < low * 0.25:    # a Latin-only title far under the type's floor: "iPhone 16 Silicone Case"
                return tid, "accessory"
        return tid, "product"
