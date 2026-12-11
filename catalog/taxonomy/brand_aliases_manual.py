"""The small hand-written part of `brand_aliases.json`. Everything else is built from the catalogue by
`build_brand_aliases.py`.

EXCEPTIONS   Latin brand name -> Hebrew spellings that no transliteration rule gives (the name is said differently
             from how it is written, or Israelis say it their own way).
LINES        product lines typed in Hebrew that brands.json does not carry.
TYPE_MISSPELLINGS   slips of product-type words reported by the shopper tests (also added to types_extra.json).
STORE_NAMES  other spellings of a shop that is its own brand.
NOT_A_BRAND  brand-field values that are ordinary words, not brands.
CASES        spellings the shopper tests typed; build_brand_aliases.py prints what each resolves to.
"""

EXCEPTIONS = {
    "nike": ["נייקי", "נייק"], "adidas": ["אדידס"], "gucci": ["גוצ'י"], "chanel": ["שאנל"], "bose": ["בוז", "בוס"], "ray ban": ["ריי באן", "רייבן"],
    "la roche posay": ["לה רוש פוזה", "לארוש פוזה", "לה רוש פוזיי"], "loreal": ["לוריאל"], "l oreal": ["לוריאל"], "kerastase": ["קרסטס", "קראסטס"],
    "the north face": ["דה נורת פייס", "נורת פייס", "נורט פייס"], "skechers": ["סקצ'רס", "סקצרס", "סקטשרס"], "steve madden": ["סטיב מדן", "סטיב מאדן"],
    "dr. fischer": ["ד\"ר פישר", "דוקטור פישר"], "dr fischer": ["ד\"ר פישר", "דוקטור פישר"], "playmobil": ["פליימוביל", "פליי מוביל"],
    "barbie": ["ברבי", "בארבי"], "djeco": ["ג'קו", "דג'קו"], "lego": ["לגו"], "xbox": ["אקס בוקס", "אקסבוקס"],
    "new balance": ["ניו באלאנס", "ניו בלאנס"], "under armour": ["אנדר ארמור"], "tommy hilfiger": ["טומי הילפיגר"], "calvin klein": ["קלווין קליין", "קלוין קליין"],
    "levis": ["ליוויס", "לוויס"], "hugo boss": ["הוגו בוס"], "yves saint laurent": ["איב סן לורן"], "givenchy": ["ז'יבנשי", "גיבנשי"], "dior": ["דיור"],
    "versace": ["ורסצ'ה", "ורסאצ'ה"], "lancome": ["לנקום"], "vichy": ["וישי"], "clinique": ["קליניק"], "estee lauder": ["אסתי לאודר", "אסטה לאודר"],
    "philips": ["פיליפס"], "bosch": ["בוש"], "dyson": ["דייסון"], "xiaomi": ["שיאומי", "שיומי"], "huawei": ["וואווי", "הואווי"], "apple": ["אפל"],
    "aminach": ["עמינח"], "acamol": ["אקמול"], "advil": ["אדוויל"], "nurofen": ["נורופן"], "optalgin": ["אופטלגין"],
    "yesido": ["יסידו", "יסידו"], "akai": ["אקאי", "אקאיי"], "hikvision": ["הייקוויז'ן", "היקוויז'ן", "הייקויז'ן", "היקוויזן"], "dahua": ["דאהואה", "דהואה", "דאהוא"],
    "steelseries": ["סטיל סריז", "סטילסיריס", "סטיל סיריס"], "hyperx": ["הייפר אקס", "הייפראקס", "הייפר איקס"], "sandisk": ["סאנדיסק", "סנדיסק"], "miracase": ["מיראקייס", "מירקייס"],
    "ugreen": ["יוגרין", "אוגרין"], "nordic": ["נורדיק"], "razer": ["רייזר"], "hoco": ["הוקו"],
    "amazfit": ["אמזפיט", "אמאזפיט", "אמייזפיט"], "insta360": ["אינסטה 360", "אינסטא 360", "אינסטה360"], "roborock": ["רובורוק"], "nintendo": ["נינטנדו"],
    "gopro": ["גו פרו", "גופרו"], "oral b": ["אורל בי", "אוראל בי"], "oral-b": ["אורל בי", "אוראל בי"], "canon": ["קנון"], "sony": ["סוני"], "garmin": ["גרמין"],
    "tp link": ["טי פי לינק", "טיפילינק"], "tp-link": ["טי פי לינק", "טיפילינק"], "meta": ["מטא"], "netgear": ["נטגיר"], "brother": ["ברדר"], "steam": ["סטים"],
    "polar": ["פולאר"], "fitbit": ["פיטביט"], "suunto": ["סונטו"], "anker": ["אנקר"], "samsung": ["סמסונג"], "lenovo": ["לנובו"], "asus": ["אסוס"], "dell": ["דל"],
    "hasbro": ["הסברו"], "mattel": ["מאטל"], "ravensburger": ["רייבנסבורגר", "רוונסבורגר"], "fisher price": ["פישר פרייס"], "crocs": ["קרוקס"],
    "birkenstock": ["בירקנשטוק"], "timberland": ["טימברלנד"], "converse": ["קונברס", "אולסטאר"], "vans": ["ואנס"], "puma": ["פומה"], "asics": ["אסיקס"],
}

LINES = {
    "galaxy z flip": ["גלקסי זי פליפ", "גלקסי z פליפ", "זי פליפ", "z flip", "galaxy z flip", "גלקסי פליפ"],
    "galaxy z fold": ["גלקסי זי פולד", "גלקסי z פולד", "זי פולד", "z fold", "galaxy z fold", "גלקסי פולד"],
    "chanel no 5": ["שאנל מספר 5", "שאנל 5", "chanel no 5", "chanel n5", "שנל 5"],
    "monopoly": ["מונופול", "מונופולי", "monopoly"],
}

TYPE_MISSPELLINGS = {
    "usb_flash": ["דיסק ון קי", "דיסק אן קי", "דיסק אנקי", "דיסקונקי", "דיסק און קיי"],
    "laptop": ["labtop", "laptob", "leptop", "לבטופ", "לאפטופ", "לפ טופ"],
}

STORE_NAMES = {"kare": ["קארה", "קארה דיזיין", "kare design"]}

import re
NOT_A_BRAND_RX = re.compile(r"^(משחקים ל|משחקי |אביזרים ל|ציוד ל)")
NOT_A_BRAND = [".", "משחקי יצירה", "יצירה", "outdoor", "pro", "אחר", "כללי", "other", "no brand", "ללא מותג", "מותג", "brand", "generic", "oem", "unbranded"]

# a word that names a group of brands: "בושם ערבי" = perfume of these houses (Latin names as in the brand table)
BRAND_GROUPS = {"בושם ערבי": ["lattafa", "armaf", "al haramain", "maison alhambra", "fragrance world", "rasasi", "afnan", "ard al zaafaran", "swiss arabian", "paris corner", "french avenue", "zimaya"]}

CASES = ["גוצ'י", "גוצי", "גוטשי", "שנל", "שאנל", "לארוש פוזה", "דוקטור פישר", "דר פישר", "ד\"ר פישר", "ריי באן", "רייבן", "סטיב מדן", "נייק",
         "נורת פייס", "סקצ'רס", "קראסטס", "פליי מוביל", "בארבי", "דג'קו", "מונופולי", "גלקסי זי פליפ", "דיסק ון קי", "בוז", "אקס בוקס", "קארה", "עמינח", "labtop"]
