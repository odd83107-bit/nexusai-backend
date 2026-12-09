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
import sqlite3
import threading
import time
import zlib
from array import array
from bisect import bisect_left

from . import affiliates, shipping
from .models import Product, clean_text

DB_PATH = os.environ.get("CATALOG_DB", os.path.join(os.path.dirname(__file__), "catalog.db"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT,
    brand TEXT, category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT DEFAULT '',
    PRIMARY KEY (store, sku)
)"""

_QUOTES = re.compile(r"[\"'׳״`]")
_UNIT_ALIASES = {
    "ליטר": "ליטר", "ליטרים": "ליטר", "ל": "ליטר",
    "קג": "קג", "קילו": "קג", "קילוגרם": "קג",
    "אינץ": "אינץ", "אינטש": "אינץ", "inch": "אינץ",
    "כס": "כס", "כח": "כס", "כוח": "כס",
    "gb": "gb", "גיגה": "gb", "tb": "tb", "טרה": "tb",
    "וואט": "w", "ואט": "w", "w": "w",
}
# A fridge sold as "598 liters" still answers "600 liters"; model numbers get no tolerance.
_TOLERANCE = {"ליטר": 0.05, "אינץ": 0.0, "קג": 0.0, "כס": 0.0, "gb": 0.0, "tb": 0.0, "w": 0.05}
# How people type it -> how stores write it.
_QUERY_REWRITES = [
    (r"אל[ -]?ג.?י(?![א-ת])", "lg"), (r"דה[ -]לונגי", "דלונגי"), (r"אייר ?פרייר|air ?fryer", "סיר ללא שמן"),
    (r"washing machine", "מכונת כביסה"), (r"refrigerator|fridge", "מקרר"), (r"dishwasher", "מדיח כלים"),
    (r"vacuum( cleaner)?", "שואב אבק"), (r"air ?conditioner", "מזגן"), (r"microwave", "מיקרוגל"),
    (r"(?<![a-z])(oven)(?![a-z])", "תנור"), (r"freezer", "מקפיא"), (r"(?<![a-z])dryer(?![a-z])", "מייבש כביסה"),
    (r"כו?ח[ות]? סוס", "כס"), (r"(?<=\d) ?כו?ח(?![א-ת])", " כס"), (r"(?<![a-z0-9])tv(?![a-z0-9])", "טלוויזיה"), (r"טלויזיה", "טלוויזיה"), (r"קילו(גרם)?(?![א-ת])", "קג"),
    (r"אינצ'?", "אינץ"), (r"(?<![a-z])inch(es)?(?![a-z])", "אינץ"),
]
# Words that mean the same thing: a brand in Hebrew and Latin letters, or two names for one product.
_ALIAS_GROUPS = [
    ("lg", "אלגי"), ("samsung", "סמסונג"), ("bosch", "בוש"), ("siemens", "סימנס"), ("dyson", "דייסון", "דיסון"),
    ("delonghi", "דלונגי", "דהלונגי"), ("electrolux", "אלקטרולוקס"), ("sharp", "שארפ"), ("haier", "האייר"),
    ("hisense", "הייסנס"), ("midea", "מידאה"), ("beko", "בקו"), ("miele", "מילה"), ("philips", "פיליפס"),
    ("sony", "סוני"), ("xiaomi", "שיאומי"), ("tadiran", "תדיראן"), ("electra", "אלקטרה"), ("tornado", "טורנדו"),
    ("whirlpool", "וירלפול"), ("kenwood", "קנווד"), ("tefal", "טפאל"), ("braun", "בראון"), ("ninja", "נינגה"),
    ("aeg", "אאג"), ("tcl", "טיסיאל"), ("candy", "קנדי"), ("blomberg", "בלומברג"), ("smeg", "סמג"),
    ("מקפיא", "פריזר"), ("קדמי", "קידמי", "חזית"), ("טלוויזיה", "טלויזיה"), ("מיקרוגל", "מיקרו"),
]
_ALIASES: dict[str, tuple[str, ...]] = {w: group for group in _ALIAS_GROUPS for w in group}
_HEB_PREFIXES = "הלבומכש"


def _norm(text: str) -> str:
    return _QUOTES.sub("", text.lower()).replace("״", "")


_DIGIT_THEN_LETTER = re.compile(r"(\d)([^\d\s.,x*%/-])")
_WORD = re.compile(r"[\w֐-׿%.]+")


def _words(text: str) -> list[str]:
    # split digits from attached Hebrew/Latin unit letters: "8קג" -> "8", "קג"
    return _WORD.findall(_DIGIT_THEN_LETTER.sub(r"\1 \2", _norm(text)))


def _stem(word: str) -> str:
    for suffix in ("ים", "ות"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def save(products: list[Product], store: str) -> int:
    """Replace one store's rows atomically, so a failed crawl never empties the index."""
    con = sqlite3.connect(DB_PATH)
    con.execute(_SCHEMA)
    if "specs" not in [c[1] for c in con.execute("PRAGMA table_info(products)")]:
        con.execute("ALTER TABLE products ADD COLUMN specs TEXT DEFAULT ''")
    now = int(time.time())
    with con:
        con.execute("DELETE FROM products WHERE store = ?", (store,))
        con.executemany(
            "INSERT OR REPLACE INTO products (store, store_name, sku, title, price, url, image, brand, category,"
            " vertical, in_stock, updated_at, specs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(p.store, p.store_name, p.sku, p.title, p.price, p.url, p.image, p.brand, p.category,
              p.vertical, int(p.in_stock), now, p.specs) for p in products],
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
    """Manufacturer model code in a title (e.g. RT42CG6004S9, SJ-5878-SL), normalised; None when there is none."""
    best = ""
    for token in _MODEL_TOKEN.findall(title):
        code = token.translate(_NOT_CODE)                # only letters and digits are left
        if len(code) >= 5 and len(code) > len(best):
            letters = len(code.translate(_DIGITS))
            if letters >= 2 and len(code) - letters >= 2:
                best = code
    return best.upper() or None


