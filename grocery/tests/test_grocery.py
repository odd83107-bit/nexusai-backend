"""python -m unittest grocery.tests.test_grocery   (or: python tests/test_grocery.py)"""
from __future__ import annotations
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import basket, fixture  # noqa: E402

# line -> (substring that must be in the FIRST matched product name, qty, qty_unit)
LINES = [
 ("חלב 3%", "חלב", 1, "unit"), ("חלב תנובה 3%", "תנובה 3%", 1, "unit"), ("2 חלב 3%", "חלב", 2, "unit"), ("חלב 1%", "1%", 1, "unit"),
 ("חלב טרה", "טרה", 1, "unit"), ("חלב שופרסל 3%", "שופרסל", 1, "unit"), ("חלב 3% ליטר", "חלב", 1, "unit"), ("3 חלב טרה 3%", "טרה", 3, "unit"),
 ("לחם אחיד", "אחיד", 1, "unit"), ("לחם אחיד פרוס", "אחיד", 1, "unit"), ("2 לחם אחיד", "אחיד", 2, "unit"), ("לחם קמח מלא", "מלא", 1, "unit"),
 ("12 ביצים L", "L תבנית 12", 1, "unit"), ("ביצים L 12", "L תבנית 12", 1, "unit"), ("ביצים M", "M", 1, "unit"), ("18 ביצים L", "18", 1, "unit"),
 ("2 ביצים L 12", "L תבנית 12", 2, "unit"), ("ביצים", "ביצים", 1, "unit"), ("ביצה L", "ביצים L", 1, "unit"), ("12 ביצים M", "M תבנית 12", 1, "unit"),
 ("קוטג'", "קוטג", 1, "unit"), ("קוטג תנובה", "תנובה", 1, "unit"), ("2 קוטג' שטראוס", "שטראוס", 2, "unit"), ("קוטג 250 גרם", "קוטג", 1, "unit"),
 ("קפה נמס עלית", "עלית", 1, "unit"), ("קפה נמס עלית 200 גרם", "200 גרם", 1, "unit"), ("קפה נמס עלית 100 גרם", "100 גרם", 1, "unit"), ("קפה נמס עלית 50 גרם", "50 גרם", 1, "unit"),
 ("נס קפה גולד", "נסקפה", 1, "unit"), ("קפה טחון עלית", "טחון", 1, "unit"), ("קפה נמס", "נמס", 1, "unit"), ("2 קפה נמס עלית", "עלית", 2, "unit"),
 ("עגבניות קילו", "עגבניה", 1, "kg"), ("2 קילו עגבניות", "עגבניה", 2, "kg"), ("חצי קילו עגבניות", "עגבניה", 0.5, "kg"), ("עגבניות 1.5 ק\"ג", "עגבניה", 1.5, "kg"),
 ("קילו מלפפונים", "מלפפון", 1, "kg"), ("מלפפון 2 קילו", "מלפפון", 2, "kg"), ("חזה עוף קילו וחצי", "חזה עוף", 1.5, "kg"), ("בננות קילו", "בננה", 1, "kg"),
 ("אורז בסמטי", "בסמטי", 1, "unit"), ("אורז פרסי", "פרסי", 1, "unit"), ("אורז סוגת", "סוגת", 1, "unit"), ("3 אורז אוסם", "אוסם", 3, "unit"),
 ("שמן זית", "שמן זית", 1, "unit"), ("שמן זית 750 מל", "שמן זית", 1, "unit"), ("סוכר", "סוכר", 1, "unit"), ("סוכר 1 קילו", "סוכר", 1, "kg"),
 ("מים נביעות", "נביעות", 1, "unit"), ("מים מינרלים 1.5 ליטר", "מים מינרלים", 1, "unit"), ("קולה", "קולה", 1, "unit"), ("6 קוקה קולה", "קולה", 6, "unit"),
 ("נייר טואלט", "נייר טואלט", 1, "unit"), ("טואלט לילי", "לילי", 1, "unit"), ("שוקולד עלית", "שוקולד", 1, "unit"), ("טונה סטארקיסט", "טונה", 1, "unit"),
 ("פסטה אסם", "פסטה", 1, "unit"), ("ספגטי", "ספגטי", 1, "unit"), ("קמח", "קמח", 1, "unit"), ("יוגורט דנונה", "יוגורט", 1, "unit"),
]


class TestResolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fixture.build()
        cls.cat = basket.Catalog(cls.db)
        cls.avail = {r[0]: r[1] for r in cls.db.execute("SELECT item_id,COUNT(*) FROM prices GROUP BY 1")}

    def test_60_lines(self):
        self.assertGreaterEqual(len(LINES), 60)
        bad = []
        for raw, sub, qty, unit in LINES:
            ln = basket.parse_line(raw)
            r = basket.resolve_line(self.cat, ln, self.avail)
            names = [p["name"] for p in r["set"]]
            ok = r["status"] == "ok" and names and all(abs(ln["qty"] - qty) < 1e-9 for _ in [0]) and ln["qty_unit"] == unit \
                and sub.replace("'", "") in names[0].replace("'", "")
            if not ok:
                bad.append((raw, ln["qty"], ln["qty_unit"], names[:2]))
        self.assertEqual(bad, [], "\n".join(map(str, bad)))

    def test_typo_and_plural(self):
        for raw, sub in (("עגבניות", "עגבניה"), ("עגבנייות קילו", "עגבניה"), ("קוטז'", "קוטג"), ("חלב תנובא 3%", "תנובה")):
            r = basket.resolve_line(self.cat, basket.parse_line(raw), self.avail)
            self.assertTrue(r["set"] and any(sub in p["name"] for p in r["set"][:3]), raw)

    def test_unknown_item_is_missing_not_guessed(self):
        r = basket.resolve_line(self.cat, basket.parse_line("רכב חשמלי"), self.avail)
        self.assertEqual(r["status"], "missing")

    def test_split_lines(self):
        self.assertEqual(basket.split_lines("חלב 3%, לחם אחיד, 12 ביצים L\nקוטג'; עגבניות קילו"),
                         ["חלב 3%", "לחם אחיד", "12 ביצים L", "קוטג'", "עגבניות קילו"])

    def test_clarifying_question_only_when_ambiguous(self):
        r = basket.resolve_line(self.cat, basket.parse_line("קפה"), self.avail)
        self.assertIsNotNone(r["question"])
        r = basket.resolve_line(self.cat, basket.parse_line("קפה נמס עלית 200 גרם"), self.avail)
        self.assertIsNone(r["question"])


class TestDefaults(unittest.TestCase):
    """bare staple words mean the usual product (owner's browser tester, 11.12)"""
    @classmethod
    def setUpClass(cls):
        cls.db = fixture.build(); cls.cat = basket.Catalog(cls.db)
        cls.avail = {r[0]: r[1] for r in cls.db.execute("SELECT item_id,COUNT(*) FROM prices GROUP BY 1")}

    def top(self, raw):
        ln = basket.parse_line(raw)
        r = basket.resolve_line(self.cat, ln, self.avail)
        return [p["name"] for p in r["set"]], ln

    def test_bread_is_not_breadcrumbs(self):
        names, _ = self.top("לחם")
        self.assertTrue(all("פירורי" not in n for n in names)); self.assertIn("אחיד", names[0])

    def test_12_eggs_is_a_tray_of_L(self):
        names, _ = self.top("12 ביצים")
        self.assertEqual(names[0], "ביצים L תבנית 12 יחידות"); self.assertTrue(all("פורס" not in n for n in names))

    def test_tomatoes_are_fresh_by_the_kilo(self):
        names, ln = self.top("עגבניות")
        self.assertEqual(names, ["עגבניה"]); self.assertEqual(ln["qty_unit"], "kg")

    def test_cottage_default_5_percent_and_milk_3(self):
        self.assertIn("5%", self.top("קוטג'")[0][0]); self.assertIn("3%", self.top("חלב")[0][0])
        self.assertIn("שטראוס", " ".join(self.top("קוטג' שטראוס")[0]))        # explicit brand still wins

    def test_explicit_wins_over_default(self):
        self.assertIn("M", self.top("12 ביצים M")[0][0]); self.assertIn("1%", self.top("חלב 1%")[0][0])


