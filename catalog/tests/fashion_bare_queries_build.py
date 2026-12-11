"""Builds `fashion_bare_queries.json`: about 500 fashion queries the way shoppers type them, each with what the first
eight results must be. Run once (`python catalog/tests/fashion_bare_queries_build.py`), review the JSON, commit it.

A query record:  q, group, types (keys of fashion_judge.FAMILY), brand (engine brand key), store (store-name fragment for a
store's own label), colour, gender (men|women|kids), size, model (regexes over the title, any one), price_max, unstocked.
"""
from __future__ import annotations

import json
import os
import itertools

HERE = os.path.dirname(os.path.abspath(__file__))
Q: list[dict] = []
SEEN: set = set()


def add(q, group, **kw):
    if q in SEEN:
        return
    SEEN.add(q)
    d = {"q": q, "group": group}
    d.update({k: v for k, v in kw.items() if v not in (None, [], "")})
    Q.append(d)


# ── 1. bare types ──────────────────────────────────────────────────────────────────────────────────────────────────
BARE = [
    ("חולצה", "shirt"), ("חולצות", "shirt"), ("חולצת טי", "tshirt"), ("טישירט", "tshirt"), ("טי שירט", "tshirt"), ("חולצת פולו", "polo"), ("פולו", "polo"),
    ("חולצה מכופתרת", "shirt"), ("גופיה", "top"), ("טופ", "top"), ("מכנסיים", "pants"), ("מכנסיים ארוכים", "pants"), ("מכנס", "pants"),
    ("ג'ינס", "jeans"), ("מכנסי ג'ינס", "jeans"), ("שורט", "shorts"), ("מכנסיים קצרים", "shorts"), ("טייץ", "tights"), ("טייצים", "tights"),
    ("שמלה", "dress"), ("שמלות", "dress"), ("שמלת ערב", "dress"), ("חצאית", "skirt"), ("חצאיות", "skirt"),
    ("קפוצ'ון", "hoodie"), ("סווטשירט", "hoodie"), ("סוודר", "sweater"), ("קרדיגן", "sweater"), ("ג'קט", "jacket"), ("מעיל", "coat"), ("מעילים", "coat"),
    ("פארקה", "coat"), ("אימונית", "tracksuit"), ("טרנינג", "tracksuit"), ("בגד ים", "swimwear"), ("ביקיני", "swimwear"), ("בגדי ים", "swimwear"),
    ("תחתונים", "underwear"), ("בוקסר", "underwear"), ("חזיה", "bra"), ("פיג'מה", "pajamas"), ("גרביים", "socks"), ("גרבי ספורט", "socks"),
    ("נעליים", "shoes"), ("נעלי ספורט", "sneakers"), ("סניקרס", "sneakers"), ("נעלי סניקרס", "sneakers"), ("סנדלים", "sandals"), ("סנדל", "sandals"),
    ("כפכפים", "flipflops"), ("כפכף", "flipflops"), ("נעלי אצבע", "flipflops"), ("נעלי בית", "slippers"), ("נעלי ריצה", "running_shoes"),
    ("נעלי כדורגל", "football_shoes"), ("נעלי כדורסל", "basketball_shoes"), ("נעלי טניס", "tennis_shoes"), ("נעלי טיולים", "hiking_shoes"),
    ("נעלי הליכה", "sneakers"), ("נעלי אימון", "training_shoes"), ("מגפיים", "boots"), ("מגפונים", "boots"), ("נעלי עקב", "heels"), ("בלרינות", "flats"),
    ("מוקסינים", "loafers"), ("קרוקס קלוג", "clog"), ("תיק", "bag"), ("תיקים", "bag"), ("תיק גב", "backpack"), ("תרמיל", "backpack"), ("תיק צד", "bag"),
    ("ארנק", "wallet"), ("מזוודה", "suitcase"), ("חגורה", "belt"), ("חגורות", "belt"), ("כובע", "hat"), ("כובעים", "hat"), ("צעיף", "scarf"),
    ("כפפות", "gloves"), ("משקפי שמש", "sunglasses"), ("כדור", "ball"), ("תיק ספורט", "bag"), ("וסט", "vest"),
    ("shoes", "shoes"), ("sneakers", "sneakers"), ("hoodie", "hoodie"), ("t shirt", "tshirt"), ("jeans", "jeans"), ("dress", "dress"), ("jacket", "jacket"),
    ("running shoes", "running_shoes"), ("sandals", "sandals"), ("backpack", "backpack"), ("slides", "flipflops"), ("leggings", "tights"), ("shorts", "shorts"),
]
for q, t in BARE:
    add(q, "bare_type", types=[t])

