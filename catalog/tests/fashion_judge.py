"""Reads a fashion product the way a shopper reads its title: what it is (type), whether it is an accessory / spare part,
who it is for (adult / kids). Independent of the engine's own reading (`apparel.describe`) on purpose: the engine's
brand / colour / gender are compared against this, so a mistake on both sides cannot hide.

Type ids: one id per noun the shopper uses. FAMILY maps a query type to every id that counts as it.
"""
from __future__ import annotations

import re

# (type id, regex over the lower-cased title). The LEFTMOST match in the title wins (Hebrew puts the noun first:
# "שמלת מיני עם חגורה" is a dress, not a belt); at the same position the longer match wins.
_PATTERNS: list[tuple[str, str]] = [
    ("slippers", r"נעלי בית|slipper|נעלי בית|מנעל בית|נעלי בית"),
    ("flipflops", r"כפכף|כפכפי|כפכפים|flip.?flop|סליידס|סלייד|slides?\b|adilette|אדילט|נעלי אצבע|סנדלי אצבע|סנדלי ים"),
    ("sandals", r"סנדל|sandal|סנדלים|סנדלי|סנדלית"),
    ("clog", r"קלוג|clog|סבו\b|\bmule|מוללה"),
    ("football_shoes", r"football shoes?|football boots?|נעלי כדורגל|קטרגל|נעלי קטרגל|football boot|soccer shoe|\bfg\b|\bturf\b|predator|mercurial|phantom"),
    ("basketball_shoes", r"נעלי כדורסל|basketball shoes?"),
    ("tennis_shoes", r"נעלי טניס|נעלי פאדל|tennis shoe"),
    ("running_shoes", r"נעלי ריצה|נעלי ריצה|running shoes?|ריצה[^ ]* נעל|נעל ריצה|נעלי ראנינג"),
    ("hiking_shoes", r"נעלי [^|]{0,30}(?:טיולים|טיול|הרים|טרק)|מגפי הליכה|hiking (?:shoes?|boots?)|נעלי טיולים|נעלי טרקים|נעלי שטח|נעלי טרק|hiking shoe|trail shoe"),
    ("training_shoes", r"נעלי אימון|נעלי כושר|training shoe"),
    ("boots", r"מגפ|boots?\b|chelsea|צ'לסי"),
    ("heels", r"נעלי עקב|עקב\b|פלטפורמה|heel|pumps?\b|נעלי ערב"),
    ("flats", r"בלרינה|בלרינות|נעלי בובה|נעלי שטוחות|ballerina|flats?\b|נעלי באלט"),
    ("loafers", r"מוקסינ|מוקסין|לואפר|loafer|נעלי אוקספורד|oxford|נעלי עור|נעלי חליפה|נעלי נהיגה|דרבי"),
    ("sneakers", r"סניקרס|sneaker|נעלי ספורט|נעלי סניקרס|נעלי ספורט|נעלי אופנה|נעלי הליכה"),
    ("shoes", r"נעלי|נעליים|נעל\b|נעלים|shoes?\b|footwear"),
    ("swimwear", r"בגד ים|בגדי ים|ביקיני|bikini|swimsuit|swim ?wear|trunks|בגד גלישה|swim\b|שחייה|שחיה"),
    ("underwear", r"טרנקים|טרנקס|תחתון|תחתוני|תחתונים|בוקסר|boxer|brief|ביקיני תחתון|underwear|סטרינג|g-string|חלוק|גופיית בטן"),
    ("bra", r"חזיה|חזייה|חזיית|חזיות|\bbra\b|ברה\b|בראלט"),
    ("pajamas", r"פיג'מה|פיגמה|פיג׳מה|pajama|pyjama|כותונת לילה|כתונת לילה|פיג.מה"),
    ("socks", r"גרבים|גרבי|גרביים|גרב\b|socks?\b|גרביון|גרבונים|גרבונית|גרביוני"),
    ("tights", r"טייץ|טייצים|legging|tights?\b|לגינס|ג'ג'ינס"),
    ("jeans", r"מכנסי ג'ינס|מכנסי גינס|מכנס ג'ינס|ג'ינס|גינס|ג׳ינס|jeans?\b|denim|דנים"),
    ("shorts", r"מכנסיים קצרים|מכנסי.{0,12}קצרים|מכנסון|שורט|\bshorts\b|ברמודה|מכנסי ים"),
    ("pants", r"מכנסיים|מכנסי|מכנס\b|מכנסים|pants?\b|trousers?|joggers?|ג'וגר|ג׳וגר|ווליום|טרנינג תחתון|פליז תחתון"),
    ("tracksuit", r"אימונית|אימוניות|טרנינג|tracksuit|track suit|מארז טרנינג"),
    ("jumpsuit", r"סרבל|אוברול|jumpsuit|בגד גוף|בודי\b|bodysuit|romper|רומפר"),
    ("dress", r"שמלה|שמלת|שמלות|dress\b|dresses|שמלות"),
    ("skirt", r"חצאית|חצאיות|skirt|חצאיית|סקורט|skort"),
    ("kit", r"חליפת ילדים|חליפת כדורגל|תלבושת|חליפת תינוק|חליפת משחק|ערכת כדורגל|football kit"),
    ("suit", r"חליפה|חליפת|חליפות|טוקסידו"),
    ("coat", r"מעיל|מעילי|מעילים|פארקה|parka|coat\b|פוך\b|קייפ\b|ווינדברייקר|windbreaker|trench|טרנץ|אנורק"),
    ("jacket", r"ג'קט|ג׳קט|זקט|jacket|בלייזר|blazer|ז'קט|ג'קטים|בומבר|bomber|ג'קט|גקט|רוח\b|טרנינג עליון"),
    ("vest", r"ווסט|\bvest\b|(?<![א-ת])ו?וסט\b|אפוד|גילט"),
    ("hoodie", r"פוטר|hoodies|hoodies|קפוצ|סווטשירט|סווטשרט|סוויטשירט|סווצ|hoodie|hoody|sweatshirt|crewneck|crew neck|פליז\b|fleece|סווטשרט"),
    ("sweater", r"\bsweter\b|סוודר|סווטר|\bsweter\b|סריג|קרדיגן|sweater|cardigan|\bknit|ז'קט סרוג|פולובר|פוליבר|פולו נים"),
    ("polo", r"פולו\b|polo\b|חולצת פולו"),
    ("tshirt", r"טי שירט|טי-שירט|טישירט|טישרט|טי שרט|t-shirt|tshirt|t shirt|\btee\b|חולצת טי|חולצות טי|חולצת אימון|חולצת ריצה|חולצת כדורגל"),
    ("top", r"גופיה|גופייה|גופיית|גופיות|טופ\b|טופים|tank\b|crop|קרופ|בטן|אוברסייז טופ|ליבה\b|בוסטייה|bustier|בגד גוף ספורט|ברא ספורט|sports bra"),
    ("shirt", r"חולצה|חולצת|חולצות|shirt|בלוזה|טוניקה|tunic|blouse|מכופתר|כותונת|בדי חולצות"),
    ("backpack", r"תיק גב|תרמיל|ילקוט|backpack|rucksack|תיק ספורט גב|daypack"),
    ("suitcase", r"מזוודה|מזוודות|suitcase|luggage|trolley|טרולי|תיק נסיעות|תיק טרולי"),
    ("wallet", r"ארנק|wallet|ארנקים|כיסוי לכרטיסי|קלמר כרטיסים|card holder|כרטיסי אשראי"),
    ("bag", r"תיק|תיקי|תיקים|\bbag\b|bags\b|duffel|tote|clutch|פאוץ|pouch|crossbody|שקית|שק ספורט|gym sack|טוט|מיני תיק|פאנקי|פאני|פאוץ'|שליידר|תיק צד|תיק כתף"),
    ("belt", r"חגורה|חגורת|חגורות|belt\b|belts\b|חגור\b"),
    ("hat", r"כובע|כובעי|כובעים|\bcap\b|beanie|ביני\b|hat\b|bucket|מצחיה|מצחייה|קסדה|\bvisor\b|כפיה|קסקט"),
    ("scarf", r"צעיף|צעיפים|scarf|צעיפי|גרב צוואר|קולר|\bneck ?warmer|בנדנה|bandana"),
    ("gloves", r"כפפות|כפפה|gloves?\b|גאנטלט"),
    ("sunglasses", r"משקפי שמש|sunglasses|משקפיים|משקפי ראייה|glasses\b"),
    ("watch", r"שעון|שעוני|שעונים|watch\b"),
    ("jewelry", r"שרשרת|צמיד|עגיל|עגילים|טבעת|תכשיט|bracelet|necklace|earring|\bring\b|שרשראות"),
    ("ball", r"כדורגל\b(?!.*נעל)|כדורסל\b(?!.*נעל)|כדור\b|\bball\b|כדורי"),
]
# accessories / spare parts / non-fashion: never what a type query wants, and never leads any query
_ACCESSORY = re.compile(
    r"צ'ארמס|charms\b|^\s*(?:סט |זוג )?שרוכ|^\s*(?:shoe )?laces?\b|מדרס|insole|jibbitz|ג'יביט|ג'יביץ|ג׳יביט|bag charm|shoe charm|מחזיק מפתחות|keychain|key ?ring|מגן שוקיים|shin guard|"
    r"מברשת|sneaker care|sneaker cleaner|ניקוי נעל|כרטיס מתנה|gift ?card|בושם|perfume|שייקר|בקבוק|מגבת|towel|\bstuds?\b|סטאדס|"
    r"שקית אחסון|שקית לנעל|מארז טיפוח|מגבונים|ספות|כלוב|אופני כושר|מחבט|\bracket\b|משחק|פאזל"
)
# an accessory-looking word that is in fact the garment ("מארז 3 גרביים" is socks; "ארנק" is a wallet): do not call these accessories
_ACC_BUT_PRODUCT = re.compile(r"NEVERMATCH")
_KIDS = re.compile(r"(?<![א-ת])(?!לבנות)[ולהב]?(?:ילדים|ילדות|ילד\b|ילדה|בנים|בנות|נוער|תינוק|תינוקות|תינוקת|פעוט|פעוטות|נערים|נערות)|ניו בורן|newborn|\bkids?\b|\bjunior\b|\bjr\b|\bboys?\b|\bgirls?\b|\binfants?\b|"
                   r"\btoddlers?\b|\bbaby\b|\(gs\)|\(ps\)|\(td\)|\bgs\b|\bps\b|\btd\b|youth|\byth\b|ילדי|בייבי|גיל \d|חודשים|לגיל|\b\d+[-–]\d+ ?(?:שנים|y)\b|מידות ילדים")
