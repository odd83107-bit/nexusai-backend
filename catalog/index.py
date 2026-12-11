"""SQLite storage + in-memory search over the crawled catalogue.

Memory holds only what matching and ranking need, in flat arrays: for every word the rows whose title has it
(an inverted index), and per row its price, price with delivery, model group, store and first word.
A query intersects a few row lists instead of reading every product; titles, links and images are read from
SQLite for the handful of rows in the answer. `catalog/tests/golden_search.py` proves the answers are the
same as the row-by-row scan this replaced (kept frozen in `catalog/tests/legacy_index.py`).
"""
from __future__ import annotations

import difflib
import gc
import os
import re
from itertools import combinations
import sqlite3
import threading
import time
import traceback
import zlib
from array import array
from bisect import bisect_left
from urllib.parse import quote, unquote

from . import affiliates, apparel, forms, meaning, routing, shipping, taxo

# ---- What this file takes from apparel.py (fashion and sports). The one place that lists it: change both together. ----
#   apparel.tokens(text) -> list[str]                    the words of a title or a query, as the fashion index stores them
#   apparel.describe(title, brand, category, attrs, default_brand=None) -> apparel.Facts
#       read here: brand, colours, main_colours, genders, types, title_types, in_stock, listed, sized, identity
#       ("kind:code" — the text after the first ":" is the style code), rule ("code" / "sku" / other), list_price, models
#   apparel.store_brand(store_name) -> str | None        the brand a one-brand shop sells, for titles that do not name it
#   apparel.code_candidates(attrs) -> list[str]          style codes found in a product's attributes
#   apparel.understand(query, is_model_number, known) -> apparel.Asked
#       read here: brands, colours, genders, types, sizes, words, numbers, cue, and anything()
#   apparel.COLOURS  {base colour: (forms, …)}           apparel._ALIAS_OF  {word: its group of equal words}
# apparel.py takes nothing from this file. A new field on Facts or Asked is safe; renaming or removing one listed
# here, or changing the meaning of `identity` / `rule`, breaks the index and needs a change here too.
from .models import APPAREL_VERTICALS, Product
from .models import clean_text as _clean_text

_MARKUP = re.compile(r"<!--.*?-->|<[^<>]{1,200}>", re.DOTALL)


def clean_text(text: str | None) -> str:
    """A store's title as plain text: some stores send it wrapped in HTML comments and <span> tags."""
    if text and "<" in text:
        text = _MARKUP.sub(" ", text)
    return _clean_text(text)


DB_PATH = os.environ.get("CATALOG_DB", os.path.join(os.path.dirname(__file__), "catalog.db"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT,
    brand TEXT, category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT DEFAULT '',
    attrs TEXT DEFAULT '',
    PRIMARY KEY (store, sku)
)"""

_QUOTES = re.compile(r"[\"'׳״`]")
_UNIT_ALIASES = {
    "ליטר": "ליטר", "ליטרים": "ליטר", "ל": "ליטר",
    "קג": "קג", "קילו": "קג", "קילוגרם": "קג", "kg": "קג",
    "סמ": "סמ", "cm": "סמ", "סנטימטר": "סמ",
    "אינץ": "אינץ", "אינטש": "אינץ", "inch": "אינץ",
    "כס": "כס", "כח": "כס", "כוח": "כס",
    "gb": "gb", "גיגה": "gb", "tb": "tb", "טרה": "tb",
    "וואט": "w", "ואט": "w", "w": "w",
}
# A fridge sold as "598 liters" still answers "600 liters"; model numbers get no tolerance.
_TOLERANCE = {"ליטר": 0.05, "אינץ": 0.0, "קג": 0.0, "כס": 0.0, "gb": 0.0, "tb": 0.0, "w": 0.05, "סמ": 0.05}
# How people type it -> how stores write it.
_QUERY_REWRITES = [
    (r"אל[ -]?ג.?י(?![א-ת])", "lg"), (r"דה[ -]לונגי", "דלונגי"), (r"אייר ?פרייר|air ?fryer", "סיר ללא שמן"),
    (r"washing machine", "מכונת כביסה"), (r"refrigerator|fridge", "מקרר"), (r"dishwasher", "מדיח כלים"),
    (r"vacuum( cleaner)?", "שואב אבק"), (r"air ?conditioner", "מזגן"), (r"microwave", "מיקרוגל"),
    (r"(?<![a-z])(oven)(?![a-z])", "תנור"), (r"freezer", "מקפיא"), (r"(?<![a-z])dryer(?![a-z])", "מייבש כביסה"),
    (r"כו?ח[ות]? סוס", "כס"), (r"(?<=\d) ?כו?ח(?![א-ת])", " כס"), (r"(?<![a-z0-9])(?<!apple )(?<!אפל )tv(?![a-z0-9])", "טלוויזיה"), (r"טלויזיה", "טלוויזיה"), (r"קילו(גרם)?(?![א-ת])", "קג"),
    (r"אינצ'?", "אינץ"), (r"(?<![a-z])inch(es)?(?![a-z])", "אינץ"),
    # names shoppers use that no store writes
    (r"(?:playstation|פלייסטיישן) ?([45])(?![0-9])", r"ps\1"), (r"מכונ[תה] לחם", "אופה לחם"), (r"מקפיא ארון", "מקפיא שוכב"), (r"מדיח קלים", "מדיח כלים"),
    (r"לפטופ(ים)?|(?<![a-z])laptops?(?![a-z])", "מחשב נייד"), (r"(?<![a-z])wi-?fi(?![a-z])", "wi fi"), (r"מחשב ניד(?![א-ת])", "מחשב נייד"),
    (r"^\s*פן( לשיער| שיער)?\s*$", "מייבש שיער"), (r"פלט[הת] (חשמלית )?ל?שבת", "פלטת שבת"),
]
# Words that mean the same thing: a brand in Hebrew and Latin letters, or two names for one product.
_ALIAS_GROUPS = [
    ("lg", "לג", "אלג'י", "אלגי"), ("air", "אייר", "איר", "אאיר"),
    ("lg", "אלגי"), ("samsung", "סמסונג"), ("bosch", "בוש"), ("siemens", "סימנס"), ("dyson", "דייסון", "דיסון"),
    ("delonghi", "דלונגי", "דהלונגי"), ("electrolux", "אלקטרולוקס"), ("sharp", "שארפ"), ("haier", "האייר"),
    ("hisense", "הייסנס"), ("midea", "מידאה"), ("beko", "בקו"), ("miele", "מילה"), ("philips", "פיליפס"),
    ("sony", "סוני"), ("xiaomi", "שיאומי"), ("tadiran", "תדיראן"), ("electra", "אלקטרה"), ("tornado", "טורנדו"),
    ("whirlpool", "וירלפול"), ("kenwood", "קנווד"), ("tefal", "טפאל"), ("braun", "בראון"), ("ninja", "נינגה"),
    ("aeg", "אאג"), ("tcl", "טיסיאל"), ("candy", "קנדי"), ("blomberg", "בלומברג"), ("smeg", "סמג"),
    ("מקפיא", "פריזר"), ("קדמי", "קידמי", "חזית"), ("טלוויזיה", "טלויזיה"), ("מיקרוגל", "מיקרו"),
    # product lines and their sub-names, as shoppers type them in Hebrew
    ("iphone", "אייפון"), ("galaxy", "גלקסי"), ("airpods", "איירפודס"), ("ipad", "אייפד"), ("macbook", "מקבוק"),
    ("playstation", "פלייסטיישן"), ("xbox", "אקסבוקס"), ("nintendo", "נינטנדו"), ("apple", "אפל"), ("watch", "ווטש"),
    ("pro", "פרו"), ("max", "מקס"), ("plus", "פלוס"), ("ultra", "אולטרה", "אולטרא"),
    ("מייבש", "מיבש"), ("קונווקטור", "קונבקטור", "קונוקטור"), ("פלטת", "פלטה"),
    ("נתב", "ראוטר", "router"), ("זיכרון", "זכרון"), ("סמארטפון", "smartphone"), ("גיימינג", "gaming"),
    # accessory names, so "כיסוי לאייפון" also finds "Case for iPhone"
    ("כיסוי", "case", "קייס"), ("מטען", "charger"), ("כבל", "cable"), ("רצועה", "strap", "band"),
]
_ALIASES: dict[str, tuple[str, ...]] = {w: group for group in _ALIAS_GROUPS for w in group}

# A product line: its accessories outnumber it, and its own titles seldom start with its name
# ("טלפון סלולרי Apple iPhone 16"), so "the title starts with the query's first word" cannot tell them apart.
_LINES = {"iphone": ("iphone", "אייפון"), "galaxy": ("galaxy", "גלקסי"), "airpods": ("airpods", "איירפודס"),
          "ipad": ("ipad", "אייפד"), "macbook": ("macbook", "מקבוק"), "playstation": ("playstation", "פלייסטיישן", "ps5", "ps4"),
          "xbox": ("xbox", "אקסבוקס"), "nintendo": ("nintendo", "נינטנדו"), "watch": ("watch", "ווטש")}
_LINE_OF = {form: line for line, forms in _LINES.items() for form in forms}
# Words that name an accessory. Before the product's name ("מגן מסך לאייפון") they settle it; after it
# ("Apple Watch ... Titanium Case") only together with a price far below the products themselves.
_ACCESSORY_WORDS = frozenset((
    "מגן כיסוי כיסויים כבל כבלים מטען מעמד רצועה רצועת נרתיק סוללה סוללת מדבקה מדבקות מתאם קייס עט מתקן ערכה ערכת זכוכית "
    "מחזיק בקר משחק מקלדת מארז עמדת עמדה טעינה כיסויי מגני כבלי מטעני רצועות החלפת החלפה תיקון חלופי חלופית חילוף בודדת בודד case cases cover glass protector cable charger adapter strap band stand holder shell "
    "backcover sleeve folio lens skin kit pencil keyboard magsafe wallet mount dock hub film bumper controller").split())
_NOT_AN_ACCESSORY_AFTER = frozenset("ללא כולל עם בלי with without including incl".split())    # "כולל מטען" is not a charger
_FOR = frozenset(("for", "ל", "עבור", "תואם", "compatible"))                               # "for iPhone", "ל-iPhone"
_UNSURE_PRICE_SHARE = 0.35
_ORDINARY_FROM = {"מקרר": ("ליטר", 130.0)}             # a fridge under 130 litres is a minibar or an office fridge
_SPEC_WORDS = frozenset("wi fi wifi bluetooth בלוטוס lte אלחוטי אלחוטית חכם חכמה".split())   # a title may omit them
# A broad word also matches its special-purpose kinds. Unless asked for, they come after the ordinary ones.
_SPECIAL_KINDS = {"מקרר": ("משרדי", "מיני", "לרכב", "יין", "יינות", "צידנית", "קמפינג", "נייד", "ויטרינה", "מסחרי", "תעשייתי", "דלפקי"),
                  "תנור": ("פיצה", "פיצות", "חימום", "טוסטר")}
# Words about price and quality: never required in a title. The answer is ordered cheapest first anyway.
_FILLERS = frozenset((
    "זול זולה זולים זולות בזול הכי במבצע מבצע מבצעים מומלץ מומלצת מומלצים מומלצות טוב טובה טובים טובות איכותי איכותית "
    "איכותיים חדש חדשה חדשים משתלם משתלמת הנחה בהנחה מחיר מחירים במחיר לקנות לקניה קניה איפה עולה כמה השוואה השוואת "
    "cheap cheapest best sale new recommended price buy good").split())
# "עד 1000 שקל", "מתחת ל-500 ₪": a ceiling on the price, not words of a title
_PRICE_CAP = re.compile(r"(?:עד|מתחת ל-?|פחות מ-?)\s*(\d[\d,]*)\s*(?:שקלים|שקל|ש\"ח|ש״ח|שח|₪|nis)", re.IGNORECASE)


def _latin_key(word: str) -> str:
    """How a Latin word sounds, consonants only: "logitech" -> "lgtk", "galaxy" -> "glks", "watch" -> "bts"."""
    w = re.sub(r"(.)\1", r"\1", word.lower())                    # dell -> del
    for a, b in (("tch", "ts"), ("sch", "s"), ("ch", "k"), ("sh", "s"), ("ph", "p"), ("th", "t"), ("ck", "k"), ("qu", "k"),
                 ("x", "ks"), ("ce", "se"), ("ci", "si"), ("cy", "sy"), ("c", "k"), ("q", "k"), ("w", "b"), ("v", "b"), ("f", "p"),
                 ("z", "s"), ("j", "g")):
        w = w.replace(a, b)
    return re.sub(r"[^bdgklmnprst]", "", w)


_HEBREW_SOUND = {"ב": "b", "ג": "g", "ד": "d", "ז": "s", "ט": "t", "כ": "k", "ך": "k", "ל": "l", "מ": "m", "ם": "m", "נ": "n",
                 "ן": "n", "ס": "s", "פ": "p", "ף": "p", "צ": "ts", "ץ": "ts", "ק": "k", "ר": "r", "ש": "s", "ת": "t", "ח": "k"}


def _hebrew_key(word: str) -> str:
    """The same key for a Hebrew spelling: "לוגיטק" -> "lgtk", "גלאקסי" -> "glks", "ווטש" -> "bts". א ה י ע and a
    single ו inside the word are vowels; ו at the start, or doubled, is the consonant."""
    w = word.replace("וו", "ב")
    if w[:1] == "ו":
        w = "ב" + w[1:]
    return "".join(_HEBREW_SOUND.get(c, "") for c in w)


def _same_ending(hebrew: str, latin: str) -> bool:
    """A Hebrew spelling nearly always writes a final vowel: "נייקי" cannot be "nak", "דל" cannot be "delay"."""
    open_he = hebrew[-1] in "אהויע"
    open_la = latin[-1] in "aeiouy"
    return open_he == open_la or (latin[-1] == "e" and not open_he)        # a silent e: "bose", "apple", "google"


def _join_taxonomy() -> None:
    """Brand lines, their accessory words and the non-product query words of `catalog/taxonomy/`, added to the short
    built-in lists above. Without the taxonomy files the built-in lists stand alone."""
    global _FILLERS
    for key, line in taxo.LINES.items():
        if "electronics" not in line["verticals"]:
            continue
        # a one-word name must be distinctive: four letters, or letters with a digit ("ps5", "xm5")
        forms = tuple(f for f in line["forms"] if " " in f or (len(f) >= 4 and not f.isdigit())
                      or (any(c.isdigit() for c in f) and any(c.isalpha() for c in f)))
        if not forms:
            continue
        name = next((own for own, known in _LINES.items() if set(known) & set(forms)), key)
        _LINES[name] = tuple(dict.fromkeys((*_LINES.get(name, ()), *forms)))
        _LINE_WORDS[name] = _LINE_WORDS.get(name, _ACCESSORY_WORDS) | taxo.accessory_words(key)
        if line["needs_brand"]:
            _LINE_BRAND[name] = line["brand_names"]
        if line["type"]:
            _LINE_TYPE.setdefault(name, line["type"])
        # spellings of the line that sound the same are one word: "גלקסי", "גאלקסי", "galaxy"
        by_sound: dict[str, list[str]] = {}
        for f in forms:
            if " " not in f and f.isalpha():
                by_sound.setdefault(_latin_key(f) if f.isascii() else _hebrew_key(f), []).append(f)
        for same in by_sound.values():
            group = tuple(dict.fromkeys(w for f in same for w in _ALIASES.get(f, (f,))))
            if len(group) > 1:
                for w in group:
                    _ALIASES[w] = group
    for line, forms in _LINES.items():
        _LINE_WORDS.setdefault(line, _ACCESSORY_WORDS)
        for form in forms:
            _LINE_OF.setdefault(form, line)
    _FILLERS = _FILLERS | (taxo.IGNORED_WORDS - set(_ALIASES) - set(_LINE_OF) - set(_UNIT_ALIASES))


_LINE_TYPE: dict[str, str] = {}                         # line -> its product type in the taxonomy
# Types whose own titles say what they are (a game for the console does not): for these, a line query leads with titles
# that name the type, or carry a model word and a storage size. The words are the taxonomy's own names of the type.
_TYPES_NAMED_IN_TITLE = frozenset(("console",))
_MODEL_WORDS = frozenset("series slim oled lite portal pro digital".split())
_LINE_WORDS: dict[str, frozenset] = {}                  # line -> the words that mark an accessory of it
_LINE_BRAND: dict[str, tuple] = {}                      # line whose name is an ordinary word -> its brand's names
_join_taxonomy()
_TYPE_WORDS: dict[str, frozenset] = {                   # type -> the single words of its names ("קונסולה", "console")
    # only the head word of a name: "קונסולת" of "קונסולת משחקים", never "משחקים" or "gaming", which a game's title may say
    kind: frozenset(name.split(" ")[0] for name, k in taxo.NAME_TO_TYPE.items() if k == kind
                    and name.split(" ")[0].startswith(("קונסול", "console")))
    for kind in _TYPES_NAMED_IN_TITLE}
_LINE_STARTS = frozenset(form.split(" ")[0] for form in _LINE_OF)


def _names_its_type(words: list[str], kind: str) -> bool:
    """A title that says what it is: "קונסולת … " or "console", or a model word with a storage size ("Series S 512GB SSD",
    "PlayStation 5 Slim 1TB"). A game or an accessory for the same console does neither."""
    if not _TYPE_WORDS[kind].isdisjoint(words):
        return True
    return not _MODEL_WORDS.isdisjoint(words) and any(
        i and w in ("gb", "tb") and words[i - 1].isdigit() and (w == "tb" or int(words[i - 1]) >= 100) for i, w in enumerate(words))


def _lines_in(words: list[str], strict: bool = False, every: bool = False) -> list[tuple[int, str]]:
    """(position, line) of every brand line named in a word list, two-word names included. `strict`: a line whose
    name is an ordinary word counts only next to its brand. `every`: "galaxy tab" is reported as Galaxy Tab and as Galaxy."""
    found = []
    for i, w in enumerate(words):
        if w in _LINE_STARTS or (w[:1] == "ל" and w[1:] in _LINE_STARTS):
            bare = w if w in _LINE_STARTS else w[1:]
            two = _LINE_OF.get(bare + " " + words[i + 1]) if i + 1 < len(words) else None
            one = _LINE_OF.get(bare)
            for line in ((two, one) if every else (two or one,)):
                if line and (i, line) not in found                         and not (strict and line in _LINE_BRAND and not any(b in words for b in _LINE_BRAND[line])):
                    found.append((i, line))
    return found


# The model of a product line is the run of words after its name: "iPhone 16e 128GB" is (16e), "Galaxy S25 FE" is
# (s25, fe), "Xbox Series X" is (series, x). A query for "אייפון 16" asks for the run (16): the products of that run
# lead, the neighbours (16e, 16 Plus, Pixel 7 for Pixel 8) follow. Storage, a unit or a model code ends the run.
_MODEL_CANON = {"פרו": "pro", "מקס": "max", "פלוס": "plus", "אולטרה": "ultra", "אולטרא": "ultra", "מיני": "mini", "אייר": "air",
                "סלים": "slim", "דיגיטל": "digital", "דיגיטלי": "digital", "לייט": "lite", "אדג": "edge", "פולד": "fold", "פליפ": "flip",
                "סריס": "series", "סיריז": "series", "אקס": "x", "אס": "s", "טי": "t", "סוויץ": "switch", "סוויץ'": "switch"}
_MODEL_VARIANTS = frozenset("pro max plus ultra fe lite mini air se edge fold flip slim digital oled series x s t e a switch".split())
_MODEL_CODE = re.compile(r"^[a-z]{0,2}\d{1,3}[a-z]{0,2}$")
_MODEL_UNIT = re.compile(r"^\d+(?:gb|tb|g|t|mah|hz|mm|cm|kg|w|v|ml|l|inch|mp|ghz)$")
_MODEL_UNIT_WORDS = frozenset("gb tb g t mah hz w v mm cm kg ml l inch mp ghz גיגה ג'יגה גב טרה ליטר אינץ וואט".split())
_STORAGE_NUMBERS = frozenset(("32", "64", "128", "256", "512", "1024", "2048", "1000"))


def _model_run(words: list[str], start: int) -> tuple[str, ...]:
    run: list[str] = []
    for i, w in enumerate(words[start:start + 6], start):
        w = _MODEL_CANON.get(w, w)
        if w.isdigit() and i + 1 < len(words) and words[i + 1] in _MODEL_UNIT_WORDS:
            break                                        # "1 tb", "128 gb": a size split from its unit ends the run
        if _MODEL_UNIT.match(w) or (w in _STORAGE_NUMBERS and run is not None and (run or w in _STORAGE_NUMBERS)):
            break
        if w in _MODEL_VARIANTS and (w not in ("x", "s", "t", "e", "a") or (run and (run[-1] == "series" if w in ("x", "s") else run[-1][-1:].isdigit()))):
            run.append(w)                                # "16e" and "15T" are read as 16 + e, 15 + t
        elif _MODEL_CODE.match(w) and any(c.isdigit() for c in w):
            run.append(w)
        else:
            break
    return tuple(run)


def _model_runs(words: list[str]) -> dict[str, tuple[str, ...]]:
    """line -> the run of model words after its name in a title or a query ("iphone 16 pro max" -> {"iphone": (16, pro, max)})."""
    out: dict[str, tuple[str, ...]] = {}
    for i, line in _lines_in(words, every=True):
        if line in out:
            continue
        start = i + 1
        if i + 1 < len(words) and _LINE_OF.get(words[i] + " " + words[i + 1]) == line:
            start = i + 2
        run = _model_run(words, start)
        if run:
            out[line] = run
    return out


# Letters that sound alike: a slip in the first letter ("קביסה") hides the word from the same-letter search.
_SOUND_ALIKE = {"ק": "כ", "כ": "קח", "ח": "כ", "ט": "ת", "ת": "ט", "ס": "שצ", "ש": "ס", "צ": "ס", "א": "עה", "ע": "אה",
                "ה": "אע", "ו": "ב", "ב": "ו"}
_HEB_PREFIXES = "הלבומכש"


def _norm(text: str) -> str:
    return _QUOTES.sub("", text.lower()).replace("״", "")


_DIGIT_THEN_LETTER = re.compile(r"(\d)([^\d\s.,x*%/-])")
_WORD = re.compile(r"[\w֐-׿%.]+")


_HEBREW_THEN_LATIN = re.compile(r"(?<=[א-ת]{2})(?=[a-z0-9])|(?<=[a-z])(?=[א-ת])")


def _words(text: str) -> list[str]:
    # split digits from attached Hebrew/Latin unit letters: "8קג" -> "8", "קג"; and a Hebrew word glued to a Latin
    # model, "סמסונגS25" -> "סמסונג", "s25" (one Hebrew letter before Latin is a prefix: "לiPhone" stays)
    return _WORD.findall(_DIGIT_THEN_LETTER.sub(r"\1 \2", _HEBREW_THEN_LATIN.sub(" ", _norm(text))))


def _stem(word: str) -> str:
    for suffix in ("ים", "ות"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def save(products: list[Product], store: str) -> int:
    """Replace one store's rows atomically, so a failed crawl never empties the index."""
    con = sqlite3.connect(DB_PATH)
    con.execute(_SCHEMA)
    for column in ("specs", "attrs"):
        if column not in [c[1] for c in con.execute("PRAGMA table_info(products)")]:
            con.execute(f"ALTER TABLE products ADD COLUMN {column} TEXT DEFAULT ''")
    now = int(time.time())
    with con:
        con.execute("DELETE FROM products WHERE store = ?", (store,))
        con.executemany(
            "INSERT OR REPLACE INTO products (store, store_name, sku, title, price, url, image, brand, category,"
            " vertical, in_stock, updated_at, specs, attrs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(p.store, p.store_name, p.sku, p.title, p.price, p.url, p.image, p.brand, p.category,
              p.vertical, int(p.in_stock), now, p.specs, p.attrs) for p in products],
        )
    con.close()
    return len(products)