# ── 2. brand only ─────────────────────────────────────────────────────────────────────────────────────────────────
BRANDS = [("נייקי", "nike"), ("נייק", "nike"), ("nike", "nike"), ("אדידס", "adidas"), ("adidas", "adidas"), ("פומה", "puma"), ("puma", "puma"),
          ("סקצ'רס", "skechers"), ("סקצרס", "skechers"), ("skechers", "skechers"), ("קרוקס", "crocs"), ("crocs", "crocs"),
          ("ניו באלאנס", "new balance"), ("new balance", "new balance"), ("אסיקס", "asics"), ("asics", "asics"), ("ריבוק", "reebok"), ("reebok", "reebok"),
          ("ונס", "vans"), ("vans", "vans"), ("קונברס", "converse"), ("converse", "converse"), ("הוקה", "hoka"), ("hoka", "hoka"),
          ("סאקוני", "saucony"), ("saucony", "saucony"), ("אנדר ארמור", "under armour"), ("under armour", "under armour"),
          ("סטיב מאדן", "steve madden"), ("steve madden", "steve madden"), ("ג'ורדן", "jordan"), ("jordan", "jordan"),
          ("לקוסט", "lacoste"), ("lacoste", "lacoste"), ("טומי הילפיגר", "tommy hilfiger"), ("קלווין קליין", "calvin klein"),
          ("ליוויס", "levis"), ("levis", "levis"), ("קולומביה", "columbia"), ("הוגו בוס", "hugo"), ("ראלף לורן", "ralph lauren"),
          ("בירקנשטוק", "birkenstock"), ("דר מרטינס", "dr martens"), ("טימברלנד", "timberland"), ("פילה", "fila"), ("מיזונו", "mizuno"),
          ("ברוקס", "brooks"), ("סלומון", "salomon"), ("אומברו", "umbro"), ("קאפה", "kappa"), ("אוקלי", "oakley"), ("קנת קול", "kenneth cole"),
          ("דיזל", "diesel"), ("גאנט", "gant"), ("אלסה", "ellesse"), ("ספידו", "speedo")]
for q, b in BRANDS:
    add(q, "brand", brand=b)
for q, s in [("פוקס", "פוקס"), ("רנואר", "רנואר"), ("המשביר", "המשביר"), ("פקטורי 54", "פקטורי")]:
    add(q, "brand", store=s)