class TestPromos(unittest.TestCase):
    P = lambda self, **k: dict(dict(min_qty=1, price=None, rate=None, reward=1, gift=0, club=0, coupon=0, min_purchase=None, days="", hours="", desc="x"), **k)

    def test_bundle(self):
        pr = self.P(min_qty=2, price=8.0)
        self.assertEqual(basket.promo_total(1, 5.0, [pr])[0], 5.0)
        self.assertEqual(basket.promo_total(2, 5.0, [pr])[0], 8.0)
        self.assertEqual(basket.promo_total(3, 5.0, [pr])[0], 13.0)
        self.assertEqual(basket.promo_total(5, 5.0, [pr])[0], 21.0)

    def test_percent(self):
        pr = self.P(min_qty=2, rate=50)
        self.assertEqual(basket.promo_total(3, 10.0, [pr])[0], 20.0)

    def test_club_coupon_gift_not_headline(self):
        for k in (dict(club=1), dict(coupon=1), dict(gift=1)):
            tot, p = basket.promo_total(2, 5.0, [self.P(min_qty=2, price=6.0, **k)])
            self.assertEqual((tot, p), (10.0, None))
        tot, p = basket.promo_total(2, 5.0, [self.P(min_qty=2, price=6.0, club=1)], include_club=True)
        self.assertEqual(tot, 6.0)

    def test_bogus_promo_dearer_than_shelf_ignored(self):
        self.assertEqual(basket.promo_total(2, 5.0, [self.P(min_qty=2, price=11.0)])[0], 10.0)

    def test_best_of_several(self):
        a, b = self.P(min_qty=2, price=9.0), self.P(min_qty=3, price=10.0)
        self.assertEqual(basket.promo_total(3, 5.0, [a, b])[0], 10.0)

    def test_xml_loader(self):
        import ingest, sqlite3
        db = ingest.open_db(":memory:")
        db.execute("INSERT INTO items(id,key,barcode,name) VALUES(1,'7290000000001','7290000000001','x')")
        xml = ("<Root><Promotions><Promotion><PromotionID>9</PromotionID><PromotionDescription>2 ב 8</PromotionDescription>"
               "<PromotionStartDateTime>2026-12-01T00:00:00</PromotionStartDateTime><PromotionEndDateTime>2026-12-31T23:59:00</PromotionEndDateTime>"
               "<ClubID>5</ClubID><Groups><Group><GroupID>1</GroupID><PromotionItems><PromotionItem><ItemCode>7290000000001</ItemCode>"
               "<ItemType>1</ItemType><MinQty>2</MinQty><DiscountedPrice>8.00</DiscountedPrice></PromotionItem></PromotionItems></Group></Groups>"
               "</Promotion></Promotions></Root>").encode()
        cache = ingest.ItemCache(db)
        self.assertEqual(ingest.load_promos(db, cache, xml, "1", 1), 1)
        self.assertEqual(db.execute("SELECT club_only,description FROM promos").fetchone(), (1, "2 ב 8"))
        self.assertEqual(db.execute("SELECT min_qty,price FROM promo_items").fetchone(), (2.0, 8.0))


