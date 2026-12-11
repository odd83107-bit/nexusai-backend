"""Fashion, shoes and sports: what a product is (brand, colour, gender, type, sizes, identity) and what a query asks for.

`index.py` keeps electronics and apparel in two separate indexes. This module holds the apparel knowledge:
dictionaries (Hebrew and Latin spellings), reading a store's raw facts (`Product.attrs`), the identity that lets the
same item be recognised across stores, and the reading of a shopper's query. No I/O, standard library only.

Identity, most reliable first — and nothing weaker than these is ever used to put two stores' products together:
  1. the manufacturer's style code, cleaned by a rule for that brand (Adidas IF6490, Nike CW2288-111, ...);
  2. for a brand without a rule: the store's SKU, when it looks like a manufacturer code and is identical;
  3. brand + model name in Latin letters + colour + gender, all of them known.
A product with no known brand (a store's own label) gets no identity and is never grouped.
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from urllib.parse import unquote

from . import taxo

# ── spelling dictionaries ────────────────────────────────────────────────────────────────────────────────────────

# canonical brand -> every way it is written (lower case; Hebrew without geresh, as the tokenizer leaves it)
BRANDS: dict[str, tuple[str, ...]] = {
    "adidas": ("adidas", "adidas originals", "אדידס", "אדידס אוריגינלס"),
    "nike": ("nike", "נייקי", "נייק", "nike sb", "nike sportswear"),
    "jordan": ("jordan", "air jordan", "גורדן", "גורדאן"),
    "puma": ("puma", "פומה"),
    "new balance": ("new balance", "newbalance", "ניו באלאנס", "ניו בלאנס", "ניובאלאנס", "ניו באלנס"),
    "asics": ("asics", "אסיקס"),
    "reebok": ("reebok", "ריבוק"),
    "skechers": ("skechers", "סקצרס", "סקטשרס", "סקאצרס"),
    "under armour": ("under armour", "underarmour", "אנדר ארמור", "אנדר ארמר"),
    "levis": ("levis", "levi s", "levi", "ליוויס", "ליווייס", "לויס", "ליויס"),
    "converse": ("converse", "קונברס"),
    "vans": ("vans", "ואנס", "וואנס"),
    "kenneth cole": ("kenneth cole", "קנת קול"),
    "ray ban": ("ray ban", "rayban", "ray-ban", "ריי באן", "רייבאן", "רייבן", "ריבאן"),
    "gucci": ("gucci", "גוצי", "גוטשי"),
    "outdoor revolution": ("outdoor revolution",),
    # chains whose own label is the brand: "פוקס" must find Fox, not a video game
    "fox": ("fox", "פוקס"), "renuar": ("renuar", "רנואר"), "castro": ("castro", "קסטרו"), "delta": ("delta", "דלתא"),
    "honigman": ("honigman", "הוניגמן"), "carters": ("carters", "carter s", "קרטרס"),
    "factory 54": ("factory 54", "factory54", "פקטורי 54", "פקטורי"),
    "hey dude": ("hey dude", "heydude", "היי דוד"),
    "crocs": ("crocs", "קרוקס"),
    "hoka": ("hoka", "hoka one one", "הוקה"),
    "saucony": ("saucony", "סאקוני", "סקוני"),
    "on": ("on running", "on cloud", "on_cloud", "און ראנינג", "און קלאוד"),
    "brooks": ("brooks", "ברוקס"),
    "mizuno": ("mizuno", "מיזונו"),
    "salomon": ("salomon", "סלומון"),
    "merrell": ("merrell", "מירל", "מרל"),
    "columbia": ("columbia", "קולומביה"),
    "the north face": ("the north face", "north face", "tnf", "נורת פייס", "דה נורת פייס"),
    "timberland": ("timberland", "טימברלנד"),
    "dr martens": ("dr martens", "dr. martens", "drmartens", "doc martens", "דר מרטינס", "דוקטור מרטינס", "מרטינס"),
    "birkenstock": ("birkenstock", "בירקנשטוק"),
    "ugg": ("ugg", "האג", "אג"),
    "fila": ("fila", "פילה"),
    "lacoste": ("lacoste", "לקוסט"),
    "tommy hilfiger": ("tommy hilfiger", "tommy jeans", "tommy", "טומי הילפיגר", "טומי"),
    "calvin klein": ("calvin klein", "calvin klein jeans", "ck", "קלווין קליין", "קלוין קליין"),
    "ralph lauren": ("ralph lauren", "polo ralph lauren", "ראלף לורן", "פולו ראלף לורן"),
    "diesel": ("diesel", "דיזל"),
    "guess": ("guess",),
    "hugo": ("hugo", "hugo boss", "boss", "הוגו בוס", "בוס"),
    "armani": ("armani", "armani exchange", "emporio armani", "ea7", "ארמני"),
    "michael kors": ("michael kors", "מייקל קורס"),
    "gant": ("gant", "גאנט"),
    "g-star": ("g-star", "g star", "gstar", "גי סטאר"),
    "lee": ("lee jeans",),
    "wrangler": ("wrangler", "רנגלר"),
    "replay": ("replay", "ריפליי"),
    "pepe jeans": ("pepe jeans", "פפה גינס"),
    "karl lagerfeld": ("karl lagerfeld", "קרל לגרפלד"),
    "new era": ("new era", "ניו ארה"),
    "champion": ("champion", "צמפיון"),
    "ellesse": ("ellesse", "אלסה"),
    "kappa": ("kappa", "קאפה"),
    "umbro": ("umbro", "אומברו"),
    "diadora": ("diadora", "דיאדורה"),
    "lotto": ("lotto", "לוטו"),
    "speedo": ("speedo", "ספידו"),
    "arena": ("arena",),
    "wilson": ("wilson", "וילסון"),
    "babolat": ("babolat", "בבולט"),
    "palladium": ("palladium", "פלדיום"),
    "blundstone": ("blundstone", "בלנדסטון"),
    "havaianas": ("havaianas", "הוויאנס"),
    "reef": ("reef",),
    "teva": ("teva", "טבע נאות"),
    "ecco": ("ecco", "אקו"),
    "geox": ("geox", "גיאוקס"),
    "clarks": ("clarks", "קלארקס"),
    "steve madden": ("steve madden", "סטיב מאדן", "סטיב מדן"),
    "altra": ("altra", "אלטרה"),
    "carhartt": ("carhartt", "קארהארט"),
    "superdry": ("superdry", "סופרדריי"),
    "desigual": ("desigual", "דזיגואל"),
    "balr": ("balr", ".balr"),
    "represent": ("represent",),
    "sprayground": ("sprayground", "ספריי גראונד"),
    "samsonite": ("samsonite", "סמסונייט"),
    "american tourister": ("american tourister", "אמריקן טוריסטר"),
    "delsey": ("delsey", "דלסי"),
    "oakley": ("oakley", "אוקלי"),
    "garmin": ("garmin", "גרמין"),
    "kipsta": ("kipsta",),
    "le coq sportif": ("le coq sportif", "לה קוק ספורטיף"),
    "lululemon": ("lululemon", "לולולמון"),
    "alo": ("alo yoga",),
    "bobux": ("bobux",),
    "xero": ("xero shoes", "xero"),
    "tavi noir": ("tavi noir",),
    "sloggi": ("sloggi", "סלוגי"),
}

COLOURS: dict[str, tuple[str, ...]] = {
    "black": ("black", "שחור", "שחורה", "שחורים", "שחורות", "blk", "bbk", "noir", "nero", "triple black"),
    "white": ("white", "לבן", "לבנה", "לבנים", "לבנות", "wht", "ivory", "off white", "offwhite", "אופוויט", "שמנת", "cream", "קרם", "bone"),
    "grey": ("grey", "gray", "אפור", "אפורה", "אפורים", "אפורות", "gry", "charcoal", "פחם", "silver", "כסף", "כסוף", "anthracite", "אנטרציט"),
    "blue": ("blue", "כחול", "כחולה", "כחולים", "כחולות", "navy", "נייבי", "royal", "רויאל", "תכלת", "denim blue", "indigo", "אינדיגו", "טורקיז", "turquoise", "teal"),
    "red": ("red", "אדום", "אדומה", "אדומים", "אדומות", "בורדו", "burgundy", "bordeaux", "maroon", "wine", "יין"),
    "green": ("green", "ירוק", "ירוקה", "ירוקים", "ירוקות", "olive", "זית", "חאקי", "khaki", "mint", "מנטה", "sage"),
    "yellow": ("yellow", "צהוב", "צהובה", "צהובים", "צהובות", "חרדל", "mustard", "lemon"),
    "orange": ("orange", "כתום", "כתומה", "כתומים", "כתומות", "coral", "קורל", "אפרסק", "peach"),
    "pink": ("pink", "ורוד", "ורודה", "ורודים", "ורודות", "rose", "פוקסיה", "fuchsia", "פודרה"),
    "purple": ("purple", "סגול", "סגולה", "סגולים", "סגולות", "lilac", "לילך", "violet", "lavender", "לבנדר"),
    "brown": ("brown", "חום", "חומה", "חומים", "חומות", "tan", "קאמל", "camel", "chocolate", "שוקולד", "mocha", "מוקה", "קוניאק"),
    "beige": ("beige", "בז", "sand", "חול", "nude", "ניוד", "taupe", "stone", "אבן", "oatmeal"),
    "gold": ("gold", "זהב", "מוזהב"),
    "multi": ("multi", "multicolor", "multicolour", "צבעוני", "צבעונית", "מולטי"),
}

GENDERS: dict[str, tuple[str, ...]] = {
    "women": ("women", "womens", "woman", "wmns", "ladies", "female", "נשים", "אישה", "אשה", "נשי", "נשית", "נשיות", "לאישה", "wmn"),
    "men": ("men", "mens", "man", "male", "גברים", "גבר", "גברי", "גברית", "לגבר"),
    "kids": ("kids", "kid", "junior", "jr", "youth", "boys", "girls", "boy", "girl", "infant", "toddler", "baby", "gs", "ps", "td",
             "ילדים", "ילדות", "ילד", "ילדה", "בנים", "בנות", "נוער", "תינוקות", "תינוק", "תינוקת", "פעוטות", "נערים", "נערות",
             "בייבי", "ניו בורן", "ניובורן", "newborn", "פעוט", "פעוטה"),
    "unisex": ("unisex", "יוניסקס"),
}

# canonical product type -> spellings. Hebrew construct forms ("שמלת", "נעלי") count as the type itself.
TYPES: dict[str, tuple[str, ...]] = {
    "shoes": ("shoes", "shoe", "footwear", "נעל", "נעלי", "נעליים", "נעלים"),
    "sneakers": ("sneakers", "sneaker", "סניקרס", "סניקר", "סניקרסים", "נעלי ספורט", "נעלי סניקרס", "נעל ספורט"),
    "boots": ("boots", "boot", "מגף", "מגפי", "מגפיים", "מגפונים", "מגפון"),
    "sandals": ("sandals", "sandal", "סנדל", "סנדלי", "סנדלים"),
    "flipflops": ("flip flops", "flipflops", "flip flop", "slides", "slide", "כפכף", "כפכפי", "כפכפים", "נעלי אצבע", "כפכפי אצבע", "סליידס", "סלייד"),
    "slippers": ("slippers", "slipper", "נעלי בית", "נעל בית"),
    "heels": ("heels", "pumps", "נעלי עקב", "עקבים", "נעלי ערב"),
    "flats": ("ballerina", "ballerinas", "flats", "בלרינה", "בלרינות", "נעלי בובה", "נעליים שטוחות"),
    "loafers": ("loafers", "loafer", "moccasin", "moccasins", "מוקסין", "מוקסינים", "לואפר", "לואפרים"),
    "clog": ("clog", "clogs", "קלוג", "קלוגים"),
    "running": ("running", "ריצה", "ריצת", "run"),
    "walking": ("walking", "הליכה"),
    "training": ("training", "אימון", "אימונים", "gym", "כושר"),
    "football": ("football", "soccer", "כדורגל", "קטרגל"),
    "basketball": ("basketball", "כדורסל"),
    "tennis": ("tennis", "טניס"),
    "hiking": ("hiking", "trekking", "hike", "טיולים", "טיול", "הרים", "טרקים", "טרק", "הייקינג"),
    "trail": ("trail", "שטח"),
    "work": ("safety", "עבודה", "בטיחות"),
    "jeans": ("jeans", "jean", "denim", "גינס", "גינסים", "דנים", "מכנסי גינס", "מכנס גינס"),
    "pants": ("pants", "trousers", "מכנס", "מכנסי", "מכנסיים", "מכנסים"),
    "shorts": ("shorts", "שורט", "שורטס", "שורטים", "מכנסיים קצרים", "מכנס קצר", "ברמודה"),
    "tights": ("tights", "leggings", "legging", "טייץ", "טייצים", "לגינס"),
    "dress": ("dress", "dresses", "שמלה", "שמלת", "שמלות"),
    "skirt": ("skirt", "חצאית", "חצאיות"),
    "tshirt": ("t-shirt", "tshirt", "t shirt", "tee", "טישירט", "טי שירט", "טי-שירט", "טישרט", "חולצת טי", "חולצות טי"),
    "shirt": ("shirt", "shirts", "חולצה", "חולצת", "חולצות"),
    "polo": ("polo shirt", "חולצת פולו"),
    "top": ("tank top", "טופ", "טופים", "גופיה", "גופייה", "גופיית", "גופיות"),
    "hoodie": ("hoodie", "hoodies", "hoody", "sweatshirt", "קפוצון", "קפוצונים", "סווטשירט", "סווטשרט", "סוויטשירט", "סווצר"),
    "sweater": ("sweater", "knit", "cardigan", "סוודר", "סוודרים", "סריג", "קרדיגן"),
    "jacket": ("jacket", "זקט", "גקט", "גקטים", "זקטים", "בלייזר", "blazer"),
    "coat": ("coat", "parka", "מעיל", "מעילי", "מעילים", "פארקה"),
    "vest": ("vest", "וסט", "ווסט", "אפודה"),
    "jumpsuit": ("jumpsuit", "overall", "אוברול", "אוברולים", "סרבל", "סרבלים"),
    "bodysuit": ("bodysuit", "בגד גוף", "בגדי גוף"),
    "suit": ("suit", "חליפה", "חליפת", "חליפות"),
    "tracksuit": ("tracksuit", "אימונית", "אימוניות", "טרנינג"),
    "swimwear": ("swimsuit", "swimwear", "bikini", "בגד ים", "בגדי ים", "ביקיני"),
    "underwear": ("underwear", "boxer", "boxers", "briefs", "תחתון", "תחתונים", "תחתוני", "בוקסר", "בוקסרים"),
    "bra": ("bra", "חזיה", "חזייה", "חזיית", "חזיות"),
    "pajamas": ("pajamas", "pyjamas", "פיגמה", "פיגמות"),
    "socks": ("socks", "sock", "גרב", "גרבי", "גרביים", "גרבים"),
    "backpack": ("backpack", "backpacks", "rucksack", "תיק גב", "תיקי גב", "תרמיל", "תרמילים", "ילקוט", "ילקוטים"),
    "bag": ("bag", "bags", "תיק", "תיקי", "תיקים"),
    "suitcase": ("suitcase", "luggage", "מזוודה", "מזוודות", "טרולי"),
    "wallet": ("wallet", "ארנק", "ארנקים"),
    "hat": ("hat", "cap", "beanie", "כובע", "כובעי", "כובעים"),
    "belt": ("belt", "חגורה", "חגורת", "חגורות"),
    "scarf": ("scarf", "צעיף", "צעיפים"),
    "gloves": ("gloves", "כפפות", "כפפה"),
    "sunglasses": ("sunglasses", "משקפי שמש"),
    "watch": ("watch", "שעון", "שעוני", "שעונים"),
    "ball": ("ball", "כדור", "כדורי"),
}
# a product of the first type is also one of the second: a search for shoes finds sneakers
IMPLIES = {"sneakers": "shoes", "boots": "shoes", "sandals": "shoes", "tshirt": "shirt", "polo": "shirt", "jeans": "pants",
           "heels": "shoes", "flats": "shoes", "loafers": "shoes", "backpack": "bag"}
# types that say nothing about which catalogue a query belongs to (electronics sells them too)
NEUTRAL_TYPES = {"watch", "bag", "training", "walking", "ball", "top", "work", "trail"}

# words meaning the same thing in a model name: how shoppers type it in Hebrew -> how titles write it
WORD_ALIASES = [
    ("air", "אייר"), ("force", "פורס"), ("max", "מקס"), ("samba", "סמבה"), ("gazelle", "גאזל", "גזל"), ("campus", "קמפוס"),
    ("superstar", "סופרסטאר", "סופרסטר"), ("stan", "סטן"), ("smith", "סמית"), ("spezial", "ספציאל", "ספיישל"), ("handball", "הנדבול"),
    ("dunk", "דאנק"), ("pegasus", "פגסוס", "פגאסוס"), ("clifton", "קליפטון"), ("bondi", "בונדי"), ("hurricane", "הוריקן"),
    ("guide", "גייד"), ("kayano", "קאיאנו", "קיאנו"), ("nimbus", "נימבוס"), ("cumulus", "קומולוס"),
    ("novablast", "נובהבלאסט", "נובבלאסט"), ("ultraboost", "אולטרהבוסט", "אולטרבוסט"), ("old", "אולד"), ("skool", "סקול"),
    ("chuck", "צאק"), ("taylor", "טיילור"), ("classic", "קלאסיק", "קלאסי"), ("club", "קלאב"), ("court", "קורט"), ("low", "לואו"),
    ("arahi", "ארהי"), ("mach", "מאך"), ("speedgoat", "ספידגואט"), ("cloud", "קלאוד"), ("cortez", "קורטז"), ("vomero", "וומרו"),
    ("revolution", "רבולושן"), ("palermo", "פלרמו"), ("speedcat", "ספידקט"), ("forum", "פורום"),
    ("adilette", "אדילט"), ("triumph", "טריומף"), ("kinvara", "קינברה"), ("ghost", "גוסט"), ("glycerin", "גליצרין"),
    ("wide", "רחב", "רחבה", "רחבות", "רחבים"), ("slip", "סליפ"), ("authentic", "אותנטיק"), ("ribcage", "ריבקייג"),
    ("superfly", "סופרפליי"), ("mercurial", "מרקוריאל"), ("predator", "פרדטור"), ("phantom", "פנטום"),
    ("rebound", "ריבאונד"), ("terrex", "טרקס", "טרקס"), ("arizona", "ארזונה"), ("alphabounce", "אלפאבאונס", "אלפאבונס"), ("walk", "ווק"), ("go", "גו"),
    ("lites", "לייטס", "דילייטס"), ("dlites", "דלייטס", "דילייטס"), ("suede", "סווייד", "סודה"), ("panda", "פנדה"), ("fresh", "פרש"), ("foam", "פום"),
    ("gel", "גל"), ("ערב", "evening"), ("פוך", "puffer"), ("speedcross", "ספידקרוס"), ("aviator", "אביאטור"), ("wayfarer", "וויפרר", "ויפרר"),
    ("dri", "דריי", "דרי"), ("fit", "פיט"), ("all", "אול"), ("star", "סטאר"), ("ride", "רייד", "ריד"), ("carina", "קארינה"), ("cali", "קאלי"), ("essentials", "אסנשלס"),
]

_PREFIXES = "לבהומש"
_NIKUD = re.compile(r"[֑-ׇ]")
_QUOTES = re.compile(r"[\"'׳״`’‘]")
_TOKEN = re.compile(r"[a-z0-9א-ת]+(?:[.][0-9]+)?")


def tokens(text: str) -> list[str]:
    """Lower-case words of a text: nikud and quote marks dropped ("ג'ינס" -> "גינס"), everything else splits words."""
    return _TOKEN.findall(_QUOTES.sub("", _NIKUD.sub("", (text or "").lower())))


def _phrase_table() -> dict[str, list[tuple[tuple[str, ...], str, str]]]:
    table: dict[str, list[tuple[tuple[str, ...], str, str]]] = {}
    for kind, source in (("brand", BRANDS), ("colour", COLOURS), ("gender", GENDERS), ("type", TYPES)):
        for canon, spellings in source.items():
            for spelling in spellings:
                words = tuple(tokens(spelling))
                if words:
                    table.setdefault(words[0], []).append((words, kind, canon))
    for entries in table.values():
        entries.sort(key=lambda e: -len(e[0]))                   # the longest phrase wins: "new balance" before "new"
    return table


_PHRASES = _phrase_table()
_BRAND_WORDS = {w for spellings in BRANDS.values() for s in spellings for w in tokens(s)}


def tag(words: list[str], prefixes: bool = True) -> list[tuple[str, str, int, int]]:
    """Dictionary phrases found in a word list: (kind, canonical name, start, end), left to right, never overlapping.
    A Hebrew one-letter prefix is looked through ("לנשים", "בשחור")."""
    found = []
    i, n = 0, len(words)
    while i < n:
        w = words[i]
        hit = None
        for form in ((w, w[1:]) if prefixes and len(w) >= 4 and w[0] in _PREFIXES and "א" <= w[1] <= "ת" else (w,)):
            for phrase, kind, canon in _PHRASES.get(form, ()):
                size = len(phrase)
                if size == 1 or (i + size <= n and tuple(words[i + 1:i + size]) == phrase[1:]):
                    hit = (kind, canon, i, i + size)
                    break
            if hit:
                break
        if hit:
            found.append(hit)
            i = hit[3]
        else:
            i += 1
    return found


@lru_cache(maxsize=100000)
def read(text: str, prefixes: bool = True) -> tuple:
    """`tag(tokens(text))` for the short texts that repeat in every product of a store: tags, categories, option values."""
    return tuple(tag(tokens(text), prefixes))


# ── sizes ────────────────────────────────────────────────────────────────────────────────────────────────────────

_LETTER_SIZES = {"xxs": "xxs", "2xs": "xxs", "xs": "xs", "xsmall": "xs", "s": "s", "small": "s", "m": "m", "medium": "m", "l": "l",
                 "large": "l", "xl": "xl", "xlarge": "xl", "xxl": "xxl", "2xl": "xxl", "xl2": "xxl", "xxxl": "3xl", "3xl": "3xl",
                 "xl3": "3xl", "xxxxl": "4xl", "4xl": "4xl", "xl4": "4xl", "5xl": "5xl", "xl5": "5xl", "6xl": "6xl"}
_FRACTION = re.compile(r"^(?:(\d{1,2})\s+(\d)\s*[/\\]\s*(\d)|(\d)\s*[/\\]\s*(\d)\s+(\d{1,2}))$")
_NUMBER = re.compile(r"^\d{1,3}(?:[.,]\d{1,2})?$")
_RANGE = re.compile(r"^(\d{1,3})\s*[-/]\s*(\d{1,3})$")
_SIZE_OPTION = re.compile(r"מיד|גודל|size", re.IGNORECASE)
_COLOUR_OPTION = re.compile(r"צבע|colou?r", re.IGNORECASE)
_GENDER_OPTION = re.compile(r"מגדר|מין|gender|gander|אישה או גבר|בנים|בנות", re.IGNORECASE)


@lru_cache(maxsize=50000)
def size_keys(label: str) -> tuple:
    """The sizes a store's label stands for, as search keys: "42" -> ["42"]; "42 2/3" and "42.7" -> ["42.67", "42"];
    "42.5" -> ["42.5"]; "XL" / "XLarge" -> ["xl"]; "39-40" -> ["39", "40"]; anything unreadable -> []."""
    text = _NIKUD.sub("", str(label or "")).strip().lower()
    text = re.sub(r"^(?:eu|eur|מידה|size)\s*", "", text)
    if not text:
        return ()
    if text in _LETTER_SIZES:
        return (_LETTER_SIZES[text],)
    m = _FRACTION.match(text)
    if m:
        whole, a, b = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(6), m.group(4), m.group(5))
        return (f"{int(whole) + int(a) / int(b):.2f}".rstrip("0").rstrip("."), str(int(whole))) if int(b) else ()
    if _NUMBER.match(text):
        value = float(text.replace(",", "."))
        if value == int(value):
            return (str(int(value)),)
        if abs(value * 2 - round(value * 2)) < 1e-9:
            return (f"{value:g}",)
        third = round((value - int(value)) * 3) / 3                 # "42.7" and "41.3" are 42 2/3 and 41 1/3
        return (f"{int(value) + third:.2f}".rstrip("0").rstrip("."), str(int(value)))
    m = _RANGE.match(text)
    if m and 0 < int(m.group(2)) - int(m.group(1)) <= 2:
        return (m.group(1), m.group(2))
    parts = re.split(r"\s*[/|]\s*", text)
    if len(parts) > 1 and all(p in _LETTER_SIZES for p in parts):
        return tuple(_LETTER_SIZES[p] for p in parts)
    return ()


def query_size(word: str) -> str | None:
    """A query word as a size key, when it can only be a size: "42", "42.5", "xl" (single letters need "מידה" before them)."""
    if word in _LETTER_SIZES and len(word) >= 2:
        return _LETTER_SIZES[word]
    if _NUMBER.match(word):
        value = float(word)
        if 17 <= value <= 56 and abs(value * 2 - round(value * 2)) < 1e-9:
            return f"{value:g}"
    return None


# ── identity: the manufacturer's style code, cleaned per brand ───────────────────────────────────────────────────

def _first(pattern: str, template: str):
    compiled = re.compile(pattern)

    def rule(code: str) -> str | None:
        m = compiled.search(code)
        return m.expand(template) if m else None
    return rule


# Each rule reads one upper-cased SKU / URL name and returns the code without the store's wrapping, or None.
_CODE_RULES = {
    # CW2288-111, CW2288111, CW2288-111070 (size appended), NIHQ2007004 (store prefix); old style 315122-111
    "nike": [_first(r"(?:^|[^A-Z0-9]|^NI)([A-Z]{2}\d{4})-?(\d{3})(?:\d{3})?(?![A-Z0-9])", r"\1-\2"),
             _first(r"(?:^|[^A-Z0-9])(\d{6})-(\d{3})(?:\d{3})?(?![A-Z0-9])", r"\1-\2")],
    # IF6490, HQ8708040 (size appended), ads-IF6490-36-2-3, ADKK1202 (store prefix)
    "adidas": [_first(r"(?:^|[^A-Z0-9]|^AD)([A-Z]{2}\d{4})(?![A-Z])", r"\1")],
    "reebok": [_first(r"(?:^|[^A-Z0-9]|^RE)(\d{9}|[A-Z]{2}\d{4})(?![A-Z0-9])", r"\1")],
    "asics": [_first(r"(\d{4}[A-Z]\d{3})[-. ]?(\d{3})(?!\d)", r"\1-\2")],
    "puma": [_first(r"(?:^|[^0-9])(\d{6})[-_ ]?(\d{2})(?!\d)", r"\1-\2")],
    "under armour": [_first(r"(?:^|[^0-9])(\d{7})-(\d{3})(?!\d)", r"\1-\2")],
    "hoka": [_first(r"(?:^|[^0-9])(\d{7})[-_ ]?([A-Z]{3,5})(?![A-Z])", r"\1-\2")],
    "skechers": [_first(r"(?:^|[^0-9])(\d{4,6}[A-Z]?)[-_/ ]?([A-Z]{2,5})(?![A-Z])", r"\1-\2")],
    "converse": [_first(r"(?:^|[^A-Z0-9])([A-Z0-9]{6}C)(?:\d{3})?(?![A-Z0-9])", r"\1")],
    "vans": [_first(r"(?:^|[^A-Z0-9])VN?0([A-Z0-9]{8})(?![A-Z0-9])", r"\1")],
    "the north face": [_first(r"(?:^|[^A-Z0-9])(?:NF0|T)(A[A-Z0-9]{4})-?([A-Z0-9]{3,4})(?![A-Z0-9])", r"\1\2")],
    "crocs": [_first(r"(?:^|[^0-9])(\d{5,6})-([A-Z0-9]{3})(?![A-Z0-9])", r"\1-\2")],
    # S11023-130: model + colour. Stores append a size or a running number after the three colour digits.
    "saucony": [_first(r"(?:^|[^A-Z0-9])(S\d{5,6})-(\d{3})", r"\1-\2")],
    "levis": [_first(r"(?:^|[^A-Z0-9])([A0-9]\d{4})-(\d{4})(?!\d)", r"\1-\2")],
}
_CODE_RULES["jordan"] = _CODE_RULES["nike"]
_MAKER = {"jordan": "nike"}        # Jordan products carry Nike style codes: one namespace, or the two never meet


def code_candidates(attrs: str) -> list[str]:
    """For a product whose store names no brand (Foot Locker): the identities its SKUs would have under each brand's
    rule. One of them is adopted only if another store's product, with a known brand, has exactly that identity."""
    try:
        a = json.loads(attrs) if attrs else {}
    except ValueError:
        return []
    if not isinstance(a, dict):
        return []
    skus = [str(a["sku"])] if a.get("sku") else [str(x) for x in a.get("skus") or []]
    out = []
    for brand, rules in _CODE_RULES.items():
        for rule in rules:
            found = {rule(code.upper()) for code in skus} - {None}
            if len(found) == 1:
                out.append(f"{_MAKER.get(brand, brand)}:{found.pop()}")
    return sorted(set(out))