# ── 3. brand + model ──────────────────────────────────────────────────────────────────────────────────────────────
MODELS = [
    ("נייקי אייר פורס 1", "nike", [r"air force 1|אייר פורס 1|af1"]), ("nike air force 1", "nike", [r"air force 1|af1|אייר פורס 1"]),
    ("נייקי אייר מקס", "nike", [r"air max|אייר מקס"]), ("nike air max 90", "nike", [r"air max 90|אייר מקס 90"]), ("נייקי דאנק", "nike", [r"dunk|דאנק"]),
    ("נייקי פגסוס", "nike", [r"pegasus|פגסוס|פגאסוס"]), ("nike pegasus 41", "nike", [r"pegasus.{0,4}41|פגסוס 41"]), ("נייקי קורטז", "nike", [r"cortez|קורטז"]),
    ("נייקי וומרו", "nike", [r"vomero|וומרו"]), ("נייקי מרקוריאל", "nike", [r"mercurial|מרקוריאל"]), ("נייקי טק", "nike", [r"tech|טק"]),
    ("אדידס סמבה", "adidas", [r"samba|סמבה"]), ("adidas samba", "adidas", [r"samba|סמבה"]), ("אדידס גאזל", "adidas", [r"gazelle|גאזל|גזל"]),
    ("אדידס קמפוס", "adidas", [r"campus|קמפוס"]), ("אדידס סופרסטאר", "adidas", [r"superstar|סופרסטאר"]), ("אדידס סטן סמית", "adidas", [r"stan smith|סטן סמית"]),
    ("אדידס אולטרהבוסט", "adidas", [r"ultraboost|אולטרהבוסט|ultra boost"]), ("אדידס אדילט", "adidas", [r"adilette|אדילט"]), ("אדידס ספיישל", "adidas", [r"spezial|ספיציאל|ספיישל"]),
    ("אדידס פורום", "adidas", [r"forum|פורום"]), ("אדידס פרדטור", "adidas", [r"predator|פרדטור"]), ("adidas ultraboost 5", "adidas", [r"ultraboost 5|ultra ?boost.{0,4}5"]),
    ("ניו באלאנס 574", "new balance", [r"574"]), ("ניו באלאנס 530", "new balance", [r"530"]), ("new balance 9060", "new balance", [r"9060"]), ("ניו באלאנס 990", "new balance", [r"990"]),
    ("ניו באלאנס 327", "new balance", [r"327"]), ("new balance 2002r", "new balance", [r"2002"]), ("ניו באלאנס פרש פום", "new balance", [r"fresh foam|פרש פום"]),
    ("אסיקס ג'ל קאיאנו", "asics", [r"kayano|קאיאנו"]), ("אסיקס נימבוס", "asics", [r"nimbus|נימבוס"]), ("asics gel 1130", "asics", [r"1130"]), ("אסיקס נובבלאסט", "asics", [r"novablast|נובהבלאסט|נובבלאסט"]),
    ("אסיקס גל", "asics", [r"gel|ג'ל|גל"]), ("הוקה קליפטון", "hoka", [r"clifton|קליפטון"]), ("הוקה בונדי", "hoka", [r"bondi|בונדי"]), ("hoka mach", "hoka", [r"mach|מאך"]),
    ("סאקוני טריומף", "saucony", [r"triumph|טריומף"]), ("סאקוני גייד", "saucony", [r"guide|גייד"]), ("סאקוני ריד", "saucony", [r"ride|רייד"]),
    ("פומה סודה", "puma", [r"suede|סווייד|סודה"]), ("פומה ספידקט", "puma", [r"speedcat|ספידקט"]), ("פומה פלרמו", "puma", [r"palermo|פלרמו"]), ("פומה קאלי", "puma", [r"cali|קאלי"]),
    ("סקצרס די לייטס", "skechers", [r"d.?lites|די.?לייטס"]), ("סקצרס גו ווק", "skechers", [r"go ?walk|גו ווק"]), ("skechers arch fit", "skechers", [r"arch fit|ארץ' פיט"]),
    ("קרוקס קלאסיק", "crocs", [r"classic|קלאסי"]), ("קרוקס קלוג", "crocs", [r"clog|קלוג"]), ("קרוקס ג'יביטס", "crocs", [r"jibbitz|ג'יביט"]), ("קרוקס סלייד", "crocs", [r"slide|סלייד"]),
    ("ונס אולד סקול", "vans", [r"old skool|אולד סקול"]), ("vans old skool", "vans", [r"old skool|אולד סקול"]), ("קונברס צ'אק טיילור", "converse", [r"chuck|צ'אק|אולסטאר|all star"]),
    ("קונברס אול סטאר", "converse", [r"all star|אולסטאר|אול סטאר|chuck"]), ("ריבוק קלאב סי", "reebok", [r"club c|קלאב"]), ("ג'ורדן 1", "jordan", [r"jordan.{0,6}1\b|ג'ורדן 1"]),
    ("נייקי ג'ורדן", "nike", [r"jordan|ג'ורדן"]), ("אנדר ארמור צ'ארג'ד", "under armour", [r"charged|צ'ארג"]), ("דר מרטינס 1460", "dr martens", [r"1460"]),
    ("בירקנשטוק ארזונה", "birkenstock", [r"arizona|ארזונה"]), ("אדידס אלפאבונס", "adidas", [r"alphabounce|אלפאבאונס"]),
    ("נייקי אייר ג'ורדן 1 לואו", "nike", [r"jordan.{0,12}low|ג'ורדן.*לואו|1 low"]), ("נייקי רבולושן", "nike", [r"revolution|רבולושן"]),
    ("אדידס יוניסקס כפכף אדילט", "adidas", [r"adilette|אדילט"]), ("נייקי פנדה דאנק", "nike", [r"dunk.*panda|panda|דאנק"]), ("אדידס טרקס", "adidas", [r"terrex|טרקס"]),
]
for q, b, m in MODELS:
    add(q, "brand_model", brand=b, model=m)

# ── 4. colour + size ──────────────────────────────────────────────────────────────────────────────────────────────
for q, b, c, s in [("אדידס שחור 42", "adidas", "black", "42"), ("נייקי לבן 43", "nike", "white", "43"), ("נייקי שחור 44", "nike", "black", "44"),
                   ("פומה שחור 40", "puma", "black", "40"), ("אדידס לבן 41", "adidas", "white", "41"), ("ניו באלאנס אפור 42", "new balance", "grey", "42"),
                   ("אסיקס כחול 43", "asics", "blue", "43"), ("סקצרס שחור 38", "skechers", "black", "38"), ("קרוקס שחור 39", "crocs", "black", "39"),
                   ("נייקי אדום 45", "nike", "red", "45"), ("adidas black 42", "adidas", "black", "42"), ("nike white 40", "nike", "white", "40")]:
    add(q, "colour_size", brand=b, colour=c, size=s)
