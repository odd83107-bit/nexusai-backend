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

    def test_mcp_error_is_none(self):
        self.assertIsNone(mishloha.parse_mcp('data: {"result":{"content":[{"type":"text","text":"Error: x"}],"isError":true}}'))

    def test_whitelabel_branch(self):
        rest, dishes = whitelabel.parse_branch(fixture("whitelabel_branch.html"), "https://order.burgerking.co.il/wl/2086")
        self.assertEqual((rest["name"], rest["city"], rest["chain"], rest["kosher"]),
                         ("ברגר קינג עזריאלי תל אביב", "תל אביב", "ברגר קינג", 1))
        self.assertIn("Su 11:00-21:00", rest["hours"])
        self.assertIn("utm_source=actolyx", rest["order_url"])
        self.assertTrue(dishes and dishes[0]["price"] > 0)
        self.assertEqual(whitelabel.parse_fees(fixture("whitelabel_branch.html")), (15.0, 55.0))

    def test_whitelabel_branches(self):
        branches = whitelabel.parse_branches(fixture("whitelabel_branches.html"))
        self.assertGreaterEqual(len(branches), 4)
        self.assertEqual(whitelabel.pick_branch(branches, "אשדוד")["name"], "ברגר קינג אשדוד")
        self.assertTrue(whitelabel.pick_branch(branches, "אשדוד", pickup=True)["takeaway"])
        self.assertIsNone(whitelabel.pick_branch(branches, "אילת"))
        self.assertEqual(whitelabel.find_chain("בורגר קינג באשדוד")[0], "ברגר קינג")


MENUS = {
    "1": ({"address": "הרצל 1"}, [{"name": "פיצה משפחתית", "price": 60.0, "category": "פיצות"},
                                   {"name": "פיצה אישית", "price": 30.0, "category": "פיצות"},
                                   {"name": "קולה", "price": 8.0, "category": "שתייה"}]),
    "2": ({"address": "הרצל 2"}, [{"name": "פיצה משפחתית מרגריטה", "price": 68.0, "category": "פיצות"}]),
    "3": ({"address": "הרצל 3"}, [{"name": "מגש פיצה משפחתית", "price": 50.0, "category": "פיצות"}]),
    "4": ({"address": "הרצל 4"}, [{"name": "סלט יווני", "price": 40.0, "category": "סלטים"}]),
}
CITY = ('<a href="/r/1/פיצה-א">x</a><p>פיצה א</p><p>כשר רבנות</p><p>₪80 מינ\'</p><p>₪12 משלוח</p><a class="g"></a>'
        '<a href="/r/2/פיצה-ב">x</a><p>פיצה ב</p><p>משלוח חינם</p><a class="g"></a>'
        '<a href="/r/3/פיצה-ג">x</a><p>פיצה ג</p><p>כשר מהדרין</p><a class="g"></a>'
        '<a href="/r/4/סלטים-ד">x</a><p>סלטים ד</p><p>₪5 משלוח</p><a class="g"></a>')


