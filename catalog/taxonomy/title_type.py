"""Reads a product title and says which product type of `types.json` it is, and whether it is the product itself or an
accessory / part of one. Used by `tests/bare_queries.py` and by the tools that built `default_meanings.json`.
It is deliberately simple (the taxonomy README, section B, describes the same rules) and never used at search time.

    from catalog.taxonomy.title_type import Classifier
    c = Classifier()
    c.classify("תנור בנוי אלקטרה 70 ליטר", 2400)   ->  ("oven", "product")
    c.classify("מדף למקרר", 30)                    ->  ("refrigerator", "accessory")
    c.classify("דלת מייבש כביסה מקורית", 600)      ->  ("dryer", "part")

Roles: "product" (the thing itself), "accessory" (sold for it: case, shelf, cable), "part" (a spare part of it: door,
wheel, handle, motor, "חלק חילוף", "מקורי ל…"). Only "product" may lead a list.

The head of the title decides. The first type name in the title is the type; what comes later (a spec such as
"16GB RAM", an included item after "עם / כולל / +") never changes it, except a later, more specific name of the same
family ("מקרר קובייה ויטרינה" is a display fridge).

A brand line is not a type name. "airpods", "iphone", "rog strix" are looked at only when the title has no type name
at all, and a line that spans several product types (line_rules.json `spanning`: "rog strix" is on laptops,
motherboards, monitors and coolers) never decides. A title that opens with a console's name and is not a console
("PS5 The Crew") is a video game.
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
_NOT_THE_PRODUCT = re.compile(r"(^פלטה\s*\+|^פלטה ל|^פלטות |^פלטת תיקון|מחיר למטר|לפי מטר|כבל פנדל|כבל פיקוד|כבל פלדה|גריל אלומיניום|רשת נגד חרקים|טאבלט ציור|לוח ציור|^החלפת |^השכרת |^שירות |^התקנת )")
_PART_WORDS = frozenset("דלת דלתות גלגל גלגלים גלגלת ידית ידיות מנוע משאבה משאבת אטם גומיה גומיית ציר צירים תוף טרמוסטט מסנן מסננים פילטר פילטרים רצועה רצועת "
                        "כרטיס לוח מתג כפתור צינור להב להבים נורה מיכל מכסה מגירה מגירת מדף סוללה סוללת רמקולים".split())
_PART_ANYWHERE = re.compile(r"(חלק חילוף|חלקי חילוף|חלופי ל|חלופית ל|מקורי ל|מקורית ל|מקורי עבור|מקורית עבור|spare part|replacement)")
_GAME_HEAD = re.compile(r"^(משחק|game)\b|^(ps5|ps4|ps 5|ps 4|xbox|xbox one|xbox series x|nintendo switch|switch)\s+(?!.*(קונסול|console|slim|digital|disc|\b1tb\b|825gb|oled|lite\b|series [xs]\b|pro\b|portal))")
_CONSOLE_WORD = re.compile(r"(קונסול|console|slim|digital|disc edition|\b1tb\b|825gb|512gb|oled|lite\b|series [xs]\b|\bpro\b)")
_BUNDLE_WORDS = frozenset("ערכה ערכת סט זוג מארז קיט חבילת מיני kit set".split())      # "ערכת מקלדת ועכבר", "זוג מיקרופונים": still the product
_PORTAL = re.compile(r"(playstation portal|ps portal|ps5 portal|פורטל)")
_CASE_HEAD = re.compile(r"(?<![א-תa-z])(מגן|כיסוי|קייס|נרתיק|case|cover)(?![א-תa-z])")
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


def _read(name: str) -> dict:
    try:
        with open(os.path.join(_HERE, name), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


class Classifier:
    def __init__(self, verticals=("electronics",)):
        with open(os.path.join(_HERE, "types.json"), encoding="utf-8") as fh:
            base = json.load(fh)
        self.types = {k: v for k, v in load_types().items() if v["vertical"] in verticals}
        self.generic = {norm(w) for w in base.get("generic_accessory_words", [])}
        self.default_of = {norm(a["word"]): a["default"] for a in base.get("ambiguous_words", [])}
        extra = _read("types_extra.json")
        rules = _read("line_rules.json")
        names: dict[str, list[str]] = {}
        self.ambiguous_types = {norm(a["word"]): set(a.get("types", [])) for a in base.get("ambiguous_words", [])}
        removed = {tid: {norm(x) for x in xs} for tid, xs in extra.get("name_removals", {}).items()}
        for tid, t in self.types.items():
            for n in list(t.get("names", [])) + list(t.get("misspellings", [])) + list(extra.get("name_additions", {}).get(tid, [])):
                k = norm(n)
                if k in removed.get(tid, ()):
                    continue
                if k and tid not in names.setdefault(k, []):
                    names[k].append(tid)
        self.names = names
        self._rx = self._compile(names)
        # brand lines: read only when the title has no type name; a line on several product types never decides
        spanning = {norm(x) for x in rules.get("spanning", [])}
        lines: dict[str, list[str]] = {}
        self.all_lines: dict[str, str] = {}
        for brand in _read("brands.json").get("brands", []):
            for line in brand.get("lines", []):
                tid = line.get("type")
                if tid in self.types and not line.get("needs_brand"):
                    for n in line.get("names", []):
                        k = norm(n)
                        if k and len(k) > 2 and k not in names:
                            self.all_lines.setdefault(k, tid)
                            if k not in spanning:
                                lines.setdefault(k, [tid])
        self.lines = lines
        platforms = [k for k, tid in self.all_lines.items() if tid == "console" and k in spanning]
        self._platform_rx = re.compile(r"(?<![a-z0-9א-ת])(" + "|".join(re.escape(a) for a in sorted(platforms, key=len, reverse=True)) + r")(?![a-z0-9א-ת])") if platforms else None
        self._line_rx = self._compile(lines) if lines else None
        self.refine = [(r["if_type"], norm(r["word"]), r["then"]) for r in extra.get("refine_by_word", []) if r.get("then") in self.types]
        self.refine_size = [(r["if_type"], norm(r["unit"]), float(r["below"]), r["then"]) for r in extra.get("refine_by_size", []) if r.get("then") in self.types]
        self.acc_words = {tid: {norm(w) for w in t.get("accessory_words", [])} for tid, t in self.types.items()}
        self._starts: dict[str, set] = {}                         # "מקרר" -> the types that have a longer name starting with it
        for k, ids in names.items():
            parts = k.split()
            for i in range(1, len(parts)):
                self._starts.setdefault(" ".join(parts[:i]), set()).update(ids)

    @staticmethod
    def _compile(names):
        alts = sorted(names, key=lambda s: (-len(s), s))
        return re.compile(r"(?<![a-z0-9א-ת])(?:(ול|וה|לה|ל|ב|ה|ו)(?=[א-ת]))?(" + "|".join(re.escape(a) for a in alts) + r")(?![a-z0-9א-ת])")

    def resolve(self, name: str) -> str:
        ids = self.names.get(name) or self.lines[name]
        if len(ids) == 1:
            return ids[0]
        d = self.default_of.get(name)
        return d if d in ids else ids[0]

    def _by_line(self, t: str, price: float) -> tuple[str | None, str]:
        if self._platform_rx and self._platform_rx.search(t) and "video_game" in self.types:   # "PS5 The Crew" / "PS5 Slim 1TB"
            if _GAME_HEAD.search(t):
                return "video_game", "product"
            if _CONSOLE_WORD.search(t) and not _FOR.search(t[:self._platform_rx.search(t).start()]):
                return "console", "product"
            return None, "none"
        m = self._line_rx.search(t) if self._line_rx else None
        if not m:
            return None, "none"
        tid = self.lines[m.group(2)][0]
        before = t[:m.start()]
        if _CASE_HEAD.search(before) and "phone_case" in self.types and tid in self.types["phone_case"].get("accessory_for", []):
            return "phone_case", "product"
        if tid == "console" and _PORTAL.search(t):
            return "console", "accessory"
        if m.group(1) in ("ל", "ול", "לה") or _FOR.search(before) or any(w in self.generic for w in before.split()):
            return tid, "accessory"
        if tid == "console" and "video_game" in self.types and _GAME_HEAD.search(t):
            return "video_game", "product"
        low = (self.types[tid].get("price_range") or {}).get("low") or 0
        if low and price:
            mt = _LATIN_TRAIL.search(t[m.end():])
            if mt and not _NOT_ACC_AFTER.search(t[m.end():][:mt.start()]) and price < low * 0.5:
                return tid, "accessory"
            if not re.search("[א-ת]", t) and price < low * 0.25:  # a Latin-only title far under the type's floor: "iPhone 16 Silicone Case"
                return tid, "accessory"
        return tid, "product"

    def classify(self, title: str, price: float = 0.0) -> tuple[str | None, str]:
        t = norm(title)
        if _NOT_THE_PRODUCT.search(t):
            return None, "none"
        def included(m) -> bool:                                  # "… עם קייס טעינה", "… + עכבר", "512GB SSD": comes with / a spec of the product
            return bool(re.search(r"(כולל|עם|ללא|בלי|with|without|including|incl|\+)\s*(\S+\s+){0,2}$", t[:m.start()])) or bool(re.search(r"\d\s?(gb|tb|ג.?יגה)\s*$", t[:m.start()]))
        ms = [m for m in self._rx.finditer(t) if not included(m)]
        if not ms:
            return self._by_line(t, price)
        m0 = ms[0]
        tid = self.resolve(m0.group(2))
        if tid == "console" and "video_game" in self.types and _GAME_HEAD.search(t):
            return "video_game", "product"
        if tid == "console" and _PORTAL.search(t):                # PlayStation Portal: a remote screen for the console
            return "console", "accessory"
        if m0.group(2) in self.ambiguous_types and self._line_rx:  # "מחשב Apple MacBook Pro": the line says which computer
            lm = self._line_rx.search(t)
            if lm and self.lines[lm.group(2)][0] in self.ambiguous_types[m0.group(2)]:
                tid = self.lines[lm.group(2)][0]
        typ = self.types[tid]
        before = t[:m0.start()]
        btoks = [w for w in before.split() if w not in _BUNDLE_WORDS] if not m0.group(1) else before.split()
        before = " ".join(btoks) + (" " if btoks else "")
        accw = self.acc_words[tid]
        own = bool(typ.get("accessory_for"))                      # an accessory type: a charger "מקורי ל…" is still a charger
        if any(w in _PART_WORDS for w in btoks) or (not own and _PART_ANYWHERE.search(t)):
            return tid, "part"
        if m0.group(1) in ("ל", "ול", "לה") or _FOR.search(before):
            return tid, "accessory"
        if any(w in self.generic or w in accw for w in btoks) or any(w in before for w in accw if " " in w):
            return tid, "accessory"
        if own:
            for m in ms[1:]:                                      # "רצועה למייבש כביסה": not a watch band, a part of the dryer
                if m.group(1) in ("ל", "ול", "לה"):
                    other = self.resolve(m.group(2))
                    if other != tid and m0.group(2).split()[0] in _PART_WORDS and other not in typ["accessory_for"] and not self.types[other].get("accessory_for"):
                        return other, "part"
            return tid, "product"
        head = m0.group(2)
        for m in ms[1:]:                                          # a later, more specific name of the same family
            if m.group(1) or included(m):
                continue
            other = self.resolve(m.group(2))
            if other != tid and (other in self._starts.get(head, ()) or other in self._starts.get(head.split()[0], ())) and not self.types[other].get("accessory_for"):
                tid, typ = other, self.types[other]
                break
        padded = " " + t + " "
        for if_type, word, then in self.refine:
            if tid == if_type and (" " + word + " ") in padded:
                tid, typ = then, self.types[then]
        for if_type, unit, below, then in self.refine_size:      # "מקרר Fujicom 46 ליטר" is a small fridge
            if tid == if_type:
                mm = re.search(r"(\d+(?:\.\d+)?)\s*" + re.escape(unit), t)
                if mm and float(mm.group(1)) < below:
                    tid, typ = then, self.types[then]
        for m in ms[1:]:                                          # "מסך מגע למחשב נייד": a part, said by the device it is for
            if m.group(1) in ("ל", "ול", "לה") and not included(m):
                other = self.resolve(m.group(2))
                if other != tid and tid not in self.types[other].get("nearest", []) and other not in typ.get("nearest", []):
                    return tid, "part" if m0.group(2) in _PART_WORDS else "accessory"
        low = (typ.get("price_range") or {}).get("low") or 0
        if low and price:
            if price < low * 0.5:
                for m in ms[1:]:                                  # "מגן מסך לאייפון": a cheap item naming another type later
                    other = self.resolve(m.group(2))
                    if tid in self.types[other].get("accessory_for", []) and not included(m):
                        return other, "accessory"
            after = t[m0.end():]
            mt = _LATIN_TRAIL.search(after)
            if mt and not _NOT_ACC_AFTER.search(after[:mt.start()]) and price < low * 0.5:
                return tid, "accessory"
            if not re.search("[א-ת]", t) and price < low * 0.25:
                return tid, "accessory"
        return tid, "product"
