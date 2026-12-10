# -*- coding: utf-8 -*-
"""Daily refresh of the STORED catalogue only (sources in db.STORED_SOURCES). Mishloha is never ingested.

  python -m food.ingest            # all stored chains, a pause between pages
"""
import sys

from . import config, db, http
from .sources import clickeat


def run(con, max_categories=None, pause=None, fetch=None):
    stats = {"chains": 0, "changed": 0, "dishes": 0, "refused": 0}
    if not config.source_on("clickeat", "INGEST"):
        return stats
    for chain in clickeat.SITES:
        try:
            rest, zones, dishes = clickeat.fetch_chain(chain, max_categories, pause, fetch)
        except http.Refused:
            stats["refused"] += 1          # left alone; the stored copy ages and its date shows it
            continue
        except Exception as e:
            print("failed:", chain, e, flush=True)
            continue
        if not dishes:
            continue
        stats["chains"] += 1
        stats["dishes"] += len(dishes)
        stats["changed"] += int(db.save_catalogue(con, rest, zones, dishes))
        con.commit()
    return stats


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    con = db.connect()
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    print(run(con, limit), flush=True)