class LiveSearch(unittest.TestCase):
    def setUp(self):
        live.reset(per_minute=20)
        self.pages, self.menus = [], []
        self.con = db.connect(os.path.join(tempfile.mkdtemp(), "t.db"))

    def tearDown(self):
        self.con.close()

    def fetch(self, url):
        self.pages.append(url)
        return CITY

    def menu(self, rid):
        self.menus.append(rid)
        return MENUS[rid]

    def run_search(self, text, **kw):
        return search(text, fetch=self.fetch, menu_loader=self.menu, con=self.con, **kw)

    def test_sorted_by_total_with_delivery(self):
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        self.assertEqual([r["restaurant"] for r in out["results"]], ["פיצה ב", "פיצה א", "פיצה ג"])   # no pizza at ד
        self.assertEqual([r["total"] for r in out["results"]], [68.0, 72.0, None])
        self.assertTrue(out["results"][1]["below_minimum"])
        self.assertEqual(out["results"][0]["checked_minutes_ago"], 0)
        self.assertIn("utm_source=actolyx", out["results"][0]["order_url"])
        self.assertTrue(any("לפי העיר" in n for n in out["notes"]))
        self.assertEqual((out["live"], len(self.pages), len(self.menus)), ("live", 1, 4))

    def test_second_search_is_served_from_cache(self):
        self.run_search("פיצה משפחתית בפתח תקווה")
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        self.assertEqual((len(self.pages), len(self.menus), out["count"]), (1, 4, 3))
        self.assertEqual(live.stats["asked"], 5)

    def test_cache_expires(self):
        self.run_search("פיצה בפתח תקווה", now=1000.0)
        self.run_search("פיצה בפתח תקווה", now=1000.0 + config.LIVE_CACHE_SECONDS + 1)
        self.assertEqual(len(self.pages), 2)
        self.assertLessEqual(len(live._cache), 5)                 # expired answers are dropped, not kept

    def test_kosher_and_budget(self):
        out = self.run_search("פיצה משפחתית כשרה בפתח תקווה עד 75 שקל")
        self.assertEqual([r["restaurant"] for r in out["results"]], ["פיצה א", "פיצה ג"])

    def test_no_city_asks_nobody(self):
        out = search("פיצה משפחתית", fetch=no_network, menu_loader=no_network, con=self.con)
        self.assertEqual((out["count"], out["live"]), (0, "skipped"))
        self.assertTrue(any("עיר" in n for n in out["notes"]))

    def test_street_is_not_sent(self):
        out = self.run_search("פיצה משפחתית לרחוב הרצל 5 בפתח תקווה")
        self.assertTrue(any("לא נשלח" in n for n in out["notes"]))
        self.assertFalse(any("הרצל" in u.replace("%", "") for u in self.pages))

    def test_hard_cap_degrades_honestly(self):
        live.reset(per_minute=2)                                  # city page + one menu, then the cap
        out = self.run_search("פיצה משפחתית בפתח תקווה")
        self.assertEqual((len(self.pages), len(self.menus)), (1, 1))
        self.assertEqual(out["live"], "limited")
        self.assertEqual(out["results"][0]["restaurant"], "פיצה ב")
        self.assertTrue(all(r["dish_price"] is None for r in out["results"][1:]))
        self.assertTrue(any("לא נבדק כרגע" in n for n in out["notes"]))

    def test_off_switch(self):
        os.environ["FOOD_LIVE_MISHLOHA"] = "0"
        try:
            out = search("פיצה בפתח תקווה", fetch=no_network, menu_loader=no_network, con=self.con)
        finally:
            del os.environ["FOOD_LIVE_MISHLOHA"]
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
        self.assertTrue(urls[1].startswith("https://order.burgerking.co.il/wl/"))
        self.assertTrue(out["count"] >= 1)
        r = out["results"][0]
        self.assertEqual((r["source"], r["delivery_fee"], r["min_order"]), ("whitelabel", 15.0, 55.0))
        self.assertEqual(r["total"], r["dish_price"] + 15.0)


class Limits(unittest.TestCase):
    def test_rate_limit(self):
        rl = http.RateLimit(2)
        self.assertEqual([rl.try_acquire(100), rl.try_acquire(101), rl.try_acquire(102), rl.try_acquire(161)], [True, True, False, True])

    def test_defaults_match_what_we_tell_the_provider(self):
        self.assertLessEqual(config.LIVE_PER_MINUTE, 60)
        self.assertLessEqual(config.LIVE_CACHE_SECONDS, 900)

    def test_client_name_is_generic(self):
        self.assertNotIn("@", config.USER_AGENT)



CLICKEAT_PAGE = u'''<script>
var all_cities = [{"id":1,"name":"אשדוד","min_order":null,"delivery_fee":25,"is_active":1},{"id":2,"name":"פתח תקוה","min_order":100,"delivery_fee":15,"is_active":1}];
var categories = [{"id":31,"name":"סושי","is_active":1}];
var products = [{"id":10,"name":"רול סלמון אבוקדו","price":38,"category_id":31,"description":"<p>8 יח'</p>","is_active":1,"gift_card_amount":0},
 {"id":11,"name":"גיפט קארד 350","price":350,"category_id":31,"description":"","is_active":1,"gift_card_amount":350}];
</script>'''