_NOT_CODE = str.maketrans("", "", "-/.~")
_DIGITS = str.maketrans("", "", "0123456789")


def _parse(query: str) -> tuple[list[str], list[float], list[tuple[str, float]]]:
    tokens = _words(query)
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
        for unit, values in found.items():
            units.setdefault(unit, values)
    return numbers, units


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


class _Index:
    """Everything a search needs to match and rank, in flat arrays indexed by row number (rows in database order).

    What is only shown (title, link, image, store name, specs) stays in SQLite and is read by rowid for the
    dozen rows that end up in the answer.
    """
    __slots__ = ("n", "rowid", "guard", "price", "total", "group", "store", "stores", "first", "vertical", "verticals",
                 "words", "stems", "numbers", "units", "vocab", "vocab_by_letter", "by_store", "last_crawl", "mtime")

    def __len__(self) -> int:
        return self.n


def _build(path: str) -> _Index:
    ix = _Index()
    ix.mtime = os.path.getmtime(path)
    rowid, guard = array("q"), array("I")
    price, total = array("d"), array("d")
    group, store_of, vertical_of = array("i"), array("H"), array("H")
    first_word: list[str | None] = []
    store_ids: dict[str, int] = {}
    vertical_ids: dict = {}
    group_ids: dict[str, int] = {}
    words_p: dict[str, object] = {}
    stems_p: dict[str, object] = {}
    numbers_p: dict[float, object] = {}
    units_p: dict[str, dict[float, object]] = {}
    by_store: dict[str, int] = {}
    newest = 0
    intern_first: dict[str, str] = {}
    delivery = shipping.delivery

    collecting = gc.isenabled()
    gc.disable()                 # nothing here forms a cycle, and the collector otherwise doubles the load time
    con = sqlite3.connect(path)
    try:
        has_specs = "specs" in [c[1] for c in con.execute("PRAGMA table_info(products)")]
        cur = con.execute(
            "SELECT rowid, store, store_name, sku, title, price, vertical, updated_at, "
            + ("specs" if has_specs else "''") + " FROM products WHERE in_stock = 1 AND price > 0 ORDER BY rowid")
        n = 0
        for rid, store, store_name, sku, title, row_price, vertical, updated, specs in cur:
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
                _add(stems_p, w, n)                  # a plural's stem, where the title lacks the singular itself
            numbers, units = _read_sizes(words, specs or "")
            for value in numbers:
                if value == value:                       # a title word "nan" never equals a number that is asked for
                    _add(numbers_p, value, n)
            for unit, values in units.items():
                per_unit = units_p.setdefault(unit, {})
                for value in set(values):
                    if value == value:
                        _add(per_unit, value, n)

            key = _group_key(title)
            gid = group_ids.get(key)
            if gid is None:
                gid = group_ids[key] = len(group_ids)
            sid = store_ids.get(store)
            if sid is None:
                sid = store_ids[store] = len(store_ids)
            vid = vertical_ids.get(vertical)
            if vid is None:
                vid = vertical_ids[vertical] = len(vertical_ids)
            fee = delivery(store, row_price, title, (units.get("אינץ") or [None])[0])[0]

            rowid.append(rid)
            guard.append(_stale_guard(sku))
            price.append(row_price)
            total.append(row_price + (fee or 0))
            group.append(gid)
            store_of.append(sid)
            vertical_of.append(vid)
            first_word.append(intern_first.setdefault(words[0], words[0]) if words else None)
            by_store[store_name] = by_store.get(store_name, 0) + 1
            if updated is not None and updated > newest:
                newest = updated
            n += 1
    finally:
        con.close()
        if collecting:
            gc.enable()
    del group_ids, intern_first

    ix.n = n
    ix.rowid, ix.guard, ix.price, ix.total, ix.group = rowid, guard, price, total, group
    ix.store, ix.vertical = store_of, vertical_of
    ix.stores = list(store_ids)
    ix.verticals = vertical_ids
    ix.by_store, ix.last_crawl = by_store, newest
    ix.words = _WordTable(words_p)
    del words_p
    ix.stems = _WordTable(stems_p)
    del stems_p
    ix.numbers = _NumberTable(numbers_p)
    ix.units = {unit: _NumberTable(p) for unit, p in units_p.items()}
    find = ix.words.find
    first_ids = {w: find(w) for w in set(first_word) if w is not None}
    ix.first = array("i", [first_ids[w] if w is not None else -1 for w in first_word])

    # The spelling vocabulary: words (or their stems) of 3+ letters without digits that at least 3 products carry.
    counts: dict[str, int] = {}
    for table in (ix.words, ix.stems):
        for w, rows in table.items():
            if len(w) >= 3 and not any(c.isdigit() for c in w):
                counts[w] = counts.get(w, 0) + rows
    ix.vocab = {w for w, c in counts.items() if c >= 3}
    by_letter: dict[str, dict[int, list[str]]] = {}
    for w in ix.vocab:
        by_letter.setdefault(w[0], {}).setdefault(len(w), []).append(w)
    ix.vocab_by_letter = by_letter
    return ix