_SEASON = re.compile(r"^(?:FW|SS|AW|HO|SU|FA|SP)\d{2,4}$|^[A-Z]{2}20\d\d$")     # FW26, SS2026: a season, not a style code
_PLAIN_CODE = re.compile(r"^(?=.*[A-Z])(?=.*\d)[A-Z0-9][A-Z0-9\-_./]{5,23}$")   # letters and digits, 6-24 long, one word
_WITH_DASH = re.compile(r"^\d{4,9}[-_.]\d{2,6}$")                                   # 374915-01
_MODEL_NOISE = {"originals", "original", "sportswear", "mens", "womens", "the", "by", "and", "for", "with", "new", "sale", "og",
                "shoes", "shoe", "sneaker", "sneakers", "nsw", "sb", "x", "w", "m", "edition", "collection", "eu", "us", "uk"}


def _identity(brand: str | None, several_colours: bool, skus: list[str], handle: str, title: str, title_words: list[str],
              colours: list[str], genders: set[str]) -> tuple[str | None, str]:
    """(key that equal products share across stores, which rule gave it: "code" / "sku" / "name") or (None, "").
    No known brand (a store's own label) means no identity. A product that holds several colours gets one only
    when all its variant SKUs carry the same code."""
    if not brand:
        return None, ""
    brand = _MAKER.get(brand, brand)
    upper = [s.upper() for s in skus if s]
    for rule in _CODE_RULES.get(brand, ()):
        found = {rule(code) for code in upper} - {None}
        if len(found) > 1:
            return None, ""
        if not found and handle:
            found = {rule(handle.upper())} - {None}
        if not found and not several_colours:            # some stores write the code only in the title
            found = {rule(word) for word in title.upper().split() if not _SEASON.match(word)} - {None}
            if len(found) > 1:
                return None, ""
        if found:
            return f"{brand}:{found.pop()}", "code"
    if several_colours:
        return None, ""
    if brand not in _CODE_RULES and len(upper) == 1:
        code = upper[0].strip()
        if _PLAIN_CODE.match(code) or _WITH_DASH.match(code):
            return f"{brand}:{code}", "sku"
    # brand + model name + colour + gender, all known. The name is the title's Latin words that are not the brand,
    # a colour, a type or a gender: "clifton 10", "air force 1 07", "handball spezial".
    if colours and genders and len(genders) == 1:
        used = set()
        for _, _, a, b in tag(title_words, prefixes=False):
            used.update(range(a, b))
        name = [w for i, w in enumerate(title_words)
                if i not in used and w not in _MODEL_NOISE and w not in _BRAND_WORDS and ("a" <= w[0] <= "z" or w[0].isdigit())]
        letters = [w for w in name if "a" <= w[0] <= "z" and len(w) >= 3]
        if letters and (len(name) >= 2 or len(letters[0]) >= 6) and len(name) <= 6:
            return f"{brand}:{' '.join(name)}:{'/'.join(colours[:2])}:{next(iter(genders))}", "name"
    return None, ""


