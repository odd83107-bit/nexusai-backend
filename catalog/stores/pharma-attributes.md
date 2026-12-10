# Pharma vertical — what shoppers search by, what "the same item" is, and the pitfalls (2026-12-10)

**For the search-engine session: section 5 (round 2) holds the measured same-item rules, fifty verified pairs and twenty near-misses. Sections 1-4 were written before the owner included supplements, medicines and medical devices.**

Written from the titles and specs of 2,325 products read on 2026-12-10: 1,513 Super-Pharm care products (the two-minute
test run of `superpharm_care.py`, hair department), 400 products from ten WooCommerce stores (40 each: Kolbo Yehuda,
Perelado, La Essence, BeautyShop Motagim, La Chantal, Joy365, Pro Hair, Beauty Store, Little Penguin, Good Pharm) and
about 250 products returned by the UCP search of 22 Shopify stores. Shares below are over that sample; it leans to hair
care and perfume, so make-up and baby care shares are lower bounds.

## 1. What shoppers search by

| Attribute | Where it is found | How often | Examples |
|---|---|---|---|
| Brand | Super-Pharm `data-brand` (100%); Woo `brands` / attribute `מותג` / `Manufacturer`; otherwise first or last words of the title | Super-Pharm 100%, perfume shops in the title ("– פאקו רבן", "– Paco Rabanne") | `LANCOME`, `הד&שולדרס`, `MOROCCANOIL`, `מון פלטין` |
| Product line / series | Title only | most branded care | `Anthelios`, `Gloss Absolu`, `הילורן פרימיום`, `BOND REPAIR`, `C-CARE` |
| Product type | Title + store category path | always | שמפו, מרכך, מסכה לשיער, סרום, קרם יום, דאודורנט רול און, אדפ |
| Size / volume | Title (ml 29%, grams 3%, units 1%); **Super-Pharm prints it under the name, not in the title** (78% of its titles have no size) — the crawler keeps it as `size:` in `specs` | must be read from two places | `500 מ"ל`, `100ML`, `100 מל`, `12 גרם`, `24 יח'`, `1 ליטר`, `3.38oz/95g` |
| Perfume concentration | Title; Woo attribute `ריכוז` | 4% of all, ~80% of perfumes | `אדפ` / `EDP` / `א.ד.פ` / `או דה פרפיום`, `אדט` / `EDT`, `פרפיום` / `Parfum`, `Extrait`, `או דה קולון`, `אליקסיר` |
| Gender / audience | Title; category | 6% (perfume ~90%) | `לאישה`, `לגבר`, `יוניסקס`, `לילדים`, `לתינוק`, `For Men` |
| Hair / skin type | Title | 24% | `לשיער צבוע`, `לשיער מתולתל`, `לשיער יבש ופגום`, `לעור שמן ובעייתי`, `לעור רגיש`, `כל סוגי השיער` |
| Shade / colour number | Title; Woo attributes `צבע`, `בחירת צבע` | 5.5% (hair colour, nail gel, make-up) | `גוון 9/1 VERY LIGHT BLONDE ASH`, `לק ג'ל KOYO גוון 025`, `Lip Tattoo 014 Rich Girl` |
| Scent | Title; Woo attribute `קבוצת ריח` | body care, soaps, deodorants | `לבנדר וניל`, `מוסק לבן`, `COOL WAVE`, `ללא בישום` |
| SPF | Title | sun care | `SPF50+`, `SPF 15` |
| Free-from / claims | Title | hair care often | `ללא מלחים`, `ללא אמוניה`, `ללא אלכוהול`, `היפואלרגני`, `טבעוני` |
| Age group (baby) | Title; size line | diapers, baby wash | `0-3 חודשים`, `מידה 4`, `שלב 1` (formula — a regulated class, left out) |
| Pack count | Title; size line | diapers, wipes, pads, razors | `24 יח'`, `מארז חיסכון`, `10 רולים` |

Language. The same product is written in Hebrew transliteration in one store and in Latin letters in another
("אינוויקטוס ויקטורי אליקסיר" / "Invictus Victory Elixir"); perfume shops usually write both, separated by `–`.
Brand names need a two-way alias table (פאקו רבן = Paco Rabanne, לה רוש פוזה = La Roche-Posay, קרסטס = Kérastase).
Size spellings to normalise: `מ"ל`, `מ״ל`, `מ''ל`, `מל`, `ML`, `ml`; `גרם`, `גר'`, `g`, `gr`; `יח'`, `יחידות`; `ליטר`, `L`; and `oz`.

## 2. What "the same item" is across stores

