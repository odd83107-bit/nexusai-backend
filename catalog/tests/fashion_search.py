"""Shopper-style searches for fashion, shoes and sports, each with what a good answer must look like.

    python -m catalog.tests.fashion_search --db <sample.db>            run, print every miss, exit 1 if any query fails
    python -m catalog.tests.fashion_search --db <sample.db> --write    also freeze the answers in fashion_search.json
    python -m catalog.tests.fashion_search --db <sample.db> --check    compare with the frozen answers (same database only)
    python -m catalog.tests.fashion_search --db <sample.db> --show "אדידס שחור"   print one query's answer

The sample database is built with fashion_sample_crawl.py (about 20 real stores) plus the electronics catalogue, so the
single search box is tested as the site uses it. Expectations are properties ("every result is Adidas and black"),
not fixed lists, so they survive a re-crawl. A query passes when every one of its first 12 results meets every
stated property and the minimum number of results is there; misses are printed, never hidden.

Properties:  route     "apparel" / "electronics" / "none" (no results)
             brand     canonical brand of every result            colour   base colour every result must have
             gender    every result is for it (or unisex); a result whose gender the store does not state is counted
                       separately as "unconfirmed" (the search puts every doubtful result after the certain ones)
             any       at least one of these texts is in the title or the store's category of every result
             title     all of these texts are in every title      size     every result has it in stock, or is marked
                       "not_confirmed" (never a product whose stock data says the size is gone)
             min       minimum number of results (default 1)      grouped  at least one result compares 2+ stores
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "fashion_search.json")
SHOES = ["נעל", "סניקרס", "shoe", "sneaker", "כפכפ", "סנדל", "מגפ", "boot", "footwear", "slipper", "clog", "קבקב"]

CASES: list[tuple[str, dict]] = [
    # ── brand + colour ──
    ("אדידס שחור", {"brand": "adidas", "colour": "black", "min": 8}),
    ("אדידס לבן", {"brand": "adidas", "colour": "white", "min": 8}),
    ("adidas black", {"brand": "adidas", "colour": "black", "min": 8}),
    ("נייקי לבן", {"brand": "nike", "colour": "white", "min": 8}),
    ("נייקי שחור", {"brand": "nike", "colour": "black", "min": 8}),
    ("nike white", {"brand": "nike", "colour": "white", "min": 8}),
    ("פומה שחור", {"brand": "puma", "colour": "black"}),
    ("ניו באלאנס אפור", {"brand": "new balance", "colour": "grey"}),
    ("new balance grey", {"brand": "new balance", "colour": "grey"}),
    ("אסיקס כחול", {"brand": "asics", "colour": "blue"}),
    ("הוקה שחור", {"brand": "hoka", "colour": "black"}),
    ("ואנס שחור", {"brand": "vans", "colour": "black"}),
    ("vans white", {"brand": "vans", "colour": "white"}),
    ("סאקוני לבן", {"brand": "saucony", "colour": "white"}),
    ("ugg חום", {"brand": "ugg", "colour": "brown"}),
    ("אנדר ארמור שחור", {"brand": "under armour", "colour": "black"}),
    ("ראלף לורן כחול", {"brand": "ralph lauren", "colour": "blue"}),
    ("טומי הילפיגר לבן", {"brand": "tommy hilfiger", "colour": "white"}),
    ("קלווין קליין שחור", {"brand": "calvin klein", "colour": "black"}),
    ("לקוסט ירוק", {"brand": "lacoste", "colour": "green"}),
    ("נעלי אדידס שחורות", {"brand": "adidas", "colour": "black", "any": SHOES}),
    ("נעלי נייקי לבנות נשים", {"brand": "nike", "colour": "white", "gender": "women", "any": SHOES}),
    # ── brand only, Hebrew and Latin ──
    ("אדידס", {"brand": "adidas", "min": 10}),
    ("adidas", {"brand": "adidas", "min": 10}),
    ("נייקי", {"brand": "nike", "min": 10}),
    ("נייק", {"brand": "nike", "min": 10}),
    ("nike", {"brand": "nike", "min": 10}),
    ("הוקה", {"brand": "hoka", "min": 10}),
    ("hoka", {"brand": "hoka", "min": 10}),
    ("סאקוני", {"brand": "saucony", "min": 10}),
    ("ואנס", {"brand": "vans", "min": 10}),
    ("ליוויס", {"brand": "levis", "min": 5}),
    ("levi's", {"brand": "levis", "min": 5}),
    ("דיזל", {"brand": "diesel"}),
    ("ניו באלאנס", {"brand": "new balance", "min": 10}),
    ("new balance", {"brand": "new balance", "min": 10}),
    ("פומה", {"brand": "puma"}),
    ("אסיקס", {"brand": "asics", "min": 10}),
    ("סקצ'רס", {"brand": "skechers"}),
    ("אנדר ארמור", {"brand": "under armour"}),
    ("under armour", {"brand": "under armour"}),
    ("קונברס", {"brand": "converse"}),
    ("ugg", {"brand": "ugg"}),
    ("טימברלנד", {"brand": "timberland"}),
    # ── brand + model ──
    ("נייקי אייר פורס", {"brand": "nike", "title": ["air force"], "min": 5}),
    ("nike air force 1", {"brand": "nike", "title": ["air force 1"], "min": 5}),
    ("אייר פורס", {"title": ["air force"], "min": 5}),
    ("נייקי אייר מקס", {"brand": "nike", "title": ["air max"], "min": 5}),
    ("nike dunk", {"brand": "nike", "title": ["dunk"]}),
    ("אדידס סמבה", {"brand": "adidas", "title": ["samba"]}),
    ("adidas samba", {"brand": "adidas", "title": ["samba"]}),
    ("אדידס קמפוס", {"brand": "adidas", "title": ["campus"]}),
    ("אדידס גאזל", {"brand": "adidas", "title": ["gazelle"]}),
    ("handball spezial", {"title": ["handball spezial"]}),
    ("אדידס הנדבול ספציאל", {"brand": "adidas", "title": ["handball spezial"]}),
    ("הוקה קליפטון 10", {"brand": "hoka", "any": ["clifton 10", "קליפטון 10"]}),
    ("hoka clifton 10", {"brand": "hoka", "any": ["clifton 10", "קליפטון 10"]}),
    ("hoka bondi 9", {"brand": "hoka", "any": ["bondi 9", "בונדי 9"]}),
    ("סאקוני הוריקן 25", {"brand": "saucony", "any": ["hurricane 25", "הוריקן 25"]}),
    ("saucony triumph 23", {"brand": "saucony", "any": ["triumph 23", "טריומף 23"]}),
    ("saucony hurricane 25", {"brand": "saucony", "any": ["hurricane 25", "הוריקן 25"], "grouped": True}),
    ("nike air force 1 07", {"brand": "nike", "title": ["air force 1"], "grouped": True}),
    ("adidas handball spezial", {"brand": "adidas", "title": ["handball spezial"], "grouped": True}),
    ("CW2288-111", {"brand": "nike", "grouped": True}),
    ("IF6490", {"brand": "adidas"}),
    ("תיק גב", {"route": "apparel", "any": ["תיק", "bag", "backpack"], "min": 5}),
    ("ואנס אולד סקול", {"brand": "vans", "title": ["old skool"]}),
    ("vans old skool", {"brand": "vans", "title": ["old skool"]}),
    ("ניו באלאנס 530", {"brand": "new balance", "title": ["530"]}),
    ("new balance 9060", {"brand": "new balance", "title": ["9060"]}),
    ("ניו באלאנס 574", {"brand": "new balance", "title": ["574"]}),
    ("ג'ינס ליוויס 501", {"brand": "levis", "title": ["501"], "min": 3}),
    ("ליוויס 501", {"brand": "levis", "title": ["501"], "min": 3}),
    ("levis 501", {"brand": "levis", "title": ["501"], "min": 3}),
    ("nike pegasus 41", {"brand": "nike", "title": ["pegasus 41"]}),
    ("נייקי פגסוס", {"brand": "nike", "title": ["pegasus"]}),
    ("אסיקס קאיאנו", {"brand": "asics", "title": ["kayano"]}),
    ("ugg goldenstar", {"brand": "ugg", "title": ["goldenstar"], "grouped": True}),
    ("air jordan 1", {"brand": "jordan", "title": ["jordan", "1"]}),
    ("on cloud", {"brand": "on"}),
    # ── a number that is a size ──
    ("נייקי אייר פורס 42", {"brand": "nike", "title": ["air force"], "size": "42", "min": 3}),
    ("אדידס סמבה 38", {"brand": "adidas", "title": ["samba"], "size": "38"}),
    ("נעלי ריצה 43", {"any": SHOES, "size": "43", "min": 5}),
    ("ואנס 40", {"brand": "vans", "size": "40"}),
    ("הוקה קליפטון 44", {"brand": "hoka", "any": ["clifton", "קליפטון"], "size": "44"}),
    ("נעלי נשים 37", {"any": SHOES, "gender": "women", "size": "37", "min": 5}),
    ("אדידס 42.5", {"brand": "adidas", "size": "42.5"}),
    ("נייקי 44", {"brand": "nike", "size": "44", "min": 5}),
    ("סניקרס גברים 45", {"any": SHOES, "gender": "men", "size": "45"}),
    ("נעלי ילדים 30", {"any": SHOES, "gender": "kids", "size": "30"}),
    ("מגפיים 39", {"any": ["מגפ", "boot"], "size": "39"}),
    ("חולצה XL", {"any": ["חולצ", "shirt", "tee", "טי", "פולו", "polo"], "size": "xl", "min": 5}),
    ("מכנסיים מידה M", {"any": ["מכנס", "pants", "שורט", "short", "גינס", "ג'ינס", "ג׳ינס", "jeans", "טייץ"], "size": "m"}),
    ("ג'ינס 32", {"any": ["ג'ינס", "ג׳ינס", "גינס", "jeans", "denim", "דנים"], "size": "32"}),
    ("saucony 42", {"brand": "saucony", "size": "42"}),
    # ── type, gender, age ──
    ("נעלי ריצה נשים", {"any": SHOES, "gender": "women", "min": 8}),
    ("נעלי ריצה גברים", {"any": SHOES, "gender": "men", "min": 8}),
    ("נעלי ריצה", {"any": SHOES, "min": 8, "route": "apparel"}),
    ("running shoes", {"any": SHOES + ["running", "ריצה"], "min": 3}),
    ("נעלי ילדים", {"any": SHOES, "gender": "kids", "min": 8}),
    ("סניקרס נשים", {"any": SHOES, "gender": "women", "min": 8}),
    ("סניקרס גברים", {"any": SHOES, "gender": "men", "min": 8}),
    ("מגפיים נשים", {"any": ["מגפ", "boot"], "gender": "women"}),
    ("סנדלים נשים", {"any": ["סנדל", "sandal"], "gender": "women"}),
    ("כפכפים", {"any": ["כפכ", "slide", "flip", "clog", "קבקב"], "min": 5}),
    ("נעלי כדורגל", {"any": SHOES, "min": 3}),
    ("נעלי כדורסל", {"any": SHOES, "min": 3}),
    ("ג'ינס נשים", {"any": ["ג'ינס", "ג׳ינס", "גינס", "jeans", "denim", "דנים"], "gender": "women", "min": 5}),
    ("ג'ינס גברים", {"any": ["ג'ינס", "ג׳ינס", "גינס", "jeans", "denim", "דנים"], "gender": "men", "min": 5}),
    ("שמלה", {"any": ["שמל", "dress"], "min": 10}),
    ("שמלת ערב", {"any": ["שמל", "dress"], "title": ["ערב"], "min": 5}),
    ("חולצה גברים", {"any": ["חולצ", "shirt", "tee", "polo", "טישירט", "טי שירט", "טי-שירט"], "gender": "men", "min": 5}),
    ("טי שירט", {"any": ["טי", "t-shirt", "tee", "חולצ"], "min": 5}),
    ("קפוצ'ון", {"any": ["קפוצ", "hood", "סווטשירט", "סווטשרט", "sweat", "פוטר"], "min": 5}),     # "פוטר": Fox's word for a sweatshirt
    ("מעיל נשים", {"any": ["מעיל", "coat", "parka", "פארקה", "פוך"], "gender": "women"}),
    ("ז'קט גברים", {"any": ["ז'קט", "ז׳קט", "זקט", "ג'קט", "ג׳קט", "jacket", "בלייזר"], "gender": "men"}),
    ("מכנסיים קצרים", {"any": ["קצר", "short", "שורט", "ברמודה"], "min": 5}),
    ("טייץ", {"any": ["טייץ", "tight", "legging"], "min": 3}),
    ("כובע", {"any": ["כובע", "cap", "hat", "beanie"], "min": 5}),
    ("גרביים", {"any": ["גרב", "sock"], "min": 5}),
    ("בגד ים", {"any": ["בגד ים", "בגדי ים", "swim", "ביקיני"]}),
    # ── type + colour ──
    ("שמלה שחורה", {"any": ["שמל", "dress"], "colour": "black", "min": 8}),
    ("שמלה אדומה", {"any": ["שמל", "dress"], "colour": "red", "min": 3}),
    ("שמלה לבנה", {"any": ["שמל", "dress"], "colour": "white", "min": 3}),
    ("חולצה לבנה", {"any": ["חולצ", "shirt", "tee", "polo", "טישירט", "טי שירט", "טי-שירט"], "colour": "white", "min": 5}),
    ("ג'ינס שחור", {"any": ["ג'ינס", "ג׳ינס", "גינס", "jeans", "denim", "דנים"], "colour": "black", "min": 3}),
    ("נעליים לבנות", {"any": SHOES, "colour": "white", "min": 8}),
    ("סניקרס שחור", {"any": SHOES, "colour": "black", "min": 8}),
    ("מעיל שחור", {"any": ["מעיל", "coat", "parka", "פארקה", "פוך"], "colour": "black"}),
    ("תיק שחור", {"any": ["תיק", "bag", "backpack"], "colour": "black", "min": 3}),
    ("black dress", {"any": ["שמל", "dress"], "colour": "black", "min": 3}),
    # ── misspellings ──
    ("אדידס סמבא", {"brand": "adidas", "title": ["samba"]}),
    ("נעלי ריצא", {"any": SHOES, "min": 3}),
    ("שמלא שחורה", {"any": ["שמל", "dress"], "colour": "black"}),
    ("הוקה קליפטוןן", {"brand": "hoka", "any": ["clifton", "קליפטון"]}),
    ("vans old skol", {"brand": "vans", "title": ["old skool"]}),
    ("nike pegasuss", {"brand": "nike", "title": ["pegasus"]}),
    # ── one search box: electronics stays electronics, clothes stay clothes ──
    ("מקרר", {"route": "electronics", "any": ["מקרר"], "min": 10}),
    ("מקרר שחור", {"route": "electronics", "any": ["מקרר"]}),
    ("מקרר 500 ליטר", {"route": "electronics", "any": ["מקרר"]}),
    ("טלוויזיה 65 אינץ", {"route": "electronics"}),
    ("מכונת כביסה 8 קג בוש", {"route": "electronics"}),
    ("samsung", {"route": "electronics"}),
    ("מיקרוגל לבן", {"route": "electronics", "any": ["מיקרוגל"]}),
    ("שואב אבק דייסון", {"route": "electronics"}),
    ("אוזניות", {"route": "electronics"}),
    ("מכונת כביסא", {"route": "electronics"}),
    ("נעליים", {"route": "apparel", "any": SHOES, "min": 10}),
    ("חולצה", {"route": "apparel", "min": 10}),
    ("נייקי 42", {"route": "apparel", "brand": "nike"}),
    ("שמלה 500 ליטר", {"route": "none"}),
    ("asdfqwer", {"route": "none"}),
    ("מקרר נייקי", {"route": "none"}),
]


def judge(index, apparel, query: str, want: dict) -> tuple[list[dict], list[str], int]:
    """(results, what is wrong, how many results have a gender the store does not state)."""
    from ..models import APPAREL_VERTICALS
    results = index.search(query, 12, group_models=True)
    wrong: list[str] = []
    unconfirmed = 0
    route = want.get("route") or ("none" if want.get("min") == 0 else "apparel" if set(want) - {"route", "min", "any", "title"} else None)
    if route == "none":
        if results:
            wrong.append(f"expected nothing, got {len(results)}: {results[0]['title'][:60]}")
        return results, wrong, 0
    if len(results) < want.get("min", 1):
        wrong.append(f"only {len(results)} results, expected at least {want.get('min', 1)}")
    for n, h in enumerate(results, 1):
        where = f"#{n} {h['store']} \"{h['title'][:70]}\""
        is_apparel = h["vertical"] in APPAREL_VERTICALS
        if route and (route == "apparel") != is_apparel:
            wrong.append(f"{where}: comes from the {'fashion' if is_apparel else 'electronics'} catalogue")
            continue
        text = (h["title"] + " | " + (h.get("category") or "")).lower()
        if want.get("brand") and h.get("brand_key") != want["brand"]:
            wrong.append(f"{where}: brand is {h.get('brand_key')}, not {want['brand']}")
        if want.get("colour") and want["colour"] not in (h.get("colours") or []):
            wrong.append(f"{where}: colours {h.get('colours')}, no {want['colour']}")
        if want.get("gender"):
            genders = h.get("gender") or []
            if not genders:
                unconfirmed += 1
            elif want["gender"] not in genders and not ("unisex" in genders and want["gender"] != "kids"):
                wrong.append(f"{where}: is for {genders}, not {want['gender']}")
        if want.get("any") and not any(w.lower() in text for w in want["any"]):
            wrong.append(f"{where}: none of {want['any'][:4]}… in title or category")
        for w in want.get("title", []):
            if w.lower() not in apparel_text(apparel, h["title"]):
                wrong.append(f"{where}: \"{w}\" is not in the title")
        if want.get("size"):
            if h.get("size_status") not in ("in_stock", "not_confirmed"):
                wrong.append(f"{where}: no size status")
            elif h["size_status"] == "in_stock" and want["size"] not in h["sizes_in_stock"]:
                wrong.append(f"{where}: says in stock but {want['size']} is not in {h['sizes_in_stock']}")
            elif h["size_status"] == "not_confirmed" and h["sizes_in_stock"]:
                wrong.append(f"{where}: stock is known ({h['sizes_in_stock']}) and has no {want['size']}")
    if want.get("grouped") and not any(h["stores_count"] >= 2 for h in results):
        wrong.append("no result compares two stores")
    return results, wrong, unconfirmed


def apparel_text(apparel, title: str) -> str:
    """The title as the search reads it, with Hebrew model names also in Latin ("סמבה" -> "samba")."""
    words = apparel.tokens(title)
    latin = [next((f for f in apparel.word_forms(w) if "a" <= f[0] <= "z"), w) for w in words]
    return " ".join(words) + " | " + " ".join(latin)


def brief(results: list[dict]) -> list:
    return [[h["store"], h["sku"], h["price"], h["total"], h["pick"], h["stores_count"], [o["store"] for o in h["other_offers"]],
             h.get("size_status")] for h in results]


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if "--db" not in argv:
        print(__doc__)
        return 2
    os.environ["CATALOG_DB"] = os.path.abspath(argv[argv.index("--db") + 1])
    from .. import apparel, index
    index.DB_PATH = os.environ["CATALOG_DB"]
    index.load()

    if "--show" in argv:
        for h in index.search(argv[argv.index("--show") + 1], 12, group_models=True):
            others = ", ".join(f"{o['store_name']} {o['total_text']}" for o in h["other_offers"])
            print(f"{h['price_text']:>8}  {h['store_name']}: {h['title'][:80]}\n          model={h.get('model')} colours={h.get('colours')} "
                  f"gender={h.get('gender')} size={h.get('size_status')} in stock={h.get('sizes_in_stock')} pick={h['pick']}"
                  + (f"\n          also: {others}" if others else ""))
        return 0

    failed, snapshot, results_seen, bad_results, unconfirmed_total = [], {}, 0, 0, 0
    for query, want in CASES:
        results, wrong, unconfirmed = judge(index, apparel, query, want)
        snapshot[query] = brief(results)
        results_seen += len(results)
        bad_results += len({w.split(":")[0] for w in wrong if w.startswith("#")})
        unconfirmed_total += unconfirmed
        if wrong:
            failed.append(query)
            print(f"FAIL  {query}")
            for w in wrong[:6]:
                print("        " + w)
    with open(os.environ["CATALOG_DB"], "rb") as fh:
        sha = hashlib.sha1()
        for block in iter(lambda: fh.read(1 << 20), b""):
            sha.update(block)
    print(f"\n{len(CASES)} queries: {len(CASES) - len(failed)} pass, {len(failed)} fail. "
          f"{results_seen} results shown, {bad_results} of them break a stated property; "
          f"{unconfirmed_total} have a gender the store does not state (shown after the confirmed ones).")
    if "--write" in argv:
        with open(GOLDEN, "w", encoding="utf-8") as fh:
            json.dump({"db_sha1": sha.hexdigest(), "failing": failed, "queries": snapshot}, fh, ensure_ascii=False, indent=0)
        print("answers frozen in", GOLDEN)
    if "--check" in argv:
        with open(GOLDEN, encoding="utf-8") as fh:
            frozen = json.load(fh)
        if frozen["db_sha1"] != sha.hexdigest():
            print("The database is not the one the frozen answers were written from; only the properties were checked.")
        else:
            changed = [q for q in snapshot if json.loads(json.dumps(snapshot[q])) != frozen["queries"].get(q)]
            print(f"against the frozen answers: {len(changed)} queries changed" + (": " + "; ".join(changed[:20]) if changed else ""))
            return 1 if changed or failed else 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
