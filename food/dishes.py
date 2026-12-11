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
SIDE_WORDS = ["רוטב", "תוספת ל", "תוספת על", "תוספת:", "שובר", "גיפט", "הטבת", "לחמניות", "ילדים", "בהרכבה",
              "לחם שום", "קרואסון", "ספרינג", "אגרול", "סמבוסק", "1 יח", "2 יח", "יחידה אחת", "בצק ", "בצק\"", "להכנה", "קפוא"]

SIZES = {
    "משפחתית": ["משפחתית", "משפחתי", " L ", "XL", "ענקית", "גדולה"],
    "אישית": ["אישית", "אישי", "קטנה", " S ", "משולש"],
    "זוגית": ["זוגית", "זוגי", "בינונית", " M "],
}

# a named cuisine -> words that mark its dishes or restaurants (the marketplace has no page for these)
CUISINE_WORDS = {
    "סיני": ["סיני", "סין", "ווק", "וונטון", "דים סאם", "צ'או", "מוקפץ", "נודלס", "אטריות", "קונג פאו", "שזוואן", "חמוצה חריפה", "פו יונג", "שנגחאי", "דרקון", "פנדה", "צ'יינה"],
    "יפני": ["יפני", "סושי", "מאקי", "ניגירי", "סשימי", "רמן", "טמפורה", "אודון", "יאקיטורי", "טריאקי"],
    "תאילנדי": ["תאילנדי", "פאד תאי", "טום יאם", "טום קא", "קארי ירוק", "קארי אדום", "סאטה"],
    "הודי": ["הודי", "טיקה", "מסאלה", "נאן", "בירייני", "תנדורי", "קארי", "סמוסה"],
    "מקסיקני": ["מקסיקני", "בוריטו", "טאקו", "נאצ'וס", "קסדיה", "גואקמולי", "פחיטה"],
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
CITY_ALIASES = {"ירושלם": "ירושלים", "ירושליים": "ירושלים", "פתח תיקווה": "פתח תקווה", "פתח תיקוה": "פתח תקווה",
                "תל אבי": "תל אביב", "ראשון": "ראשון לציון", "באר שבעה": "באר שבע", "חייפה": "חיפה",
                "פתח תקוה": "פתח תקווה", "פ\"ת": "פתח תקווה", "פת": "פתח תקווה", "ת\"א": "תל אביב", "תא": "תל אביב",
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


# an area a shopper names instead of a town: the towns we search for it
REGIONS = {
    "קריות": ["קריית מוצקין", "קריית ביאליק", "קריית ים", "קריית אתא"],
    "גוש דן": ["תל אביב", "רמת גן", "גבעתיים", "בני ברק"],
    "השרון": ["הרצליה", "רעננה", "כפר סבא", "הוד השרון", "רמת השרון"],
    "המפרץ": ["קריית מוצקין", "קריית ביאליק", "קריית ים", "קריית אתא", "חיפה"],
}


def find_region(text):
    """-> (region, its towns, the matched text with its prefix letter) or (None, None, None)."""
    t = " " + norm(text) + " "
    for name, towns in REGIONS.items():
        m = re.search(r"(?<![א-ת])[בלמ]?%s(?![א-ת])" % re.escape(name), t)
        if m:
            return name, towns, m.group(0)
    return None, None, None


def city_of_address(address):
    return find_city(address or "")[0]


def _has(text, word):
    """A word marked ~ must stand alone ("~רול" matches "רול סלמון", not "אגרול")."""
    if word.startswith("~"):
        return re.search(r"(?<![א-ת])%s(?![א-ת])" % re.escape(word[1:]), text) is not None
    return word.strip() in text


PROMO = re.compile(r"\d\s*₪|₪\s*\d|\d\s*(?:ש\"ח|שח|שקל)|(?<![א-ת])ב\s?-?\s?\d|מבצע|הטבה|הטבת|1\s*\+\s*1|2\s*\+\s*1|קופון|בקני|ברכיש|מתנה|חינם|%")


def is_promo(name):
    """A deal or promotion line ("פיצה מרגריטה משפחתית ב 24.1 ₪"), not a dish with a menu price."""
    return PROMO.search(norm(name)) is not None


def is_side(name, category=""):
    """An add-on, a drink, a dessert, a sauce, a deal line: never "the dish" of a cuisine search."""
    n = " " + norm(name) + " "
    return any(w in norm(category) for w in SIDE_CATEGORIES) or any(w in n for w in SIDE_WORDS) or is_promo(name)


def dish_match(name, category=""):
    """-> (dish type or None, matched by the dish's own name?)"""
    n = " " + norm(name) + " "
    c = norm(category)
    if any(w in c for w in SIDE_CATEGORIES) or any(w in n for w in SIDE_WORDS) or is_promo(name):
        return None, False
    for t, words in DISH_TYPES:
        if any(_has(n, w) for w in words):
            return t, True
    for t, words in DISH_TYPES:          # fall back on the category ("פיצות" -> a margherita is a pizza)
        if any(_has(" " + c + " ", w) for w in words):
            return t, False
    return None, False


def dish_type(name, category=""):
    return dish_match(name, category)[0]


# cities a restaurant may reasonably deliver to from its own city
NEIGHBOURS = {
    "תל אביב": ["רמת גן", "גבעתיים", "בני ברק", "חולון", "בת ים", "רמת השרון", "הרצליה"],
    "פתח תקווה": ["בני ברק", "רמת גן", "גבעת שמואל", "קריית אונו", "ראש העין", "יהוד", "גני תקווה", "הוד השרון"],
    "ירושלים": ["מבשרת ציון", "מעלה אדומים"],
    "חיפה": ["נשר", "טירת הכרמל", "קריית אתא", "קריית מוצקין", "קריית ים", "קריית ביאליק"],
    "באר שבע": [],
    "ראשון לציון": ["חולון", "בת ים", "נס ציונה", "רחובות"],
    "רמת גן": ["תל אביב", "גבעתיים", "בני ברק", "פתח תקווה", "קריית אונו"],
}


def serves(rest_city, city):
    """True / False when the restaurant's own city is known, None when it is not."""
    if not rest_city:
        return None
    rest_city = canon_city(rest_city)
    return rest_city == city or rest_city in NEIGHBOURS.get(city, []) or city in NEIGHBOURS.get(rest_city, [])


LESSER = ["בודד", "אוניגירי", "חצי ", "מיני ", "קטן ", "קטנה ", "ניגירי", "טעימה", "נשנוש", "ביס ", "יח' ", "יחידות", "לילד"]


# the least a main dish of a type costs in Israel; under it the item is a piece, a side or a snack
MAIN_FLOOR = {"סושי": 32, "המבורגר": 32, "שווארמה": 35, "שניצל": 32, "פסטה": 38, "פיצה": 28, "סלט": 28,
              "סטייק": 60, "כריך": 28, "נודלס": 32, "פלאפל": 20}


def clean_name(name):
    """A menu number in front of the name ("603. מאקי צמחוני") is the restaurant's code, not part of the dish."""
    return re.sub(r"^\s*\d{1,4}\s*[.)]\s*", "", name or "").strip()


def is_lesser(name):
    """A half portion, a small one or single pieces: a real dish, but not what "a shawarma" means."""
    n = " " + norm(name) + " "
    return any(w in n for w in LESSER)


_DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]


def local_now(now):
    """(weekday 0=Monday, minutes since midnight) in Israel."""
    import time as _t
    try:
        from zoneinfo import ZoneInfo
        import datetime as _d
        d = _d.datetime.fromtimestamp(now, ZoneInfo("Asia/Jerusalem"))
        return d.weekday(), d.hour * 60 + d.minute
    except Exception:
        t = _t.gmtime(now + 2 * 3600)                    # no tz database: winter time
        return t.tm_wday, t.tm_hour * 60 + t.tm_min


def open_now(hours, now):
    """True / False from a list like ["Su 11:00-21:00", ...]; None when the hours are unknown."""
    if not hours:
        return None
    wd, mins = local_now(now)
    for h in hours:
        m = re.match(r"^(\w\w)\s+(\d{1,2}):(\d\d)-(\d{1,2}):(\d\d)$", h.strip())
        if not m or m.group(1) not in _DAYS:
            continue
        day = _DAYS.index(m.group(1))
        start, end = int(m.group(2)) * 60 + int(m.group(3)), int(m.group(4)) * 60 + int(m.group(5))
        if end <= start:
            end += 24 * 60                               # past midnight ("08:30-00:00")
        if day == wd and start <= mins < end:
            return True
        if (day + 1) % 7 == wd and mins + 24 * 60 < end:  # yesterday's late hours
            return True
    return False


def size_of(name):
    n = " " + norm(name) + " "
    for hebrew in (True, False):         # a written word ("בינונית") decides before a letter code ("L")
        for size, words in SIZES.items():
            if any(w in n for w in words if bool(re.search(r"[א-ת]", w)) == hebrew):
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
