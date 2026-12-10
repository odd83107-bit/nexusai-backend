# -*- coding: utf-8 -*-
"""Daily refresh of the stored catalogue (sources in db.stored_sources()).

  python -m food.ingest --chains
  python -m food.ingest --mishloha "פתח תקווה,תל אביב" --max-menus 100
"""
import sys

from . import config, db, http
from .search import read_restaurant
from .sources import clickeat, mishloha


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


def run_mishloha(con, cities, categories, max_menus=100, pause=None, fetch=None, menu_loader=None):
    """Gentle refresh of Mishloha menus: city pages, then only menus older than a day, at most max_menus a run."""
    import time
    pause = config.INGEST_PAUSE if pause is None else pause
    fetch = fetch or http.fetch
    menu_loader = menu_loader or mishloha.fetch_menu
    stats = {"city_pages": 0, "menus_read": 0, "changed": 0, "fresh": 0, "refused": 0}
    if "mishloha" not in db.stored_sources() or not config.source_on("mishloha", "INGEST"):
        return stats
    for city in cities:
        for cat in categories:
            try:
                cards = mishloha.parse_city_page(fetch(mishloha.city_url(cat, city)))
            except http.Refused:
                stats["refused"] += 1
                return stats                       # a refusal ends the run
            except Exception as e:
                print("failed:", city, cat, e, flush=True)
                continue
            stats["city_pages"] += 1
            db.index_restaurants(con, "mishloha", city, cat, cards, lambda c: mishloha.order_url(c["source_id"], c["slug"]))
            time.sleep(pause)
            for c in cards:
                rid = "mishloha:%s" % c["source_id"]
                zone = [{"city": city, "fee": c["fee"], "min_order": c["min_order"]}]
                if db.stored_menu(con, rid, db.MENU_TTL_HOURS):
                    con.executemany("INSERT OR REPLACE INTO zones VALUES (?,?,?,?)", [(rid, city, c["fee"], c["min_order"])])
                    stats["fresh"] += 1
                    continue
                if stats["menus_read"] >= max_menus:
                    continue
                try:
                    got = read_restaurant(c["source_id"], fetch, menu_loader)
                except http.Refused:
                    stats["refused"] += 1
                    con.commit()
                    return stats
                except Exception:
                    time.sleep(pause)
                    continue
                stats["menus_read"] += 1
                if got and got["dishes"]:
                    stats["changed"] += int(db.save_catalogue(con, {
                        "id": rid, "source": "mishloha", "name": c["name"], "cuisines": [cat], "kosher": c["kosher"],
                        "kosher_label": c["kosher_label"], "order_url": mishloha.order_url(c["source_id"], c["slug"]),
                        "image": c.get("image"), "terms": got["terms"]},
                        zone, got["dishes"], replace_zones=False))
                con.commit()
                time.sleep(pause)
            con.commit()
    return stats


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    con = db.connect()
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", action="store_true", help="refresh the chains' own sites")
    ap.add_argument("--mishloha", default="", help='cities, comma separated: "פתח תקווה,תל אביב"')
    ap.add_argument("--categories", default="פיצה,המבורגר,סושי,בשרים,שווארמה,פלאפל,סלטים,פסטה,אסייתי")
    ap.add_argument("--max-menus", type=int, default=100)
    a = ap.parse_args()
    if a.chains:
        print("chains:", run(con), flush=True)
    if a.mishloha:
        print("mishloha:", run_mishloha(con, [c.strip() for c in a.mishloha.split(",") if c.strip()],
                                        [c.strip() for c in a.categories.split(",") if c.strip()], a.max_menus), flush=True)
    print("totals:", dict((t, con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0])
                          for t in ("restaurants", "dishes", "zones", "directory")), flush=True)