_MEN = re.compile(r"(?<![א-ת])ל?גברים|(?<![א-ת])לגבר|(?<![א-ת])גברי|\bmen'?s?\b|\bmale\b|גבר\b|לגברים")
_WOMEN = re.compile(r"נשים|לאישה|אישה|נשי\b|נשית|\bwomen'?s?\b|\bwomans?\b|\bwmns\b|\bladies\b|\bfemale\b|לנשים")


SHOE_STORES = ("mallshoes", "sneakers", "פוט לוקר", "footarmy", "weshoes", "סקצ")


def classify(title: str, category: str = "", store: str = "") -> tuple[str | None, bool]:
    """(type id or None, is_accessory). Accessory wins unless the title is plainly a garment."""
    t = (title or "").lower()
    best = None
    for tid, pat in _PATTERNS:
        for m in re.finditer(pat, t):
            key = (m.start(), -(m.end() - m.start()))
            if best is None or key < best[0]:
                best = (key, tid)
            break
    acc = bool(_ACCESSORY.search(t)) and not (_ACC_BUT_PRODUCT.search(t) and not re.search(r"charm|jibbitz|ג'יביץ|מחזיק מפתחות|מדרס|שרוכים", t))
    tid = best[1] if best else None
    if best and not re.search(r"[א-ת]", t):          # an English title puts the noun last: "Fleece Cargo Trousers", "Drawstring Bag"
        last = None
        for cid, pat in _PATTERNS:
            for m in re.finditer(pat, t):
                key = (m.end(), m.end() - m.start())
                if last is None or key > last[0]:
                    last = (key, cid)
        tid = last[1]
    if tid in ("shorts", "pants") and re.search(r"ג'ינס|ג’ינס|ג׳ינס|גינס|jeans|denim", t):
        tid = "jeans"
    if re.search(r"פיג'מה|פיגמה|פיג׳מה|pajama|pyjama", t):
        tid = "pajamas"
    elif re.search(r"בגד ים|בגדי ים|swimsuit|swimwear", t) or (re.search(r"ביקיני|bikini", t) and not re.search(r"מארז", t)) or (tid in ("bra", "underwear", "shorts", "top") and re.search(r"בגדי ים|swim", (category or "").lower())):
        tid = "swimwear"
    elif re.search(r"slipper|נעלי בית", t):
        tid = "slippers"
    if tid is None and category:      # fall back on the store's category: only for the clear nouns
        c = category.lower()
        for cid, pat in _PATTERNS:
            if re.search(pat, c):
                tid = cid
                break
    if tid is None and any(w in (store or "").lower() for w in ("mallshoes", "sneakers online", "פוט לוקר", "weshoes")) and re.search(r"[a-z]{3}", t) and not acc:
        tid = "sneakers"          # a shoe store's bare model name ("Nike Air Max 720"): a shoe
    return tid, acc