# ── reading one product ──────────────────────────────────────────────────────────────────────────────────────────

class Facts:
    """What the catalogue knows about one fashion / sports product."""
    __slots__ = ("brand", "colours", "main_colours", "genders", "types", "title_types", "in_stock", "listed", "sized", "identity", "rule",
                 "list_price", "models", "accessory", "kids", "head_type")


_HEBREW = re.compile("[א-ת]")
_WHOLE_PHRASES = {(w,) for spellings in TYPES.values() for s in spellings for w in [s] if " " not in s}
_USE_TYPES = frozenset(("running", "walking", "training", "football", "basketball", "tennis", "hiking", "trail", "work"))     # what it is for, not what it is
_WHOLE_TYPES = ("pajamas", "swimwear")       # "חולצת פיג'מה", "חצאית בגד ים": the garment belongs to this kind whatever its noun
# brands a shopper types meaning their shoes: a brand-only query shows shoes before socks and bags
SHOE_FIRST_BRANDS = frozenset(("nike", "jordan", "adidas", "puma", "new balance", "asics", "reebok", "skechers", "the north face", "under armour", "converse", "vans", "hoka", "saucony",
                               "on", "brooks", "mizuno", "salomon", "merrell", "crocs", "birkenstock", "dr martens", "timberland", "ugg", "fila",
                               "steve madden", "blundstone", "palladium", "teva", "havaianas", "altra", "diadora", "hey dude"))