def count(store: str) -> int:
    if not os.path.exists(DB_PATH):
        return 0
    con = sqlite3.connect(DB_PATH)
    try:
        return con.execute("SELECT COUNT(*) FROM products WHERE store = ?", (store,)).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


TYPICAL_PRICE_SHARE = 0.2
_MODEL_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/.~]{3,}")


def model_key(title: str) -> str | None:
    """Manufacturer model code in a title (e.g. RT42CG6004S9, SJ-5878-SL), normalised; None when there is none.
    A capacity, a measure, a standard, a chipset or a processor name looks like a code and is not one."""
    best = ""
    for token in _MODEL_TOKEN.findall(title):
        code = token.translate(_NOT_CODE)                # only letters and digits are left
        if len(code) >= 5 and len(code) > len(best):
            letters = len(code.translate(_DIGITS))
            if letters >= 2 and len(code) - letters >= 2 and not _NOT_A_MODEL.match(code.upper())                     and code.rstrip("0123456789").lower() not in _NAME_WITH_NUMBER:
                best = code
    return best.upper() or None


# "iPhone16", "Series9", "Gen3": a name with its number glued on, not a code
_NAME_WITH_NUMBER = frozenset("iphone ipad galaxy pixel redmi poco note tab watch series gen generation mark model type version ver vol "
                              "pro max plus ultra mini air lite hero switch xbox playstation windows android core ryzen".split())
def _is_part_number(code: str) -> bool:
    """A full part number (21QC003BIV, RF60C7012SL): ten characters or more, letters and digits both thrice or more."""
    letters = sum(c.isalpha() for c in code)
    return len(code) >= 10 and letters >= 3 and len(code) - letters >= 3


_SPEC_MODEL = re.compile(r"(?:^|[|;,\s])(?:mpn|model|דגם|part|pn|מק\"ט יצרן)\s*[:=]\s*([A-Za-z0-9][A-Za-z0-9\-/.]{3,29})", re.IGNORECASE)


def _codes(title: str) -> list[str]:
    """Every token of a title that model_key() would accept, longest first."""
    found = []
    for token in _MODEL_TOKEN.findall(title):
        code = token.translate(_NOT_CODE)
        if len(code) >= 5:
            letters = len(code.translate(_DIGITS))
            if letters >= 2 and len(code) - letters >= 2 and not _NOT_A_MODEL.match(code.upper()) \
                    and code.rstrip("0123456789").lower() not in _NAME_WITH_NUMBER:
                found.append(_TV_SUFFIX.sub(lambda m: m.group(1), _TV_REGION.sub("", code.upper())))
    return sorted(dict.fromkeys(found), key=len, reverse=True)       # stable: the first of the longest, as model_key()


# A television's region letters are not part of its model: "UE65U8000F" (one store) is "65U8000F" (another, Azuri).
_TV_REGION = re.compile(r"^(?:UE|QE|UA|UN|QA|QN)(?=\d{2}[A-Z])")
# ... and its market letters at the end: "QE85Q60DAUXSQ" (one store) is "QE85Q60D" (the others)
_TV_SUFFIX = re.compile(r"^(\d{2}[A-Z]{1,2}\d{1,4}[A-Z]?)(?:A?UX[A-Z]{2}|A?TX[A-Z]{2}|BXX[A-Z]|AXX[A-Z])$")


_TIER_AFTER_CODE = re.compile(r"^[\s\-–]*(pro|plus|max|ultra|lite|fe|mini|פרו|פלוס|מקס|אולטרה|אולטרא|לייט|מיני)(?![a-zא-ת0-9])", re.IGNORECASE)
_TIER_NOT_A_MODEL = frozenset("sqd mini micro rgb led express ultimate evo series".split())     # "Pro Express", "Pro SQD-Mini"
_TIER_NAMES = {"פרו": "pro", "פלוס": "plus", "מקס": "max", "אולטרה": "ultra", "אולטרא": "ultra", "לייט": "lite", "מיני": "mini"}


def _tier_after(title: str, code: str) -> str:
    """"65E7KQ PRO" is not "65E7KQ": the model word that follows the code in the title, if any."""
    for m in _MODEL_TOKEN.finditer(title):
        if m.group(0).translate(_NOT_CODE).upper() == code:
            tier = _TIER_AFTER_CODE.match(title[m.end():])
            if tier:
                after = re.match(r"[\s\-–]*([^\s\-–,|/()]*)", title[m.end() + tier.end():]).group(1).lower()
                # "PRO" at the end, before a size, a Hebrew word or a screen type is the model's name; "Mini LED",
                # "Mini RGB" and "Pro Express" are a technology or a product name and say nothing about the model
                if after not in _TIER_NOT_A_MODEL:
                    word = tier.group(1).lower()
                    return _TIER_NAMES.get(word, word)
    return ""


# Shapes that many different products share. Matched against the upper-cased token without punctuation.
_NOT_A_MODEL = re.compile(
    r"^(?:"
    r"(?:\d+(?:GB|TB|MB|KB|G|T))+(?:RAM|SSD|HDD|ROM|NVME|EMMC|UFS|DDR\d?)?"
    r"|\d+(?:GB|TB|G|T)?(?:NVME|SSD|HDD|EMMC|UFS|M2|RAM|ROM)\w*"          # 256GB, 8GB256GB, 16GBRAM
    r"|\d+(?:MAH|WH|HZ|KHZ|MHZ|GHZ|MM|CM|KW|BTU|RPM|FPS|DPI|MBPS|GBPS|MBS|GBS|CRS|CORES?|THREADS?|LM|NITS?|ML|KG|GR|INCH|PCS|PACK|MP|MS|DB|PSI|BAR|VA|AH|MA|LTR)"
    r"|\d+X\d+(?:X\d+)?(?:MM|CM|M|GB|TB)?"                                            # 60X60, 1920X1080
    r"|\d{3,4}[PI]|[248]K\d*(?:HDR|UHD)?|(?:UHD|FHD|QHD|WQHD|HD)\d*"            # 1080P, 4K, QHD
    r"|(?:AX|AC|BE|AXE)\d{3,5}|WIFI\d[A-Z]?|WI\d|BT\d+|BLUETOOTH\d+"           # Wi-Fi classes
    r"|DDR\d[A-Z]?(?:\d+)?|PC\d\d+|SODIMM\d*|M2\d*|NVME\d*|SATA\d*|USB\d+[A-Z]*|USBC\d*|TYPEC\d*|HDMI\d+|DP\d+|RJ\d+|CAT\d[A-Z]?"
    r"|IP[X\d]\d?[K]?|IK\d+|MIL\d+[A-Z]?"                                      # IP68, IPX4
    r"|[ABHQXZ]\d{3}[A-Z]{0,3}\d?|[A-Z]\d{3}M|LGA\d+|AM\d[A-Z]?|TRX\d+"       # B760M, X870E, Z790, LGA1700, AM5
    r"|[IR][3579]\d{1,2}(?:TH|ND|RD|ST|GEN)|\d{1,2}(?:TH|ND|RD)GEN|GEN\d+"                     # i5-11th, 12thGen
    r"|I[3579]\d{4,5}[A-Z]{0,3}|R[3579]\d{4}[A-Z0-9]{0,3}|RYZEN\d.*|CORE[IU]?\d.*|ULTRA[579]\d*[A-Z]*|N\d{3,4}|M[1-5](?:PRO|MAX|ULTRA)?"
    r"|(?:RTX|GTX|RX|GT|ARC|MX)\d{3,4}[A-Z]{0,3}\d*(?:GB)?"                       # RTX4060TI
    r"|(?:WINDOWS|WIN|ANDROID|IOS|OFFICE)\d+[A-Z]*|\d+(?:IN|PCS|PC|PK)\d*"
    r"|[A-Z]{2,}(?:19|20)\d\d|(?:19|20)\d\d[A-Z]{2,}"                           # MODEL2026, 2026EDITION
    r")$")


_NOT_CODE = str.maketrans("", "", "-/.~")
_DIGITS = str.maketrans("", "", "0123456789")


def _parse(query: str) -> tuple[list[str], list[float], list[tuple[str, float]]]:
    tokens = _words(query)
    glued = _norm(query)
    words: list[str] = []
    plain_numbers: list[float] = []
    measures: list[tuple[str, float]] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        try:
            value = float(t)
        except ValueError:
            if t not in _UNIT_ALIASES and len(t) > 1:
                words.append(t)
            elif len(t) == 1 and "a" <= t <= "z" and i and tokens[i - 1].isdigit() and (i < 2 or not tokens[i - 2][-1:].isdigit())                     and re.search(r"(?<![a-z0-9])" + tokens[i - 1] + t + r"(?![a-z0-9])", glued):
                words.append(t)                      # "14T": the letter belongs to the model's name
            i += 1
            continue
        unit = _UNIT_ALIASES.get(tokens[i + 1]) if i + 1 < len(tokens) else None
        if unit:
            measures.append((unit, value))
            i += 2
        else:
            plain_numbers.append(value)
            i += 1
    return words, plain_numbers, measures


def _stale_guard(sku: str) -> int:
    return zlib.crc32(str(sku).encode("utf-8", "surrogatepass"))


def _read_sizes(words: list[str], specs: str) -> tuple[set, dict]:
    """(numbers written in the title, unit -> values). Sizes are read from the title first; the store's
    tags/description only fill in units the title lacks."""
    numbers: set[float] = set()
    units: dict[str, list[float]] = {}
    last = len(words) - 1
    for i, w in enumerate(words):
        c = w[0]
        if not (c.isdecimal() or c == "." or c == "i" or c == "n"):   # nothing else can start a number
            continue
        try:
            value = float(w)
        except ValueError:
            continue
        numbers.add(value)
        unit = _UNIT_ALIASES.get(words[i + 1]) if i < last else None
        if unit:
            units.setdefault(unit, []).append(value)
        elif i and words[i - 1] == "סמ" and not (i > 1 and words[i - 2][:1].isdigit()):
            units.setdefault("סמ", []).append(value)        # written the other way round: "ס"מ 60"
    if specs:
        source = _words(specs)
        found: dict[str, list[float]] = {}
        for i in [i for i, w in enumerate(source) if w in _UNIT_ALIASES]:   # a unit: is the word before it a number?
            if i:
                try:
                    value = float(source[i - 1])
                except ValueError:
                    continue
                found.setdefault(_UNIT_ALIASES[source[i]], []).append(value)
        found.pop("סמ", None)                 # a description is full of centimetres: height, depth, cable length
        for unit, values in found.items():
            units.setdefault(unit, values)
    return numbers, units


# A short code of digits and a letter or three is often a size that several models share ("240NG", "350X"):
# only there do contradicting model names in the titles take the group apart. Long codes are trusted.
_SIZE_LIKE_CODE = re.compile(r"^\d{2,4}[A-Z]{1,3}$")
_MAX_PRICE_RATIO = 2.0      # one model does not cost twice as much in another store: such a "group" is two products
# ---- What names one item, per vertical, strongest first. A product that has the first kind of key is grouped by it;
# one that has not falls to the next. "barcode": EAN / UPC / GTIN (`_barcode`); "model": a model code or part number
# in the title (`_codes`), which also covers a furniture article number written as one token. Fashion and sports
# have their own rule, style code + colour, in apparel.describe() and _ApparelBuilder. A new vertical is one line here.
ITEM_KEYS = {
    "electronics": ("model", "barcode"),     # titles carry the model; a barcode only names what has no model code
    "pharma": ("barcode", "model"),          # "the same Acamol in five stores": the barcode names size and strength
    "games": ("barcode", "model"),           # toys, board games, books
    "furniture": ("barcode", "model"),
}
_BARCODE_INSIDE_SKU = frozenset(("games",))      # verticals whose stores write the barcode inside a longer sku (isratoys, uzitoys)
_BARCODE_IN_SKU = re.compile("(?<!" + chr(92) + "d)(" + chr(92) + "d{13})(?!" + chr(92) + "d)")
_DEFAULT_ITEM_KEYS = ("model", "barcode")       # a vertical not listed: as electronics, the careful way
_BARCODE_FIELD = re.compile(r"""(?:\bean|gtin\d*|barcode|\bupc|ברקוד)["']?\s*[:=]\s*["']?(\d{8,14})(?!\d)""", re.IGNORECASE)
# The same barcode under a title that says pack, set or refill is a store's own bundle: never one group with the single unit.
_BUNDLE = re.compile(r"מארז|שלישיי|רביעיי|(?<![א-ת])זוג(?![א-ת])|(?<![א-ת])סט(?![א-ת])|ערכת|\d\s*\+\s*\d|(?<![a-z0-9])\d\s?[x×](?![a-z0-9])|×\s?\d|gift\s?set|multi\s?pack", re.IGNORECASE)
_REFILL = re.compile(r"אריזת מילוי|refill", re.IGNORECASE)


_TOY_BRANDS = {"לגו": "lego", "lego": "lego", "פליימוביל": "playmobil", "playmobil": "playmobil", "פליימוביל.": "playmobil"}


def _toy_set(words: list[str]) -> str | None:
    """"lego:10281" when a title names LEGO or Playmobil and one set number (4 to 6 digits) that is not a piece count."""
    brand = next((_TOY_BRANDS[w] for w in words if w in _TOY_BRANDS), None)
    if not brand:
        return None
    numbers = [w for i, w in enumerate(words) if w.isdigit() and 4 <= len(w) <= 6
               and not (i + 1 < len(words) and words[i + 1] in ("חלקים", "pcs", "pieces", "חל", "יח"))]
    return brand + ":" + numbers[0] if len(set(numbers)) == 1 else None


def item_key(title: str, sku=None, specs=None, attrs=None, vertical: str | None = None, brand=None) -> str | None:
    """What names one item across stores, exactly as the index groups it (public, for image search):
    "ean:<14 digits>" (a barcode, where the vertical trusts it), "set:lego:10281" (a toy set number), or the model code
    of the title; None when the title names no item. The product's condition and bundles are not part of it."""
    try:
        text = clean_text(title or "")
        words = _words(text)
        codes = _codes(text)
        code = codes[0] if codes else None
        first = ITEM_KEYS.get(vertical, _DEFAULT_ITEM_KEYS)[0]
        barcode = _barcode(sku, specs, attrs, first == "barcode", vertical in _BARCODE_INSIDE_SKU)
        if barcode and first != "barcode" and code:
            barcode = None
        toy = _toy_set(words) if vertical == "games" else None
        if toy:
            return "set:" + toy
        if barcode:
            return "ean:" + barcode
        return code
    except Exception:                                    # noqa: BLE001
        return None


def _valid_barcode(digits: str) -> bool:
    """8, 12, 13 or 14 digits whose last one is the GS1 check digit."""
    if len(digits) not in (8, 12, 13, 14) or not digits.isdigit() or not digits.strip("0"):
        return False
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == int(digits[-1])


def _barcode(sku, specs, attrs, from_sku: bool = True, inside_sku: bool = False) -> str | None:
    """A product's barcode as 14 digits (a UPC and the EAN that only adds a leading zero are one item), or None.
    Read from a field that says so in `specs` / `attrs` ("ean:7290…", "gtin": "…"), else from a `sku` of 12–14
    digits. The check digit must hold. An outside seller on a marketplace may invent codes: those are not trusted."""
    for field in (specs, attrs):
        if field and isinstance(field, str):
            if "seller:external" in field:
                return None
            m = _BARCODE_FIELD.search(field)
            if m and _valid_barcode(m.group(1)):
                return m.group(1).zfill(14)
    if from_sku and isinstance(sku, str) and 12 <= len(sku) <= 14 and _valid_barcode(sku):
        return sku.zfill(14)
    if inside_sku and isinstance(sku, str):              # "ISR-7290012345678-A": exactly 13 digits set apart inside the sku
        found = [m for m in _BARCODE_IN_SKU.findall(sku) if _valid_barcode(m)]
        if len(found) == 1:
            return found[0].zfill(14)
    return None


# "הזול ביותר" (one definition, tested against a full scan by tests/cheapest_check.py): among the products of the
# asked type that are sure — the classifier says product (not a part or accessory), the title does not open with
# another noun, the condition is new — the one with the lowest price on its card, over the whole matching set. A
# product under a tenth of the middle price of its kind is a part or a misread title and does not count. There is no
# price floor per product type: a ₪848 refrigerator is a refrigerator.
_PICK_PRICE_SHARE = 0.1
_MAX_PART_PRICE_RATIO = 1.6  # a full part number names one exact configuration: its prices lie closer still
_BRAND_OF: dict[str, str] = {}
for _id, _names in taxo.BRAND_NAMES.items():
    for _name in _names:
        if " " not in _name and len(_name) >= 3:
            _BRAND_OF.setdefault(_name, _id)
for _group in _ALIAS_GROUPS[:29]:                         # the appliance brands listed above, Hebrew and Latin
    for _name in _group:
        _BRAND_OF.setdefault(_name, _group[0])
_COLOUR_OF = {word: base for base, forms in apparel.COLOURS.items() for form in forms for word in [form] if " " not in form}
_CONSUMABLES = frozenset("טונר דיו מחסנית מחסניות סוללה סוללת מסנן פילטר שקיות ראש להב toner ink cartridge battery filter".split())


def _traits(words: list[str], brand: str) -> tuple[str, str, str, str]:
    """(storage, brand, product type, colour) as the title states them; "" where it does not. Two titles with the
    same code are one product only if storage is equal and the other three do not contradict each other."""
    storage = sorted({words[i - 1] + w for i, w in enumerate(words) if i and w in ("gb", "tb") and words[i - 1][:1].isdigit()})
    maker = next((_BRAND_OF[w] for w in words if w in _BRAND_OF), "")
    if not maker and brand:
        maker = _BRAND_OF.get(brand.lower().strip(), brand.lower().strip())
    kind = ""
    for size in (3, 2, 1):
        kind = taxo.NAME_TO_TYPE.get(" ".join(words[:size]), "")
        if kind:
            break
    # The first colour named, with the next word when it is a colour too: "אפור זית" (grey + olive) is not "כסוף"
    # (grey). Colours named further on usually describe a part ("ידיות שחורות") and are not the product's colour.
    at = next((i for i, w in enumerate(words) if w in _COLOUR_OF), -1)
    colour = ""
    if at >= 0:
        colour = _COLOUR_OF[words[at]]
        if at + 1 < len(words) and words[at + 1] in _COLOUR_OF and _COLOUR_OF[words[at + 1]] != colour:
            colour += "/" + _COLOUR_OF[words[at + 1]]
    return "+".join(storage), maker, kind, colour


_LINE_KEY_DROP = frozenset("with and new original the for of by in edition generation gen".split())


def _line_key(words: list[str], brand: str) -> str | None:
    """For a title without a model code that names a product line ("AirPods Pro 3"): the line plus every other Latin
    word and number of the title, brand names, colours and storage set apart. "אוזניות Apple AirPods Pro 3" and
    "AirPods Pro 3" meet; "AirPods 4 with Active Noise Cancellation" does not meet "AirPods 4"."""
    if not any(w in _LINE_OF for w in words):
        return None
    storage, maker, _, colour = _traits(words, brand)
    latin = sorted({w for w in words if w.isascii() and w not in _LINE_KEY_DROP and w not in _BRAND_OF
                    and w not in _COLOUR_OF and w not in ("gb", "tb")
                    and not (w.isdigit() and storage and any(w + u == s for s in storage.split("+") for u in ("gb", "tb")))})
    if len(latin) < 2:
        return None
    return "line:" + " ".join(latin) + "|" + storage + "|" + colour        # the line names its maker already


# Not a new product: a different offer from the same model sold new. One word, or two words in a row.
_CONDITION_WORDS = {"מחודש": "refurbished", "מחודשת": "refurbished", "מחודשים": "refurbished", "מוחדש": "refurbished",
                    "מוחדשת": "refurbished", "refurbished": "refurbished", "renewed": "refurbished",
                    "מתוקן": "refurbished",            # Ivory's "מציאון … מתוקן": repaired and sold again
                    "מציאון": "surplus",               # Ivory's deals label (463 of its 479 also say "מוחדש", which wins)
                    "מתצוגה": "display", "משומש": "used", "משומשת": "used", "כחדש": "used", "עודפים": "surplus",
                    "ועודפים": "surplus",              # Azuri's "מציאות ועודפים-…"; "מציאות" alone is also "מציאות מדומה"
                    "מהחזרה": "open_box", "מוחזר": "open_box", "repackaged": "open_box",
                    "מפירוק": "used"}                  # "מסך למחשב נייד מפירוק": a part taken out of a used device
_CONDITION_PAIRS = {("יד", "שניה"): "used", ("יד", "שנייה"): "used", ("יד", "2"): "used", ("כמו", "חדש"): "used",
                    ("אריזה", "פתוחה"): "open_box", ("ללא", "אריזה"): "open_box", ("open", "box"): "open_box",
                    ("אריזה", "פגומה"): "open_box", ("אריזה", "שנפתחה"): "open_box", ("אריזה", "נפתחה"): "open_box",
                    ("קרטון", "פגום"): "open_box", ("קרטון", "פתוח"): "open_box", ("מארז", "פגום"): "open_box",
                    ("קופסה", "פגומה"): "open_box", ("ללא", "קופסה"): "open_box", ("מוצר", "שנפתח"): "open_box",
                    ("damaged", "packaging"): "open_box", ("damaged", "package"): "open_box", ("damaged", "box"): "open_box",
                    ("open", "packaging"): "open_box", ("החזרת", "לקוח"): "open_box", ("החזרת", "לקוחות"): "open_box",
                    ("ללא", "אחריות"): "no_warranty", ("second", "hand"): "used", ("pre", "owned"): "used",
                    ("נארז", "מחדש"): "open_box", ("ארוז", "מחדש"): "open_box", ("מביטול", "עסקה"): "open_box",
                    ("ביטול", "עסקה"): "open_box", ("re", "packaged"): "open_box"}
# "טסטר" / "tester" is a perfume without its packaging only when the title is a perfume's; a voltage tester is a tool
_TESTER_WORDS = frozenset(("טסטר", "tester"))
_PERFUME_WORDS = frozenset("edp edt edc parfum perfume ml מל בושם בשמים eau".split())
# When a title says several things, the first of these wins
_CONDITION_ORDER = ("refurbished", "used", "display", "tester", "open_box", "compatible", "no_warranty", "surplus")
CONDITION_LABELS = {"refurbished": "מחודש", "used": "משומש", "display": "מוצר תצוגה", "tester": "טסטר, ללא אריזה",
                    "open_box": "אריזה פתוחה או פגומה", "compatible": "תואם, לא מקורי",
                    "no_warranty": "ללא אחריות יבואן", "surplus": "מציאון / עודפים"}
# "תצוגה" is a display unit — except where it is what the product is: "מקרר תצוגה", "מסך תצוגה"
_DISPLAY_IS_PRODUCT_AFTER = frozenset("מקרר מקררי מקפיא ארון ארונית ויטרינת מסך מסכי לוח יחידת מדף מעמד כרטיס חלון מצב שולחן דוכן".split())


_CONDITION_STARTS = (frozenset(_CONDITION_WORDS) | {first for first, _ in _CONDITION_PAIRS} | _TESTER_WORDS
                     | {"תצוגה", "תואם", "תואמת", "compatible", "חלופי", "חלופית"})


_COMPATIBLE = ("תואם", "תואמת", "compatible", "חלופי", "חלופית")
_ORIGINAL = frozenset(("מקורי", "מקורית", "original", "genuine", "oem"))
# the condition words as they appear in a store's link, percent-encoded or plain: a cheap test before decoding it
_URL_MARKS = tuple({quote(w).lower() for w in (*_CONDITION_WORDS, "תצוגה", *_COMPATIBLE, *_TESTER_WORDS,
                                                   *(w for pair in _CONDITION_PAIRS for w in pair if len(w) > 2))}
                   | {"refurb", "renewed", "open-box", "compatible", "damaged"})


def _surplus_category(category) -> bool:
    """A store's deals shelf ("מציאון-תצוגות ועודפים"): what is filed there is not the ordinary new offer."""
    return isinstance(category, str) and ("מציאון" in category or "עודפים" in category)


