# -*- coding: utf-8 -*-
"""Static place data (airports / cities / countries) with Hebrew names and aliases.

SOURCE AND LICENCE (see also travel/DATA_SOURCES.md):
 * IATA city/airport codes are public facts; the rows were written by hand for this project
   (not copied from any file). OurAirports (https://ourairports.com/data/, public domain) is the
   reference to extend/cross-check the list later; no OurAirports file is bundled here.
 * Hebrew names and spellings were written by hand (our own work, no third-party licence).
"""
from __future__ import annotations

# (code, english, hebrew, country_code, [hebrew aliases], [english aliases])
CITIES = [
    # --- Israel (origins first) ---
    ("TLV", "Tel Aviv", "תל אביב", "IL", ["תא", "תלאביב", "נתבג", "נתב\"ג", "בן גוריון", "שדה התעופה בן גוריון", "תל-אביב", "תלאביב"], ["tel aviv", "tlv", "ben gurion", "telaviv"]),
    ("ETM", "Eilat", "אילת", "IL", ["רמון", "נמל התעופה רמון", "איילת", "אילאת", "אילט"], ["eilat", "ramon", "etm"]),
    ("HFA", "Haifa", "חיפה", "IL", ["חיפא"], ["haifa", "hfa"]),
    ("JRS", "Jerusalem", "ירושלים", "IL", ["ירושליים", "ירושלם"], ["jerusalem"]),
    ("TIB", "Tiberias", "טבריה", "IL", ["טבריא", "טבריה העתיקה", "טבריית"], ["tiberias"]),
    ("DSE", "Dead Sea", "ים המלח", "IL", ["ים-המלח", "ים מלח", "עין בוקק", "ים המלח עין בוקק"], ["dead sea"]),
    # --- top destinations from Israel ---
    ("SOF", "Sofia", "סופיה", "BG", ["סופייה", "סופיא"], ["sofia"]),
    ("BOJ", "Burgas", "בורגס", "BG", [], ["burgas"]),
    ("VAR", "Varna", "ורנה", "BG", [], ["varna"]),
    ("ATH", "Athens", "אתונה", "GR", ["אתנה"], ["athens"]),
    ("SKG", "Thessaloniki", "סלוניקי", "GR", ["תסלוניקי"], ["thessaloniki", "salonica"]),
    ("RHO", "Rhodes", "רודוס", "GR", ["רודס"], ["rhodes"]),
    ("HER", "Heraklion (Crete)", "כרתים", "GR", ["קרתים", "הרקליון", "כרתי"], ["crete", "heraklion"]),
    ("JTR", "Santorini", "סנטוריני", "GR", ["סנטורני"], ["santorini"]),
    ("JMK", "Mykonos", "מיקונוס", "GR", ["מיקונוס"], ["mykonos"]),
    ("LCA", "Larnaca", "לרנקה", "CY", ["קפריסין לרנקה", "לרנקא"], ["larnaca"]),
    ("PFO", "Paphos", "פאפוס", "CY", ["פפוס", "פאפוס"], ["paphos", "pafos"]),
    ("FCO", "Rome", "רומא", "IT", ["רומה", "רום"], ["rome", "roma"]),
    ("MIL", "Milan", "מילאנו", "IT", ["מילנו"], ["milan", "milano"]),
    ("VCE", "Venice", "ונציה", "IT", ["וניציה"], ["venice"]),
    ("NAP", "Naples", "נאפולי", "IT", ["נפולי"], ["naples"]),
    ("BCN", "Barcelona", "ברצלונה", "ES", ["ברסלונה", "בארסלונה", "ברצלונא"], ["barcelona"]),
    ("MAD", "Madrid", "מדריד", "ES", ["מדרד"], ["madrid"]),
    ("PAR", "Paris", "פריז", "FR", ["פאריז", "פריס"], ["paris"]),
    ("NCE", "Nice", "ניס", "FR", [], []),
    ("LON", "London", "לונדון", "GB", ["לונדן", "לונדוו"], ["london"]),
    ("AMS", "Amsterdam", "אמסטרדם", "NL", ["אמסטרדאם"], ["amsterdam"]),
    ("IST", "Istanbul", "איסטנבול", "TR", ["איסטמבול", "אסטנבול", "קושטא"], ["istanbul"]),
    ("AYT", "Antalya", "אנטליה", "TR", ["אנטאליה"], ["antalya"]),
    ("BUD", "Budapest", "בודפשט", "HU", ["בודפסט"], ["budapest"]),
    ("PRG", "Prague", "פראג", "CZ", ["פראג", "פראק", "פרג"], ["prague"]),
    ("BER", "Berlin", "ברלין", "DE", [], ["berlin"]),
    ("MUC", "Munich", "מינכן", "DE", ["מינכן"], ["munich"]),
    ("FRA", "Frankfurt", "פרנקפורט", "DE", [], ["frankfurt"]),
    ("VIE", "Vienna", "וינה", "AT", ["וינא", "ווינה"], ["vienna"]),
    ("OTP", "Bucharest", "בוקרשט", "RO", ["בוקרסט"], ["bucharest"]),
    ("TBS", "Tbilisi", "טביליסי", "GE", ["טיבליסי"], ["tbilisi"]),
    ("BUS", "Batumi", "בטומי", "GE", ["בטום"], ["batumi"]),
    ("LIS", "Lisbon", "ליסבון", "PT", ["ליסבון"], ["lisbon"]),
    ("DXB", "Dubai", "דובאי", "AE", ["דובי"], ["dubai"]),
    ("AUH", "Abu Dhabi", "אבו דאבי", "AE", ["אבו-דאבי"], ["abu dhabi"]),
    ("NYC", "New York", "ניו יורק", "US", ["ניו-יורק", "ניויורק"], ["new york", "nyc", "newyork"]),
    ("MIA", "Miami", "מיאמי", "US", [], ["miami"]),
    ("LAX", "Los Angeles", "לוס אנג'לס", "US", ["לוס אנג׳לס"], ["los angeles"]),
    ("BKK", "Bangkok", "בנגקוק", "TH", ["בנקוק"], ["bangkok"]),
    ("HKT", "Phuket", "פוקט", "TH", [], ["phuket"]),
    ("WAW", "Warsaw", "ורשה", "PL", [], ["warsaw"]),
    ("KRK", "Krakow", "קרקוב", "PL", ["קראקוב"], ["krakow", "cracow"]),
    ("BEG", "Belgrade", "בלגרד", "RS", [], ["belgrade"]),
    ("ZRH", "Zurich", "ציריך", "CH", ["צוריך"], ["zurich"]),
    ("CAI", "Cairo", "קהיר", "EG", [], ["cairo"]),
    ("AMM", "Amman", "עמאן", "JO", [], ["amman"]),
    ("ZAG", "Zagreb", "זאגרב", "HR", [], ["zagreb"]),
    ("SPU", "Split", "ספליט", "HR", [], []),
    ("TYO", "Tokyo", "טוקיו", "JP", ["טוקיו"], ["tokyo"]),
    ("DEL", "Delhi", "דלהי", "IN", ["דלהי"], ["delhi"]),
    ("DPS", "Bali", "באלי", "ID", [], ["bali"]),
    ("MLE", "Maldives", "מלדיביים", "MV", ["האיים המלדיביים", "מלדיביים"], ["maldives"]),
]

