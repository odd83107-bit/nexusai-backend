# -*- coding: utf-8 -*-
"""Fixture tests only: no network. Run:  python -m unittest food.tests.test_food -v"""
import io
import json
import os
import unittest

import tempfile

from food import config, db, http, ingest, live
from food.dishes import dish_type, kosher_level, size_of
from food.query import parse
from food.search import search
from food.sources import clickeat, mishloha, whitelabel

config.TERMS_MODE = "now"            # most tests read the restaurant page inside the search

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def fixture(name):
    with io.open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def no_network(*a, **k):
    raise AssertionError("network call in a test")


class Vocabulary(unittest.TestCase):
    def test_dish_type(self):
        self.assertEqual(dish_type("פיצה משפחתית", "פיצות"), "פיצה")
        self.assertEqual(dish_type("מרגריטה", "פיצות"), "פיצה")
        self.assertIsNone(dish_type("קולה", "שתייה קלה"))
        self.assertIsNone(dish_type("רוטב לפיצה", "רטבים"))
        self.assertEqual(dish_type("צ'יזבורגר כפול", ""), "המבורגר")
        self.assertEqual(dish_type("רול סלמון", ""), "סושי")
        self.assertIsNone(dish_type("אגרול ירקות", "ראשונות"))
        self.assertIsNone(dish_type("מארז לחמניות המבורגר", ""))

    def test_size_and_kosher(self):
        self.assertEqual(size_of("פיצה משפחתית"), "משפחתית")
        self.assertEqual(size_of("מרגריטה XL"), "משפחתית")
        self.assertEqual(size_of("פיצה בינונית L"), "זוגית")            # inspector: a medium is not a family pizza
        self.assertEqual(size_of("מגש פיצה משפחתי L"), "משפחתית")
        self.assertEqual(kosher_level("כשר מהדרין"), 2)
        self.assertEqual(kosher_level("כשר בד״ץ"), 2)
        self.assertEqual(kosher_level("כשר רבנות"), 1)


class Query(unittest.TestCase):
    def test_family_pizza_city(self):
        q = parse("פיצה משפחתית בפתח תקווה")
        self.assertEqual((q["dish_type"], q["size"], q["city"]), ("פיצה", "משפחתית", "פתח תקווה"))

    def test_kosher_burger_street(self):
        q = parse("המבורגר כשר למשלוח לרחוב הרצל 12 בתל אביב")
        self.assertEqual((q["dish_type"], q["kosher"], q["city"], q["street"]), ("המבורגר", 1, "תל אביב", "הרצל 12"))

    def test_budget(self):
        q = parse("סושי עד 80 שקל")
        self.assertEqual((q["dish_type"], q["budget"], q["city"]), ("סושי", 80.0, None))

    def test_pickup_mehadrin(self):
        q = parse("שווארמה מהדרין בבני ברק איסוף")
        self.assertEqual((q["dish_type"], q["kosher"], q["city"], q["mode"]), ("שווארמה", 2, "בני ברק", "pickup"))


