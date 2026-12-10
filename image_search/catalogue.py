"""What the catalogue file says about the products of each engine: the image to fingerprint, the kind (shoes,
clothing, a taxonomy type) and the style / model code that says two listings are the same item in two stores."""
from __future__ import annotations

import sqlite3
from typing import Dict, List, Optional

from .config import engine_of


class Item:
    __slots__ = ("store", "sku", "title", "image", "brand", "category", "vertical", "attrs", "store_name", "url", "price", "kind", "group")

    def __init__(self, row: tuple):
        (self.store, self.sku, self.title, self.image, self.brand, self.category, self.vertical, self.attrs,
         self.store_name, self.url, self.price) = row
        self.kind = ""
        self.group: Optional[str] = None


def read(db_path: str, engines: Optional[List[str]] = None) -> Dict[str, List[Item]]:
    con = sqlite3.connect(db_path)
    try:
        columns = {r[1] for r in con.execute("PRAGMA table_info(products)")}
        attrs = "attrs" if "attrs" in columns else "''"
        rows = con.execute(
            f"SELECT store, sku, title, image, brand, category, vertical, {attrs}, store_name, url, price FROM products "
            "WHERE image IS NOT NULL AND image != '' AND store IS NOT NULL AND sku IS NOT NULL ORDER BY store, sku").fetchall()
    finally:
        con.close()
    out: Dict[str, List[Item]] = {}
    for row in rows:
        row = tuple("" if v is None else v for v in row)
        engine = engine_of(str(row[6]) or "electronics")
        if not engine or (engines and engine not in engines) or "\x00" in str(row[1]):
            continue
        item = Item(row)
        item.store, item.sku = str(item.store), str(item.sku)
        out.setdefault(engine, []).append(item)
    return out


def describe(engine: str, items: List[Item]) -> None:
    """Fill `kind` and `group` of every item, with the catalogue's own readers."""
    if engine == "fashion":
        _describe_apparel(items)
    else:
        _describe_by_title(items)


def _describe_apparel(items: List[Item]) -> None:
    from catalog import apparel

    from .prepare import kind_of, pilot_identity
    store_brand: Dict[str, Optional[str]] = {}
    unbranded = []
    for it in items:
        if it.store not in store_brand:
            store_brand[it.store] = apparel.store_brand(it.store_name or "")
        f = apparel.describe(it.title or "", it.brand or "", it.category or "", it.attrs or "", store_brand[it.store])
        it.kind = kind_of(f.types)
        it.group = f.identity if f.rule in ("code", "sku") else None
        if not it.group and f.brand:
            it.group = pilot_identity(f.brand, it.attrs or "")
        if not f.identity and not f.brand:
            candidates = apparel.code_candidates(it.attrs or "")
            if candidates:
                unbranded.append((it, candidates))
    known = {it.group for it in items if it.group}
    for it, candidates in unbranded:                       # a store that names no brand adopts a code another store has
        hits = [c for c in candidates if c in known]
        if len(hits) == 1:
            it.group = hits[0]


def _describe_by_title(items: List[Item]) -> None:
    from catalog import index, taxo
    for it in items:
        try:
            it.kind = taxo.type_of(it.title or "") or ""
        except Exception:                                  # noqa: BLE001 — a title the taxonomy cannot read has no kind
            it.kind = ""
        code = index.model_key(it.title or "")
        it.group = f"m:{code}" if code else None