1. **Barcode (EAN / UPC) — the strongest key, and it is available.**
   - Super-Pharm: the favourites id and the image file name are the barcode; `superpharm_care.py` writes `ean:<digits>`
     into `specs` (1,496 of 1,513 products; 716 are Israeli `729…` codes).
   - WooCommerce: several stores use the barcode as `sku` in the Store API — Perelado 40/40, Good Pharm 40/40, Kolbo
     Yehuda 38/40, La Essence 29/40 in the sample. Others use internal codes (`CNG-TALL-BUNNIES`, `454-1-3-1`, `WG`, empty).
   - Hazi Hinam (not connected) carries the barcode in the product address: `/catalog/products/<id>/<barcode>/<name>`.
   - Rule: a `sku` of 12–14 digits (8 for small packs) that passes the EAN check digit is a barcode. A barcode names
     one size and one shade, so no further attribute check is needed when both sides have it.
   - Caution: marketplace sellers at Super-Pharm (`mp-…`, `seller:external`) sometimes invent codes (`1672772716398`
     style running numbers); trust a barcode only when it appears in two unrelated stores or starts with a real
     country prefix and passes the check digit.
2. **Brand + line + product type + size (+ concentration for perfume, + shade for colour products).** Used when one
   side has no barcode. All four (or five) must agree; a missing size on one side means "not the same" rather than a guess.
   - perfume: brand + fragrance name + concentration + ml + gender (EDP 100 ml and EDT 100 ml are different products;
     50 ml and 100 ml are different products).
   - hair colour / nail gel / lipstick: brand + line + shade number; the shade number is the identity ("9/1", "025").
   - shampoo and similar: brand + line + hair type + ml.
3. **Manufacturer article numbers** appear only in professional hair shops (Woo attribute `code`); they are store codes
   in practice and are not a cross-store key.

## 3. Pitfalls

| Pitfall | How it shows | Share in sample | What to do |
|---|---|---|---|
| Multipacks and bundles | `מארז`, `זוג`, `שלישיית`, `x3`, `1+1`, `מארז חיסכון 24 יח'`, "שמפו + מרכך" | 3% (hair), far higher in vitamins ("שלישיית …") and diapers | never group with the single unit; read the count; unit price = price / count only as a note |
| Gift sets | `סט`, `ערכת`, `מארז שי`, `Gift Set`, perfume + body lotion + mini | 1% (perfume shops more) | a set is its own product; do not match to the perfume alone |
| Testers | `טסטר` at the start of the title, or a "טסטרים" category (640 at Lola Ray, 99 at La Essence) | whole categories in perfume shops | same juice, plain box, lower price: show as a separate condition, never as the cheapest "same item" |
| Travel and mini sizes | `מיני`, `TO GO`, `טרוול`, `מארז נסיעות`, 5 / 10 / 15 / 30 / 40 ml | 1.6% | size is part of the identity, so they separate by themselves once the size is read; watch titles without size |
| Refills | `אריזת מילוי`, `Refill` | under 1% | separate product (no pump / jar). Note "מילוי" also means hair-filling fibres (Toppik) — do not use the bare word |
| Size not in the title | Super-Pharm: 78% of titles | — | read `size:` from `specs`; without a size or barcode do not group |
| Sale end dates | Super-Pharm "המחיר בתוקף עד 15.12.2026" on 41% of the hair products | — | the sale price is what any shopper pays today; re-crawl often, the price reverts on the date |
| Club prices | Super-Pharm `data-lifeStylePrice` (9 of 1,513 in the sample), Shilav and L'Occitane mention member benefits | — | never the price; Super-Pharm's is kept as `club:` in `specs` |
| Prices not in the API | La Essence: Store API 299, page shows 263.12 (automatic 12% discount) | one store | read the page price or hold the store |
| Marketplace offers | Super-Pharm `mp-…`: the tile shows the lowest of several sellers (70) while the page's schema.org offer may name another seller's price (74) | 1 of 5 checked | the tile price is the page's main price; shipping of external sellers can differ |
| Shade families under one page | Woo variable products (one page, many shades, one price) vs Super-Pharm (one product per shade) | hair colour, make-up | compare at the shade level only when both sides name the shade |
| Regulated items inside care categories | supplements ("ביוטין כמוסות"), medicated shampoos ("לטיפול בפטרת"), needles ("דרמה רולר") | few % | `pharma_rules.classify` leaves them out by title and category |
| Professional sizes and salon products | 1000 ml / 5 litre, oxidants (`חמצן 6%`), "ללא נטרול" | hair shops | legal to list; mark as professional, do not match to retail sizes |
| Non-pharma goods in pharma stores | toys, clothing, strollers (baby stores); kitchen goods (Start Home); courses | whole categories | filter by category; baby gear belongs to another vertical |

