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
    ("PRG", "Prague", "פראג", "CZ", ["פראג"], ["prague"]),
    ("BER", "Berlin", "ברלין", "DE", [], ["berlin"]),
    ("MUC", "Munich", "מינכן", "DE", ["מינכן"], ["munich"]),
    ("FRA", "Frankfurt", "פרנקפורט", "DE", [], ["frankfurt"]),
    ("VIE", "Vienna", "וינה", "AT", [], ["vienna"]),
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
