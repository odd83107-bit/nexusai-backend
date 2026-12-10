# -*- coding: utf-8 -*-
"""Vocabulary: dish types, cuisines, sizes, cities. Rules only."""
import re

# type -> words that name it in a dish title (first hit wins, order matters)
DISH_TYPES = [
    ("פיצה", ["פיצה", "פיצות", "מגש פיצה", "pizza"]),
    ("המבורגר", ["המבורגר", "בורגר", "צ'יזבורגר", "ציזבורגר", "burger", "וופר"]),
    ("סושי", ["סושי", "מאקי", "ניגירי", "סשימי", "אינסייד אאוט", "קומבינציה", "~רול", "sushi"]),
    ("שווארמה", ["שווארמה", "שוארמה"]),
    ("פלאפל", ["פלאפל"]),
    ("שניצל", ["שניצל", "שניצלונים"]),
    ("חומוס", ["חומוס"]),
    ("סביח", ["סביח"]),
    ("פסטה", ["פסטה", "ספגטי", "פנה ", "רביולי", "ניוקי", "פטוצ'יני", "לזניה"]),
    ("סלט", ["סלט"]),
    ("טוסט", ["טוסט"]),
    ("כריך", ["כריך", "סנדוויץ", "סנדביץ", "בגט "]),
    ("נודלס", ["נודלס", "פאד תאי", "מוקפץ", "אטריות"]),
    ("שקשוקה", ["שקשוקה"]),
    ("ארוחת בוקר", ["ארוחת בוקר", "בוקר ישראלי"]),
    ("סטייק", ["סטייק", "אנטריקוט"]),
    ("קבב", ["קבב"]),
    ("ג'חנון", ["ג'חנון", "גחנון"]),
    ("מלאווח", ["מלאווח", "מלוואח"]),
    ("בורקס", ["בורקס"]),
    ("גלידה", ["גלידה", "גלידת"]),
    ("קפה", ["קפה הפוך", "אספרסו", "קפוצ'ינו", "אמריקנו"]),
]
# what a shopper may type -> dish type
QUERY_ALIASES = {"פיצות": "פיצה", "בורגר": "המבורגר", "המבורגרים": "המבורגר", "שוארמה": "שווארמה",
                 "סלטים": "סלט", "פסטות": "פסטה", "סנדוויץ": "כריך", "סנדוויץ'": "כריך", "גחנון": "ג'חנון"}
# categories that are never the dish itself
SIDE_CATEGORIES = ["שתי", "רטב", "תוספ", "קינוח", "משקאות", "בקבוק", "מתנה", "gift", "אביזר", "נלוו"]
# words in a title that mean it is an add-on, not the dish
SIDE_WORDS = ["רוטב", "תוספת ל", "תוספת:", "שובר", "גיפט", "הטבת", "לחמניות", "ילדים", "בהרכבה"]

SIZES = {
    "משפחתית": ["משפחתית", "משפחתי", " L", "XL", "ענקית", "גדולה"],
    "אישית": ["אישית", "אישי", "קטנה", " S"],
    "זוגית": ["זוגית", "זוגי", "בינונית", " M"],
}

CUISINES = {"איטלקי": "איטלקי", "איטלקית": "איטלקי", "אסייתי": "אסייתי", "אסייתית": "אסייתי", "יפני": "אסייתי",
            "סיני": "אסייתי", "תאילנדי": "אסייתי", "מזרחי": "מזרחי", "בשרים": "בשרים", "בשרי": "בשרים",
            "חלבי": "חלבי", "דגים": "דגים", "טבעוני": "טבעוני", "בריא": "בריא", "מקסיקני": "מקסיקני", "הודי": "הודי"}