## 4. Suggested search seeds for UCP stores (vertical "pharma")
`ucp.py` collects a Shopify catalogue through search terms; it has no pharma list yet (the file belongs to another session).
Suggested: שמפו, מרכך, מסכה לשיער, סרום, קרם פנים, קרם גוף, קרם ידיים, קרם הגנה, ניקוי פנים, מסיר איפור, מסקרה, שפתון,
מייקאפ, סומק, אייליינר, לק, בושם, בושם לאישה, בושם לגבר, דאודורנט, סבון, ג'ל רחצה, פילינג, משחת שיניים, מברשת שיניים,
גילוח, זקן, צבע לשיער, חיתולים, מגבונים, תינוק, מארז, סט.

## 5. Same-item matching — measured on real data (round 2, 2026-12-10)

### 5.1 Where the barcode is, store by store

| Source | Where the barcode (GTIN) is | Measured |
|---|---|---|
| Super-Pharm (`superpharm_care.py`) | tile attribute `data-favorite-id`; the same digits are the image file name `<barcode>.jpg`. Written to `attrs.barcode` after the check-digit test of `extras.gtin` | 36,301 products read; 35,070 carry the number, 32,957 (91%) are valid GTINs. Of Super-Pharm's own products nearly all are valid; 1,993 of the invalid ones are marketplace sellers' invented codes (`mp-…`) |
| Shufersal (`shufersal_pharm.py`) | `data-product-code="P_<barcode>"`; leading zeros are dropped, so 11-digit codes are padded before the check | 2,636 of the first 3,000 products |
| WooCommerce Store API | `sku` — the only identifier the Store API gives (no `global_unique_id` field in the public Store API answers that were read) | share of products whose `sku` looks like a barcode: Perelado 100%, Lola Ray 100%, YBrands 100%, Good Pharm 98%, Vitamins4All 94%, Kolbo Yehuda 91%, Cosmetic Club 91%, Vitaminless4u 81%, La Essence 76%, Beauty Point 42%, La Chantal 21%, BeautyShop Motagim 21%, Beauty Store 8%, Joy365 3%, Pro Hair 0%, Vitamins Ninja 0%, Xmed 0% |
| Shopify through UCP | variant `sku` (UCP returns no separate `barcode` field). Stores that keep the barcode there: Deal Cosmetics 50/50, Vitamin Zol 50/50, MIST 50/50, Korean Beauty 34/34, Loven Mour 48/50, Teva HaGalil 12/20, Mustela 18/26. Internal codes instead: Laline, NARS, Dermalogica, Seacret, Premier, Lavido, Kamedis, Mashbir (`60047691-תמרוקים 1`), The Beauty / Deal Hair / Ama Lurra (empty). **`ucp.py` keeps variant SKUs only for fashion; for pharma it must pass `sku` into `attrs` so `extras.py` can validate it** | 25 stores, 2 searches each |
| Konimbo | the catalogue number on the product page ("מק\"ט מוצר") / `data-item-code` on the listing tile; at Your Pharm it is the barcode (3614272313552). Not measured across shops | 1 page |
| Hazi Hinam (not connected) | in the product address: `/catalog/products/<id>/<barcode>/<name>` | sitemap |

Validate every code with the GTIN check digit (`extras.gtin`). 8-digit internal codes (AHAVA `84615090`) and running numbers pass a naive "all digits" test but mostly fail the check digit; where one passes by chance, a barcode seen in only one store proves nothing, so the risk is a false join only when two stores share an invented code.

### 5.2 The measurement

300 Super-Pharm products were drawn at random from its own (non-marketplace) products that carry a barcode (15,582 of them, all departments including health) and looked up in three other stores, twice: by barcode, and by a name matcher (same brand token, at least 60% of the informative words shared, sizes equal when both sides state one, same pack / set / tester / refill words). The barcode is the truth against which the name matcher is judged.

| | Vitamins4All (WooCommerce) | Kolbo Yehuda (WooCommerce) | Shufersal pharm (3,000 of its products) |
|---|---|---|---|
| Found by barcode | 31 | 33 | 18 |
|   of these: the name matcher picks the same product, sizes agree | 11 | 12 | 10 |
|   of these: name agrees but one side has no size in its text | 5 | 3 | 2 |
|   of these: the name matcher picks a DIFFERENT product | 9 | 8 | 3 |
|   of these: the name matcher finds nothing (transliteration, other wording) | 6 | 10 | 3 |
| Not found by barcode, name + size says "same" but the candidate has another barcode (false match) | 2 | 8 | 20 |
| Not found by barcode, name + size match and the store has no barcode (cannot be verified) | 0 | 2 | 0 |
| Look-alike correctly rejected by size / pack words | 6 | 15 | 13 |
| Not in the store | 261 | 242 | 249 |

