# -*- coding: utf-8 -*-
"""food.db — two different things, kept apart on purpose:

1. catalogue (restaurants / zones / dishes): only sources whose terms do not forbid collection.
2. directory: an index of restaurants of live-only sources (name, city served, cuisine, kashrut, link).
   No dishes, no prices, no fees. Filled from pages already read for shoppers' searches.
"""
import hashlib
import json
import sqlite3
import time

from . import config

import os

MENU_TTL_HOURS = float(os.environ.get("FOOD_MENU_TTL_HOURS", "24"))


def stored_sources():
    """Sources allowed into restaurants / zones / dishes. Mishloha by the owner's decision of 2026-12-10
    (see README); FOOD_STORE_MISHLOHA=0 takes it back to index + live only."""
    out = ["clickeat"]
    if os.environ.get("FOOD_STORE_MISHLOHA", "1") not in ("0", "false", "off", ""):
        out.append("mishloha")
    return tuple(out)
SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants (
  id TEXT PRIMARY KEY, source TEXT NOT NULL, name TEXT NOT NULL, chain TEXT, city TEXT,
  cuisines TEXT DEFAULT '[]', kosher INTEGER, kosher_label TEXT, order_url TEXT,
  menu_hash TEXT, updated_at REAL
);
CREATE TABLE IF NOT EXISTS zones (
  restaurant_id TEXT NOT NULL, city TEXT NOT NULL, fee REAL, min_order REAL,
  PRIMARY KEY (restaurant_id, city)
);
CREATE TABLE IF NOT EXISTS dishes (
  restaurant_id TEXT NOT NULL, name TEXT NOT NULL, description TEXT, price REAL NOT NULL,
  category TEXT, in_stock INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS dishes_rest ON dishes(restaurant_id);
CREATE TABLE IF NOT EXISTS directory (
  source TEXT NOT NULL, source_id TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
  name TEXT NOT NULL, kosher INTEGER, kosher_label TEXT, link TEXT, seen_at REAL,
  PRIMARY KEY (source, source_id, city, cuisine)
);
"""


def connect(path=None):
    con = sqlite3.connect(path or config.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    for table, col in (("restaurants", "image"), ("dishes", "image"), ("restaurants", "terms"), ("zones", "time_text")):
        # image: the URL only, the file is never copied. terms: json of the restaurant page's own
        # delivery terms (fee_low, fee_high, free, min_order, time_text, city, address, hours)
        if col not in [r[1] for r in con.execute("PRAGMA table_info(%s)" % table)]:
            con.execute("ALTER TABLE %s ADD COLUMN %s TEXT" % (table, col))
    return con


def _put_zones(con, rid, zones):
    con.executemany("INSERT OR REPLACE INTO zones (restaurant_id, city, fee, min_order, time_text) VALUES (?,?,?,?,?)",
                    [(rid, z["city"], z.get("fee"), z.get("min_order"), z.get("time_text")) for z in zones])


def save_catalogue(con, rest, zones, dishes, replace_zones=True):
    """Store one restaurant of a stored source. Rewrites dishes only when the menu changed. -> changed?"""
    if rest["source"] not in stored_sources():
        raise ValueError("source %s may not be stored" % rest["source"])
    key = sorted((d["name"], d["price"], d.get("category") or "", bool(d.get("in_stock", True)), d.get("image") or "")
                 for d in dishes)
    h = hashlib.sha1(json.dumps([key, sorted((z["city"], z.get("fee"), z.get("min_order")) for z in zones)],
                                ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
    if not replace_zones:                # zones arrive one city at a time: keep the others, hash the menu alone
        h = hashlib.sha1(json.dumps(key, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
        _put_zones(con, rest["id"], zones)
    row = con.execute("SELECT menu_hash FROM restaurants WHERE id=?", (rest["id"],)).fetchone()
    now = time.time()
    terms = json.dumps(rest["terms"], ensure_ascii=False) if rest.get("terms") else None
    if row and row["menu_hash"] == h:
        con.execute("UPDATE restaurants SET updated_at=?, terms=COALESCE(?, terms) WHERE id=?", (now, terms, rest["id"]))
        return False
    con.execute("INSERT OR REPLACE INTO restaurants (id, source, name, chain, city, cuisines, kosher, kosher_label, "
                "order_url, menu_hash, updated_at, image, terms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (rest["id"], rest["source"], rest["name"], rest.get("chain"), rest.get("city"),
                 json.dumps(rest.get("cuisines") or [], ensure_ascii=False), rest.get("kosher"),
                 rest.get("kosher_label"), rest.get("order_url"), h, now, rest.get("image"), terms))
    if replace_zones:
        con.execute("DELETE FROM zones WHERE restaurant_id=?", (rest["id"],))
    con.execute("DELETE FROM dishes WHERE restaurant_id=?", (rest["id"],))
    _put_zones(con, rest["id"], zones)
    con.executemany("INSERT INTO dishes (restaurant_id, name, description, price, category, in_stock, image) VALUES (?,?,?,?,?,?,?)",
                    [(rest["id"], d["name"].strip(), (d.get("description") or "")[:400], float(d["price"]),
                      d.get("category") or "", 1 if d.get("in_stock", True) else 0, d.get("image"))
                     for d in dishes if d.get("price") is not None])
    return True


def stored_menu(con, restaurant_id, max_age_hours=None):
    """-> (updated_at, [dish dicts], terms dict) when a stored menu exists and is young enough, else None."""
    row = con.execute("SELECT updated_at, terms FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
    if not row or not row["updated_at"]:
        return None
    if max_age_hours is not None and time.time() - row["updated_at"] > max_age_hours * 3600:
        return None
    return (row["updated_at"], [dict(x) for x in con.execute("SELECT * FROM dishes WHERE restaurant_id=?", (restaurant_id,))],
            json.loads(row["terms"]) if row["terms"] else {})


def catalogue_for_city(con, city):
    """-> [(restaurant row, zone row or None, [dish dicts])] of stored restaurants that deliver to / sit in the city."""
    out = []
    for r in con.execute("SELECT r.*, z.fee, z.min_order, z.time_text AS zone_time, z.city AS zone_city FROM restaurants r "
                         "LEFT JOIN zones z ON z.restaurant_id=r.id AND z.city=? WHERE z.city IS NOT NULL OR r.city=?",
                         (city, city)).fetchall():
        dishes = [dict(d) for d in con.execute("SELECT * FROM dishes WHERE restaurant_id=?", (r["id"],))]
        out.append((r, dishes))
    return out


def index_restaurants(con, source, city, cuisine, cards, link_of):
    """Directory entries only: name, city served, cuisine, kashrut, link."""
    now = time.time()
    con.executemany("INSERT OR REPLACE INTO directory VALUES (?,?,?,?,?,?,?,?,?)",
                    [(source, c["source_id"], city, cuisine, c["name"], c.get("kosher"), c.get("kosher_label"),
                      link_of(c), now) for c in cards if c.get("name")])
    con.commit()


def directory_for(con, source, city, cuisine):
    return [dict(r) for r in con.execute(
        "SELECT * FROM directory WHERE source=? AND city=? AND cuisine=? ORDER BY name", (source, city, cuisine))]