# (country_code, english, hebrew, gateway city code for flights, [hebrew aliases], [english aliases])
COUNTRIES = [
    ("IL", "Israel", "ישראל", "TLV", [], ["israel"]),
    ("BG", "Bulgaria", "בולגריה", "SOF", ["בולגריא"], ["bulgaria"]),
    ("GR", "Greece", "יוון", "ATH", ["יוון"], ["greece"]),
    ("CY", "Cyprus", "קפריסין", "LCA", ["קפריסין"], ["cyprus"]),
    ("IT", "Italy", "איטליה", "FCO", ["איטליה"], ["italy"]),
    ("ES", "Spain", "ספרד", "MAD", [], ["spain"]),
    ("FR", "France", "צרפת", "PAR", [], ["france"]),
    ("GB", "United Kingdom", "בריטניה", "LON", ["אנגליה", "הממלכה המאוחדת"], ["uk", "united kingdom", "england", "britain"]),
    ("NL", "Netherlands", "הולנד", "AMS", [], ["netherlands", "holland"]),
    ("TR", "Turkey", "טורקיה", "IST", ["תורכיה"], ["turkey"]),
    ("HU", "Hungary", "הונגריה", "BUD", [], ["hungary"]),
    ("CZ", "Czechia", "צ'כיה", "PRG", ["צכיה", "צ׳כיה", "צ'כיה"], ["czechia", "czech republic"]),
    ("DE", "Germany", "גרמניה", "BER", [], ["germany"]),
    ("AT", "Austria", "אוסטריה", "VIE", [], ["austria"]),
    ("RO", "Romania", "רומניה", "OTP", [], ["romania"]),
    ("GE", "Georgia", "גאורגיה", "TBS", ["גיאורגיה", "גאורגיה"], ["georgia"]),
    ("PT", "Portugal", "פורטוגל", "LIS", [], ["portugal"]),
    ("AE", "United Arab Emirates", "איחוד האמירויות", "DXB", ["האמירויות", "אמירויות"], ["uae", "emirates"]),
    ("US", "United States", "ארצות הברית", "NYC", ["ארה\"ב", "ארהב", "אמריקה", "ארה״ב"], ["usa", "united states", "america"]),
    ("TH", "Thailand", "תאילנד", "BKK", ["תאילנד"], ["thailand"]),
    ("PL", "Poland", "פולין", "WAW", [], ["poland"]),
    ("RS", "Serbia", "סרביה", "BEG", [], ["serbia"]),
    ("CH", "Switzerland", "שווייץ", "ZRH", ["שוויץ", "שווייץ"], ["switzerland"]),
    ("EG", "Egypt", "מצרים", "CAI", [], ["egypt"]),
    ("JO", "Jordan", "ירדן", "AMM", [], ["jordan"]),
    ("HR", "Croatia", "קרואטיה", "ZAG", [], ["croatia"]),
    ("JP", "Japan", "יפן", "TYO", [], ["japan"]),
    ("IN", "India", "הודו", "DEL", [], ["india"]),
    ("ID", "Indonesia", "אינדונזיה", "DPS", [], ["indonesia"]),
    ("MV", "Maldives", "מלדיביים", "MLE", [], ["maldives"]),
]

