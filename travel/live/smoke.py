# -*- coding: utf-8 -*-
"""Manual smoke: ONE real query per source through the real code path. NOT part of the test suite.

    C:\\Users\\User\\AppData\\Local\\Python\\bin\\python.exe -m travel.live.smoke            (all three)
    C:\\Users\\User\\AppData\\Local\\Python\\bin\\python.exe -m travel.live.smoke israir     (one source)

Dates are about six weeks ahead. Respects the off switches (a source that is switched off is not called).
"""
from __future__ import annotations

import datetime as dt
import sys

from .base import FareQuery, StayQuery
from .elal import ElAlAdapter
from .fattal import FattalAdapter
from .israir import IsrairAdapter
from .service import LiveService


def main(argv):
    want = set(argv) or {"israir", "elal", "fattal"}
    if "travelpayouts" in want:                       # needs TRAVELPAYOUTS_TOKEN in the environment (never printed)
        return _travelpayouts()
    from ..hebcal import israel_today
    d = israel_today() + dt.timedelta(days=42)
    plan = [("israir", IsrairAdapter(), FareQuery("TLV", "ETM", d, d + dt.timedelta(days=3))),
            ("elal", ElAlAdapter(), FareQuery("TLV", "ATH", d, d + dt.timedelta(days=4))),
            ("fattal", FattalAdapter(), StayQuery("Eilat", d, d + dt.timedelta(days=2)))]
    for name, adapter, q in plan:
        if name not in want:
            continue
        if not adapter.enabled():
            print(name, ": switched off, not called")
            continue
        stay = isinstance(q, StayQuery)
        svc = LiveService(adapters=[] if stay else [adapter], stay_adapters=[adapter] if stay else [])
        rows = svc.search_stays(q) if stay else svc.search(q)
        print("== %s  %s  -> %d results  %s" % (name, q, len(rows), svc.stats()["stay_sources" if stay else "sources"][name]))
        for r in rows[:5]:
            if stay:
                print("  ", r["name"], "|", r["price_label"], "|", r["board_he"], "| ביטול חינם עד", r["free_cancel_until"],
                      "| חדרים:", r["rooms_left"], "|", r["checked_label"], "|", r["booking_url"])
            else:
                ib = r["inbound"]
                print("  ", r["outbound"]["flight_numbers"], r["outbound"]["dep"], "->", r["outbound"]["arr"],
                      "| חזור:", (ib["flight_numbers"], ib["dep"]) if ib else None, "| ישיר:", r["direct"], "|",
                      r["price"], r["currency"], "| מזוודה:", r["baggage_included"], "| מלא:", r["is_full"],
                      "| מושבים:", r["seats_left"], "|", r["checked_label"], "|", r["booking_url"])
    return 0


def _travelpayouts():
    from .travelpayouts import TravelpayoutsAdapter
    a = TravelpayoutsAdapter()
    if not a.enabled():
        print("travelpayouts: no TRAVELPAYOUTS_TOKEN in the environment, not called")
        return 0
    routes = [("ATH", "2027-01-05", "2027-01-10"), ("NYC", "2027-02-03", "2027-02-14"),
              ("LON", "2027-01-15", "2027-01-22"), ("FCO", "2027-02-10", "2027-02-15"), ("BER", "2027-01-20", None)]
    svc = LiveService(adapters=[a], stay_adapters=[], overall_timeout_sec=30)
    for dest, d1, d2 in routes:
        q = FareQuery("TLV", dest, dt.date.fromisoformat(d1), dt.date.fromisoformat(d2) if d2 else None)
        rows = svc.search(q)
        print("== TLV-%s %s %s -> %d fares; %s" % (dest, d1, d2, len(rows), svc.stats()["sources"]["travelpayouts"]))
        for r in rows[:5]:
            print("  ", r["airline"], r["outbound"]["dep"], r["inbound"] and r["inbound"]["dep"], r["price"], r["currency"],
                  "| per adult | near:", r["near_dates"], "|", r["dates_label"], "|", r["checked_label"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
