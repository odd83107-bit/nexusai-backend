# Round 4 — two sets, server's file of 10 December 11:43, engine as on disk

| set | pass | rate |
|---|---|---|
| the tester's 200 (`fashion_tester_queries.py`) | 142 / 200 | 71.0 % (deployed: 53 % by the tester's eye, 59 % by this runner) |
| the 567 (`fashion_bare_queries.py`) | 529 / 567 | 93.3 % (was 93.8 %: three queries moved with this round's ranking) |

Tester set, causes of the 58 failures: not merged 41, nothing found 13, attribute ignored 2, wrong type 2.
`fashion_search.py` 148 / 153. `load_full` exit 0 (313.7 s, peak 447 MB). Electronics bare queries answered from fashion / sports:
the same five as before ("שעונים", "משקפת", "garmin", "גרמין", "אל גי").

---

# Fashion queries — third measurement (round 3: sport and the shopper tests)

Catalogue: the Tel Aviv server's file of 10 December 11:43 — 489,279 products loaded, 105,389 fashion and sports. Engine: index.py
as on disk (after 265ccc7). 567 queries; `stock` in the JSON was NOT recounted on this file (one "nobody stocks it" query,
"מגפי עבודה", is now stocked and fails for that reason only).

| run | pass | rate | sport |
|---|---|---|---|
| on arrival | 499 / 567 | 88.0 % | 18 / 34 (52.9 %) |
| new apparel.py, judge and expectations as they were | 500 / 567 | 88.2 % | 21 / 34 (61.8 %) |
| new apparel.py + judge corrections + one expectation ("מכנסי ריצה" may be shorts, tights or long) | 532 / 567 | **93.8 %** | 32 / 34 (**94.1 %**) |

Read the second row honestly: most of this round's rise comes from the judge, not from the search. The judge was failing right
answers: a bare model name ("Nike Tiempo Streetgato") in a football-shoe query, "גופיית ריצה" read as a T-shirt, trail-and-hiking
shoes not recognised as hiking shoes, "גרביים לאופניים וריצה" called a spare part. What apparel.py itself changed is listed in
FASHION_ENGINE_SPEC.md (round 3) and shows in the older suite: `fashion_search.py` 143 -> 149 of 153.

`load_full`: exit 0, 311.7 s, peak 446 MB. Electronics bare queries with no vertical (709): none changed vertical.

By group:

```
  unstocked        11 / 13    84.6%
  brand_model      59 / 67    88.1%
  gender_age       63 / 70    90.0%
  brand_type       22 / 24    91.7%
  brand            56 / 60    93.3%
  sport            32 / 34    94.1%
  bare_type        91 / 96    94.8%
  filler           30 / 31    96.8%
  typo             65 / 67    97.0%
  colour_size      76 / 78    97.4%
  price            27 / 27   100.0%
```

## all failures

- אדידס אלפאבונס (brand_model): אין התאמה מלאה, והראשונות שגויות: ילדים בשאילתה כללית — shoes
- אלסה (brand): אין תוצאות (במלאי: 2) — 
- אנדר ארמור צ'ארג'ד (brand_model): אין תוצאות (במלאי: 12) — 
- המשביר (brand): הראשונה: -! חנות — -!
- מגפי עבודה (unstocked): יש תוצאות לסוג שאין: נעלי עבודה סטיל בלו Steel blue PARKES ZI — 
- נעלי גולף (unstocked): יש תוצאות לסוג שאין: נעלי עור מחודדות עם עקב — 
- סקצרס די לייטס (brand_model): הראשונה: sneakers! דגם — sneakers! sneakers! sneakers! sneakers! sneakers!
- קרוקס ג'יביטס (brand_model): אין התאמה מלאה, והראשונות שגויות: אביזר — -* -* -* -* -* -*
- nike white 40 (colour_size): 2 פסולות מתוך 8: ילדים בשאילתה כללית — sneakers sneakers? shoes? sneakers sneakers running_shoes?
- נעלי כדורגל נייקי (sport): פסולה במקום 3: סוג running_shoes — football_shoes shoes~ running_shoes! shoes~ football_shoes football_shoes
- קרוקס סלייד (brand_model): פסולה במקום 2: דגם — flipflops flipflops! flipflops! flipflops flipflops flipflops
- נעלי ריצה לגברים (gender_age): הראשונה: shoes~  — shoes~ running_shoes running_shoes running_shoes sneakers~ shoes~
- גופיית כדורסל (sport): פסולה במקום 2: אביזר — top top*! top top top!
- בוקסר (bare_type): 5 פסולות מתוך 8: סוג swimwear — underwear underwear underwear swimwear! swimwear! swimwear!
- טימברלנד (brand): 5 פסולות מתוך 8: ילדים בשאילתה כללית — sneakers boots shoes sandals! sandals! sandals!
- תחתונים (bare_type): 5 פסולות מתוך 8: סוג swimwear — underwear underwear underwear swimwear! swimwear! swimwear!
- כפכפים נייקי (brand_type): הראשונה: slippers~  — slippers~ flipflops flipflops flipflops slippers~ flipflops
- אסיקס קיאנו (typo): הראשונה: jeans! דגם — jeans! running_shoes shoes shoes shoes shoes
- בירקנשטוק (brand): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! slippers flipflops flipflops shoes flipflops
- בירקנשטוק ארזונה (brand_model): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! slippers flipflops flipflops flipflops flipflops
- ג'קט לנשים (gender_age): פסולה במקום 2: סוג suit — jacket suit! jacket jacket jacket jacket
- חולצה לילדים (gender_age): פסולה במקום 3: לא לילדים — shirt shirt tshirt! shirt shirt shirt
- חפשו לי סנדלים לנשים (filler): פסולה במקום 3: מגדר kids — sandals sandals sandals! sandals sandals sandals
- כפכפים לילדים (gender_age): הראשונה: flipflops! לא לילדים — flipflops! flipflops flipflops flipflops flipflops flipflops
- מגפונים (bare_type): פסולה במקום 3: סוג football_shoes — boots boots football_shoes! boots boots boots
- מגפיים (bare_type): פסולה במקום 3: סוג football_shoes — boots boots football_shoes! boots boots boots
- מגפים (typo): פסולה במקום 3: סוג football_shoes — boots boots football_shoes! boots boots boots
- נעלי ריצה אדידס (brand_type): הראשונה: sneakers~  — sneakers~ running_shoes running_shoes running_shoes running_shoes running_shoes
- סנדלים לנשים (gender_age): פסולה במקום 3: מגדר kids — sandals sandals sandals! sandals sandals sandals
- פולו (bare_type): פסולה במקום 2: סוג hoodie — polo hoodie! polo polo polo polo
- תחתונים לנשים (gender_age): הראשונה: swimwear! סוג swimwear — swimwear! underwear underwear underwear underwear underwear
- תיק גב כחול (colour_size): הראשונה: bag~  — bag~ backpack backpack backpack backpack backpack
- אדידס ילדים (gender_age): 2 פסולות מתוך 8: לא לילדים — flipflops sneakers football_shoes flipflops flipflops socks!
- סאקוני ריד (brand_model): 2 פסולות מתוך 8: ילדים בשאילתה כללית — shoes shoes shoes shoes running_shoes running_shoes
- פומה פלרמו (brand_model): 2 פסולות מתוך 8: ילדים בשאילתה כללית — sneakers shoes sneakers sneakers sneakers tshirt


---

# Fashion queries — second measurement, 2026-12-10 evening (Tel Aviv server's catalogue)

Catalogue: `https://51-17-133-113.sslip.io/data/catalog/catalog.db.gz` — 390,420 products loaded, 104,593 of them fashion and
sports in 50 stores (the GitHub `catalogue-data` branch was still the file of 9 December). 567 queries (7 "nobody stocks it"
queries left the set: the new stores stock them). Engine: index.py as on disk, with `apparel.rank_key` already wired.

| run | pass | rate |
|---|---|---|
| on arrival (apparel.py of the morning) | 462 / 567 | 81.5 % |
| after this round's fixes in apparel.py and in the judge | 502 / 567 | **88.5 %** |

`load_full`: exit 0, 145.7 s, peak 349 MB. `fashion_search.py`: 143 / 153 (before this round 142). Electronics bare queries with
no vertical (709): none changed vertical with this round's apparel.py.

By group:

```
  sport            18 / 34    52.9%
  unstocked        11 / 13    84.6%
  filler           27 / 31    87.1%
  brand_model      59 / 67    88.1%
  typo             60 / 67    89.6%
  bare_type        86 / 96    89.6%
  gender_age       63 / 70    90.0%
  brand_type       22 / 24    91.7%
  colour_size      73 / 78    93.6%
  brand            57 / 60    95.0%
  price            26 / 27    96.3%
```

The 65 failures by cause:

| failures | cause | examples | whose |
|---|---|---|---|
| 39 | type: another or a neighbouring type leads | "נעלי ריצה לגברים" -> a running vest; "ג'קט" -> a suit with a jacket; "תחתונים" -> swim briefs; "נעלי כדורגל" -> bare model names | engine §1b, crawlers (bike / outdoor gear) |
| 11 | gender / age | "טימברלנד" -> children's sandals in the eight; "כפכפים לילדים"; at least 2 of the 11 are the judge reading "לבנים" (white) as "boys" | engine, judge |
| 7 | accessory leads | "חגורה" -> a bicycle strap (ALL BIKES); "גרבי ריצה" | crawlers, apparel |
| 4 | model word | "סקצרס די לייטס", "קרוקס סלייד", "אסיקס קיאנו" | engine §3 |
| 2 | nothing found though in stock | "אלסה", "אנדר ארמור צ'ארג'ד" | engine §3 |
| 2 | a type nobody stocks answered with something else | "נעלי גולף", "מגפי עבודה" | engine §4 |
| 0 | colour | — | |
| 0 | brand | — | |
| 0 | size (7 passing sized queries lead with a size that is only "not confirmed") | | crawlers: stock per size |
| — | grouping: 1,145 identities shared by 2+ stores (898 by style code, 107 by SKU, 140 by name), 73 in 3+ stores; 40 by eye: 34 by code right, 6 by name look right but rest on the base colour only | | |

## all failures

- אדידס אלפאבונס (brand_model): אין התאמה מלאה, והראשונות שגויות: ילדים בשאילתה כללית — shoes
- אלסה (brand): אין תוצאות (במלאי: 2) — 
- אנדר ארמור צ'ארג'ד (brand_model): אין תוצאות (במלאי: 12) — 
- מגפי עבודה (unstocked): יש תוצאות לסוג שאין: מגפון דמוי עור פרוותי בצבע חום — 
- נעלי גולף (unstocked): יש תוצאות לסוג שאין: נעלי עור מחודדות עם עקב — 
- סקצרס די לייטס (brand_model): הראשונה: sneakers! דגם — sneakers! sneakers! sneakers! sneakers! sneakers!
- קרוקס ג'יביטס (brand_model): אין התאמה מלאה, והראשונות שגויות: אביזר — -* -* -* -* -* -*
- גופיית ריצה (sport): הראשונה: tshirt~  — tshirt~ tshirt~ top tshirt~ top*! tshirt~
- כדורגל (sport): פסולה במקום 2: סוג shoes — ball shoes! pants! ball socks! socks!
- nike white 40 (colour_size): 2 פסולות מתוך 8: ילדים בשאילתה כללית — sneakers sneakers? shoes? sneakers sneakers running_shoes?
- נעלי הרים (sport): הראשונה: shoes~  — shoes~ hiking_shoes shoes~ shoes~ shoes~ shoes~
- נעלי טיול (sport): הראשונה: shoes~  — shoes~ hiking_shoes shoes~ shoes~ shoes~ shoes~
- נעלי טיולים (bare_type): הראשונה: shoes~  — shoes~ hiking_shoes shoes~ shoes~ shoes~ shoes~
- קרוקס סלייד (brand_model): פסולה במקום 2: דגם — flipflops flipflops! flipflops! flipflops flipflops flipflops!
- מכנסי ריצה (sport): הראשונה: pants! סוג pants — pants! pants! shorts shorts pants! pants!
- כדורסל (sport): הראשונה: tshirt! סוג tshirt — tshirt! basketball_shoes basketball_shoes shirt! shirt! pants!
- נעלי כדורגל נייקי (sport): פסולה במקום 2: סוג shoes — football_shoes shoes! running_shoes! shoes! football_shoes football_shoes
- גופיית כדורסל (sport): פסולה במקום 2: אביזר — top top*! top top top!
- נעלי ריצה לגברים (gender_age): הראשונה: vest! סוג vest — vest! running_shoes running_shoes shoes! running_shoes sneakers~
- בוקסר (bare_type): 5 פסולות מתוך 8: סוג swimwear — underwear underwear underwear swimwear! swimwear! swimwear!
- טימברלנד (brand): 5 פסולות מתוך 8: ילדים בשאילתה כללית — sneakers boots shoes sandals! sandals! sandals!
- תחתונים (bare_type): 5 פסולות מתוך 8: סוג swimwear — underwear underwear underwear swimwear! swimwear! swimwear!
- חגורא (typo): הראשונה: belt*! אביזר — belt*! belt belt bag! belt belt
- חגורה (bare_type): הראשונה: belt*! אביזר — belt*! belt belt bag! belt belt
- חגורות (bare_type): הראשונה: belt*! אביזר — belt*! belt belt bag! belt belt
- אדידס ספיישל (brand_model): פסולה במקום 2: דגם — tshirt sneakers! sneakers sneakers sneakers sneakers
- אסיקס קיאנו (typo): הראשונה: jeans! דגם — jeans! running_shoes shoes shoes shoes shoes
- בירקנשטוק (brand): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! slippers flipflops flipflops shoes flipflops
- בירקנשטוק ארזונה (brand_model): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! slippers flipflops flipflops flipflops flipflops
- ג'קט (bare_type): פסולה במקום 2: סוג suit — jacket suit! jacket jacket jacket jacket
- ג'קט לנשים (gender_age): פסולה במקום 2: סוג suit — jacket suit! jacket jacket jacket jacket
- גקט (typo): פסולה במקום 2: סוג suit — jacket suit! jacket jacket jacket jacket
- גרבי ריצה (sport): הראשונה: socks*! אביזר — socks*! socks socks socks socks socks
- ג׳קט (typo): פסולה במקום 2: סוג suit — jacket suit! jacket jacket jacket jacket
- חגורה שחורה (colour_size): הראשונה: bag! סוג bag — bag! belt belt belt belt belt
- חולצה ורודה (colour_size): פסולה במקום 3: אביזר — shirt tshirt shirt*! shirt shirt shirt
- חולצה לילדים (gender_age): פסולה במקום 3: לא לילדים — shirt shirt tshirt! shirt shirt shirt
- כפכפים לילדים (gender_age): הראשונה: flipflops! לא לילדים — flipflops! flipflops flipflops flipflops flipflops flipflops
- מישהו מכיר נעלי כדורגל (filler): פסולה במקום 2: סוג shoes — football_shoes shoes! football_shoes football_shoes football_shoes football_shoes
- מכנסיים אדידס (brand_type): פסולה במקום 2: סוג sweater — shorts sweater! pants pants pants pants
- נעלי הוקה לריצה (sport): הראשונה: vest! סוג vest — vest! running_shoes running_shoes running_shoes running_shoes running_shoes
- נעלי כדורגל (bare_type): פסולה במקום 2: סוג shoes — football_shoes shoes! football_shoes football_shoes football_shoes football_shoes
- נעלי כדורגל אדידס (sport): פסולה במקום 2: סוג shoes — football_shoes shoes! football_shoes football_shoes football_shoes football_shoes
- נעלי קטרגל (sport): פסולה במקום 2: סוג shoes — football_shoes shoes! football_shoes football_shoes football_shoes football_shoes
- נעלי ריצה אדידס (brand_type): הראשונה: sneakers~  — sneakers~ running_shoes running_shoes running_shoes running_shoes running_shoes
- נעלי ריצה כחולות (colour_size): הראשונה: vest! סוג vest — vest! running_shoes running_shoes running_shoes running_shoes running_shoes
- תחתונים לנשים (gender_age): הראשונה: swimwear! סוג swimwear — swimwear! underwear underwear underwear underwear underwear
- אדידס ילדים (gender_age): 3 פסולות מתוך 8: לא לילדים — flipflops sneakers shoes flipflops flipflops socks!
- looking for running shoes (filler): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- runing shoes (typo): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- running shoes (bare_type): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נייקי ילדים (gender_age): 2 פסולות מתוך 8: לא לילדים — running_shoes sneakers basketball_shoes slippers flipflops socks!
- נעלי בית ורודות (colour_size): 2 פסולות מתוך 8: ילדים בשאילתה כללית — slippers slippers slippers slippers slippers slippers
- נעלי טניס (bare_type): 2 פסולות מתוך 8: סוג shoes — tennis_shoes tennis_shoes tennis_shoes tennis_shoes tennis_shoes shoes!
- נעלי ריצא (typo): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה (bare_type): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה במבצע (price): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה טובות (filler): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה לכביש (sport): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה לשטח (sport): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה עם ריפוד (sport): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי ריצה רחבות (sport): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- נעלי רצה (typo): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes
- סאקוני ריד (brand_model): 2 פסולות מתוך 8: ילדים בשאילתה כללית — shoes shoes shoes shoes running_shoes running_shoes
- תביא לי בבקשה נעלי ריצה (filler): 2 פסולות מתוך 8: סוג shoes,סוג vest — running_shoes running_shoes running_shoes vest! shoes! running_shoes


---

# Fashion queries — numbers on the full published catalogue, 2026-12-10

574 queries (`fashion_bare_queries.json`), full file: 278,177 products, 37,020 of them fashion and sports.

| run | pass | rate |
|---|---|---|
| baseline: apparel.py as it was | 246 / 574 | 42.9 % |
| apparel.py improved (this session), engine untouched | 282 / 574 | 49.1 % |
| same + ranking of FASHION_ENGINE_SPEC rule 1, prototype (`--spec-ranking`) | 537 / 574 | 93.6 % |

Load test on the same file: `load_full` exit 0, 132.7 s, peak 267 MB; fashion searches 9-16 ms.
Electronics routing: 711 electronics bare queries with no vertical, before / after — none moved to fashion.
`fashion_search.py` (153 older cases): same failures before and after.

## After the apparel.py changes, by group

| group | pass | total | rate |
|---|---|---|---|
| price | 3 | 27 | 11.1% |
| brand_type | 4 | 24 | 16.7% |
| sport | 8 | 34 | 23.5% |
| bare_type | 37 | 96 | 38.5% |
| filler | 12 | 31 | 38.7% |
| typo | 29 | 67 | 43.3% |
| colour_size | 40 | 78 | 51.3% |
| brand_model | 42 | 67 | 62.7% |
| brand | 39 | 60 | 65.0% |
| unstocked | 14 | 20 | 70.0% |
| gender_age | 54 | 70 | 77.1% |


## With the ranking prototype, by group

| group | pass | total | rate |
|---|---|---|---|
| unstocked | 14 | 20 | 70.0% |
| sport | 25 | 34 | 73.5% |
| price | 23 | 27 | 85.2% |
| brand | 54 | 60 | 90.0% |
| brand_type | 22 | 24 | 91.7% |
| brand_model | 62 | 67 | 92.5% |
| colour_size | 74 | 78 | 94.9% |
| bare_type | 95 | 96 | 99.0% |
| gender_age | 70 | 70 | 100.0% |
| typo | 67 | 67 | 100.0% |
| filler | 31 | 31 | 100.0% |


---

Below: the baseline run in full (the 40 worst, then every failure).

# fashion bare queries — 246 of 574 pass (42.9%)

| group | pass | total | rate |
|---|---|---|---|
| price | 2 | 27 | 7.4% |
| brand_type | 5 | 24 | 20.8% |
| typo | 16 | 67 | 23.9% |
| filler | 9 | 31 | 29.0% |
| bare_type | 28 | 96 | 29.2% |
| sport | 10 | 34 | 29.4% |
| colour_size | 34 | 78 | 43.6% |
| brand_model | 36 | 67 | 53.7% |
| brand | 38 | 60 | 63.3% |
| gender_age | 52 | 70 | 74.3% |
| unstocked | 16 | 20 | 80.0% |

## worst 40

| query | group | why | first types (* accessory, ! wrong, ~ tolerated, ? unknown) | first titles |
|---|---|---|---|---|
| dres | typo | פסולה במקום 3: אביזר | -? -? -*! -? -? -? | מפצל רשת- מתג D-Link DES-1008C 8 Ports 1 ; מתג D-LINK 24 פורטים DES-3200-28P בצבע ש |
| sandles | typo | 0 מ-3 הראשונות מתאימות | -? -? -? -? -? -? | פד לעכבר SADES דגם Zap / משטח גיימינג אי ; מקלדת גיימיניג מכאנית Sades דגם Neo Whis |
| shoes size 42 | colour_size | הראשונה: running_shoes! ילדים בשאילתה כללית | running_shoes! running_shoes? running_shoes? running_shoes? running_shoes? running_shoes? | AIR ZOOM PEGASUS 42 נעלי ריצה ; NIKE AIR ZOOM PEGASUS 42 נעלי ריצה |
| sneakrs | typo | 0 מ-3 הראשונות מתאימות | -? -? -? -? -? -? | Speakers for Micro: bit ; Acer Aspire 5336 5736Z 552 5251 5252 525 |
| sneekers | typo | 0 מ-3 הראשונות מתאימות | -? -? -? -? -? -? | Speakers for Micro: bit ; Acer Aspire 5336 5736Z 552 5251 5252 525 |
| אדדס | typo | הראשונה: -! מותג - | -! -! -! -! -! | קוצץ מזון מהיר Morphy Richards מורפי ריצ ; טוסטר אובן טורבו 38 ליטר מורפי ריצ’ארדס  |
| אדידס טרקס | brand_model | אין תוצאות (במלאי: 10) |  |  |
| אוקלי | brand | אין התאמה מלאה, והראשונות שגויות: מותג - | - - - - - - | מאוורר Coolleo 120mm FDB 1600RPM ARGB בצ ; מיקרוגל בנוי Gorenje BM235CLI 23 ליטר מש |
| אימונית | bare_type | הראשונה: pants! ילדים בשאילתה כללית | pants! tracksuit! pants! pants! pants! pants! | מכנסי טרנינג לילדים / אוקיידי ; אימונית כדורגל ג'קט ריאל מדריד לבן-ירוק  |
| אנדרארמור | typo | אין תוצאות (במלאי: 80) |  |  |
| אסיקז | typo | הראשונה: -! מותג - | -! -! -! -! -! -! | מטען רכב Scosche 60W Dual USB-C PD – שני ; אוזניות הולכת עצם Shokz OpenRun USB-C שח |
| אסיקס ג'ל קאיאנו | brand_model | הראשונה: sneakers! דגם | sneakers! | נעלי סניקרס ג'ל קיאנו 20 |
| אפודת הצלה | unstocked | אין תוצאות, אבל המנוע לא יודע לומר מה חסר |  |  |
| בגד ים לשחייה | sport | הראשונה: pants! סוג pants,ילדים בשאילתה כללית | pants! | מכנסי שחייה Marvel Spider-Man לילדים / א |
| בירקנשטוק ארזונה | brand_model | אין תוצאות (במלאי: 13) |  |  |
| גאנט | brand | אין התאמה מלאה, והראשונות שגויות: מותג - | ball watch watch - - suit | Double Ball Joint HeAD ; שעון כושר Polar Ignite 3 חול-זהב |
| גופיית כדורסל | sport | הראשונה: top*! אביזר | top*! | גופיית משחק כדורסל בית מכבי תל אביב 26/2 |
| גלימה | unstocked | יש תוצאות לסוג שאין: מעמד גלריה ריצפתי LG FS21GB לטלוויזיות L |  |  |
| גרבי כדורגל | sport | אין תוצאות (במלאי: 682) |  |  |
| הוקא | typo | הראשונה: -! מותג - | -! -! -! -! -! -! | RG-RAP62-Wall הוא נקודת גישה אלחוטית לקי ; מדיח כלים רחב לבן כלים Bosch SMS2HVW67G  |
| ונס | brand | הראשונה: -! מותג - | -! underwear! -! -! -! -! | גגון Venus אפור שקוף 0.9X1.4 פלרם – Cano ; מקרר מקפיא תחתון LG GR730BINS 638 ליטר / |
| ונס אולד סקול | brand_model | אין תוצאות (במלאי: 6) |  |  |
| חולצה L | colour_size | 4 פסולות מתוך 8: ילדים בשאילתה כללית | shirt? tshirt? tshirt? shirt? shirt! tshirt! | חולצה ממותגת מפרץ ההרפתקאות ; חולצת טי-שירט קצרה - גברים |
| חולצה יפה לגברים | filler | אין תוצאות (במלאי: 4857) |  |  |
| חולצה מתחת ל-50 | price | אין תוצאות (במלאי: 361) |  |  |
| חולצות טי שרט | typo | אין תוצאות (במלאי: 6117) |  |  |
| טישירט S | colour_size | הראשונה: tshirt! ילדים בשאילתה כללית | tshirt! tshirt? tshirt? tshirt! tshirt! tshirt! | טישירט פסים ארוכה לתינוקות / אובייבי ; חולצת טי-שירט קצרה - גברים |
| טישירט עד 60 | price | אין תוצאות (במלאי: 522) |  |  |
| טלית | unstocked | יש תוצאות לסוג שאין: גופיה לנשים STM2227508 בתכלת |  |  |
| טרנינג | bare_type | הראשונה: pants! ילדים בשאילתה כללית | pants! tracksuit! pants! pants! pants! pants! | מכנסי טרנינג לילדים / אוקיידי ; אימונית כדורגל ג'קט ריאל מדריד לבן-ירוק  |
| כפכפם | typo | הראשונה: gloves! סוג gloves | gloves! gloves! gloves! gloves! gloves! gloves! | כפפות עבודה למוסך PU זוג 049015 מידה 10= ; כפפות טקטיות 2 אצבעות חתוכות סיגנט SIGNE |
| לקוסטה | typo | הראשונה: -! מותג - | -! -! -! -! -! -! | קפסולות קפה ג’ו קוסטה ריקה – מארז 10 יח’ ; ״קוסטה 35״ |
| מחפשת שמלה לחתונה | filler | אין תוצאות (במלאי: 940) |  |  |
| מכנסיים ג'נס | typo | אין תוצאות (במלאי: 1357) |  |  |
| מעיל חם לחורף | filler | אין תוצאות (במלאי: 1734) |  |  |
| נייקי אייר ג'ורדן 1 לואו | brand_model | אין תוצאות (במלאי: 417) |  |  |
| נייקי איר מקס | typo | אין תוצאות (במלאי: 1152) |  |  |
| נייקי ג'ורדן | brand_model | אין תוצאות (במלאי: 793) |  |  |
| נייקי פנדה דאנק | brand_model | אין תוצאות (במלאי: 67) |  |  |
| נייקיי | typo | הראשונה: -! מותג - | -! -! -! -! -! -! | טלוויזיה חכמה TCL 43P7L בגודל 43 אינץ' P ; רסיבר קולנוע ביתי 7.2 Onkyo TX-NR6100 |

## all failures

- dres (typo): פסולה במקום 3: אביזר — -? -? -*! -? -? -?
- sandles (typo): 0 מ-3 הראשונות מתאימות — -? -? -? -? -? -?
- shoes size 42 (colour_size): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes? running_shoes? running_shoes? running_shoes? running_shoes?
- sneakrs (typo): 0 מ-3 הראשונות מתאימות — -? -? -? -? -? -?
- sneekers (typo): 0 מ-3 הראשונות מתאימות — -? -? -? -? -? -?
- אדדס (typo): הראשונה: -! מותג - — -! -! -! -! -!
- אדידס טרקס (brand_model): אין תוצאות (במלאי: 10) — 
- אוקלי (brand): אין התאמה מלאה, והראשונות שגויות: מותג - — - - - - - -
- אימונית (bare_type): הראשונה: pants! ילדים בשאילתה כללית — pants! tracksuit! pants! pants! pants! pants!
- אנדרארמור (typo): אין תוצאות (במלאי: 80) — 
- אסיקז (typo): הראשונה: -! מותג - — -! -! -! -! -! -!
- אסיקס ג'ל קאיאנו (brand_model): הראשונה: sneakers! דגם — sneakers!
- אפודת הצלה (unstocked): אין תוצאות, אבל המנוע לא יודע לומר מה חסר — 
- בגד ים לשחייה (sport): הראשונה: pants! סוג pants,ילדים בשאילתה כללית — pants!
- בירקנשטוק ארזונה (brand_model): אין תוצאות (במלאי: 13) — 
- גאנט (brand): אין התאמה מלאה, והראשונות שגויות: מותג - — ball watch watch - - suit
- גופיית כדורסל (sport): הראשונה: top*! אביזר — top*!
- גלימה (unstocked): יש תוצאות לסוג שאין: מעמד גלריה ריצפתי LG FS21GB לטלוויזיות L — 
- גרבי כדורגל (sport): אין תוצאות (במלאי: 682) — 
- הוקא (typo): הראשונה: -! מותג - — -! -! -! -! -! -!
- ונס (brand): הראשונה: -! מותג - — -! underwear! -! -! -! -!
- ונס אולד סקול (brand_model): אין תוצאות (במלאי: 6) — 
- חולצה L (colour_size): 4 פסולות מתוך 8: ילדים בשאילתה כללית — shirt? tshirt? tshirt? shirt? shirt! tshirt!
- חולצה יפה לגברים (filler): אין תוצאות (במלאי: 4857) — 
- חולצה מתחת ל-50 (price): אין תוצאות (במלאי: 361) — 
- חולצות טי שרט (typo): אין תוצאות (במלאי: 6117) — 
- טישירט S (colour_size): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt? tshirt? tshirt! tshirt! tshirt!
- טישירט עד 60 (price): אין תוצאות (במלאי: 522) — 
- טלית (unstocked): יש תוצאות לסוג שאין: גופיה לנשים STM2227508 בתכלת — 
- טרנינג (bare_type): הראשונה: pants! ילדים בשאילתה כללית — pants! tracksuit! pants! pants! pants! pants!
- כפכפם (typo): הראשונה: gloves! סוג gloves — gloves! gloves! gloves! gloves! gloves! gloves!
- לקוסטה (typo): הראשונה: -! מותג - — -! -! -! -! -! -!
- מחפשת שמלה לחתונה (filler): אין תוצאות (במלאי: 940) — 
- מכנסיים ג'נס (typo): אין תוצאות (במלאי: 1357) — 
- מעיל חם לחורף (filler): אין תוצאות (במלאי: 1734) — 
- נייקי אייר ג'ורדן 1 לואו (brand_model): אין תוצאות (במלאי: 417) — 
- נייקי איר מקס (typo): אין תוצאות (במלאי: 1152) — 
- נייקי ג'ורדן (brand_model): אין תוצאות (במלאי: 793) — 
- נייקי פנדה דאנק (brand_model): אין תוצאות (במלאי: 67) — 
- נייקיי (typo): הראשונה: -! מותג - — -! -! -! -! -! -!
- נעלי בית עד 80 (price): אין תוצאות (במלאי: 142) — 
- נעלי יום יום (sport): אין תוצאות (במלאי: 13588) — 
- נעלי ספורט מתחת ל 300 (price): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers! running_shoes! sneakers! sneakers! sneakers!
- נעלי סקייט (unstocked): יש תוצאות לסוג שאין: סניקרס סקייט עור Glenburn — 
- נעלי ריצה לכביש (sport): אין תוצאות (במלאי: 2153) — 
- נעלי ריצה עם ריפוד (sport): אין תוצאות (במלאי: 2153) — 
- נעלי רצה (typo): אין תוצאות (במלאי: 2153) — 
- נעליי ספורט (typo): אין תוצאות (במלאי: 13588) — 
- נעליים מידה 43 (colour_size): אין תוצאות (במלאי: 14645) — 
- סאקוני ריד (brand_model): אין תוצאות (במלאי: 3) — 
- סנדלם (typo): הראשונה: jeans! סוג jeans — jeans! -? -*! jeans*! jeans! -?
- סקצרס גו ווק (brand_model): אין תוצאות (במלאי: 73) — 
- סקצרס די לייטס (brand_model): אין תוצאות (במלאי: 7) — 
- סקצרס נוחות להליכה (filler): אין תוצאות (במלאי: 418) — 
- פומא (typo): הראשונה: jeans! מותג - — jeans! -! -! -! -! -!
- פומה סודה (brand_model): אין תוצאות (במלאי: 43) — 
- פוקס (brand): הראשונה: -*! אביזר,חנות — -*!
- קונברס אול סטאר (brand_model): הראשונה: tshirt! דגם — tshirt! shoes! tshirt! backpack! tshirt! tshirt!
- קפוצ'ון L (colour_size): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie? hoodie! hoodie? hoodie? hoodie?
- קרוקס ג'יביטס (brand_model): אין התאמה מלאה, והראשונות שגויות: אביזר — -* -* -* -* -* -*
- קרוקס עד 150 (price): הראשונה: clog*! אביזר — clog*! clog! clog! clog*! clog*! clog*!
- רבוק (typo): הראשונה: watch! מותג - — watch! -! watch! watch! watch! -!
- ריבוק קלאב סי (brand_model): אין תוצאות (במלאי: 3) — 
- שמלאות (typo): 0 מ-3 הראשונות מתאימות — -? -? -? -? -? -*!
- שמלה עד 200 (price): הראשונה: dress! מחיר 224.9 — dress! dress! dress! dress! dress! dress!
- שמלת ערב (bare_type): אין תוצאות (במלאי: 940) — 
- תיק גאב (typo): אין תוצאות (במלאי: 677) — 
- גופיית ריצה (sport): הראשונה: tshirt~  — tshirt~ tshirt~ tshirt~ top tshirt~ tshirt~
- נעלי ריצה עד 300 (price): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes! running_shoes! running_shoes! running_shoes running_shoes!
- סנדלים עד 200 (price): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sandals! sandals! sandals! sandals! sandals!
- אדידס עד 250 (price): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers! running_shoes! shirt! - -
- ג'ינס כחול (colour_size): הראשונה: jacket! סוג jacket,ילדים בשאילתה כללית — jacket! jacket! tights! jeans jeans shorts!
- נעלי טיול (sport): הראשונה: sandals! סוג sandals — sandals! shoes! sandals! sandals! sandals! hiking_shoes
- פיג'מה (bare_type): הראשונה: pajamas! ילדים בשאילתה כללית — pajamas! -? pajamas! pajamas pajamas pajamas!
- backpack (bare_type): הראשונה: clog*! אביזר — clog*! backpack clog*! clog*! clog*! clog*!
- nike white 40 (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers? sneakers sneakers! sneakers! backpack!
- shoes (bare_type): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers! sneakers sandals! shoes! shoes!
- shorts (bare_type): הראשונה: shorts! ילדים בשאילתה כללית — shorts! shorts shorts! pants! shorts! shorts!
- בגד ים (bare_type): הראשונה: swimwear! ילדים בשאילתה כללית — swimwear! swimwear underwear! underwear! underwear! underwear!
- בגד ים לנשים (gender_age): הראשונה: underwear! סוג underwear — underwear! swimwear underwear! underwear! underwear! underwear!
- בגד ים מומלץ לנשים (filler): הראשונה: underwear! סוג underwear — underwear! swimwear underwear! underwear! underwear! underwear!
- בגד ים שחור (colour_size): הראשונה: underwear! סוג underwear — underwear! swimwear underwear! underwear! underwear! underwear!
- בגד-ים (typo): הראשונה: swimwear! ילדים בשאילתה כללית — swimwear! swimwear underwear! underwear! underwear! underwear!
- בגדי ים (bare_type): הראשונה: swimwear! ילדים בשאילתה כללית — swimwear! swimwear underwear! underwear! underwear! underwear!
- ביקיני (bare_type): הראשונה: swimwear! ילדים בשאילתה כללית — swimwear! swimwear underwear! underwear! underwear! underwear!
- ג'ורדן 1 (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers! sneakers! sneakers! sneakers!
- חולצה אדידס (brand_type): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! polo tshirt! shirt! shirt! tshirt!
- חולצת כדורגל (sport): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt! tshirt! tshirt! tshirt!
- כובע (bare_type): הראשונה: hat! ילדים בשאילתה כללית — hat! hat hat! hat! hat! hat!
- כובעים (bare_type): הראשונה: hat! ילדים בשאילתה כללית — hat! hat hat! hat! hat! hat!
- כפכפים קרוקס (brand_type): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! flipflops clog~ flipflops! clog~ sandals~
- מגפונים (bare_type): הראשונה: boots! ילדים בשאילתה כללית — boots! boots! boots boots! boots! boots!
- מגפיים (bare_type): הראשונה: boots! ילדים בשאילתה כללית — boots! boots! boots boots! boots! boots!
- מגפים (typo): הראשונה: boots! ילדים בשאילתה כללית — boots! boots! boots boots! boots! boots!
- מכנסיים אדידס (brand_type): הראשונה: pants! ילדים בשאילתה כללית — pants! pants shorts! shorts! shorts! shorts!
- מכנסיים קצרים (bare_type): הראשונה: shorts! ילדים בשאילתה כללית — shorts! shorts shorts! pants! shorts! shorts!
- נייקי לבן 43 (colour_size): פסולה במקום 2: ילדים בשאילתה כללית — sneakers backpack! -? -? slippers? slippers?
- נעלי בית ורודות (colour_size): פסולה במקום 3: ילדים בשאילתה כללית — slippers flipflops~ flipflops! flipflops! flipflops! flipflops~
- נעלי ריצה נייקי (brand_type): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! sneakers! running_shoes running_shoes! shoes! shoes!
- נעליים (bare_type): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers! sneakers sandals! shoes! shoes!
- נעליים זולות (price): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers! sneakers sandals! shoes! shoes!
- נעלים (typo): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers! sneakers sandals! shoes! shoes!
- פילה (brand): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! shoes football_shoes! football_shoes! football_shoes! football_shoes!
- קפוצ'ון נייקי (brand_type): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- שורט (bare_type): הראשונה: shorts! ילדים בשאילתה כללית — shorts! shorts shorts! pants! shorts! shorts!
- תרמיל (bare_type): הראשונה: clog*! אביזר — clog*! backpack clog*! clog*! clog*! clog*!
- מכנסיים עד 150 (price): הראשונה: pants! ילדים בשאילתה כללית — pants! pants! jeans! pants! pants pants
- nikee (typo): פסולה במקום 2: אביזר — watch -*! -*! -*! -*! -*!
- nikey (typo): פסולה במקום 2: אביזר — watch -*! -*! -*! -*! -*!
- אדידס אדילט (brand_model): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! flipflops flipflops! flipflops! flipflops! flipflops
- אדידס ספיישל (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers! sneakers tshirt sneakers! sneakers!
- בבקשה קפוצ'ון אפור (filler): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- ג'ינס שחור (colour_size): הראשונה: jeans! ילדים בשאילתה כללית — jeans! jeans jeans! jeans shorts! jacket!
- חולצה עד 100 (price): פסולה במקום 2: מחיר 119.9 — shirt tshirt! tshirt! shirt shirt! tshirt!
- כפכפים אדידס (brand_type): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! flipflops flipflops! flipflops! flipflops! tshirt!
- מגפיים שחורים (colour_size): הראשונה: boots! ילדים בשאילתה כללית — boots! boots boots! boots boots! boots!
- מחפש נעלי פומה (filler): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! shoes sneakers! sneakers! sneakers! sneakers!
- נעלי הליכה (bare_type): הראשונה: sandals! סוג sandals,ילדים בשאילתה כללית — sandals! sneakers sandals! sandals! sandals! sandals!
- נעלי הליכה סקצרס (brand_type): הראשונה: sandals! סוג sandals,ילדים בשאילתה כללית — sandals! sneakers sandals! sandals! sandals! sandals!
- נעלי כדורגל נייקי (sport): פסולה במקום 2: סוג tennis_shoes — football_shoes tennis_shoes! football_shoes! football_shoes! football_shoes football_shoes!
- קנברס (typo): הראשונה: jewelry! מותג - — jewelry! - jewelry! jewelry! jewelry! jewelry!
- קפוצ'ון אפור (colour_size): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- תביא לי בבקשה אדידס שחור (filler): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! sneakers! shoes shirt! tshirt! hat
- תיק (bare_type): הראשונה: clog*! אביזר — clog*! backpack clog*! clog*! clog*! clog*!
- תיקים (bare_type): הראשונה: clog*! אביזר — clog*! backpack clog*! clog*! clog*! clog*!
- קפוצ'ון עד 200 (price): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie! hoodie! hoodie hoodie hoodie
- black hoodie (colour_size): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- i want black hoodie (filler): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- leggings (bare_type): הראשונה: tights! ילדים בשאילתה כללית — tights! pants~ tights tights! tights tights
- אדידס סופרסטאר (brand_model): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers sandals! sandals! sneakers! sneakers!
- טייץ (bare_type): הראשונה: tights! ילדים בשאילתה כללית — tights! pants~ tights tights! tights tights
- טייצים (bare_type): הראשונה: tights! ילדים בשאילתה כללית — tights! pants~ tights tights! tights tights
- מכנסיים כחולים (colour_size): הראשונה: jeans! ילדים בשאילתה כללית — jeans! jeans shorts! jeans! jeans! pants!
- נעלי ספורט לבנות (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers! sneakers sneakers! sneakers!
- סניקרס עד 400 (price): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers! sneakers sneakers! sneakers!
- סניקרס פומה (brand_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! shoes sneakers! sneakers! sneakers! sneakers!
- קונברס צ'אק טיילור (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers! sneakers! sneakers! shoes
- קפוצ'ון שחור (colour_size): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie! hoodie! hoodie!
- נייקי מרקוריאל (brand_model): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes! football_shoes football_shoes football_shoes!
- חגורה שחורה (colour_size): הראשונה: underwear! סוג underwear — underwear! jacket! belt belt belt shorts!
- כפפות (bare_type): הראשונה: hat! סוג hat,ילדים בשאילתה כללית — hat! gloves hat! hat! hat! gloves
- מוקסינים (bare_type): הראשונה: shoes! סוג shoes — shoes! shoes! loafers loafers
- מכנסי כדורגל (sport): הראשונה: shorts! ילדים בשאילתה כללית — shorts! pants pants! pants! pants! pants
- נעלי הרים (sport): הראשונה: sandals! סוג sandals — sandals! hiking_shoes shoes! sandals! hiking_shoes hiking_shoes
- נעלי טיולים (bare_type): הראשונה: sandals! סוג sandals — sandals! hiking_shoes shoes! sandals! hiking_shoes hiking_shoes
- adidas samba (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! shoes!
- adidas sambba (typo): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! shoes!
- crocs (brand): הראשונה: clog*! אביזר — clog*! clog clog clog*! clog*! clog*!
- please show me white sneakers (filler): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! sneakers!
- white sneakers (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! sneakers!
- אדידס סמבא (typo): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! shoes!
- אדידס סמבה (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! shoes!
- אדידס פרדטור (brand_model): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes football_shoes football_shoes! football_shoes! football_shoes!
- אני צריך נעלי ספורט (filler): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers running_shoes sneakers! sneakers! sneakers!
- טייץ ריצה (sport): הראשונה: shorts! סוג shorts — shorts! tights tights pants~ sweater! shorts!
- מישהו מכיר נעלי כדורגל (filler): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes football_shoes football_shoes! football_shoes! football_shoes!
- מכנסיים נייקי (brand_type): הראשונה: shorts! ילדים בשאילתה כללית — shorts! pants pants pants! pants! pants!
- נייקי שחור 44 (colour_size): פסולה במקום 3: ילדים בשאילתה כללית — flipflops sneakers backpack! -? -? -?
- נעלי אדידס בבקשה (filler): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sneakers shoes sandals! sneakers! sneakers!
- נעלי כדורגל (bare_type): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes football_shoes football_shoes! football_shoes! football_shoes!
- נעלי ספורט (bare_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers running_shoes sneakers! sneakers! sneakers!
- נעלי קטרגל (sport): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes football_shoes football_shoes! football_shoes! football_shoes!
- נעלי ריצה אדידס (brand_type): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes sneakers! running_shoes! running_shoes!
- נעלי ריצה שחורות (colour_size): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes! running_shoes!
- סניקרס אדידס (brand_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! sneakers!
- סניקרס לבנים (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! sneakers!
- סניקרס נייקי (brand_type): פסולה במקום 3: ילדים בשאילתה כללית — sneakers sneakers sneakers! sneakers! sneakers! sneakers!
- סניקרס שחורים (colour_size): פסולה במקום 2: ילדים בשאילתה כללית — sneakers sneakers! sneakers sneakers! sneakers! sneakers!
- קרוקס (brand): הראשונה: clog*! אביזר — clog*! clog clog clog*! clog*! clog*!
- קרוקס קלאסיק (brand_model): הראשונה: clog*! אביזר — clog*! flipflops clog clog*! clog*! clog*!
- קרוקס קלוג (bare_type): הראשונה: clog! ילדים בשאילתה כללית — clog! clog clog clog! clog! ball!
- רוצה לקנות סניקרס לבנים (filler): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! sneakers!
- רוצה סניקרס של נייקי (filler): פסולה במקום 3: ילדים בשאילתה כללית — sneakers sneakers sneakers! sneakers! sneakers! sneakers!
- jacket (bare_type): הראשונה: jacket! ילדים בשאילתה כללית — jacket! jacket jacket! jacket! jacket jacket
- ג'ינס עד 200 (price): הראשונה: sneakers! סוג sneakers,ילדים בשאילתה כללית — sneakers! jeans! jeans shoes! jeans jeans
- ג'קט (bare_type): הראשונה: jacket! ילדים בשאילתה כללית — jacket! jacket jacket! jacket! jacket jacket
- גקט (typo): הראשונה: jacket! ילדים בשאילתה כללית — jacket! jacket jacket! jacket! jacket jacket
- ג׳קט (typo): הראשונה: jacket! ילדים בשאילתה כללית — jacket! jacket jacket! jacket! jacket jacket
- חולצה ורודה (colour_size): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! polo shirt! tshirt shirt! shirt
- חולצה לבנה (colour_size): הראשונה: shirt! ילדים בשאילתה כללית — shirt! tshirt shirt! shirt! tshirt shirt
- מכנסי ריצה (sport): הראשונה: pants! סוג pants — pants! shorts sweater! shorts! shorts shorts
- מכנסיים בז' (colour_size): הראשונה: pants! ילדים בשאילתה כללית — pants! pants pants! pants pants pants!
- מעיל לגברים (gender_age): הראשונה: flipflops! סוג flipflops — flipflops! coat flipflops! flipflops! coat coat
- מעיל שחור (colour_size): הראשונה: coat! ילדים בשאילתה כללית — coat! coat boots! flipflops! coat coat
- נייקי אייר מקס (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! shoes sneakers! sneakers! sneakers sneakers
- looking for running shoes (filler): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- runing shoes (typo): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- running shoes (bare_type): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- sandals (bare_type): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sandals sandals sandals! sandals! sandals!
- t shirt (bare_type): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt tshirt! tshirt! tshirt!
- אדידס קמפוס (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers shoes sneakers! backpack sneakers!
- חולצה כחולה (colour_size): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt shirt pajamas! tshirt! tshirt!
- חולצת טי (bare_type): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt tshirt! tshirt! tshirt!
- טי שירט (bare_type): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt tshirt! tshirt! tshirt!
- טישירט (bare_type): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt tshirt! tshirt! tshirt!
- כדורסל (sport): פסולה במקום 3: סוג pants,ילדים בשאילתה כללית — basketball_shoes basketball_shoes pants! shorts! ball shorts!
- נעלי בנים (gender_age): הראשונה: sandals~  — sandals~ sneakers sneakers sandals~ sandals~ sandals~
- נעלי ילדות (gender_age): הראשונה: sandals~  — sandals~ sneakers sneakers sandals~ sandals~ sandals~
- נעלי ילדים (gender_age): הראשונה: sandals~  — sandals~ sneakers sneakers sandals~ sandals~ sandals~
- נעלי ספורט שחורות (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers! shoes
- נעלי ריצא (typo): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- נעלי ריצה (bare_type): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- נעלי ריצה במבצע (price): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- נעלי ריצה טובות (filler): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- נעלי תינוקות (gender_age): הראשונה: sandals~  — sandals~ sneakers sneakers sandals~ sandals~ sandals~
- סנדאלים (typo): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sandals sandals sandals! sandals! sandals!
- סנדל (bare_type): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sandals sandals sandals! sandals! sandals!
- סנדלים (bare_type): הראשונה: sandals! ילדים בשאילתה כללית — sandals! sandals sandals sandals! sandals! sandals!
- תביא לי בבקשה נעלי ריצה (filler): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes running_shoes!
- asics gel 1130 (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers! shoes shoes shoes
- hoddie (typo): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- hoodie (bare_type): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- men shoes (gender_age): הראשונה: sneakers! מגדר kids — sneakers! shoes? sneakers sneakers boots boots
- חולצה לנשים (gender_age): הראשונה: pajamas! סוג pajamas — pajamas! shirt pajamas! shirt shirt shirt
- כפכפים עד 100 (price): פסולה במקום 2: מחיר 199.9 — flipflops clog! clog! flipflops flipflops flipflops
- מכנסיים ארוכים (bare_type): הראשונה: pants! ילדים בשאילתה כללית — pants! pants pants! pants pants pants
- נייקי דאנק (brand_model): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! shoes sneakers! sneakers sneakers sneakers
- נייקי עד 300 (price): פסולה במקום 2: ילדים בשאילתה כללית,מחיר 429.9 — swimwear sneakers! running_shoes! swimwear tshirt tshirt
- נעלי הוקה לריצה (sport): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes! running_shoes running_shoes running_shoes
- סווטשירט (bare_type): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- סווטשרט (typo): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- סוטשירט (typo): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- קפוצ'ון (bare_type): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- קפוצ'ון בזול (price): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- קפוצון (typo): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- קפוצ׳ון (typo): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie! hoodie hoodie hoodie
- adidas (brand): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers running_shoes shirt! - -
- adidass (typo): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers running_shoes shirt! - -
- adiddas (typo): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers running_shoes shirt! - -
- jordan (brand): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! sneakers sneakers shorts! socks socks!
- sneakers (bare_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- אדידאס (typo): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers running_shoes shirt! - -
- אדידס (brand): הראשונה: shirt! ילדים בשאילתה כללית — shirt! sneakers running_shoes shirt! - -
- ג'ורדן (brand): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! sneakers sneakers shorts! socks socks!
- הכי טוב סניקרס (filler): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- המשביר (brand): הראשונה: dress! ילדים בשאילתה כללית — dress! shoes socks shorts! tshirt! shorts!
- חולצת פולו (bare_type): הראשונה: polo! ילדים בשאילתה כללית — polo! polo polo polo! polo! polo
- נעלי כדורסל (bare_type): פסולה במקום 3: ילדים בשאילתה כללית — basketball_shoes basketball_shoes basketball_shoes! basketball_shoes! basketball_shoes! basketball_shoes!
- נעלי סניקרס (bare_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- נעלי ספורט לגברים (gender_age): 3 פסולות מתוך 8: מגדר kids — shoes sneakers? sneakers shoes sneakers! sneakers!
- נעלי ריצה כחולות (colour_size): הראשונה: running_shoes! ילדים בשאילתה כללית — running_shoes! running_shoes running_shoes running_shoes! running_shoes! running_shoes
- סניקרז (typo): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- סניקרס (bare_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- סניקרס זול (price): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- סניקרס סקצרס (brand_type): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers! sneakers sneakers
- סנקרס (typo): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! sneakers sneakers sneakers sneakers! sneakers!
- פולו (bare_type): הראשונה: polo! ילדים בשאילתה כללית — polo! polo polo tshirt! polo! polo!
- תיק גב נייקי (brand_type): פסולה במקום 3: ילדים בשאילתה כללית — backpack backpack backpack! backpack! backpack! backpack
- בלרינות (bare_type): הראשונה: sneakers! סוג sneakers — sneakers! flats flats flats shoes!
- ג'ינס לגברים (gender_age): הראשונה: shorts! סוג shorts — shorts! jeans jeans pants~ jeans jeans
- מחפש מכנסי ג'ינס לגברים (filler): הראשונה: shorts! סוג shorts — shorts! jeans jeans pants~ jeans jeans
- מכנסי אימון (sport): פסולה במקום 2: ילדים בשאילתה כללית — shorts pants! shorts pants pants! pants!
- מכנסיים לילדים (gender_age): הראשונה: swimwear! סוג swimwear — swimwear! pants pants pants shorts jumpsuit!
- מכנסיים שחורים (colour_size): הראשונה: pajamas! סוג pajamas — pajamas! pants pants pants! shorts pants
- נעלי אימון (bare_type): הראשונה: shoes~  — shoes~ training_shoes training_shoes training_shoes training_shoes shoes~
- נעלי כדורגל אדידס (sport): הראשונה: football_shoes! ילדים בשאילתה כללית — football_shoes! football_shoes football_shoes football_shoes! football_shoes! football_shoes
- נעלי כושר (sport): הראשונה: shoes~  — shoes~ training_shoes training_shoes training_shoes training_shoes shoes~
- סנדלים קרוקס (brand_type): הראשונה: sandals*! אביזר — sandals*! sandals sandals sandals*! sandals*! sandals
- תיק אדידס (brand_type): 2 פסולות מתוך 8: ילדים בשאילתה כללית — backpack suitcase~ bag backpack! bag! backpack
- תיק שחור (colour_size): פסולה במקום 3: ילדים בשאילתה כללית — bag bag backpack! backpack! backpack! bag
- קולומביה (brand): פסולה במקום 3: ילדים בשאילתה כללית — tshirt tshirt kit!
- טישירט לבנה (colour_size): 5 פסולות מתוך 8: ילדים בשאילתה כללית — tshirt tshirt tshirt tshirt! tshirt! tshirt!
- נעלי בית קרוקס (brand_type): 2 פסולות מתוך 8: ילדים בשאילתה כללית,סוג shoes — slippers slippers slippers clog~ clog! shoes!
- jeans (bare_type): הראשונה: sneakers! סוג sneakers,ילדים בשאילתה כללית — sneakers! jeans jeans shoes! jeans jeans
- אני מחפש חולצה שחורה (filler): הראשונה: shirt! ילדים בשאילתה כללית — shirt! tshirt shirt tshirt polo! shirt
- ג'ינס (bare_type): הראשונה: sneakers! סוג sneakers,ילדים בשאילתה כללית — sneakers! jeans jeans shoes! jeans jeans
- חגורא (typo): פסולה במקום 3: סוג dress — belt belt dress! underwear! belt belt
- חגורה (bare_type): פסולה במקום 3: סוג dress — belt belt dress! underwear! belt belt
- חגורות (bare_type): פסולה במקום 3: סוג dress — belt belt dress! underwear! belt belt
- חולצה שחורה (colour_size): הראשונה: shirt! ילדים בשאילתה כללית — shirt! tshirt shirt tshirt polo! shirt
- חולצת אימון (sport): הראשונה: tshirt! ילדים בשאילתה כללית — tshirt! tshirt tshirt shirt tshirt! tshirt
- טייץ שחור (colour_size): הראשונה: tights! ילדים בשאילתה כללית — tights! tights tights tights! tights tights
- כפכפים שחורים (colour_size): פסולה במקום 2: ילדים בשאילתה כללית — flipflops clog! flipflops flipflops flipflops flipflops
- מכנס (bare_type): הראשונה: pants! ילדים בשאילתה כללית — pants! pants jeans pants! pants pants
- מכנסי ג'ינס (bare_type): הראשונה: sneakers! סוג sneakers,ילדים בשאילתה כללית — sneakers! jeans jeans shoes! jeans jeans
- מכנסיים (bare_type): הראשונה: pants! ילדים בשאילתה כללית — pants! pants jeans pants! pants pants
- מכנסיים במבצע (price): הראשונה: pants! ילדים בשאילתה כללית — pants! pants jeans pants! pants pants
- מכנסים (typo): הראשונה: pants! ילדים בשאילתה כללית — pants! pants jeans pants! pants pants
- סוודר אפור (colour_size): פסולה במקום 3: סוג pants — sweater sweater pants! sweater shirt! sweater
- סקצרס שחור 38 (colour_size): הראשונה: sneakers! ילדים בשאילתה כללית — sneakers! running_shoes running_shoes running_shoes running_shoes running_shoes
- חולצא (typo): 4 פסולות מתוך 8: ילדים בשאילתה כללית — shirt tshirt tshirt shirt shirt! tshirt!
- חולצה (bare_type): 4 פסולות מתוך 8: ילדים בשאילתה כללית — shirt tshirt tshirt shirt shirt! tshirt!
- חולצה זולה (price): 4 פסולות מתוך 8: ילדים בשאילתה כללית — shirt tshirt tshirt shirt shirt! tshirt!
- חולצות (bare_type): 4 פסולות מתוך 8: ילדים בשאילתה כללית — shirt tshirt tshirt shirt shirt! tshirt!
- nike (brand): פסולה במקום 2: ילדים בשאילתה כללית — swimwear sneakers! running_shoes swimwear tshirt tshirt
- nike pegasus 41 (brand_model): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! running_shoes shoes shoes shoes
- skechers (brand): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- under armour (brand): פסולה במקום 2: ילדים בשאילתה כללית — socks tracksuit! socks socks socks socks
- אימונית לגברים (gender_age): הראשונה: shorts~  — shorts~ tracksuit pants pants pants pants
- אנדר ארמור (brand): פסולה במקום 2: ילדים בשאילתה כללית — socks tracksuit! socks socks socks socks
- אני רוצה נעלי נייקי (filler): פסולה במקום 2: ילדים בשאילתה כללית — slippers sneakers! shoes slippers slippers slippers
- ג'קט לנשים (gender_age): פסולה במקום 3: סוג shirt — jacket jacket shirt! jacket jacket jacket
- ג'קט שחור (colour_size): הראשונה: jacket! ילדים בשאילתה כללית — jacket! jacket jacket jacket jacket jacket
- וסט (bare_type): פסולה במקום 2: סוג backpack — vest backpack! vest vest vest vest
- חולצה לילדים (gender_age): פסולה במקום 2: לא לילדים — tshirt tshirt! shirt tshirt tshirt tshirt
- כדורגל (sport): פסולה במקום 3: סוג tshirt — ball football_shoes tshirt! ball ball ball
- מכנסיים 30 (colour_size): הראשונה: sneakers! סוג sneakers,ילדים בשאילתה כללית — sneakers! jeans jeans shorts pants pants
- מעיל עד 500 (price): פסולה במקום 2: מחיר 1199.9 — coat coat! coat coat coat coat
- נייק (brand): פסולה במקום 2: ילדים בשאילתה כללית — swimwear sneakers! running_shoes swimwear tshirt tshirt
- נייקי (brand): פסולה במקום 2: ילדים בשאילתה כללית — swimwear sneakers! running_shoes swimwear tshirt tshirt
- נייקי וומרו (brand_model): פסולה במקום 2: ילדים בשאילתה כללית — shoes running_shoes! running_shoes shoes shoes shoes
- נייקי פגאסוס (typo): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! running_shoes shoes shoes shoes
- נייקי פגסוס (brand_model): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! running_shoes shoes shoes shoes
- נעלי אסיקס לריצה (sport): הראשונה: shoes! סוג shoes — shoes! running_shoes running_shoes running_shoes running_shoes running_shoes
- נעלי אצבע (bare_type): הראשונה: flipflops! ילדים בשאילתה כללית — flipflops! flipflops flipflops flipflops flipflops flipflops
- נעלי טניס (bare_type): הראשונה: tennis_shoes! ילדים בשאילתה כללית — tennis_shoes! tennis_shoes tennis_shoes tennis_shoes tennis_shoes tennis_shoes
- נעלי ריצה אסיקס (brand_type): הראשונה: shoes! סוג shoes — shoes! running_shoes running_shoes running_shoes running_shoes running_shoes
- נעלי ריצה לגברים (gender_age): הראשונה: vest! סוג vest — vest! running_shoes running_shoes running_shoes running_shoes running_shoes
- סניקרס לגברים (gender_age): הראשונה: sneakers! מגדר kids — sneakers! sneakers sneakers sneakers sneakers sneakers
- סקאצרס (typo): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- סקטשרס (typo): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- סקצ'רס (brand): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- סקצרס (brand): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- סקצ׳רס (typo): פסולה במקום 2: ילדים בשאילתה כללית — shoes sneakers! sneakers ball ball ball
- פומה עד 200 (price): פסולה במקום 2: מחיר 435.0 — pants shoes! pants shorts tshirt tshirt
- קפוצ'ון אדידס (brand_type): הראשונה: hoodie! ילדים בשאילתה כללית — hoodie! hoodie hoodie hoodie hoodie hoodie
- תיק גב עד 250 (price): פסולה במקום 2: מחיר 329.0 — backpack backpack! backpack backpack backpack backpack
- מכנסיים XL (colour_size): 3 פסולות מתוך 8: סוג pajamas — pants pants pants pants pants pajamas!
- מכנסיים אפורים (colour_size): 3 פסולות מתוך 8: ילדים בשאילתה כללית — pants pants pants pants pants! pants!
- תיק גב כחול (colour_size): 3 פסולות מתוך 8: ילדים בשאילתה כללית — backpack backpack backpack backpack! backpack backpack!
- ארנק (bare_type): 2 פסולות מתוך 8: סוג belt — wallet wallet wallet wallet wallet wallet
- בגד ים לילדים (gender_age): 2 פסולות מתוך 8: סוג underwear — swimwear swimwear swimwear swimwear underwear! underwear!
- נעלי הליכה לנשים (sport): 2 פסולות מתוך 8: סוג sandals — shoes sneakers sneakers sneakers sneakers sneakers
- סוודר (bare_type): 2 פסולות מתוך 8: ילדים בשאילתה כללית,סוג shirt — sweater sweater sweater sweater sweater sweater!
- קנת קול (brand): 2 פסולות מתוך 8: ילדים בשאילתה כללית — - jeans socks hat hat hat
- קרדיגן (bare_type): 2 פסולות מתוך 8: ילדים בשאילתה כללית,סוג shirt — sweater sweater sweater sweater sweater sweater!
- שמלה לבנה (colour_size): 2 פסולות מתוך 8: סוג shirt,סוג sneakers — dress dress dress dress dress dress
- תחתונים לנשים (gender_age): 2 פסולות מתוך 8: סוג socks — underwear underwear underwear underwear underwear socks!