_SHOE_TYPES = frozenset(("shoes", "sneakers", "boots", "sandals", "flipflops", "slippers", "heels", "flats", "loafers", "clog"))
_GARMENT_TYPES = frozenset(("tshirt", "shirt", "polo", "hoodie", "sweater", "jacket", "coat", "pants", "jeans", "dress", "shorts", "skirt",
                            "tights", "top", "tracksuit", "suit", "jumpsuit", "swimwear")) | _SHOE_TYPES
_SMALL_TYPES = frozenset(("socks", "hat", "belt", "gloves", "scarf", "wallet", "bag", "backpack", "underwear", "ball", "watch", "sunglasses"))
BRAND_ALSO = {"the north face": frozenset(("jacket", "coat", "hoodie")), "under armour": frozenset(("tshirt", "hoodie", "pants", "shorts")),
              "ray ban": frozenset(("sunglasses",)), "oakley": frozenset(("sunglasses",)), "samsonite": frozenset(("suitcase", "backpack", "bag")),
              "american tourister": frozenset(("suitcase",)), "delsey": frozenset(("suitcase",)), "sprayground": frozenset(("backpack", "bag")),
              "new era": frozenset(("hat",)), "speedo": frozenset(("swimwear",)), "sloggi": frozenset(("underwear", "bra"))}
