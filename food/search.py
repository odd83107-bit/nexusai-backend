# -*- coding: utf-8 -*-
"""Search: the same dish type across restaurants, cheapest total (dish + delivery) first.

Stored sources come from food.db; live sources are asked now (short cache in live.py). Same row shape.
Delivery fee, minimum and time are the ones printed on the restaurant's own ordering page; the marketplace
listing card is only a fallback and never proves a free delivery.
"""
import json
import time

from . import config, db, http, live
from .dishes import MAIN_FLOOR, canon_city, clean_name, dish_match, find_city, find_region, is_lesser, is_side, norm, open_now, serves, size_of
from .query import parse
from .sources import clickeat, mishloha, whitelabel

# Mishloha's category pages that exist (checked 2026-12-10; the others answer 404). Dish type -> category page.
FALLBACK_CATEGORIES = ["בשרים", "כריכים", "איטלקי", "אסייתי", "חומוס", "קינוחים"]
CATEGORY_OF_TYPE = {"סלט": "סלטים", "נודלס": "אסייתי", "סטייק": "בשרים", "קבב": "בשרים", "שניצל": "בשרים",
                    "פסטה": "איטלקי", "כריך": "כריכים", "טוסט": "כריכים", "שקשוקה": "בשרים", "ארוחת בוקר": "כריכים",
                    "ג'חנון": "בשרים", "מלאווח": "בשרים", "גלידה": "קינוחים", "בורקס": "כריכים", "סביח": "חומוס", "קפה": "כריכים"}
WORST = {"live": 0, "cached": 0, "skipped": 0, "limited": 1, "error": 2, "refused": 3, "off": 4}


def _fetch(url):
    return http.fetch(url, timeout=config.LIVE_TIMEOUT)


def _money(x):
    return ("%.2f" % x).rstrip("0").rstrip(".")


def wants_menu(q):
    """Does this query ask about dishes (a type, a cuisine, or any dish word)?"""
    return bool(q["dish_type"] or q["cuisine"] or q["words"])


