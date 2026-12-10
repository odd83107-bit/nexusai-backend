"""Which stores are crawled, per vertical. A store is only ever searched for its own verticals.

Custom crawlers are listed by hand below. Stores on a known platform (WooCommerce Store API, Shopify UCP)
come from the `discovered*.json` files written by the discovery sessions; only keys listed in `enabled.txt`
are active, so the catalogue grows in steps the server's memory can take.
"""
from __future__ import annotations

import glob
import json
import os

from . import (ace, aldo, bezeqstore, brimag, bug_full, camera, carters, castro, citydeal, delta, dynamica, electricshop, extras, gali,
               golf, hye, intima, ivory, konimbo, lastprice, midea, nespresso, newbalance, nike, officedepot, onepc,
               p1000, partner, petcom, rikushet, samsung, ucp, woocommerce, xiaomi_il)

_HERE = os.path.dirname(__file__)
# file name -> vertical of the stores listed in it (an entry may override with its own "vertical")
_FILE_VERTICAL = {"discovered.json": "electronics", "discovered-fashion.json": "fashion", "discovered-sports.json": "sports",
                  "discovered-pharma.json": "pharma", "discovered-games.json": "games", "discovered-furniture.json": "furniture"}

STORES_BY_VERTICAL: dict[str, list] = {
    "electronics": [*woocommerce.STORES, *ucp.STORES, bug_full, lastprice, citydeal, brimag, dynamica, electricshop,
                    ivory, camera, officedepot, onepc, xiaomi_il, ace, hye, samsung, midea, partner, petcom, bezeqstore, nespresso, p1000],
    # petcom declares MARKER: the merge serves only rows its new crawler wrote (old VAT-free rows under the key are dropped).
    # Crawled and stored, closed to the public until server.LIVE_VERTICALS says so; attrs filled (checked 2026-12-10).
    "fashion": [castro, golf, aldo, carters, intima, gali, delta],
    "sports": [nike, newbalance, rikushet],
}


def _enabled() -> set[str]:
    try:
        with open(os.path.join(_HERE, "enabled.txt"), encoding="utf-8") as fh:
            return {line.strip() for line in fh if line.strip() and not line.startswith("#")}
    except OSError:
        return set()


def _load_discovered() -> None:
    enabled = _enabled()
    taken = {s.KEY for stores in STORES_BY_VERTICAL.values() for s in stores}
    for path in sorted(glob.glob(os.path.join(_HERE, "discovered*.json"))):
        default_vertical = _FILE_VERTICAL.get(os.path.basename(path), "electronics")
        try:
            with open(path, encoding="utf-8") as fh:
                entries = json.load(fh)
        except (OSError, ValueError):
            continue
        for e in entries:
            key = e.get("key")
            if not key or key not in enabled or key in taken:
                continue
            vertical = e.get("vertical") or default_vertical
            if e.get("platform") == "woocommerce" and e.get("base_url"):
                store = woocommerce.WooStore(key, e["name"], e["base_url"].rstrip("/"), vertical)
            elif e.get("platform") == "ucp" and e.get("endpoint"):
                store = ucp.UcpStore(key, e["name"], e["endpoint"], vertical)
            elif e.get("platform") == "konimbo" and e.get("base_url"):
                store = konimbo.KonimboStore(key, e["name"], e["base_url"].rstrip("/"), vertical)
            else:
                continue
            if vertical in extras.VERTICALS:         # barcode in attrs; pharma: regulation class, prescription items left out
                store = extras.Extra(store)
            taken.add(key)
            STORES_BY_VERTICAL.setdefault(vertical, []).append(store)


_load_discovered()
