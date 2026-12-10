# -*- coding: utf-8 -*-
"""Chain ordering sites on the click-eat system: menu pages carry their data as plain page variables.

Stored source: robots.txt is "Disallow:" (empty) and the site's terms hold no clause against copying or
automated reading (see README). Read at most daily.
"""
import json
import re

from .. import config, http
from ..dishes import canon_city

NAME = "clickeat"
SITES = {"אושי אושי": {"base": "https://delivery.oshioshi.co.il", "first_menu": "/he/front/menu/31",
                       "cuisines": ["אסייתי", "סושי"], "kosher": None}}


def page_var(page, name):
    m = re.search(r"(?:var|let|const)\s+%s\s*=\s*(?=[\[{])" % re.escape(name), page)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(page[m.end():])[0]
    except ValueError:
        return None


def strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def parse_menu_page(page):
    cats = dict((c["id"], c["name"]) for c in page_var(page, "categories") or [] if c.get("is_active", 1))
    products = [{"id": p["id"], "name": p["name"], "description": strip_tags(p.get("description")),
                 "price": p.get("price"), "category": cats.get(p.get("category_id"), ""),
                 "in_stock": bool(p.get("is_active", 1)), "image": p.get("image") or None}
                for p in page_var(page, "products") or [] if p.get("name") and not p.get("gift_card_amount")]
    cities = [{"city": canon_city(c["name"]), "fee": c.get("delivery_fee"), "min_order": c.get("min_order")}
              for c in page_var(page, "all_cities") or [] if c.get("is_active", 1) and c.get("name")]
    return {"categories": cats, "products": products, "cities": cities}


def fetch_chain(chain, max_categories=None, pause=None, fetch=None):
    import time
    fetch = fetch or http.fetch
    site = SITES[chain]
    first = parse_menu_page(fetch(site["base"] + site["first_menu"]))
    products = list(first["products"])
    for cid in [c for c in first["categories"] if not site["first_menu"].endswith("/%s" % c)][:max_categories]:
        time.sleep(config.INGEST_PAUSE if pause is None else pause)
        try:
            products.extend(parse_menu_page(fetch("%s/he/front/menu/%s" % (site["base"], cid)))["products"])
        except http.Refused:
            raise
        except Exception:
            continue
    seen, uniq = set(), []
    for p in products:
        if p["id"] not in seen:
            seen.add(p["id"])
            uniq.append(p)
    for p in uniq:                                   # relative upload path -> full URL
        if p.get("image") and not p["image"].startswith("http"):
            p["image"] = "%s/%s" % (site["base"], p["image"].lstrip("/"))
    rest = {"id": "clickeat:%s" % chain, "source": "clickeat", "name": chain, "chain": chain,
            "cuisines": site["cuisines"], "kosher": site["kosher"], "order_url": config.with_utm(site["base"] + "/")}
    return rest, first["cities"], uniq