for q, t, c in [("שמלה שחורה", "dress", "black"), ("שמלה לבנה", "dress", "white"), ("שמלה אדומה", "dress", "red"), ("שמלה כחולה", "dress", "blue"), ("שמלה ירוקה", "dress", "green"),
                ("חולצה שחורה", "shirt", "black"), ("חולצה לבנה", "shirt", "white"), ("חולצה כחולה", "shirt", "blue"), ("חולצה אדומה", "shirt", "red"), ("חולצה ורודה", "shirt", "pink"),
                ("חולצה ירוקה", "shirt", "green"), ("חולצה צהובה", "shirt", "yellow"), ("מכנסיים שחורים", "pants", "black"), ("מכנסיים כחולים", "pants", "blue"),
                ("מכנסיים בז'", "pants", "beige"), ("מכנסיים אפורים", "pants", "grey"), ("ג'ינס כחול", "jeans", "blue"), ("ג'ינס שחור", "jeans", "black"),
                ("סניקרס לבנים", "sneakers", "white"), ("סניקרס שחורים", "sneakers", "black"), ("נעלי ספורט לבנות", "sneakers", "white"), ("נעלי ספורט שחורות", "sneakers", "black"),
                ("נעלי ריצה כחולות", "running_shoes", "blue"), ("נעלי ריצה שחורות", "running_shoes", "black"), ("כפכפים שחורים", "flipflops", "black"), ("סנדלים חומים", "sandals", "brown"),
                ("מגפיים שחורים", "boots", "black"), ("נעלי בית ורודות", "slippers", "pink"), ("תיק שחור", "bag", "black"), ("תיק גב כחול", "backpack", "blue"),
                ("קפוצ'ון אפור", "hoodie", "grey"), ("קפוצ'ון שחור", "hoodie", "black"), ("ג'קט שחור", "jacket", "black"), ("מעיל שחור", "coat", "black"),
                ("חגורה שחורה", "belt", "black"), ("כובע שחור", "hat", "black"), ("טייץ שחור", "tights", "black"), ("בגד ים שחור", "swimwear", "black"), ("חצאית שחורה", "skirt", "black"),
                ("סוודר אפור", "sweater", "grey"), ("טישירט לבנה", "tshirt", "white"), ("black dress", "dress", "black"), ("white sneakers", "sneakers", "white"), ("black hoodie", "hoodie", "black")]:
    add(q, "colour_size", types=[t], colour=c)
for q, t, s, g in [("שמלה M", "dress", "m", "women"), ("חולצה L", "shirt", "l", None), ("חולצה XL", "shirt", "xl", None), ("טישירט S", "tshirt", "s", None),
                   ("מכנסיים XL", "pants", "xl", None), ("קפוצ'ון L", "hoodie", "l", None), ("נעלי ריצה 42", "running_shoes", "42", None), ("סניקרס 40", "sneakers", "40", None),
                   ("נעלי ספורט 44", "sneakers", "44", None), ("סנדלים 38", "sandals", "38", None), ("כפכפים 41", "flipflops", "41", None), ("מגפיים 39", "boots", "39", None),
                   ("נעלי בית 37", "slippers", "37", None), ("נעליים מידה 43", "shoes", "43", None), ("נעליים מידה 36", "shoes", "36", None), ("ג'ינס 32", "jeans", "32", None),
                   ("מכנסיים 30", "pants", "30", None), ("נעלי כדורגל 42", "football_shoes", "42", None), ("סניקרס לנשים 38", "sneakers", "38", "women"), ("סניקרס לגברים 45", "sneakers", "45", "men"),
                   ("shoes size 42", "shoes", "42", None), ("sneakers 41", "sneakers", "41", None)]:
    add(q, "colour_size", types=[t], size=s, gender=g)