# Israeli regions: domestic stays only (never a flight).  (key, english search name, hebrew)
REGIONS = [
    ("north", "Northern District, Israel", "צפון", ["הצפון", "גליל", "הגליל", "גולן", "הגולן", "רמת הגולן", "כנרת", "הכנרת", "עמק יזרעאל"], ["north", "galilee", "golan", "northern israel"]),
    ("south", "Southern District, Israel", "דרום", ["הדרום", "נגב", "הנגב", "ערבה", "הערבה"], ["south", "negev"]),
    ("center", "Central District, Israel", "מרכז", [], []),
]

# Israeli towns without an airport of their own: stays only. (key, english name, hebrew, [hebrew aliases], [english])
# Names written by hand (public facts). A flight request to one of them asks which airport city is meant.
TOWNS = [
    ("nazareth", "Nazareth", "נצרת", ["נצרת עילית", "נוף הגליל"], ["nazareth"]),
    ("netanya", "Netanya", "נתניה", ["נתנייה"], ["netanya"]),
    ("herzliya", "Herzliya", "הרצליה", ["הרצלייה", "הרצליה פיתוח"], ["herzliya"]),
    ("ashdod", "Ashdod", "אשדוד", [], ["ashdod"]),
    ("ashkelon", "Ashkelon", "אשקלון", ["אשקלן", "אשקלונה"], ["ashkelon"]),
    ("beersheba", "Beersheba", "באר שבע", ["באר-שבע", "בארשבע"], ["beer sheva", "beersheba", "beer sheba"]),
    ("mitzpe", "Mitzpe Ramon", "מצפה רמון", [], ["mitzpe ramon"]),
    ("safed", "Safed", "צפת", ["צפד", "ספד"], ["safed", "tzfat", "zefat"]),
    ("acre", "Acre", "עכו", ["עכוו", "עכה"], ["acre", "akko"]),
    ("nahariya", "Nahariya", "נהריה", ["נהרייה", "נהריא"], ["nahariya"]),
    ("roshpina", "Rosh Pinna", "ראש פינה", [], ["rosh pina", "rosh pinna"]),
    ("caesarea", "Caesarea", "קיסריה", [], ["caesarea"]),
    ("zichron", "Zikhron Ya'akov", "זכרון יעקב", ["זיכרון יעקב", "זכרון"], ["zichron yaakov", "zikhron yaakov"]),
    ("ramatgan", "Ramat Gan", "רמת גן", ["רמת-גן"], ["ramat gan"]),
    ("batyam", "Bat Yam", "בת ים", ["בת-ים"], ["bat yam"]),
    ("rehovot", "Rehovot", "רחובות", [], ["rehovot"]),
    ("petahtikva", "Petah Tikva", "פתח תקווה", ["פתח תקוה", "פתח-תקווה"], ["petah tikva", "petach tikva"]),
    ("rishon", "Rishon LeZion", "ראשון לציון", ["ראשל\"צ", "ראשלצ"], ["rishon lezion"]),
    ("metula", "Metula", "מטולה", [], ["metula"]),
    ("katzrin", "Katzrin", "קצרין", [], ["katzrin"]),
    ("arad", "Arad", "ערד", [], ["arad"]),
    ("kfarblum", "Kfar Blum", "כפר בלום", [], ["kfar blum"]),
    ("eingedi", "Ein Gedi", "עין גדי", [], ["ein gedi"]),
    ("bethlehemgalil", "Bethlehem of Galilee", "בית לחם הגלילית", [], []),
    ("yokneam", "Yokneam", "יקנעם", [], ["yokneam"]),
    ("afula", "Afula", "עפולה", [], ["afula"]),
    ("kiryatshmona", "Kiryat Shmona", "קריית שמונה", ["קרית שמונה", "קרייתשמונה"], ["kiryat shmona"]),
    ("modiin", "Modi'in", "מודיעין", ["מודעין", "מודיעים"], ["modiin"]),
    ("holon", "Holon", "חולון", [], ["holon"]),
    ("hadera", "Hadera", "חדרה", [], ["hadera"]),
    ("kfarsaba", "Kfar Saba", "כפר סבא", ["כפר-סבא"], ["kfar saba"]),
    ("raanana", "Ra'anana", "רעננה", [], ["raanana"]),
    ("hodhasharon", "Hod HaSharon", "הוד השרון", [], ["hod hasharon"]),
    ("nesziona", "Ness Ziona", "נס ציונה", [], ["ness ziona", "nes ziona"]),
    ("beitshemesh", "Beit Shemesh", "בית שמש", [], ["beit shemesh"]),
    ("karmiel", "Karmiel", "כרמיאל", [], ["karmiel"]),
    ("tiratcarmel", "Tirat Carmel", "טירת כרמל", [], ["tirat carmel"]),
    ("migdalhaemek", "Migdal HaEmek", "מגדל העמק", [], ["migdal haemek"]),
    ("beitshean", "Beit She'an", "בית שאן", [], ["beit shean"]),
    ("dimona", "Dimona", "דימונה", [], ["dimona"]),
    ("ramla", "Ramla", "רמלה", [], ["ramla"]),
    ("oryehuda", "Or Yehuda", "אור יהודה", [], ["or yehuda"]),
    ("yavne", "Yavne", "יבנה", [], ["yavne"]),
]