CITIES = ["תל אביב", "ירושלים", "חיפה", "פתח תקווה", "ראשון לציון", "אשדוד", "נתניה", "באר שבע", "בני ברק", "חולון",
          "רמת גן", "אשקלון", "רחובות", "בת ים", "בית שמש", "כפר סבא", "הרצליה", "חדרה", "מודיעין", "נצרת", "לוד",
          "רמלה", "רעננה", "גבעתיים", "הוד השרון", "ראש העין", "קריית גת", "נהריה", "אילת", "עפולה", "קריית אתא",
          "אום אל פחם", "טבריה", "נס ציונה", "יבנה", "אלעד", "רמת השרון", "כרמיאל", "קריית מוצקין", "קריית ים",
          "קריית ביאליק", "קריית אונו", "אור יהודה", "יהוד", "מעלה אדומים", "צפת", "דימונה", "נתיבות", "אופקים",
          "שדרות", "גבעת שמואל", "קריית שמונה", "עכו", "זכרון יעקב", "שוהם", "גדרה", "מבשרת ציון", "ביתר עילית",
          "מודיעין עילית", "טירת הכרמל", "נשר", "יקנעם", "כפר יונה", "גני תקווה", "אריאל", "ערד"]
CITY_ALIASES = {"פתח תקוה": "פתח תקווה", "פ\"ת": "פתח תקווה", "פת": "פתח תקווה", "ת\"א": "תל אביב", "תא": "תל אביב",
                "תל אביב יפו": "תל אביב", "תל-אביב": "תל אביב", "תל אביב-יפו": "תל אביב", "ראשל\"צ": "ראשון לציון",
                "ב\"ש": "באר שבע", "קרית גת": "קריית גת", "קרית אתא": "קריית אתא", "קרית אונו": "קריית אונו",
                "קרית מוצקין": "קריית מוצקין", "קרית ים": "קריית ים", "קרית ביאליק": "קריית ביאליק",
                "קרית שמונה": "קריית שמונה", "מודיעין מכבים רעות": "מודיעין", "יהוד מונוסון": "יהוד"}


def norm(s):
    s = (s or "").replace("־", " ").replace("-", " ").replace("׳", "'").replace("״", '"')
    return re.sub(r"\s+", " ", s).strip()


def canon_city(s):
    s = norm(s)
    return CITY_ALIASES.get(s, s)


def find_city(text):
    """Longest city name that appears in the text (with or without a one-letter prefix). Returns (city, matched text)."""
    t = " " + norm(text) + " "
    names = sorted(set(CITIES) | set(CITY_ALIASES), key=len, reverse=True)
    for name in names:
        n = norm(name)
        m = re.search(r"(?<![א-ת])[בלמ]?%s(?![א-ת])" % re.escape(n), t)
        if m:
            return canon_city(n), m.group(0)
    return None, None


def city_of_address(address):
    return find_city(address or "")[0]


def _has(text, word):
    """A word marked ~ must stand alone ("~רול" matches "רול סלמון", not "אגרול")."""
    if word.startswith("~"):
        return re.search(r"(?<![א-ת])%s(?![א-ת])" % re.escape(word[1:]), text) is not None
    return word.strip() in text


def dish_type(name, category=""):
    n = " " + norm(name) + " "
    c = norm(category)
    if any(w in c for w in SIDE_CATEGORIES) or any(w in n for w in SIDE_WORDS):
        return None
    for t, words in DISH_TYPES:
        if any(_has(n, w) for w in words):
            return t
    for t, words in DISH_TYPES:          # fall back on the category ("פיצות" -> a margherita is a pizza)
        if any(_has(" " + c + " ", w) for w in words):
            return t
    return None


def size_of(name):
    n = " " + norm(name) + " "
    for size, words in SIZES.items():
        if any(w in n for w in words):
            return size
    return None


def kosher_level(label):
    """None unknown, 0 not kosher, 1 kosher, 2 mehadrin / badatz."""
    if label is None:
        return None
    l = norm(label)
    if not l or "לא כשר" in l:
        return 0
    if "מהדרין" in l or "בד\"ץ" in l or "בדץ" in l or "בד''ץ" in l:
        return 2
    return 1 if "כשר" in l else 0