# ── 5. gender and age ─────────────────────────────────────────────────────────────────────────────────────────────
for q, t, g in [("נעלי ריצה לנשים", "running_shoes", "women"), ("נעלי ריצה לגברים", "running_shoes", "men"), ("סניקרס לנשים", "sneakers", "women"), ("סניקרס לגברים", "sneakers", "men"),
                ("נעלי ספורט לנשים", "sneakers", "women"), ("נעלי ספורט לגברים", "sneakers", "men"), ("חולצה לגברים", "shirt", "men"), ("חולצה לנשים", "shirt", "women"),
                ("חולצה כחולה לגברים", "shirt", "men"), ("מכנסיים לגברים", "pants", "men"), ("מכנסיים לנשים", "pants", "women"), ("ג'ינס לנשים", "jeans", "women"), ("ג'ינס לגברים", "jeans", "men"),
                ("קפוצ'ון לגברים", "hoodie", "men"), ("קפוצ'ון לנשים", "hoodie", "women"), ("ג'קט לנשים", "jacket", "women"), ("מעיל לגברים", "coat", "men"), ("מעיל לנשים", "coat", "women"),
                ("סנדלים לנשים", "sandals", "women"), ("סנדלים לגברים", "sandals", "men"), ("כפכפים לנשים", "flipflops", "women"), ("כפכפים לגברים", "flipflops", "men"),
                ("נעלי בית לנשים", "slippers", "women"), ("נעלי בית לגברים", "slippers", "men"), ("מגפיים לנשים", "boots", "women"), ("טייץ לנשים", "tights", "women"),
                ("בגד ים לנשים", "swimwear", "women"), ("בגד ים לגברים", "swimwear", "men"), ("תחתונים לנשים", "underwear", "women"), ("תחתונים לגברים", "underwear", "men"),
                ("שמלה לנשים", "dress", "women"), ("חצאית לנשים", "skirt", "women"), ("תיק לנשים", "bag", "women"), ("תיק לגברים", "bag", "men"), ("אימונית לגברים", "tracksuit", "men"),
                ("גרביים לגברים", "socks", "men"), ("כובע לגברים", "hat", "men"), ("נעלי כדורגל לגברים", "football_shoes", "men"), ("men shoes", "shoes", "men"), ("women sneakers", "sneakers", "women"),
                ("נעלי ילדים", "shoes", "kids"), ("סניקרס לילדים", "sneakers", "kids"), ("נעלי ילדות", "shoes", "kids"), ("נעלי בנים", "shoes", "kids"), ("חולצה לילדים", "shirt", "kids"),
                ("מכנסיים לילדים", "pants", "kids"), ("שמלה לילדות", "dress", "kids"), ("קפוצ'ון לילדים", "hoodie", "kids"), ("בגד ים לילדים", "swimwear", "kids"), ("נעלי תינוקות", "shoes", "kids"),
                ("סנדלים לילדים", "sandals", "kids"), ("כפכפים לילדים", "flipflops", "kids"), ("נעלי כדורגל לילדים", "football_shoes", "kids"), ("תיק גב לילדים", "backpack", "kids"),
                ("מגפיים לילדים", "boots", "kids"), ("נעלי ריצה לילדים", "running_shoes", "kids"), ("בגדי תינוקות", None, "kids"), ("בגדי ילדים", None, "kids"),
                ("נעלי יוניסקס", "shoes", None), ("סניקרס יוניסקס", "sneakers", None)]:
    add(q, "gender_age", types=[t] if t else None, gender=g)
for q, b, g in [("נייקי לנשים", "nike", "women"), ("נייקי לגברים", "nike", "men"), ("אדידס לנשים", "adidas", "women"), ("אדידס לגברים", "adidas", "men"), ("נייקי ילדים", "nike", "kids"),
                ("אדידס ילדים", "adidas", "kids"), ("פומה לנשים", "puma", "women"), ("פומה לגברים", "puma", "men"), ("קרוקס לילדים", "crocs", "kids"), ("סקצרס לנשים", "skechers", "women")]:
    add(q, "gender_age", brand=b, gender=g)

# ── 6. typos and Hebrew spellings ─────────────────────────────────────────────────────────────────────────────────
for q, b in [("נייקי", "nike"), ("נייק", "nike"), ("נייקיי", "nike"), ("אדידאס", "adidas"), ("אדידס", "adidas"), ("אדדס", "adidas"), ("adiddas", "adidas"), ("adidass", "adidas"),
             ("nikee", "nike"), ("nikey", "nike"), ("פומא", "puma"), ("pumma", "puma"), ("סקצ׳רס", "skechers"), ("סקטשרס", "skechers"), ("סקאצרס", "skechers"), ("קרוקז", "crocs"),
             ("קרוקס", "crocs"), ("ניו בלאנס", "new balance"), ("ניובאלאנס", "new balance"), ("אסיקס", "asics"), ("אסיקז", "asics"), ("ריבוק", "reebok"), ("רבוק", "reebok"),
             ("וואנס", "vans"), ("קנברס", "converse"), ("הוקא", "hoka"), ("אנדרארמור", "under armour"), ("לקוסטה", "lacoste")]:
    add(q, "typo", brand=b)