class Parsers(unittest.TestCase):
    def test_city_cards(self):
        cards = mishloha.parse_city_page(fixture("mishloha_city.html"))
        self.assertGreaterEqual(len(cards), 5)
        first = cards[0]
        self.assertEqual((first["source_id"], first["name"]), ("706", "פיצה דון פרדו פתח תקווה"))
        self.assertEqual((first["fee"], first["min_order"], first["kosher"]), (12.0, 80.0, 1))
        free = [c for c in cards if c["fee"] == 0.0]
        self.assertTrue(free and free[0]["kosher"] == 2)
        self.assertTrue(any(c["fee"] is None for c in cards))     # a card with no fee shown stays unknown

    def test_mcp_menu(self):
        rest, dishes, more = mishloha.parse_menu(mishloha.parse_mcp(fixture("mishloha_menu.sse")))
        self.assertEqual(rest["address"], "קינג ג'ורג' 79 תל אביב-יפו")
        self.assertEqual(len(dishes), 4)
        self.assertFalse(more)

    def test_images_are_urls_from_the_source(self):
        payload = {"restaurant": {}, "items": [
            {"itemId": 1, "name": "א", "price": 10, "imageUrl": "https://files.mishloha.co.il/files/menu_food_pic/thumbnail/F1.webp?v=2"},
            {"itemId": 2, "name": "ב", "price": 10, "imageUrl": "https://files.mishloha.co.il/files/menu_food_pic/mish_empty.jpg?v=2"}]}
        dishes = mishloha.parse_menu(payload)[1]
        self.assertTrue(dishes[0]["image"].startswith("https://files.mishloha.co.il/"))
        self.assertIsNone(dishes[1]["image"])                              # the empty placeholder is not a photo
        seg = 'x /_next/image?url=https%3A%2F%2Ffiles.mishloha.co.il%2Ffiles%2Frest_header%2FMNRH_706_1.png&amp;w=3840 y'
        self.assertEqual(mishloha.card_image(seg), "https://files.mishloha.co.il/files/rest_header/MNRH_706_1.png")
        rest, _ = whitelabel.parse_branch(fixture("whitelabel_branch.html"), "https://order.burgerking.co.il/wl/2086")
        self.assertTrue(rest["image"].startswith("https://"))

    def test_mcp_error_is_none(self):
        self.assertIsNone(mishloha.parse_mcp('data: {"result":{"content":[{"type":"text","text":"Error: x"}],"isError":true}}'))

    def test_whitelabel_branch(self):
        rest, dishes = whitelabel.parse_branch(fixture("whitelabel_branch.html"), "https://order.burgerking.co.il/wl/2086")
        self.assertEqual((rest["name"], rest["city"], rest["chain"], rest["kosher"]),
                         ("ברגר קינג עזריאלי תל אביב", "תל אביב", "ברגר קינג", 1))
        self.assertIn("Su 11:00-21:00", rest["hours"])
        self.assertIn("utm_source=actolyx", rest["order_url"])
        self.assertTrue(dishes and dishes[0]["price"] > 0)
        fees = whitelabel.parse_fees(fixture("whitelabel_branch.html"))
        self.assertEqual((fees["fee_low"], fees["fee_high"], fees["min_order"], fees["free"]), (15.0, 15.0, 55.0, False))

    def test_page_terms_ranges(self):
        t = whitelabel.parse_fees('<li class="x">₪70-140 מינימום</li><li>₪0-22 משלוח</li><li>60-80 דקות למשלוח</li>')
        self.assertEqual((t["fee_low"], t["fee_high"], t["min_order"], t["time_text"], t["free"]), (0.0, 22.0, 70.0, "60-80 דק'", False))
        t = whitelabel.parse_fees('<li>₪75 מינימום</li><li class="b">₪18 משלוח</li>')
        self.assertEqual((t["fee_low"], t["fee_high"], t["min_order"]), (18.0, 18.0, 75.0))
        self.assertIsNone(whitelabel.parse_fees("<p>אין כאן תנאים</p>")["fee_low"])

    def test_whitelabel_branches(self):
        branches = whitelabel.parse_branches(fixture("whitelabel_branches.html"))
        self.assertGreaterEqual(len(branches), 4)
        self.assertEqual(whitelabel.pick_branch(branches, "אשדוד")["name"], "ברגר קינג אשדוד")
        self.assertTrue(whitelabel.pick_branch(branches, "אשדוד", pickup=True)["takeaway"])
        self.assertIsNone(whitelabel.pick_branch(branches, "אילת"))
        self.assertEqual(whitelabel.find_chain("בורגר קינג באשדוד")[0], "ברגר קינג")


def own_page(name, city, dishes, fee=None, minimum=None, minutes=None, free=False):
    """A restaurant's own ordering page, the way the white-label system renders it."""
    block = {"@type": "Restaurant", "name": name, "url": "https://order.plweb.online/wl/x",
             "address": {"streetAddress": "הרצל 1", "addressLocality": city},
             "openingHours": ["Su 10:00-22:00"], "image": "https://files.example/rest.jpg",
             "hasMenu": {"hasMenuSection": [{"name": cat, "hasMenuItem": [
                 {"name": n, "image": "https://files.example/%d.jpg" % i,
                  "offers": {"price": str(p), "availability": "https://schema.org/InStock"}}
                 for i, (n, p) in enumerate(items)]} for cat, items in dishes.items()]}}
    terms = ""
    if fee:
        terms += "<span>₪%s משלוח</span>" % fee
    if free:
        terms += "<span>משלוח חינם</span>"
    if minimum:
        terms += "<span>₪%s מינימום</span>" % minimum
    if minutes:
        terms += "<span>%s דקות למשלוח</span>" % minutes
    return '<script type="application/ld+json">%s</script>%s' % (json.dumps(block, ensure_ascii=False), terms)


def card(rid, name, *lines):
    return '<a href="/r/%s/%s">x</a><p>%s</p>%s<a class="g"></a>' % (
        rid, name.replace(" ", "-"), name, "".join("<p>%s</p>" % l for l in lines))


class World(object):
    """A fake provider: one listing page and each restaurant's own page. No network."""

    def __init__(self, cards, pages, menus=None):
        self.cards, self.pages, self.menus = cards, pages, menus or {}
        self.urls, self.menu_calls = [], []

    def fetch(self, url):
        self.urls.append(url)
        if "/wl/" in url:
            rid = url.rstrip("/").split("/")[-1]
            if rid not in self.pages:
                raise IOError("no page")
            return self.pages[rid]
        return "".join(self.cards)

    def menu(self, rid):
        self.menu_calls.append(rid)
        return self.menus.get(rid)

    def own_reads(self):
        return [u for u in self.urls if "/wl/" in u]