def pick_dish(dishes, q, rest_name="", min_order=None):
    """The dish to compare for this restaurant, or None.

    The type must match; a size that was asked for must be in the title; deal lines and sides are out;
    a dish named after the type beats one that only sits in its category; then the cheapest that is not
    a fraction of the restaurant's usual price for that dish (a side or a single piece).
    rest_name and min_order: the restaurant's name (a named cuisine can sit in it) and its minimum order
    (a dish far under it is a single piece, never "the dish")."""
    pool = []
    marks = q.get("cuisine_words")
    name_marks = bool(marks and any(m in norm(rest_name) for m in marks))
    for d in dishes:
        if not d.get("in_stock", True) or not d.get("price") or d["price"] <= 0:
            continue
        kind, by_name = dish_match(d["name"], d.get("category") or "")
        if q["dish_type"] and kind != q["dish_type"]:
            continue
        if not q["dish_type"] and is_side(d["name"], d.get("category") or ""):
            continue                                     # a word or a cuisine: any main dish, never a side or a deal line
        text = norm(d["name"] + " " + (d.get("description") or ""))
        if any(w not in text for w in q["words"]):
            continue
        if q["mode"] == "delivery" and "איסוף" in d["name"]:
            continue                                     # "פיצה משפחתית באיסוף עצמי בלבד!": not a delivery dish
        if marks and not q["dish_type"] and not name_marks and not any(m in norm(d["name"]) for m in marks):
            continue                                     # the dish's own name must look like the cuisine
        if marks and not q["dish_type"] and name_marks and kind in ("כריך", "המבורגר", "פיצה", "סטייק", "שווארמה", "פלאפל"):
            continue                                     # a wok bar that also sells a sandwich: not Chinese food
        if q["size"] and size_of(d["name"]) != q["size"]:
            continue
        pool.append((by_name, d))
    if not pool:
        return None
    named = [d for by_name, d in pool if by_name]
    pool = named or [d for _, d in pool]
    if min_order:
        big = [d for d in pool if d["price"] >= 0.4 * min_order]     # far under the minimum: a piece, not a dish
        pool = big or pool
    floor_main = MAIN_FLOOR.get(q["dish_type"])
    if floor_main and not q["size"]:
        pool = [d for d in pool if d["price"] >= floor_main]         # a roll set or a burger, not a single onigiri
        if not pool:
            return None                                              # a restaurant that sells only pieces is not an answer
    if not q["size"]:
        full = [d for d in pool if not is_lesser(d["name"])]      # a whole dish before a half, a small one or pieces
        pool = full or pool
    prices = sorted(d["price"] for d in pool)
    floor = 0.5 * prices[len(prices) // 2]
    return min((d for d in pool if d["price"] >= floor), key=lambda d: d["price"])


def delivery_terms(page_terms, card=None):
    """One answer from the two places that state delivery terms.

    card  = the listing of the searched city: the fee, minimum and time for THAT city ("₪22 משלוח").
    page  = the restaurant's own page: one firm value, or a range over all its delivery zones
            ("₪1-20 משלוח", "₪1-90 מינימום", "1-100 דקות") whose low end is often a filler (0, 1 or 3).
    Order of trust: a firm value on the page; the city listing; otherwise the range is shown as a range and
    never added up. A listing that says "free" proves nothing. A minimum or a time whose low end is 0 or 1 is
    never shown. -> dict(fee, fee_max, fee_from, fee_text, min_order, min_order_max, time). fee None = unknown."""
    t, c = page_terms or {}, card or {}
    lo, hi = t.get("fee_low"), t.get("fee_high")
    out = {"fee": None, "fee_max": None, "fee_from": False, "fee_text": "דמי משלוח: באתר ההזמנה",
           "min_order": None, "min_order_max": None, "time": None}
    if t.get("free"):
        out.update(fee=0.0, fee_max=0.0, fee_text="משלוח חינם")
    elif lo is not None and (hi is None or hi == lo):
        out.update(fee=lo, fee_max=lo, fee_text="משלוח %s ₪" % _money(lo))
    elif c.get("fee"):
        out.update(fee=c["fee"], fee_max=c["fee"], fee_text="משלוח %s ₪" % _money(c["fee"]))
    elif lo is not None:                                  # a range over all zones: shown, never added up
        out.update(fee_text="משלוח %s–%s ₪, לפי המרחק" % (_money(lo), _money(hi)) if lo >= 2
                   else "משלוח עד %s ₪, לפי המרחק" % _money(hi))

    mlo, mhi = t.get("min_order"), t.get("min_order_max")
    if mlo is not None and not mhi and mlo >= 2:
        out["min_order"] = mlo
    elif c.get("min_order"):
        out["min_order"] = c["min_order"]
    elif mlo is not None and mlo >= 2:
        out.update(min_order=mlo, min_order_max=mhi)

    page_time = t.get("time_text")
    if page_time and page_time.split("-")[0].strip() in ("0", "1"):
        page_time = None                                  # "1-100 דק'" is a filler, not a time
    out["time"] = c.get("time_text") or page_time
    return out


def _row(rest, dish, terms, q, source, checked_at, now, stored=False):
    fee, fee_from = terms["fee"], terms["fee_from"]
    if q["mode"] == "pickup":
        terms = dict(terms, fee_text="איסוף עצמי", fee_max=0.0)
        fee, fee_from = 0.0, False
    price = dish["price"] if dish else None
    mn = terms["min_order"] if q["mode"] != "pickup" else None
    below = bool(mn and price is not None and price < mn)
    row = {"restaurant": rest.get("name"), "chain": rest.get("chain"), "address": rest.get("address"),
           "city": rest.get("city"),
           "dish": clean_name(dish["name"]) if dish else None, "description": (dish.get("description") or "")[:200] if dish else None,
           "category": dish.get("category") if dish else None,
           "dish_price": price, "delivery_fee": fee, "delivery_fee_max": terms["fee_max"], "fee_text": terms["fee_text"],
           "total": price + fee if price is not None and fee is not None else None,
           "total_from": bool(fee_from and price is not None),
           # a range is not a price: the highest total the page allows, and the middle we rank by
           "total_max": price + terms["fee_max"] if price is not None and fee is not None and terms["fee_max"] is not None else None,
           "rank_total": None,
           "other_city": bool(rest.get("city") and q.get("city") and canon_city(rest["city"]) != q["city"]),
           "min_order": mn, "min_order_max": terms.get("min_order_max") if mn else None, "below_minimum": below,
           "min_text": None if not mn else ("מינימום %s–%s ₪" % (_money(mn), _money(terms["min_order_max"]))
                                             if terms.get("min_order_max") else "מינימום %s ₪" % _money(mn)),
           "min_note": "מתחת למינימום ההזמנה (₪%s)" % _money(mn) if below else None,
           "cheapest": False,
           "time": terms["time"], "status_now": rest.get("status"), "open_now": None, "closed": False,
           "kosher": rest.get("kosher"), "kosher_label": rest.get("kosher_label"), "hours": rest.get("hours"),
           "source": source, "source_label": rest.get("source_label") or ("משלוחה" if source == "mishloha" else "אתר הרשת"),
           "order_url": rest.get("order_url"),
           "image": (dish.get("image") if dish else None) or rest.get("image"),
           "price_missing": price is None,
           "checked_minutes_ago": None, "updated_on": None, "freshness": None}
    if row["total"] is not None:
        row["rank_total"] = (row["total"] + (row["total_max"] if row["total_max"] is not None else row["total"])) / 2.0
    if "סגור" in (rest.get("status") or ""):
        row["open_now"] = False
    elif rest.get("from_card"):
        row["open_now"] = True                           # the marketplace listing says "closed" when it is; silence means open
    elif rest.get("hours"):
        row["open_now"] = open_now(rest["hours"], now)
    row["closed"] = row["open_now"] is False
    if stored:
        row["updated_on"] = time.strftime("%d.%m.%Y", time.localtime(checked_at)) if checked_at else None
        row["freshness"] = "עודכן ב-%s" % row["updated_on"] if checked_at else None
    elif checked_at:
        row["checked_minutes_ago"] = int((now - checked_at) // 60)
        row["freshness"] = "נבדק עכשיו" if row["checked_minutes_ago"] < 1 else "נבדק לפני %d דקות" % row["checked_minutes_ago"]
    return row


def read_restaurant(sid, fetch, menu_loader):
    """One Mishloha restaurant: its own ordering page (menu, photos, address, hours, delivery terms);
    the catalogue server's menu when the page gives none. -> {'dishes', 'terms', 'own'} or None."""
    url = whitelabel.own_page_url(sid)
    try:
        page = fetch(url)
        rest, dishes = whitelabel.parse_branch(page, url)
    except http.Refused:
        raise
    except Exception:
        rest, dishes, page = None, [], ""
    if rest and dishes:
        terms = whitelabel.parse_fees(page)
        terms.update(city=rest.get("city"), address=rest.get("address"), hours=rest.get("hours"))
        return {"dishes": dishes, "terms": terms, "own": True}
    got = menu_loader(sid)
    if got and got[1]:
        return {"dishes": got[1], "terms": {"address": (got[0] or {}).get("address")}, "own": False}
    return None


_pending, _pending_lock, _worker = [], __import__("threading").Lock(), [None]


def read_terms(sid, fetch):
    """The restaurant's own page -> its delivery terms (and menu), or None."""
    url = whitelabel.own_page_url(sid)
    page = fetch(url)
    terms = whitelabel.parse_fees(page)
    rest = whitelabel.parse_branch(page, url)[0] or {}
    if terms["fee_low"] is None and terms["min_order"] is None and not rest:
        return None
    terms.update(city=rest.get("city"), address=rest.get("address"), hours=rest.get("hours"))
    return terms


def drain(fetch=None, con=None, pause=0.0, limit=None):
    """Read the own pages queued by earlier searches, one at a time, and keep their delivery terms
    (short cache; food.db too when the source is stored). -> number read."""
    fetch = fetch or _fetch
    done = 0
    while limit is None or done < limit:
        with _pending_lock:
            if not _pending:
                break
            sid = _pending.pop(0)
        if live.peek(("terms", sid)) is not None:
            continue
        terms, st, _ = live.ask(("terms", sid), lambda: read_terms(sid, fetch), limiter=live.background_limit)
        if st in ("limited", "refused"):
            if st == "limited":
                with _pending_lock:
                    _pending.insert(0, sid)
            break
        done += 1
        if terms and con is not None and "mishloha" in db.stored_sources():
            try:
                con.execute("UPDATE restaurants SET terms=? WHERE id=?", (json.dumps(terms, ensure_ascii=False), "mishloha:%s" % sid))
                con.commit()
            except Exception:
                pass
        if pause:
            time.sleep(pause)
    return done


def _kick():
    """Start the background reader if it is not running."""
    import threading

    def work():
        con = _open_db()
        try:
            for _ in range(40):                          # give up after a while; the next search kicks again
                if not drain(None, con, pause=2.0, limit=10):
                    with _pending_lock:
                        if not _pending:
                            break
                    time.sleep(15)                       # capped or refused: wait, do not push
        finally:
            if con is not None:
                con.close()
            _worker[0] = None
    with _pending_lock:
        if _worker[0] is None and _pending:
            _worker[0] = threading.Thread(target=work, name="food-terms", daemon=True)
            _worker[0].start()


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
        terms = json.loads(r["terms"]) if r["terms"] else {}
        if serves(terms.get("city"), q["city"]) is False:
            continue
        if q["cuisine"] and not q["dish_type"] and q["cuisine"] not in (r["cuisines"] or ""):
            continue
        dish = pick_dish(dishes, q, r["name"], r["min_order"])
        if not dish:
            continue
        if not terms and r["fee"] is not None:            # a chain site that publishes its fee per city
            terms = {"fee_low": r["fee"], "fee_high": r["fee"], "free": r["fee"] == 0, "min_order": r["min_order"]}
        rest = {"name": r["name"], "chain": r["chain"], "kosher": r["kosher"], "kosher_label": r["kosher_label"],
                "order_url": r["order_url"], "image": r["image"], "address": terms.get("address"),
                "city": terms.get("city"), "hours": terms.get("hours")}
        rows.append(_row(rest, dish, delivery_terms(terms, {"fee": r["fee"] if r["source"] == "mishloha" else None, "min_order": r["min_order"],
                                                "time_text": r["zone_time"]}), q, r["source"],
                         r["updated_at"], now, stored=True))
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
    rest, dishes, terms = got
    if q["kosher"] and (rest.get("kosher") or 0) < q["kosher"]:
        notes.append("הסניף %s לא מסומן בכשרות שביקשתם." % rest["name"])
        return [], notes, status
    rows, pool = [], list(dishes)
    for _ in range(5):                       # up to five fitting dishes of the branch, cheapest first
        d = pick_dish(pool, q, rest.get("name") or "", terms.get("min_order"))
        if not d:
            break
        pool = [x for x in pool if x["name"] != d["name"]]
        rows.append(_row(rest, d, delivery_terms(terms), q, "whitelabel", at, now))
    return rows, notes, status


def _mishloha_search(q, now, fetch, menu_loader, con, notes):
    """-> (rows, status, answered?)"""
    rows = []
    category = CATEGORY_OF_TYPE.get(q["dish_type"], q["dish_type"]) or q["cuisine"] or FALLBACK_CATEGORIES[0]

    def city_cards(cat):
        def load():
            try:
                return mishloha.parse_city_page(fetch(mishloha.city_url(cat, q["city"])))
            except IOError as e:
                if "404" in str(e):
                    return []                            # no such page for this category / city: an empty answer, not a failure
                raise
        return live.ask(("city", cat, q["city"]), load, now)
    cards, status, at = city_cards(category)
    if cards == [] and status in ("live", "cached") and q["words"] and not q["dish_type"] and not q["cuisine"]:
        merged, seen = [], set()                         # an unknown dish word: look for it in the menus of the broad categories
        for cat in FALLBACK_CATEGORIES:
            got, st, at = city_cards(cat)
            for c in got or []:
                if c["source_id"] not in seen:
                    seen.add(c["source_id"])
                    merged.append(c)
            if len(merged) >= config.MENUS_PER_SEARCH or st not in ("live", "cached"):
                break
        cards, category = merged, FALLBACK_CATEGORIES[0]
    link = lambda c: mishloha.order_url(c["source_id"], c["slug"])
    if cards and status == "live" and con is not None:
        try:                                             # the index: name, city, cuisine, kashrut, link. No prices.
            db.index_restaurants(con, "mishloha", q["city"], category, cards, link)
        except Exception:
            pass
    store = con is not None and "mishloha" in db.stored_sources()
    if cards is None:                                    # provider not reachable now
        if con is not None and not store:                # index only: names and links
            known = db.directory_for(con, "mishloha", q["city"], category)
            if known:
                notes.append("לא ניתן לבדוק מחירים במשלוחה כרגע — מוצגות מסעדות מוכרות עם קישור בלבד.")
            for k in known:
                if not q["kosher"] or (k["kosher"] or 0) >= q["kosher"]:
                    rows.append(_row({"name": k["name"], "kosher": k["kosher"], "kosher_label": k["kosher_label"],
                                      "order_url": k["link"]}, None, delivery_terms(None), q, "mishloha", None, now))
        return rows, status, False
    cards = [c for c in cards if not q["kosher"] or (c["kosher"] or 0) >= q["kosher"]]
    # a restaurant of another, distant city is not an answer for this city, whatever the listing says
    cards = [c for c in cards if serves(find_city(c["name"])[0], q["city"]) is not False]

    kept = {}
    if store and wants_menu(q):
        for c in cards:
            kept[c["source_id"]] = db.stored_menu(con, "mishloha:%s" % c["source_id"], db.MENU_TTL_HOURS)
    need = [c for c in cards if wants_menu(q) and not kept.get(c["source_id"])][:config.MENUS_PER_SEARCH]
    deadline = time.time() + config.SEARCH_SECONDS

    later = config.TERMS_MODE == "later"

    def fast(sid):
        got = menu_loader(sid)
        if got and got[1]:
            return {"dishes": got[1], "terms": {"address": (got[0] or {}).get("address")}, "own": False}
        return read_restaurant(sid, fetch, menu_loader)      # no menu from the catalogue server: the own page

    def read(c):
        if time.time() > deadline:
            return None, "limited", None
        sid = c["source_id"]
        if later:
            return live.ask(("menu", sid), lambda: fast(sid), now)
        return live.ask(("rest", sid), lambda: read_restaurant(sid, fetch, menu_loader), now)
    fresh = {}
    if need:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=config.PARALLEL_READS) as pool:
            for c, res in zip(need, pool.map(read, need)):
                fresh[c["source_id"]] = res

    unread = 0
    for c in cards:
        sid, rid = c["source_id"], "mishloha:%s" % c["source_id"]
        rest = dict(c, order_url=link(c), from_card=True)
        dishes, terms, m_at, from_store, read_ok = None, {}, at, False, False
        if not wants_menu(q):
            pass
        elif kept.get(sid):
            m_at, dishes, terms = kept[sid]
            from_store = True
        elif sid in fresh and fresh[sid][0]:
            got, st, m_at = fresh[sid]
            dishes, terms, read_ok = got["dishes"], got["terms"], True
            if got["own"]:
                rest["source_label"] = "אתר המסעדה"
                rest["order_url"] = config.with_utm(whitelabel.own_page_url(sid))
            if store and st == "live":
                try:
                    db.save_catalogue(con, {"id": rid, "source": "mishloha", "name": c["name"], "cuisines": [category],
                                            "kosher": c["kosher"], "kosher_label": c["kosher_label"],
                                            "order_url": rest["order_url"], "image": c.get("image"), "terms": terms},
                                      [{"city": q["city"], "fee": c["fee"], "min_order": c["min_order"], "time_text": c["time_text"]}],
                                      dishes, replace_zones=False)
                except Exception:
                    pass
        else:
            if sid in fresh:
                st = fresh[sid][1]
                status = st if WORST[st] > WORST[status] else status
            old = db.stored_menu(con, rid) if store else None          # an older stored menu beats no price
            if old:
                m_at, dishes, terms = old
                from_store = True
        if later and terms.get("fee_low") is None and not terms.get("free"):
            seen = live.peek(("terms", sid), now)        # read in the background after an earlier search
            if seen:
                terms = dict(seen, address=seen.get("address") or terms.get("address"))
            elif dishes is not None:
                with _pending_lock:
                    if sid not in _pending and len(_pending) < 300:
                        _pending.append(sid)
        rest.update(address=terms.get("address"), city=terms.get("city"), hours=terms.get("hours"))
        if serves(terms.get("city"), q["city"]) is False:
            continue
        if not terms.get("city") and terms.get("address") and find_city(c["name"])[0] is None:
            there = find_city(terms["address"])[0]       # no city in the branch name: the address ends with the town
            if serves(there, q["city"]) is False or (there is None and norm(q["city"]) not in norm(terms["address"])):
                continue
        rest["city"] = rest.get("city") or find_city(c["name"])[0]
        dish = None
        if wants_menu(q) and dishes is not None:
            dish = pick_dish(dishes, q, c["name"], c.get("min_order"))
            if not dish:
                continue                                 # menu read, no such dish in that size: not a result
        elif wants_menu(q):
            unread += 1
        rows.append(_row(rest, dish, delivery_terms(terms, c), q, "mishloha", m_at or at, now, stored=from_store))
    if store:
        try:
            con.commit()
        except Exception:
            pass
    if later and _pending and fetch is _fetch:
        _kick()
    if unread:
        notes.append("ב-%d מסעדות מחיר המנה לא נבדק כרגע — הן מופיעות בסוף, מסומנות \"בלי מחיר\", ולא בין התוצאות המתומחרות." % unread)
    return rows, status, True


def sort_key(r, anyopen):
    """The one ordering: the searched city's own first, open before closed (only while something is open),
    then by total (dish + the city's fee); an unknown fee after every known one; unpriced rows last."""
    return (r["other_city"], r["closed"] if anyopen else False) + (
        (0, r["total"], r["total_max"] if r["total_max"] is not None else r["total"]) if r["total"] is not None else
        ((1, r["dish_price"], 0) if r["dish_price"] is not None else (2, r["delivery_fee"] if r["delivery_fee"] is not None else 999, 0)))


def _region_search(text, region, towns, hit, limit, now, fetch, menu_loader, con):
    """An area ("קריות") is searched town by town and merged into one list."""
    def one(town):
        return search(text.replace(hit.strip(), "ב" + town, 1), 50, now, fetch, menu_loader, con)
    if con is None and fetch is None:                    # production: the towns in parallel, each with its own connection
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(towns)) as pool:
            subs = list(pool.map(one, towns))
    else:
        subs = [one(t) for t in towns]
    rows, seen, notes = [], set(), []
    for sub in subs:
        for r in sub["results"]:
            key = (r["order_url"], r["dish"])
            if key not in seen:
                seen.add(key)
                r["other_city"] = False
                r["cheapest"] = False
                rows.append(r)
        for n in sub["notes"]:
            if n not in notes and "לא מצאנו" not in n:
                notes.append(n)
    anyopen = any(r["open_now"] is True for r in rows)
    rows.sort(key=lambda r: sort_key(r, anyopen))
    if rows and rows[0]["total"] is not None and rows[0]["open_now"] is True:
        rows[0]["cheapest"] = True
    q = dict(subs[0]["query"], city=None, region=region)
    notes.insert(0, "החיפוש באזור %s נעשה ב-%d ערים: %s." % (region, len(towns), ", ".join(towns)))
    if not rows:
        notes.append("לא מצאנו תוצאות באזור %s. נסו עיר אחת." % region)
    status = "live" if any(s["live"] in ("live", "cached") for s in subs) else subs[0]["live"]
    return {"query": q, "count": len(rows), "results": rows[:limit], "notes": notes, "live": status}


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
        region, towns, hit = find_region(text)
        if region:
            return _region_search(text, region, towns, hit, limit, now, fetch, menu_loader, con)
    if not q["city"]:
        notes.append("כתבו גם עיר (למשל \"פיצה משפחתית בפתח תקווה\") — דמי המשלוח והמסעדות תלויים בעיר.")
        return out
    if not (wants_menu(q) or chain):
        notes.append("כתבו סוג מנה או מטבח (פיצה, המבורגר, סושי, שווארמה…).")
        return out

    own = con is None
    con = con or _open_db()
    rows, status, covered = [], "skipped", None
    if chain and chain not in whitelabel.CHAINS:
        pass                                             # a stored chain: answered from the catalogue alone
    elif chain:
        rows, more, status = _chain_search(q, chain, now, fetch)
        notes.extend(more)
    elif not config.source_on("mishloha"):
        status = "off"
    else:
        rows, status, answered = _mishloha_search(q, now, fetch, menu_loader, con, notes)
        covered = "mishloha" if answered else None       # these restaurants came from the listing, not twice
    if con is not None and wants_menu(q):
        rows.extend(_stored_rows(q, now, con, skip_source=covered))
    if own and con is not None:
        con.close()

    if q["budget"] is not None:
        rows = [r for r in rows if r["dish_price"] is None or (r["total"] if r["total"] is not None else r["dish_price"]) <= q["budget"]]
        rows = [r for r in rows if r["dish_price"] is not None] or rows
    # priced totals first, then a price without a known fee, then restaurants with no price at all
    # the searched city's own restaurants first; a neighbouring town only when the city itself has almost nothing
    local = [r for r in rows if not r["other_city"]]
    if len([r for r in local if not r["price_missing"]]) >= 3:
        rows = local
    elif len(local) < len(rows):
        notes.append("יש מעט מסעדות ב%s עצמה — מוצגות גם מסעדות מערים צמודות, מסומנות בשם העיר." % q["city"])
    if q["free_delivery"]:
        had = len(rows)
        rows = [r for r in rows if r["delivery_fee"] == 0 and not r["total_from"]]
        if had and not rows:
            notes.append("לא נמצאה מסעדה שדף ההזמנה שלה מציין משלוח חינם. יש %d מסעדות עם דמי משלוח — חפשו בלי \"משלוח חינם\" כדי לראות אותן." % had)
    # ONE number decides everything: total = dish + the lower end of the delivery fee. The order follows it,
    # and the "cheapest" label goes to the first row, so the label and the order can never disagree.
    # the city's own restaurants before any neighbouring town's, each group by the same total
    # While anything is open, closed restaurants (and the "cheapest" label) wait behind the open ones; when nothing
    # is known to be open, the order is by total alone and there is no label. Unknown hours are not "open".
    anyopen = any(r["open_now"] is True for r in rows)
    rows.sort(key=lambda r: sort_key(r, anyopen))
    if rows and rows[0]["total"] is not None and rows[0]["open_now"] is True:
        rows[0]["cheapest"] = True
    if rows and not anyopen:
        notes.append("כרגע לא ידוע על מסעדה פתוחה — אפשר להזמין להמשך היום, ושעת הפתיחה מופיעה בדף המסעדה.")

    if status == "off" and not rows:
        notes.append("המקור כבוי כרגע.")
    elif not rows and status in ("live", "cached", "skipped") and wants_menu(q):
        what = " ".join([w for w in [q["dish_type"] or q["cuisine"]] + list(q["words"]) if w])
        why = []
        if q["budget"] is not None:
            why.append("עד %s ₪" % _money(q["budget"]))
        if q["kosher"]:
            why.append("בכשרות שביקשתם")
        if q["size"]:
            why.append("בגודל \"%s\"" % q["size"])
        if q["free_delivery"]:
            why.append("עם משלוח חינם")
        notes.append("לא מצאנו %s%s ב%s. נסו שם אחר, סוג מטבח (אסייתי, איטלקי…), פחות סינונים או עיר סמוכה."
                     % (what, (" " + " ".join(why)) if why else "", q["city"]))
    elif status in ("limited", "error", "refused") and not rows:
        notes.append("לא ניתן לבדוק כרגע מול הספק, ואין עדיין מסעדות שמורות ב%s לסוג המנה הזה — נסו שוב בעוד דקה." % q["city"])
    shown = rows[:limit]
    # rows with a cheaper dish but an unknown fee come after the firm totals; say so on the first card, so it
    # does not read as "the cheapest of everything"
    for r in rows:
        r["lower_dish_price"] = None
    firm = next((r for r in rows if r["total"] is not None), None)
    if firm:
        lower = [r for r in rows if r["total"] is None and r["dish_price"] is not None and r["dish_price"] < firm["dish_price"]]
        if lower:
            firm["lower_dish_price"] = min(r["dish_price"] for r in lower)
            notes.append("יש עוד %d מסעדות שמחיר המנה אצלן נמוך יותר (מ-₪%s), אבל דמי המשלוח שלהן תלויים במרחק ולכן אין להן סכום כולל — הן מופיעות אחרי המסעדות עם סכום מלא."
                         % (len(lower), _money(firm["lower_dish_price"])))
    if rows and status in ("limited", "error", "refused") and not any(r["checked_minutes_ago"] is not None for r in shown):
        notes.append("לא ניתן לבדוק כרגע מול הספק — מוצגים מחירים שמורים, עם תאריך העדכון על כל תוצאה.")
    if shown and q["mode"] == "delivery":
        notes.append("דמי המשלוח והמינימום הם לעיר %s, כפי שהספק מפרסם. המחיר הסופי לכתובת המדויקת נקבע באתר ההזמנה." % q["city"])
        if any(r["delivery_fee"] is None and not r["price_missing"] for r in shown):
            notes.append("במסעדות שכתוב בהן \"דמי משלוח: באתר ההזמנה\" הסכום הוא מחיר המנה בלבד; הן מופיעות אחרי המסעדות עם סכום מלא.")
        if q["street"]:
            notes.append("הרחוב (%s) לא נשלח לספק — אין דרך לבדוק לפי כתובת מבחוץ." % q["street"])
    if any(r["below_minimum"] for r in shown):
        notes.append("\"מתחת למינימום ההזמנה\": המנה לבדה לא מספיקה להזמנה — צריך להוסיף פריטים.")
    out.update({"count": len(rows), "results": shown, "live": status})
    return out