for q, t in [("סנקרס", "sneakers"), ("סניקרז", "sneakers"), ("סניקרס", "sneakers"), ("כפכפין", "flipflops"), ("כפכפם", "flipflops"), ("נעלי רצה", "running_shoes"), ("נעלי ריצא", "running_shoes"),
             ("שמלא", "dress"), ("שמלאות", "dress"), ("חולצא", "shirt"), ("חולצות טי שרט", "tshirt"), ("מכנסים", "pants"), ("מכנסיים ג'נס", "jeans"), ("גקט", "jacket"), ("ג׳קט", "jacket"),
             ("קפוצון", "hoodie"), ("קפוצ׳ון", "hoodie"), ("סווטשרט", "hoodie"), ("סוטשירט", "hoodie"), ("סנדאלים", "sandals"), ("סנדלם", "sandals"), ("מגפים", "boots"), ("נעלים", "shoes"),
             ("נעליי ספורט", "sneakers"), ("נעלי בית נשים", "slippers"), ("בגדי ים", "swimwear"), ("בגד-ים", "swimwear"), ("טייצ", "tights"), ("חגורא", "belt"), ("תיק גאב", "backpack"),
             ("sneekers", "sneakers"), ("sneakrs", "sneakers"), ("hoddie", "hoodie"), ("jeens", "jeans"), ("sandles", "sandals"), ("runing shoes", "running_shoes"), ("dres", "dress")]:
    add(q, "typo", types=[t])
for q, b, m in [("נייקי אייר פורס", "nike", [r"air force|אייר פורס"]), ("נייקי אייר פורז 1", "nike", [r"air force 1|אייר פורס 1"]), ("נייקי איר מקס", "nike", [r"air max|אייר מקס"]),
                ("אדידס סמבא", "adidas", [r"samba|סמבה"]), ("אדידס גזל", "adidas", [r"gazelle|גאזל|גזל"]), ("nike air forse 1", "nike", [r"air force 1|אייר פורס 1"]),
                ("adidas sambba", "adidas", [r"samba|סמבה"]), ("ניו באלנס 574", "new balance", [r"574"]), ("נייקי פגאסוס", "nike", [r"pegasus|פגסוס|פגאסוס"]), ("אסיקס קיאנו", "asics", [r"kayano|קאיאנו"])]:
    add(q, "typo", brand=b, model=m)

# ── 7. filler words ───────────────────────────────────────────────────────────────────────────────────────────────
for q, t, kw in [("תביא לי בבקשה נעלי ריצה", "running_shoes", {}), ("אני מחפש חולצה שחורה", "shirt", {"colour": "black"}), ("רוצה לקנות סניקרס לבנים", "sneakers", {"colour": "white"}),
                 ("מחפשת שמלה לחתונה", "dress", {}), ("אפשר נעלי בית לנשים", "slippers", {"gender": "women"}), ("מחפש מכנסי ג'ינס לגברים", "jeans", {"gender": "men"}),
                 ("איפה אפשר למצוא כפכפים", "flipflops", {}), ("תראה לי תיק גב", "backpack", {}), ("בבקשה קפוצ'ון אפור", "hoodie", {"colour": "grey"}), ("מישהו מכיר נעלי כדורגל", "football_shoes", {}),
                 ("חפשו לי סנדלים לנשים", "sandals", {"gender": "women"}), ("אני צריך נעלי ספורט", "sneakers", {}), ("הכי טוב סניקרס", "sneakers", {}), ("נעלי ריצה טובות", "running_shoes", {}),
                 ("חולצה יפה לגברים", "shirt", {"gender": "men"}), ("מעיל חם לחורף", "coat", {}), ("שמלה אלגנטית", "dress", {}), ("נעליים נוחות", "shoes", {}), ("בגד ים מומלץ לנשים", "swimwear", {"gender": "women"}),
                 ("i want black hoodie", "hoodie", {"colour": "black"}), ("looking for running shoes", "running_shoes", {}), ("please show me white sneakers", "sneakers", {"colour": "white"})]:
    add(q, "filler", types=[t], **kw)
