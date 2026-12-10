# -*- coding: utf-8 -*-
"""Live search: the same dish type across restaurants, cheapest total (dish + delivery) first.

Stored sources come from food.db; live sources are asked now (short cache in live.py). Same row shape.
"""
import time

from . import config, db, http, live
from .dishes import dish_type, norm, size_of
from .query import parse
from .sources import clickeat, mishloha, whitelabel

CATEGORY_OF_TYPE = {"סלט": "סלטים", "נודלס": "אסייתי", "סטייק": "בשרים", "קבב": "בשרים", "שניצל": "בשרים"}
WORST = {"live": 0, "cached": 0, "skipped": 0, "limited": 1, "error": 2, "refused": 3, "off": 4}


def _fetch(url):
    return http.fetch(url, timeout=config.LIVE_TIMEOUT)


def _best_dish(dishes, q):
    """Cheapest in-stock dish of the asked type (and size, when one fits). -> (dish, size_fits)"""
    fit = []
    for d in dishes:
        if not d.get("in_stock", True) or not d.get("price") or d["price"] <= 0:
            continue
        if q["dish_type"] and dish_type(d["name"], d.get("category") or "") != q["dish_type"]:
            continue
        text = norm(d["name"] + " " + (d.get("description") or ""))
        if any(w not in text for w in q["words"]):
            continue
        fit.append(d)
    if not fit:
        return None, True
    sized = [d for d in fit if size_of(d["name"]) == q["size"]] if q["size"] else fit
    return min(sized or fit, key=lambda d: d["price"]), bool(sized)