class StoredAndIndex(unittest.TestCase):
    def setUp(self):
        live.reset(per_minute=20)
        self.con = db.connect(os.path.join(tempfile.mkdtemp(), "t.db"))

    def tearDown(self):
        self.con.close()

    def test_clickeat_parse(self):
        data = clickeat.parse_menu_page(CLICKEAT_PAGE)
        self.assertEqual([p["name"] for p in data["products"]], ["רול סלמון אבוקדו"])
        self.assertEqual(data["cities"][1], {"city": "פתח תקווה", "fee": 15, "min_order": 100})

    def test_ingest_stores_and_rewrites_only_on_change(self):
        first = ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        again = ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        self.assertEqual((first["changed"], again["changed"]), (1, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM dishes").fetchone()[0], 1)

    def test_only_allowed_sources_can_be_stored(self):
        with self.assertRaises(ValueError):
            db.save_catalogue(self.con, {"id": "wolt:1", "source": "wolt", "name": "x"}, [], [])

    def test_one_catalogue_stored_and_live_together(self):
        ingest.run(self.con, pause=0, fetch=lambda u: CLICKEAT_PAGE)
        city = '<a href="/r/9/סושי-ט">x</a><p>סושי ט</p><p>₪10 משלוח</p><a class="g"></a>'
        out = search("סושי בפתח תקווה", fetch=lambda u: city, con=self.con, now=2000000000.0,
                     menu_loader=lambda rid: ({}, [{"name": "רול טונה", "price": 30.0, "category": "סושי"}]))
        self.assertEqual([(r["restaurant"], r["total"]) for r in out["results"]], [("סושי ט", 40.0), ("אושי אושי", 53.0)])
        self.assertEqual(out["results"][0]["freshness"], "נבדק עכשיו")
        self.assertEqual(out["results"][1]["source_label"], "אתר הרשת")
        self.assertTrue(out["results"][1]["freshness"].startswith("עודכן ב-"))
        self.assertTrue(out["results"][1]["below_minimum"])

    def test_mishloha_index_holds_no_prices_and_no_dishes(self):
        os.environ["FOOD_STORE_MISHLOHA"] = "0"
        self.addCleanup(os.environ.pop, "FOOD_STORE_MISHLOHA", None)
        search("פיצה בפתח תקווה", fetch=lambda u: CITY, menu_loader=lambda rid: MENUS[rid], con=self.con)
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(directory)")]
        self.assertEqual(cols, ["source", "source_id", "city", "cuisine", "name", "kosher", "kosher_label", "link", "seen_at"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM directory").fetchone()[0], 4)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM dishes").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0], 0)

    def test_mishloha_menus_are_kept_and_reused_without_a_request(self):
        menus = []

        def menu(rid):
            menus.append(rid)
            return MENUS[rid]
        search("פיצה בפתח תקווה", fetch=lambda u: CITY, menu_loader=menu, con=self.con, now=1000.0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM restaurants WHERE source='mishloha'").fetchone()[0], 4)
        live.reset(per_minute=20)                                  # the short cache is gone: only food.db can answer
        out = search("פיצה משפחתית בפתח תקווה", fetch=lambda u: CITY, menu_loader=no_network, con=self.con)
        self.assertEqual(len(menus), 4)
        self.assertEqual([r["restaurant"] for r in out["results"]], ["פיצה ב", "פיצה א", "פיצה ג"])
        self.assertTrue(out["results"][0]["freshness"].startswith("עודכן ב-"))

    def test_mishloha_ingest_is_gentle(self):
        calls = []

        def menu(rid):
            calls.append(rid)
            return MENUS[rid]
        a = ingest.run_mishloha(self.con, ["פתח תקווה"], ["פיצה"], max_menus=3, pause=0, fetch=lambda u: CITY, menu_loader=menu)
        b = ingest.run_mishloha(self.con, ["פתח תקווה"], ["פיצה"], max_menus=3, pause=0, fetch=lambda u: CITY, menu_loader=menu)
        self.assertEqual((a["menus_read"], b["menus_read"], b["fresh"]), (3, 1, 3))      # batch cap, then only the missing one

        def refused(u):
            raise http.Refused("403")
        c = ingest.run_mishloha(self.con, ["תל אביב", "חיפה"], ["פיצה"], pause=0, fetch=refused, menu_loader=no_network)
        self.assertEqual((c["refused"], c["city_pages"]), (1, 0))

    def test_index_answers_with_links_when_provider_is_unreachable(self):
        os.environ["FOOD_STORE_MISHLOHA"] = "0"
        self.addCleanup(os.environ.pop, "FOOD_STORE_MISHLOHA", None)
        search("פיצה בפתח תקווה", fetch=lambda u: CITY, menu_loader=lambda rid: MENUS[rid], con=self.con, now=1000.0)

        def down(url):
            raise IOError("down")
        out = search("פיצה בפתח תקווה", fetch=down, menu_loader=no_network, con=self.con, now=1000.0 + 3600)
        self.assertEqual(out["count"], 4)
        self.assertTrue(all(r["dish_price"] is None and r["delivery_fee"] is None and r["order_url"] for r in out["results"]))
        self.assertTrue(any("קישור בלבד" in n for n in out["notes"]))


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