# Hebrew labels for board basis and amenities (shared by the answer text and the live layer)
BOARD_HE = {"RO": "לינה בלבד", "BB": "לינה וארוחת בוקר", "HB": "חצי פנסיון", "FB": "פנסיון מלא", "AI": "הכל כלול"}
AMENITY_HE = {"POOL": "בריכה", "GYM": "חדר כושר", "SPA": "ספא", "BEACH": "חוף"}


# ---- round 5: more destinations people ask for (cities with the airports Israel's carriers fly to, and countries)
CITIES += [
    ("OPO", "Porto", "פורטו", "PT", ["פורטה"], ["porto"]),
    ("SVQ", "Seville", "סביליה", "ES", ["סביליא", "סבייה"], ["seville"]),
    ("AGP", "Malaga", "מלגה", "ES", ["מאלגה"], ["malaga"]),
    ("VLC", "Valencia", "ולנסיה", "ES", ["ואלנסיה", "ולנסייה"], ["valencia"]),
    ("IBZ", "Ibiza", "איביזה", "ES", ["אביזה", "איביצה"], ["ibiza"]),
    ("PMI", "Palma de Mallorca", "מיורקה", "ES", ["מאיורקה", "פלמה", "פלמה דה מיורקה", "מיורקא"], ["mallorca", "majorca", "palma"]),
    ("CFU", "Corfu", "קורפו", "GR", ["קורפוס"], ["corfu"]),
    ("KGS", "Kos", "קוס", "GR", [], ["kos"]),
    ("ZTH", "Zakynthos", "זקינתוס", "GR", ["זקינטוס", "זאקינתוס"], ["zakynthos", "zante"]),
    ("FLR", "Florence", "פירנצה", "IT", ["פלורנס", "פיירנצה"], ["florence"]),
    ("BLQ", "Bologna", "בולוניה", "IT", ["בולוניא"], ["bologna"]),
    ("VRN", "Verona", "ורונה", "IT", ["וורונה"], ["verona"]),
    ("BRI", "Bari", "בארי", "IT", [], ["bari"]),
    ("PMO", "Palermo", "פלרמו", "IT", ["פאלרמו"], ["palermo"]),
    ("CTA", "Catania", "קטניה", "IT", [], ["catania"]),
    ("SZG", "Salzburg", "זלצבורג", "AT", ["זאלצבורג"], ["salzburg"]),
    ("BRU", "Brussels", "בריסל", "BE", ["ברוסל"], ["brussels"]),
    ("GVA", "Geneva", "ז'נבה", "CH", ["ג'נבה", "זנבה", "ג׳נבה", "ז׳נבה"], ["geneva"]),
    ("BSL", "Basel", "באזל", "CH", [], ["basel"]),
    ("CPH", "Copenhagen", "קופנהגן", "DK", ["קופנהאגן"], ["copenhagen"]),
    ("ARN", "Stockholm", "סטוקהולם", "SE", ["שטוקהולם"], ["stockholm"]),
    ("HEL", "Helsinki", "הלסינקי", "FI", [], ["helsinki"]),
    ("RVN", "Rovaniemi", "רובניימי", "FI", ["רובניאמי", "לפלנד"], ["rovaniemi", "lapland"]),
    ("RIX", "Riga", "ריגה", "LV", [], ["riga"]),
    ("VNO", "Vilnius", "וילנה", "LT", ["וילניוס"], ["vilnius"]),
    ("TLL", "Tallinn", "טאלין", "EE", ["טלין"], ["tallinn"]),
    ("RAK", "Marrakech", "מרקש", "MA", ["מראקש", "מרקאש"], ["marrakech", "marrakesh"]),
    ("BAK", "Baku", "באקו", "AZ", ["בקו"], ["baku"]),
    ("TIA", "Tirana", "טירנה", "AL", ["טיראנה"], ["tirana"]),
    ("ZNZ", "Zanzibar", "זנזיבר", "TZ", ["זנזיבאר"], ["zanzibar"]),
    ("TIV", "Tivat", "טיווט", "ME", ["טיוואט"], ["tivat"]),
    ("DUB", "Dublin", "דבלין", "IE", ["דבלן"], ["dublin"]),
    ("EDI", "Edinburgh", "אדינבורו", "GB", ["אדינבורג", "אדימבורו"], ["edinburgh"]),
    ("LJU", "Ljubljana", "לובליאנה", "SI", ["ליובליאנה"], ["ljubljana"]),
    ("GNB", "Grenoble", "גרנובל", "FR", [], ["grenoble"]),
    ("EVN", "Yerevan", "ירוואן", "AM", ["יירוואן"], ["yerevan"]),
    ("OSL", "Oslo", "אוסלו", "NO", [], ["oslo"]),
    ("GDN", "Gdansk", "גדנסק", "PL", [], ["gdansk"]),
    ("LYS", "Lyon", "ליון", "FR", ["ליאון"], ["lyon"]),
    ("HAM", "Hamburg", "המבורג", "DE", [], ["hamburg"]),
    ("MLA", "Valletta", "ולטה", "MT", ["מאלטה"], ["valletta"]),
]
COUNTRIES += [
    ("ME", "Montenegro", "מונטנגרו", "TIV", ["מונטנגרו", "מונטנגרא"], ["montenegro"]),
    ("SI", "Slovenia", "סלובניה", "LJU", [], ["slovenia"]),
    ("AL", "Albania", "אלבניה", "TIA", [], ["albania"]),
    ("AZ", "Azerbaijan", "אזרבייג'ן", "BAK", ["אזרבייג׳ן", "אזרבייגן", "אזרביג'ן"], ["azerbaijan"]),
    ("AM", "Armenia", "ארמניה", "EVN", [], ["armenia"]),
    ("FI", "Finland", "פינלנד", "HEL", [], ["finland"]),
    ("IE", "Ireland", "אירלנד", "DUB", ["אירלנד"], ["ireland"]),
    ("BE", "Belgium", "בלגיה", "BRU", [], ["belgium"]),
    ("DK", "Denmark", "דנמרק", "CPH", [], ["denmark"]),
    ("SE", "Sweden", "שוודיה", "ARN", ["שבדיה"], ["sweden"]),
    ("NO", "Norway", "נורווגיה", "OSL", ["נורבגיה"], ["norway"]),
    ("MA", "Morocco", "מרוקו", "RAK", ["מרוקו"], ["morocco"]),
    ("LV", "Latvia", "לטביה", "RIX", [], ["latvia"]),
    ("LT", "Lithuania", "ליטא", "VNO", [], ["lithuania"]),
    ("EE", "Estonia", "אסטוניה", "TLL", [], ["estonia"]),
    ("TZ", "Tanzania", "טנזניה", "ZNZ", [], ["tanzania"]),
    ("MT", "Malta", "מלטה", "MLA", ["מאלטה"], ["malta"]),
]


