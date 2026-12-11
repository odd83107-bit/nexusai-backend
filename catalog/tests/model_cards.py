"""One model number, one card: python -m catalog.tests.model_cards <catalog.db> [codes …]

The owner's rule (2026-12-11): electrical goods are compared by the maker's model number. A store may add words to the
title, but the same number is the same product: one card, "the cheapest of N stores". For each model number (browser
tester 1, round 36, by default) the number itself is searched as the site asks (limit 12, electronics, grouped):
  * the first card must carry that model (the number, with a region prefix or a market suffix of its own allowed);
  * every card of the answer that carries it must be one card — two cards of one model fail.
Exit code 0 when every model passes.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

CODES = ["UE55U8000F", "65U8000F", "UE65U8000F", "GR-B445XE", "55Q70D", "SMV2ITX16E", "MS23K3513AK", "SJ-S430", "RT43CG6424B1",
         "QE55S85F", "OLED65A36LA", "RF60C701", "65DME30004", "75NU830B6", "GE210LG", "HBA534EB3", "K55S35B", "RT31K5014S9",
         "SMS4ECI28E", "WW80CGC045AE", "WW80TA046AE", "WW8ST4020EE",
         # browser testers 2 and 3, 2026-12-11: duplicates, a wrong first card, not found
         "RT48CB6626BK", "NV7B6675CCK", "NV7B5755SAK", "K15ORA", "WQP8W7634C", "RB53DG703CB1", "CMA585GS1", "27US500W", "55Q8F",
         "SUMO-INV-12X-EU", "EL4310N", "15IAN8", "WW90T554DAE", "EL2006W", "EL5006W", "WT6700E", "55QN85F",
         "TLMR6500V", "PSG606620", "L75MCSME", "EW6T4723AM", "43S5K", "QE65S90F",
         # browser tester 1, round 40: kitchen models (not found / another model shown)
         "KVC3170S", "HR3745", "EP2220/10", "EP3246", "HD9280", "MAF02", "HD9650", "XC7043", "HD9270",
         "ECAM290.81", "ECAM250", "ENV135", "EY401"]


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if not argv:
        print(__doc__)
        return 2
    os.environ["CATALOG_DB"] = os.path.abspath(argv[0])
    sys.path.insert(0, ROOT)
    from catalog import index
    index.load()
    codes = argv[1:] or CODES

    def same(code: str, title: str) -> bool:
        want = (index._codes(code) or [code.replace("-", "").upper()])[0]
        return want in index._codes(title) or any(want in c or c in want for c in index._codes(title) if len(c) >= 6)
    bad = []
    for code in codes:
        cards = index.search(code, 12, vertical="electronics", group_models=True)
        mine = [c for c in cards if same(code, c["title"])]
        why = []
        if not cards:
            why.append("no answer")
        elif not same(code, cards[0]["title"]):
            why.append("first card is another product: %s" % cards[0]["title"][:50])
        if len(mine) > 1:
            why.append("%d cards: %s" % (len(mine), " | ".join("%s ₪%.0f/%d" % (c["store"], c["price"], c.get("stores_count") or 1) for c in mine[:4])))
        stores = max((c.get("stores_count") or 1 for c in mine), default=0)
        if why:
            bad.append((code, why))
        print("%-14s %s  (%d card(s), up to %d stores)" % (code, "ok" if not why else "FAIL " + "; ".join(why), len(mine), stores))
    print("model numbers in one card: %d of %d" % (len(codes) - len(bad), len(codes)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