for q, b, kw in [("תביא לי בבקשה אדידס שחור", "adidas", {"colour": "black"}), ("אני רוצה נעלי נייקי", "nike", {}), ("מחפש נעלי פומה", "puma", {}), ("נעלי אדידס בבקשה", "adidas", {}),
                 ("רוצה סניקרס של נייקי", "nike", {}), ("תביא נייקי אייר פורס 42", "nike", {"size": "42", "model": [r"air force|אייר פורס"]}), ("סקצרס נוחות להליכה", "skechers", {}),
                 ("אני מחפש קרוקס לילדים", "crocs", {"gender": "kids"}), ("אסיקס לריצה", "asics", {})]:
    add(q, "filler", brand=b, **kw)

# ── 8. price words ────────────────────────────────────────────────────────────────────────────────────────────────
for q, t, p in [("נעלי ריצה עד 300", "running_shoes", 300), ("סניקרס עד 400", "sneakers", 400), ("שמלה עד 200", "dress", 200), ("חולצה עד 100", "shirt", 100), ("מכנסיים עד 150", "pants", 150),
                ("כפכפים עד 100", "flipflops", 100), ("קפוצ'ון עד 200", "hoodie", 200), ("תיק גב עד 250", "backpack", 250), ("נעלי בית עד 80", "slippers", 80), ("ג'ינס עד 200", "jeans", 200),
                ("נעלי ספורט מתחת ל 300", "sneakers", 300), ("חולצה מתחת ל-50", "shirt", 50), ("סנדלים עד 200", "sandals", 200), ("מעיל עד 500", "coat", 500), ("טישירט עד 60", "tshirt", 60)]:
    add(q, "price", types=[t], price_max=p)
for q, b, p in [("נייקי עד 300", "nike", 300), ("אדידס עד 250", "adidas", 250), ("פומה עד 200", "puma", 200), ("קרוקס עד 150", "crocs", 150)]:
    add(q, "price", brand=b, price_max=p)
for q, t in [("נעליים זולות", "shoes"), ("סניקרס זול", "sneakers"), ("חולצה זולה", "shirt"), ("שמלה בהנחה", "dress"), ("נעלי ריצה במבצע", "running_shoes"), ("קפוצ'ון בזול", "hoodie"),
             ("כפכפים זולים", "flipflops"), ("מכנסיים במבצע", "pants")]:
    add(q, "price", types=[t])

# ── 9. types the stores do not stock (the answer must be "אין לנו כרגע X", not other things) ────────────────────────────
for q in ["חליפת חתן", "חליפת רכיבה", "אפודת הצלה", "מגפי גשם לילדים", "גלימה", "מגפי סקי", "נעלי טיפוס", "חליפת צלילה", "כפפות אגרוף", "נעלי בלט", "שמלת כלה", "כובע גרב",
          "מגני שוקיים", "קסדת אופניים", "מכנסי רכיבה", "נעלי גולף", "מגפי עבודה", "נעלי סקייט", "נעלי באולינג", "חולצת רכיבה על אופניים", "חליפת ספורט לתינוקות", "אוברול עבודה",
          "פיג'מת תינוק", "גרביונים", "מחוך", "כיפה", "טלית", "תחפושת", "ברכי כדורעף", "מגן שיניים"]:
    add(q, "unstocked", unstocked=True)

# ── 10. sport-specific ────────────────────────────────────────────────────────────────────────────────────────────
for q, t, kw in [("נעלי ריצה לשטח", "running_shoes", {}), ("נעלי ריצה לכביש", "running_shoes", {}), ("נעלי הליכה לנשים", "sneakers", {"gender": "women"}), ("נעלי כושר", "training_shoes", {}),
                 ("נעלי קטרגל", "football_shoes", {}), ("נעלי כדורגל נייקי", "football_shoes", {"brand": "nike"}), ("נעלי כדורגל אדידס", "football_shoes", {"brand": "adidas"}), ("נעלי כדורסל נייקי", "basketball_shoes", {"brand": "nike"}),
                 ("חולצת ריצה", "tshirt", {}), ("חולצת אימון", "tshirt", {}),   ("מכנסי אימון", "pants", {}), ("טייץ ריצה", "tights", {}),
                 ("גופיית ריצה", "top", {}), ("חזיית ספורט", "bra", {}), ("בגד ים לשחייה", "swimwear", {}), ("גרבי ריצה", "socks", {}), ("גרבי כדורגל", "socks", {}), 
                  ("נעלי טיול", "hiking_shoes", {}), ("נעלי הרים", "hiking_shoes", {}), ("מעיל גשם", "coat", {}), ("מעיל רוח", "jacket", {}), ("תיק אימונים", "bag", {}),
                 ("חולצת כדורגל", "tshirt", {}), ("גופיית כדורסל", "top", {}), ("נעלי יום יום", "sneakers", {}), ("נעלי עבודה", "shoes", {}),
                 ("נעלי ריצה עם ריפוד", "running_shoes", {}), ("נעלי ריצה רחבות", "running_shoes", {}), ("נעלי הוקה לריצה", "running_shoes", {"brand": "hoka"}), ("נעלי אסיקס לריצה", "running_shoes", {"brand": "asics"})]:
    add(q, "sport", types=[t], **kw)
