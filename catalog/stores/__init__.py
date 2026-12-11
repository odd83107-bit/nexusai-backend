"""Which stores are crawled, per vertical. A store is only ever searched for its own verticals.

Custom crawlers are listed by hand below. Stores on a known platform (WooCommerce Store API, Shopify UCP)
come from the `discovered*.json` files written by the discovery sessions; only keys listed in `enabled.txt`
are active, so the catalogue grows in steps the server's memory can take.
"""
from __future__ import annotations

import glob
import json
import os

from . import (ace, aldo, betili, bezeqstore, brimag, bug_full, camera, carolinalemke, carters, castro, citydeal,
               crazyline, delta, drgav, dynamica, electricshop, extras, eyalhashmal, fix, gali, golbary, golf, hye,
               intima, italsofa, ivory, keter, konimbo, lastprice, leecooper, lightingil, midea, minene, nautica,
               nespresso, newbalance, nike, ninewest, officedepot, onepc, p1000, partner, petcom, rikushet, sacara,
               samsung, shw, steimatzky, stepin, superpharm_care, time2buy, tzomet, ucp, vardinon, woocommerce,
               xiaomi_il)

_HERE = os.path.dirname(__file__)
# file name -> vertical of the stores listed in it (an entry may override with its own "vertical")
_FILE_VERTICAL = {"discovered.json": "electronics", "discovered-fashion.json": "fashion", "discovered-sports.json": "sports",
                  "discovered-pharma.json": "pharma", "discovered-games.json": "games", "discovered-furniture.json": "furniture",
                  "discovered-music.json": "music", "discovered-books.json": "books", "discovered-general.json": "general"}

STORES_BY_VERTICAL: dict[str, list] = {
    "electronics": [*woocommerce.STORES, *ucp.STORES, bug_full, lastprice, citydeal, brimag, dynamica, electricshop,
                    ivory, camera, officedepot, onepc, xiaomi_il, ace, hye, samsung, midea, partner, petcom, bezeqstore, nespresso, p1000, time2buy,
                    eyalhashmal],
    # petcom declares MARKER: the merge serves only rows its new crawler wrote (old VAT-free rows under the key are dropped).
    # Crawled and stored, closed to the public until server.LIVE_VERTICALS says so; attrs filled (checked 2026-12-10).
    "fashion": [castro, golf, aldo, carters, intima, gali, delta,
                nautica, carolinalemke, ninewest, leecooper, golbary, fix, crazyline, stepin],
    "sports": [nike, newbalance, rikushet],
    # Hand-written furniture chains: crawled, not public. Each states card payment on its site (checked 2026-12-10).
    "furniture": [betili, shw, drgav, lightingil, vardinon, keter, italsofa],
    "baby": [minene],
    # Book chains: crawled, not public. The regular site price is stored, never the club price.
    "books": [tzomet, steimatzky],
    # Pharmacy chains: crawled, not public. Shelf price is stored; a club price is only a note in specs.
    "pharma": [superpharm_care, sacara],
}


def _enabled() -> set[str]:
    """Keys listed in any `enabled*.txt` (one file per integrator, same format; a key may be in several)."""
    keys: set[str] = set()
    for path in sorted(glob.glob(os.path.join(_HERE, "enabled*.txt"))):
        try:
            with open(path, encoding="utf-8") as fh:
                keys.update(line.strip() for line in fh if line.strip() and not line.startswith("#"))
        except OSError:
            continue
    return keys


def _load_discovered() -> None:
    enabled = _enabled()
    taken = {s.KEY for stores in STORES_BY_VERTICAL.values() for s in stores}
    files = []
    for path in sorted(glob.glob(os.path.join(_HERE, "discovered*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                files.append((path, json.load(fh)))
        except (OSError, ValueError):
            continue
    seen: dict[str, int] = {}
    for _, entries in files:
        for key in {e.get("key") for e in entries}:
            seen[key] = seen.get(key, 0) + 1
    for path, entries in files:
        default_vertical = _FILE_VERTICAL.get(os.path.basename(path), "electronics")
        for e in entries:
            key = e.get("key")
            if not key or key not in enabled or key in taken:
                continue
            if seen.get(key, 0) > 1:        # listed in two files: which vertical it belongs to must be decided first
                print(f"[stores] {key}: in more than one discovered file, not loaded", flush=True)
                continue
            vertical = e.get("vertical") or default_vertical
            base = (e.get("base_url") or e.get("site") or "").rstrip("/")       # newer lists give only "site"
            if e.get("platform") == "woocommerce" and base:
                store = woocommerce.WooStore(key, e["name"], base, vertical, float(e.get("delay") or 0.3),
                                            "listing" if e.get("price_from_page") is True else str(e.get("price_from_page") or ""))
            elif e.get("platform") == "ucp" and e.get("endpoint"):
                store = ucp.UcpStore(key, e["name"], e["endpoint"], vertical)
            elif e.get("platform") == "konimbo" and base:
                store = konimbo.KonimboStore(key, e["name"], base, vertical)
            elif e.get("platform") == "cashcow" and base:
                from . import cashcow
                store = cashcow.CashcowStore(key, e["name"], base, vertical, float(e.get("delay") or 1.0))
            else:
                continue
            if vertical not in extras.CORE:      # barcode, "from" prices out; pharma: regulation class (the category map is applied at merge, for every store)
                store = extras.Extra(store)
            taken.add(key)
            STORES_BY_VERTICAL.setdefault(vertical, []).append(store)


_load_discovered()