SHOE_IDS = {"shoes", "sneakers", "running_shoes", "football_shoes", "basketball_shoes", "tennis_shoes", "hiking_shoes", "training_shoes",
            "boots", "heels", "flats", "loafers", "sandals", "flipflops", "slippers", "clog"}
CLOSED_SHOES = SHOE_IDS - {"sandals", "flipflops", "slippers"}      # what "נעליים" means first
TOPS = {"shirt", "tshirt", "polo", "top"}
BOTTOMS = {"pants", "jeans", "shorts", "tights"}
SPORT_SHOES = {"sneakers", "running_shoes", "training_shoes", "football_shoes", "basketball_shoes", "tennis_shoes", "hiking_shoes", "shoes"}
# query type -> (main ids, tolerated ids). Main ids may lead; tolerated ids may fill but never lead.
FAMILY: dict[str, tuple[set, set]] = {
    "shoes": (CLOSED_SHOES, {"sandals", "flipflops", "slippers", "clog"}),
    "sneakers": ({"sneakers", "running_shoes", "training_shoes", "basketball_shoes", "tennis_shoes", "shoes"}, {"football_shoes", "hiking_shoes", "loafers"}),
    "running_shoes": ({"running_shoes"}, {"sneakers", "training_shoes", "shoes"}),
    "football_shoes": ({"football_shoes"}, {"shoes", "sneakers"}),
    "basketball_shoes": ({"basketball_shoes"}, {"sneakers", "shoes"}),
    "tennis_shoes": ({"tennis_shoes"}, {"sneakers", "shoes"}),
    "hiking_shoes": ({"hiking_shoes"}, {"boots", "sneakers", "running_shoes", "shoes"}),
    "training_shoes": ({"training_shoes", "sneakers", "running_shoes"}, {"shoes"}),
    "boots": ({"boots"}, {"hiking_shoes"}),
    "heels": ({"heels"}, {"sandals", "flats", "shoes"}),
    "flats": ({"flats"}, {"loafers", "sandals"}),
    "loafers": ({"loafers"}, {"flats"}),
    "sandals": ({"sandals"}, {"flipflops"}),
    "flipflops": ({"flipflops"}, {"sandals", "slippers", "clog"}),
    "slippers": ({"slippers"}, {"flipflops", "clog"}),
    "clog": ({"clog"}, {"flipflops"}),
    "tshirt": ({"tshirt", "shirt", "polo", "top"}, set()),
    "shirt": ({"shirt", "tshirt", "polo"}, {"top"}),
    "polo": ({"polo"}, {"shirt", "tshirt"}),
    "top": ({"top"}, {"tshirt", "shirt"}),
    "pants": ({"pants", "jeans", "shorts"}, {"tights", "tracksuit"}),
    "jeans": ({"jeans"}, {"pants"}),
    "shorts": ({"shorts"}, set()),
    "tights": ({"tights"}, {"pants"}),
    "dress": ({"dress"}, {"jumpsuit"}),
    "skirt": ({"skirt"}, {"dress"}),
    "hoodie": ({"hoodie"}, {"sweater", "jacket"}),
    "sweater": ({"sweater"}, {"hoodie"}),
    "jacket": ({"jacket", "coat"}, {"vest", "hoodie"}),
    "coat": ({"coat", "jacket"}, {"vest"}),
    "vest": ({"vest"}, {"jacket"}),
    "tracksuit": ({"tracksuit", "pants", "hoodie"}, {"jacket", "shorts"}),
    "swimwear": ({"swimwear"}, set()),
    "underwear": ({"underwear"}, {"bra"}),
    "bra": ({"bra"}, {"top"}),
    "pajamas": ({"pajamas"}, set()),
    "socks": ({"socks"}, set()),
    "suit": ({"suit"}, {"jacket"}),
    "jumpsuit": ({"jumpsuit"}, set()),
    "bag": ({"bag", "backpack"}, {"wallet", "suitcase"}),
    "backpack": ({"backpack"}, {"bag"}),
    "wallet": ({"wallet"}, set()),
    "suitcase": ({"suitcase"}, set()),
    "belt": ({"belt"}, set()),
    "hat": ({"hat"}, set()),
    "scarf": ({"scarf"}, set()),
    "gloves": ({"gloves"}, set()),
    "sunglasses": ({"sunglasses"}, set()),
    "watch": ({"watch"}, set()),
    "ball": ({"ball"}, set()),
}


def audience(title: str, engine_gender: list | None) -> str:
    """'kids' | 'men' | 'women' | 'unisex' | '' (unknown): the title decides, the engine's reading fills the gap."""
    t = (title or "").lower()
    if _KIDS.search(t):
        return "kids"
    m, w = bool(_MEN.search(t)), bool(_WOMEN.search(t))
    if m and w:
        return "unisex"
    if m:
        return "men"
    if w:
        return "women"
    g = [x for x in (engine_gender or []) if x]
    if len(g) == 1:
        return g[0]
    if "unisex" in g or len(g) > 1:
        return "unisex"
    return ""