_WITH_WORDS = frozenset(("עם", "with", "בשילוב", "בעיצוב", "לצד", "ועם"))
# spare parts and add-ons that look like what they decorate ("Crocs Jibbitz", "שרוכים לנעלי ספורט"): never a product of the type
ACCESSORY_TITLE = re.compile(
    r"ג'יביט|ג׳יביט|jibbitz|charms?\b|צ'ארמס|צ'ארם|^\s*(?:סט |זוג )?שרוכ|^\s*(?:shoe )?laces?\b|מדרס|insole|lego|לגו|מדבקת|מדבקה|sticker|ניקוי נעל|לניקוי|אבן סוויד|כף נעליים|shoe horn|קישוט ל|shoe care|ווקס|משחת נעליים|תרסיס|מחזיק מפתחות|keychain|מגן שוקיים|shin guard|"
    r"sneaker (?:care|cleaner)|מברשת|כרטיס מתנה|gift ?card|שקית אחסון|שקית לנעל|מגבונים|מארז טיפוח|בושם|בקבוק|שייקר")


def store_brand(store_name: str) -> str | None:
    """The brand a store is named after ("סאקוני", "Vans", "אנדר ארמור"): its products without a brand are that brand."""
    words = tokens(store_name)
    hits = [t for t in tag(words, prefixes=False) if t[0] == "brand"]
    return hits[0][1] if hits and hits[0][3] - hits[0][2] >= max(1, len(words) - 1) else None