- 77 of the 300 products were found by barcode in at least one of the three stores. Over the whole catalogue the barcode overlap with Super-Pharm's own products is 1,715 (Vitamins4All), 1,698 (Kolbo Yehuda), 1,123 (the first 3,000 Shufersal products); counting marketplace items too: Cosmetic Club 2,198, Perelado 2,131, Lola Ray 1,402.
- **Name matching alone is not good enough for this vertical.** Of the 82 true pairs (by barcode), the name matcher lands on the right product in 43 (52%), on a different product in 20 (24%) and finds nothing in 19 (23%). And where the product is NOT in the store, it still declares 30 "same item" matches that the barcodes contradict — flankers of one perfume line, EDT against EDP, another variant of a toothpaste.
- Conclusion for the engine: **join on the validated barcode first; use brand + line + size + form only where one side has no barcode, and then demand every attribute to agree and show the result as "similar", not "same", for medicines and supplements.**

### 5.3 Matching rules

1. Equal valid GTIN on both sides -> same item. No further test, except: a different title language or wording is expected; a price ratio above 3 is a warning that one side is a set or a multipack keyed with the single unit's code.
2. Leading zeros: compare as 13 digits (UPC-A 12 digits = EAN-13 with a leading zero). Shufersal and some shops drop leading zeros.
3. One side has no barcode -> candidate only when ALL agree: normalised brand (alias table Hebrew / Latin), product line, product form (שמפו / מרכך / מסכה; טבליות / כמוסות / סירופ / טיפות / נרות), size or count, strength (mg, IU, %, SPF), concentration (EDP / EDT / Parfum / Cologne), gender, shade, pack words (מארז / זוג / סט / x3 / טסטר / מילוי / מיני / דוגמית).
4. A missing attribute on either side is "unknown", never "equal": no size on one side -> no match.
5. Words that create a different product inside one line and must be compared literally: Extreme, Intense, Elixir, Le Parfum, Absolu, Sport, Night, Kids / Junior / לילדים, Forte / פורטה, Plus, Sensitive, Gold, שלב 1 / 2 / 3 (formula), numbers of any kind.
6. Medicines and supplements: strength and count are identity (אקמול 500 מ"ג 21 קפליות ≠ 50 קפליות ≠ אקמול פורטה). Match these on barcode only; show name-only candidates as "similar products".
7. The same product can carry two barcodes (new packaging, parallel import, another market). So unequal barcodes do not prove "different" when everything in rule 3 agrees — keep those as a reviewed alias list, do not auto-join.
8. A barcode typed wrongly by a store exists (7900118815426 for 7290118815426): the check digit catches most.
9. Decants and samples (Perfume Bar: 2-10 ml of a 100 ml perfume) and testers are different offers of the same juice: never the cheapest "same item".

### 5.4 Fifty verified pairs (the same valid GTIN in both stores; every pair was read and no title contradicts the other)

| # | Barcode | Super-Pharm (title + size line) | ₪ | Other store | Its title | ₪ | Name matcher |
|---|---|---|---|---|---|---|---|
| 1 | 7290113560406 | צנטרום סילבר- מולטי-ויטמין בתוספת מינרלים לגברים בני 50 ומעלה לשימוש יום-יומי 60 טבלי | 171.9 | vitamins4all | צנטרום סילבר לגברים לגיל 50+ / 60 טבליות | 106 | WRONG product |
| 2 | 20714598907 | CLINIQUE DRAMATICALLY DIFFERENT MOISTURIZING קרם לחות לעור יבש במיוחד 125 מ"ל | 175 | kolboyehuda | קליניק תחליב פנים לעור יבש עד יבש מאוד125 מל – Dramatically Different Moisturizing+ C | 132 | same |
| 3 | 3614273853866 | YVES SAINT LAURENT LIBRE קרם גוף בניחוח הבושם 200 מ"ל | 282 | shufersal | LIBRE BODY BALM קרם גוף / YSL | 272 | finds nothing |
| 4 | 7290017218540 | אלטמן יומי ויטמין C+D בטעם תפוז 60 סוכריות ג'לי | 44.3 | vitamins4all | יומי ויטמין C+D / אלטמן / 60 יחידות בטעם תפוז | 39 | same, size missing on one side |
| 5 | 3616303461881 | MARC JACOBS PERFECT א.ד.ט לאשה 100 מ"ל | 388.8 | kolboyehuda | מארק ג'ייקובס פרפקט בושם לאישה 100מ"ל אדט – MARC JACOBS PERFECT FOR WOMEN 100ML EDT | 349 | WRONG product |
| 6 | 3614274793369 | PRADA PARADOXE סט א.ד.פ + א.ד.פ לאשה 90 מ"ל + 10 מ"ל | 639 | kolboyehuda | פראדה פרדוקס סט לאישה 90 מל + 10 מל אינטנס – Prada Paradoxe Intense Gift Set for Wome | 639 | finds nothing |
| 7 | 3605972698742 | Ralph lauren CLUB פרפיום לגבר 100 מ"ל | 378.4 | shufersal | RALPH'S CLUB א.ד.פ לגבר / RALPH LAUREN | 480 | same |
| 8 | 7290015318235 | TINC גסטולקס 60 כמוסות | 53.2 | vitamins4all | גסטולקס / TINC | 49.9 | same, size missing on one side |
| 9 | 887167539563 | ESTEE LAUDER REVITALIZING SUPREME + קרם לחות אנטי אייג'ינג נטול שומן למיצוק הרמה לחות | 354 | shufersal | +REVITALIZING SUPREME קרם לחות / ESTEE LAUDER | 354 | same |
| 10 | 887167485471 | ESTEE LAUDER ADVANCED NIGHT REPAIR סרום מתקדם 30 מ"ל | 405 | shufersal | ADVANCED NIGHT REPAIR סרום מתקדם / ESTEE LAUDER | 324 | same |
| 11 | 7290115660678 | סבוקלם דרמו קר שפתון חמאת שיאה אבטיח 8 מ''ל | 23.2 | vitamins4all | שפתון חמאת שיאה אבטיח Dermo Care / סבוקלם / 8 גרם | 22.5 | same, size missing on one side |
| 12 | 305210287303 | וזלין ייבוא מקביל יבוא מקביל*- שמן גוף קקאו 200 מ"ל | 39.9 | vitamins4all | שמן גוף אינטנסיב קר מחייה עם חמאת קקאו / 200 מ"ל / Vaseline | 29.9 | finds nothing |
| 13 | 85715002327 | GUESS AMORE PORTOFINO א.ד.ט יוניסקס 100 מ"ל | 159.2 | kolboyehuda | גאס אמורה פורטפינו אדט 100 מל – Guess Amore Portofino Unisex 100ml EDT | 119 | same |
| 14 | 7290013464651 | סופהרב ויטמין C לא חומצי 1000 מ"ג 90 טבליות | 65.3 | vitamins4all | ויטמין C לא חומצי 1000 מ"ג / סופהרב / 90 טבליות | 52 | same |
| 15 | 7290016299076 | ארגניה שמפו טיפולי חומצה היאלורונית וקרטין 450 מ"ל | 35.9 | kolboyehuda | ארגניה שמפו טיפולי חומצה היאלרונית וקרטין לשיער פגום מאוד ללא מלחים 450 מ"ל – ARGANIA | 34.9 | same |
| 16 | 3264680042201 | NUXE HUILE PRODIGIEUSE שמן הפלא - שמן רב תכליתי גליטר ברול און 60 מ"ל | 200 | kolboyehuda | נוקס פריז שמן עם שימר רב שימושי ברול און לעור פנים גוף ושיער 60 מ"ל – Nuxe Huile Prod | 160 | same |
| 17 | 3614273774413 | LANCOME GENIFIQUE REPAIR קרם לילה אקטיבי 50 מ"ל | 420 | shufersal | GENIFIQUE קרם לילה / LANCOME | 315 | same |
| 18 | 309970175085 | REVLON COLORSTAY MATTE LITE CRAYON שפתון 002  | 57 | kolboyehuda | רבלון שפתון מאט לייט קראיון קליר גוון 002 – REVLON COLORSTAY MATTE LITE CRAYON LIPSTI | 48 | same, size missing on one side |
| 19 | 33984041394 | סולגאר תמצית שורש רודיולה 60 כמוסות צמחיות | 128.7 | vitamins4all | שורש רודיולה 60 כמוסות סולגאר | 102 | same |
| 20 | 3147758155112 | LANCOME POEME א.ד.פ בושם ספריי לאשה 100 מ"ל | 362.4 | shufersal | Poeme א.ד.פ ספריי לאשה / LANCOME | 320 | same |
| 21 | 7290020031099 | CATEGORY 5 קטגורי 5 ליפוזמין Calcium -סידן קרבונט ליפוזומלי 60 כמוסות | 169.9 | vitamins4all | ליפוזמין סידן קרבונט ליפוזומלי / קטגורי 5 / 60 כמוסות | 149.9 | finds nothing |
| 22 | 85715944429 | DONNA KARAN NEW YORK CASHMERE VANILLA א.ד.פ לאשה 100 מ"ל | 570 | kolboyehuda | דונה קארן קשמיר אנד ונילה אסנס לאישה 100 מל אדפ – Donna Karan Cashmere & Vanilla Esse | 499 | WRONG product |
| 23 | 7290017031477 | סנסודיין Rapid relief whitning - משחת שיניים לשיניים רגישות 75 מ"ל | 29.9 | vitamins4all | משחת שיניים להקלה מיידית מלבינה / 75 מ"ל / SENSODYNE | 19.9 | finds nothing |
| 24 | 9317129043155 | פלקסיטול שמפו וקונדישנר מרגיע לקרקפת 210 מ"ל | 48.9 | vitamins4all | פלקסיטול שמפו וקונדישנר 210 מ"ל Flexitol | 45 | same |
| 25 | 3614273673402 | mugler ALIEN GODDESS INTENSE א.ד.פ לאשה 90 מ"ל | 508 | kolboyehuda | מוגלר אליאן גודס אדפ אינטנס 90מ"ל – Mugler Alien Goddess edp Intense 90ml | 499 | same |
| 26 | 7290015848947 | אולטרסול תחליב הגנה +SPF50 250 מ"ל | 65.9 | vitamins4all | אולטרסול תחליב הגנה +SPF50 / ד"ר פישר / 250 מ"ל | 57.8 | same |
| 27 | 3274872511910 | Kenzo AMBREE א.ד.פ לאשה 100 מ"ל | 279 | kolboyehuda | קנזו לו אמברה יוניסקס 100 מל אדפ – Kenzo Leau Ambree Unisex 100 ml EDP | 469 | WRONG product |
| 28 | 7290008017718 | מורז כינקייר שמפו טבעי לטיפול בכינים 500 מ''ל | 60.9 | vitamins4all | שמפו לטיפול בכינים כינקייר / מורז / 500 מ"ל | 39.9 | same |
| 29 | 3337875944960 | לה רוש-פוזה אנתליוס ספריי שקוף מרענן להגנה מהשמש +SPF50 200 מ"ל | 139.9 | vitamins4all | UVSPORT ספריי שקוף מרענן להגנה מהשמש +SPF50, 200 מ"ל / לה רוש פוזה | 107.9 | same |
| 30 | 3614274150926 | GIORGIO ARMANI SI PASSIONE INTENSE א.ד.פ לאשה 100 מ"ל | 504 | kolboyehuda | גורגיו ארמני סי פסיונה אריזה חדשה לאישה 100 מל אדפ אינטנס – Armani Si Passione Intens | 499 | finds nothing |
| 31 | 3600523959877 | L'OREAL PARIS PERFECT SLIM אייליינר שחור  | 58 | kolboyehuda | לוריאל איילנר פרפקט סלים שחור – LOREAL Perfect Slim Superliner BLACK | 45 | finds nothing |
| 32 | 85715169624 | Abercrombie & Fitch AUTHENTIC MOMENT א.ד.פ לאשה 100 מ"ל | 271.2 | kolboyehuda | אברקומבי אוטנטיק מומנט לאישה 100 מל אדפ – Abercrombie & Fitch Authentic Moment for Wo | 149 | WRONG product |
| 33 | 79625017861 | REAL TECHNIQUES סט מברשות לשימוש יומיומי 1786  | 96 | shufersal | מארז מברשות / REAL TECHNIQUES | 101.9 | same, size missing on one side |
| 34 | 737052802800 | HUGO BOSS MA VIE א.ד.פ לאשה 75 מ"ל | 240.8 | kolboyehuda | הוגו בוס מה וייה 75 מ"ל – Hugo Boss Ma Vie for Women 75ml EDP | 249 | same |
| 35 | 719346094665 | BRITNEY SPEARS MIDNIGTH fantasy א.ד.פ לאשה 100 מ"ל | 204 | shufersal | MIDNIGHT FANTASY א.ד.פ / BRITNEY SPEARS | 79 | same |
| 36 | 8809576261172 | SKIN1004 MADAGASCAR CENTELLA אמפולת הבהרה לעור הפנים 100 מ"ל | 89.9 | shufersal | אמפולות הבהרה לעור הפנים / SKIN 1004 | 89.9 | finds nothing |
| 37 | 8054320904991 | XERJOFF TORINO 25 א.ד.פ יוניסקס 50 מ"ל | 850 | kolboyehuda | קסרגוף טורינו 25 יוניסקס 50 מל אדפ – Xerjoff Torino 25 Unisex 50ml EDP | 699 | same |
| 38 | 7290017917535 | EYE-CARE מגבונים עדינים במיוחד לילדים לניקוי יסודי של אזור העיניים העפעפיים והריסים 4 | 51.7 | vitamins4all | EYE-CARE sensitive KIDS מגבונים לניקוי איזור העיניים / ד"ר פישר | 46 | WRONG product |
| 39 | 8718951634077 | קולגייט משחת שיניים הקלה לשיניים רגישות + הסרת כתמים יעילה להשבת הלובן הטבעי של השן 7 | 18.9 | vitamins4all | משחת שיניים לשיניים רגישות לשיקום והלבנה / קולגייט / 75 מ"ל | 22.8 | WRONG product |
| 40 | 7290017242286 | סופהרב ברזל 30 מ"ג טבליות בציפוי גומי לעיסה Tab In Gum 30 יחידות | 65.7 | vitamins4all | ברזל בתוספת ויטמין C / סופהרב / 30 יחידות גומי לעיסה / Tab in Gum | 45 | same |
| 41 | 7290013464415 | סופהרב קומפלקס B בתוספת מגנזיום ציטראט 60 טבליות | 60.1 | vitamins4all | B50 קומפלקס בתוספת מגנזיום / סופהרב / 60 טבליות | 44 | same |
| 42 | 3605972698742 | Ralph lauren CLUB פרפיום לגבר 100 מ"ל | 378.4 | kolboyehuda | ראלף לורן ראלפס קלאב לגבר 100 מל פרפיום – RALPH LAUREN RALPHS CLUB PARFUM 100ML | 389 | same |
| 43 | 4005808668847 | NIVEA קרם ניקוי עשיר ועדין עם שמן שקדים טבעי 150 מ"ל | 41 | shufersal | קרם ניקוי פנים לעור רגיש / טיפוח NIVEA | 40.9 | finds nothing |
| 44 | 3386460078306 | COACH א.ד.פ לאשה 90 מ"ל | 255.2 | kolboyehuda | קואץ לאישה 90 מל אדפ – COACH For Her 90ml edp | 219 | WRONG product |
| 45 | 887167626126 | ESTEE LAUDER RE-NUTRIV ULTIMATE DIAMOND קרם יוקרתי לעור זוהר 50 מ"ל | 1575 | shufersal | קרם יוקרתי לעור זוהר / Re-Nutriv | 1575 | WRONG product |
| 46 | 27131020424 | ESTEE LAUDER White Linen א.ד.פ לאשה 60 מ"ל | 228 | shufersal | WHITE LINEN א.ד.פ לאשה / ESTEE LAUDER | 126 | same |
| 47 | 3574661533568 | NEUTROGENA HYDRO BOOST קרם עשיר ומשקם 50 מ"ל | 39.9 | shufersal | HYDRO BOOST קרם באלם / NEUTROGENA טיפוח פנים | 67.12 | WRONG product |
| 48 | 7290106294509 | GA-DE PURIFYING TONING מי פנים לניקוי וטיהור העור 200 מ"ל | 59 | shufersal | PURIFYING TONING מי פנים / GA-DE | 41.3 | same |
| 49 | 3614274150926 | GIORGIO ARMANI SI PASSIONE INTENSE א.ד.פ לאשה 100 מ"ל | 504 | shufersal | SI PASSIONE א.ד.פ לאשה / ARMANI | 388 | WRONG product |
| 50 | 887167485488 | ESTEE LAUDER ADVANCED NIGHT REPAIR סרום מתקדם 50 מ"ל | 585 | shufersal | ADVANCED NIGHT REPAIR סרום מתקדם / ESTEE LAUDER | 468 | same |

Notes on the list: Shufersal's titles are short and keep size and brand in separate fields (shown here as `title / brand`); Super-Pharm's size comes from the size line. Wording differs freely between stores ("לאשה" at one store, "יוניסקס" at another for Kenzo L'Eau Ambrée; "8 מ"ל" against "8 גרם" for a lip balm; "ברזל 30 מ"ג" against "ברזל בתוספת ויטמין C") — which is exactly why the name matcher fails on a quarter of them.

### 5.5 Twenty near-misses (must NOT match; found by the name matcher, refuted by the barcodes)

| # | Super-Pharm | Look-alike in the other store | Why it is a different item |
|---|---|---|---|
| 1 | Narciso Rodriguez BLEU NOIR א.ד.ט לגבר 100 מ"ל (3423478806054) | Shufersal: BLEU NOIR EXTREME א.ד.ט לגבר (3423478999251) | flanker word "Extreme" |
| 2 | YSL BLACK OPIUM א.ד.פ לאשה 90 מ"ל (3365440787971) | Kolbo Yehuda: בלאק אופיום אקסטרים 90 מל אדפ (3614273258180) | flanker "Extreme", same size and concentration |
| 3 | CAROLINA HERRERA BAD BOY LE PARFUM א.ד.פ לגבר 100 מ"ל (8411061991886) | Kolbo Yehuda: באד בוי לגבר 100 מל אדט (8411061099728) | Le Parfum / EDP against EDT |
| 4 | GIORGIO ARMANI PRIVE CUIR ZERZURA 100 מ"ל (3614272905139) | Kolbo Yehuda: קוויר זרזורה 50 מל אדפ (3614272905146) | size 100 ml against 50 ml (consecutive barcodes) |
| 5 | Abercrombie & Fitch AUTHENTIC MOMENT א.ד.פ לאשה 100 מ"ל (85715169624) | Kolbo Yehuda: אוטנטיק מומנט לגבר 100 מ"ל א.ד.ט (85715169525) | for women / for men, EDP / EDT |
| 6 | Abercrombie & Fitch FIERCE CONFIDENCE קולון 100 מ"ל (85715170422) | Kolbo Yehuda: פירס רזרב לגבר 100 מל קולון (85715170088) | another fragrance of the line (Confidence / Reserve) |
| 7 | BRITNEY SPEARS MIDNIGHT fantasy א.ד.פ 100 מ"ל (719346094665) | Kolbo Yehuda: סירקוס פנטזי 100 מ"ל אדפ (719346567442) | Midnight Fantasy / Circus Fantasy |
| 8 | COACH א.ד.פ לאשה 90 מ"ל (3386460078306) | Kolbo Yehuda: קואץ ווילד רוז לאישה אדפ 90 מ"ל (3386460126571) | flanker "Wild Rose" |
| 9 | JIVAGO GOLDEN ROYAL א.ד.פ לגבר 100 מ"ל (714324901782) | Shufersal: Golden Sunset א.ד.פ לגבר JIVAGO (714324901447) | shared word "Golden", other fragrance |
| 10 | TOM FORD NOIR EXTREME סט 100 מ"ל + 10 מ"ל (888066150668) | Shufersal: NOIR EXTREME PARFUM לגבר (888066136921) | gift set against the single bottle, EDP against Parfum |
| 11 | PRADA PARADOXE סט 90 מ"ל + 10 מ"ל (3614274793369) | Shufersal: Paradoxe Virtual Flower א.ד.פ (3614274000597) | set against single bottle, and a flanker |
| 12 | THE WOODS COLLECTION DUSK א.ד.פ 30 מ"ל (3760415040240) | Kolbo Yehuda: דאסק יוניסקס 100 מל אדפ (3760294350669) | 30 ml against 100 ml |
| 13 | NEUTROGENA HYDRO BOOST קרם עשיר ומשקם 50 מ"ל (3574661533568) | Shufersal: HYDRO BOOST קרם לחות (3574661351711) | rich balm against gel cream — same line, same size |
| 14 | קולגייט אופטיק ווייט ספרקלינג 75 מ"ל (7891024124826) | Vitamins4All: אופטיק ווייט סגול להלבנה 75 מ"ל (8718951675681) | variant inside the line |
| 15 | קולגייט לשיניים רגישות + הסרת כתמים (8718951634077) | Vitamins4All: להקלה מיידית לשיניים רגישות 75 מ"ל (8718951635012) | variant inside the line |
| 16 | צנטרום סילבר לגברים 50+ (7290113560406) | Vitamins4All: צנטרום סילבר 60 טבליות (7290113560420) | men's formula against the general one |
| 17 | הדס די-טאב'ס 400 UI 90 טבליות (7290003491919) | Vitamins4All: די טאב'ס 25 מק"ג 90 טבליות (7290010035991) | strength: 400 IU against 25 µg (1,000 IU), same count |
| 18 | אמורפיקיור Density 250 מ"ג 60 קפליות (7290015429177) | Vitamins4All: דנסיטי 250 מ"ג 90 קפליות (7290015429290) | count 60 against 90 |
| 19 | סופהרב ויטמין B12 1000 מק"ג Tab In Gum 30 יחידות (7290017242293) | Vitamins4All: ויטמין D1000 30 יחידות Tab in Gum (7290017242262) | B12 against D: one letter, same brand, form and count |
| 20 | אורל בי ראשי מילוי לילדים פרוזן רביעייה (4210201385233) | Kolbo Yehuda: אורל בי זוג (4902430390095) | pack of four against a pair |

Unresolved, kept apart on purpose: HUGO BOSS MA VIE EDP 75 ml carries 737052802800 at Super-Pharm and at Kolbo Yehuda but 3616306690271 at Shufersal; Weleda perineum massage oil 50 ml carries 4001638095105 at Super-Pharm and 3596204519983 at Vitamins4All. They read as the same product with two barcodes (rule 7): a human-reviewed alias, not an automatic join.

### 5.6 Images as a fallback

Looked at, not measured: 12 barcode-confirmed pairs were downloaded and none is the same file (different sizes, crops and formats), so comparing file hashes or addresses finds nothing. Four pairs were viewed: two show the manufacturer's packshot at both stores (Solgar wild oregano oil — the same photo cropped differently; Supherb B Complex — the same photo, one with a "new pack" badge), two do not (Hugo Boss Ma Vie: bottle without cap against the full bottle; SKIN1004 ampoule: the bottle against the box). So a perceptual comparison could support a name match for supplements and mass-market care, where manufacturers hand out one packshot, and is weak for perfume. It cannot tell sizes or strengths apart (the 60- and 90-tablet packs share a photo), so it can never be the deciding key. Super-Pharm and Shufersal name the image file by the barcode, which is one more place to read the barcode from, not an image match.

### 5.7 What was not done
- No barcode was looked up in an outside registry (GS1); "valid" means the check digit is right.
- The name matcher is a simple one written for this measurement (no brand alias table, no transliteration); a better one will find more true pairs, but the false matches above come from real catalogue structure (flankers, strengths, counts), not from the matcher's weakness.
- Shufersal: only the first 3,000 products of the run were available when the measurement was made (perfume, make-up, face care).
- Konimbo and UCP stores were not part of the three-store lookup.