# ---- landmarks and neighbourhoods people write instead of the city ("מלון ליד מגדל אייפל")
LANDMARKS = {
    "PAR": ["מגדל אייפל", "האייפל", "שאנז אליזה", "הלובר", "מונמרטר", "לה דפנס", "דיסנילנד פריז"],
    "FCO": ["קולוסאום", "הקולוסיאום", "הוותיקן", "ואטיקן", "טרסטוורה"],
    "NYC": ["מנהטן", "ברוקלין", "טיימס סקוור", "קווינס", "סנטרל פארק"],
    "DXB": ["בורג' ח'ליפה", "בורג חליפה", "דובאי מרינה", "פאלם ג'ומיירה"],
    "BCN": ["סגרדה פמיליה", "רמבלס"],
    "LON": ["ווסטמינסטר", "בקינגהאם", "ביג בן"],
    "BER": ["שער ברנדנבורג"],
    "IST": ["סולטן אחמט", "אגיה סופיה"],
    "ATH": ["אקרופוליס", "פלאקה"],
    "AMS": ["דאם", "ואן גוך"],
}
for _code, _names in LANDMARKS.items():
    for _row in CITIES:
        if _row[0] == _code:
            _row[4].extend(_names)


# ---- flexible-destination search ("cheap flight to Europe in March"): which countries count as Europe
EUROPE = {"BG", "GR", "CY", "IT", "ES", "FR", "GB", "DE", "NL", "BE", "AT", "CH", "PT", "IE", "CZ", "HU", "PL", "RO", "HR", "RS", "ME",
          "SI", "AL", "GE", "AM", "DK", "SE", "NO", "FI", "EE", "LV", "LT", "MT", "SK", "TR", "IS", "AZ", "BA", "MK"}
CITY_BY_CODE = {row[0]: {"code": row[0], "name_en": row[1], "name_he": row[2], "country": row[3]} for row in CITIES}