def describe(title: str, brand: str, category: str, attrs: str, default_brand: str | None = None) -> Facts:
    try:
        a = json.loads(attrs) if attrs else {}
    except ValueError:
        a = {}
    if not isinstance(a, dict):
        a = {}
    f = Facts()
    title_words = tokens(title)
    title_tags = tag(title_words)
    store_tags = [str(t) for t in a.get("tags") or []]
    attributes = a.get("attr") if isinstance(a.get("attr"), dict) else {}
    names = [str(n) for n in a.get("on") or []]
    variants = [v for v in a.get("v") or [] if isinstance(v, list) and len(v) >= 2 and isinstance(v[0], list)]

    # brand: the store's brand field, a tag that is a brand name, the title, the store's own brand
    f.brand = None
    for text in [brand, str(a.get("brand") or "")] + [str(t) for n, terms in attributes.items() if n.lower() in ("brand", "מותג") for t in terms]:
        hits = [t for t in read(text, False) if t[0] == "brand"]
        if hits:
            f.brand = hits[0][1]
            break
    if not f.brand:
        for t in store_tags:
            hits = read(t, False)
            if len(hits) == 1 and hits[0][0] == "brand" and hits[0][3] - hits[0][2] == len(tokens(t)):   # the whole tag is the brand
                f.brand = hits[0][1]
                break
    if not f.brand:
        f.brand = next((canon for kind, canon, _, _ in title_tags if kind == "brand"), None)
    if not f.brand and default_brand:                    # a brand's own shop: "Aviator Zip Sweatshirt" at GANT is Gant's, whatever line the word recalls
        f.brand = default_brand
    if not f.brand:                                      # the model line names its maker: "Air Force 1", "Samba", "Clifton"
        line = taxo.line_in(taxo.norm(title).split(" "))
        if line and set(taxo.LINES[line]["verticals"]) & set(taxo.APPAREL_VERTICALS):
            maker = taxo.LINES[line]["brand_names"]
            known = [t for t in read(maker[0], False) if t[0] == "brand"] if maker else []
            f.brand = known[0][1] if known else taxo.LINES[line]["brand"]
    if not f.brand and default_brand:
        f.brand = default_brand

    # colour: the colour option / attribute, a "COLOR:" tag, then the title (first colour named = the main one)
    colours: list[str] = []
    stated: list[str] = []
    for i, n in enumerate(names):
        if _COLOUR_OPTION.search(n):
            stated += [str(v[0][i]) for v in variants if i < len(v[0])]
    for n, terms in attributes.items():
        if _COLOUR_OPTION.search(n) and not _SIZE_OPTION.search(n):
            stated += [str(t) for t in terms]
    stated += [t.split(":", 1)[1] for t in store_tags if t.lower().startswith(("color:", "colour:", "צבע:"))]
    several = len({s.strip().lower() for s in stated if s.strip()}) > 1
    for text in stated:
        for kind, canon, _, _ in read(text):
            if kind == "colour" and canon not in colours:
                colours.append(canon)
    main = len(colours) if several else min(len(colours), 1)      # every colour of a multi-colour product is a main one
    for kind, canon, _, _ in title_tags:
        if kind == "colour" and canon not in colours:
            colours.append(canon)
    if not main and colours:
        main = 1
    f.colours, f.main_colours = colours, colours[:main]

    # gender / age group: title, gender attribute, tags, category
    genders = {canon for kind, canon, _, _ in title_tags if kind == "gender"}
    if not genders:
        texts = [str(t) for n, terms in attributes.items() if _GENDER_OPTION.search(n) for t in terms]
        texts += [t.split(":", 1)[1] if ":" in t else t for t in store_tags if len(t) <= 24]
        for text in texts:
            hits = read(text)
            if hits and all(h[0] == "gender" for h in hits) and sum(h[3] - h[2] for h in hits) == len(tokens(text)):
                genders.update(h[1] for h in hits)
    if not genders:
        genders = {canon for kind, canon, _, _ in read(category) if kind == "gender"}
    if {"men", "women"} <= genders:
        genders = (genders - {"men", "women"}) | {"unisex"}
    f.genders = genders

    # type: the title says what the product is; category and tags add what the title leaves out
    head = next((i for i, w in enumerate(title_words) if w in _WITH_WORDS), len(title_words))     # "שמלת מיני עם חגורה" is a dress
    head_types = [(canon, a_) for kind, canon, a_, _ in title_tags if kind == "type" and a_ < head
                  and not (title_words[a_][:1] == "ל" and (title_words[a_],) not in _WHOLE_PHRASES and canon not in _USE_TYPES and a_ > 0)]
    types = {canon for canon, _ in head_types} or {canon for kind, canon, _, _ in title_tags if kind == "type"}
    if "פוטר" in title_words[:head]:               # Fox: "פוטר ממותג" is a sweatshirt, "טייץ פוטר" is tights in that fabric
        at = title_words.index("פוטר")
        if not any(a_ < at for _, a_ in head_types):
            head_types.append(("hoodie", at))
            types.add("hoodie")
    if "underwear" in types and "swimwear" in types and any(w in ("תחתוני", "תחתון", "תחתונים") for w in title_words):
        types.discard("swimwear")                                              # "תחתוני ביקיני" are briefs
    for_only = not head_types and any(kind == "type" and canon not in _USE_TYPES and a_ > 0 and title_words[a_][:1] == "ל"
                                      and (title_words[a_],) not in _WHOLE_PHRASES for kind, canon, a_, _ in title_tags)
    f.accessory = bool(ACCESSORY_TITLE.search(title.lower())) or for_only        # "תרסיס לנעליים" is for shoes, not a shoe
    ordered = [canon for canon, _ in sorted(head_types, key=lambda e: e[1]) if canon not in _USE_TYPES]
    hebrew_first = [canon for canon, a_ in sorted(head_types, key=lambda e: e[1]) if canon not in _USE_TYPES and _HEBREW.search(title_words[a_])]
    if hebrew_first:                                # "Shoe Bag תיק נעליים": the Hebrew noun is the store's own word for the thing
        ordered = hebrew_first + [t for t in ordered if t not in hebrew_first]
    elif ordered and not _HEBREW.search(title):       # an English title puts the noun last: "Brasilia Shoe Bag", "Sneaker Patch T-Shirt"
        ordered.reverse()
    f.head_type = next((t for t in _WHOLE_TYPES if t in types), None) or (ordered[0] if ordered else None)
    f.kids = "kids" in genders
    f.title_types = types | {IMPLIES[t] for t in types if t in IMPLIES}
    types = set(types)
    own_noun = any(t not in _USE_TYPES for t in types)
    for text in [category] + store_tags:           # the store's filing adds the noun a bare model name lacks, and the use;
        types.update(canon for kind, canon, _, _ in read(text)          # never a second noun ("וסט ריצה" filed under shoes)
                     if kind == "type" and (canon in _USE_TYPES or not own_noun))
    for t in list(types):
        if t in IMPLIES:
            types.add(IMPLIES[t])
    f.types = types

    # sizes: per-variant stock where the store gives it, otherwise the sizes the model comes in
    in_stock: set[str] = set()
    out: set[str] = set()
    listed: set[str] = set()
    for i, n in enumerate(names):
        if _SIZE_OPTION.search(n):
            for v in variants:
                if i < len(v[0]):
                    (in_stock if v[1] else out).update(size_keys(v[0][i]))
    for n, terms in attributes.items():
        if _SIZE_OPTION.search(n):
            for t in terms:
                listed.update(size_keys(t))
    numeric = [float(s) for s in (in_stock | out | listed) if s.replace(".", "", 1).isdigit()]
    if "shoes" in types and numeric and max(numeric) < 17:            # US / UK scale: cannot answer "42"
        in_stock, out, listed = set(), set(), set()
    f.in_stock, f.listed = in_stock, listed - in_stock - out
    f.sized = bool(in_stock or out or listed)

    skus = [str(a["sku"])] if a.get("sku") else [str(s) for s in a.get("skus") or []]
    handle = unquote(str(a.get("handle") or ""))
    f.identity, f.rule = _identity(f.brand, several, skus, handle, title, title_words, f.main_colours, genders)
    if f.rule == "name" and len(colours) > 1:        # by name only: every colour the product names must agree ("white" is not "white and black")
        parts = f.identity.split(":")
        parts[2] = "/".join(sorted(colours))
        f.identity = ":".join(parts)
    f.list_price = a.get("list") if isinstance(a.get("list"), (int, float)) else None
    # numbers in the size range that are part of a model name, with the word before them: ("pegasus", "41")
    in_phrase = {i for _, _, a_, b_ in title_tags for i in range(a_, b_)}
    f.models = {(title_words[i - 1], w) for i, w in enumerate(title_words)
                if i and w.isdigit() and 17 <= int(w) <= 56 and i - 1 not in in_phrase and len(title_words[i - 1]) >= 3
                and not title_words[i - 1][0].isdigit() and title_words[i - 1] not in ("size", "מידה", "מידות", "eu", "us", "uk")}
    return f


# ── reading a query ──────────────────────────────────────────────────────────────────────────────────────────────

class Asked:
    """A shopper's query, understood: filters by brand / colour / gender / type / size, and the words left over."""
    __slots__ = ("brands", "colours", "genders", "types", "sizes", "words", "numbers", "cue", "repaired")

    def anything(self) -> bool:
        """A size or a number alone is not a clothes query."""
        return bool(self.brands or self.colours or self.genders or self.types or self.words)


_ALIAS_OF = {w: group for group in WORD_ALIASES for w in group}


def word_forms(word: str) -> tuple[str, ...]:
    return _ALIAS_OF.get(word, (word,))


_DICTIONARY_WORDS: dict[str, list[str]] = {}
for _phrases in _PHRASES.values():
    for _phrase, _kind, _canon in _phrases:
        if len(_phrase) == 1 and len(_phrase[0]) >= 4:
            _DICTIONARY_WORDS.setdefault(_phrase[0][0], []).append(_phrase[0])


