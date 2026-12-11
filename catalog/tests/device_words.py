"""Who searches a device gets the device: python -m catalog.tests.device_words <catalog.db> [--show 20]

The owner's rule (2026-12-11): for a common device word ("מצלמה", "מחשב", "מקרר", "אופניים" …) the first five results
are the device itself — no lens for a camera, no case for a computer, no filter for a fridge — and of the kind the bare
word means (standard_subtypes.json: "מחשב" is no irrigation computer, "טלפון" no office desk phone). Each word is searched the
way the site asks (limit 12, grouped; electronics unless the word belongs to another vertical), and the first five
titles are read by the taxonomy's classifier (meaning.TYPER): a result fails when the classifier calls it an accessory
or a part, or types it as a kind that exists to serve another device. Exit code 0 when every word passes.
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

WORDS = [
    ("electronics", w) for w in (
        "מצלמה", "מחשב", "מחשב נייד", "מקרר", "טלפון", "סמארטפון", "טלוויזיה", "אוזניות", "שעון חכם", "מזגן", "קונסולה",
        "מכונת כביסה", "מייבש כביסה", "מדיח כלים", "תנור", "מיקרוגל", "שואב אבק", "שואב רובוטי", "מקרן", "רמקול",
        "מדפסת", "מסך מחשב", "טאבלט", "מקלדת", "עכבר", "נתב", "רחפן", "קורקינט חשמלי", "מכונת קפה", "קומקום",
        "בלנדר", "מיקסר", "טוסטר", "מגהץ", "מאוורר", "מקפיא", "כיריים", "קולט אדים", "מצלמת אבטחה", "אוזניות גיימינג",
        "אייפון", "גלקסי", "אייפד", "מקבוק", "פלייסטיישן", "אקסבוקס", "גופרו", "קינדל", "airpods", "apple watch")]


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--show", type=int, default=20)
    a = ap.parse_args(argv)
    os.environ["CATALOG_DB"] = os.path.abspath(a.db)
    sys.path.insert(0, ROOT)
    from catalog import forms, index, meaning
    if not meaning.ENABLED:
        print("the taxonomy classifier is not available")
        return 1
    index.load()
    typer = meaning.TYPER
    bad = []
    for vertical, word in WORDS:
        results = index.search(word, 12, vertical=vertical, group_models=True)
        faults = []
        if not results:
            faults.append("no results")
        marks = [m for m in forms.standard_marks(word) if " " not in m] if forms.ENABLED else []
        for h in results[:5]:
            tid, role = typer.classify(h["title"], h.get("price") or 0.0)
            if role in ("accessory", "part") or (tid in typer.accessory_like and role != "product"):
                faults.append("%s (%s/%s)" % (h["title"][:50], tid, role))
            elif marks and set(index._words(h["title"])) & set(marks):     # "מחשב השקיה" is not what "מחשב" means
                faults.append("%s (not the standard kind)" % h["title"][:50])
        if faults:
            bad.append((word, faults))
    ok = len(WORDS) - len(bad)
    print("device words: %d of %d show the device itself in the first five (%.0f%%)" % (ok, len(WORDS), 100.0 * ok / len(WORDS)))
    for word, faults in bad[:a.show]:
        print("  %-16s %s" % (word, " ; ".join(faults[:3])))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
