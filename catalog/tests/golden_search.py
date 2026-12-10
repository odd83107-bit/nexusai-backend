"""Proof that a change to catalog/index.py did not change what a search returns.

    python -m catalog.tests.golden_search --write            freeze today's answers into golden_search.json
    python -m catalog.tests.golden_search --check            compare the current index.py with the frozen answers
    python -m catalog.tests.golden_search --diff             run the frozen pre-rewrite index (legacy_index.py) and the
                                                             current index.py side by side on the database as it is now
    options:  --db <path>     use this database file instead (see "Which database" below)
              --random <n>    (--diff only) add n queries generated from the catalogue's own titles
              --legacy        (--write only) answer with legacy_index.py instead of index.py

Since 2026-12-09 the golden file holds the answers AFTER three deliberate rule changes (product lines against their
accessories, price / quality words, shoppers' names — see electronics_cases.py), so `--diff` against the frozen
pre-rewrite code now reports those queries (42 of the original 362 on the database of that day) and nothing else.

Which database. The golden file is tied to ONE fixed database, the one committed in git as `catalog/catalog.db` when
it was written (20,294 products, 15 stores). Its git blob id is stored in the file as "db_git_blob". Without `--db`,
`--write` takes the blob of `HEAD:catalog/catalog.db` and `--check` takes the blob named in the golden file, both read
from git's history into a temporary file: the working copy of catalog/catalog.db (changed by every crawl and merge on
the machine) is never used, so the guard means the same on every checkout that has this history. With `--db <file>` the
file's SHA-1 must match the one stored in the golden file. After a crawl, `--diff` (old code against new code on the
database as it is now) is the test to run. Exit code 0 = no differences.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "golden_search.json")
QA_LOG = os.path.join(os.path.dirname(os.path.dirname(HERE)), "qa", "search-qa-log.csv")

EXTRA_QUERIES = [
    # brand only, Hebrew and Latin
    "samsung", "סמסונג", "lg", "אל ג'י", "אלג'י", "bosch", "siemens", "סימנס", "dyson", "electrolux", "sharp", "שארפ",
    "haier", "hisense", "midea", "beko", "miele", "philips", "sony", "xiaomi", "tadiran", "electra", "tornado",
    "whirlpool", "kenwood", "tefal", "braun", "ninja", "aeg", "tcl", "candy", "blomberg", "smeg", "דה לונגי", "de longhi",
    # measures: exact, tolerance, wide range, attached units, decimals, several measures
    "מקרר 600 ליטר", "מקרר 598 ליטר", "מקרר 250 ליטר לבן", "מקפיא 300 ליטר", "מקרר 10000 ליטר", "מיקרוגל 25 ליטר",
    "מיקרוגל 900 וואט", "מיקרוגל 1000w", "שואב אבק 2000 וואט", "מכונת כביסה 8קג", "מכונת כביסה 10 ק\"ג", "מייבש 9 קילו",
    "מכונת כביסה 7.5 קג", "טלוויזיה 85 אינץ", "טלוויזיה 32 אינטש", "טלוויזיה 100 אינץ", "מסך 27 inch", "מסך 34 אינץ'",
    "מזגן 2 כס", "מזגן 1.25 כח סוס", "מזגן 4 כוחות סוס", "דיסק 1 tb", "זיכרון 16 gb", "טלפון 256 גיגה", "כונן 2 טרה",
    "מקרר 500 ליטר 4 דלתות", "תנור 60 סמ", "תנור 90", "מקרר 70", "8 קג", "65 אינץ", "600 ליטר", "55", "1.5",
    # plain numbers that must match exactly
    "אייפון 15", "גלקסי 24", "מקרר 2 דלתות", "כיריים 4 להבות", "מקפיא 5 מגירות", "s24", "a55", "מדיח 13 מערכות",
    # model codes and parts of them
    "RT42CG6004S9", "rt42cg6004s9", "SJ-5878", "GR-929B", "WAN28", "wgg244", "SMS4HAW", "RF50", "OLED65",
    "UE55", "QE65", "WW90", "DV90", "HBG", "NP300", "v15", "S25 ultra", "galaxy s25", "iphone 16 pro max",
    # Hebrew prefixes and plurals, on the query side and on the title side
    "מקררים", "מדיחים", "תנורים", "מזגנים", "מאווררים", "טלוויזיות", "מכונות כביסה", "למקרר", "מדף למקרר",
    "פילטר למקרר", "שקיות לשואב", "בדלת", "דלת בדלת", "מסנן למדיח", "מעמד לטלוויזיה", "שלט לטלוויזיה", "כיסוי למזגן",
    "המקרר", "ומייבש", "שואבים", "מגהצים", "כיריים גז", "מקפיאים", "הכביסה",
    # aliases and rewrites
    "מקרר חזית", "מכונת כביסה פתח קדמי", "פריזר 7 מגירות", "מיקרו", "טלויזיה סוני", "tv samsung 65", "refrigerator lg",
    "oven bosch", "dryer", "freezer", "microwave sharp", "air conditioner", "vacuum", "airfryer", "אייר פרייר נינג'ה",
    "air fryer philips", "סיר ללא שמן", "מזגן 1 כוח סוס", "מכונת כביסה 9 קילוגרם", "טלוויזיה 55 אינצ'", "tv 75 inches",
    # misspellings: one wrong word, two wrong words, wrong word next to a measure
    "מקרור", "מקרר סמסונד", "מכונת כביסה בושש", "טלויזיא", "מיקרוגלל", "שואב אבקק", "מדיח כלימ", "תנור בנויי",
    "מזגן אלקטרא", "כיריים אינדוקציא", "מקפיא מגירותת", "מקרר 500 ליטרר", "מקרור 500 ליטר", "מכונת כביסא 8 קג",
    "samsng", "bosh", "dysonn", "elektrolux", "מקרור סמסונד", "קומקומ", "טוסטרר", "בלנדרר נינג'ה",
    # English
    "washing machine 8 kg", "fridge samsung", "tv 65 inch lg", "dishwasher", "laptop", "headphones", "oven",
    "samsung galaxy", "apple", "iphone", "playstation", "robot vacuum", "coffee machine", "air fryer 5 liter",
    # nothing should come back, and odd input
    "asdfqwer", "זזזזזז", "מקרר asdfqwer", "12345678901", "מקרר 99999 ליטר", "nan", "inf", "", " ", "!!!", "ל", "x",
    "מ", "\"", "5", "מקרר  ", "  מקרר סמסונג  ", "מקרר,סמסונג", "מקרר-יין", "מקרר/מקפיא", "50%", "3.5", "1,000",
    # added 2026-12-09 with the phone stores: product lines against accessories, price words, shoppers' names
    "אייפון 16 פרו", "אייפון", "גלקסי", "איירפודס", "מקבוק", "apple watch", "כיסוי לאייפון 16", "מגן מסך לאייפון 16",
    "מטען לאייפון", "מעמד לטלוויזיה", "סאונדבר", "מכונת כביסה זולה", "מכונת כביסה הכי זולה", "המקרר הכי זול",
    "טלוויזיה 55 אינץ במבצע", "מדיח כלים מומלץ", "שואב אבק טוב", "מזגן איכותי", "מיקרוגל חדש", "cheap tv", "מכונת לחם",
    "מקפיא ארון", "פן לשיער", "קונבקטור", "bosch washing machine 9kg", "תנור משולב 60 סמ", "מקרר משרדי", "תנור פיצה",
    "מסך טלוויזיה 50",
    # added with QA round 3
    "עכבר לוגיטק", "מחשב נייד אסוס", "טאבלט לנובו", "גלאקסי s24", "גופרו", "נינטנדו סוויץ 2", "אפל ווטש", "איירפודס פרו",
    "apple tv 4k", "מחשב ניד", "מחשב נייד לסטודנטים", "מחשב נייד לגיימינג", "מצלמת אבטחה לבית wifi", "ראוטר wifi 6",
    "מחשב נייד 15.6 i5", "samsung s24 ultra 256", "אייפון 16 פרו מקס 256", "אייפון 15 128", "MFHP4ZM/A",
    "סמארטפון עד 1000 שקל", "מקרר עד 2000 שקל", "לוח אם", "דל XPS", "גוגל נסט", "שיאומי 14T", "זיכרון RAM 16GB DDR5",
    "מחשב נייד HP 14", "טלוויזיה 55 אינץ לסלון",
    # added with the taxonomy
    "airtag", "אני מחפש מקרר זול", "כמה עולה אייפון 16", "איפה קונים מכונת כביסה", "מקרר עד 2000", "טלוויזיה מעל 5000 שקל",
    "טלוויזיה עד 65 אינץ", "dyson v15", "nintendo switch", "galaxy tab",
]


def qa_queries() -> list[str]:
    out: list[str] = []
    if os.path.exists(QA_LOG):
        with open(QA_LOG, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                q = re.sub(r"^\[[^\]]*\]\s*", "", row["query"])          # "[סבב 2] ..."
                q = re.sub(r"\s*\([^)]*\)\s*$", "", q).strip()          # "... (חזרה)"
                if q and q not in out:
                    out.append(q)
    return out


def catalogue_queries(db: str, n: int, seed: int = 7) -> list[str]:
    """Queries cut out of real titles: a model code, two or three words, a word with one letter changed."""
    con = sqlite3.connect(db)
    titles = [t for (t,) in con.execute("SELECT title FROM products WHERE in_stock = 1 AND price > 0 ORDER BY store, sku") if t]
    con.close()
    rng = random.Random(seed)
    out: list[str] = []
    while titles and len(out) < n:
        words = rng.choice(titles).replace("\"", "").split()
        kind = rng.randrange(6)
        if kind == 0:
            codes = [w for w in words if re.search(r"[A-Za-z]", w) and re.search(r"\d", w)]
            q = rng.choice(codes) if codes else words[0]
        elif kind == 1:
            q = " ".join(words[:rng.randint(1, 3)])
        elif kind == 2:
            q = " ".join(rng.sample(words, min(len(words), rng.randint(2, 4))))
        elif kind == 3:                                                 # misspell one word
            pick = [w for w in words if len(w) >= 5 and not re.search(r"\d", w)]
            if not pick:
                continue
            w = rng.choice(pick)
            i = rng.randrange(1, len(w))
            q = " ".join([words[0], w[:i] + rng.choice("אבגדהוי") + w[i + 1:]] if w != words[0] else [w[:i] + w[i + 1:]])
        elif kind == 4:
            q = words[0] + " " + rng.choice(["500 ליטר", "8 קג", "65 אינץ", "1 כס", "2000 וואט", "55", "7", "256 gb"])
        else:
            q = rng.choice(words)
        if q.strip() and q not in out:
            out.append(q)
    return out


def all_queries() -> list[str]:
    out = qa_queries()
    for q in EXTRA_QUERIES:
        if q not in out:
            out.append(q)
    return out


def _sha(obj) -> str:
    return hashlib.sha1(json.dumps(obj, ensure_ascii=False, sort_keys=False, default=str).encode("utf-8")).hexdigest()


def snapshot(index, queries: list[str]) -> dict:
    """What each query returns, in order: the fields that decide the page, plus a hash of every field."""
    out: dict = {}
    for q in queries:
        grouped = index.search(q, 12, group_models=True)
        flat = index.search(q, 20)
        out[q] = {
            "grouped": [[h["store"], h["sku"], h["price"], h["total"], h["pick"], h["stores_count"], h["saving"],
                         [o["store"] for o in h["other_offers"]]] for h in grouped],
            "grouped_sha": _sha(grouped),
            "flat": [[h["store"], h["sku"]] for h in flat],
            "flat_sha": _sha(flat),
        }
    for q in queries[:12]:                                              # the optional arguments
        out["vertical=electronics|" + q] = {"flat_sha": _sha(index.search(q, 50, vertical="electronics")),
                                            "grouped_sha": _sha(index.search(q, 100, "electronics", True))}
        out["vertical=none|" + q] = {"flat_sha": _sha(index.search(q, 5, vertical="no-such-vertical"))}
    keys = [(h["store"], h["sku"]) for q in queries[:40] for h in index.search(q, 3)]
    out["__get__"] = {"sha": _sha([index.get(s, k) for s, k in keys] + [index.get("no-store", "x"), index.get(keys[0][0], "no-sku")] if keys else [])}
    out["__stats__"] = index.stats()
    return out


def compare(want: dict, got: dict) -> list[str]:
    problems = []
    for q in want:
        if want[q] == got.get(q):
            continue
        a, b = want[q], got.get(q) or {}
        if "grouped" in a and a.get("grouped") != b.get("grouped"):
            problems.append(f"{q!r}: grouped results differ\n    was: {a.get('grouped')}\n    now: {b.get('grouped')}")
        elif "flat" in a and a.get("flat") != b.get("flat"):
            problems.append(f"{q!r}: ungrouped results differ\n    was: {a.get('flat')}\n    now: {b.get('flat')}")
        else:
            problems.append(f"{q!r}: same products, but some other field differs ({[k for k in a if a[k] != b.get(k)]})")
    return problems


def _committed_db(blob: str | None = None) -> tuple[str, str]:
    """(path of a temporary copy, git blob id) of `catalog/catalog.db`: the one the blob names, else the one at HEAD."""
    import subprocess
    import tempfile
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def git(*args: str) -> bytes:
        return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True).stdout
    try:
        blob = blob or git("rev-parse", "HEAD:catalog/catalog.db").decode().strip()
        folder = os.path.join(tempfile.gettempdir(), "nexusai-golden")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, blob + ".db")
        size = int(git("cat-file", "-s", blob).decode().strip())
        if not os.path.exists(path) or os.path.getsize(path) != size:
            with open(path + ".part", "wb") as fh:
                fh.write(git("cat-file", "blob", blob))
            os.replace(path + ".part", path)
        return path, blob
    except (subprocess.CalledProcessError, OSError) as exc:
        raise SystemExit(f"Cannot read the golden database from git ({exc}). Run from a clone with the full history, "
                         f"or pass --db with the file whose SHA-1 is in golden_search.json.")


def _file_sha(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    blob = None
    if "--db" in argv:
        os.environ["CATALOG_DB"] = os.path.abspath(argv[argv.index("--db") + 1])
    elif "--diff" not in argv:
        wanted = None
        if "--write" not in argv and os.path.exists(GOLDEN):
            with open(GOLDEN, encoding="utf-8") as fh:
                wanted = json.load(fh).get("db_git_blob")
        path, blob = _committed_db(wanted)
        os.environ["CATALOG_DB"] = path
    from .. import index
    from . import legacy_index
    legacy_index.DB_PATH = index.DB_PATH
    db = index.DB_PATH
    queries = all_queries()

    if "--write" in argv:
        source = legacy_index if "--legacy" in argv else index
        source.load()
        data = {"db": "catalog/catalog.db as committed in git (blob db_git_blob); fixed for everyone",
                "db_git_blob": blob, "db_sha1": _file_sha(db), "db_products": source.stats()["products"],
                "queries": snapshot(source, queries)}
        if blob is None:
            data.pop("db_git_blob")
            data["db"] = "a file given with --db (not from git): check needs --db with the same file"
        with open(GOLDEN, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=0)
        print(f"wrote {len(queries)} queries ({data['db_products']} products) to {GOLDEN}")
        return 0

    if "--diff" in argv:
        if "--random" in argv:
            queries = queries + [q for q in catalogue_queries(db, int(argv[argv.index("--random") + 1])) if q not in queries]
        problems: list[str] = []
        for code in ("", "golden-test"):                                # without and with an active affiliate code
            os.environ.pop("AFF_LASTPRICE", None)
            if code:
                os.environ["AFF_LASTPRICE"] = code
            legacy_index.load()
            index.load()
            problems += compare(snapshot(legacy_index, queries), snapshot(index, queries))
        os.environ.pop("AFF_LASTPRICE", None)
        print(f"{len(queries)} queries x 2 (affiliate code off/on), old index against new, {index.stats()['products']} products: "
              f"{len(problems)} differences")
        for p in problems[:40]:
            print(" -", p)
        return 1 if problems else 0

    with open(GOLDEN, encoding="utf-8") as fh:                         # --check
        data = json.load(fh)
    if _file_sha(db) != data["db_sha1"]:
        print("The database is not the one the golden file was written from (a crawl changed it).\n"
              "Run with --diff instead, or point --db at the original file.")
        return 2
    index.load()
    got = json.loads(json.dumps(snapshot(index, list(q for q in queries))))
    problems = compare(data["queries"], got)
    print(f"{len(queries)} queries checked against the golden file: {len(problems)} differences")
    for p in problems[:40]:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