# ── what only a QUERY contains: filler, soft modifiers, the slips shoppers make ─────────────────────────────────────────
# Words that carry no filter: politeness, "I am looking for", price talk. Dropped before reading ("מחפש", "בבקשה", "זול").
FILLER_WORDS = frozenset("""
תביא תביאו הביא תביאי לי לנו בבקשה בבקשת אני אנחנו מחפש מחפשת מחפשים מחפשות רוצה רוצים רוצות לקנות לקנת אפשר איפה למצוא מצא תמצא מישהו מכיר מכירים
חפשו חפש חפשי תראה תראו הראה תציג צריך צריכה צריכים צריכות מעוניין מעוניינת ממליץ תמליץ מומלץ מומלצת מומלצים מומלצות הכי טוב טובה טובים טובות יפה יפים יפות
נחמד נחמדה נעים שווה שווים אחלה מגניב מגניבה חדש חדשה חדשים חדשות אולי כזה כזאת של עם בלי או גם את אתם אתן יש האם מה ציוד לכם לך
זול זולה זולים זולות בזול זולים הנחה בהנחה מבצע במבצע מבצעים סייל sale cheap cheapest discount deal מחיר מחירים אונליין
i want need looking for please show me a an the some to buy get find best good nice new cool any have do you where can
""".split())
# Words about use / season / occasion that a title rarely states: they never exclude a product, so they are not required.
SOFT_WORDS = frozenset("""
חורף קיץ אביב סתיו חתונה אירוע אירועים יומיומי יומיומיות יומיום יום חם חמה קר קרה נוח נוחה נוחים נוחות אלגנטי אלגנטית אלגנטיים אלגנטיות
לכביש כביש לחורף לקיץ לחתונה לאירוע לבית קטן קטנה קטנים קטנות גדול גדולה גדולים גדולות לטיסה טיסה ספר לים לבריכה לטיול לטיולים לנסיעה לחדר לקאז'ואל קז'ואל קאז'ואל קזואל קאזואל
לשחייה שחייה לשחיה שחיה לים קל קלה קלות קלים למתחילים מתחילים כיסים כיס בהדפס הדפס מתחת לברך ברך סטילטו גבוה גבוהה נמוך נמוכה עבה דק דקה דו חלקי ריפוד מרופד מרופדת רחב רחבה רחבות רחבים צר צרה
""".split())
# a shopper's slip -> what the catalogue writes (words; a phrase is tried first)
QUERY_FIXES: dict[tuple[str, ...], tuple[str, ...]] = {
    ("נעלי", "רצה"): ("נעלי", "ריצה"), ("נעלי", "ריצא"): ("נעלי", "ריצה"), ("נעלי", "רצא"): ("נעלי", "ריצה"), ("נעליי", "ספורט"): ("נעלי", "ספורט"), ("מגרש", "סינתטי"): ("קטרגל",), ("אולטרה", "בוסט"): ("אולטרהבוסט",), ("שטיח", "יוגה"): ("מזרן", "יוגה"),
    ("גרביי",): ("גרבי",), ("פדל",): ("פאדל",), ("מרקיוריאל",): ("מרקוריאל",), ("נייקי", "רן"): ("נייקי", "run"), ("נייק", "רן"): ("נייקי", "run"),
    ("נעלי", "יום", "יום"): ("סניקרס",), ("נעלי", "יומיום"): ("סניקרס",), ("נעלי", "יומיומיות"): ("סניקרס",), ("נעלי", "הליכה"): ("נעלי", "הליכה"),
    ("טי", "שרט"): ("טישירט",), ("טי", "שירט"): ("טישירט",), ("טי", "שירת"): ("טישירט",), ("טישרת"): ("טישירט",), ("בגד", "ים"): ("בגד", "ים"),
    ("אולסטאר",): ("אול", "סטאר"), ("אול", "סטר"): ("אול", "סטאר"), ("allstar",): ("all", "star"), ("ניו", "בלנס"): ("ניו", "באלאנס"), ("ניו", "בלאנס"): ("ניו", "באלאנס"),
    ("גל",): ("גל",), ("איר",): ("אייר",), ("פורז",): ("פורס",), ("פורס",): ("פורס",),
    ("נייקיי",): ("נייקי",), ("אדדס",): ("אדידס",), ("אדידאס",): ("אדידס",), ("אדידסס",): ("אדידס",), ("נייקי",): ("נייקי",),
    ("פומא",): ("פומה",), ("פוממה",): ("פומה",), ("קרוקז",): ("קרוקס",), ("קרוקסס",): ("קרוקס",), ("אסיקז",): ("אסיקס",), ("רבוק",): ("ריבוק",),
    ("ונס",): ("ואנס",), ("קנברס",): ("קונברס",), ("הוקא",): ("הוקה",), ("אנדרארמור",): ("אנדר", "ארמור"), ("אנדראמור",): ("אנדר", "ארמור"),
    ("לקוסטה",): ("לקוסט",), ("סקצרז",): ("סקצרס",), ("סקאצרס",): ("סקצרס",),
    ("סנקרס",): ("סניקרס",), ("סניקרז",): ("סניקרס",), ("סנקרז",): ("סניקרס",), ("סניקרים",): ("סניקרס",), ("סניקס",): ("סניקרס",),
    ("כפכפין",): ("כפכפים",), ("כפכפם",): ("כפכפים",), ("כפכפיים",): ("כפכפים",), ("שמלא",): ("שמלה",), ("שמלאות",): ("שמלות",), ("חולצא",): ("חולצה",),
    ("גנס",): ("גינס",), ("גקט",): ("ג'קט",), ("סנדאלים",): ("סנדלים",), ("סנדלם",): ("סנדלים",), ("סנדאל",): ("סנדל",), ("מגפים",): ("מגפיים",), ("נעלים",): ("נעליים",),
    ("סוטשירט",): ("סווטשירט",), ("סווטשרט",): ("סווטשירט",), ("חגורא",): ("חגורה",), ("גאב",): ("גב",), ("טייצ",): ("טייץ",), ("מכנסים",): ("מכנסיים",),
    ("דרייפיט",): ("dri", "fit"), ("דריפיט",): ("dri", "fit"), ("drifit",): ("dri", "fit"),
    ("sneekers",): ("sneakers",), ("sneakrs",): ("sneakers",), ("sneeker",): ("sneaker",), ("hoddie",): ("hoodie",), ("hodie",): ("hoodie",), ("jeens",): ("jeans",),
    ("sandles",): ("sandals",), ("sandels",): ("sandals",), ("runing",): ("running",), ("dres",): ("dress",), ("adiddas",): ("adidas",), ("adidass",): ("adidas",),
    ("addidas",): ("adidas",), ("nikee",): ("nike",), ("nikey",): ("nike",), ("pumma",): ("puma",), ("forse",): ("force",), ("sambba",): ("samba",),
}
_UNIT_WORDS = frozenset(("ליטר", "ליטרים", "l", "liter", "litre", "סמ", "cm", "אינץ", "inch", "מל", "ml", "קג", "kg", "ממ", "mm"))
_SOFT_UNITS = frozenset(("סמ", "cm", "ממ", "mm"))          # a heel height or a length: titles seldom state it
_UNSIZED_TYPES = frozenset(("bag", "backpack", "suitcase", "ball", "wallet", "watch"))
_FIX_BY_FIRST: dict[str, list[tuple[tuple[str, ...], tuple[str, ...]]]] = {}
for _k, _v in QUERY_FIXES.items():
    _k = _k if isinstance(_k, tuple) else (_k,)
    _FIX_BY_FIRST.setdefault(_k[0], []).append((_k, _v))
for _list in _FIX_BY_FIRST.values():
    _list.sort(key=lambda e: -len(e[0]))


def _clean_query(words: list[str]) -> list[str]:
    """Slips mended. Filler is dropped later, after the dictionary phrases are found: "new" is filler, "new balance" is a brand."""
    out: list[str] = []
    i = 0
    while i < len(words):
        for key, repl in _FIX_BY_FIRST.get(words[i], ()):
            if tuple(words[i:i + len(key)]) == key:
                out.extend(repl)
                i += len(key)
                break
        else:
            out.append(words[i])
            i += 1
    return out