def _row(rest, dish, fee, mn, q, source, checked_at, now, stored=False, **extra):
    if q["mode"] == "pickup":
        fee = 0.0
    price = dish["price"] if dish else None
    row = {"restaurant": rest.get("name"), "chain": rest.get("chain"), "address": rest.get("address"),
           "dish": dish["name"] if dish else None, "description": (dish.get("description") or "")[:200] if dish else None,
           "category": dish.get("category") if dish else None,
           "dish_price": price, "delivery_fee": fee,
           "total": price + fee if price is not None and fee is not None else None,
           "min_order": mn, "below_minimum": bool(mn and price is not None and price < mn),
           "time": rest.get("time_text"), "status_now": rest.get("status"),
           "kosher": rest.get("kosher"), "kosher_label": rest.get("kosher_label"), "hours": rest.get("hours"),
           "source": source, "source_label": "משלוחה" if source == "mishloha" else "אתר הרשת",
           "order_url": rest.get("order_url"),
           "checked_minutes_ago": None, "updated_on": None, "freshness": None}
    if stored:
        row["updated_on"] = time.strftime("%d.%m.%Y", time.localtime(checked_at)) if checked_at else None
        row["freshness"] = "עודכן ב-%s" % row["updated_on"] if checked_at else None
    elif checked_at:
        row["checked_minutes_ago"] = int((now - checked_at) // 60)
        row["freshness"] = "נבדק עכשיו" if row["checked_minutes_ago"] < 1 else "נבדק לפני %d דקות" % row["checked_minutes_ago"]
    row.update(extra)
    return row


def _stored_rows(q, now, con, skip_source=None):
    """Dishes of the stored catalogue for this city, in the same row shape as the live ones."""
    rows = []
    for r, dishes in db.catalogue_for_city(con, q["city"]):
        if r["source"] == skip_source:
            continue
        if q["kosher"] and (r["kosher"] or 0) < q["kosher"]:
            continue
        if q["chain"] and q["chain"] != r["chain"]:
            continue
        dish, fits = _best_dish(dishes, q)
        if not dish:
            continue
        rest = {"name": r["name"], "chain": r["chain"], "kosher": r["kosher"], "kosher_label": r["kosher_label"],
                "order_url": r["order_url"]}
        rows.append(_row(rest, dish, r["fee"], r["min_order"], q, r["source"], r["updated_at"], now, stored=True, size_fits=fits))
    return rows


def _open_db():
    try:
        return db.connect()
    except Exception:
        return None


def _chain_search(q, chain, now, fetch):
    notes, status = [], "off"
    if not config.source_on("whitelabel"):
        return [], notes, status
    c = whitelabel.CHAINS[chain]
    branches, status, _ = live.ask(("wl-branches", chain), lambda: whitelabel.parse_branches(fetch(c["branches"])), now)
    if not branches:
        return [], notes, status
    b = whitelabel.pick_branch(branches, q["city"], q["mode"] == "pickup")
    if not b:
        notes.append("לא נמצא סניף של %s ב%s באתר ההזמנות של הרשת." % (chain, q["city"]))
        return [], notes, status
    url = "%s/wl/%s" % (c["base"], b["id"])

    def load():
        page = fetch(url)
        rest, dishes = whitelabel.parse_branch(page, url)
        return rest, dishes, whitelabel.parse_fees(page)
    got, st, at = live.ask(("wl-branch", url), load, now)
    status = st if WORST[st] > WORST[status] else status
    if not got or not got[0]:
        return [], notes, status
    rest, dishes, (fee, mn) = got
    if q["kosher"] and (rest.get("kosher") or 0) < q["kosher"]:
        notes.append("הסניף %s לא מסומן בכשרות שביקשתם." % rest["name"])
        return [], notes, status
    rows, seen = [], set()
    pool = list(dishes)
    for _ in range(5):                       # up to five fitting dishes of the branch, cheapest first
        d, _fits = _best_dish(pool, q)
        if not d or d["name"] in seen:
            break
        seen.add(d["name"])
        pool = [x for x in pool if x["name"] != d["name"]]
        rows.append(_row(rest, d, fee, mn, q, "whitelabel", at, now))
    return rows, notes, status


def search(text, limit=20, now=None, fetch=None, menu_loader=None, con=None):
    """One catalogue to the shopper: stored sources from food.db, live sources asked now, merged and sorted.

    fetch(url), menu_loader(rest_id) and con are injectable for tests."""
    now = time.time() if now is None else now
    fetch = fetch or _fetch
    menu_loader = menu_loader or (lambda rid: mishloha.fetch_menu(rid, config.LIVE_TIMEOUT))
    chain, alias = whitelabel.find_chain(text)
    if not chain:
        chain = alias = next((name for name in clickeat.SITES if name in text), None)
    q = parse(text.replace(alias, " ") if alias else text)
    q["chain"] = chain
    q["raw"] = text
    out = {"query": q, "count": 0, "results": [], "notes": [], "live": "skipped"}
    notes = out["notes"]

    if not q["city"]:
        notes.append("כתבו גם עיר (למשל \"פיצה משפחתית בפתח תקווה\") — דמי המשלוח והמסעדות תלויים בעיר.")
        return out
    if not (q["dish_type"] or q["cuisine"] or chain):
        notes.append("כתבו סוג מנה או מטבח (פיצה, המבורגר, סושי, שווארמה…).")
        return out

    own = con is None
    con = con or _open_db()
    rows, status = [], "skipped"
    covered = None                                       # set to "mishloha" once its city page answered
    if chain and chain not in whitelabel.CHAINS:
        pass                                             # a stored chain: answered from the catalogue alone
    elif chain:
        rows, more, status = _chain_search(q, chain, now, fetch)
        notes.extend(more)
    elif not config.source_on("mishloha"):
        status = "off"
    else:
        category = CATEGORY_OF_TYPE.get(q["dish_type"], q["dish_type"]) or q["cuisine"]
        cards, status, at = live.ask(("city", category, q["city"]),
                                     lambda: mishloha.parse_city_page(fetch(mishloha.city_url(category, q["city"]))), now)
        if cards and status == "live" and con is not None:
            try:                                         # the index: name, city, cuisine, kashrut, link. No prices.
                db.index_restaurants(con, "mishloha", q["city"], category, cards,
                                     lambda c: mishloha.order_url(c["source_id"], c["slug"]))
            except Exception:
                pass
        if cards is None and con is not None:            # provider not reachable now: the index still names who to try
            known = db.directory_for(con, "mishloha", q["city"], category)
            if known:
                notes.append("לא ניתן לבדוק מחירים במשלוחה כרגע — מוצגות מסעדות מוכרות עם קישור בלבד.")
            for k in known:
                if not q["kosher"] or (k["kosher"] or 0) >= q["kosher"]:
                    rows.append(_row({"name": k["name"], "kosher": k["kosher"], "kosher_label": k["kosher_label"],
                                      "order_url": k["link"]}, None, None, None, q, "mishloha", None, now))
        if cards is not None:
            covered = "mishloha"                         # these restaurants come from the cards, not twice
        store = con is not None and "mishloha" in db.stored_sources()
        cards = [c for c in cards or [] if not q["kosher"] or (c["kosher"] or 0) >= q["kosher"]]
        # read menus where the fee is known and lowest first; the rest are listed without a dish price
        cards.sort(key=lambda c: (c["fee"] is None, c["fee"] or 0))
        unread = reads = 0
        for c in cards:
            rest = dict(c, order_url=mishloha.order_url(c["source_id"], c["slug"]))
            rid = "mishloha:%s" % c["source_id"]
            dish, fits, m_at, from_store = None, True, at, False
            kept = db.stored_menu(con, rid, db.MENU_TTL_HOURS) if store else None
            if q["dish_type"] and kept:                  # stored today: no request at all
                m_at, from_store = kept[0], True
                dish, fits = _best_dish(kept[1], q)
                if not dish:
                    continue
            elif q["dish_type"] and reads < config.MENUS_PER_SEARCH:
                reads += 1
                got, st, m_at = live.ask(("menu", c["source_id"]), lambda sid=c["source_id"]: menu_loader(sid), now)
                if got:
                    rest["address"] = got[0].get("address")
                    if store and st == "live" and got[1]:
                        try:
                            db.save_catalogue(con, {"id": rid, "source": "mishloha", "name": c["name"], "cuisines": [category],
                                                    "kosher": c["kosher"], "kosher_label": c["kosher_label"],
                                                    "order_url": rest["order_url"]},
                                              [{"city": q["city"], "fee": c["fee"], "min_order": c["min_order"]}],
                                              got[1], replace_zones=False)
                            con.commit()
                        except Exception:
                            pass
                    dish, fits = _best_dish(got[1], q)
                    if not dish:
                        continue                         # menu read, no such dish: not a result
                else:
                    status = st if WORST[st] > WORST[status] else status
                    old = db.stored_menu(con, rid) if store else None      # an older stored menu beats no price
                    if old:
                        m_at, from_store = old[0], True
                        dish, fits = _best_dish(old[1], q)
                        if not dish:
                            continue
                    else:
                        unread += 1
            elif q["dish_type"]:
                unread += 1
            rows.append(_row(rest, dish, c["fee"], c["min_order"], q, "mishloha", m_at or at, now,
                             stored=from_store, size_fits=fits))
        if unread:
            notes.append("ב-%d מסעדות מחיר המנה לא נבדק כרגע (בדיקה הדרגתית מול משלוחה) — הן מופיעות בסוף עם דמי המשלוח בלבד." % unread)
        if q["size"] and any(r.get("size_fits") is False for r in rows):
            notes.append("בחלק מהמסעדות לא נמצאה מנה שכתוב בה \"%s\" — מוצגת המנה הזולה מאותו סוג; בדקו את הגודל באתר." % q["size"])

    if con is not None and q["dish_type"]:
        rows.extend(_stored_rows(q, now, con, skip_source=covered))
    if own and con is not None:
        con.close()
    if q["budget"] is not None:
        rows = [r for r in rows if r["dish_price"] is None or (r["total"] if r["total"] is not None else r["dish_price"]) <= q["budget"]]
        rows = [r for r in rows if r["dish_price"] is not None] or rows
    # priced totals first, then a price without a known fee, then restaurants whose menu was not read
    rows.sort(key=lambda r: (0, r["total"]) if r["total"] is not None else
              ((1, r["dish_price"]) if r["dish_price"] is not None else (2, r["delivery_fee"] if r["delivery_fee"] is not None else 999)))

    if status == "off":
        notes.append("המקור כבוי כרגע.")
    elif status in ("limited", "error", "refused") and not rows:
        notes.append("לא ניתן לבדוק כרגע מול הספק — נסו שוב בעוד דקה.")
    elif not rows:
        notes.append("לא נמצאו תוצאות לחיפוש הזה.")
    if rows and q["mode"] == "delivery":
        notes.append("דמי המשלוח והמינימום הם לפי העיר (%s). המחיר הסופי לכתובת המדויקת נקבע באתר ההזמנה." % q["city"])
        if q["street"]:
            notes.append("הרחוב (%s) לא נשלח לספק — אין דרך לבדוק לפי כתובת מבחוץ." % q["street"])
    if any(r["below_minimum"] for r in rows[:limit]):
        notes.append("במסעדות מסומנות מחיר המנה נמוך ממינימום ההזמנה — צריך להוסיף פריטים.")
    out.update({"count": len(rows), "results": rows[:limit], "live": status})
    return out
