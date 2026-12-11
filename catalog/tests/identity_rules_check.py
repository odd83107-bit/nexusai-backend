"""python -m catalog.tests.identity_rules_check   (no server, no catalogue; uses a temporary rules file)"""
from __future__ import annotations

import os
import sys
import tempfile
from array import array

tmp = tempfile.mkdtemp()
os.environ["IDENTITY_RULES_PATH"] = os.path.join(tmp, "rules.json")
from catalog import identity_rules as R  # noqa: E402


def rows(*pairs):
    index = {p: n for n, p in enumerate(pairs)}
    return lambda s, k: index.get((s, k))


ok = True


def check(name, cond):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    ok = ok and bool(cond)


# six rows: 0,1 one group (7), 2,3 one group (8), 4 and 5 alone
names = [("a", "1"), ("b", "1"), ("a", "2"), ("c", "2"), ("a", "3"), ("b", "3")]
row_of = rows(*names)


def fresh():
    return array("i", [7, 7, 8, 8, -5, -6])


g = fresh()
rep = R.apply(g, row_of, [{"kind": "must", "a": ["a", "3"], "b": ["b", "3"]}])
check("must joins two lone rows", g[4] == g[5] and rep["must"] == 1)
g = fresh()
R.apply(g, row_of, [{"kind": "must", "a": ["a", "1"], "b": ["a", "2"]}])
check("must joins two groups, all their rows follow", len({g[0], g[1], g[2], g[3]}) == 1)
g = fresh()
R.apply(g, row_of, [{"kind": "must", "a": ["a", "1"], "b": ["a", "3"]}, {"kind": "must", "a": ["a", "3"], "b": ["a", "2"]}])
check("a chain of must-rules is one group", len({g[0], g[1], g[2], g[3], g[4]}) == 1 and g[5] == -6)
g = fresh()
rep = R.apply(g, row_of, [{"kind": "cannot", "a": ["a", "1"], "b": ["b", "1"]}])
check("cannot takes the second row out", g[0] == 7 and g[1] == -2 and rep["cannot"] == 1)
g = fresh()
rep = R.apply(g, row_of, [{"kind": "must", "a": ["a", "1"], "b": ["a", "2"]}, {"kind": "cannot", "a": ["a", "1"], "b": ["a", "2"]}])
check("must beats cannot and the pair is reported", g[0] == g[2] and len(rep["conflicts"]) == 1)
g = fresh()
R.apply(g, row_of, [{"kind": "alone", "a": ["c", "2"]}])
check("alone leaves the group", g[3] == -4 and g[2] == 8)
g = fresh()
rep = R.apply(g, row_of, [{"kind": "must", "a": ["zz", "9"], "b": ["a", "1"]}, {"kind": "cannot", "a": ["a", "1"], "b": ["nope", "1"]}])
check("a rule for a product that is not loaded is counted, nothing breaks", rep["unresolved"] == 2 and list(g) == list(fresh()))
g = fresh()
R.apply(g, row_of, [{"kind": "must", "a": ["a", "1"], "b": ["a", "3"]}], dead={4})
check("a purged row is skipped", list(g) == list(fresh()))
g = [7, 7, 8]
R.apply(g, rows(("a", "1"), ("b", "1"), ("a", "2")), [{"kind": "cannot", "a": ["a", "1"], "b": ["b", "1"]}])
check("a plain list works too", g == [7, -2, 8])

# file: add / duplicate / opposite / remove / baseline + server union
r1 = R.add("must", ("a", "1"), ("b", "2"), "same kettle", "me")
check("add returns an id", len(r1["id"]) == 10)
check("the pair order does not matter", R.add("must", ("b", "2"), ("a", "1"))["id"] == r1["id"])
try:
    R.add("cannot", ("b", "2"), ("a", "1"))
    check("the opposite rule is refused", False)
except R.Conflict:
    check("the opposite rule is refused", True)
check("wanted() lists the products", ("a", "1") in R.wanted() and ("b", "2") in R.wanted())
R.add("alone", ("c", "5"))
check("three kinds stored", {r["kind"] for r in R.load_all()} == {"must", "alone"})
check("remove", R.remove(r1["id"]) and not R.remove(r1["id"]))
check("wanted() follows the file", ("b", "2") not in R.wanted())
try:
    R.add("must", ("a", "1"), ("a", "1"))
    check("a product with itself is refused", False)
except ValueError:
    check("a product with itself is refused", True)

# admin endpoints
try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from catalog import identity_admin
    app = FastAPI()
    app.include_router(identity_admin.router)
    c = TestClient(app)
    body = {"a": {"store": "x", "sku": "1"}, "b": {"store": "y", "sku": "2"}, "note": "t"}
    check("POST /link", c.post("/admin/identity/link", json=body).status_code == 200)
    check("POST /split on the same pair is 409", c.post("/admin/identity/split", json=body).status_code == 409)
    rid = c.get("/admin/identity/rules").json()["rules"][-1]["id"]
    check("GET /product", len(c.get("/admin/identity/product", params={"store": "x", "sku": "1"}).json()["rules"]) == 1)
    check("import csv", c.post("/admin/identity/import", content="kind,a,b\ncannot,p,1,q,2,why\nalone,p,9,,,\n",
                               headers={"content-type": "text/csv"}).json()["added"] == 2)
    check("DELETE", c.delete("/admin/identity/rules/" + rid).status_code == 200)
    check("DELETE unknown is 404", c.delete("/admin/identity/rules/nothere").status_code == 404)
except ImportError as exc:
    print("skipped admin endpoints:", exc)
sys.exit(0 if ok else 1)