def understand(query: str, is_model_number=lambda before, number: False, known=None) -> Asked:
    """`is_model_number(word before, number)` says whether the catalogue has that number as part of a model name
    right after that word ("pegasus 41"): then it is a model, otherwise a number in the size range is a size.
    With `known(word)` given (does any catalogue have the word?), a word nobody has seen that is one slip away
    from a brand, colour, gender or type ("שמלא", "אדידאס") is read as that; `Asked.repaired` then says so."""
    words = _clean_query(tokens(query))
    repaired = False
    for i, w in enumerate(words if known else ()):
        if len(w) >= 4 and w not in _PHRASES and w not in _ALIAS_OF and not w[0].isdigit() and not known(w):
            close = difflib.get_close_matches(w, _DICTIONARY_WORDS.get(w[0], []), n=1, cutoff=0.74)
            if close:
                words[i] = close[0]
                repaired = True
    q = Asked()
    q.repaired = repaired
    q.brands, q.colours, q.genders, q.types, q.sizes, q.words, q.numbers = [], [], [], [], [], [], []
    taken: dict[int, tuple[str, str]] = {}
    for kind, canon, a, b in tag(words):
        for i in range(a, b):
            taken[i] = (kind, canon)
        target = {"brand": q.brands, "colour": q.colours, "gender": q.genders, "type": q.types}[kind]
        if canon not in target:
            target.append(canon)
    previous = ""
    measured = {i for i, w in enumerate(words) if w.replace(".", "", 1).isdigit() and i + 1 < len(words) and words[i + 1] in _UNIT_WORDS}
    unsized = bool(set(q.types) & _UNSIZED_TYPES) or any(w.startswith(("אופני", "אופניים", "bike")) for w in words)
    for i, w in enumerate(words):
        if i in taken:
            previous = w
            continue
        if w in FILLER_WORDS and len(words) > 1:
            continue
        if i in measured or (i - 1) in measured:          # "50 ליטר", "7 ס"מ": the number must be in the title; the unit is dropped
            if i in measured and words[i + 1] not in _SOFT_UNITS:
                q.numbers.append(w)
            previous = w
            continue
        if unsized and w.replace(".", "", 1).isdigit():      # "אופני הרים 29", "תרמיל 50": a number of the name, never a clothes size
            q.numbers.append(w)
            previous = w
            continue
        if w in ("מידה", "size", "מידות") or len(w) == 1 and not w.isdigit() and not (previous in ("מידה", "size") and w in _LETTER_SIZES):
            previous = w
            continue
        size = (_LETTER_SIZES.get(w) or query_size(w)) if previous in ("מידה", "size", "מידות") else query_size(w)
        if size and not (w[0].isdigit() and previous not in ("מידה", "size")
                         and any(is_model_number(form, w) for form in word_forms(previous))):
            q.sizes.append(size)
        elif w.replace(".", "", 1).isdigit() and not (w[0] == "0" and len(w) > 1):      # "07" is a word of the name
            q.numbers.append(w)
        else:
            q.words.append(w)
        previous = w
    if (q.brands or q.types or q.genders or q.colours):
        q.words = [w for w in q.words if w not in SOFT_WORDS]
    if "work" in q.types and not set(q.types) & _SHOE_TYPES:        # "מעיל גשם לעבודה": only footwear is filed by "עבודה"
        q.types = [t for t in q.types if t != "work"]
    q.words = [w for w in q.words if not any(w in s for t in q.types for s in TYPES.get(t, ()) if " " in s)]   # "נעלי עקב עקב גבוה"
    if "jordan" in q.brands and "nike" in q.brands:      # "נייקי ג'ורדן": Jordan is Nike's line, the products say either
        q.brands = [b for b in q.brands if b != "nike"]
    q.cue = bool(q.brands or q.genders or [t for t in q.types if t not in NEUTRAL_TYPES])
    return q


# ── ranking: what must come first (the engine sorts by this instead of by price alone) ──────────────────────────────

def rank_key(asked: Asked, f: Facts, price: float, size_confirmed: bool = True) -> tuple:
    """Smaller is better. A spare part never leads; an adult / unstated query never leads with children's items; the product
    whose own noun is the asked type ("נעלי ..." for "נעליים") goes before one that merely mentions it ("טייץ דמוי ג'ינס") and
    before one only filed under it; a brand alone means its shoes first; a confirmed size before an unconfirmed one; then the
    cheaper. (Facts of one row: `describe(...)`.)"""
    kids_asked = "kids" in asked.genders
    wanted = [t for t in asked.types if t not in _USE_TYPES] or list(asked.types)
    if not wanted:
        if asked.brands:                 # a brand, or a brand and a model ("נייקי דאנק"): the thing itself before its wallet
            main = _SHOE_TYPES if set(asked.brands) & SHOE_FIRST_BRANDS else _GARMENT_TYPES
            lead = main | (BRAND_ALSO.get(asked.brands[0]) or frozenset())
            kind = 0 if (f.head_type in lead or (f.head_type is None and f.types & lead)) else 2 if f.head_type in _SMALL_TYPES else 1
        else:
            kind = 0
    elif f.head_type in wanted or (f.head_type in _WHOLE_TYPES and f.head_type in asked.types):
        kind = 0
    elif IMPLIES.get(f.head_type or "") in wanted:
        kind = 1
    elif all(t in f.title_types for t in wanted):
        kind = 2
    elif f.head_type is None:
        kind = 3                 # a bare model name ("Nike Vomero Plus IH3251-001"): the type is known from the store's category
    else:
        kind = 5                 # its own noun is another thing ("וסט ריצה" for "נעלי ריצה"): after everything else
    use = [t for t in asked.types if t in _USE_TYPES]
    if use and wanted == use:                    # "כדורגל" alone: the ball, then the shoes, then the clothes
        kind = 0 if f.head_type == "ball" else 1 if f.types & _SHOE_TYPES and f.head_type in _SHOE_TYPES | {None} else 2 if f.head_type not in _SMALL_TYPES else 3
    elif use and not all(t in f.title_types for t in use):
        kind += 1
    return (1 if f.accessory else 0,
            1 if f.kids and not kids_asked else 0,
            kind,
            0 if (size_confirmed or not asked.sizes) else 1,
            price)


# Hebrew name of a type, for "אין לנו כרגע X" when a known fashion type has nothing in stock.
TYPE_NAMES_HE = {
    "shoes": "נעליים", "sneakers": "סניקרס", "boots": "מגפיים", "sandals": "סנדלים", "flipflops": "כפכפים", "slippers": "נעלי בית",
    "heels": "נעלי עקב", "flats": "בלרינות", "loafers": "מוקסינים", "clog": "קלוגים", "running": "נעלי ריצה", "walking": "נעלי הליכה",
    "trail": "נעלי שטח", "work": "נעלי עבודה",
    "training": "בגדי אימון", "football": "ציוד כדורגל", "basketball": "ציוד כדורסל", "tennis": "ציוד טניס", "hiking": "נעלי טיולים",
    "jeans": "ג'ינס", "pants": "מכנסיים", "shorts": "מכנסיים קצרים", "tights": "טייץ", "dress": "שמלות", "skirt": "חצאיות",
    "tshirt": "חולצות טי", "shirt": "חולצות", "polo": "חולצות פולו", "top": "גופיות", "hoodie": "קפוצ'ונים", "sweater": "סוודרים",
    "jacket": "ג'קטים", "coat": "מעילים", "vest": "וסטים", "jumpsuit": "אוברולים", "bodysuit": "בגדי גוף", "suit": "חליפות",
    "tracksuit": "אימוניות", "swimwear": "בגדי ים", "underwear": "תחתונים", "bra": "חזיות", "pajamas": "פיג'מות", "socks": "גרביים",
    "backpack": "תיקי גב", "bag": "תיקים", "suitcase": "מזוודות", "wallet": "ארנקים", "hat": "כובעים", "belt": "חגורות", "scarf": "צעיפים",
    "gloves": "כפפות", "sunglasses": "משקפי שמש", "watch": "שעונים", "ball": "כדורים",
}
