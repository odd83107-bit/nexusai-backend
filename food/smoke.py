# -*- coding: utf-8 -*-
"""Manual smoke check against the real sources (about five slow requests). Not part of the tests.

  python -m food.smoke "פיצה משפחתית בפתח תקווה"
  python -m food.smoke "פיצה משפחתית בפתח תקווה" --record    # also saves the answer as tests/fixtures/smoke_search.json
"""
import io
import json
import os
import sys

from .search import search


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    text = args[0] if args else "פיצה משפחתית בפתח תקווה"
    out = search(text, limit=8)
    print("== %s  (live: %s, %d תוצאות)" % (text, out["live"], out["count"]))
    for r in out["results"]:
        print("  %s ₪ כולל | מנה %s + משלוח %s | מינ' %s | %s | %s | %s" % (
            r["total"], r["dish_price"], r["delivery_fee"], r["min_order"], r["restaurant"], r["dish"], r["order_url"][:70]))
    for n in out["notes"]:
        print("  *", n)
    if "--record" in sys.argv:
        path = os.path.join(os.path.dirname(__file__), "tests", "fixtures", "smoke_search.json")
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(out, ensure_ascii=False, indent=1))
        print("recorded:", path)


if __name__ == "__main__":
    main()