class TestRanking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fixture.build()
        cls.cat = basket.Catalog(cls.db)

    def run_basket(self, text, city="תל אביב - יפו", radius=15):
        return basket.compare(self.db, self.cat, text, city, radius, now=fixture.NOW, geo=fixture.GEO)

    def test_order_and_totals(self):
        r = self.run_basket("חלב טרה 3%\nלחם אחיד\nקוטג שטראוס")
        base = 6.5 + 7.5 + 5.5
        tot = {b["branch"]: b["total"] for b in r["branches"]}
        self.assertAlmostEqual(tot["ב רמת גן"], round(6.5 * .95, 2) + round(7.5 * .95, 2) + round(5.5 * .95, 2), 2)
        self.assertAlmostEqual(tot["א תל אביב"], base, 2)
        self.assertEqual(r["branches"][0]["branch"], "ב רמת גן")
        self.assertEqual([b["branch"] for b in r["branches"]][-1], "ג תל אביב")
        self.assertNotIn("ג חיפה", [b["branch"] for b in r["branches"]])      # outside 15 km

    def test_radius_and_distance(self):
        r = self.run_basket("חלב טרה 3%", radius=2)
        self.assertEqual({b["branch"] for b in r["branches"]}, {"א תל אביב", "ג תל אביב"})
        r = self.run_basket("חלב טרה 3%", radius=500)
        self.assertEqual(len(r["branches"]), 5)

    def test_missing_item_is_reported_and_ranked_after_complete(self):
        r = self.run_basket("חלב טרה 3%\n12 ביצים L")
        b3 = [b for b in r["branches"] if b["branch"] == "ב רמת גן"][0]
        self.assertEqual(b3["missing"], ["12 ביצים L"])
        self.assertEqual([i for i in b3["items"] if not i["found"]][0]["text"], "לא נמצא בסניף הזה")
        self.assertEqual(r["branches"][-1]["branch"], "ב רמת גן")      # incomplete after complete ones? it is the only incomplete
        self.assertGreater(b3["estimated_total"], b3["total"])

    def test_savings(self):
        r = self.run_basket("חלב טרה 3%\nלחם אחיד")
        tots = [b["estimated_total"] for b in r["branches"]]
        top = r["branches"][0]
        self.assertAlmostEqual(top["saving_vs_dearest"], round(max(tots) - min(tots), 2), 2)
        self.assertAlmostEqual(top["saving_vs_average"], round(sum(tots) / len(tots) - top["estimated_total"], 2), 2)

    def test_weighted_kilo(self):
        r = self.run_basket("2 קילו עגבניות")
        a = [b for b in r["branches"] if b["branch"] == "א תל אביב"][0]
        self.assertAlmostEqual(a["total"], 15.8, 2)

    def test_promo_applied_and_club_separate(self):
        db = fixture.build()
        fixture.add_promo(db, 1, "p1", "7290000000002", "2 ב-11", 2, price=11.0)
        fixture.add_promo(db, 1, "p2", "7290000000002", "מועדון 2 ב-9", 2, price=9.0, club=1)
        cat = basket.Catalog(db)
        r = basket.compare(db, cat, "2 חלב טרה 3%", "תל אביב - יפו", 5, now=fixture.NOW, geo=fixture.GEO)
        a = [b for b in r["branches"] if b["branch"] == "א תל אביב"][0]
        self.assertEqual(a["total"], 11.0)                              # headline: public promo only
        it = a["items"][0]
        self.assertEqual(it["promo"]["saving"], 2.0)
        self.assertEqual(it["club_note"]["total_with_club"], 9.0)
        self.assertTrue(it["club_note"]["needs_club"])

    def test_expired_promo_ignored(self):
        db = fixture.build()
        fixture.add_promo(db, 1, "p1", "7290000000002", "פג", 1, price=1.0, end=fixture.NOW - 86400)
        r = basket.compare(db, basket.Catalog(db), "חלב טרה 3%", "תל אביב - יפו", 5, now=fixture.NOW, geo=fixture.GEO)
        self.assertEqual([b for b in r["branches"] if b["branch"] == "א תל אביב"][0]["total"], 6.5)

    def test_variants_and_freshness(self):
        r = self.run_basket("חלב תנובה 3%\nקפה נמס עלית 200 גרם\nלחם אחיד")
        self.assertIn("split_two", r["variants"])
        self.assertIn("cheaper_equivalents", r["variants"])
        self.assertGreater(r["variants"]["cheaper_equivalents"]["saving"], 0)
        self.assertTrue(r["prices_as_of"].startswith("מחירים מעודכנים ל-10.12.2026 04:30"))

    def test_unknown_location(self):
        with self.assertRaises(ValueError):
            self.run_basket("חלב", city="עיר שלא קיימת")

    def test_online_link(self):
        r = self.run_basket("חלב טרה 3%")
        self.assertEqual([b for b in r["branches"] if b["chain"] == "רשת א"][0]["order_online"], "https://a.example/online")


class TestImages(unittest.TestCase):
    def test_cache_lookup_and_basket_attaches_credit(self):
        import images, tempfile
        p = os.path.join(tempfile.mkdtemp(), "images.db")
        c = images.open_cache(p)
        c.execute("INSERT INTO images VALUES('7290000000002','https://img/x.jpg','https://img/t.jpg',1)")
        c.execute("INSERT INTO images VALUES('7290000000001',NULL,NULL,1)")      # asked, no picture
        c.commit(); c.close()
        got = images.lookup(p, ["7290000000002", "7290000000001", "123"])
        self.assertEqual(list(got), ["7290000000002"])
        self.assertIn("Open Food Facts", got["7290000000002"]["credit"])
        db = fixture.build()
        r = basket.compare(db, basket.Catalog(db), "חלב טרה 3%", "תל אביב - יפו", 5, now=fixture.NOW, geo=fixture.GEO, images=got)
        it = r["branches"][0]["items"][0]
        self.assertEqual(it["image"]["url"], "https://img/x.jpg")


