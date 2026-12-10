"""Step 1: the fashion / sports rows of a catalogue file -> work/products.jsonl, with what the catalogue knows.

    python -m image_search.prepare <catalogue.db> <work dir> [--max-per-store N]

For every product with an image: brand, colour, gender, kind (shoes / clothing / other), the identity that
`catalog.apparel` gives it (manufacturer style code, cleaned per brand) and a "model" key (the same model in any
colour). A product of a store that names no brand (Foot Locker) adopts an identity exactly as the index does: only
when one of its SKU readings equals the identity of a branded product elsewhere.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys

from catalog import apparel

from .common import CLOTHING_TYPES, SHOE_TYPES, write_jsonl


def model_key(identity: str | None, brand: str | None, title: str) -> str | None:
    """Same model, any colour. Brands whose code is "<model>-<colour>" (Nike CW2288-111, Asics, Puma, ...): the
    part before the dash. Otherwise brand + the model name in Latin letters from the title (weaker: stores word
    titles differently)."""
    if identity:
        maker, code = identity.split(":", 1)
        if ":" not in code and "-" in code:
            return f"{maker}:{code.rsplit('-', 1)[0]}"
    if not brand:
        return None
    words = apparel.tokens(title)
    used = set()
    for _, _, a, b in apparel.tag(words, prefixes=False):
        used.update(range(a, b))
    name = [w for i, w in enumerate(words) if i not in used and w not in apparel._MODEL_NOISE and w not in apparel._BRAND_WORDS
            and ("a" <= w[0] <= "z" or w[0].isdigit())]
    letters = [w for w in name if "a" <= w[0] <= "z" and len(w) >= 3]
    if letters and (len(name) >= 2 or len(letters[0]) >= 6) and len(name) <= 6:
        return f"{apparel._MAKER.get(brand, brand)}~{' '.join(name)}"
    return None


# Readings `catalog.apparel` does not have yet, used by the pilot only to find more ground-truth pairs. Each is the
# brand's own style code written without the dash: Mega Sport "UA1390256001", Under Armour's shop "1361737001YXS".
_PILOT_RULES = {"under armour": (re.compile(r"^(?:UA)?(\d{7})(\d{3})(?![0-9])"), r"\1-\2")}


def pilot_identity(brand: str | None, attrs: str) -> str | None:
    rule = _PILOT_RULES.get(brand or "")
    if not rule:
        return None
    try:
        a = json.loads(attrs) if attrs else {}
    except ValueError:
        return None
    skus = [str(a["sku"])] if a.get("sku") else [str(x) for x in a.get("skus") or []]
    found = {m.expand(rule[1]) for m in (rule[0].match(s.upper()) for s in skus) if m}
    return f"{brand}:{found.pop()}" if len(found) == 1 else None


def kind_of(types: set[str]) -> str:
    if types & SHOE_TYPES:
        return "shoes"
    if types & CLOTHING_TYPES:
        return "clothing"
    return "other"


def other_vertical(db: str, work: str, cap: int, vertical: str) -> int:
    """A vertical without style codes (electronics): the identity is the manufacturer model code the catalogue reads
    from the title. A code whose prices differ by more than twice between listings is two products and is dropped,
    as the index does when it groups models."""
    from catalog import index
    con = sqlite3.connect(db)
    rows = con.execute("SELECT store, store_name, sku, title, price, url, image, brand FROM products WHERE vertical = ? "
                       "AND image IS NOT NULL AND image != '' AND price > 0 ORDER BY store, sku", (vertical,)).fetchall()
    con.close()
    products = []
    for store, store_name, sku, title, price, url, image, brand in rows:
        code = index.model_key(title or "")
        products.append({"i": len(products), "store": store, "store_name": store_name, "sku": sku, "title": title, "price": price,
                         "url": url, "image": image, "vertical": vertical, "brand": (brand or "").strip().lower() or None, "colours": [],
                         "gender": [], "types": [], "kind": "other", "identity": f"m:{code}" if code else None,
                         "rule": "code" if code else "", "name_identity": None, "model": None})
    prices: dict[str, list] = {}
    for p in products:
        if p["identity"]:
            prices.setdefault(p["identity"], []).append(p["price"])
    wide = {k for k, v in prices.items() if max(v) > 2 * min(v)}
    stores_of: dict[str, set] = {}
    for p in products:
        if p["identity"] in wide:
            p["identity"], p["rule"] = None, ""
        if p["identity"]:
            stores_of.setdefault(p["identity"], set()).add(p["store"])
    shared = {k for k, v in stores_of.items() if len(v) > 1}
    total = len(products)
    products.sort(key=lambda p: (p["store"], p["identity"] not in shared, p["i"]))
    per_store: dict[str, int] = {}
    kept = []
    for p in products:
        if per_store.get(p["store"], 0) < cap:
            per_store[p["store"]] = per_store.get(p["store"], 0) + 1
            kept.append(p)
    still: dict[str, set] = {}
    for p in kept:
        if p["identity"]:
            still.setdefault(p["identity"], set()).add(p["store"])
    for n, p in enumerate(kept):
        p["i"] = n
    write_jsonl(os.path.join(work, "products.jsonl"), kept)
    summary = {"vertical": vertical, "with_image": total, "with_image_used": len(kept), "stores": len(per_store),
               "with_identity": sum(1 for p in kept if p["identity"]), "codes_dropped_for_price_spread": len(wide),
               "identities_in_2plus_stores": sum(1 for v in still.values() if len(v) > 1),
               "products_in_shared_identities": sum(1 for p in kept if p["identity"] and len(still[p["identity"]]) > 1)}
    with open(os.path.join(work, "prepare.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str]) -> int:
    db, work = argv[0], argv[1]
    cap = int(argv[argv.index("--max-per-store") + 1]) if "--max-per-store" in argv else 10000
    vertical = argv[argv.index("--vertical") + 1] if "--vertical" in argv else ""
    if vertical and vertical not in ("fashion", "sports"):
        return other_vertical(db, work, cap, vertical)
    con = sqlite3.connect(db)
    columns = {r[1] for r in con.execute("PRAGMA table_info(products)")}
    attrs_col = "attrs" if "attrs" in columns else "''"
    rows = con.execute(
        f"SELECT store, store_name, sku, title, price, url, image, brand, category, vertical, {attrs_col} FROM products "
        "WHERE vertical IN ('fashion', 'sports') AND image IS NOT NULL AND image != '' ORDER BY store, sku").fetchall()
    total = con.execute("SELECT COUNT(*) FROM products WHERE vertical IN ('fashion', 'sports')").fetchone()[0]
    con.close()

    store_brand: dict[str, str | None] = {}
    per_store: dict[str, int] = {}
    products, unbranded = [], []
    for store, store_name, sku, title, price, url, image, brand, category, vertical, attrs in rows:
        if store not in store_brand:
            store_brand[store] = apparel.store_brand(store_name or "")
        f = apparel.describe(title or "", brand or "", category or "", attrs or "", store_brand[store])
        p = {"i": len(products), "store": store, "store_name": store_name, "sku": sku, "title": title, "price": price, "url": url,
             "image": image, "vertical": vertical, "brand": f.brand, "colours": f.main_colours or f.colours[:1],
             "gender": sorted(f.genders), "types": sorted(f.types), "kind": kind_of(f.types),
             "identity": f.identity if f.rule in ("code", "sku") else None, "rule": f.rule if f.rule in ("code", "sku") else "",
             "name_identity": f.identity if f.rule == "name" else None}
        if not p["identity"] and f.brand:
            extra = pilot_identity(f.brand, attrs or "")
            if extra:
                p["identity"], p["rule"] = extra, "pilot"
        if not f.identity and not f.brand:
            candidates = apparel.code_candidates(attrs or "")
            if candidates:
                unbranded.append((p, candidates))
        products.append(p)

    known: dict[str, dict] = {}
    for p in products:
        if p["identity"]:
            known.setdefault(p["identity"], p)
    adopted = 0
    for p, candidates in unbranded:
        hits = [c for c in candidates if c in known]
        if len(hits) == 1:
            partner = known[hits[0]]
            p["identity"], p["rule"], p["brand"] = hits[0], "adopted", partner["brand"]
            if not p["colours"]:
                p["colours"] = partner["colours"]
            adopted += 1
    stores_of: dict[str, set] = {}
    for p in products:
        if p["identity"]:
            stores_of.setdefault(p["identity"], set()).add(p["store"])
    shared = {k for k, v in stores_of.items() if len(v) > 1}
    # the cap per store keeps the ground-truth products first, then the rest in SKU order
    in_catalogue = len(products)
    products.sort(key=lambda p: (p["store"], p["identity"] not in shared, p["i"]))
    kept = []
    for p in products:
        if per_store.get(p["store"], 0) < cap:
            per_store[p["store"]] = per_store.get(p["store"], 0) + 1
            kept.append(p)
    products = kept
    for n, p in enumerate(products):
        p["i"] = n
        p["model"] = model_key(p["identity"], p["brand"], p["title"] or "")
    write_jsonl(os.path.join(work, "products.jsonl"), products)
    summary = {
        "rows_fashion_sports": total, "with_image": in_catalogue, "with_image_used": len(products), "per_store": per_store,
        "with_identity": sum(1 for p in products if p["identity"]), "adopted": adopted, "by_rule": {r: sum(1 for p in products if p["rule"] == r) for r in ("code", "sku", "adopted", "pilot")},
        "identities_in_2plus_stores": len(shared),
        "products_in_shared_identities": sum(1 for p in products if p["identity"] in shared),
        "by_kind": {k: sum(1 for p in products if p["kind"] == k) for k in ("shoes", "clothing", "other")},
    }
    with open(os.path.join(work, "prepare.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