PIZZA = World(
    [card(1, "פיצה א פתח תקווה", "כשר רבנות", "₪80 מינ'", "משלוח חינם"),
     card(2, "פיצה ב פתח תקווה", "₪10 משלוח"),
     card(3, "פיצה ג פתח תקווה", "כשר מהדרין"),
     card(4, "סלטים ד פתח תקווה", "₪5 משלוח")],
    {"1": own_page("פיצה א פתח תקווה", "פתח תקווה", {"פיצות": [("פיצה משפחתית", 60), ("פיצה אישית", 30)], "שתייה": [("קולה", 8)]},
                   fee="18", minimum="75", minutes="30-55"),
     "2": own_page("פיצה ב פתח תקווה", "פתח תקווה", {"פיצות": [("פיצה משפחתית מרגריטה", 68)]}, fee="12-18"),
     "3": own_page("פיצה ג פתח תקווה", "פתח תקווה", {"פיצות": [("מגש פיצה משפחתית", 50)]}),
     "4": own_page("סלטים ד פתח תקווה", "פתח תקווה", {"סלטים": [("סלט יווני", 40)]}, fee="5")})


class LiveSearch(unittest.TestCase):
    def setUp(self):
        live.reset(per_minute=60)
        self.con = db.connect(os.path.join(tempfile.mkdtemp(), "t.db"))
        self.w = World(PIZZA.cards, PIZZA.pages)
        os.environ["FOOD_STORE_MISHLOHA"] = "0"
        self.addCleanup(os.environ.pop, "FOOD_STORE_MISHLOHA", None)
        self.addCleanup(self.con.close)

    def run_search(self, text, **kw):
        return search(text, fetch=self.w.fetch, menu_loader=self.w.menu, con=self.con, **kw)

    def test_total_uses_the_restaurant_pages_own_fee(self):
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        got = [(r["restaurant"][:6], r["dish_price"], r["delivery_fee"], r["total"]) for r in out["results"]]
        self.assertEqual(got, [("פיצה א", 60.0, 18.0, 78.0), ("פיצה ב", 68.0, 12.0, 80.0), ("פיצה ג", 50.0, None, None)])
        self.assertFalse(any(r["price_missing"] for r in out["results"]))
        self.assertIn("utm_source=actolyx", out["results"][0]["order_url"])
        self.assertEqual(out["results"][0]["time"], "30-55 דק'")
        self.assertEqual(out["results"][0]["freshness"], "נבדק עכשיו")

    # inspector case 1: the listing said "free", the restaurant page says 18 / minimum 75
    def test_listing_free_delivery_is_never_shown_as_zero(self):
        a = self.run_search("פיצה משפחתית בפתח תקווה")["results"][0]
        self.assertEqual((a["delivery_fee"], a["fee_text"], a["min_order"]), (18.0, "משלוח 18 ₪", 75.0))
        w = World([card(1, "פיצה א פתח תקווה", "משלוח חינם")], {}, {"1": ({}, [{"name": "פיצה משפחתית", "price": 60.0, "category": "פיצות"}])})
        live.reset(per_minute=60)
        r = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["delivery_fee"], r["total"], r["fee_text"]), (None, None, "דמי משלוח: באתר ההזמנה"))

    def test_zero_only_when_the_page_itself_says_free(self):
        w = World([card(1, "פיצה א פתח תקווה")], {"1": own_page("פיצה א פתח תקווה", "פתח תקווה", {"פיצות": [("פיצה משפחתית", 60)]}, free=True)})
        r = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["delivery_fee"], r["fee_text"], r["total"], r["total_from"]), (0.0, "משלוח חינם", 60.0, False))

    def test_fee_range_is_shown_and_total_is_marked_from(self):
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        b = out["results"][1]
        self.assertEqual((b["fee_text"], b["delivery_fee"], b["delivery_fee_max"], b["total"], b["total_from"]),
                         ("משלוח 12–18 ₪", 12.0, 18.0, 80.0, True))
        self.assertEqual(b["total_max"], 86.0)
        self.assertTrue(any("טווח" in n for n in out["notes"]))

    # live check after build v42: pages that print "₪0-32 משלוח" came first with total = dish price
    def test_range_starting_at_zero_does_not_outrank_a_firm_price(self):
        w = World([card(1, "דודא חיפה"), card(2, "פאפא חיפה"), card(3, "קראנץ טירת הכרמל")],
                  {"1": own_page("דודא חיפה", "חיפה", {"פיצות": [("פיצה משפחתית", 35)]}, fee="0-32", minimum="50"),
                   "2": own_page("פאפא חיפה", "חיפה", {"פיצות": [("פיצה משפחתית", 30)]}, fee="18", minimum="75"),
                   "3": own_page("קראנץ טירת הכרמל", "טירת הכרמל", {"פיצות": [("פיצה משפחתית", 45)]}, fee="0-32")})
        out = search("פיצה משפחתית בחיפה", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        rows = out["results"]
        self.assertEqual([r["restaurant"] for r in rows], ["דודא חיפה", "קראנץ טירת הכרמל", "פאפא חיפה"])   # 35–67, 45–77, 48 firm
        d = rows[0]
        self.assertEqual((d["fee_text"], d["total"], d["total_max"], d["total_from"]), ("משלוח 0–32 ₪", 35.0, 67.0, True))
        self.assertNotEqual(d["fee_text"], "משלוח חינם")                  # a range that starts at 0 is not "free"
        self.assertEqual((rows[2]["total"], rows[2]["total_max"], rows[2]["total_from"]), (48.0, 48.0, False))
        self.assertEqual([r["other_city"] for r in rows], [False, True, False])                               # a neighbour town is said

    # tester 3, case 1: the label and the order follow the same total, computed once
    def test_cheapest_label_is_on_the_lowest_total_and_order_follows_it(self):
        w = World([card(1, "א פתח תקווה"), card(2, "ב פתח תקווה"), card(3, "ג פתח תקווה"), card(4, "ד פתח תקווה", "משלוח חינם")],
                  {"1": own_page("א פתח תקווה", "פתח תקווה", {"בשרים": [("שניצל בצלחת", 39)]}, fee="12-20"),
                   "2": own_page("ב פתח תקווה", "פתח תקווה", {"בשרים": [("שניצל בצלחת", 44)]}, fee="12"),
                   "3": own_page("ג פתח תקווה", "פתח תקווה", {"בשרים": [("שניצל בצלחת", 45)]}, fee="3-22"),
                   "4": own_page("ד פתח תקווה", "פתח תקווה", {"בשרים": [("שניצל בצלחת", 20)]})})
        rows = search("שניצל בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"]
        totals = [r["total"] for r in rows]
        self.assertEqual(totals, [48.0, 51.0, 56.0, None])                # dish + lower end of the fee
        self.assertEqual([r["cheapest"] for r in rows], [True, False, False, False])
        self.assertEqual(rows[0]["total"], min(t for t in totals if t is not None))
        self.assertFalse(rows[3]["cheapest"])                             # no fee known: never "cheapest", always last

    # tester 3, case 2
    def test_minimum_range_is_shown_as_a_range(self):
        w = World([card(1, "שיפודי חן פתח תקווה", "₪16 משלוח")],
                  {"1": own_page("שיפודי חן פתח תקווה", "פתח תקווה", {"בשרים": [("שניצל בצלחת", 62)]}, fee="12-17", minimum="60-100")})
        r = search("שניצל בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["fee_text"], r["min_text"], r["min_order"], r["min_order_max"]), ("משלוח 12–17 ₪", "מינימום 60–100 ₪", 60.0, 100.0))

    # tester 3, case 4
    def test_full_dish_before_half_small_or_pieces(self):
        w = World([card(1, "שווארמה א באר שבע"), card(2, "סושי ב באר שבע"), card(3, "ווק ג באר שבע")],
                  {"1": own_page("שווארמה א באר שבע", "באר שבע", {"שווארמה": [("חצי פיתה שווארמה", 32), ("שווארמה בפיתה", 49), ("שווארמה בלאפה", 58)]}, fee="20", minimum="60"),
                   "2": own_page("סושי ב באר שבע", "באר שבע", {"סושי": [("ניגירי סלמון", 16), ("רול סלמון", 34), ("רול טונה", 36)]}, fee="10"),
                   "3": own_page("ווק ג באר שבע", "באר שבע", {"מוקפצים": [("נודלס קטן", 29), ("נודלס עוף", 52)]}, fee="10")})
        r = search("שווארמה בבאר שבע", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["dish"], r["total"], r["min_note"]), ("שווארמה בפיתה", 69.0, "מתחת למינימום ההזמנה (₪60)"))
        live.reset(per_minute=60)
        self.assertEqual(search("סושי בבאר שבע", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]["dish"], "רול סלמון")
        live.reset(per_minute=60)
        self.assertEqual(search("נודלס בבאר שבע", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]["dish"], "נודלס עוף")

    # tester 3, case 5
    def test_misspelled_city_and_free_delivery_filter(self):
        self.assertEqual(parse("פיצה בירושלם")["city"], "ירושלים")
        q = parse("המבורגר בחיפה משלוח חינם")
        self.assertEqual((q["dish_type"], q["city"], q["free_delivery"], q["words"]), ("המבורגר", "חיפה", True, []))
        w = World([card(1, "בורגר א חיפה"), card(2, "בורגר ב חיפה"), card(3, "בורגר ג חיפה")],
                  {"1": own_page("בורגר א חיפה", "חיפה", {"המבורגרים": [("המבורגר קלאסי", 50)]}, fee="0-20"),
                   "2": own_page("בורגר ב חיפה", "חיפה", {"המבורגרים": [("המבורגר קלאסי", 55)]}, fee="15"),
                   "3": own_page("בורגר ג חיפה", "חיפה", {"המבורגרים": [("המבורגר קלאסי", 60)]}, free=True)})
        out = search("המבורגר בחיפה משלוח חינם", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual([r["restaurant"] for r in out["results"]], ["בורגר ג חיפה"])   # a range from 0 is not free
        w2 = World(w.cards[:2], w.pages)
        live.reset(per_minute=60)
        empty = search("המבורגר בחיפה משלוח חינם", fetch=w2.fetch, menu_loader=w2.menu, con=self.con)
        self.assertEqual(empty["count"], 0)
        self.assertTrue(any("משלוח חינם" in n and "2 מסעדות" in n for n in empty["notes"]))

    def test_empty_answer_says_why(self):
        out = self.run_search("פיצה משפחתית טבעונית בפתח תקווה עד 20 שקל")
        self.assertEqual(out["count"], 0)
        self.assertTrue(any("טבעונית" in n or "עד 20" in n for n in out["notes"]))

    def test_listing_fee_alone_is_a_lower_bound(self):
        w = World([card(2, "פיצה ב פתח תקווה", "₪10 משלוח")], {}, {"2": ({}, [{"name": "פיצה משפחתית", "price": 68.0, "category": "פיצות"}])})
        r = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["delivery_fee"], r["total"], r["total_from"], r["fee_text"]), (10.0, 78.0, True, "משלוח מ-10 ₪"))

    # inspector case 2
    def test_promotion_line_is_not_a_dish(self):
        w = World([card(1, "פיצה א פתח תקווה")], {"1": own_page("פיצה א פתח תקווה", "פתח תקווה", {"פיצות": [
            ("פיצה מרגריטה משפחתית ב 24.1 ₪", 24.1), ("פיצה משפחתית 1+1", 30), ("פיצה מרגריטה משפחתית", 62)]}, fee="10")})
        r = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["dish"], r["dish_price"]), ("פיצה מרגריטה משפחתית", 62.0))

    # inspector case 3
    def test_restaurant_of_a_distant_city_is_dropped(self):
        w = World([card(1, "שווארמה א ראש העין"), card(2, "שווארמה ב באר שבע"), card(3, "שווארמה הכוכב")],
                  {"1": own_page("שווארמה א ראש העין", "ראש העין", {"שווארמה": [("שווארמה בפיתה", 40)]}, fee="10"),
                   "2": own_page("שווארמה ב באר שבע", "באר שבע", {"שווארמה": [("שווארמה בפיתה", 45)]}, fee="10"),
                   "3": own_page("שווארמה הכוכב", "ראש העין", {"שווארמה": [("שווארמה בפיתה", 30)]}, fee="10")})
        out = search("שווארמה בבאר שבע", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual([r["restaurant"] for r in out["results"]], ["שווארמה ב באר שבע"])
        self.assertNotIn("https://order.plweb.online/wl/1", w.own_reads())      # dropped by its name, never read

    def test_neighbouring_city_is_kept(self):
        w = World([card(1, "פיצה א בני ברק")], {"1": own_page("פיצה א בני ברק", "בני ברק", {"פיצות": [("פיצה משפחתית", 55)]}, fee="15")})
        self.assertEqual(search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["count"], 1)

    # inspector case 4
    def test_stated_size_must_match(self):
        w = World([card(1, "פיצה א פתח תקווה"), card(2, "פיצה ב פתח תקווה")],
                  {"1": own_page("פיצה א פתח תקווה", "פתח תקווה", {"פיצות": [("פיצה בינונית M", 45), ("פיצה אישית", 30), ("לחם שום", 18), ("סמבוסק", 20)]}, fee="10"),
                   "2": own_page("פיצה ב פתח תקווה", "פתח תקווה", {"פיצות": [("פיצה אישית", 28), ("מגש פיצה משפחתי L", 59), ("לחם שום", 15)]}, fee="10")})
        out = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual([(r["restaurant"], r["dish"]) for r in out["results"]], [("פיצה ב פתח תקווה", "מגש פיצה משפחתי L")])

    def test_main_dish_is_preferred_over_sides_and_single_pieces(self):
        w = World([card(1, "סושי א תל אביב"), card(2, "פיצה ב תל אביב")],
                  {"1": own_page("סושי א תל אביב", "תל אביב", {"סושי": [("ניגירי סלמון 2 יח'", 14), ("ספרינג רול", 12), ("רול סלמון אבוקדו", 36), ("רול טונה", 38), ("קומבינציה 24 יח'", 98)]}, fee="10"),
                   "2": own_page("פיצה ב תל אביב", "תל אביב", {"פיצות": [("לחם שום", 15), ("סמבוסק גבינה", 18), ("פיצה מרגריטה", 52), ("פיצה פטריות", 58)]}, fee="10")})
        out = search("סושי בתל אביב", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual((out["results"][0]["dish"], out["count"]), ("רול סלמון אבוקדו", 1))
        live.reset(per_minute=60)
        out = search("פיצה בתל אביב", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual(out["results"][0]["dish"], "פיצה מרגריטה")

    # inspector case 5
    def test_minimum_comes_from_the_page_and_is_said_on_the_card(self):
        w = World([card(1, "המחתרת פתח תקווה", "₪10 משלוח")],
                  {"1": own_page("המחתרת פתח תקווה", "פתח תקווה", {"שניצלים": [("שניצל בבגט", 35)]}, fee="10", minimum="50")})
        os.environ["FOOD_STORE_MISHLOHA"] = "1"
        first = search("שניצל בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        live.reset(per_minute=60)                                     # only food.db can answer now
        stored = search("שניצל בפתח תקווה", fetch=w.fetch, menu_loader=no_network, con=self.con)["results"][0]
        for r in (first, stored):
            self.assertEqual((r["min_order"], r["below_minimum"], r["min_note"]), (50.0, True, "מתחת למינימום ההזמנה (₪50)"))
        self.assertTrue(stored["freshness"].startswith("עודכן ב-"))
        self.assertEqual(len(w.own_reads()), 1)                       # the second search cost no page read

    def test_second_search_is_served_from_cache(self):
        self.run_search("פיצה משפחתית בפתח תקווה")
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        self.assertEqual((len(self.w.urls), out["count"]), (5, 3))    # 1 listing + 4 restaurant pages, once

    def test_cache_expires(self):
        self.run_search("פיצה בפתח תקווה", now=1000.0)
        self.run_search("פיצה בפתח תקווה", now=1000.0 + config.LIVE_CACHE_SECONDS + 1)
        self.assertEqual(len(self.w.urls), 10)
        self.assertLessEqual(len(live._cache), 5)                     # expired answers are dropped, not kept

    def test_kosher_and_budget(self):
        out = self.run_search("פיצה משפחתית כשרה בפתח תקווה עד 79 שקל")
        self.assertEqual([r["restaurant"][:6] for r in out["results"]], ["פיצה א", "פיצה ג"])

    def test_no_city_asks_nobody(self):
        out = search("פיצה משפחתית", fetch=no_network, menu_loader=no_network, con=self.con)
        self.assertEqual((out["count"], out["live"]), (0, "skipped"))
        self.assertTrue(any("עיר" in n for n in out["notes"]))

    def test_street_is_not_sent(self):
        out = self.run_search("פיצה משפחתית לרחוב הרצל 5 בפתח תקווה")
        self.assertTrue(any("לא נשלח" in n for n in out["notes"]))
        self.assertFalse(any("הרצל" in u.replace("%", "") for u in self.w.urls))

    def test_hard_cap_unpriced_go_last_and_are_marked(self):
        live.reset(per_minute=2)                                      # listing + one restaurant, then the cap
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        self.assertEqual(out["live"], "limited")
        priced = [r["price_missing"] for r in out["results"]]
        self.assertEqual(priced, sorted(priced))                      # every priced row before every unpriced one
        self.assertEqual(priced.count(False), 1)
        self.assertTrue(any("בלי מחיר" in n for n in out["notes"]))

    def test_catalogue_server_is_the_fallback_for_the_menu(self):
        w = World([card(1, "פיצה א פתח תקווה", "₪10 משלוח")], {}, {"1": ({"address": "הרצל 1"}, [{"name": "פיצה משפחתית", "price": 60.0, "category": "פיצות"}])})
        r = search("פיצה משפחתית בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((r["dish_price"], w.menu_calls, r["source_label"]), (60.0, ["1"], "משלוחה"))

    def test_off_switch(self):
        os.environ["FOOD_LIVE_MISHLOHA"] = "0"
        self.addCleanup(os.environ.pop, "FOOD_LIVE_MISHLOHA", None)
        out = search("פיצה בפתח תקווה", fetch=no_network, menu_loader=no_network, con=self.con)
        self.assertEqual((out["live"], out["count"]), ("off", 0))

    def test_refusal_is_not_retried_around(self):
        def refused(url):
            raise http.Refused("403")
        out = search("פיצה בפתח תקווה", fetch=refused, menu_loader=no_network, con=self.con)
        self.assertEqual((out["live"], out["count"]), ("refused", 0))

    def test_chain_reads_one_branch_only(self):
        urls = []

        def fetch(url):
            urls.append(url)
            return fixture("whitelabel_branches.html") if "branchespage" in url else fixture("whitelabel_branch.html")
        out = search("המבורגר בברגר קינג אשדוד", fetch=fetch, menu_loader=no_network, con=self.con)
        self.assertEqual(len(urls), 2)
        r = out["results"][0]
        self.assertEqual((r["source"], r["delivery_fee"], r["min_order"], r["total"]), ("whitelabel", 15.0, 55.0, r["dish_price"] + 15.0))

    def test_later_mode_prices_fast_then_learns_the_real_terms(self):
        from food import search as S
        config.TERMS_MODE = "later"
        self.addCleanup(setattr, config, "TERMS_MODE", "now")
        del S._pending[:]
        os.environ["FOOD_STORE_MISHLOHA"] = "1"
        w = World([card(1, "פאפא גונס חיפה", "₪70 מינ'", "משלוח חינם")],
                  {"1": own_page("פאפא גונס חיפה", "חיפה", {"פיצות": [("פיצה משפחתית", 70)]}, fee="18", minimum="75", minutes="30-55")},
                  {"1": ({}, [{"name": "פיצה משפחתית", "price": 70.0, "category": "פיצות"}])})
        first = search("פיצה משפחתית בחיפה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((first["dish_price"], first["delivery_fee"], first["total"]), (70.0, None, None))   # priced, never a false 0
        self.assertEqual(w.own_reads(), [])                              # the slow page was not read inside the search
        self.assertEqual(S.drain(w.fetch, self.con), 1)                  # ... it is read afterwards
        second = search("פיצה משפחתית בחיפה", fetch=w.fetch, menu_loader=w.menu, con=self.con)["results"][0]
        self.assertEqual((second["delivery_fee"], second["min_order"], second["total"], second["time"]), (18.0, 75.0, 88.0, "30-55 דק'"))
        live.reset(per_minute=60)                                        # and it is kept in food.db
        third = search("פיצה משפחתית בחיפה", fetch=w.fetch, menu_loader=no_network, con=self.con)["results"][0]
        self.assertEqual((third["delivery_fee"], third["min_order"]), (18.0, 75.0))

    def test_photo_and_own_site_link(self):
        r = self.run_search("פיצה משפחתית בפתח תקווה")["results"][0]
        self.assertTrue(r["image"].startswith("https://files.example/"))
        self.assertEqual(r["source_label"], "אתר המסעדה")
        self.assertIn("order.plweb.online/wl/1", r["order_url"])
        self.assertEqual(r["hours"], ["Su 10:00-22:00"])


CLICKEAT_PAGE = u'''<script>
var all_cities = [{"id":1,"name":"אשדוד","min_order":null,"delivery_fee":25,"is_active":1},{"id":2,"name":"פתח תקוה","min_order":100,"delivery_fee":15,"is_active":1}];
var categories = [{"id":31,"name":"סושי","is_active":1}];
var products = [{"id":10,"name":"רול סלמון אבוקדו","price":38,"category_id":31,"description":"<p>8 יח'</p>","is_active":1,"gift_card_amount":0,"image":"uploads/a.png"},
 {"id":11,"name":"גיפט קארד 350","price":350,"category_id":31,"description":"","is_active":1,"gift_card_amount":350}];
</script>'''


class StoredAndIndex(unittest.TestCase):
    def setUp(self):
        live.reset(per_minute=60)
        self.con = db.connect(os.path.join(tempfile.mkdtemp(), "t.db"))
        self.addCleanup(self.con.close)
        self.w = World(PIZZA.cards, PIZZA.pages)

    def test_clickeat_parse(self):
        data = clickeat.parse_menu_page(CLICKEAT_PAGE)
        self.assertEqual([p["name"] for p in data["products"]], ["רול סלמון אבוקדו"])
        self.assertEqual(data["cities"][1], {"city": "פתח תקווה", "fee": 15, "min_order": 100})

    def test_ingest_stores_and_rewrites_only_on_change(self):
        first = ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        again = ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        self.assertEqual((first["changed"], again["changed"]), (1, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM dishes").fetchone()[0], 1)
        self.assertTrue(self.con.execute("SELECT image FROM dishes").fetchone()[0].startswith("https://delivery.oshioshi.co.il/uploads/"))

    def test_only_allowed_sources_can_be_stored(self):
        with self.assertRaises(ValueError):
            db.save_catalogue(self.con, {"id": "wolt:1", "source": "wolt", "name": "x"}, [], [])

    def test_one_catalogue_stored_chain_and_live_together(self):
        ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        w = World([card(9, "סושי ט פתח תקווה")], {"9": own_page("סושי ט פתח תקווה", "פתח תקווה", {"סושי": [("רול טונה", 30)]}, fee="10")})
        out = search("סושי בפתח תקווה", fetch=w.fetch, menu_loader=w.menu, con=self.con)
        self.assertEqual([(r["restaurant"], r["total"]) for r in out["results"]], [("סושי ט פתח תקווה", 40.0), ("אושי אושי", 53.0)])
        chain = out["results"][1]
        self.assertTrue(chain["freshness"].startswith("עודכן ב-"))
        self.assertEqual((chain["min_order"], chain["min_note"], chain["source_label"]), (100.0, "מתחת למינימום ההזמנה (₪100)", "אתר הרשת"))

    def test_mishloha_menus_are_kept_and_reused_without_a_request(self):
        search("פיצה בפתח תקווה", fetch=self.w.fetch, menu_loader=self.w.menu, con=self.con)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM restaurants WHERE source='mishloha'").fetchone()[0], 4)
        live.reset(per_minute=60)
        before = len(self.w.own_reads())
        out = search("פיצה משפחתית בפתח תקווה", fetch=self.w.fetch, menu_loader=no_network, con=self.con)
        self.assertEqual(len(self.w.own_reads()), before)
        self.assertEqual([(r["restaurant"][:6], r["total"]) for r in out["results"]], [("פיצה א", 78.0), ("פיצה ב", 80.0), ("פיצה ג", None)])

    def test_mishloha_ingest_is_gentle(self):
        a = ingest.run_mishloha(self.con, ["פתח תקווה"], ["פיצה"], max_menus=3, pause=0, fetch=self.w.fetch, menu_loader=self.w.menu)
        b = ingest.run_mishloha(self.con, ["פתח תקווה"], ["פיצה"], max_menus=3, pause=0, fetch=self.w.fetch, menu_loader=self.w.menu)
        self.assertEqual((a["menus_read"], b["menus_read"], b["fresh"]), (3, 1, 3))      # batch cap, then only the missing one

        def refused(u):
            raise http.Refused("403")
        c = ingest.run_mishloha(self.con, ["תל אביב", "חיפה"], ["פיצה"], pause=0, fetch=refused, menu_loader=no_network)
        self.assertEqual((c["refused"], c["city_pages"]), (1, 0))

    def test_index_mode_holds_no_prices_and_answers_with_links(self):
        os.environ["FOOD_STORE_MISHLOHA"] = "0"
        self.addCleanup(os.environ.pop, "FOOD_STORE_MISHLOHA", None)
        search("פיצה בפתח תקווה", fetch=self.w.fetch, menu_loader=self.w.menu, con=self.con, now=1000.0)
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(directory)")]
        self.assertEqual(cols, ["source", "source_id", "city", "cuisine", "name", "kosher", "kosher_label", "link", "seen_at"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM dishes").fetchone()[0], 0)

        def down(url):
            raise IOError("down")
        out = search("פיצה בפתח תקווה", fetch=down, menu_loader=no_network, con=self.con, now=1000.0 + 3600)
        self.assertEqual(out["count"], 4)
        self.assertTrue(all(r["price_missing"] and r["delivery_fee"] is None and r["order_url"] for r in out["results"]))


class Limits(unittest.TestCase):
    def test_rate_limit(self):
        rl = http.RateLimit(2)
        self.assertEqual([rl.try_acquire(100), rl.try_acquire(101), rl.try_acquire(102), rl.try_acquire(161)], [True, True, False, True])

    def test_defaults_match_what_we_tell_the_provider(self):
        self.assertLessEqual(config.LIVE_PER_MINUTE, 60)
        self.assertLessEqual(config.LIVE_CACHE_SECONDS, 900)

    def test_client_name_is_generic(self):
        self.assertNotIn("@", config.USER_AGENT)



class RecordedSmoke(unittest.TestCase):
    """The answer of one real search, saved by `python -m food.smoke ... --record`."""

    def test_recorded_answer_shape(self):
        path = os.path.join(FIX, "smoke_search.json")
        if not os.path.exists(path):
            self.skipTest("no recorded smoke search")
        out = json.loads(fixture("smoke_search.json"))
        self.assertTrue(out["count"] >= 1 and out["query"]["city"])
        totals = [r["total"] for r in out["results"] if r["total"] is not None]
        self.assertEqual(totals, sorted(totals))
        for r in out["results"]:
            self.assertTrue(r["order_url"].startswith("https://"))
            self.assertIn("utm_source=actolyx", r["order_url"])


if __name__ == "__main__":
    unittest.main()