for q, ts in [("כדורגל", ["ball", "football_shoes"]), ("כדורסל", ["ball", "basketball_shoes"])]:
    add(q, "sport", types=ts)
add("מכנסי כדורגל", "sport", types=["shorts", "pants"])
add("מכנסי ריצה", "sport", types=["shorts", "pants", "tights"])

# ── brand + type combinations (what people actually type most) ───────────────────────────────────────────────────────
for b_he, b, items in [("נייקי", "nike", [("נעלי ריצה", "running_shoes"), ("סניקרס", "sneakers"), ("חולצה", "shirt"), ("מכנסיים", "pants"), ("קפוצ'ון", "hoodie"), ("תיק גב", "backpack"), ("כפכפים", "flipflops")]),
                       ("אדידס", "adidas", [("נעלי ריצה", "running_shoes"), ("סניקרס", "sneakers"), ("חולצה", "shirt"), ("מכנסיים", "pants"), ("קפוצ'ון", "hoodie"), ("כפכפים", "flipflops"), ("תיק", "bag")]),
                       ("פומה", "puma", [("סניקרס", "sneakers"), ("חולצה", "shirt"), ("קפוצ'ון", "hoodie")]), ("קרוקס", "crocs", [("כפכפים", "flipflops"), ("סנדלים", "sandals"), ("נעלי בית", "slippers")]),
                       ("סקצרס", "skechers", [("נעלי הליכה", "sneakers"), ("סניקרס", "sneakers")]), ("אסיקס", "asics", [("נעלי ריצה", "running_shoes")]), ("ניו באלאנס", "new balance", [("סניקרס", "sneakers")])]:
    for t_he, t in items:
        add("%s %s" % (t_he, b_he), "brand_type", types=[t], brand=b)

def stock_counts(db: str) -> None:
    """Writes `stock` (in-stock products that satisfy every stated property, read by fashion_judge) into each record, and drops
    'unstocked' queries whose words all appear in one in-stock title (they are stocked after all)."""
    import re
    import sqlite3
    import sys
    sys.path.insert(0, os.path.dirname(HERE))
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    sys.path.insert(0, HERE)
    import fashion_bare_queries as R
    from catalog import apparel
    rows = []
    titles = []
    con = sqlite3.connect(db)
    for title, brand, cat, attrs, store, price in con.execute(
            "select title, brand, category, attrs, store_name, price from products where in_stock=1 and vertical in ('fashion','sports')"):
        try:
            f = apparel.describe(title, brand or "", cat or "", attrs or "")
            r = {"title": title, "category": cat, "store_name": store, "price": price, "brand_key": f.brand, "gender": sorted(f.genders or []),
                 "colours": sorted(f.colours or []), "size_status": "in_stock"}
        except Exception:
            r = {"title": title, "category": cat, "store_name": store, "price": price, "size_status": "in_stock"}
        rows.append(r)
        titles.append((title or "").lower())
    keep = []
    for q in Q:
        if q.get("unstocked"):
            words = [w.lstrip("הלבומש") if len(w) > 3 else w for w in q["q"].lower().replace("'", "").replace("׳", "").split()]
            if any(all(w in t.replace("'", "").replace("׳", "") for w in words) for t in titles):
                continue
            q["stock"] = 0
        else:
            q["stock"] = sum(1 for r in rows if R.judge_result(q, 0, r)["status"] in ("good", "unknown"))
        keep.append(q)
    Q[:] = keep


if __name__ == "__main__":
    import collections
    import sys
    if len(sys.argv) > 1:
        stock_counts(sys.argv[1])
    out = os.path.join(HERE, "fashion_bare_queries.json")
    json.dump({"note": "built by fashion_bare_queries_build.py; see fashion_bare_queries.py for the pass rule", "queries": Q}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(Q), collections.Counter(q["group"] for q in Q))
