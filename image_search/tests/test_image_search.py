"""Unit tests of search-by-photo. No model and no network: the fingerprints are made-up numbers and the "model" is a
stand-in that reads the product number painted into the test picture.

    python -m unittest discover -s image_search/tests -t .
"""
from __future__ import annotations

import base64
import io
import json
import os
import sqlite3
import tempfile
import unittest

import numpy as np
from PIL import Image

from image_search import basis as basis_mod
from image_search import config, ingest, store
from image_search.common import read_jsonl
from image_search.engine import Engine, collapse, recognised_kind
from image_search.router import make_router, parse_box, read_upload
from image_search.service import Service
from image_search.store import VectorFile, product_key, url_hash

RAW, SMALL, N = 32, 8, 300
STORES = ["alpha", "beta", "gamma"]


def raw_vectors() -> np.ndarray:
    """Product p and p+1 (p even, below 40) are the same item in two stores: nearly the same fingerprint."""
    rng = np.random.default_rng(4)
    v = rng.normal(size=(N, RAW)).astype(np.float32)
    for p in range(0, 40, 2):
        v[p + 1] = v[p] + rng.normal(scale=0.02, size=RAW)
    v[150:] += 3.0 * np.eye(RAW, dtype=np.float32)[0]      # the second half (clothing) sits apart from the first (shoes)
    return basis_mod.normalise(v)


