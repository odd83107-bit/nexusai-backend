# -*- coding: utf-8 -*-
"""Shopper text -> structured food query. Rules only, no model call."""
import re

from .dishes import CUISINE_WORDS, CUISINES, DISH_TYPES, QUERY_ALIASES, SIZES, find_city, norm

STOP = {"אוכל", "מסעדה", "מסעדות", "משהו", "מנה", "משלוח", "למשלוח", "משלוחים", "הזמנה", "להזמין", "רוצה", "אני", "של", "עם", "את", "הכי", "זול", "זולה",
        "בזול", "טוב", "טובה", "עד", "שקל", "שקלים", "ש\"ח", "שח", "₪", "ל", "ב", "באזור", "ליד", "כשר", "כשרה",
        "מהדרין", "איסוף", "עצמי", "טייק", "אווי", "לרחוב", "רחוב", "ברחוב", "בעיר", "עכשיו", "פתוח"}


def parse(text):
    t = norm(text)
    q = {"raw": text, "dish_type": None, "size": None, "cuisine": None, "city": None, "street": None,
         "kosher": None, "budget": None, "mode": "delivery", "free_delivery": False, "words": []}
    rest = t

    m = re.search(r"(?:עד|מתחת ל|פחות מ)\s*-?\s*(\d{1,4})(?:\s*(?:שקלים|שקל|ש\"ח|שח|₪))?", rest) or \
        re.search(r"(\d{1,4})\s*(?:שקלים|שקל|ש\"ח|שח|₪)", rest)
    if m:
        q["budget"] = float(m.group(1))
        rest = rest.replace(m.group(0), " ")

    m = re.search(r"משלוח(?:ים)? חינם|בלי דמי משלוח|ללא דמי משלוח", rest)
    if m:
        q["free_delivery"] = True
        rest = rest.replace(m.group(0), " ")

    if re.search(r"מהדרין|בד\"ץ|בדץ", rest):
        q["kosher"] = 2
    elif re.search(r"(?<![א-ת])כשר(ה|ים)?(?![א-ת])", rest):
        q["kosher"] = 1
    if re.search(r"איסוף|טייק ?אווי|take ?away|לאסוף", rest, re.I):
        q["mode"] = "pickup"

    city, matched = find_city(rest)
    if city:
        q["city"] = city
        rest = rest.replace(matched.strip(), " ", 1)
    m = re.search(r"(?:ליד|באזור|קרוב ל)\s*([א-ת\"']{2,}(?:\s+\d{1,3})?)", rest)
    if m and not find_city(m.group(1))[0]:
        q["street"] = m.group(1).strip()                  # "ליד דיזנגוף": a place hint, not a dish word
        rest = rest.replace(m.group(0), " ")
    m = re.search(r"(?:ל|ב)?רחוב\s+([א-ת\"' ]+?\s*\d{0,3})(?=\s*(?:,|$|ב[א-ת]|עד|כשר))", rest + " ")
    if m:
        q["street"] = m.group(1).strip()
        rest = rest.replace(m.group(0), " ")

    padded = " " + rest + " "
    for alias, t_ in QUERY_ALIASES.items():
        if re.search(r"(?<![א-ת])%s(?![א-ת])" % re.escape(alias), padded):
            q["dish_type"] = t_
            rest = rest.replace(alias, " ")
            break
    if not q["dish_type"]:
        for t_, words in DISH_TYPES:
            hit = next((w.strip("~ ") for w in words if re.search(r"(?<![א-ת])%s" % re.escape(w.strip("~ ")), padded)), None)
            if hit:
                q["dish_type"] = t_
                rest = rest.replace(hit, " ")
                break
    for size, words in SIZES.items():
        hit = next((w for w in words if w.strip() and re.search(r"[א-ת]", w) and w in padded), None)
        if hit:
            q["size"] = size
            rest = rest.replace(hit, " ")
            break
    q["cuisine_words"] = None
    for word, cuisine in CUISINES.items():
        if re.search(r"(?<![א-ת])%s(?![א-ת])" % word, padded):
            q["cuisine"] = cuisine
            rest = rest.replace(word, " ")
            break
    for word, marks in CUISINE_WORDS.items():            # "אוכל סיני": the dishes themselves must look Chinese
        if re.search(r"(?<![א-ת])%s(?![א-ת])" % word, padded):
            q["cuisine"] = q["cuisine"] or "אסייתי"
            q["cuisine_words"] = marks
            rest = rest.replace(word, " ")
            break

    q["words"] = [w for w in re.split(r"[\s,.!?]+", rest) if len(w) > 1 and w not in STOP and not w.isdigit()]
    return q