class _RowsView:
    """Stands in for the old `_rows` list, for callers that only ask how many products are loaded."""

    def __len__(self) -> int:
        return _index.n if _index is not None else 0


_index: _Index | None = None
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
        ix = _build(new_db_path)
        os.replace(new_db_path, DB_PATH)
        ix.mtime = os.path.getmtime(DB_PATH)
        _index, _vocab, _loaded_mtime = ix, ix.vocab, ix.mtime
        return ix.n


def _load() -> int:
    global _index, _loaded_mtime, _vocab
    if not os.path.exists(DB_PATH):
        _index = None
        return 0
    ix = _build(DB_PATH)
    _index, _vocab, _loaded_mtime = ix, ix.vocab, ix.mtime
    return ix.n


def _current() -> _Index | None:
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


def _word_spans(ix: _Index, q: str) -> list[tuple[array, int, int]]:
    """Every list of rows that satisfies one query word: the word, its aliases, its stem, Hebrew one-letter prefixes."""
    forms = _ALIASES.get(q, (q,))
    if len(q) >= 4 and q[0] in _HEB_PREFIXES and q not in ix.vocab:      # query-side prefix: "בדלת" -> "דלת"
        forms = (*forms, q[1:])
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


def _main_words(ix: _Index, head: str | None) -> set[int]:
    """Ids of the first-words that make a title "the product itself" for this query ("מקרר ...", "מקררים ...")."""
    if not head:
        return set()
    head_forms = _ALIASES.get(head, {head})
    bases = set(head_forms) | {_stem(head)}
    out = set()
    for first in bases | {b + s for b in bases for s in ("ים", "ות")}:
        if first in head_forms or _stem(first) in head_forms or _stem(first) == _stem(head):
            i = ix.words.find(first)
            if i >= 0:
                out.add(i)
    return out