class TestApi(unittest.TestCase):
    def test_endpoints(self):
        try:
            from fastapi.testclient import TestClient
            from fastapi import FastAPI
        except Exception:
            self.skipTest("fastapi/httpx not installed")
        import tempfile, router
        p = os.path.join(tempfile.mkdtemp(), "g.db")
        fixture.build(p).close()
        os.environ["GROCERY_DB"] = p
        basket.load_geo = lambda *a, **k: fixture.GEO
        app = FastAPI(); app.include_router(router.router)
        c = TestClient(app)
        self.assertTrue(c.get("/grocery/health").json()["ok"])
        self.assertEqual(len(c.get("/grocery/branches", params={"city": "רמת"}).json()), 2)
        r = c.post("/grocery/basket", json={"items": "חלב טרה 3%, לחם אחיד", "location": "רמת גן", "radius_km": 5})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.post("/grocery/basket", json={"items": "חלב", "location": "???"}).status_code, 400)



class TestOnline(unittest.TestCase):
    D = os.path.join(HERE, "data")

    def test_victory_cards(self):
        import online
        rows = online.parse_victory_listing(open(os.path.join(self.D, "victory_cards.txt"), encoding="utf-8").read())
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["barcode"], "7290117610404")
        self.assertGreater(rows[0]["price"], 0)
        self.assertTrue(rows[0]["image"].startswith("https://"))
        sale = online.parse_victory_listing(open(os.path.join(self.D, "victory_sale_card.txt"), encoding="utf-8").read())[0]
        self.assertIn("24.9", sale["sale"]); self.assertEqual(sale["sale_until"], "02/01/2027")

    def test_tivtaam_products(self):
        import online, json
        rows = online.parse_tivtaam(json.load(open(os.path.join(self.D, "tivtaam_products.json"), encoding="utf-8"))["products"])
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["price"] > 0 and r["name"] for r in rows))
        self.assertNotIn("{{", rows[0]["image"] or "")

    def test_offers_matching_is_strict(self):
        import online, tempfile
        p = os.path.join(tempfile.mkdtemp(), "online.db")
        d = online.open_db(p)
        d.execute("INSERT INTO online_chains VALUES('victory','ויקטורי אונליין','https://v/',0,250,'x','ויקטורי אונליין',1)")
        online._save(d, "victory", [
            dict(ext_id="1", name="חלב טרה 3% 1 ליטר", barcode=None, price=6.0, sale=None, sale_until=None, image="https://i/1.jpg", brand=None, in_stock=True, url="u1"),
            dict(ext_id="2", name="לחם אחיד פרוס 750 גרם", barcode="7290000000005", price=7.0, sale=None, sale_until=None, image=None, brand=None, in_stock=True, url="u2"),
            dict(ext_id="3", name="חלב תנובה 3% 1 ליטר", barcode=None, price=9.9, sale=None, sale_until=None, image=None, brand=None, in_stock=False, url="u3")])
        d.close()
        db = fixture.build(); cat = basket.Catalog(db)
        av = {r[0]: r[1] for r in db.execute("SELECT item_id,COUNT(*) FROM prices GROUP BY 1")}
        lines = [basket.parse_line(x) for x in ("חלב טרה 3%", "לחם אחיד", "אורז בסמטי", "חלב תנובה 3%")]
        res = [basket.resolve_line(cat, ln, av) for ln in lines]
        o = online.offers(p, res, lines, basket.tokens_of)[0]
        self.assertEqual([i["found"] for i in o["items"]], [True, True, False, False])     # out-of-stock and unknown are NOT guessed
        self.assertEqual(o["items"][0]["match"], "name"); self.assertEqual(o["items"][1]["match"], "barcode")
        self.assertEqual(o["items_total"], 13.0)
        self.assertEqual(o["grand_total"], 13.0); self.assertTrue(o["below_min_order"])
        self.assertEqual(o["missing"], ["אורז בסמטי", "חלב תנובה 3%"])