def _condition_of(words: list[str], url: str | None, specs: str | None, category: str | None = None) -> str | None:
    """The condition as the title states it, else as the link's last part does ("…-תואם-hp-219a-w2190a/"), else, for a
    compatible consumable only, as the description does ("טונר תואם"). A title that says "מקורי" is the original."""
    state = _condition(words)
    if state or _ORIGINAL.intersection(words):
        return state
    if url and any(m in url.lower() for m in _URL_MARKS):
        slug = unquote(url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]).lower()
        state = _condition([w for w in re.split(r"[^0-9a-zא-ת]+", slug) if w] + [w for w in words if w in _CONSUMABLES])
        if state:
            return state
    if specs and _CONSUMABLES.intersection(words) and any(c in specs for c in _COMPATIBLE[:2]):
        said = _words(specs)
        if any(w in _COMPATIBLE and i and said[i - 1] in _CONSUMABLES for i, w in enumerate(said)) \
                and not _ORIGINAL.intersection(said):
            return "compatible"                          # "טונר תואם", never "תואם למדפסות" of an original
    if _surplus_category(category):
        return "surplus"
    return None


_PARALLEL = ("יבוא מקביל", "ייבוא מקביל", "יבואן מקביל", "parallel import")
_OFFICIAL = ("יבואן רשמי", "יבוא רשמי", "ייבוא רשמי", "official importer")


def _import_type(row: dict) -> str | None:
    """"parallel" / "official" as the title or description says; None when it says neither."""
    text = (row.get("title") or "") + " " + (row.get("specs") or "")
    if any(w in text for w in _PARALLEL):
        return "parallel"
    if any(w in text for w in _OFFICIAL):
        return "official"
    return None


def _row_condition(row: dict) -> str | None:
    return _condition_of(_words(row["title"]), row.get("url"), row.get("specs"), row.get("category"))


def _condition(words: list[str]) -> str | None:
    """"refurbished" / "used" / "display" / "tester" / "open_box" / "compatible" / "no_warranty" / "surplus" when the
    title says the item is not new; None for new. When it says several things the order of _CONDITION_ORDER decides."""
    found: set[str] = set()
    for i, w in enumerate(words):
        state = _CONDITION_WORDS.get(w)
        if state:
            found.add(state)
        elif w == "תצוגה" and not (i and words[i - 1] in _DISPLAY_IS_PRODUCT_AFTER):
            found.add("display")
        elif i + 1 < len(words) and (w, words[i + 1]) in _CONDITION_PAIRS:
            found.add(_CONDITION_PAIRS[(w, words[i + 1])])
        elif w in _COMPATIBLE and not _CONSUMABLES.isdisjoint(words) and _ORIGINAL.isdisjoint(words):
            found.add("compatible")                      # a compatible toner is not the manufacturer's toner
        elif w in _TESTER_WORDS and not _PERFUME_WORDS.isdisjoint(words):
            found.add("tester")
    for state in _CONDITION_ORDER:
        if state in found:
            return state
    return None


def _group_key(title: str) -> str:
    """Offers with the same key are the same model: the model code, or the whole title when it has none."""
    return model_key(title) or "title:" + _NOT_KEY.sub("", title.lower())


_NOT_KEY = re.compile(r"[^a-z0-9א-ת]")
_PLURALS = ("ים", "ות")


def _add(postings: dict, key, row: int) -> None:
    """key -> the rows that have it, ascending. A key seen once holds a bare int: most keys are one-off model codes."""
    have = postings.get(key)
    if have is None:
        postings[key] = row
    elif have.__class__ is int:
        postings[key] = array("i", (have, row))
    else:
        have.append(row)


def _pack(postings: dict, keys: list) -> tuple[array, array]:
    """Flatten {key: rows} into one array of row numbers plus where each key's rows start (keys in the given order)."""
    starts = array("i", [0])
    rows = array("i")
    for key in keys:
        have = postings[key]
        if have.__class__ is int:
            rows.append(have)
        else:
            rows.extend(have)
        starts.append(len(rows))
    return starts, rows


class _WordTable:
    """word -> rows, kept as sorted UTF-8 words in one bytes object and all row numbers in one array.

    A Python dict of 400,000 words costs about 100 MB; this costs about 25 bytes a word and is found by binary search.
    """
    __slots__ = ("text", "at", "starts", "rows", "size")

    def __init__(self, postings: dict) -> None:
        keys = sorted(postings, key=_utf8)
        encoded = [_utf8(k) for k in keys]
        self.at = array("i", [0])
        for e in encoded:
            self.at.append(self.at[-1] + len(e))
        self.text = b"".join(encoded)
        self.starts, self.rows = _pack(postings, keys)
        self.size = len(keys)

    def find(self, word: str) -> int:
        key = _utf8(word)
        text, at = self.text, self.at
        lo, hi = 0, self.size
        while lo < hi:
            mid = (lo + hi) >> 1
            if text[at[mid]:at[mid + 1]] < key:
                lo = mid + 1
            else:
                hi = mid
        return lo if lo < self.size and text[at[lo]:at[lo + 1]] == key else -1

    def span(self, word: str) -> tuple[array, int, int] | None:
        i = self.find(word)
        return (self.rows, self.starts[i], self.starts[i + 1]) if i >= 0 else None

    def items(self):
        """(word, how many rows) for every word."""
        text, at, starts = self.text, self.at, self.starts
        for i in range(self.size):
            yield text[at[i]:at[i + 1]].decode("utf-8", "surrogatepass"), starts[i + 1] - starts[i]


def _utf8(word: str) -> bytes:
    return word.encode("utf-8", "surrogatepass")


class _NumberTable:
    """number -> rows, the numbers sorted in one array."""
    __slots__ = ("values", "starts", "rows")

    def __init__(self, postings: dict) -> None:
        keys = sorted(postings)
        self.values = array("d", keys)
        self.starts, self.rows = _pack(postings, keys)

    def span(self, value: float) -> tuple[array, int, int] | None:
        i = bisect_left(self.values, value)
        if i < len(self.values) and self.values[i] == value:
            return self.rows, self.starts[i], self.starts[i + 1]
        return None

    def spans_near(self, value: float, tol: float) -> list[tuple[array, int, int]]:
        starts = self.starts
        return [(self.rows, starts[i], starts[i + 1]) for i, v in enumerate(self.values) if abs(v - value) <= tol]


_LOG_LIMIT = 20


def _log(text: str) -> None:
    print(f"[Catalog] {text}", flush=True)


class _Index:
    """Everything a search needs to match and rank, in flat arrays indexed by row number (rows in database order).

    What is only shown (title, link, image, store name, specs) stays in SQLite and is read by rowid for the
    dozen rows that end up in the answer.
    """
    __slots__ = ("n", "rowid", "guard", "price", "total", "group", "store", "stores", "first", "vertical", "verticals",
                 "words", "stems", "numbers", "units", "vocab", "vocab_by_letter", "by_store", "last_crawl", "apparel", "sound", "heads", "skipped", "fee_known", "typ", "role", "brand_rows", "type_rows", "barcode_rows", "rank", "type_floor")

    def __len__(self) -> int:
        return self.n


class _Catalogue:
    """The loaded database: electronics and everything like it in one index, fashion and sports in another.
    The two never share a word list, a vocabulary or a rule, so adding clothes cannot change an appliance search."""
    __slots__ = ("electronics", "apparel", "n", "mtime", "problems")