def _match(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
           vertical: str | None, wide: bool) -> list[int]:
    """Rows that satisfy the whole query, ordered as results: the product itself before accessories, then by price."""
    needs: list[list[tuple[array, int, int]]] = []       # each entry: row lists of which a product must be in one
    for w in words:
        needs.append(_word_spans(ix, w))
    for n in plain_numbers:
        span = ix.numbers.span(n)
        needs.append([span] if span else [])
    for unit, value in measures:
        tol = value * _TOLERANCE.get(unit, 0.0)
        if wide:
            tol = max(tol * 2, value * 0.1)
        table = ix.units.get(unit)
        needs.append(table.spans_near(value, tol) if table else [])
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

    price = ix.price.__getitem__
    mains = _main_words(ix, words[0] if words else None)
    if not mains:
        found.sort(key=price)
        return found
    first = ix.first
    main, rest = [], []
    for r in found:
        (main if first[r] in mains else rest).append(r)
    main.sort(key=price)
    rest.sort(key=price)
    return main + rest


def _spelling_candidates(ix: _Index, word: str) -> list[str]:
    """Catalogue words close to one it has never seen ("כביסא" -> "כביסה"); empty when the word is known."""
    if word in ix.vocab or word in _ALIASES or len(word) < 4 or any(c.isdigit() for c in word):
        return []
    # Only words of a similar length can pass the 0.74 cutoff; difflib itself applies the same test first.
    pool = [w for size, bucket in ix.vocab_by_letter.get(word[0], {}).items()
            if 2.0 * min(size, len(word)) / (size + len(word)) >= _SPELLING_CUTOFF for w in bucket]
    return difflib.get_close_matches(word, pool, n=4, cutoff=_SPELLING_CUTOFF)


_SPELLING_CUTOFF = 0.74


class _Stale(Exception):
    """The database file was replaced between matching and reading the rows to show."""


def search(query: str, limit: int = 20, vertical: str | None = None, group_models: bool = False) -> list[dict]:
    ix = _current()
    for phrase, short in _QUERY_REWRITES:
        query = re.sub(phrase, short, query, flags=re.IGNORECASE)
    words, plain_numbers, measures = _parse(query)
    if not (words or plain_numbers or measures) or ix is None:
        return []
    try:
        return _search(ix, words, plain_numbers, measures, limit, vertical, group_models)
    except _Stale:
        load()
        if _index is None:
            return []
        return _search(_index, words, plain_numbers, measures, limit, vertical, group_models)


def _search(ix: _Index, words: list[str], plain_numbers: list[float], measures: list[tuple[str, float]],
            limit: int, vertical: str | None, group_models: bool) -> list[dict]:
    # Exact first; then spelling repair; then a wider size range. Each step runs only if the previous found nothing.
    hits = _match(ix, words, plain_numbers, measures, vertical, wide=False)
    if not hits and words:
        for i, word in enumerate(words):                 # repair one word at a time, keep the first repair that finds products
            for candidate in _spelling_candidates(ix, word):
                trial = words[:i] + [candidate] + words[i + 1:]
                found = _match(ix, trial, plain_numbers, measures, vertical, wide=False)
                if found:
                    words, hits = trial, found
                    break
            if hits:
                break
    if not hits and measures:
        hits = _match(ix, words, plain_numbers, measures, vertical, wide=True)

    if group_models:
        return _group_by_model(ix, hits, _main_words(ix, words[0] if words else None), limit)
    chosen = hits[:max(limit, 1)]                        # (store, sku) is the primary key: no row comes twice
    shown = _fetch(ix, chosen)
    return [_to_dict(shown[r]) for r in chosen]


def _price_text(price: float) -> str:
    return f"₪{price:,.0f}" if price == int(price) else f"₪{price:,.2f}"