class TestIntent(unittest.TestCase):
    def test_lists(self):
        import intent
        for q in ("סל קניות חלב לחם ביצים", "סל קניות: חלב 3%, לחם אחיד", "חלב, לחם, ביצים", "חלב 3% ולחם ו12 ביצים L, קוטג", "רשימת קניות\nחלב\nלחם",
                  "חלב ולחם וביצים וקוטג", "קוטג, עגבניות קילו, קפה נמס עלית"):
            self.assertTrue(intent.shopping_list_intent(q)["is_list"], q)

    def test_not_lists(self):
        import intent
        for q in ("אייפון 15 פרו", "מקרר סמסונג 500 ליטר", "חלב", "חלב תנובה 3%", "נעלי ריצה נייק, שחור", "מחשב נייד לנובו, 16GB", "מכונת כביסה", "קפה נמס עלית 200 גרם",
                  "סל כביסה", "טלוויזיה 55 אינץ"):
            self.assertFalse(intent.shopping_list_intent(q)["is_list"], q)

    def test_items_cleaned(self):
        import intent
        self.assertEqual(intent.shopping_list_intent("סל קניות חלב, לחם")["items"], "חלב, לחם")



class TestOwnerRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fixture.build(); cls.cat = basket.Catalog(cls.db)

    def test_options_cheap_mid_dear_and_near(self):
        r = basket.compare(self.db, self.cat, "חלב, לחם, ביצים", "תל אביב", 20, now=fixture.NOW, geo=fixture.GEO)
        self.assertIn("cheap_and_near", r["variants"])
        for it in r["branches"][0]["items"]:
            if it.get("options"):
                t = [o["total"] for o in it["options"]]
                self.assertEqual(t, sorted(t)); self.assertEqual(it["options"][0]["total"], it["total"])

    def test_kilo_cucumber(self):
        ln = basket.parse_line("קילו מלפפון"); self.assertEqual((ln["qty"], ln["qty_unit"]), (1.0, "kg"))



class TestSpokenAndTypes(unittest.TestCase):
    def test_spans_point_into_original_text(self):
        import intent
        q = "אני רוצה אורז, 2 חלב וקילו עגבניות"
        r = intent.shopping_list_intent(q)
        self.assertTrue(r["is_list"])
        self.assertEqual([q[p["start"]:p["end"]] for p in r["products"]], ["אורז", "2 חלב", "קילו עגבניות"])
        self.assertFalse(intent.shopping_list_intent("אני רוצה אייפון")["is_list"])

    def test_types_and_choice(self):
        cat = basket.Catalog(fixture.build())
        self.assertIsInstance(basket.type_options(cat, "חלב"), list)
        self.assertEqual(basket.parse_line("אורז בסמטי")["tokens"][-1], basket.stem("בסמטי"))



class TestJoiningVav(unittest.TestCase):
    def test_split_on_vav_before_quantity_or_known_word(self):
        import intent
        for q, want in (("2 חלב וקילו מלפפון", ["2 חלב", "קילו מלפפון"]), ("חלב ו2 ביצים", ["חלב", "2 ביצים"]),
                        ("חלב וחצי קילו עגבניות", ["חלב", "חצי קילו עגבניות"]), ("חלב ולחם", ["חלב", "לחם"])):
            self.assertEqual(basket.split_lines(q), want, q)
            r = intent.shopping_list_intent(q)
            self.assertTrue(r["is_list"], q)
            self.assertEqual([q[p["start"]:p["end"]] for p in r["products"]], want, q)

    def test_vav_inside_a_word_is_kept(self):
        import intent
        self.assertEqual(basket.split_lines("חלב וופל"), ["חלב וופל"])
        self.assertEqual(basket.split_lines("וופל בלגי"), ["וופל בלגי"])
        self.assertFalse(intent.shopping_list_intent("נעלי ריצה ושחור")["is_list"])



class TestOwnerFindings(unittest.TestCase):
    def test_energy_drink_phrase_and_salt_and_breast(self):
        ln = basket.parse_line("2 שתיה אנרגיה")
        self.assertEqual(ln["qty"], 2.0); self.assertEqual(ln["tokens"].count(basket.stem("משקה")), 1)
        self.assertIn("הימלאיה", basket.NOT_PLAIN); self.assertIn("פרימיום", basket.NOT_PLAIN)
        self.assertIn("בשר טחון", basket.SOFT_DEFAULTS)


if __name__ == "__main__":
    unittest.main()
