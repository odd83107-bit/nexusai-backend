"""Offline identity of products: which rows in different stores are the same item, decided once after the crawl.

    python -m catalog.identity <catalog.db> [identity.db]

reads the catalogue and writes a small sidecar file (default `identity.db` next to the catalogue) with one row for
every product that shares an item with a product of another store:

    identity(store, sku, gid, rung)      gid = one number per item, the same in every store; rung = the strongest
                                          evidence that tied it: "barcode" | "code" | "title"

The search engine reads it and uses `gid` as the row's group key (one line in `_Builder.add`: look the product up and
use `"idn:%d" % gid` as the key instead of its own). Products not listed stand alone, as before.

The rules are the measured ladder of research/verticals/matching.md. A wrong merge is worse than a missed one, so
every rung is strict and every group is checked:

  1. barcode   GS1 check digit valid; a barcode read from a bare sku counts only for a store whose numeric skus
               mostly pass the check digit (otherwise they are internal numbers); 5+ leading zeros are not a barcode.
               Not joined: a stated size that differs, or a pack / set / tester / refill word on one side only.
  2. code      games: the LEGO / Playmobil set number in the title, with the brand named. Same pack rule.
  3. title     pharma, games, furniture, pets, home, office, baby: the title with its words, measures,
               concentration, gender and pack flag normalised is the same (>= 3 words), prices within 3x of the
               middle price of the others.
Never joined: two products of one store (a group keeps one row per store), products of electronics / fashion /
sports / music (their engines have their own rules), a title of fewer than 3 words.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict

TITLE_VERTICALS = frozenset(("pharma", "games", "furniture", "pets", "home", "office", "baby"))
BARCODE_VERTICALS = frozenset(("pharma", "games", "furniture", "pets", "home", "office", "baby", "books"))
MAX_PRICE_RATIO = 3.0
MIN_CORE_WORDS = 3
MAX_BUCKET = 60                     # a key shared by more rows than this is a generic title, not an item

_UNIT = {"מל": "ml", 'מ"ל': "ml", "מ''ל": "ml", "ml": "ml", "מיליליטר": "ml", "ליטר": "l", "l": "l",
         "גרם": "g", "גר": "g", "גר'": "g", "g": "g", "gr": "g", "קג": "kg", 'ק"ג': "kg", "kg": "kg",
         "יח": "u", "יח'": "u", "יחידות": "u", "יחידה": "u", "כמוסות": "cap", "קפסולות": "cap", "caps": "cap",
         "capsules": "cap", "טבליות": "tab", "tabs": "tab", "tablets": "tab", "כדורים": "pill",
         "מג": "mg", 'מ"ג': "mg", "mg": "mg", "oz": "oz", "חלקים": "pcs", "חלקי": "pcs", "pcs": "pcs",
         'ס"מ': "cm", "סמ": "cm", "cm": "cm", "מ'": "m", "מטר": "m"}
_UNITS = "|".join(re.escape(u) for u in sorted(_UNIT, key=len, reverse=True))
_SIZE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(" + _UNITS + r")(?![a-zא-ת])")
_SPF = re.compile(r"spf\s*(\d+)")
_CONC = [(re.compile(r"(?<![a-zא-ת])(?:א\.?ד\.?פ\.?|e\.?d\.?p\.?|או דה פרפיום|eau de parfum)(?![a-zא-ת])"), "edp"),
         (re.compile(r"(?<![a-zא-ת])(?:א\.?ד\.?ט\.?|e\.?d\.?t\.?|או דה טואלט|eau de toilette)(?![a-zא-ת])"), "edt"),
         (re.compile(r"(?<![a-zא-ת])(?:אקסטר(?:י)?ט(?: דה פרפיום)?|extrait(?: de parfum)?)(?![a-zא-ת])"), "ext"),
         (re.compile(r"(?<![a-zא-ת])(?:או דה קולון|eau de cologne|cologne|קולון)(?![a-zא-ת])"), "edc"),
         (re.compile(r"(?<![a-zא-ת])(?:אליקסיר|elixir)(?![a-zא-ת])"), "elx"),
         (re.compile(r"(?<![a-zא-ת])(?:(?:לה )?פרפיום|(?:le )?parfum)(?![a-zא-ת])"), "parfum")]
_GENDER = {"לאישה": "f", "לאשה": "f", "לנשים": "f", "נשים": "f", "women": "f", "woman": "f", "femme": "f",
           "לגבר": "m", "לגברים": "m", "גברים": "m", "men": "m", "man": "m", "homme": "m",
           "יוניסקס": "u", "unisex": "u"}
_STOP = frozenset("של עם ל את או the for with and by de new חדש מבצע במבצע בושם מקורי".split())
_PACK = re.compile(r"מארז|(?<![א-ת])סט(?![א-ת])|ערכ|זוג|שלישי|רביעי|\+|טסטר|tester|refill|מילוי|\bset\b|\bkit\b|דוגמית|דוגמיות|sample")
_WORDS = re.compile(r"[^\w֐-׿]+")
_LEGO = re.compile(r"lego|לגו")
_PLAYMOBIL = re.compile(r"playmobil|פליימוביל")
_LEGO_NO = re.compile(r"(?<!\d)(\d{5})(?!\d)")
_PLAYMOBIL_NO = re.compile(r"(?<![\d])p?(\d{4,5})(?!\d)")


def parse_title(title: str):
    """(core words, measures, concentrations, genders, pack flag) of a title; the rest of identity is built from these."""
    s = " " + (title or "").lower().replace("״", '"').replace("”", '"').replace("“", '"').replace("׳", "'").replace("’", "'") + " "
    pack = bool(_PACK.search(s))
    sizes = set()
    for m in _SIZE.finditer(s):
        n, u = float(m.group(1).replace(",", ".")), _UNIT[m.group(2)]
        if u == "l":
            n, u = n * 1000, "ml"
        elif u == "kg":
            n, u = n * 1000, "g"
        sizes.add((n, u))
    for m in _SPF.finditer(s):
        sizes.add((float(m.group(1)), "spf"))
    s = _SPF.sub(" ", _SIZE.sub(" ", s))
    conc = set()
    for rx, name in _CONC:
        t = rx.sub(" ", s)
        if t != s:
            conc.add(name)
            s = t
    words = [w for w in _WORDS.sub(" ", s).split() if w not in _STOP and (len(w) > 1 or w.isdigit())]
    gender = frozenset(_GENDER[w] for w in words if w in _GENDER)
    core = frozenset(w for w in words if w not in _GENDER)
    return core, frozenset(sizes), frozenset(conc), gender, pack


def _bad_zeros(code14: str, original: str) -> bool:
    return code14.startswith("00000") and len(original) != 8      # a UPC-E / EAN-8 keeps its 8 digits


class _Row:
    __slots__ = ("store", "sku", "vertical", "price", "bc", "bc_from_sku", "core", "size", "conc", "gender", "pack",
                 "set_no")


def _read(path: str):
    """Rows of the catalogue that take part, with the facts identity needs."""
    from .index import _barcode, _valid_barcode            # the same barcode reader the engine uses
    con = sqlite3.connect(path)
    columns = [c[1] for c in con.execute("PRAGMA table_info(products)")]
    where = "price > 0" + (" AND in_stock = 1" if "in_stock" in columns else "")
    spec = "specs" if "specs" in columns else "''"
    attrs = "attrs" if "attrs" in columns else "''"
    brand = "brand" if "brand" in columns else "''"
    cur = con.execute(f"SELECT store, sku, title, price, vertical, {spec}, {attrs}, {brand} FROM products WHERE {where}")
    rows, numeric, passing = [], Counter(), Counter()
    for store, sku, title, price, vertical, specs, at, br in cur:
        if vertical not in BARCODE_VERTICALS or not isinstance(price, (int, float)):
            continue
        sku = "" if sku is None else str(sku)
        if re.fullmatch(r"\d{8,14}", sku):
            numeric[store] += 1
            passing[store] += _valid_barcode(sku)
        r = _Row()
        r.store, r.sku, r.vertical, r.price = store, sku, vertical, float(price)
        explicit = _barcode(sku, specs, at, False, False)
        from_sku = None
        if explicit is None:
            from_sku = _barcode(sku, specs, at, True, vertical == "games")
        r.bc = explicit or from_sku
        r.bc_from_sku = explicit is None and from_sku is not None and vertical != "games"
        if r.bc and _bad_zeros(r.bc, r.bc.lstrip("0")):
            r.bc = None
        text = (title or "").lower()
        r.set_no = None
        if vertical == "games":
            blob = text + " " + (br or "").lower()
            if _LEGO.search(blob):
                found = set(_LEGO_NO.findall(text))
                if len(found) == 1:
                    r.set_no = "lego:" + found.pop()
            elif _PLAYMOBIL.search(blob):
                found = set(_PLAYMOBIL_NO.findall(text))
                if len(found) == 1:
                    r.set_no = "playmobil:" + found.pop()
        if vertical in TITLE_VERTICALS or r.set_no:
            r.core, r.size, r.conc, r.gender, r.pack = parse_title(title)
        else:
            r.core, r.size, r.conc, r.gender, r.pack = frozenset(), frozenset(), frozenset(), frozenset(), bool(_PACK.search(text))
        rows.append(r)
    con.close()
    trusted = {s for s in numeric if numeric[s] >= 20 and passing[s] / numeric[s] >= 0.5}
    for r in rows:
        if r.bc and r.bc_from_sku and r.store not in trusted:
            r.bc = None
    return rows


def _classes(bucket: list[int], rows: list) -> list[list[int]]:
    """Split the rows that share a key into classes that may be one item: same pack flag, and measures that do not
    contradict (a row with no measure joins the one measured class of its pack flag, when there is exactly one)."""
    by_pack: dict[bool, list[int]] = defaultdict(list)
    for i in bucket:
        by_pack[rows[i].pack].append(i)
    out = []
    for members in by_pack.values():
        measured: dict[frozenset, list[int]] = defaultdict(list)
        plain = []
        for i in members:
            (measured[rows[i].size] if rows[i].size else plain).append(i)
        # measured classes that share a measure are one class
        keys = list(measured)
        merged: list[tuple[set, list[int]]] = []
        for k in keys:
            for entry in merged:
                if entry[0] & k:
                    entry[0].update(k)
                    entry[1].extend(measured[k])
                    break
            else:
                merged.append((set(k), list(measured[k])))
        if plain:
            if len(merged) == 1:
                merged[0][1].extend(plain)
            else:
                merged.append((set(), plain))
        out.extend(entry[1] for entry in merged)
    return out


def _one_per_store(members: list[int], rows: list) -> list[int]:
    count = Counter(rows[i].store for i in members)
    return [i for i in members if count[rows[i].store] == 1]


def _price_ok(members: list[int], rows: list) -> list[int]:
    if len(members) < 2:
        return members
    prices = sorted(rows[i].price for i in members)
    middle = prices[len(prices) // 2]
    return [i for i in members if middle / MAX_PRICE_RATIO <= rows[i].price <= middle * MAX_PRICE_RATIO]


def build(path: str) -> tuple[dict, dict]:
    """(identity, report). identity: (store, sku) -> (gid, rung) for every product that shares an item with another store."""
    started = time.time()
    rows = _read(path)
    parent = list(range(len(rows)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    tied: dict[int, str] = {}                   # row -> strongest rung that tied it
    rank = {"barcode": 0, "code": 1, "title": 2}
    report = {"rows": len(rows), "edges": Counter(), "skipped_generic": Counter(), "same_store_dropped": Counter()}

    def link(rung: str, members: list[int]) -> None:
        if len(members) < 2:
            return
        head = members[0]
        for i in members[1:]:
            a, b = find(head), find(i)
            if a != b:
                parent[b] = a
        for i in members:
            if i not in tied or rank[rung] < rank[tied[i]]:
                tied[i] = rung
        report["edges"][rung] += len(members) - 1

    def process(rung: str, buckets: dict, price_check: bool) -> None:
        for key, bucket in buckets.items():
            if len({rows[i].store for i in bucket}) < 2:
                continue
            if len(bucket) > MAX_BUCKET:
                report["skipped_generic"][rung] += 1
                continue
            for cls in _classes(bucket, rows):
                before = len(cls)
                cls = _one_per_store(cls, rows)
                report["same_store_dropped"][rung] += before - len(cls)
                if price_check:
                    cls = _price_ok(cls, rows)
                if len({rows[i].store for i in cls}) >= 2:
                    link(rung, cls)

    barcode_buckets: dict[str, list[int]] = defaultdict(list)
    code_buckets: dict[str, list[int]] = defaultdict(list)
    title_buckets: dict[tuple, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if r.bc:
            barcode_buckets[r.bc].append(i)
        if r.set_no:
            code_buckets[r.set_no].append(i)
        if r.vertical in TITLE_VERTICALS and len(r.core) >= MIN_CORE_WORDS and any(not w.isdigit() for w in r.core):
            title_buckets[(r.core, r.size, r.conc, r.gender, r.pack)].append(i)
    process("barcode", barcode_buckets, False)
    process("code", code_buckets, True)
    process("title", title_buckets, True)

    groups: dict[int, list[int]] = defaultdict(list)
    for i in tied:
        groups[find(i)].append(i)
    identity, kept = {}, 0
    for members in groups.values():
        if len({rows[i].store for i in members}) < 2:
            continue
        # a group never holds two rows of one store: the chain of links reached the same store twice, so it is not trusted
        if len({rows[i].store for i in members}) != len(members):
            report["same_store_dropped"]["group"] += len(members)
            continue
        kept += 1
        first = min(rows[i].store + "|" + rows[i].sku for i in members)
        gid = int.from_bytes(hashlib.sha1(first.encode("utf-8")).digest()[:7], "big")
        for i in members:
            identity[(rows[i].store, rows[i].sku)] = (gid, tied[i])
    report.update(groups=kept, products=len(identity), seconds=round(time.time() - started, 1),
                  by_vertical=Counter(rows[i].vertical for i in tied if (rows[i].store, rows[i].sku) in identity),
                  by_rung=Counter(r for _, r in identity.values()))
    return identity, report


def write(identity: dict, out_path: str) -> None:
    import os
    tmp = out_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.execute("CREATE TABLE identity (store TEXT, sku TEXT, gid INTEGER, rung TEXT, PRIMARY KEY (store, sku)) WITHOUT ROWID")
    con.executemany("INSERT INTO identity VALUES (?, ?, ?, ?)", ((s, k, g, r) for (s, k), (g, r) in identity.items()))
    con.commit()
    con.close()
    os.replace(tmp, out_path)


def load(path: str) -> dict:
    """(store, sku) -> gid, for the engine. A missing or unreadable file is an empty answer, never an error."""
    try:
        con = sqlite3.connect(path)
        try:
            return {(s, k): g for s, k, g in con.execute("SELECT store, sku, gid FROM identity")}
        finally:
            con.close()
    except sqlite3.Error:
        return {}


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    path = argv[0]
    out = argv[1] if len(argv) > 1 else path.rsplit(".", 1)[0] + "-identity.db"
    identity, report = build(path)
    write(identity, out)
    print(f"identity: {report['groups']} items in {report['products']} products from {report['rows']} rows, "
          f"{report['seconds']} s -> {out}")
    print("by rung:", dict(report["by_rung"]), "| by vertical:", dict(report["by_vertical"]))
    print("links:", dict(report["edges"]), "| generic keys skipped:", dict(report["skipped_generic"]),
          "| same-store rows dropped:", dict(report["same_store_dropped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


def union_groups(group, gid_rows: dict) -> int:
    """Put every row of one item in one group, in place; returns how many group numbers were merged away.

    `group` is the engine's group number per row (list or array('i')); `gid_rows` maps a row number to its `gid`
    from `load()`, for the rows the engine added that appear in the sidecar (the builder fills it in `add()`).
    Only joins: two rows the engine already put together stay together, even when the sidecar does not know them.
    Call it after the engine's own grouping and before `identity_rules.apply` (the manual rules have the last word).
    """
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    first: dict[int, int] = {}
    merged = 0
    for row, gid in gid_rows.items():
        label = find(group[row])
        other = first.setdefault(gid, label)
        if other != label:
            parent[label] = other
            merged += 1
    if parent:
        for n, g in enumerate(group):
            if g in parent:
                group[n] = find(g)
    return merged