class _Builder:
    """Collects the rows of one index. This class holds the electronics rules; `_ApparelBuilder` the fashion ones."""
    apparel = False

    def __init__(self) -> None:
        self.n = 0
        self.rowid, self.guard = array("q"), array("I")
        self.price, self.total = array("d"), array("d")
        self.group, self.store_of, self.vertical_of = array("i"), array("H"), array("H")
        self.first_word: list[str | None] = []
        self.store_ids: dict[str, int] = {}
        self.vertical_ids: dict = {}
        self.group_ids: dict[str, int] = {}
        self.words_p: dict[str, object] = {}
        self.stems_p: dict[str, object] = {}
        self.numbers_p: dict[float, object] = {}
        self.units_p: dict[str, dict[float, object]] = {}
        self.by_store: dict[str, int] = {}
        self.newest = 0
        self.intern_first: dict[str, str] = {}
        self.coded: dict[tuple, dict[tuple, str]] = {}          # (code, condition, storage) -> traits seen -> group key
        self.own = array("i")                                   # per row: the group it has by its title alone
        self.dead: set[int] = set()                             # rows that failed: kept as unreachable placeholders
        self.fee_known = array("b")                             # per row: the store publishes its delivery fee
        self.typ = array("H")                                   # per row: its product type's number in meaning.TYPER.ids + 1, 0 = none
        self.role = array("b")                                  # per row: 0 the product itself, 1 an accessory or part, 2 unknown
        self.brand_rows: dict[str, array] = {}                  # brand id -> the rows whose title or brand field names it
        self.type_rows: dict[int, array] = {}                   # type number -> the rows that are products of that type
        self._t, self._r = 0, 2
        self.names: list = []                                   # per row with a code: its Latin name words, else None
        self.barcoded: set[int] = set()                         # groups keyed by a barcode
        self.set_of_barcode: dict[str, str] = {}                # "barcode|condition" -> the toy set key a store gave it
        self.category_words: dict[str, set] = {}                # a category path -> its facet words
        self.store_facet: dict[str, tuple] = {}                 # store -> the facets of its name ("הום סינמה", "homecinema" …)
        self.store_words: dict[str, list] = {}                  # store -> the words of its name that find its products
        self.second: dict[tuple, set] = {}                      # (a second code, product type) -> the main codes seen with it
        self.problems = 0

    def recover(self, row: tuple, before: int, exc: BaseException) -> None:
        """`add` failed for one product. Whatever it wrote is completed or neutralised so that every per-row table
        keeps one entry per row: a row that was already registered stays; one that was not becomes an unreachable
        placeholder, and at `finish` it is taken out of every word list."""
        self.problems += 1
        if self.problems <= _LOG_LIMIT:
            _log(f"skipped a product while indexing (store={row[1]!r}, sku={row[3]!r}): {type(exc).__name__}: {exc}")
        n = before
        if self.n == before:                             # never registered: placeholder, unreachable
            self.dead.add(n)
            self.n = n + 1
        fill = ((self.rowid, -1), (self.guard, 0), (self.price, 0.0), (self.total, 0.0), (self.fee_known, 0), (self.typ, 0), (self.role, 2), (self.group, -(n + 1)),
                *(((self.names, None),) if not self.apparel else ()),
                (self.store_of, 0), (self.vertical_of, 0), (self.first_word, None))
        for seq, filler in fill:
            del seq[self.n:]
            while len(seq) < self.n:
                seq.append(filler)
        if not self.apparel:
            del self.own[self.n:]
            while len(self.own) < self.n:
                self.own.append(self.group[len(self.own)])

    def _purge_dead(self) -> None:
        """Take the placeholder rows out of every word, number and unit list."""
        dead = self.dead
        if not dead:
            return

        def purge(postings: dict) -> None:
            for key in list(postings):
                have = postings[key]
                if have.__class__ is int:
                    if have in dead:
                        del postings[key]
                else:
                    kept = array("i", (r for r in have if r not in dead))
                    if kept:
                        postings[key] = kept
                    else:
                        del postings[key]
        for table in (self.words_p, self.stems_p, self.numbers_p, *self.units_p.values()):
            purge(table)
        for brand, rows in list(self.brand_rows.items()):
            self.brand_rows[brand] = array("i", (r for r in rows if r not in dead))
        for kind, rows in list(self.type_rows.items()):
            self.type_rows[kind] = array("i", (r for r in rows if r not in dead))

    def add(self, rid, store, store_name, sku, title, row_price, vertical, updated, specs, brand, category, attrs,
            url=None) -> None:
        n = self.n
        words_p = self.words_p
        title = clean_text(title)
        words = _words(title)
        seen = set(words)
        for w in seen:
            have = words_p.get(w)
            if have is None:
                words_p[w] = n
            elif have.__class__ is int:
                words_p[w] = array("i", (have, n))
            else:
                have.append(n)
        for w in {w[:-2] for w in seen if len(w) > 4 and w.endswith(_PLURALS)} - seen:
            _add(self.stems_p, w, n)                 # a plural's stem, where the title lacks the singular itself
        facts: set[str] = set()
        for i, w in enumerate(words):
            if w in _FOR and i + 1 < len(words):
                facts.add(_FACET + "f:" + words[i + 1])                  # "for iphone": made for it, not it
        named = not seen.isdisjoint(_LINE_STARTS) or any(w[:1] == "ל" and w[1:] in _LINE_STARTS for w in seen)
        for at, line in _lines_in(words, every=True) if named else ():
            marks = _LINE_WORDS[line]
            accessory_at = next((i for i, w in enumerate(words)
                                 if w in marks and not (i and words[i - 1] in _NOT_AN_ACCESSORY_AFTER)), -1)
            if accessory_at >= 0:
                facts.add(_FACET + ("a:" if accessory_at < at else "u:") + line)
        if category and any(c.isdigit() for c in category):
            for part in category.split(" > "):                           # a part number kept only there: "MFHP4ZM/A"
                if 6 <= len(part) <= 24 and " " not in part and part.isascii() and any(c.isdigit() for c in part)                         and any(c.isalpha() for c in part):
                    facts.update(w for w in _words(part) if w not in seen)
        if "playstation" in seen or "פלייסטיישן" in seen:                 # "PlayStation 5" is also "PS5", and the other way round
            for i, w in enumerate(words[:-1]):
                if w in ("playstation", "פלייסטיישן") and words[i + 1] in ("4", "5"):
                    facts.add("ps" + words[i + 1])
        if _TYPE_WORDS and named:
            for _, line in _lines_in(words, every=True):
                kind = _LINE_TYPE.get(line)
                if kind in _TYPE_WORDS and _names_its_type(words, kind):
                    facts.add(_FACET + "e:" + kind)
        try:
            for line, run in _model_runs(words).items():
                facts.add(_FACET + "x:" + line + ":" + " ".join(run))
        except Exception:                                # noqa: BLE001 — a title without a readable model has no run
            pass
        # A brand that only the brand field names (KARE, Djeco, ד"ר גב) is searched like a title word. The store's
        # category is kept apart, as facets: it helps only a query that the titles alone do not answer. The whole
        # store name is one facet: "שמרת הזורע" finds that shop's products.
        if brand:
            try:
                for w in _words(brand)[:6]:
                    if w not in seen:
                        facts.add(w)
            except Exception:                            # noqa: BLE001
                pass
        if category and isinstance(category, str) and vertical not in (None, "electronics"):   # used only there: _find_wider
            forms = self.category_words.get(category)
            if forms is None:
                forms = set()
                try:
                    for w in _words(category)[:24]:
                        if len(w) >= 2 and not w.isdigit():
                            forms.add(_FACET + "y:" + w)
                            if len(w) > 4 and w.endswith(_PLURALS):
                                forms.add(_FACET + "y:" + w[:-2])
                            elif len(w) > 3 and w.endswith("י"):       # "משחקי קופסא": "משחק"
                                forms.add(_FACET + "y:" + w[:-1])
                except Exception:                        # noqa: BLE001
                    forms = set()
                if len(self.category_words) < 50000:
                    self.category_words[category] = forms
            facts.update(forms)
        if store_name and isinstance(store_name, str):
            shop = self.store_facet.get(store)
            if shop is None:
                try:
                    named = _words(store_name)
                    forms_of = {" ".join(named), " ".join(_words(store or "")), " ".join(w for w in named if "א" <= w[0] <= "ת"),
                                " ".join(w for w in named if w.isascii()), "".join(w for w in named if w.isascii())}
                    shop = self.store_facet[store] = tuple(_FACET + "S:" + f for f in forms_of if f and len(f) >= 3)
                except Exception:                        # noqa: BLE001
                    shop = self.store_facet[store] = ()
            facts.update(shop)
            if words and set(words) <= set(_words(store_name) + _words(store or "")):
                facts.add(_FACET + "J:")                 # the title is the shop's name ("אושר מחשבים וסלולר"): no product named
            # A shop that is a brand (KARE, ד"ר גב, Djeco's importer): its name's own words find its products, as a
            # brand word in the title would. Not in electronics, where shop names are made of product words ("מחסני חשמל").
            if vertical not in (None, "electronics"):
                named = self.store_words.get(store)
                if named is None:
                    try:
                        named = [w for w in _words(store_name) if w not in _SHOP_NAME_FILLERS and len(w) >= 2]
                    except Exception:                    # noqa: BLE001
                        named = []
                    named = self.store_words[store] = named if len(named) <= 3 else []
                facts.update(named)
        for w in facts:
            _add(words_p, w, n)
        numbers, units = _read_sizes(words, specs or "")
        for value in numbers:
            if value == value:                       # a title word "nan" never equals a number that is asked for
                _add(self.numbers_p, value, n)
        for unit, values in units.items():
            per_unit = self.units_p.setdefault(unit, {})
            for value in set(values):
                if value == value:
                    _add(per_unit, value, n)
        fee = shipping.delivery(store, row_price, title, (units.get("אינץ") or [None])[0])[0]
        state = _condition_of(words, url, specs, category) if _surplus_category(category) or not seen.isdisjoint(_CONDITION_STARTS) or (
            url and any(m in url.lower() for m in _URL_MARKS)) or (specs and "תואם" in specs) else None
        if state:                                        # never one store's offer of the new model
            _add(words_p, _FACET + "k:", n)
            _add(words_p, _FACET + "k:" + state, n)
        own = "title:" + _NOT_KEY.sub("", title.lower()) + "|" + (state or "")
        codes = _codes(title)
        if not codes and isinstance(specs, str) and specs:
            told = _SPEC_MODEL.search(specs)
            spec = told.group(1) if told else (specs.strip() if " " not in specs.strip() and len(specs.strip()) <= 30 else "")
            codes = _codes(spec) if spec else []
        code = codes[0] if codes else None
        barcode = None
        try:
            # One store number in ten of 13 digits passes the check digit by chance (Shopify ids): a bare `sku` counts
            # as a barcode only where barcodes are the vertical's first key; a field that says "ean" counts everywhere.
            barcode = _barcode(sku, specs, attrs, ITEM_KEYS.get(vertical, _DEFAULT_ITEM_KEYS)[0] == "barcode",
                               vertical in _BARCODE_INSIDE_SKU)
        except Exception:                                # noqa: BLE001 — an odd field is just no barcode
            barcode = None
        if barcode:
            _add(words_p, barcode.lstrip("0"), n)        # typed or scanned, it finds the product
            if ITEM_KEYS.get(vertical, _DEFAULT_ITEM_KEYS)[0] != "barcode" and code:
                barcode = None                           # this vertical trusts the model code first
        toy_set = _toy_set(words) if vertical == "games" else None     # the set number before a barcode: some stores carry one, some not
        if toy_set:                                      # "לגו 10281" in every store: one item, the set number names it
            code = None
            self.names.append(None)
            key = "set:" + toy_set + "|" + (state or "")
            if barcode:                                  # its barcode leads a store that names no set number to the same card
                self.set_of_barcode.setdefault(barcode + "|" + (state or ""), key)
        elif barcode:                                    # one barcode is one item in every store; condition and bundles apart
            code = None
            self.names.append(None)
            key = "ean:" + barcode + "|" + (state or "") + "|" + ("refill" if _REFILL.search(title) else "pack" if _BUNDLE.search(title) else "")
        elif code:                                       # same code, and nothing in the two titles that contradicts
            storage, maker, kind, colour = _traits(words, brand or "")
            tier = _tier_after(title, code)
            if tier:
                code += "+" + tier                       # a different model under the same code
            elif _is_part_number(code):                  # a full part number is one product, whatever else is written
                storage = colour = ""
            for other in codes[1:]:                      # "LaserJet M110w (7MD66F)": two names of one product
                self.second.setdefault((other, kind), set()).add(code)
            self.names.append(tuple(sorted({w for w in words if w.isascii() and w.isalpha() and len(w) >= 3
                                            and w not in _BRAND_OF and w not in _COLOUR_OF and w not in _LINE_KEY_DROP})))
            key = "|".join((code, state or "", storage, maker, kind, colour))
            self.coded.setdefault((code, state, storage), {})[(maker, kind, colour)] = key
        else:
            self.names.append(None)
            key = _line_key(words, brand or "") or own
            if key is not own:
                key += "|" + (state or "")
        if meaning.ENABLED:                              # what the title is, and whose it is: used to rank a short query
            try:
                tid, role = meaning.TYPER.classify(title, row_price)
                self._t, self._r = meaning.TYPER.number.get(tid, 0), (0 if role == "product" else 1 if role in ("accessory", "part") else 2)
                if self._r == 0:                         # 3: a product, but its title opens with another noun; 4: "X ל-Y"
                    self._r = (0, 3, 4)[meaning.doubtful()]
                if self._r == 0 and state:               # 5: a product in another condition (refurbished, used, display …)
                    self._r = 5
                for brand_id in meaning.brands_of(title, brand):
                    self.brand_rows.setdefault(brand_id, array("i")).append(n)
                if self._t and self._r in (0, 3, 4, 5):
                    self.type_rows.setdefault(self._t, array("i")).append(n)
            except Exception:                            # noqa: BLE001 — a title the classifier cannot read is just untyped
                self._t, self._r = 0, 2
        self._row(rid, store, store_name, sku, row_price, vertical, updated, key, fee, words)
        if barcode:
            self.barcoded.add(self.group[n])
        self.own.append(self.group_ids.setdefault(own, len(self.group_ids)) if code else self.group[n])

    def _row(self, rid, store, store_name, sku, row_price, vertical, updated, key, fee, words) -> None:
        gid = self.group_ids.get(key)
        if gid is None:
            gid = self.group_ids[key] = len(self.group_ids)
        sid = self.store_ids.get(store)
        if sid is None:
            sid = self.store_ids[store] = len(self.store_ids)
        vid = self.vertical_ids.get(vertical)
        if vid is None:
            vid = self.vertical_ids[vertical] = len(self.vertical_ids)
        self.rowid.append(rid)
        self.guard.append(_stale_guard(sku))
        self.price.append(row_price)
        self.total.append(row_price + (fee or 0))
        self.fee_known.append(fee is not None)
        self.typ.append(self._t)
        self.role.append(self._r)
        self._t, self._r = 0, 2
        self.group.append(gid)
        self.store_of.append(sid)
        self.vertical_of.append(vid)
        self.first_word.append(self.intern_first.setdefault(words[0], words[0]) if words else None)
        self.by_store[store_name] = self.by_store.get(store_name, 0) + 1
        if updated is not None and updated > self.newest:
            self.newest = updated
        self.n += 1

    def _settle_groups(self) -> None:
        """Rows that share a code are one model where brand, type and colour do not contradict (a title that names
        none of them joins the one the others name). A group whose prices across stores differ by more than
        `_MAX_PRICE_RATIO` is not one product: its rows go back to standing by their own titles."""
        group, ids = self.group, self.group_ids
        if self.set_of_barcode:                          # a toy's barcode group and its set-number group are one card
            joins = {}
            for key, gid in ids.items():
                if key.startswith("ean:"):
                    head = key[4:].rsplit("|", 1)[0]     # "barcode|condition", the bundle mark left out
                    target = self.set_of_barcode.get(head)
                    if target in ids and not key.endswith(("|pack", "|refill")):
                        joins[gid] = ids[target]
            if joins:
                for n, g in enumerate(group):
                    if g in joins:
                        group[n] = joins[g]
        self.set_of_barcode = {}
        if not self.coded:
            return
        # "M110W" alone joins "7MD66F" when titles of the same product type carry both, and only one main code
        by_code: dict[str, list] = {}
        for entry in self.coded:                         # index once: the join below must not scan every code per name
            by_code.setdefault(entry[0], []).append(entry)
        for (other, kind), mains in self.second.items():
            if len(mains) != 1 or other not in by_code:
                continue
            main = next(iter(mains))
            for entry in by_code[other]:
                target = self.coded.get((main, entry[1], entry[2]))
                if target is None:
                    continue
                traits = self.coded[entry]
                for t, key in list(traits.items()):
                    if t[1] == kind and t not in target:
                        target[t] = key
                        del traits[t]
        self.second = None
        merge: dict[int, int] = {}
        for entry, traits in self.coded.items():
            if len(traits) < 2:
                continue
            stated = [{t[i] for t in traits if t[i]} for i in range(3)]
            kinds = sorted(stated[1])                    # two names of one kind of product do not contradict
            if len(entry[0]) >= 8:                       # a long model code names one product whoever calls it a "מסך" or a TV
                near = {k: kinds[0] for k in kinds}
            else:
                near = {k: next(o for o in kinds if taxo.same_kind(k, o)) for k in kinds}
            stated[1] = set(near.values())
            colours = sorted(stated[2])                  # "black/grey" and "grey": one colour named more fully
            if len(colours) > 1 and set.intersection(*(set(c.split("/")) for c in colours)):
                shade = {c: colours[0] for c in colours}
                stated[2] = {colours[0]}
            else:
                shade = {c: c for c in colours}
            only = [next(iter(x)) if len(x) == 1 else "" for x in stated]
            first: dict[tuple, int] = {}
            for t, key in traits.items():
                if key not in ids:                       # its row failed before it was registered
                    continue
                t = (t[0], near.get(t[1], ""), shade.get(t[2], t[2]))
                target = first.setdefault(tuple(t[i] or only[i] for i in range(3)), ids[key])
                if target != ids[key]:
                    merge[ids[key]] = target
        if merge:
            for n, g in enumerate(group):
                if g in merge:
                    group[n] = merge[g]
        coded = {merge.get(ids[key], ids[key]) for traits in self.coded.values() for key in traits.values() if key in ids}
        own = self.own
        exact = {merge.get(ids[key], ids[key]) for traits in self.coded.values() for key in traits.values()
                 if key in ids and _is_part_number(key.split("|", 1)[0])}
        exact |= self.barcoded                           # a barcode too is one exact item: only a far-off offer leaves it
        for by_code in (True, False):                    # first what a code put together, then whatever still is
            low: dict[int, float] = {}
            high: dict[int, float] = {}
            stores: dict[int, int] = {}
            price, store_of = self.price, self.store_of
            for n, g in enumerate(group):
                if g in coded or not by_code:
                    p = price[n]
                    if g not in low:
                        low[g] = high[g] = p
                        stores[g] = store_of[n]
                    else:
                        if p < low[g]:
                            low[g] = p
                        elif p > high[g]:
                            high[g] = p
                        if stores[g] != store_of[n]:
                            stores[g] = -1               # more than one store
            apart = {g for g in low if stores[g] == -1
                     and high[g] > low[g] * (_MAX_PART_PRICE_RATIO if g in exact else _MAX_PRICE_RATIO)}
            if apart:
                # A group whose offers lie far apart loses only the offers far from its middle price (one ₪3,850 offer
                # of QE85Q60D among ₪7,699–9,990 ones, 2026-12-11: the whole group used to fall apart into seven cards);
                # the stores that agree stay compared. A part number keeps a tighter range than a model code. A group
                # with two offers has no middle: it falls apart as before.
                middle: dict[int, float] = {}
                counted: dict[int, int] = {}
                for g in group:
                    if g in apart:
                        counted[g] = counted.get(g, 0) + 1
                trimmed = {g for g in apart if g in exact or (by_code and counted.get(g, 0) >= 3)}
                if trimmed:
                    seen: dict[int, list[float]] = {}
                    for n, g in enumerate(group):
                        if g in trimmed:
                            seen.setdefault(g, []).append(price[n])
                    for g, ps in seen.items():
                        ps.sort()
                        middle[g] = ps[len(ps) // 2]
                for n, g in enumerate(group):
                    if g in apart:                       # back to its own title; if that too is shared and far apart, alone
                        ratio = _MAX_PART_PRICE_RATIO if g in exact else _MAX_PRICE_RATIO
                        if g in middle and middle[g] <= price[n] * ratio and price[n] <= middle[g] * ratio:
                            continue
                        group[n] = own[n] if by_code and own[n] != g else -(n + 1)
        self._split_contradicting_names(coded)

    def _split_contradicting_names(self, coded: set) -> None:
        self.code_of = {self.group_ids[key]: key.split("|", 1)[0] for traits in self.coded.values()
                        for key in traits.values() if key in self.group_ids}
        """A code shared by different models ("240NG" is the size of Tadiran's Solo, Apollo and Alpha Pro alike):
        when two stores' titles under one code both name the model in Latin letters and have no name word in common,
        the code is not a model, and its rows go back to standing by their own titles. Words that appear in many
        titles ("inverter", "wifi", "smart") are not model names and are left out of the comparison."""
        group, store_of, own, names = self.group, self.store_of, self.own, self.names
        common = max(50, self.n // 200)                  # a word in more than 0.5% of titles is no model name
        words_p = self.words_p

        def frequent(w: str) -> bool:
            have = words_p.get(w)
            return have is not None and have.__class__ is not int and len(have) > common
        members: dict[int, list[int]] = {}
        for n, g in enumerate(group):
            if g in coded and names[n]:
                members.setdefault(g, []).append(n)
        broken = set()
        for g, rows in members.items():
            if len({store_of[n] for n in rows}) < 2 or not _SIZE_LIKE_CODE.match(self.code_of.get(g, "")):
                continue
            sets = {frozenset(w for w in names[n] if not frequent(w)) for n in rows}
            sets.discard(frozenset())
            sets = list(sets)
            if any(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:]):
                broken.add(g)
        if broken:
            for n, g in enumerate(group):
                if g in broken:
                    group[n] = own[n]
        self.split_by_names = len(broken)
        self.coded = self.own = None

    def finish(self) -> _Index:
        self._purge_dead()
        if not self.apparel:
            kept = array("i", self.group)
            try:
                self._settle_groups()
            except Exception as exc:                     # no store comparison by code this time; the search still works
                self.problems += 1
                self.group = kept
                _log(f"grouping by model code failed, products stay grouped by title: {type(exc).__name__}: {exc}")
                traceback.print_exc()
            self.coded = self.own = self.names = None
        ix = _Index()
        ix.skipped = len(self.dead)
        ix.fee_known = self.fee_known
        ix.typ, ix.role, ix.brand_rows, ix.type_rows = self.typ, self.role, self.brand_rows, self.type_rows
        by_type: dict[int, list] = {}
        for r in range(self.n):                          # the price of a "sure" product, per type: the floor of a real one
            if self.role[r] == 0 and self.typ[r]:
                by_type.setdefault(self.typ[r], []).append(self.price[r])
        ix.type_floor = {t: sorted(v)[len(v) // 2] * _PICK_PRICE_SHARE for t, v in by_type.items() if len(v) >= 5}
        ix.apparel = self.apparel
        ix.n = self.n
        ix.rowid, ix.guard, ix.price, ix.total, ix.group = self.rowid, self.guard, self.price, self.total, self.group
        ix.rank = getattr(self, "rankf", None)
        # every row of a barcode group, so that a search that finds one store's name for the item shows them all
        ix.barcode_rows = {}
        if self.barcoded:
            wanted = self.barcoded
            for n, g in enumerate(self.group):
                if g in wanted and n not in self.dead:
                    ix.barcode_rows.setdefault(g, array("i")).append(n)
            ix.barcode_rows = {g: rows for g, rows in ix.barcode_rows.items() if len(rows) > 1}
        ix.store, ix.vertical = self.store_of, self.vertical_of
        ix.stores = list(self.store_ids)
        ix.verticals = self.vertical_ids
        ix.by_store, ix.last_crawl = self.by_store, self.newest
        self.group_ids = self.intern_first = None
        ix.words = _WordTable(self.words_p)
        self.words_p = None
        ix.stems = _WordTable(self.stems_p)
        self.stems_p = None
        ix.numbers = _NumberTable(self.numbers_p)
        ix.units = {unit: _NumberTable(p) for unit, p in self.units_p.items()}
        find = ix.words.find
        first_ids = {w: find(w) for w in set(self.first_word) if w is not None}
        ix.first = array("i", [first_ids[w] if w is not None else -1 for w in self.first_word])
        starts: dict[str, int] = {}
        for w in self.first_word:
            if w is not None:
                starts[w] = starts.get(w, 0) + 1
        ix.heads = {w for w, c in starts.items() if c >= 10}             # words that name a kind of product

        # The spelling vocabulary: words (or their stems) of 3+ letters without digits that at least 3 products carry.
        counts: dict[str, int] = {}
        for table in (ix.words, ix.stems):
            for w, rows in table.items():
                if len(w) >= 3 and w[0] != _FACET and not any(c.isdigit() for c in w):
                    counts[w] = counts.get(w, 0) + rows
        ix.vocab = {w for w, c in counts.items() if c >= 3}
        # Latin words by how they sound, most common first: lets "לוגיטק" find "logitech" without a list of brands
        by_sound: dict[str, list[tuple[int, str]]] = {}
        for w, c in counts.items():
            if c >= 3 and w.isascii() and w.isalpha():
                key = _latin_key(w)
                if len(key) >= 2:
                    by_sound.setdefault(key, []).append((c, w))
        ix.sound = {key: tuple(w for _, w in sorted(found, reverse=True)[:3]) for key, found in by_sound.items()
                    if len(key) >= 3 or max(found)[0] >= 8}
        by_letter: dict[str, dict[int, list[str]]] = {}
        for w in ix.vocab:
            by_letter.setdefault(w[0], {}).setdefault(len(w), []).append(w)
        ix.vocab_by_letter = by_letter
        return ix


_FACET = "\x01"       # starts every key that is a fact about the product rather than a word of its title


class _RankFacts:
    """The few facts of a fashion product that apparel.rank_key() reads, kept per row so that ranking needs no
    second reading of the title at query time."""
    __slots__ = ("accessory", "kids", "head_type", "types", "title_types")

    def __init__(self, accessory, kids, head_type, types, title_types) -> None:
        self.accessory, self.kids, self.head_type, self.types, self.title_types = accessory, kids, head_type, types, title_types


_NO_RANK_FACTS = _RankFacts(False, False, None, frozenset(), frozenset())


class _ApparelBuilder(_Builder):
    """Fashion, shoes and sports. Beside the title's words, every row is listed under what it is:
    brand, colours (and main colour), gender, type, sizes in stock, sizes merely listed, model numbers."""
    apparel = True

    def __init__(self) -> None:
        super().__init__()
        self.store_brand: dict[str, str | None] = {}
        self.store_words: dict[str, list[str]] = {}
        self.unbranded: list[tuple[int, list[str]]] = []         # rows without a brand, with the identities their SKUs suggest
        self.group_facts: dict[int, tuple] = {}                  # group -> (brand, colours, main colours) of a row that knows them
        self.lacking: list[int] = []                             # rows with an identity but no brand or no colour
        self.late: dict[str, list[int]] = {}
        self.rankf: list = []                                    # per row: what apparel.rank_key() reads of a product
        self.rank_seen: dict[tuple, _RankFacts] = {}

    def add(self, rid, store, store_name, sku, title, row_price, vertical, updated, specs, brand, category, attrs,
            url=None) -> None:
        n = self.n
        words_p = self.words_p
        title = clean_text(title)
        if store not in self.store_brand:
            self.store_brand[store] = apparel.store_brand(store_name or "")
        f = apparel.describe(title, brand or "", category or "", attrs or "", self.store_brand[store])
        words = apparel.tokens(title)
        seen = set(words)
        if f.rule in ("code", "sku"):                    # a search for the style code finds the product
            seen.update(apparel.tokens(f.identity.split(":", 2)[1]))
        numbered: set[str] = set()
        keys = set(seen)
        keys.update(self.store_words.setdefault(store, apparel.tokens(store_name or "")))   # "רנואר", "fox": the shop's name finds its products
        if f.brand:
            keys.add(_FACET + "b:" + f.brand)
        keys.update(_FACET + "c:" + c for c in f.colours)
        keys.update(_FACET + "p:" + c for c in f.main_colours)
        keys.update(_FACET + "g:" + g for g in (f.genders or ("?",)))
        keys.update(_FACET + "t:" + t for t in f.types)
        keys.update(_FACET + "n:" + t for t in f.title_types)      # the title itself names the type
        keys.update(_FACET + "s:" + x for x in f.in_stock)
        keys.update(_FACET + "u:" + x for x in f.listed)
        if not f.sized:
            keys.add(_FACET + "u:*")
        keys.update(_FACET + "m:" + before + " " + number for before, number in f.models)
        for w in keys:
            have = words_p.get(w)
            if have is None:
                words_p[w] = n
            elif have.__class__ is int:
                words_p[w] = array("i", (have, n))
            else:
                have.append(n)
        for w in {w[:-2] for w in seen if len(w) > 4 and w.endswith(_PLURALS)} - seen:
            _add(self.stems_p, w, n)
        for w in seen:
            if w[0].isdigit() and not (w[0] == "0" and len(w) > 1):      # "001" is a word, not the number 1
                try:
                    value = float(w)
                except ValueError:
                    continue
                if w not in numbered:
                    numbered.add(w)
                    _add(self.numbers_p, value, n)
        # Same item in another store = same identity. Without one (a store's own label) the row stands alone.
        key = f.identity or "#%d" % n
        fee = shipping.delivery(store, row_price, title, None)[0]
        self._row(rid, store, store_name, sku, row_price, vertical, updated, key, fee, words)
        del self.rankf[n:]
        while len(self.rankf) < n:
            self.rankf.append(None)
        facts = (bool(getattr(f, "accessory", False)), bool(getattr(f, "kids", False)), getattr(f, "head_type", None),
                 frozenset(f.types), frozenset(f.title_types))
        self.rankf.append(self.rank_seen.get(facts) or self.rank_seen.setdefault(facts, _RankFacts(*facts)))
        if f.identity:
            gid = self.group[n]
            if f.brand and f.colours and gid not in self.group_facts:
                self.group_facts[gid] = (f.brand, tuple(f.colours), tuple(f.main_colours))
            if not f.colours:
                self.lacking.append(n)
        elif not f.brand:
            candidates = apparel.code_candidates(attrs or "")
            if candidates:
                self.unbranded.append((n, candidates))

    def finish(self) -> _Index:
        """Before packing: a product whose store names no brand joins the identity that its SKU shares with a branded
        product of another store, and a product that lacks brand or colour takes them from its identity's partners."""
        if self.dead:
            self.unbranded = [(n, c) for n, c in self.unbranded if n not in self.dead]
            self.lacking = [n for n in self.lacking if n not in self.dead]
        late = self.late
        late_numbers: dict[float, list[int]] = {}
        for n, candidates in self.unbranded:
            known = [self.group_ids[c] for c in candidates if c in self.group_ids]
            if len(known) == 1:
                self.group[n] = known[0]
                self.lacking.append(n)
                identity = next(c for c in candidates if c in self.group_ids)
                brand = self.group_facts.get(known[0], (None,))[0] or identity.split(":")[0]
                late.setdefault(_FACET + "b:" + brand, []).append(n)
                for w in apparel.tokens(identity.split(":", 2)[1]):       # and is found by that style code
                    late.setdefault(w, []).append(n)
                    if w.isdigit() and w[0] != "0":
                        late_numbers.setdefault(float(w), []).append(n)
        for n in self.lacking:
            facts = self.group_facts.get(self.group[n])
            if facts:
                for c in facts[1]:
                    late.setdefault(_FACET + "c:" + c, []).append(n)
                for c in facts[2]:
                    late.setdefault(_FACET + "p:" + c, []).append(n)
        for postings, additions in ((self.words_p, late), (self.numbers_p, late_numbers)):
            for key, rows in additions.items():              # row lists must stay in ascending order
                have = postings.get(key)
                merged = set(rows)
                if have is not None:
                    merged.update((have,) if have.__class__ is int else have)
                postings[key] = array("i", sorted(merged))
        self.unbranded = self.lacking = self.group_facts = self.late = None
        return super().finish()


def _build(path: str) -> _Catalogue:
    electronics, clothes = _Builder(), _ApparelBuilder()
    collecting = gc.isenabled()
    gc.disable()                 # nothing here forms a cycle, and the collector otherwise doubles the load time
    con = sqlite3.connect(path)
    try:
        columns = [c[1] for c in con.execute("PRAGMA table_info(products)")]
        cur = con.execute(
            "SELECT rowid, " + _optional(columns, "store", "store_name", "sku", "title") + ", price, "
            + _optional(columns, "vertical", "updated_at", "specs", "brand", "category", "attrs", "url")
            + " FROM products WHERE " + ("in_stock = 1 AND " if "in_stock" in columns else "")
            + "typeof(price) IN ('integer', 'real') AND price > 0 ORDER BY rowid")
        for row in cur:
            builder = clothes if row[6] in APPAREL_VERTICALS else electronics
            before = builder.n
            try:
                builder.add(*row)
            except Exception as exc:                     # one odd product never stops the catalogue from loading
                builder.recover(row, before, exc)
    finally:
        con.close()
        if collecting:
            gc.enable()
    cat = _Catalogue()
    cat.mtime = os.path.getmtime(path)
    cat.electronics = electronics.finish()
    try:
        cat.apparel = clothes.finish() if clothes.n else None
    except Exception as exc:                             # fashion is optional: electronics is served without it
        _log(f"the fashion and sports index failed and is left out: {type(exc).__name__}: {exc}")
        traceback.print_exc()
        cat.apparel = None
    skipped = cat.electronics.skipped + (cat.apparel.skipped if cat.apparel is not None else 0)
    cat.n = cat.electronics.n + (clothes.n if cat.apparel is not None else 0) - skipped
    cat.problems = electronics.problems + clothes.problems
    if cat.problems:
        _log(f"loaded with {cat.problems} problem(s), {skipped} product(s) left out")
    return cat


_DEFAULTS = {"price": "price", "store_name": "''", "sku": "''", "title": "''", "vertical": "'electronics'", "updated_at": "0", "specs": "''",
             "brand": "''", "category": "''", "attrs": "''", "url": "''", "image": "NULL", "in_stock": "1", "store": "''"}


def _optional(columns: list, *names: str) -> str:
    """A select list in which a column the table lacks is replaced by its default value."""
    return ", ".join(name if name in columns else _DEFAULTS[name] for name in names)


class _RowsView:
    """Stands in for the old `_rows` list, for callers that only ask how many products are loaded."""

    def __len__(self) -> int:
        return _index.n if _index is not None else 0


_index: _Catalogue | None = None
_rows = _RowsView()
_vocab: set[str] = set()
_loaded_mtime = 0.0
_load_lock = threading.Lock()


def size() -> int:
    """How many products are loaded."""
    return len(_rows)


def load() -> int:
    """(Re)build the index from the database file. Searches keep answering from the previous one meanwhile."""
    waited = not _load_lock.acquire(False)
    if waited:
        _load_lock.acquire()
    try:
        if waited and _index is not None and os.path.exists(DB_PATH) and os.path.getmtime(DB_PATH) == _loaded_mtime:
            return _index.n                          # another thread loaded this very file while we waited
        return _load()
    finally:
        _load_lock.release()


def install(new_db_path: str) -> int:
    """Switch to a freshly downloaded database without a pause: index it where it is, then move it over
    DB_PATH and start answering from it. Until that moment searches are answered from the previous one."""
    global _index, _loaded_mtime, _vocab
    with _load_lock:
        try:
            ix = _build(new_db_path)
        except Exception as exc:
            _log(f"the new catalogue could not be indexed; still serving the previous one: {type(exc).__name__}: {exc}")
            traceback.print_exc()
            raise RuntimeError(f"catalogue not installed: {type(exc).__name__}: {exc}") from exc
        os.replace(new_db_path, DB_PATH)
        ix.mtime = os.path.getmtime(DB_PATH)
        _index, _vocab, _loaded_mtime = ix, ix.electronics.vocab, ix.mtime
        return ix.n


def _load() -> int:
    global _index, _loaded_mtime, _vocab
    if not os.path.exists(DB_PATH):
        _index = None
        return 0
    mtime = os.path.getmtime(DB_PATH)
    try:
        ix = _build(DB_PATH)
    except Exception as exc:                             # keep answering from what is loaded; retry when the file changes
        _loaded_mtime = mtime
        _log(f"loading {DB_PATH} failed; " + ("still serving the previous catalogue" if _index is not None else
             "no catalogue loaded") + f": {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return _index.n if _index is not None else 0
    _index, _vocab, _loaded_mtime = ix, ix.electronics.vocab, ix.mtime
    return ix.n


def _current() -> _Catalogue | None:
    """The loaded index, rebuilt first when the database file has changed."""
    if os.path.exists(DB_PATH) and os.path.getmtime(DB_PATH) != _loaded_mtime:
        if _index is None:
            load()
        elif _load_lock.acquire(False):              # someone else already reloading: answer from what is loaded
            try:
                if os.path.getmtime(DB_PATH) != _loaded_mtime:
                    _load()
            finally:
                _load_lock.release()
    return _index


def _word_spans(ix: _Index, q: str, aliases: dict = _ALIASES, prefixes: str = _HEB_PREFIXES) -> list[tuple[array, int, int]]:
    """Every list of rows that satisfies one query word: the word, its aliases, its stem, Hebrew one-letter prefixes."""
    forms = aliases.get(q, (q,))
    if len(q) >= 4 and q[0] in prefixes and q not in ix.vocab:           # query-side prefix: "בדלת" -> "דלת"
        forms = (*forms, q[1:])
    if len(q) >= 4 and q[0] == "ה" and q[1:] in ix.heads and q[1:] not in forms:   # "המקרר הכי זול": the fridge, any fridge
        forms = (*forms, q[1:])
    if q[:1] == "ל" and q[1:] in _LINE_OF and aliases is _ALIASES:        # "לאייפון" also means "for iPhone"
        forms = (*forms, *aliases.get(q[1:], (q[1:],)))
    spans = []
    wanted: set[str] = set()
    for form in forms:
        wanted.add(form)
        wanted.add(_stem(form))
    for w in wanted:                                  # the title has the word, or a plural of it
        for table in (ix.words, ix.stems):
            span = table.span(w)
            if span:
                spans.append(span)
    for form in set(forms):                           # Hebrew one-letter prefixes on the title side: "למקרר", "המקרר"
        for prefix in _HEB_PREFIXES:
            span = ix.words.span(prefix + form)
            if span:
                spans.append(span)
    return spans


def _main_words(ix: _Index, head: str | None, aliases: dict = _ALIASES) -> set[int]:
    """Ids of the first-words that make a title "the product itself" for this query ("מקרר ...", "מקררים ...")."""
    if not head:
        return set()
    head_forms = aliases.get(head, {head})
    bases = set(head_forms) | {_stem(head)}
    out = set()
    for first in bases | {b + s for b in bases for s in ("ים", "ות")}:
        if first in head_forms or _stem(first) in head_forms or _stem(first) == _stem(head):
            i = ix.words.find(first)
            if i >= 0:
                out.add(i)
    return out


_SHOP_NAME_FILLERS = frozenset("ישראל israel אונליין online חנות החנות store shop סטור רשת בעמ the il co קניות אתר האתר הרשמי רשמי official".split())


def _category_spans(ix: _Index, w: str) -> list[tuple[array, int, int]]:
    """Rows whose store category has the word ("קופסא" in "משחקי קופסא"), also read without a plural ending or a prefix."""
    forms = {w}
    if len(w) > 4 and w.endswith(_PLURALS):
        forms.add(w[:-2])
    if len(w) > 3 and w[0] in "להב":
        forms.add(w[1:])
    return [sp for sp in (ix.words.span(_FACET + "y:" + f) for f in forms) if sp]


def _match(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
           vertical: str | None, wide: bool, cap: tuple | None = None, also: dict | None = None, loose: bool = False) -> list[int]:
    """Rows that satisfy the whole query, ordered as results: the product itself before accessories, then by price.
    `loose`: a word may also be satisfied by the store's category of the product instead of its title."""
    needs: list[list[tuple[array, int, int]]] = []       # each entry: row lists of which a product must be in one
    for w in words:
        spans = _word_spans(ix, w)
        if len(w) > 3 and w.endswith("ה") and "א" <= w[0] <= "ת":    # a noun's construct form: "מנורה" is also "מנורת לילה"
            spans = spans + _word_spans(ix, w[:-1] + "ת")
        if loose:
            spans = spans + _category_spans(ix, w)
        for other in (also or {}).get(w, ()):             # the same word written another way
            spans = spans + _word_spans(ix, other)
        needs.append(spans)
    for n in plain_numbers:
        span = ix.numbers.span(n)
        needs.append([span] if span else [])
    for unit, value in measures:
        tol = value * _TOLERANCE.get(unit, 0.0)
        if wide:
            tol = max(tol * 2, value * 0.1)
        table = ix.units.get(unit)
        needs.append(table.spans_near(value, tol) if table else [])
    found = _rows_in_all(ix, needs, vertical)
    if cap is not None:
        total = ix.total
        low, high = cap
        found = [r for r in found if low <= total[r] <= high]
    hits = _Hits()
    if not found:
        return hits

    price = ix.price.__getitem__
    head = words[0] if words else None
    if head and len(head) >= 4 and head[0] == "ה" and head[1:] in ix.heads and head not in ix.heads:
        head = head[1:]                                  # "המקרר הכי זול": the fridge is a fridge
    # "כיסוי לאייפון", "מדף למקרר": the shopper asks for the accessory itself
    named = _lines_in(words, strict=True)
    line = named[0][1] if named else None
    marks = _LINE_WORDS.get(line, _ACCESSORY_WORDS) if line else _ACCESSORY_WORDS
    wants_accessory = any(w in marks or (len(w) >= 4 and w[0] == "ל" and (w[1:] in _LINE_STARTS or w[1:] in ix.vocab))
                          for w in words)

    def made_for(forms) -> set[int]:
        """Rows whose title says they are *for* the product: "לאייפון", "for iPhone", "ל-iPhone"."""
        spans = []
        for form in forms:
            spans += [span for span in (ix.words.span("ל" + form), ix.words.span(_FACET + "f:" + form)) if span]
        return _rows_of(spans)

    if line and not wants_accessory:
        # A product line: everything that is not an accessory is the product, wherever its name stands in the title.
        have = set(found)
        accessory = have & (made_for(_LINES[line]) | _rows_of([sp for sp in (ix.words.span(_FACET + "a:" + line),) if sp]))
        unsure = (have & _rows_of([sp for sp in (ix.words.span(_FACET + "u:" + line),) if sp])) - accessory
        clean = sorted(price(r) for r in found if r not in accessory and r not in unsure)
        if clean and unsure:                             # "… Case" after the name: an accessory only if it is priced like one
            limit = clean[len(clean) // 2] * _UNSURE_PRICE_SHARE
            accessory |= {r for r in unsure if price(r) < limit}
        main = [r for r in found if r not in accessory]
        rest: list[int] = []
        last = [r for r in found if r in accessory]
        kind = _LINE_TYPE.get(line)
        if kind in _TYPES_NAMED_IN_TITLE:
            span = ix.words.span(_FACET + "e:" + kind)
            named_rows = (_rows_of([span]) & set(main)) if span else set()
            if named_rows:                               # the console itself first; games and the rest after it
                rest = [r for r in main if r not in named_rows]
                main = [r for r in main if r in named_rows]
            else:
                hits.missing = taxo.TYPES.get(kind, {}).get("name_he") or None
    else:
        mains = _main_words(ix, head)
        first = ix.first
        main, rest = [], []
        for r in found:
            (main if first[r] in mains else rest).append(r)
        last = []
        if rest and head and not wants_accessory:        # "מתקן תלייה לסאונדבר" comes after every soundbar
            accessory = set(rest) & made_for([form for w in words for form in _ALIASES.get(w, (w,))])
            if accessory:
                last = [r for r in rest if r in accessory]
                rest = [r for r in rest if r not in accessory]
    for part in (main, rest, last):
        part.sort(key=price)
        hits.extend(part)
    # What comes after the ordinary products of the kind asked for, unless asked for by name:
    kind = head if head in _SPECIAL_KINDS or not head or head[0] != "ה" else head[1:]      # "המקרר הכי זול"
    kinds = [k for k in _SPECIAL_KINDS.get(kind, ()) if k not in words]
    special: set[int] = set()
    not_new: set[int] = set()
    if kinds and len(kinds) == len(_SPECIAL_KINDS[kind]):                  # special-purpose kinds: office, wine, pizza
        special |= _rows_of([span for span in (ix.words.span(k) for k in kinds) if span])
        unit, least = _ORDINARY_FROM.get(kind, ("", 0))                    # and miniatures: a 40-litre minibar
        table = ix.units.get(unit)
        if table and not measures:
            special |= _rows_of([(table.rows, table.starts[i], table.starts[i + 1])
                                 for i, v in enumerate(table.values) if v < least])
    if _condition(words) is None and not any(w in ("תצוגה", "יד") for w in words):   # refurbished, display, used
        span = ix.words.span(_FACET + "k:")
        if span:
            not_new = _rows_of([span]) & set(found)      # whatever the query: never ahead of the new units
    hits.special = (special & set(main)) | not_new if (special or not_new) else frozenset()
    hits.main, hits.last, hits.line = set(main), set(last), bool(line and not wants_accessory)
    return hits


class _Hits(list):
    """Matching rows in the order they are shown: the product itself, then other products, then accessories for it."""
    missing: str | None = None                           # the product type the query names, when none of it is in stock
    main: set = frozenset()
    last: set = frozenset()
    special: set = frozenset()
    line = False
    tiers: dict | None = None                            # row -> tier 0-4 of the query's meaning (see _rank)
    spread: tuple = ()                                   # product types whose first results alternate
    spread_per: int = 1
    spread_top: int = 99


def _rows_in_all(ix: _Index, needs: list[list[tuple[array, int, int]]], vertical: str | None) -> list[int]:
    """Rows that appear in at least one row list of every need, in row order."""
    if not all(needs):
        return []
    needs.sort(key=lambda spans: sum(hi - lo for _, lo, hi in spans))

    spans = needs[0]
    if len(needs) == 1 and len(spans) == 1:
        rows, lo, hi = spans[0]
        found = rows[lo:hi].tolist()                     # already in row order
    else:
        have: set[int] = set()
        for rows, lo, hi in spans:
            have.update(rows[lo:hi])
        for spans in needs[1:]:
            keep: set[int] = set()
            for rows, lo, hi in spans:
                if len(have) * 16 < hi - lo:             # few candidates against a long list: look each one up
                    for r in have:
                        i = bisect_left(rows, r, lo, hi)
                        if i < hi and rows[i] == r:
                            keep.add(r)
                else:
                    keep.update(have.intersection(rows[lo:hi]))
            have = keep
            if not have:
                return []
        found = sorted(have)                             # row order decides between equal prices, as it always did
    if vertical:
        vid = ix.verticals.get(vertical)
        if vid is None:
            return []
        of = ix.vertical
        found = [r for r in found if of[r] == vid]
    return found


def _slips(a: str, b: str, most: int) -> int:
    """How many single-letter slips (a letter added, dropped, changed, or two swapped) turn `a` into `b`; `most` + 1
    when more than `most`."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    before, row = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        now = [i]
        for j, cb in enumerate(b, 1):
            cost = min(row[j] + 1, now[j - 1] + 1, row[j - 1] + (ca != cb))
            if before is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        before, row = row, now
    return min(row[-1], most + 1)


def _strict_spelling_candidates(ix: _Index, word: str, aliases: dict) -> list[str]:
    """Fashion (FASHION_ENGINE_SPEC.md §4): a word nobody stocks is not bent into a word somebody stocks. A repair
    keeps the first letter and is one slip away for a word of up to five letters, two for a longer one; a colour or
    gender word is accepted only one slip away."""
    out = []
    most = 1 if len(word) <= 5 else 2
    for candidate in _spelling_candidates(ix, word, aliases):
        if candidate[:1] != word[:1]:
            continue
        slips = _slips(word, candidate, most)
        if slips > most or (slips > 1 and (candidate in _COLOUR_OF or candidate in _GENDER_WORDS)):
            continue
        out.append(candidate)
    return out


_GENDER_WORDS = frozenset("גברים נשים ילדים ילדות בנים בנות תינוקות גבר אישה נשי גברי לגברים לנשים לילדים men women kids boys girls".split())


def _spelling_candidates(ix: _Index, word: str, aliases: dict = _ALIASES) -> list[str]:
    """Catalogue words close to one it has never seen ("כביסא" -> "כביסה"); empty when the word is known."""
    if word in ix.vocab or word in aliases or len(word) < 4 or any(c.isdigit() for c in word):
        return []
    if word in taxo.BRAND_WORDS:                         # a brand we do not stock is not a typo: "נייקי" is not "נייבי"
        return []
    if any(b.get("how") == "alias" for b in forms.brand_of(word)) or forms.brand_spellings(word):   # "אקמול" is not "אמול"
        return []
    # Only words of a similar length can pass the 0.74 cutoff; difflib itself applies the same test first.
    pool = [w for size, bucket in ix.vocab_by_letter.get(word[0], {}).items()
            if 2.0 * min(size, len(word)) / (size + len(word)) >= _SPELLING_CUTOFF for w in bucket]
    found = difflib.get_close_matches(word, pool, n=4, cutoff=_SPELLING_CUTOFF)
    for letter in _SOUND_ALIKE.get(word[0], ""):         # tried after them: the same word with a sound-alike first letter
        twin = letter + word[1:]
        pool = [w for size, bucket in ix.vocab_by_letter.get(letter, {}).items()
                if 2.0 * min(size, len(word)) / (size + len(word)) >= _SPELLING_CUTOFF for w in bucket]
        found += [w for w in difflib.get_close_matches(twin, pool, n=2, cutoff=_SPELLING_CUTOFF) if w not in found]
    return found


_SPELLING_CUTOFF = 0.74


# Every way a shopper states a price: (kind, pattern, must the currency be written). A number followed by a unit is a
# size, not a price ("עד 65 אינץ"); without a currency word it must be 100 or more (10 when clothes are asked).
_CUR = r"(שקלים|שקל|ש\"ח|ש״ח|שח|₪|nis|ils)"
_PRICE_FORMS_EXTRA = (
    ("max", re.compile(r"(?<!\S)(?:ב|עד)?\s*-?\s*(\d[\d,]*)\s*" + _CUR + r"?\s*(?:או\s+פחות|ומטה|לכל\s+היותר)", re.IGNORECASE), False),
    ("min", re.compile(r"(?<!\S)(\d[\d,]*)\s*" + _CUR + r"?\s*(?:ומעלה|או\s+יותר)", re.IGNORECASE), False),
)
_PRICE_FORMS = _PRICE_FORMS_EXTRA + (
    ("range", re.compile(r"(?<!\S)(?:מ|בין)\s*-?\s*(\d[\d,]*)\s*(?:עד|ועד|ל|ו|[-–])\s*-?\s*(\d[\d,]*)\s*" + _CUR + "?", re.IGNORECASE), False),
    ("range", re.compile(r"(?<![\w.])(\d[\d,]*)\s*[-–]\s*(\d[\d,]*)\s*" + _CUR, re.IGNORECASE), True),
    ("around", re.compile(r"(?:בסביבות|בסביבה של|בערך|סביב)\s*-?\s*(\d[\d,]*)\s*" + _CUR + "?", re.IGNORECASE), False),
    ("max", re.compile(r"(?:בתקציב(?: של)?|תקציב(?: של)?|בפחות מ|עד ל?|מתחת ל|פחות מ|לא יותר מ|לא עולה יותר מ|מקסימום|under|below|less than|up to|max)"
                       r"\s*-?\s*(\d[\d,]*)\s*" + _CUR + "?", re.IGNORECASE), False),
    ("max", re.compile(r"(?<!\S)ב\s*-?\s*(\d[\d,]*)\s*" + _CUR, re.IGNORECASE), True),
    ("min", re.compile(r"(?:מעל|יותר מ|החל מ|מינימום|over|above|more than)\s*-?\s*(\d[\d,]*)\s*" + _CUR + "?", re.IGNORECASE), False),
    ("min", re.compile(r"(?<!\S)מ\s*-?\s*(\d[\d,]*)\s*" + _CUR + r"?(?!\s*(?:עד|ועד|ל|[-–]))", re.IGNORECASE), False),
)


# Politeness and question frames are not product words: "תביא לי בבקשה …", "יש לכם …?", "אני אשמח ל…", "מה הכי זול ב…".
# A one-letter prefix glued to the next word after such a frame ("ל" in "אני אשמח למחשב") goes with the frame.
# What shoppers add about the deal, not about the product: "חדש באריזה", "משלוח חינם", "במלאי", "במבצע".
_SHOP_TALK = re.compile(
    r"(?<![a-zא-ת0-9])(?:חדש\s+באריזה(?:\s+סגורה)?|באריזה\s+סגורה|משלוח\s+(?:חינם|מהיר|עד\s+הבית)|עם\s+משלוח|במלאי|זמין\s+במלאי|"
    r"(?:ב|עד\s+\d+\s+|ב-?\d+\s+)?תשלומים(?:\s+ללא\s+ריבית)?|ללא\s+ריבית|במבצע|מבצע|עם\s+אחריות|אחריות\s+מלאה|להזמנה|לקנות\s+עכשיו|כדאי\s+לקנות|בהנחה|הנחה)(?![a-zא-ת0-9])", re.IGNORECASE)

_POLITE = re.compile(
    # a frame with a glued ל ("אני אשמח למחשב"): the ל goes with the frame
    r"(?<![a-zא-ת0-9])(?:אני\s+)?(?:אשמח|רוצה|צריך|צריכה|מעוניין|מעוניינת|מחפש|מחפשת|רוצים|צריכים)\s+ל-?(?!קנות|ראות|מצוא|השיג|קבל)(?=[א-ת]{3})"
    r"|(?<![a-zא-ת0-9])(?:"
    r"(?:תביא|תביאי|תביאו|תן|תני|תנו|תראה|תראי|תראו|הראה|הראי|הראו|תציג|תציגו|תמצא|תמצאי|תמצאו)(?:\s+לי)?"
    r"|(?:אני\s+)?(?:אשמח|רוצה|צריך|צריכה|מעוניין|מעוניינת|מחפש|מחפשת|רוצים|צריכים)(?:\s+(?:לקנות|לראות|למצוא|להשיג))?"
    r"|(?:האם\s+)?יש\s+(?:לכם|לך|לכן|אצלכם)"
    r"|(?:מה|איזה|איזו|אילו|איזהו)\s+(?:ה)?(?:הכי\s+)?(?:זול|זולה|טוב|טובה|טובים|טובות|משתלם|משתלמת|איכותי|איכותית)(?:ות|ים)?"
    r"|(?:מה|איזה|איזו|אילו|כמה|איפה|מתי|האם)(?=\s)"
    r"|(?:אפשר|ניתן)(?:\s+(?:לקבל|למצוא|לקנות|לראות))?"
    r"|בבקשה(?:\s+ממך)?|תודה|שלום|היי|הי|אם\s+אפשר|בכיף"
    r")(?![a-zא-ת0-9])", re.IGNORECASE)


# The condition a shopper asks for. "תצוגה" alone is a product word ("מקרר תצוגה"): only "מתצוגה", "מוצר תצוגה", "דגם תצוגה".
_CONDITION_ASKED = {"refurbished": ("מחודש", "מוחדש", "refurbished", "renewed"), "used": ("יד שני", "משומש", "used", "second hand"),
                    "display": ("תצוגה",), "open_box": ("אריזה פתוחה", "open box", "נארז מחדש")}
_ASKED_CONDITION = re.compile(r"(?<![a-zא-ת0-9])(?:מחודש(?:ת|ים|ות)?|מוחדש(?:ת)?|refurbished|renewed|יד\s+שני(?:יה|ה)|משומש(?:ת|ים)?|used|"
                              r"second\s+hand|(?:מ|מוצר\s+|דגם\s+)תצוגה|אריזה\s+פתוחה|open\s+box|נארז\s+מחדש)(?![a-zא-ת0-9])", re.IGNORECASE)
_BOOK_FRAME = re.compile(r"^\s*(?:ה?ספרים|ה?ספר)(?:\s+(?:על|בנושא|של|אודות))?(?![a-zא-ת0-9])", re.IGNORECASE)


def _price_limits(query: str, small_ok: bool = False) -> tuple[str, tuple[float, float] | None]:
    """("the query without its price words", (lowest, highest) or None). "עד 1000 שקל", "מעל 500 ₪", "בתקציב של 8000",
    "בתקציב 1500", "מ-2000 עד 4000", "בין 2000 ל-4000", "2000-4000 ש״ח", "בסביבות 3000", "ב-100 שקל", "לא יותר מ-4000"."""
    low, high = 0.0, float("inf")
    least = 10 if small_ok else 100
    for kind, pattern, currency_required in _PRICE_FORMS:
        for m in pattern.finditer(query):
            groups = m.groups()
            currency = groups[-1]
            if currency_required and not currency:
                continue
            try:
                values = [float(g.replace(",", "")) for g in groups[:-1] if g]
            except ValueError:
                continue
            after = _words(query[m.end():])[:1]
            if not values or (after and after[0] in _UNIT_ALIASES) or (not currency and min(values) < least):
                continue
            if kind == "range":
                if len(values) != 2 or values[0] >= values[1]:
                    continue
                low, high = values
            elif kind == "around":
                low, high = values[0] * 0.8, values[0] * 1.2
            elif kind == "max":
                high = values[0]
            else:
                low = values[0]
            query = (query[:m.start()] + " " + query[m.end():]).strip()
            break
    return query, ((low, high) if (low, high) != (0.0, float("inf")) else None)


_LAYOUT = dict(zip("qwertyuiopasdfghjkl;zxcvbnm,.", "/'קראטוןםפשדגכעיחלךףזסבהנמצתץ"))
_LAYOUT_BACK = {v: k for k, v in _LAYOUT.items()}


def _other_layout(text: str) -> str | None:
    """The text as it would read had the keyboard been on the other language ("nerr" is "מקרר"); None when it is mixed."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 3:
        return None
    if all(c.isascii() for c in letters):
        table = _LAYOUT
    elif all("א" <= c <= "ת" for c in letters):
        table = _LAYOUT_BACK
    else:
        return None
    out = "".join(table.get(c.lower(), c) if c.isalpha() or c in ";,." else c for c in text)
    return out if out != text else None


class _Stale(Exception):
    """The database file was replaced between matching and reading the rows to show."""


def search(query: str, limit: int = 20, vertical: str | None = None, group_models: bool = False) -> list[dict]:
    cat = _current()
    if cat is None:
        return []
    try:
        other = forms.keyboard((query or "").strip()) or _other_layout((query or "").strip())
        if other and cat.electronics is not None:        # "nerr" typed on the English keyboard is "מקרר"
            vocab = cat.electronics.vocab
            if not any(w in vocab for w in _words(query)) and all(w in vocab or w in _ALIASES for w in _words(other)):
                query = other
            else:                                        # word by word: "ykpui xnxubd S25" -> "טלפון סמסונג S25"
                parts, changed = [], False
                for token in (query or "").split():
                    plain = token.lower()
                    if plain.isascii() and plain.isalpha() and len(plain) >= 3 and plain not in vocab:
                        swapped = forms.keyboard(plain) or _other_layout(plain)
                        if swapped and all(w in vocab for w in _words(swapped)):
                            parts.append(swapped)
                            changed = True
                            continue
                    parts.append(token)
                if changed:
                    query = " ".join(parts)
        found = _search(cat, query, limit, vertical, group_models)
        if not found:
            for alt in _other_readings(cat, query, other):
                found = _search(cat, alt, limit, vertical, group_models)
                if found:
                    for d in found:                      # the page says what was searched instead
                        d["read_as"] = alt
                    break
        return found
    except _Stale:
        load()
        if _index is None:
            return []
        return _search(_index, query, limit, vertical, group_models)


_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=\d)(?=[A-Z][a-z])")      # never inside a model code: "KDF3240IX" stays


def _other_readings(cat: _Catalogue, query: str, keyboard: str | None) -> list[str]:
    """When nothing answers: the text read another way (taxonomy/query_forms.py), best first — a plural or a synonym that
    the catalogue writes otherwise, a brand written in Hebrew, a model said aloud, glued or spaced words, the keyboard."""
    text = (query or "").strip()
    ix = cat.electronics
    words = _words(text)
    if len(words) == 1 and _codes(text):                 # "HD9270": a model we do not stock is not another product
        return [keyboard] if keyboard else []
    vocab = ix.vocab if ix is not None else set()
    out: list[str] = []
    if words:
        new, changed = [], False
        for w in words:
            if w in vocab or w in _ALIASES or w.isdigit():
                new.append(w)
                continue
            alt = forms.singular(w)
            if alt and alt in vocab:
                new.append(alt)
                changed = True
                continue
            alt = next((f for f in forms.synonym_forms(w) if f in vocab or f.replace(" ", "") in vocab), None)
            if not alt:                                  # a brand in another spelling: "Pampers" is sold as "פמפרס"
                alt = next((f for f in forms.brand_spellings(w) if f != w and all(x in vocab for x in _words(f))), None)
            if not alt and "א" <= w[:1] <= "ת" and len(w) >= 3:        # a brand written in Hebrew, sold in Latin
                brands = [b for b in forms.brand_of(w) if b.get("how") == "alias"]
                alt = brands[0]["latin"] if brands and brands[0].get("products") else None
            if alt:
                new.append(alt)
                changed = True
            else:
                new.append(w)
        if changed:
            out.append(" ".join(new))
    # a brand glued to its model in Latin letters, or a model in CamelCase: "kingKDF3240IX", "אייפון16ProMax"
    glued = _CAMEL.sub(" ", text)
    if glued != text:
        out.append(glued)
    # the model number alone, when it names products and the words around it do not ("קמרר KDF3240IX")
    codes = _codes(text)
    if codes and len(words) > 1:
        out.append(codes[0])
    out += forms.latin_forms(text)[:3]
    out += forms.spacing_forms(text)[:3]
    if keyboard and all(w in vocab or w in _ALIASES for w in _words(keyboard)):
        out.append(keyboard)                             # "huggies" read on the Hebrew keyboard is no word: not tried
    seen = {text}
    return [a for a in out if a and not (a in seen or seen.add(a))]


def _search(cat: _Catalogue, query: str, limit: int, vertical: str | None, group_models: bool) -> list[dict]:
    """One search box over both catalogues. Which one answers:

    - a `vertical` argument decides outright;
    - otherwise each catalogue is asked for exact matches. If only one has any, it answers;
    - if both have: a measure ("500 ליטר", "65 אינץ") means electronics; a fashion brand, a gender or a garment / shoe
      type means fashion and sports; with neither sign, the catalogue with more products *named* by the first word;
    - if neither has: the same signs pick whose spelling repair is tried first, and the other is tried after it.
    """
    typed = (query or "").strip()
    if typed.isdigit() and _valid_barcode(typed) and cat.electronics.n:      # a barcode, typed or scanned: that item
        ix = cat.electronics
        span = ix.words.span(typed.lstrip("0"))
        rows = sorted(_rows_of([span]), key=ix.price.__getitem__) if span else []
        if rows and vertical:
            vid = ix.verticals.get(vertical)
            rows = [r for r in rows if ix.vertical[r] == vid] if vid is not None else []
        if rows:
            found = _Hits(rows)
            found.main = set(rows)
            return _present(ix, found, found.main, limit, group_models)
    small_ok = False                                     # "חולצה עד 50": in clothes a price under ₪100 is an ordinary one
    if cat.apparel is not None and (not vertical or vertical in APPAREL_VERTICALS):
        try:
            small_ok = bool(vertical) or (bool(apparel.understand(query).types)
                                          and taxo.TYPES.get(taxo.type_of(query) or "", {}).get("vertical") != "electronics")
        except Exception:                                # noqa: BLE001
            small_ok = False
    query, cap = _price_limits(query, small_ok)
    if cap is None and forms.ENABLED:                    # a wording of the dictionary session's price_words.json that the patterns miss
        again, limits = forms.budget(query)
        if limits:
            query, cap = again, limits
    if taxo.IGNORED_PHRASES is not None:                 # "אני מחפש", "כמה עולה", "איפה קונים": not product words
        bare = taxo.IGNORED_PHRASES.sub(" ", _norm(query))
        if re.search(r"[a-zא-ת0-9]", bare):
            query = bare
    asked_state = None
    told = _ASKED_CONDITION.search(query or "")
    if told:                                             # "airpods מחודש", "ps5 יד שניה": the condition filters, it is no title word
        asked_state = next(state for state, words in _CONDITION_ASKED.items() if any(w in told.group(0) for w in words))
        query = (query[:told.start()] + " " + query[told.end():]).strip() or query
    if vertical == "books":                              # "ספר על שוק ההון": the subject is the query
        query = _BOOK_FRAME.sub(" ", query).strip() or query
    query = _POLITE.sub(" ", query)
    query = _SHOP_TALK.sub(" ", query)
    query = re.sub(r"[?!]+", " ", query)
    query = _LINE_GLUED.sub(lambda m: m.group(1) + " " + m.group(2), query)
    query = _LETTER_SPACED.sub(lambda m: m.group(1) + m.group(2), query)
    rewritten = query
    for phrase, short in _QUERY_REWRITES:
        rewritten = re.sub(phrase, short, rewritten, flags=re.IGNORECASE)
    parsed = _parse(rewritten)
    words, plain_numbers, measures = parsed
    tail: set[float] = set()                             # bare numbers that close the query: "… פרו מקס 256", "… 15.6 i5"
    for token in reversed(_words(rewritten)):
        if not any(c.isdigit() for c in token):
            break
        try:
            tail.add(float(token))
        except ValueError:
            pass
    named = {i for at, _ in _lines_in(words) for i in (at, at + 1)}        # "galaxy s": a line's name is never a filler
    wanted = [w for i, w in enumerate(words) if w not in _FILLERS or i in named]   # "זולה", "מומלץ": never required
    if wanted or plain_numbers or measures:
        words = wanted
    words = meaning.synonyms(words)
    mean = meaning.resolve(words)                        # "תנור" is a cooking oven; "אייפון" a phone; "סמסונג" a brand
    if mean is not None and (plain_numbers or measures):
        mean = None                                      # with a number or a measure the query is a filter, read as typed
    if mean is not None and vertical not in (None, "electronics"):
        mean = None                                      # the dictionary of default meanings is the electronics one
    asks = bool(words or plain_numbers or measures)
    model = _model_runs(_words(rewritten)) if (words or plain_numbers) else {}
    if not model and (words or plain_numbers) and len(_words(rewritten)) <= 3 and cat.electronics is not None:
        model = _model_alone(cat.electronics, _words(rewritten))    # "Series X": the single letter that _parse leaves out counts
    clothes = cat.apparel
    if clothes is None or (vertical and vertical not in APPAREL_VERTICALS):
        if not asks:
            return []
        hits, words = _find(cat.electronics, words, plain_numbers, measures, vertical, cap, tail, mean, model)
        hits = _exact_numbers(cat.electronics, hits, query)
        hits = _in_condition(cat.electronics, hits, asked_state)
        hits = _vitamin_letter(cat.electronics, hits, query)
        return _present(cat.electronics, hits, getattr(hits, "main", ()), limit, group_models)

    asked = _understand(clothes, query)
    wears = asked.anything()

    def reread():
        """The query read again, this time forgiving one slip in a brand / colour / type word no catalogue knows."""
        electronics = cat.electronics
        return _understand(clothes, query, lambda w: w in clothes.vocab or clothes.words.find(w) >= 0
                           or w in electronics.vocab or w in _ALIASES or electronics.words.find(w) >= 0)
    kind = taxo.TYPES.get(taxo.type_of(query) or "", {}).get("vertical")
    only = None if not kind else "apparel" if kind in APPAREL_VERTICALS else "electronics"
    if vertical or not cat.electronics.n:
        choice = "apparel"
    elif only:                                           # the type's own catalogue answers, and the other never does:
        choice = only                                    # a dress is not searched among appliances, nor a fridge among shirts
    else:
        e_hits = _match(cat.electronics, words, plain_numbers, measures, None, wide=False) if asks else []
        a_hits = _match_apparel(clothes, asked, None)[0] if wears else []
        if bool(e_hits) != bool(a_hits):
            choice = "electronics" if e_hits else "apparel"
        elif measures:
            choice = "electronics"
        elif asked.cue:
            choice = "apparel"
        elif e_hits:
            named_e = _named_by(cat.electronics, e_hits, _main_words(cat.electronics, words[0] if words else None))
            head = (asked.words or [None])[0]
            if asked.types and (head is None or (apparel.tokens(query) or [""])[0] != head):   # the query opens with a type: "תיק גב"
                span = clothes.words.span(_FACET + "n:" + asked.types[0])
                named_a = len(set(a_hits) & _rows_of([span])) if span else 0
            else:
                named_a = _named_by(clothes, a_hits, _main_words(clothes, head, apparel._ALIAS_OF))
            choice = "apparel" if named_a > named_e else "electronics"
        else:
            choice = "electronics"
    for which in ((choice,) if only and not vertical else (choice, "apparel") if choice == "electronics" else (choice, "electronics")):
        if which == "electronics" and asks and not vertical:
            hits, found_words = _find(cat.electronics, words, plain_numbers, measures, None, cap, tail, mean, model)
            if hits:
                hits = _exact_numbers(cat.electronics, hits, query)
                hits = _in_condition(cat.electronics, hits, asked_state)
                hits = _vitamin_letter(cat.electronics, hits, query)
                if hits:
                    return _present(cat.electronics, hits, getattr(hits, "main", ()), limit, group_models)
        elif which == "apparel":
            hits, main, asked_now = _find_apparel(clothes, asked, vertical, reread)
            if hits and cap is not None:                 # "שמלה עד 200": the price asked for, as in electronics
                kept = _Hits(r for r in hits if cap[0] <= clothes.price[r] <= cap[1])
                kept.rank = getattr(hits, "rank", None)
                hits, main = kept, set(main) & set(kept)
            if hits:
                return _present(clothes, hits, main, limit, group_models, asked_now)
    return []


def _load_rewrites() -> dict:
    """research/rnd/batch*/qu-*.json: offline rewrites of queries the engine answered weakly, each kept only when it
    measured better (R&D, 2026-12-11). Missing or broken files: no rewrites."""
    out: dict = {}
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "rnd")
    try:
        import glob
        import json as _json
        for path in sorted(glob.glob(os.path.join(base, "batch*", "qu-*.json"))):
            try:
                with open(path, encoding="utf-8") as fh:
                    for key, row in (_json.load(fh).get("queries") or {}).items():
                        if isinstance(row, dict) and isinstance(row.get("rewrite"), str) and row["rewrite"].strip():
                            out[" ".join(re.sub(r"[\s,]+", " ", key.lower()).split())] = row
            except (OSError, ValueError, AttributeError):
                continue
    except Exception:                                    # noqa: BLE001
        return {}
    return out


_REWRITES = _load_rewrites()


def _says(card: dict, text: str) -> bool:
    """The card's title carries every word of the text (a prefix or a plural counts): "מקרן קול JBL" in "מקרן קול JBL SB120"."""
    title = set(_words(card.get("title", "") + " " + (card.get("brand") or "")))
    for w in _words(text):
        if len(w) < 2 or w.isdigit():
            continue
        if not any(t == w or t.startswith(w) or (len(t) > 3 and w.startswith(t)) or t[1:] == w for t in title):
            return False
    return True


def _weak(results: list[dict], query: str) -> bool:
    """Fewer than five results, or a word of the query that none of the first five titles carries."""
    if len(results) < 5:
        return True
    titles = [set(_words(r.get("title", "") + " " + (r.get("brand") or ""))) for r in results[:5]]
    for w in _words(query):
        if len(w) >= 3 and not w.isdigit() and not any(w in t or any(x.startswith(w) for x in t) for t in titles):
            return True
    return False


def search_live(query: str, limit: int = 20, live=("electronics",), group_models: bool = False) -> dict:
    """search_live_core, then: a query the R&D table knows, answered weakly, is answered by its rewrite instead
    ("הצגנו תוצאות עבור: …", `read_as`); a vertical with fewer than three results gives way to an open vertical with more."""
    out = _search_live_core(query, limit, live, group_models)
    try:
        key = " ".join(re.sub(r"[\s,]+", " ", (query or "").lower()).split())
        row = _REWRITES.get(key)
        if row and _weak(out.get("results") or [], query):
            where = tuple(v for v in (row.get("vertical"),) if v in tuple(live)) or tuple(live)
            again = _search_live_core(row["rewrite"], limit, where, group_models)
            if again.get("results") and _says(again["results"][0], row["rewrite"]) and \
                    (len(again["results"]) > len(out.get("results") or []) or not _weak(again["results"], row["rewrite"])):
                for d in again["results"]:
                    d["read_as"] = row["rewrite"]
                again["read_as"] = row["rewrite"]
                out = again
    except Exception:                                    # noqa: BLE001 — the table is advice
        pass
    return out


def _search_live_core(query: str, limit: int = 20, live=("electronics",), group_models: bool = False) -> dict:
    """One answer for the site when more than one vertical is open (taxonomy/VERTICALS_SPEC.md, section 1):

        {"vertical": the vertical that answers or None, "results": [...], "also_in": [{"vertical", "name_he"}, ...],
         "not_stocked": a Hebrew name for "אין לנו כרגע …" or None}

    The query's word decides the vertical ("אקמול" pharma, "לגו" games, "ספה" furniture, "קונסולה לכניסה" furniture);
    a word of a vertical that is not open is answered by the next open one that knows it, or by nothing. When no
    word decides, every open vertical is asked and the one with the most matches answers. Results of two verticals
    are never mixed in one list: the others are named in `also_in` for a "גם ב: רהיטים" row."""
    live = tuple(v for v in (live or ()) if isinstance(v, str))
    out = {"vertical": None, "results": [], "also_in": [], "not_stocked": None, "relaxed": [], "other_kinds": [], "held_in": []}
    if not live:
        return out

    def by_dictionary(text: str):
        known = set()
        mean = meaning.resolve(meaning.synonyms(_parse(text)[0]))
        if mean is not None:                             # a type, a line or a brand of the electronics dictionary
            known.add("electronics")
        wear = apparel.understand(text)
        if wear.types or wear.brands:                    # "שמלה", "נייקי"
            known.add("fashion")
        return known

    def elsewhere(text: str):
        known = by_dictionary(text)
        # A catalogue also knows a text when it has products that match it exactly as typed: "Apple Watch SE" has
        # the fashion word "watch" and no dictionary entry, yet electronics sells it (2026-12-10: such queries were
        # answered "אין לנו כרגע" while fashion was closed).
        cat = _current()
        # not when a dictionary already places the text in one of the open verticals: "ספה" is furniture, whatever a
        # gaming-chair title says; the exact matches decide only what the dictionaries do not know
        placed = set(routing._KNOWN.get(taxo.norm(text), ())) & set(live)
        if cat is not None and "electronics" not in known and not placed:
            words, numbers, measures = _parse(text)
            for v in live:
                if v not in APPAREL_VERTICALS and (words or numbers or measures)                         and _match(cat.electronics, words, numbers, measures, v, False):
                    known.add(v)
        return known
    text = _price_limits(query)[0]
    try:
        way = routing.route(text, live, elsewhere, by_dictionary)
    except Exception:                                    # noqa: BLE001 — routing is advice; without it every vertical is asked
        way = routing.Route()
    def named(verticals) -> list[dict]:
        return [{"vertical": v, "name_he": routing.NAMES_HE.get(v, v)} for v in verticals]

    if way.vertical is None and way.not_live and way.rule in (1, 3, 4) and not any(_holds(v, text) for v in live):
        # The word belongs to a vertical that is not open ("שמלה" while only electronics is) and no open vertical has a
        # product of that name: nothing is shown, not the open catalogue's nearest-sounding products. The answer says
        # which vertical holds it. When an open vertical has products of that very name ("מנורה" in home while
        # furniture is closed, 2026-12-11), that vertical answers below.
        out["not_stocked"] = text.strip() or None
        out["held_in"] = named(way.not_live)
        return out
    if way.vertical:
        results = search(query, limit, way.vertical, group_models)
        if 0 < len(results) < 3 and len(live) > 1:
            # a thin answer in the routed vertical: an open vertical that has more of it answers ("נייקי אייר פורס 1")
            best = max((v for v in live if v != way.vertical), key=lambda v: len(search(query, 3, v)), default=None)
            if best and len(search(query, 3, best)) >= 3:
                results = []
                way = routing.Route(best, (way.vertical,), way.word, way.rule)
                results = search(query, limit, best, group_models)
        if results:
            others = [v for v in way.also if v != way.vertical and search(query, 1, v)]
            out.update(vertical=way.vertical, results=results, also_in=named(others), relaxed=results[0].get("relaxed") or [],
                       other_kinds=_kinds_of(text, way.vertical))
            return out
    answers = {v: search(query, limit, v, group_models) for v in live if v != way.vertical}
    found = [v for v in live if answers.get(v)]
    if found:
        spoken = [w for w in _words(text) if w not in _FILLERS]

        def fit(v: str) -> float:                        # how much of the query the first three cards of that vertical carry
            cards = answers[v][:3]
            if not spoken or not cards:
                return 0.0
            seen = [set(_words(c["title"] + " " + (c.get("brand") or ""))) for c in cards]
            return sum(sum(1 for w in spoken if w in s or any(x.startswith(w) or w.startswith(x) and len(x) > 2 for x in s)) for s in seen) / (len(spoken) * len(cards))
        counted: dict = {}

        def size(v: str) -> int:                         # a tie on how much of the query the cards carry: the vertical with more products
            if v not in counted:
                counted[v] = len(search(query, 100, v, False))
            return counted[v]
        best = max(found, key=lambda v: (round(fit(v), 3), size(v)))    # the first of the open verticals wins a full tie
        out.update(vertical=best, results=answers[best], also_in=named(v for v in found if v != best),
                   relaxed=answers[best][0].get("relaxed") or [], other_kinds=_kinds_of(text, best))
        return out
    name = None
    shop = [b for b in forms.brand_of(text) if b.get("how") == "alias"]
    if shop and not any(b.get("products") for b in shop):    # a brand we know and do not stock: said, not repaired into another word
        out["not_stocked"] = text.strip()
        return out
    for v in live:
        name = known_type_not_stocked(query, v)
        if name:
            break
    if not name and way.not_live:
        name = routing.NAMES_HE.get(way.not_live[0])
    out["not_stocked"] = name
    try:                                                 # where it is: "פמפרס" asked in baby is sold in pharma
        cat = _current()
        every = list(cat.electronics.verticals) + [v for v in APPAREL_VERTICALS if cat.apparel is not None] if cat else []
        out["held_in"] = named([v for v in dict.fromkeys(every) if v and v not in live and _holds(v, text)][:3])
    except Exception:                                    # noqa: BLE001
        pass
    return out


_FINAL_LETTERS = str.maketrans("ךםןףץ", "כמנפצ")


def _plain_letters(word: str) -> str:
    return word.translate(_FINAL_LETTERS)


def _holds(vertical: str, text: str) -> bool:
    """Does an open vertical have products whose titles carry the query's own words (a Hebrew construct form "מנורת"
    for "מנורה" counts; no spelling or sound repair)?"""
    cat = _current()
    if cat is None:
        return False
    try:
        clean = _SHOP_TALK.sub(" ", _POLITE.sub(" ", text or ""))
        if taxo.IGNORED_PHRASES is not None:
            clean = taxo.IGNORED_PHRASES.sub(" ", _norm(clean))
        words, numbers, measures = _parse(clean)
        words = [w for w in words if w not in _FILLERS]
        if not (words or numbers or measures):
            return False
        # its own answer, as the shopper would get it, carries one of the query's words ("פמפרס מידה 3" in baby: diapers
        # of another size still count; a sound-alike repair does not)
        answer = search(text, 3, vertical)
        wanted = {_plain_letters(w) for w in words if not w.isdigit()}
        wanted |= {_plain_letters(w[1:]) for w in words if len(w) > 3 and w[0] in "הלבו"}
        wanted = {w for w in wanted if len(w) >= 2}
        for d in answer:                                 # "מוצץ" is in "מוצצים", "מנורה" in "מנורת"
            for t in _words(d.get("title", "") + " " + (d.get("brand") or "")):
                t = _plain_letters(t)
                if any(t == w or (len(w) >= 3 and (t.startswith(w[:-1] if w[-1] in "הת" else w) and len(t) - len(w) <= 3)) for w in wanted):
                    return True
        return False
    except Exception:                                    # noqa: BLE001 — in doubt, let the open verticals answer
        return True


def _kinds_of(text: str, vertical: str | None) -> list[dict]:
    cat = _current()
    try:
        if cat is None or vertical in APPAREL_VERTICALS or not meaning.ENABLED:
            return []
        words, numbers, measures = _parse(text)
        mean = meaning.resolve(meaning.synonyms(words))
        if mean is None or numbers or measures or not mean.whole or mean.kind in ("brand", "line"):
            return []
        return _other_kinds(cat.electronics, mean)
    except Exception:                                    # noqa: BLE001 — a hint, never a reason for no answer
        return []


def known_type_not_stocked(query: str, vertical: str | None = None) -> str | None:
    """The Hebrew name of the product type a query asks for, when the catalogue knows the type but has nothing to
    show for this query — so the page can say "אין לנו כרגע לוח אם" instead of an empty list. None otherwise."""
    text = _price_limits(query)[0]
    words = meaning.synonyms(_parse(text)[0])
    mean = meaning.resolve(words)
    if mean is not None and mean.name_he and not search(query, 1, vertical):
        return mean.name_he
    kind = taxo.type_of(text)
    if search(query, 1, vertical):
        return None
    if kind and taxo.TYPES[kind]["name_he"]:
        return taxo.TYPES[kind]["name_he"]
    try:                                                 # a fashion type the product-type map does not list
        names = getattr(apparel, "TYPE_NAMES_HE", {})
        for t in apparel.understand(text).types:
            if names.get(t):
                return names[t]
    except Exception:                                    # noqa: BLE001
        pass
    return text.strip() or None                          # unknown to every map: the page can still say "לא מצאנו <query>"


def _named_by(ix: _Index, hits: list[int], mains: set[int]) -> int:
    """How many of the hits have a title that starts with the query's first word."""
    first = ix.first
    return sum(1 for r in hits if first[r] in mains) if mains else 0


def _exact_model_first(ix: _Index, hits, model: dict):
    """The query names a product line and a model ("אייפון 16", "גלקסי S25", "פיקסל 8", or the model alone, "S23"): the
    products whose model is exactly that lead; its neighbours (16e, S25 FE, Pixel 7) and the cases, covers and parts
    for it stay in the answer, after them, and are never a pick."""
    role = getattr(ix, "role", None)
    for line, run in model.items():
        span = ix.words.span(_FACET + "x:" + line + ":" + " ".join(run))
        if not span:
            continue
        exact = _rows_of([span])
        main = set(getattr(hits, "main", ()) or ()) or set(hits)
        if role is not None:                             # a case for the S23 carries the S23's model run too
            covers = meaning.TYPER.accessory_like if meaning.ENABLED else frozenset()
            ids, typ = (meaning.TYPER.ids if meaning.ENABLED else []), ix.typ
            device = {r for r in exact if role[r] in (0, 5) and not (typ[r] and ids[typ[r] - 1] in covers)}
            if device:
                exact = device
            kind = _LINE_TYPE.get(line)                  # "Xbox Series X": the console, not headphones "for Xbox Series X"
            if kind and meaning.ENABLED and kind in meaning.TYPER.number:
                same = {r for r in exact if typ[r] == meaning.TYPER.number[kind]}
                if same:
                    exact = same
            if kind in _TYPES_NAMED_IN_TITLE:            # a game titled "… Xbox Series X" is typed a console too: the console names itself
                span = ix.words.span(_FACET + "e:" + kind)
                named = (_rows_of([span]) & exact) if span else set()
                if named:
                    exact = named
        near = [r for r in hits if r in main and r not in exact]
        if near and any(r in exact for r in hits):
            hits.special = frozenset(set(getattr(hits, "special", ()) or ()) | set(near))
            # the exact model is the product asked for, wherever its title puts the line's name ("Xbox Series X")
            hits.main = (set(getattr(hits, "main", ()) or ()) | set(exact)) & set(hits)
        break
    return hits


def _model_alone(ix: _Index, words: list[str]) -> dict:
    """A query that is a model without its line ("S23", "A16", "Series X"): the line whose titles carry that model run."""
    run = _model_run(words, 0)
    if len(run) >= 2 and len(run) == len(words):          # "series x": the whole query is a model run
        for line in _LINES:
            if ix.words.span(_FACET + "x:" + line + ":" + " ".join(run)):
                return {line: run}
    for w in words:
        if w not in _LINE_OF and _MODEL_CODE.match(w) and any(c.isdigit() for c in w) and any(c.isalpha() for c in w):
            for line in _LINES:
                if ix.words.span(_FACET + "x:" + line + ":" + w):
                    return {line: (w,)}
    return {}


def _find(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
          vertical: str | None, cap: float | None = None, tail: set | None = None, mean=None, model: dict | None = None) -> tuple[list[int], list[str]]:
    """Electronics: the text search of `_find_text`, then, when the query has a meaning in the dictionary of
    default meanings, the rows ordered by what they are (expected types first, accessories last)."""
    if mean is not None and mean.kind == "brand":
        return _rank(ix, _brand_hits(ix, mean, vertical, cap), mean, words), words
    original = list(words)
    if words and not plain_numbers and not measures:     # the query is a shop's name ("הום סינמה", "homecinema"): its products
        span = ix.words.span(_FACET + "S:" + " ".join(words))
        if span and span[2] - span[1] >= 5:
            rows = _rows_in_all(ix, [[span]], vertical)
            if cap is not None:
                rows = [r for r in rows if cap[0] <= ix.total[r] <= cap[1]]
            if len(rows) >= 5:
                rows.sort(key=ix.price.__getitem__)
                shop = _Hits(rows)
                shop.main = set(rows)
                return shop, words
    hits, words = _find_text(ix, words, plain_numbers, measures, vertical, cap, tail)
    if hits and not model and len(original) <= 2:
        model = _model_alone(ix, original)
    if hits and mean is None and meaning.ENABLED and not any(w in _ACCESSORY_WORDS for w in original):
        # no dictionary meaning to rank by ("מסך מגע", "S23"): a part or an accessory never leads while products exist
        covers, ids, typ, role = meaning.TYPER.accessory_like, meaning.TYPER.ids, ix.typ, ix.role
        parts = {r for r in hits if role[r] == 1 or (typ[r] and ids[typ[r] - 1] in covers and role[r] != 0)}
        if parts and len(parts) < len(hits):
            hits.special = frozenset(set(getattr(hits, "special", ()) or ()) | parts)
    if hits and model:
        hits = _exact_model_first(ix, hits, model)
    said: dict = {}
    if hits:                                             # a word replaced by another, or left out, is never silent
        if len(words) == len(original):
            fixed = [a + "→" + b for a, b in zip(original, words) if a != b]
            if fixed:
                said["corrected"] = fixed
        else:
            dropped = [w for w in original if w not in words]
            if dropped:
                said["relaxed"] = dropped
                if vertical not in (None, "electronics") and not any(_known_in(vertical, w) for w in words):
                    return _Hits(), original              # nothing the vertical sells is left: an honest empty answer
    colours = [w for w in words if w in _COLOUR_OF]
    if colours and len(colours) < len(words) and not getattr(hits, "main", None):
        # "אייפון 15 ורוד": the products do not say the colour in the title, only the cases do. The colour is left out of
        # the search and reported, and the products are shown.
        kept = [w for w in words if w not in _COLOUR_OF]
        again, used = _find_text(ix, kept, plain_numbers, measures, vertical, cap, tail)
        if again and getattr(again, "main", None):
            said["relaxed"] = colours
            hits, words = again, used
    if mean is not None and not hits and mean.rest and mean.expect and not plain_numbers and not measures:
        kept = _keep_the_type(ix, mean, vertical, cap)    # "מזגן שקט לחדר ילדים": the type stays, the unknown words are reported
        if kept:
            hits, said = kept, {"relaxed": list(kept.relaxed)}
    if mean is not None and mean.whole and not plain_numbers and not measures:
        # The whole query is one meaning ("מדפסות", "מצלמת אינטרנט", "שואב ואקום"): the products of the expected
        # types answer it whatever words their titles use. They follow the rows that carry the query's words.
        have = set(hits)
        more = [r for r in _type_hits(ix, mean, vertical, cap) if r not in have]
        if more:
            joined = _Hits(list(hits) + more)
            joined.special = getattr(hits, "special", frozenset())
            for name in ("line", "main", "last", "missing"):       # what the text search knew about its own rows stays
                if getattr(hits, name, None) is not None:
                    setattr(joined, name, getattr(hits, name))
            joined.extra = frozenset(more)
            hits = joined
    if mean is not None and hits:
        carried = {k: getattr(hits, k) for k in ("relaxed", "corrected") if getattr(hits, k, None)}
        hits = _rank(ix, hits, mean, words)
        said = {**carried, **said}
    junk = ix.words.span(_FACET + "J:")
    if hits and junk:
        bare = _rows_of([junk])
        kept = [r for r in hits if r not in bare]
        if kept and len(kept) < len(hits):
            clean = _Hits(kept)
            for name in ("main", "last", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap"):
                if hasattr(hits, name):
                    setattr(clean, name, getattr(hits, name))
            hits = clean
    if hits and not _asks_accessory(original):
        hits = _without_accessories(ix, hits)
    if hits and mean is None and original:
        marks = forms.standard_marks(" ".join(original)) or forms.standard_marks(original[0])
        said_words = {x for m in marks for x in taxo.norm(m).split()}
        if marks and not said_words & set(original):     # "וילון" is for the living room; "וילון אמבטיה" only when asked
            other = _rows_of([sp for m in marks if " " not in taxo.norm(m) for sp in _word_spans(ix, taxo.norm(m))])
            other &= set(hits)
            if other and len(other) < len(hits):
                hits.special = frozenset(set(getattr(hits, "special", ()) or ()) | other)
    if hits and said:
        for key, value in said.items():
            setattr(hits, key, value)
    return hits, words


_VITAMIN = re.compile(r"(?:ויטמין|vitamin)\s*-?\s*([a-k])(?![a-zא-ת0-9])", re.IGNORECASE)


_LINE_GLUED = re.compile(r"(?<![a-zא-ת])(iphone|ipad|galaxy|pixel|redmi|אייפון|אייפד|גלקסי|פיקסל)(\d{1,3})(?!\d)", re.IGNORECASE)
_LETTER_SPACED = re.compile(r"(?<=\s)([a-z])\s+(\d{1,3})(?![\d.,])", re.IGNORECASE)    # "galaxy s 25" -> "galaxy s25"
_CONDITION_HE = {"refurbished": "מחודש", "used": "יד שנייה", "display": "תצוגה", "open_box": "אריזה פתוחה"}


def _in_condition(ix: _Index, hits, state: str | None):
    """The shopper asked for a condition: only products in it answer. None in stock: the new ones answer, and the
    answer says so (`condition_missing`: "אין כרגע מחודש, הנה חדש")."""
    if not state or not hits:
        return hits
    span = ix.words.span(_FACET + "k:" + state)
    rows = _rows_of([span]) if span else set()
    keep = [r for r in hits if r in rows]
    if not keep:
        hits.condition_missing = [_CONDITION_HE.get(state, state)]
        return hits
    out = _Hits(keep)
    for name in ("main", "last", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap", "relaxed", "corrected"):
        if hasattr(hits, name):
            setattr(out, name, getattr(hits, name))
    out.main = set(keep)
    out.special = frozenset()
    if getattr(out, "tiers", None):                      # a refurbished product is a sure one when refurbished was asked for
        out.cheap = set(getattr(out, "cheap", ()) or ()) - set(keep)
    return out


def _vitamin_letter(ix: _Index, hits, text: str):
    """"ויטמין E" asks for vitamin E, not for the vitamin D that most titles name: only products carrying the letter
    (E, E400, B12 for B) answer; none, and the answer is honestly empty."""
    m = _VITAMIN.search(text or "")
    if not m or not hits:
        return hits
    letter = m.group(1).lower()
    form = re.compile(letter + r"\d{0,4}$")
    tokens = {letter} | {t for t in ix.vocab if t[:1] == letter and form.match(t)}     # single letters are not in the spelling vocabulary
    rows = _rows_of([sp for sp in (ix.words.span(t) for t in tokens) if sp])
    keep = [r for r in hits if r in rows]
    out = _Hits(keep)
    for name in ("main", "last", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap", "relaxed", "corrected"):
        if hasattr(hits, name):
            setattr(out, name, getattr(hits, name))
    return out


def _exact_numbers(ix: _Index, hits, text: str):
    """Ink, toner, a filter, a battery code: the model number is exact ("62" is "62XL", not "620"). Products that carry it
    answer; when none does, the answer stays as found and says `number_unmatched` — never a silent near miss."""
    if not hits or not forms.ENABLED:
        return hits
    try:
        if not forms.numbers_must_match(text):
            return hits
        numbers = forms.model_numbers(text)
        wanted = None
        for n in numbers:
            tokens = [t for t in ix.vocab if n in t and forms.number_ok(n, t)]
            rows = _rows_of([sp for sp in (ix.words.span(t) for t in tokens) if sp])
            wanted = rows if wanted is None else wanted & rows
        if wanted is None:
            return hits
        keep = [r for r in hits if r in wanted]
        if keep:
            out = _Hits(keep)
            for name in ("main", "last", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap", "relaxed", "corrected"):
                if hasattr(hits, name):
                    setattr(out, name, getattr(hits, name))
            return out
        hits.number_unmatched = numbers
    except Exception:                                    # noqa: BLE001 — a rule that fails must not empty the page
        pass
    return hits


def _asks_accessory(words: list[str]) -> bool:
    """The query itself asks for an accessory or a part ("נרתיק למחשב", "עדשה לקנון", "מסנן למקרר")."""
    if any(w in _ACCESSORY_WORDS for w in words):
        return True
    if meaning.ENABLED and words:
        try:
            tid, role = meaning.TYPER.classify(" ".join(words), 0.0)
            return role in ("accessory", "part") or (tid in meaning.TYPER.accessory_like)
        except Exception:                                # noqa: BLE001
            return False
    return False


def _without_accessories(ix: _Index, hits):
    """The owner's rule (2026-12-11): who searches a device wants the device. Accessories and parts for it ("עדשה
    למצלמה" for "מצלמה", "מסנן למקרר" for "מקרר") are not shown at all — as long as the device itself is in the answer."""
    tiers = getattr(hits, "tiers", None)
    drop = set(getattr(hits, "last", ()) or ())
    if tiers:
        drop |= {r for r, t in tiers.items() if t == 4}
    elif meaning.ENABLED:
        covers, ids, typ, role = meaning.TYPER.accessory_like, meaning.TYPER.ids, ix.typ, ix.role
        drop |= {r for r in hits if role[r] == 1 or (typ[r] and ids[typ[r] - 1] in covers and role[r] != 0)}
    if not drop:
        return hits
    keep = [r for r in hits if r not in drop]
    if not keep:
        return hits
    out = _Hits(keep)
    for name in ("main", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap", "relaxed",
                 "corrected", "number_unmatched"):
        if hasattr(hits, name):
            setattr(out, name, getattr(hits, name))
    out.last = frozenset()
    return out


def _keep_the_type(ix: _Index, mean, vertical: str | None, cap):
    """The query names a type and other words that no product of it carries together: show the type, narrowed by every
    word that some of its products do carry, and report the words left over in `relaxed`. The type is never dropped."""
    rows = _type_hits(ix, mean, vertical, cap)
    if not rows:
        return None
    current = set(rows)
    missing: list[str] = []
    for w in mean.rest:
        spans = _word_spans(ix, w)
        narrowed = current & _rows_of(spans) if spans else set()
        if narrowed:
            current = narrowed
        else:
            missing.append(w)
    found = _Hits(sorted(current, key=ix.price.__getitem__))
    found.relaxed = missing
    found.extra = frozenset(current)                     # none of the title words of the query was matched as a whole
    return found


def _other_kinds(ix: _Index, mean) -> list[dict]:
    """Cheaper or neighbouring kinds of what was asked, as their own lines ("מקרר משרדי מ-₪490"): never mixed into the
    answer of the main kind, never hidden."""
    out: list[dict] = []
    floors, rows_of_type = getattr(ix, "type_floor", None) or {}, getattr(ix, "type_rows", None) or {}
    for tid in list(mean.also_ok) + list(mean.forbid):
        if tid in meaning.TYPER.accessory_like:
            continue
        number = meaning.TYPER.number.get(tid, 0)
        prices = [ix.price[r] for r in rows_of_type.get(number, ()) if ix.role[r] == 0 and ix.price[r] >= floors.get(number, 0) * 2.5]
        if len(prices) >= 2:
            out.append({"type": tid, "name_he": meaning.type_name(tid), "from_price": min(prices), "count": len(prices)})
    out.sort(key=lambda d: d["from_price"])
    return out[:3]


def _type_hits(ix: _Index, mean, vertical: str | None, cap) -> list[int]:
    """The rows that are products of the meaning's expected types, cheapest first. Read from lists made at load."""
    number, by_type = meaning.TYPER.number, getattr(ix, "type_rows", None) or {}
    rows: list[int] = []
    for tid in mean.expect:
        rows.extend(by_type.get(number.get(tid, 0), ()))
    if vertical:
        vid = ix.verticals.get(vertical)
        rows = [r for r in rows if ix.vertical[r] == vid] if vid is not None else []
    if cap is not None:
        rows = [r for r in rows if cap[0] <= ix.total[r] <= cap[1]]
    rows.sort(key=ix.price.__getitem__)
    return rows


def _brand_hits(ix: _Index, mean, vertical: str | None, cap) -> "_Hits":
    rows = list(ix.brand_rows.get(mean.brand, ()))
    if vertical:
        vid = ix.verticals.get(vertical)
        rows = [r for r in rows if ix.vertical[r] == vid] if vid is not None else []
    if cap is not None:
        rows = [r for r in rows if cap[0] <= ix.total[r] <= cap[1]]
    rows.sort(key=ix.price.__getitem__)
    return _Hits(rows)


def _rank(ix: _Index, hits: list[int], mean, words=()) -> "_Hits":
    """Order rows by tier (ENGINE_SPEC.md section 2): 0 the expected types, 1 the types that may follow, 2 anything else
    or untyped, 3 types that must not lead, 4 accessories and parts. Within a tier the order is the one given (cheapest
    first), except that a product priced under 40% of its type's usual floor goes to the end of its tier."""
    typer = meaning.TYPER
    ids, typ, role, price = typer.ids, ix.typ, ix.role, ix.price
    expect, also, forbid = set(mean.expect), set(mean.also_ok), set(mean.forbid)
    brand = mean.kind == "brand"
    main = [t for t in mean.main_types if t not in typer.accessory_like]
    main_set = set(main)
    tiers: dict[int, int] = {}
    cheap: set[int] = set()
    # A line the text search knows ("ps5", "גופרו") keeps what that search decided: which rows are the product
    # itself (a console, not a game for it) and which are accessories made for it.
    lined = mean.kind in ("line", "type") and bool(getattr(hits, "line", None)) and bool(getattr(hits, "main", None))
    line_main = set(hits.main) if lined and mean.kind == "line" else None
    # a type's name that is also a line ("airtag"): rows the text search did not take for the product itself
    # ("AirTag Loop") stay of the type, but are never the first cards
    beside = (set(hits) - set(hits.main) - set(getattr(hits, "extra", ()))) if lined and mean.kind != "line" else set()
    line_last = set(getattr(hits, "last", ()) or ()) if lined else set()
    doubt: set[int] = set()
    if mean.other_words:                                 # rows that say a word of the entry's other reading: read from the index
        doubt = _rows_of([sp for sp in (ix.words.span(w) for w in mean.other_words) if sp])
    # "מקרר" means a standard refrigerator, "מזגן" a split unit, "תנור אפייה" a full oven: a title that names another kind
    # (קוביה, נייד, טוסטר …) is that kind, found by asking for it by name. It stays in the answer, after the standard ones,
    # and is never a pick. Unless the query itself says the word.
    if words and mean.kind not in ("brand", "line"):
        for w in words:
            marks = forms.standard_marks(w) or (forms.standard_marks(w[1:]) if w[:1] == "ה" else [])
            if marks:
                said_words = {x for m in marks for x in taxo.norm(m).split()}
                if not said_words & set(words):
                    singles = [m for m in marks if " " not in taxo.norm(m)]
                    doubt |= _rows_of([sp for m in singles for sp in _word_spans(ix, taxo.norm(m))])
                break
    for r in hits:
        t = typ[r]
        tid = ids[t - 1] if t else None
        if tid is None or role[r] == 2:
            tier = 2
        elif role[r] == 1 or (brand and tid in typer.accessory_like):
            # a query for a thing that is itself an accessory ("מעמד לטלפון") is answered by it, not by "none in stock"
            tier = 0 if (brand and mean.accessory_brand) else 1 if (not brand and tid in expect and tid in typer.accessory_like) else 4
        elif brand:
            tier = 0 if tid in main_set else 1
        else:
            tier = 0 if tid in expect else 1 if tid in also else 3 if tid in forbid else 2
        if lined:
            tier = 4 if r in line_last else 2 if (tier == 0 and line_main is not None and r not in line_main) else tier
        tiers[r] = tier
        if tier == 0 and (role[r] in (3, 5) or r in doubt or r in beside):
            cheap.add(r)                                 # of the type, but not what the first cards should show
    floors = getattr(ix, "type_floor", None) or {}       # a tenth of the middle price of the sure products of each type
    if floors:
        for r in hits:
            f = floors.get(typ[r])
            if f and tiers[r] == 0 and r not in cheap and (price[r] < f or (role[r] == 4 and price[r] < f * 3)):
                cheap.add(r)
    if not brand and not any(t <= 1 for t in tiers.values()):
        if not mean.whole:                               # other words lead elsewhere ("מעמד טלפון"): the text search stands
            return hits if isinstance(hits, _Hits) else _Hits(hits)
        out = _Hits()
        out.missing = mean.name_he or None               # the type is known and not in stock: "אין לנו כרגע …"
        return out
    order = {r: i for i, r in enumerate(hits)}
    ranked = _Hits(sorted(hits, key=lambda r: (tiers[r], r in cheap, order[r])))
    ranked.tiers = tiers
    ranked.extra = getattr(hits, "extra", frozenset())
    ranked.cheap = cheap
    ranked.line = getattr(hits, "line", None)            # a line keeps its own price floor (a case priced like a case)
    ranked.missing = getattr(hits, "missing", None)
    ranked.main = {r for r, t in tiers.items() if t == 0}
    worded = ranked.main - set(getattr(hits, "extra", ()))   # the usual price of the kind is read from the rows that
    if worded:                                           # carry the query's word: other brands' cheaper ones do not lower it
        ranked.main = worded
    ranked.last = {r for r, t in tiers.items() if t == 4}
    ranked.special = frozenset(getattr(hits, "special", ())) & ranked.main
    if brand:
        ranked.spread, ranked.spread_per, ranked.spread_top = tuple(typer.number[t] for t in main if t in typer.number), 2, 4
    elif len(mean.expect) > 1:
        ranked.spread = tuple(typer.number[t] for t in mean.expect if t in typer.number)
    return ranked


def _find_text(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
               vertical: str | None, cap: tuple | None = None, tail: set | None = None) -> tuple[list[int], list[str]]:
    """Electronics, each step only if the one before found nothing: the query as typed; Hebrew words read as the
    Latin words they sound like; one misspelled word repaired; a wider size range; and last, the query with the
    words a title may simply not state left out. Returns the rows and the query words as finally used."""
    hits, words = _find_strict(ix, words, plain_numbers, measures, vertical, cap)
    if hits or not words:
        return hits, words
    # "מחשב נייד לגיימינג": the title says "גיימינג". A ל / ב in front of a known word is also read without it.
    # Not when the word names a product ("מדף למקרר" is a shelf, not a fridge).
    also = {w: (w[1:],) for w in words[1:] if len(w) >= 4 and w[0] in "לב" and (w[1:] in ix.vocab or w[1:] in _ALIASES)
            and w[1:] not in ix.heads and not any(form in ix.heads for form in _ALIASES.get(w[1:], ()))}
    if also:
        hits = _match(ix, words, plain_numbers, measures, vertical, False, cap, also)
        if hits:
            return hits, words
    # What a title may leave out, most dispensable first: who it is for ("לסטודנטים", "לבית"), a bare number ("256"),
    # a spec written with a digit ("i5", "ddr5", "4k"). Never a plain word: "לוח אם" without "אם" is another product,
    # and a brand we do not stock must not be answered with other brands. Never a measure, nor part of "14T".
    order: list[tuple[str, int]] = [("w", i) for i in range(1, len(words)) if words[i][0] == "ל" and len(words[i]) >= 4
                                    and words[i][1:] not in ix.heads]
    if not any(len(w) == 1 for w in words):              # a number at the end of the query ("… 256"), not "9 מגירות"
        order += [("n", i) for i, n in enumerate(plain_numbers) if n in (tail or ()) and n < 1000]   # "לגו 42115": never
    order += [("w", i) for i in range(len(words) - 1, 0, -1) if ("w", i) not in order and words[i] not in _LINE_OF
              and (any(c.isdigit() for c in words[i]) or words[i] in _SPEC_WORDS)]
    if len(order) > 6:
        return hits, words
    for size in (1, 2):
        for drop in combinations(order, size):
            kept = [w for i, w in enumerate(words) if ("w", i) not in drop]
            numbers = [n for i, n in enumerate(plain_numbers) if ("n", i) not in drop]
            found, used = _find_strict(ix, kept, numbers, measures, vertical, cap)
            if found:
                return found, used
    return _find_wider(ix, words, plain_numbers, measures, vertical, cap) or hits, words


def _known_in(vertical: str | None, word: str) -> bool:
    """A word the vertical's dictionary knows as a product (type name, entry, synonym), or a brand that has products.
    A vertical without a dictionary (pets, baby, home, office today) knows every word: it is not held to this rule."""
    names = routing.names_of(vertical or "")
    if not names:
        return True
    w = taxo.norm(word)
    if w in names or (len(w) > 3 and w[0] in "הלבו" and w[1:] in names) or (len(w) > 4 and w.endswith(_PLURALS) and w[:-2] in names):
        return True
    return any(b.get("how") == "alias" and b.get("products") for b in forms.brand_of(w))


def _find_wider(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
                vertical: str | None, cap: tuple | None):
    """The last steps, when the titles answer nothing. In every vertical: the query is a shop's whole name. Outside
    electronics (toys, pharmacy, furniture — titles there are short and the shopper adds plain words): a word may be
    met by the store's category ("קטאן משחק קופסא"); then the plain Hebrew words at the end are left out one by one
    ("בימבה לגיל שנה" -> "בימבה") and the answer says which (`relaxed`). Never a number, a Latin word or the first word."""
    if words and not plain_numbers and not measures:
        span = ix.words.span(_FACET + "S:" + " ".join(words))
        if span:
            rows = _rows_in_all(ix, [[span]], vertical)
            if cap is not None:
                rows = [r for r in rows if cap[0] <= ix.total[r] <= cap[1]]
            if rows:
                rows.sort(key=ix.price.__getitem__)
                found = _Hits(rows)
                found.main = set(rows)
                return found
    if vertical in (None, "electronics") or not words:
        return None
    found = _match(ix, words, plain_numbers, measures, vertical, False, cap, None, True)
    if found:
        return found
    if words and words[0] in _TOY_BRANDS:
        return None                                      # "לגו פיצה": no set of that theme; another set is not the answer
    for keep in range(len(words) - 1, 0, -1):
        left = words[keep:]
        if not all("א" <= w[0] <= "ת" and not any(c.isdigit() for c in w) for w in left):
            break
        if not any(_known_in(vertical, w) for w in words[:keep]):
            continue                                     # "תרופה לכאב ראש": what is kept must be a thing the vertical sells
        found = _match(ix, words[:keep], plain_numbers, measures, vertical, False, cap, None, True)
        if found:
            found.relaxed = list(left)
            return found
    return None


def _find_strict(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
                 vertical: str | None, cap: tuple | None = None) -> tuple[list[int], list[str]]:
    hits = _match(ix, words, plain_numbers, measures, vertical, False, cap)
    if not hits and words:                               # "לוגיטק", "גלאקסי", "גופרו": written in Hebrew, sold in Latin
        also = {}
        for w in words:
            if "א" <= w[0] <= "ת" and len(w) >= 2 and not routing.knows_name(w):
                same = [x for x in ix.sound.get(_hebrew_key(w), ()) if _same_ending(w, x)]
                if same:
                    also[w] = tuple(same)
        if also:
            # a word whose Latin form has aliases of its own ("גלאקסי" -> galaxy, a product line) becomes that word
            trial = [also[w][0] if w in also and also[w][0] in _ALIASES else w for w in words]
            found = _match(ix, trial, plain_numbers, measures, vertical, False, cap, also)
            if found:
                words, hits = trial, found
    if not hits and words:
        for i, word in enumerate(words):                 # repair one word at a time, keep the first repair that finds products
            for candidate in _spelling_candidates(ix, word):
                most = 1 if len(word) <= 8 else 2        # "גלימה" is not "גלריה", "קונדומים" not "קונוסים": one slip below nine letters
                same_sound = candidate[:1] + word[1:] if candidate[:1] in _SOUND_ALIKE.get(word[0], "") else word
                if _slips(same_sound, candidate, most) > most:
                    continue
                trial = words[:i] + [candidate] + words[i + 1:]
                found = _match(ix, trial, plain_numbers, measures, vertical, False, cap)
                if found:
                    words, hits = trial, found
                    break
            if hits:
                break
    if not hits and measures:
        hits = _match(ix, words, plain_numbers, measures, vertical, True, cap)
    return hits, words


def _present(ix: _Index, hits: list[int], mains, limit: int, group_models: bool, asked=None) -> list[dict]:
    out = _present_rows(ix, hits, mains, limit, group_models, asked)
    for key in ("relaxed", "corrected", "number_unmatched", "condition_missing"):
        said = getattr(hits, key, None)
        if said:                                         # "לא מצאנו 'קלאב', מציגים ריבוק"; "קראנו 'איימס' כ'אייס'"
            for d in out:
                d[key] = list(said)
    missing = getattr(hits, "missing", None)
    if missing:                                          # "ps5": games and accessories are shown, but the console is not here
        for d in out:
            d["product_missing"] = missing
    return out


def _present_rows(ix: _Index, hits: list[int], mains, limit: int, group_models: bool, asked=None) -> list[dict]:
    if group_models:
        return _group_by_model(ix, hits, mains, limit, asked)
    chosen = hits[:max(limit, 1)]                        # (store, sku) is the primary key: no row comes twice
    shown = _fetch(ix, chosen)
    out = [_to_dict(shown[r]) for r in chosen]
    if ix.apparel:
        for d, r in zip(out, chosen):
            _wearable(d, shown[r], asked)
    return out


# ── fashion, shoes and sports ────────────────────────────────────────────────────────────────────────────────────

def _understand(ix: _Index, query: str, known=None):
    def is_model_number(before: str, number: str) -> bool:
        return ix.words.find(_FACET + "m:" + before + " " + number) >= 0
    asked = apparel.understand(query, is_model_number, known)
    wanted = [w for w in asked.words if w not in _FILLERS]
    if wanted or asked.brands or asked.colours or asked.genders or asked.types:
        asked.words = wanted
    return asked


def _match_apparel(ix: _Index, asked, vertical: str | None) -> tuple[list[int], set[int]]:
    """Rows that satisfy every filter of the query, best first, and which of them are certain.

    Certain = the asked colour is the product's main colour, the asked size is in stock, the gender is stated and
    the title itself names the asked type. The rest stay in the answer but after them: a second colour, a size the
    store only lists, an unstated gender, a type known only from the store's category."""
    def facet(kind: str, *values: str) -> list[tuple[array, int, int]]:
        return [span for span in (ix.words.span(_FACET + kind + ":" + v) for v in values) if span]

    needs: list[list[tuple[array, int, int]]] = []
    for brand in asked.brands:
        needs.append(facet("b", brand))
    for colour in asked.colours:
        needs.append(facet("c", colour))
    for gender in asked.genders:
        needs.append(facet("g", gender, "?", *(("unisex",) if gender in ("men", "women") else ())))
    for kind in asked.types:
        needs.append(facet("t", kind))
    for size in asked.sizes:
        needs.append(facet("s", size) + facet("u", size, "*"))
    for w in asked.words:
        spans = _word_spans(ix, w, apparel._ALIAS_OF, "לבהו")
        if len(w) > 3 and "א" <= w[0] <= "ת" and w[-1] in "הת":    # "קסדת רכיבה" is also "קסדה", "מנורה" also "מנורת"
            spans = spans + _word_spans(ix, w[:-1] + ("ה" if w[-1] == "ת" else "ת"), apparel._ALIAS_OF, "לבהו")
        needs.append(spans)
    for number in asked.numbers:
        span = ix.numbers.span(float(number))
        needs.append([span] if span else [])
    found = _rows_in_all(ix, needs, vertical)
    if not found:
        return [], set()

    doubtful: set[int] = set()
    have = set(found)
    for colour in asked.colours:
        doubtful |= have - _rows_of(facet("p", colour))
    for size in asked.sizes:
        doubtful |= have - _rows_of(facet("s", size))
    if asked.genders:
        doubtful |= have & _rows_of(facet("g", "?"))
    for kind in asked.types:
        doubtful |= have - _rows_of(facet("n", kind))
    price = ix.price
    main = [r for r in found if r not in doubtful]
    rest = [r for r in found if r in doubtful]
    # FASHION_ENGINE_SPEC.md §1: a spare part never leads, nor a child's item when no child was asked for; the
    # product whose own noun is the asked type goes before one that mentions it; a confirmed size first; then price.
    # a part made for the asked thing ("צמיג לאופני הרים", "נעלי רכיבה לאופני כביש") comes after the thing itself
    made = _rows_of([sp for w in asked.words for sp in (ix.words.span("ל" + w),) if sp]) if asked.words else set()
    if made and not made.issuperset(found):
        main.sort(key=lambda r: r in made)
        rest.sort(key=lambda r: r in made)
    rank_key = getattr(apparel, "rank_key", None)
    facts = getattr(ix, "rank", None)
    order: dict[int, tuple] = {}
    if rank_key is not None and facts:
        sized = _rows_of([sp for size in asked.sizes for sp in facet("s", size)]) if asked.sizes else None
        count = len(facts)
        try:
            for r in found:
                f = facts[r] if r < count else None
                order[r] = (r in made,) + tuple(rank_key(asked, f or _NO_RANK_FACTS, price[r], sized is None or r in sized))
        except Exception:                                # noqa: BLE001 — a rule that fails must not empty the page
            order = {}
    if order:
        main.sort(key=order.__getitem__)
        rest.sort(key=order.__getitem__)
    else:
        main.sort(key=price.__getitem__)
        rest.sort(key=price.__getitem__)
    out = _Hits(main + rest)
    out.rank = {r: k[:-1] for r, k in order.items()}       # the key without the price: products of one standing
    return out, set(main)


def _rows_of(spans: list[tuple[array, int, int]]) -> set[int]:
    out: set[int] = set()
    for rows, lo, hi in spans:
        out.update(rows[lo:hi])
    return out


def _find_apparel(ix: _Index, asked, vertical: str | None, reread=None):
    """Exact first; then a slip in a brand / colour / type word; then one misspelled word repaired against the
    catalogue's words; then a number read as part of the name instead of as a size."""
    hits, main = _match_apparel(ix, asked, vertical) if asked.anything() else ([], set())
    if not hits and reread is not None:
        again = reread()
        if again.repaired and again.anything():
            asked = again
            hits, main = _match_apparel(ix, asked, vertical)
    if not asked.anything():
        return [], set(), asked
    if not hits and asked.words:
        original = asked.words
        for i, word in enumerate(original):
            for candidate in _strict_spelling_candidates(ix, word, apparel._ALIAS_OF):
                asked.words = original[:i] + [candidate] + original[i + 1:]
                hits, main = _match_apparel(ix, asked, vertical)
                if hits:
                    break
            if hits:
                break
        if not hits:
            asked.words = original
    # §3: still nothing: what the thing is for is left out ("גרבי כדורגל" -> גרביים), and the answer says so. Never
    # the brand, never the type. Free words are NOT left out: tried on 2026-12-10, "פומה קאלי" then showed any Puma
    # shoe as if it were the model (five brand + model queries failed for one gained).
    dropped: list[str] = []
    if not hits and not asked.words and len(asked.types) > 1:
        uses = getattr(apparel, "_USE_TYPES", frozenset())
        kept = [t for t in asked.types if t not in uses]
        if kept and len(kept) < len(asked.types):
            was = asked.types
            asked.types = kept
            hits, main = _match_apparel(ix, asked, vertical)
            if hits:
                dropped = [getattr(apparel, "TYPE_NAMES_HE", {}).get(t, t) for t in was if t in uses]
            else:
                asked.types = was
    if hits and dropped:
        hits.relaxed = dropped
    if not hits and asked.sizes and all(x.replace(".", "", 1).isdigit() for x in asked.sizes):
        asked.numbers, asked.sizes = asked.numbers + asked.sizes, []
        hits, main = _match_apparel(ix, asked, vertical)
    return hits, main, asked


_SIZE_ORDER = {"xxs": 0, "xs": 1, "s": 2, "m": 3, "l": 4, "xl": 5, "xxl": 6, "3xl": 7, "4xl": 8, "5xl": 9, "6xl": 10}


def _wearable(d: dict, row: dict, asked) -> None:
    """Adds to a result (or to one store's offer) what a clothes shopper needs to see."""
    f = apparel.describe(row["title"], row["brand"] or "", row["category"] or "", row.get("attrs") or "")
    def ordered(sizes):
        return sorted(sizes, key=lambda x: (0, float(x)) if x.replace(".", "", 1).isdigit() else (1, _SIZE_ORDER.get(x, 99)))
    d["sizes_in_stock"] = ordered(f.in_stock)
    d["sizes_listed"] = ordered(f.listed)
    if asked is not None and asked.sizes:
        d["size_status"] = "in_stock" if all(x in f.in_stock for x in asked.sizes) else "not_confirmed"
    else:
        d["size_status"] = None
    d["list_price"] = f.list_price if f.list_price and f.list_price > row["price"] else None
    d["colours"] = f.colours
    d["gender"] = sorted(f.genders)


def _price_text(price: float) -> str:
    return f"₪{price:,.0f}" if price == int(price) else f"₪{price:,.2f}"


def _group_by_model(ix: _Index, hits: list[int], mains: set[int], limit: int, asked=None) -> list[dict]:
    """One result per model: the cheapest offer, plus what the same model costs in the other stores.

    Three picks lead the list: the cheapest, the most widely sold, and a higher-end model.
    They rest on price and on how many stores carry the model — we hold no quality ratings.
    """
    group, store, price, total = ix.group, ix.store, ix.price, ix.total
    last = getattr(hits, "last", ())                  # rows that are accessories for what was asked
    siblings = getattr(ix, "barcode_rows", None)
    if siblings:
        # One barcode is one item whatever each store calls it ("אקמול" / "Acamol"): the other stores' offers of an
        # item that was found join it, after the rows that were found themselves.
        have = set(hits)
        more = [r for g in {group[r] for r in hits if group[r] in siblings} for r in siblings[g] if r not in have]
        if more:
            joined = _Hits(list(hits) + more)
            for name in ("main", "last", "special", "line", "missing", "tiers", "spread", "spread_per", "spread_top", "extra", "cheap"):
                if hasattr(hits, name):
                    setattr(joined, name, getattr(hits, name))
            hits = joined
    # hits are already sorted: main products first, then by price. `lead` keeps each model's first row;
    # `shared` holds, for models with more than one row, the cheapest row of every store.
    lead: dict[int, int] = {}
    shared: dict[int, dict[int, int]] = {}
    for r in hits:
        g = group[r]
        f = lead.setdefault(g, r)
        if f != r:
            per_store = shared.get(g)
            if per_store is None:
                per_store = shared[g] = {store[f]: f}
            s = store[r]
            best = per_store.get(s)
            if best is None or price[r] < price[best]:
                per_store[s] = r

    unpaid = [not affiliates.is_active(s) for s in ix.stores]
    known = ix.fee_known
    g_rows: list = []                                 # per model: its row, or its rows ordered cheapest total first
    g_price: list[float] = []
    g_main: list[bool] = []
    g_last: list[bool] = []
    g_special: list[bool] = []
    g_lead: list[int] = []
    special = getattr(hits, "special", ())
    tiers = getattr(hits, "tiers", None)
    for g, f in lead.items():
        per_store = shared.get(g) if shared else None
        if per_store is None or len(per_store) == 1:
            r = f if per_store is None else next(iter(per_store.values()))
            g_rows.append(r)
            g_price.append(total[r])
        else:
            # Compared on price with delivery when every store publishes its fee; otherwise on the product price
            # alone — the measure the comparison line names, so the lead is the cheapest by what the line says.
            measure = total if all(known[r] for r in per_store.values()) else price
            offers = sorted(per_store.values(), key=lambda r: (measure[r], total[r], unpaid[store[r]]))
            g_rows.append(offers)
            g_price.append(total[offers[0]])
        g_main.append(f in mains)
        g_last.append(f in last)
        g_special.append(f in special)
        g_lead.append(f)
    count = len(g_rows)
    # A broad search ("מקרר") also matches miniature variants (a 7-litre car fridge). They stay in the list,
    # but after the typical products: anything priced under a share of the median counts as a miniature.
    if tiers is None and True not in g_main:             # a brand-only search ("בוש"): no title starts with it
        g_main = [not x for x in g_last]
    main_prices = sorted(p for p, m in zip(g_price, g_main) if m)
    floor = main_prices[len(main_prices) // 2] * TYPICAL_PRICE_SHARE if len(main_prices) >= 8 else 0
    if getattr(hits, "line", False) and len(main_prices) >= 3:
        # A product line ("אייפון 16"): a case whose title has no accessory word is still priced like a case.
        # Measured against the dearer products, so that a majority of such cases cannot set the standard.
        floor = max(floor, main_prices[len(main_prices) * 3 // 4] * TYPICAL_PRICE_SHARE)
    ranked: tuple[list[int], ...] = ([], [], [], [], [], [])
    is_line = bool(getattr(hits, "line", False))
    for k in range(count):
        if tiers is not None:                            # the query's meaning decides: tier 0, then 1, 2, 3, 4
            tier = tiers.get(g_lead[k], 2)
            # the query's meaning decides, and the price floor of the matching set was applied in _rank: no second one here
            ranked[(1 if g_special[k] or (is_line and g_price[k] < floor) else 0) if tier == 0 else tier + 1].append(k)
        else:
            ranked[3 if g_last[k] else 2 if not g_main[k] else (1 if g_price[k] < floor or g_special[k] else 0)].append(k)
    by_price = g_price.__getitem__
    standing = getattr(hits, "rank", None) if ix.apparel else None
    if standing:                                         # fashion: the hits came ranked; a model stands where its best row does
        for bucket in ranked:
            bucket.sort(key=lambda k: (standing.get(g_lead[k], (9,)), g_price[k]))
    else:
        for bucket in ranked:
            bucket.sort(key=by_price)
    if tiers is not None:                                # a product far under its type's usual floor ends its bucket
        unsure = getattr(hits, "cheap", ())
        cheap_lead = lambda k: g_lead[k] in unsure  # noqa: E731
        extra = getattr(hits, "extra", frozenset())      # rows of the type whose titles lack the query's words: after the others
        for bucket in ranked:
            bucket.sort(key=lambda k: (cheap_lead(k), g_lead[k] in extra, g_price[k]))
    main = ranked[0]

    def stores_in(k: int) -> int:
        return len(g_rows[k]) if g_rows[k].__class__ is list else 1

    picks: list[tuple[str, str, int]] = []
    whole = main
    # the row each model shows: its first offer (cheapest by the measure the comparison names)
    ix_first = [rows[0] if rows.__class__ is list else rows for rows in g_rows]
    if standing and main:                                # the three picks come from the best-standing products only
        best = standing.get(g_lead[main[0]], (9,))
        main = sorted((k for k in main if standing.get(g_lead[k], (9,)) == best), key=by_price)
    if tiers is not None:
        # The dictionary read the query: the three picks are products of the expected types only — never a part, a
        # doubtful title, a product far under the type's price, nor (when titles with the query's word exist) a row
        # that joined by its type alone. Fewer such products means fewer picks.
        extra = getattr(hits, "extra", frozenset())
        def sure_model(k: int) -> bool:                  # every offer of the model is sure: stores may type one model differently
            rows = g_rows[k] if g_rows[k].__class__ is list else [g_rows[k]]
            return all(tiers.get(r, 2) == 0 and ix.role[r] == 0 and r not in unsure for r in rows) and not cheap_lead(k)
        sure = [k for k in main if sure_model(k)]
        main = [k for k in sure if g_lead[k] not in extra] or sure
        # the card's own price (the number the shopper reads), then the price with delivery
        main.sort(key=lambda k: (price[ix_first[k]], g_price[k]))
    if tiers is None and len(main) >= 3:
        named = [k for k in main if ix.role[g_lead[k]] != 2]
        if len(named) >= 3:                              # "משלוח מהיר", "יבואן רשמי בראון": the classifier finds no product in them
            main = named
    if len(main) >= 4 or (tiers is not None and main):
        picks.append(("cheapest", "הזול ביותר", main[0]))
        median = g_price[main[len(main) // 2]]
        popular = max(main, key=lambda k: (stores_in(k), -abs(g_price[k] - median)))
        if stores_in(popular) >= 2:
            picks.append(("popular", f"הפופולרי · נמכר ב-{stores_in(popular)} חנויות", popular))
        premium: int | None = main[min(len(main) - 1, int(len(main) * 0.8))] if len(main) >= 3 else None
        floor_price = max(g_price[k] for _, _, k in picks)
        if premium is not None and g_price[premium] <= floor_price:   # never a "higher-end" pick cheaper than the others
            dearer = [k for k in main if g_price[k] > floor_price]
            premium = dearer[len(dearer) // 2] if dearer else None
        if premium is not None:
            picks.append(("premium", "רמה גבוהה", premium))
    spread = getattr(hits, "spread", ())
    if tiers is not None and spread:                     # several expected types: the first screen shows each of them
        by_type: dict[int, list[int]] = {}
        for k in whole:
            by_type.setdefault(ix.typ[g_lead[k]], []).append(k)
        order_of = [t for t in spread if t in by_type] if hits.spread_top < 99 else sorted(by_type, key=lambda t: g_price[by_type[t][0]])
        queues = [list(by_type[t]) for t in order_of[:hits.spread_top]]
        slots = hits.spread_per * len(queues) if hits.spread_top < 99 else 6
        first: list[int] = []
        while len(first) < slots and any(queues):
            for q in queues:
                for _ in range(hits.spread_per):
                    if q and len(first) < slots:
                        first.append(q.pop(0))
        taken = set(first)
        ranked[0][:] = first + [k for k in whole if k not in taken]
    ordered: list[tuple[int, str | None, str | None]] = []
    used: set[int] = set()
    for code, label, k in picks:
        if k not in used:
            used.add(k)
            ordered.append((k, code, label))
    want = limit if limit >= 0 else count                # only the models that will be shown are read from disk
    for bucket in ranked:
        if len(ordered) >= want:
            break
        ordered += [(k, None, None) for k in bucket[:want + len(picks)] if k not in used]
    ordered = ordered[:limit]

    answer = [(g_rows[k] if g_rows[k].__class__ is list else [g_rows[k]], code, label) for k, code, label in ordered]
    shown = _fetch(ix, [r for rows, _, _ in answer for r in rows])
    out: list[dict] = []
    for rows, code, label in answer:
        offers = [_offer(shown[r]) for r in rows]
        best = offers[0]
        d = _to_dict(best["row"])
        for key in ("shipping_fee", "shipping_text", "total", "total_text", "instalments", "pickup", "delivery_days"):
            d[key] = best[key]
        d["model"] = model_key(best["row"]["title"])
        if ix.apparel:
            known = [apparel.describe(o["row"]["title"], o["row"]["brand"] or "", o["row"]["category"] or "",
                                      o["row"].get("attrs") or "", apparel.store_brand(o["row"]["store_name"] or "")) for o in offers]
            coded = next((f for f in known if f.rule in ("code", "sku")), None)
            d["model"] = coded.identity.split(":", 2)[1].upper() if coded else None
            d["identity"] = next((f.identity for f in known if f.identity), None)
            d["brand_key"] = next((f.brand for f in known if f.brand), None)   # a store that names no brand: its partner's
            group_colours = next((f.colours for f in known if f.colours), [])
        d["stores_count"] = len(offers)
        d["other_offers"] = [{k: v for k, v in o.items() if k != "row"} for o in offers[1:]]
        on = "total" if all(o["shipping_fee"] is not None for o in offers) else "price"     # same measure as the order
        d["saving"] = round(max(o[on] for o in offers) - best[on], 2) if len(offers) > 1 else 0
        if d["saving"] and max(o["price"] for o in offers) > min(o["price"] for o in offers) * _MAX_PRICE_RATIO:
            d["saving"] = 0                              # offers this far apart are not one product: claim nothing
        d["shipping_all_known"] = all(o["shipping_fee"] is not None for o in offers)
        with_plan = [o for o in offers if o["instalments"]]
        top = max(with_plan, key=lambda o: o["instalments"]) if with_plan else None
        d["best_instalments"] = (
            {"store_name": top["store_name"], "instalments": top["instalments"], "url": top["url"]}
            if top and top["store"] != best["store"] and top["instalments"] > (best["instalments"] or 0) else None
        )
        d["pick"] = code
        d["pick_label"] = label
        if ix.apparel:
            _wearable(d, best["row"], asked)
            d["colours"] = d["colours"] or group_colours
            for other, offer in zip(d["other_offers"], offers[1:]):
                extra: dict = {}
                _wearable(extra, offer["row"], asked)
                other["size_status"], other["sizes_in_stock"], other["list_price"] = (
                    extra["size_status"], extra["sizes_in_stock"], extra["list_price"])
        out.append(d)
    return out


_SHOWN = "store, store_name, sku, title, price, url, image, brand, category, vertical, in_stock, updated_at"


def _shown_row(values: tuple, specs: str | None, attrs: str | None = None) -> dict:
    """A database row as the search shows it: the fields of `Product`, the title cleaned, plus `updated_at`."""
    row = dict(zip(("store", "store_name", "sku", "title", "price", "url", "image", "brand", "category", "vertical",
                    "in_stock", "updated_at"), values))
    row["title"] = clean_text(row["title"] if isinstance(row["title"], str) else "")
    row["in_stock"] = bool(row["in_stock"])
    row["specs"] = specs if isinstance(specs, str) else ""
    if not isinstance(row["url"], str):                  # a product without a link must not break the whole answer
        row["url"] = ""
    if attrs is not None:
        row["attrs"] = attrs
    return row


def _fetch(ix: _Index, rows: list[int]) -> dict[int, dict]:
    """Read from SQLite the rows that go into the answer, by rowid. Raises _Stale if the file is no longer the loaded one."""
    out: dict[int, dict] = {}
    if not rows:
        return out
    by_rowid = {ix.rowid[r]: r for r in rows}
    ids = list(by_rowid)
    con = sqlite3.connect(DB_PATH)
    try:
        columns = [c[1] for c in con.execute("PRAGMA table_info(products)")]
        has_specs = "specs" in columns
        wears = ix.apparel and "attrs" in columns
        shown = _optional(columns, *_SHOWN.split(", "))
        for at in range(0, len(ids), 500):
            part = ids[at:at + 500]
            for rec in con.execute(
                    f"SELECT rowid, {shown}, {'specs' if has_specs else chr(39) * 2}{', attrs' if wears else ''} FROM products"
                    f" WHERE rowid IN ({','.join('?' * len(part))})", part):
                r = by_rowid[rec[0]]
                row = _shown_row(rec[1:-2], rec[-2], rec[-1] or "") if wears else _shown_row(rec[1:-1], rec[-1])
                if (row["store"] != ix.stores[ix.store[r]] or row["price"] != ix.price[r]
                        or _stale_guard(row["sku"]) != ix.guard[r]):
                    raise _Stale()
                out[r] = row
    except sqlite3.Error as exc:
        raise _Stale() from exc
    finally:
        con.close()
    if len(out) != len(by_rowid):
        raise _Stale()
    return out


def _offer(row: dict) -> dict:
    """One store's offer for a model, priced as the buyer pays it: product plus published delivery fee."""
    store, price = row["store"], row["price"]
    units = _read_sizes(_words(row["title"]), row["specs"])[1]
    inches = (units.get("אינץ") or [None])[0]
    fee, text = shipping.delivery(store, price, row["title"], inches)
    total = price + (fee or 0)
    return {
        "row": row, "store": store, "store_name": row["store_name"], "title": row["title"],
        "condition": _row_condition(row), "condition_label": CONDITION_LABELS.get(_row_condition(row) or ""),
        "import_type": _import_type(row), "price": price,
        "price_text": _price_text(price), "url": affiliates.tag(store, row["url"]),
        "shipping_fee": fee, "shipping_text": text, "total": total, "total_text": _price_text(total),
        "instalments": shipping.instalments(store), "pickup": shipping.pickup(store),
        "delivery_days": shipping.delivery_days(store),
    }


def _to_dict(row: dict) -> dict:
    d = {k: row[k] for k in ("store", "store_name", "sku", "title", "price", "url", "image", "brand", "category",
                             "vertical", "in_stock")}
    d["url"] = affiliates.tag(row["store"], d["url"])
    d["price_text"] = _price_text(row["price"])
    d["updated_at"] = row["updated_at"]
    d["condition"] = _row_condition(row)
    d["condition_label"] = CONDITION_LABELS.get(d["condition"] or "")        # Hebrew words for the card; None for new
    d["import_type"] = _import_type(row)                 # "parallel" / "official" / None    # None = new; "refurbished", "display", "used", "open_box", "surplus"
    return d


def get(store: str, sku: str) -> dict | None:
    """One product by its key, read straight from the database (only products that a search could return)."""
    if _index is None:
        load()
    if not os.path.exists(DB_PATH):
        return None
    con = sqlite3.connect(DB_PATH)
    try:
        columns = [c[1] for c in con.execute("PRAGMA table_info(products)")]
        rec = con.execute(f"SELECT {_optional(columns, *_SHOWN.split(', '))} FROM products WHERE store = ? AND sku = ?"
                          + (" AND in_stock = 1" if "in_stock" in columns else "")
                          + " AND typeof(price) IN ('integer', 'real') AND price > 0",
                          (store, sku)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return _to_dict(_shown_row(rec, "")) if rec else None


def stats() -> dict:
    ix = _index
    if ix is None:
        return {"products": 0, "by_store": {}, "last_crawl": 0}
    by_store, newest = dict(ix.electronics.by_store), ix.electronics.last_crawl
    if ix.apparel is not None:
        for name, count in ix.apparel.by_store.items():
            by_store[name] = by_store.get(name, 0) + count
        newest = max(newest, ix.apparel.last_crawl)
    out = {"products": ix.n, "by_store": by_store, "last_crawl": newest}
    if getattr(ix, "problems", 0):
        out["load_problems"] = ix.problems
    return out