def _group_by_model(ix: _Index, hits: list[int], mains: set[int], limit: int) -> list[dict]:
    """One result per model: the cheapest offer, plus what the same model costs in the other stores.

    Three picks lead the list: the cheapest, the most widely sold, and a higher-end model.
    They rest on price and on how many stores carry the model — we hold no quality ratings.
    """
    group, store, price, total, first_word = ix.group, ix.store, ix.price, ix.total, ix.first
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
    g_rows: list = []                                 # per model: its row, or its rows ordered cheapest total first
    g_price: list[float] = []
    g_main: list[bool] = []
    for g, f in lead.items():
        per_store = shared.get(g) if shared else None
        if per_store is None or len(per_store) == 1:
            r = f if per_store is None else next(iter(per_store.values()))
            g_rows.append(r)
            g_price.append(total[r])
        else:
            offers = sorted(per_store.values(), key=lambda r: (total[r], unpaid[store[r]]))
            g_rows.append(offers)
            g_price.append(total[offers[0]])
        g_main.append(first_word[f] in mains)
    count = len(g_rows)
    # A broad search ("מקרר") also matches miniature variants (a 7-litre car fridge). They stay in the list,
    # but after the typical products: anything priced under a share of the median counts as a miniature.
    if True not in g_main:                               # a brand-only search ("בוש"): no title starts with it
        g_main = [True] * count
    main_prices = sorted(p for p, m in zip(g_price, g_main) if m)
    floor = main_prices[len(main_prices) // 2] * TYPICAL_PRICE_SHARE if len(main_prices) >= 8 else 0
    ranked: tuple[list[int], list[int], list[int]] = ([], [], [])
    for k in range(count):
        ranked[2 if not g_main[k] else (1 if g_price[k] < floor else 0)].append(k)
    by_price = g_price.__getitem__
    for bucket in ranked:
        bucket.sort(key=by_price)
    main = ranked[0]

    def stores_in(k: int) -> int:
        return len(g_rows[k]) if g_rows[k].__class__ is list else 1

    picks: list[tuple[str, str, int]] = []
    if len(main) >= 4:
        picks.append(("cheapest", "הזול ביותר", main[0]))
        median = g_price[main[len(main) // 2]]
        popular = max(main, key=lambda k: (stores_in(k), -abs(g_price[k] - median)))
        if stores_in(popular) >= 2:
            picks.append(("popular", f"הפופולרי · נמכר ב-{stores_in(popular)} חנויות", popular))
        premium: int | None = main[min(len(main) - 1, int(len(main) * 0.8))]
        floor_price = max(g_price[k] for _, _, k in picks)
        if g_price[premium] <= floor_price:              # never show a "higher-end" pick cheaper than the others
            dearer = [k for k in main if g_price[k] > floor_price]
            premium = dearer[len(dearer) // 2] if dearer else None
        if premium is not None:
            picks.append(("premium", "רמה גבוהה", premium))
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
        d["stores_count"] = len(offers)
        d["other_offers"] = [{k: v for k, v in o.items() if k != "row"} for o in offers[1:]]
        d["saving"] = round(max(o["total"] for o in offers) - best["total"], 2) if len(offers) > 1 else 0
        d["shipping_all_known"] = all(o["shipping_fee"] is not None for o in offers)
        with_plan = [o for o in offers if o["instalments"]]
        top = max(with_plan, key=lambda o: o["instalments"]) if with_plan else None
        d["best_instalments"] = (
            {"store_name": top["store_name"], "instalments": top["instalments"], "url": top["url"]}
            if top and top["store"] != best["store"] and top["instalments"] > (best["instalments"] or 0) else None
        )
        d["pick"] = code
        d["pick_label"] = label
        out.append(d)
    return out


_SHOWN = "store, store_name, sku, title, price, url, image, brand, category, vertical, in_stock, updated_at"


def _shown_row(values: tuple, specs: str | None) -> dict:
    """A database row as the search shows it: the fields of `Product`, the title cleaned, plus `updated_at`."""
    row = dict(zip(("store", "store_name", "sku", "title", "price", "url", "image", "brand", "category", "vertical",
                    "in_stock", "updated_at"), values))
    row["title"] = clean_text(row["title"])
    row["in_stock"] = bool(row["in_stock"])
    row["specs"] = specs or ""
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
        has_specs = "specs" in [c[1] for c in con.execute("PRAGMA table_info(products)")]
        for at in range(0, len(ids), 500):
            part = ids[at:at + 500]
            for rec in con.execute(
                    f"SELECT rowid, {_SHOWN}, {'specs' if has_specs else chr(39) * 2} FROM products"
                    f" WHERE rowid IN ({','.join('?' * len(part))})", part):
                r = by_rowid[rec[0]]
                row = _shown_row(rec[1:-1], rec[-1])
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
        "row": row, "store": store, "store_name": row["store_name"], "price": price,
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
    return d


def get(store: str, sku: str) -> dict | None:
    """One product by its key, read straight from the database (only products that a search could return)."""
    if _index is None:
        load()
    if not os.path.exists(DB_PATH):
        return None
    con = sqlite3.connect(DB_PATH)
    try:
        rec = con.execute(f"SELECT {_SHOWN} FROM products WHERE store = ? AND sku = ? AND in_stock = 1 AND price > 0",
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
    return {"products": ix.n, "by_store": dict(ix.by_store), "last_crawl": ix.last_crawl}