def fixture() -> VectorFile:
    v = raw_vectors()
    f = VectorFile()
    f.basis = basis_mod.fit(v, SMALL)
    f.stores, f.kinds = STORES, ["clothing", "shoes"]
    f.groups = [f"acme:CODE-{p:02d}" for p in range(0, 40, 2)]
    f.p_store = np.array([p % 2 if p < 40 else 2 for p in range(N)], np.uint16)
    f.p_sku = [f"sku{p}" for p in range(N)]
    f.p_kind = np.array([1 if p < 150 else 0 for p in range(N)], np.uint16)
    f.p_group = np.array([p // 2 if p < 40 else -1 for p in range(N)], np.int32)
    f.p_hash = np.array([url_hash(f"https://img/{p}.jpg") for p in range(N)], np.uint64)
    f.r_vec = basis_mod.pack(basis_mod.project(v, f.basis), f.basis)
    f.r_prod = np.arange(N, dtype=np.int32)
    f.meta = {"engine": "fashion", "model": "fake-v1", "dim": SMALL}
    return f


def read_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def picture(product: int, fmt: str = "PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (product % 256, product // 256, 7)).save(out, fmt)
    return out.getvalue()


class FakeEncoder:
    dim = RAW

    def __init__(self):
        self.vectors = raw_vectors()
        self.boxes = []

    def encode(self, images, boxes=None):
        self.boxes.append(boxes)
        return np.stack([self.vectors[im.getpixel((0, 0))[0] + 256 * im.getpixel((0, 0))[1]] for im in images])


def lookup(prices=None, missing=()):
    def get(store_key: str, sku: str):
        p = int(sku[3:])
        if p in missing:
            return None
        price = (prices or {}).get(p, 100.0 + p)
        return {"store": store_key, "store_name": store_key.title(), "sku": sku, "title": f"Runner {p}" if p < 150 else f"Shirt {p}",
                "price": price, "price_text": f"₪{price:,.0f}", "url": f"https://{store_key}/p/{p}", "image": f"https://img/{p}.jpg",
                "brand": "Acme" if p % 3 == 0 else "Zed", "condition": None, "condition_label": None}
    return get


def service(folder: str, **kw) -> Service:
    store.save(os.path.join(folder, "vectors-fashion.npz"), fixture())
    with open(os.path.join(folder, "model-fake-v1.json"), "w") as fh:
        json.dump({"dim": RAW, "size": 8, "mean": [0.5] * 3, "std": [0.5] * 3}, fh)
    with open(os.path.join(folder, "labels.json"), "w") as fh:
        json.dump(kw.get("labels", {"fashion": {"shoes": {"high": 0.93}}}), fh)
    with open(os.path.join(folder, "manifest.json"), "w") as fh:
        json.dump({"labels": {"file": "labels.json"}, "files": {"vectors-fashion.npz": {"engine": "fashion", "model": "fake-v1",
                                                     "sha256": store.sha256(os.path.join(folder, "vectors-fashion.npz"))}},
                   "models": {"fake-v1": {"onnx": "model-fake-v1.onnx", "card": "model-fake-v1.json"}}}, fh)
    s = Service(folder, lookup=kw.get("lookup") or lookup(), encoder_factory=lambda path, card, n: FakeEncoder(), read_text=kw.get("read_text"))
    s.load()
    return s


class Files(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            f = fixture()
            f.failed = {product_key("alpha", "x1"): [123, 2]}
            store.save(os.path.join(d, "v.npz"), f)
            g = store.load(os.path.join(d, "v.npz"))
            self.assertEqual((g.products, g.rows, g.p_sku[7], g.stores, g.kinds), (N, N, "sku7", STORES, ["clothing", "shoes"]))
            self.assertTrue(np.array_equal(g.r_vec, f.r_vec) and np.array_equal(g.p_hash, f.p_hash))
            self.assertEqual(g.failed, f.failed)
            self.assertEqual(g.key(41), ("gamma", "sku41"))

    def test_hash_is_stable(self):
        self.assertEqual(url_hash("https://a/b.jpg"), url_hash(" https://a/b.jpg "))
        self.assertNotEqual(url_hash("https://a/b.jpg"), url_hash("https://a/c.jpg"))


class Searching(unittest.TestCase):
    def setUp(self):
        self.engine = Engine("fashion", fixture())
        self.v = raw_vectors()

    def test_finds_the_product_and_its_twin(self):
        hits = self.engine.search(self.v[6], top=10)
        self.assertEqual({hits[0][0], hits[1][0]}, {6, 7})
        self.assertGreater(hits[1][1], 0.95)
        self.assertLess(hits[2][1], hits[1][1] - 0.1)

    def test_one_entry_per_style_code(self):
        groups = collapse(self.engine, self.engine.search(self.v[6], top=10))
        self.assertEqual(sorted(groups[0][0]), [6, 7])
        self.assertEqual(len({p for members, _ in groups for p in members}), sum(len(m) for m, _ in groups))

    def test_recognised_kind(self):
        self.assertEqual(recognised_kind(self.engine, self.engine.search(self.v[200], top=40)), "clothing")
        self.assertEqual(recognised_kind(self.engine, self.engine.search(self.v[6], top=40)), "shoes")
        self.assertEqual(recognised_kind(self.engine, [(1, 0.9)] * 4), "")

    def test_skip_mask(self):
        skip = np.zeros(N, bool)
        skip[6] = True
        self.assertEqual(self.engine.search(self.v[6], top=3, skip=skip)[0][0], 7)


class Answers(unittest.TestCase):
    def test_cheapest_store_first_and_labels(self):
        with tempfile.TemporaryDirectory() as d:
            s = service(d, lookup=lookup(prices={6: 300.0, 7: 250.0}))
            out = s.search(picture(6), "fashion")
            first = out["results"][0]
            self.assertEqual((first["nexus_id"], first["price_value"], first["stores_count"]), ("catalog_beta_sku7", 250.0, 2))
            self.assertEqual(first["other_offers"][0]["nexus_id"], "catalog_alpha_sku6")
            self.assertEqual((first["label"], out["mode"], out["kind"]), (config.LABEL_HIGH, "candidates", "shoes"))
            self.assertLessEqual(len(out["results"]), 4)
            self.assertTrue(all(c["label"] == config.LABEL_SIMILAR for c in out["results"][1:]))
            self.assertEqual(set(out["took_ms"]), {"decode", "fingerprint_and_search", "cards", "total"})

    def test_clothing_is_only_similar(self):
        with tempfile.TemporaryDirectory() as d:
            out = service(d).search(picture(200))
            self.assertEqual(out["results"][0]["nexus_id"], "catalog_gamma_sku200")
            self.assertEqual((out["mode"], out["kind"]), ("similar", "clothing"))
            self.assertTrue(all(c["label"] == config.LABEL_SIMILAR for c in out["results"]))

    def test_never_a_score_or_a_percentage(self):
        with tempfile.TemporaryDirectory() as d:
            text = json.dumps(service(d).search(picture(6)), ensure_ascii=False)
            self.assertNotIn("%", text)
            self.assertNotIn("score", text)
            self.assertNotIn("זה הדגם", text)

    def test_product_out_of_stock_is_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            out = service(d, lookup=lookup(missing={6, 7})).search(picture(6))
            self.assertTrue(out["results"])
            self.assertNotIn("sku6", json.dumps(out))
            first = service(d, lookup=lookup(missing={7})).search(picture(6))["results"][0]
            self.assertEqual((first["nexus_id"], first["stores_count"]), ("catalog_alpha_sku6", None))

    def test_hint_moves_matching_products_first(self):
        with tempfile.TemporaryDirectory() as d:
            s = service(d)
            plain = [c["nexus_id"] for c in s.search(picture(100))["results"]]
            hinted = s.search(picture(100), hint="acme")["results"]
            self.assertEqual(plain[0], "catalog_gamma_sku100")
            self.assertEqual(hinted[0]["brand"], "Acme")
            self.assertEqual(s.search(picture(100), hint="no-such-word")["results"][0]["nexus_id"], plain[0])

    def test_found_only_where_the_category_earned_it(self):
        with tempfile.TemporaryDirectory() as d:
            out = service(d, labels={"fashion": {"shoes": {"found": 0.9, "high": 0.8}, "clothing": {"found": 0.5}}}).search(picture(6))
            self.assertEqual((out["results"][0]["label"], out["mode"]), (config.LABEL_FOUND, "found"))
        with tempfile.TemporaryDirectory() as d:
            out = service(d, labels={"fashion": {"shoes": {"found": 0.9}, "clothing": {"found": 0.5}}}).search(picture(200))
            self.assertEqual({c["label"] for c in out["results"]}, {config.LABEL_SIMILAR})       # clothing never says more

    def test_code_read_in_the_photo_leads(self):
        with tempfile.TemporaryDirectory() as d:
            s = service(d, labels={}, read_text=lambda image: ["Model: CODE-12", "made in"])
            out = s.search(picture(100))
            first = out["results"][0]
            self.assertEqual({first["nexus_id"]} | {o["nexus_id"] for o in first["other_offers"]}, {"catalog_alpha_sku12", "catalog_beta_sku13"})
            self.assertEqual((first["label_key"], first["code_seen_in_photo"]), ("high", True))
            self.assertEqual(s.search(picture(100))["results"][1]["nexus_id"], "catalog_gamma_sku100")

    def test_box_reaches_the_model(self):
        with tempfile.TemporaryDirectory() as d:
            s = service(d)
            s.search(picture(6), box=(0.1, 0.1, 0.9, 0.9))
            self.assertEqual(s.encoders["fake-v1"].boxes[-1], [(0.1, 0.1, 0.9, 0.9)])


class Http(unittest.TestCase):
    def client(self, d, enabled=True):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI()
        app.include_router(make_router(service(d) if enabled else None, enabled))
        return TestClient(app)

    def test_three_ways_to_send_a_photo(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.client(d)
            a = c.post("/image/search", files={"image": ("p.jpg", picture(6), "image/png")}, data={"vertical": "fashion", "hint": "runner"})
            b = c.post("/image/search?vertical=fashion", content=picture(6), headers={"content-type": "image/png"})
            j = c.post("/image/search", json={"image_base64": "data:image/png;base64," + base64.b64encode(picture(6)).decode()})
            for r in (a, b, j):
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual({x["nexus_id"] for x in [r.json()["results"][0]] + (r.json()["results"][0]["other_offers"] or [])},
                                 {"catalog_alpha_sku6", "catalog_beta_sku7"})

    def test_box_from_the_page(self):
        """The page sends box as form text "x0,y0,x1,y1" in shares of the photo; the model sees exactly that cut."""
        with tempfile.TemporaryDirectory() as d:
            s = service(d)
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            app = FastAPI()
            app.include_router(make_router(s, True))
            c = TestClient(app)
            r = c.post("/image/search", files={"image": ("p.jpg", picture(6), "image/jpeg")}, data={"box": "0.1200,0.0800,0.7000,0.9500"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(s.encoders["fake-v1"].boxes[-1], [(0.12, 0.08, 0.7, 0.95)])
            r = c.post("/image/search", files={"image": ("p.jpg", picture(6), "image/jpeg")})        # no box: the whole photo
            self.assertEqual((r.status_code, s.encoders["fake-v1"].boxes[-1]), (200, None))
            r = c.post("/image/search", files={"image": ("p.jpg", picture(6), "image/jpeg")}, data={"box": "bad"})
            self.assertEqual((r.status_code, s.encoders["fake-v1"].boxes[-1]), (200, None))   # a broken box is ignored

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.client(d)
            self.assertEqual(c.post("/image/search", content=b"not a picture", headers={"content-type": "image/jpeg"}).status_code, 400)
            self.assertEqual(c.post("/image/search", content=b"").status_code, 400)
            self.assertEqual(c.post("/image/search", content=b"x" * (9 * 1024 * 1024)).status_code, 413)
            health = c.get("/image/health").json()
            self.assertEqual((health["status"], health["engines"]["fashion"]["products"]), ("ready", N))
            off = self.client(d, enabled=False)
            self.assertEqual(off.post("/image/search", content=picture(6)).status_code, 503)
            self.assertEqual(off.get("/image/health").json()["status"], "disabled")

    def test_multipart_keeps_every_byte(self):
        raw = bytes(range(256)) * 40 + b"\r\n--x\r\n"
        body = (b"--BOUND\r\nContent-Disposition: form-data; name=\"hint\"\r\n\r\n" + "נעל שחורה".encode() + b"\r\n"
                b"--BOUND\r\nContent-Disposition: form-data; name=\"image\"; filename=\"a.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n" + raw
                + b"\r\n--BOUND--\r\n")
        image, fields = read_upload("multipart/form-data; boundary=BOUND", body)
        self.assertEqual(image, raw)
        self.assertEqual(fields, {"hint": "נעל שחורה"})

    def test_box(self):
        self.assertEqual(parse_box("0.1,0.2,0.8,0.9"), (0.1, 0.2, 0.8, 0.9))
        self.assertIsNone(parse_box("0.5,0.2,0.4,0.9"))
        self.assertIsNone(parse_box("abc"))


class Ingest(unittest.TestCase):
    def catalogue(self, path, rows):
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE products (store TEXT, store_name TEXT, sku TEXT, title TEXT, price REAL, url TEXT, image TEXT, brand TEXT,"
                    " category TEXT, vertical TEXT, in_stock INTEGER, updated_at INTEGER, specs TEXT, attrs TEXT)")
        con.executemany("INSERT INTO products VALUES (?, ?, ?, ?, 10, ?, ?, '', '', 'electronics', 1, 0, '', '')",
                        [(s, s, k, f"מסך מחשב Dell P2422H {k}", f"https://{s}/{k}", img) for s, k, img in rows])
        con.commit()
        con.close()

    def raw(self, folder, keys, seed=0):
        rng = np.random.default_rng(seed)
        os.makedirs(folder, exist_ok=True)
        np.savez(os.path.join(folder, "raw-electronics-0.npz"),
                 keys=np.frombuffer(store.SEP.join(product_key(s, k) for s, k, _ in keys).encode(), np.uint8),
                 n=np.zeros(len(keys), np.int16), h=np.array([url_hash(u) for _, _, u in keys], np.uint64),
                 vec=rng.normal(size=(len(keys), 768)).astype(np.float16),
                 failed=np.frombuffer(b"", np.uint8), failed_h=np.zeros(0, np.uint64))

    def test_only_new_and_changed_images_are_planned(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [("s%d" % (n % 3), "k%d" % n, "https://img/%d.jpg" % n) for n in range(6000)]
            db, prev, out = os.path.join(d, "c.db"), os.path.join(d, "prev"), os.path.join(d, "out")
            os.makedirs(prev)
            self.catalogue(db, rows)
            ingest.plan([db, prev, os.path.join(d, "plan1"), "--per-shard", "2500"])
            plan = read_json(os.path.join(d, "plan1", "plan.json"))
            self.assertEqual((plan["images"], plan["shards"], sorted(plan["per_shard"])), (6000, 3, [2000, 2000, 2000]))
            self.raw(os.path.join(d, "raw1"), rows)
            ingest.merge([db, prev, os.path.join(d, "raw1"), out])
            f = store.load(os.path.join(out, "vectors-electronics.npz"))
            self.assertEqual((f.products, f.rows, f.r_vec.shape[1], f.meta["added"]), (6000, 6000, config.DIM, 6000))
            self.assertEqual(len(f.groups), 1)                # every title carries the model code P2422H
            manifest = read_json(os.path.join(out, "manifest.json"))
            self.assertEqual(manifest["files"]["vectors-electronics.npz"]["sha256"], store.sha256(os.path.join(out, "vectors-electronics.npz")))

            # next catalogue: one product gone, one image changed, one product new
            changed = [r for r in rows if r[1] != "k5"]
            changed[0] = (changed[0][0], changed[0][1], "https://img/new.jpg")
            changed.append(("s1", "k999", "https://img/999.jpg"))
            db2 = os.path.join(d, "c2.db")
            self.catalogue(db2, changed)
            ingest.plan([db2, out, os.path.join(d, "plan2")])
            jobs = read_jsonl(os.path.join(d, "plan2", "jobs-0.jsonl"))
            self.assertEqual(sorted(j["sku"] for j in jobs), ["k0", "k999"])
            self.raw(os.path.join(d, "raw2"), [changed[0], changed[-1]], seed=1)
            out2 = os.path.join(d, "out2")
            ingest.merge([db2, out, os.path.join(d, "raw2"), out2])
            g = store.load(os.path.join(out2, "vectors-electronics.npz"))
            self.assertEqual((g.products, g.meta["kept"], g.meta["added"]), (6000, 5998, 2))
            self.assertNotIn("k5", g.p_sku)
            self.assertTrue(np.array_equal(g.basis["axes"], f.basis["axes"]))       # the basis is frozen after the first run
            same = f.p_sku.index("k7"), g.p_sku.index("k7")
            self.assertTrue(np.array_equal(f.r_vec[f.r_prod == same[0]], g.r_vec[g.r_prod == same[1]]))


if __name__ == "__main__":
    unittest.main()


class Labels(unittest.TestCase):
    def test_a_category_earns_a_label_only_when_both_halves_agree(self):
        from image_search import labels
        rng = np.random.default_rng(2)
        good = [{"score": 0.99, "first": True, "elsewhere": True, "half": n % 2} for n in range(200)]
        noise = [{"score": float(rng.uniform(0.7, 0.9)), "first": bool(n % 3 == 0), "elsewhere": bool(n % 3 == 0), "half": n % 2} for n in range(300)]
        rule = labels.threshold(good + noise, 0.95, 0.90)
        self.assertIsNotNone(rule)
        self.assertGreater(rule["score"], 0.85)
        self.assertGreaterEqual(rule["right_share"], 0.95)
        self.assertIsNone(labels.threshold(noise, 0.95, 0.90))
        self.assertIsNone(labels.threshold(good[:40], 0.95, 0.90))          # too few answers to trust

    def test_writes_labels_and_accuracy(self):
        from image_search import labels
        with tempfile.TemporaryDirectory() as d:
            service(d)
            labels.main([d])
            accuracy = read_json(os.path.join(d, "accuracy.json"))["fashion"]["kinds"]
            self.assertEqual((accuracy["shoes"]["in_two_stores"], accuracy["shoes"]["first"]), (40, 1.0))
            self.assertIsNone(accuracy["*"]["found"])                    # the whole engine never earns a label, only a category
            self.assertEqual(read_json(os.path.join(d, "manifest.json"))["labels"]["file"], "labels.json")
