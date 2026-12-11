# Fashion search — what `catalog/index.py` must do beyond today

For the search-engine session. Written by the fashion-search session, 2026-12-10. Nothing here was changed in `index.py`.
Everything below is measured by `python catalog/tests/fashion_bare_queries.py <full catalogue>` (574 queries, rules in the
file's header). Numbers on the full published catalogue: see `catalog/tests/fashion_bare_queries_baseline.md`.

What already changed, in `catalog/apparel.py` only (no engine change needed, already measured):
query cleaning (`FILLER_WORDS`, `SOFT_WORDS`, `QUERY_FIXES`), "מידה 43" read as a size, "נייקי ג'ורדן", new types
(heels, flats, loafers, clog, backpack, jumpsuit, bodysuit, vest spelling), head noun of a title (`Facts.head_type`),
spare-part flag (`Facts.accessory`), children's flag (`Facts.kids`), `rank_key`, `TYPE_NAMES_HE`.

## 1. Ranking — the one change that moves the score most

Today `_match_apparel` sorts `main` and `rest` by price only. The cheapest hit leads, and the cheapest hit is a baby's item,
a Jibbitz charm, "טייץ דמוי ג'ינס" for "ג'ינס", "מכנסי כדורסל" for "כדורסל".

Required: sort every hit (not the first N by price) by

    apparel.rank_key(asked, facts_of_row, price, size_confirmed)

which returns `(accessory, kids_when_not_asked, kind, size_unconfirmed, price)`, smaller first:
- `accessory`: `Facts.accessory` (Jibbitz, charms, laces, insoles, gift cards) — never leads;
- `kids_when_not_asked`: `Facts.kids` and the query has no children's word — adults' items first;
- `kind`: 0 the title's own noun is the asked type (`Facts.head_type`), 1 a type that implies it, 2 the title mentions the
  type somewhere, 3 only the store's category says so; +1 when the query names a use ("ריצה") the title does not;
  for a brand-only query of a shoe brand (`SHOE_FIRST_BRANDS`): shoes 0, the rest 1;
- `size_unconfirmed`: a size was asked and this row only lists it (WooCommerce) — after the rows with the size in stock;
- then price.

`main` / `rest` (certain / doubtful) stays as the first key, before `rank_key`.
To avoid `describe()` per hit at query time, keep three per-row values at build time next to `price`:
`accessory` (bit), `kids` (bit), `head_type` (small int) — or three facets (`x:acc`, `g:kids` exists, `h:<type>`).
The group shown for a model (`_group_by_model`) takes the rank of its best row.

Proof it works without touching the engine: `fashion_bare_queries.py --spec-ranking` takes the engine's 300 cheapest hits and
re-sorts them with `rank_key`. Pass rate with it is in the baseline file ("prototype"). The real change must reach at least
that number, because it sorts all hits, not 300.

Test: `python catalog/tests/fashion_bare_queries.py <full catalogue>` → at least 90 %; groups `bare_type`, `brand`,
`gender_age`, `colour_size` each at least 90 %.

## 2. Price words do not work in the fashion path

- "שמלה עד 200" → the first result costs 224.9, all eight are above 200. The cap is not applied to apparel hits
  (or is applied as a floor). Required: `price <= cap` on the cheapest offer of each result, same as electronics.
- "חולצה מתחת ל-50", "טישירט עד 60", "נעלי בית עד 80" → nothing, though 361 / 522 / 142 products qualify. The number is
  probably read as a size or a model number. Required: a number after "עד" / "מתחת ל" / "פחות מ" / "under" is a price cap and
  is removed before `apparel.understand`.
- Test: group `price` of the 574 (27 queries) at least 90 %.

## 3. When the strict AND finds nothing: relax, and say what was dropped

Today one leftover word that no title has empties the page: "גרבי כדורגל", "ריבוק קלאב סי" (3 in stock as "Club C").
Required ladder in `_find_apparel`, each step only if the one before found nothing:
1. as typed; 2. spelling repair (rule 4); 3. drop the free words (`asked.words`) one at a time, longest last, keeping brand,
type, gender, colour, size; 4. drop the use type ("כדורגל" in "גרבי כדורגל") keeping the noun.
The result list carries `relaxed: ["קלאב"]` so the page can write "לא מצאנו 'קלאב', מציגים ריבוק".
Never drop the brand or the type.

## 4. Spelling repair is too loose

"גלימה" → three sandals named "ג'וליה"; "טלית" → items in "תכלת"; "מגפי עבודה" → Hey Dude boots; "נעלי סקייט" →
any sneaker. A word nobody stocks is being bent into a word somebody stocks.
Required: `_spelling_candidates` for the apparel index accepts a candidate only when (a) edit distance 1 for words up to
5 letters, 2 for longer, (b) same first letter, (c) the candidate is not a colour / gender word unless the original was one
slip from that exact spelling. Otherwise: no results, and the page says "אין לנו כרגע <the query>".
Test: group `unstocked` (20 queries) at least 90 %.

## 5. Size

- A size in the query filters to rows that have that size in stock (`s:` facet) or listed (`u:`) — exists.
- New: when the query names a model ("נייקי אייר פורס 42") and the model exists but no row has 42 in stock, return the model's
  rows with `size_status: "out"` and a top-level message key `size_missing: "42"` → the page writes
  "אין לנו מידה 42 במוצר הזה" and shows the sizes in stock. Today the engine silently re-reads 42 as a model number.
- New: the price shown for a sized query is the price of that size's variant (UCP rows carry the price per variant in `v`),
  not the product's lowest price.
- `size_status: "not_confirmed"` rows always after `"in_stock"` rows (rank_key does it).
- "מידה 43" / "size 43" now reach the engine as a size (fixed in `apparel.understand`).

## 6. Routing and "אין לנו כרגע X"

- A query with no vertical whose type is a fashion type goes to the apparel index — exists; keep `asked.cue` as the signal.
  `FILLER_WORDS` are dropped inside `apparel.understand` only; the electronics path still sees the query as typed.
- `known_type_not_stocked` uses `taxo.type_of`, which knows few fashion types: for "אפודת הצלה" it returns None.
  Required: when the electronics taxonomy has no type, fall back to
  `apparel.TYPE_NAMES_HE.get(t)` for `t in apparel.understand(query).types`; when that is empty too and nothing was
  found, return the query itself so the page can still say "לא מצאנו <query>".
- While `LIVE_VERTICALS` in `server.py` lists only electronics, nothing from fashion / sports may be returned to the public
  route. Today 365mashbir rows of washing machines sit in the fashion vertical (see §9) — they must not leak either.

## 7. Grouping: one product, many stores — and what is never merged

Checked by eye: 40 random identities shared by two stores — 39 (all by style code) right, 1 (by name: Nike Court Vision,
"white" merged with "white and black") wrong. Fixed: the name rule now needs every colour to agree. After the fix: 219 shared
identities, all by manufacturer style code, none in three stores.
- Keep: grouping only by `Facts.identity` (style code + colour). Different colours of one model are different results.
- New (display, not merging): results of the same model and brand in other colours appear as one line under the first
  ("עוד צבעים: לבן, כחול") unless the query names a colour. Key: identity without its colour part
  (`adidas:KI1770` → model key from the store's model name). Never merge their offers or prices.
- Sizes are variants of one product: never separate results, never separate offers.
- Own-label items (identity None: Fox, Renuar, Steve Madden's own lines) are never grouped and never show "saving".

## 8. Personal-taste types (dresses, shirts, own labels): browse, not price war

When fewer than 10 % of the hits have an identity shared by two stores (dresses, shirts, skirts, bags):
- after `rank_key`, interleave stores: no more than 2 results from one store in the first 8 (today one store's cheapest
  items fill the page: "חולצה" → 8 × Fox basics);
- drop exact duplicates (same store, same title, same price — Fox lists each colour as a separate row with the same title);
- `find similar`: the page may call `search(type + colour + gender)` of a result; no engine change, the fields are there
  (`colours`, `gender`, `brand_key`, plus `head_type` to add to the result dict).
- For the photo-search pilot: keep `image`, `colours`, `gender`, `brand_key`, `identity` in the result exactly as today.

## 9. Not the engine's: for the crawler owners (measured on the published catalogue, in-stock rows)

| store | rows | brand | colour | gender | sizes in stock | style code | problem |
|---|---|---|---|---|---|---|---|
| MallShoes | 8,290 | 82 % | 77 % | 99 % | 0 % | 49 % | no stock per size; titles like "NEW STYLE MIX" — authorised seller? |
| פקטורי 54 | 4,866 | 3 % | 97 % | 44 % | 54 % | 2 % | the designer's name is not captured: "גוצ'י" finds nothing |
| Sneakers Online | 4,420 | 97 % | 68 % | 7 % | 0 % | 2 % | no gender, no stock per size, no style code |
| המשביר 365 | 4,167 | 61 % | 81 % | 92 % | 71 % | 16 % | toys, nappies, washing machines filed as fashion |
| פוט לוקר | 2,395 | 48 % | 0 % | 99 % | 84 % | 38 % | no colour at all; brand only when the title says it |
| סטיב מאדן | 2,249 | 100 % | 92 % | 92 % | 98 % | 70 % | good |
| פוקס | 2,083 | own | 0 % | 12 % | 85 % | — | no colour (each colour is a row with the same title), no gender / age |
| FootArmy | 1,997 | 4 % | 19 % | 86 % | 0 % | 0 % | football kits: no sizes, no brand |
| WeShoes | 1,702 | 48 % | 89 % | 99 % | 99 % | 40 % | brand missing on half |
| מגה ספורט | 1,462 | 73 % | 53 % | 99 % | 90 % | 66 % | rackets, bikes, bottles filed as sports wear |
| סקצ'רס | 1,298 | 100 % | 16 % | 11 % | 98 % | 77 % | colour and gender missing |
| רנואר | 1,094 | own | 90 % | 0 % | 95 % | — | gender missing (all women's: a store default would do) |
| קרוקס | 534 | 100 % | 72 % | 81 % | 79 % | 80 % | Jibbitz charms are a third of the first page for "קרוקס" until rule 1 |
| אנדר ארמור | 463 | 100 % | 99 % | 96 % | 76 % | 91 % | good |

Too thin to search well today: **FootArmy, פוקס (colour, age), Sneakers Online (gender, sizes), פקטורי 54 (brand),
פוט לוקר (colour)**; MallShoes needs the owner's decision on authorised sellers before it may be "the cheapest".

## 10. Opening criteria (all on the full published catalogue, same day)

1. `fashion_bare_queries.py`: at least 90 % of the 574 pass; no group below 80 %.
2. No accessory and no children's item first in any `bare_type` or `brand` query (the runner's "הראשונה: …" list is empty
   for those two groups).
3. `groups` by eye: 38 of 40 random shared identities right (95 %); 0 groups mixing two colours.
4. `fashion_search.py` (153 older cases): no new failure against the previous run.
5. Electronics untouched: `bare_queries.py` and `golden_search.py --check` unchanged; the routing comparison
   (electronics bare queries with no vertical, before / after) shows no answer moving to fashion.
6. `python -m catalog.tests.load_full <full catalogue>` exits 0; a fashion search under 1 second (today 5–25 ms).
7. Freshness: every fashion / sports store crawled within 24 hours (`updated_at`), none with more than 5 % rows out of stock
   still shown.
8. Size truth: at least 80 % of sized queries lead with `size_status: "in_stock"`.
9. Non-fashion rows (§9) removed from the fashion / sports verticals, or filtered at load.
10. The owner's decision on stores not verified as authorised sellers.

Re-run 1–6 whenever the engine session reports a rule above as wired; the runner prints the pass rate per group.

---

# Status, 2026-12-10 evening — what is still the engine's (measured on the Tel Aviv file, 104,593 fashion / sports products)

`apparel.rank_key` is wired (§1 done) and price caps work (§2: 26 of 27). The set stands at **502 of 567 (88.5 %)**; the
target is 90 %. `apparel.py` changed again this round — pick it up: `rank_key` now returns kind 3 for a bare model name
(type known only from the category) and kind 5 for a product whose own noun is another thing; `Facts.head_type` of an
all-English title is its LAST type word ("Brasilia Shoe Bag" is a bag); filler words are dropped after the brand / type
phrases are found ("new balance" was losing "new"); own-label chains are brands ("פוקס", "רנואר", "קסטרו", "דלתא",
"הוניגמן", "קרטרס", "פקטורי 54"). The per-row rank facts the index keeps must be rebuilt (they are, at load).

What `index.py` must still change, in order of how many of the 65 failures each removes:

**1b. The certain / doubtful split must not outrank the product's own noun (about 25 failures).**
In `_match_apparel`, `main` (certain) is listed before `rest` (doubtful), each sorted by `rank_key`. A running vest whose
title states "לגברים" and "ריצה" is "certain"; a shoe titled "Nike Vomero Plus IH3251-001" is "doubtful" — so
"נעלי ריצה לגברים" leads with the vest. Same for "ג'קט" -> "חליפת נשים ... וגקט", "תחתונים" -> swim briefs,
"סניקרס נייקי" -> "Sneaker Patch T-Shirt".
Required order: `(accessory, kids_when_not_asked, kind >= 5, doubtful, kind, size_unconfirmed, price)` — i.e. take
`rank_key`'s first two fields and "kind is 5" BEFORE the certain / doubtful flag, the rest of the key after it.
Do not count a row as "certain" for a type when `head_type` is another type.
Test: "נעלי ריצה לגברים", "נעלי ריצה כחולות", "נעלי הוקה לריצה", "ג'קט", "תחתונים", "בוקסר", "סניקרס נייקי" pass.

**3. Relax when a model word finds nothing (6 failures)** — as written above (§3): "סקצרס די לייטס" (titles: "D'Lites"),
"אנדר ארמור צ'ארג'ד" (12 in stock as "Charged"), "אלסה" (2 in stock), "קרוקס סלייד", "אסיקס קיאנו", "אדידס ספיישל".
For Hebrew model words with no alias, try the engine's Hebrew-to-Latin sound reading that electronics already has
(`_find` step 2) before giving up.

**4. Spelling repair (2 failures)** — "נעלי גולף" -> pointed leather heels, "מגפי עבודה" -> a fur bootie. As §4.

**7b. Grouping by name needs the colour as the store writes it.** 140 of the 1,145 shared identities are by brand + model
name + colour + gender, where colour is the base colour ("blue"). Two shades of blue of one model would merge
(Hoka Airolite: 220 vs 79.9 in "one" product). Required: for rule "name", group only when the stores' own colour
strings agree after normalising (or the style code is known for one side); otherwise show as separate results.

**Sport words (the weakest group, 18 of 34).** "כדורסל", "כדורגל", "מכנסי ריצה", "גופיית ריצה", "נעלי טיולים": a use word
alone ("כדורסל") should mean the ball or the shoes first, not any garment with the word. Required: when the query is ONLY
a use type, rank `head_type` in (ball, shoes) first; when it is noun + use, require the use word in the title before
falling back to the category.

**Routing (not from this round, seen in the comparison):** 16 of 709 electronics bare queries with no vertical are answered
from another vertical: "שעונים", "קונסולה", "קונסולות", "קונסולת", "דיפיוזר", "משקפת", "כסא מנהלים", "כיסא מנהלים",
"כסא משרדי", "כיסא משרדי", "שולחן עבודה", "שולחן כתיבה", "שולחן משרדי", "garmin", "גרמין", "אל גי". Furniture ones are
probably right; "קונסולה", "garmin", "אל גי" are not.

## For the crawler owners — new since the morning

- **Bicycle and outdoor gear filed as sports wear**: ALL BIKES (4,511 rows, type known for 8 %), אמין אופניים (4,045, 51 %),
  אלפיין סטייל (2,457, 53 %), פקל חגור (1,478, 66 %), איש שטח (1,378, 71 %), אירוקה (1,263, 57 %), הרמוסה (1,577, 48 %).
  "חגורה" leads with a bicycle strap. They need their own vertical, or a filter to clothing and shoes only.
- **No stock per size** (sizes only listed, or nothing): נייקי (8,585 rows, no sizes at all), MallShoes, Sneakers Online,
  DUOMO, יורוספורט, Outsiders, הלב הכחול, Via, ZIP, לאפייט, Sand, GANT, דיזל, Franco Bane, Ricco, OrangeClub, The North Face,
  ספורט סוקולוב, מאסטר ספורט, פרוראנר, POSH, סליו, קיווי קידס, FootArmy, רודי. Only 13 of 50 stores give stock per size.
- **No gender**: סליו 0 %, רנואר 0 %, Via 5 %, דיזל 6 %, Sneakers Online 7 %, סקצ'רס 11 %, פוקס 12 %, POSH 22 %.
- **No colour**: פוקס 0 %, פוט לוקר 0 %, GANT 0 %, ניו באלאנס 0 %, ספורט סוקולוב 1 %, מאסטר ספורט 8 %, יורוספורט 12 %, סקצ'רס 16 %.
- **No brand on a multi-brand store**: Outsiders 2 %, Outdoor 4 %, FootArmy 4 %, Sand 8 %, רודי 19 %, קיווי קידס 27 %.
- Good as they are: דלתא, קסטרו, סטיב מאדן, אנדר ארמור, The North Face (apart from sizes), WeShoes, מגה ספורט.

---

# Round 3 (sport, shopper tests) — what changed in apparel.py and what is left for the engine

Measured on the server's file of 10 December 11:43: 532 of 567 (93.8 %), sport 32 of 34, lowest group "unstocked" 11 of 13.

Changed in `apparel.py` (the index must reload; rank facts are rebuilt at load):
- Use words are types of their own and filter: `work` ("עבודה", "בטיחות"), `trail` ("שטח", "trail"), `hiking` ("טיול", "טיולים",
  "הרים", "טרק"), `running` also "ריצת" / "run". "עבודה" and "שטח" are no longer dropped as soft words. `work` and `trail` are in
  `NEUTRAL_TYPES`: they never pull a query into fashion by themselves ("שולחן עבודה").
- The store's category and tags no longer add a second noun to a product whose title names its own (a running vest filed under
  shoes is not a shoe); they still add the use, and the noun of a bare model name.
- "ל..." in a title is what the thing is for: "תרסיס לנעליים" is an accessory, not a shoe.
- A use word alone ("כדורגל"): the ball, then the shoes, then the clothes (`rank_key`).
- A brand alone: its main things first (shoes for shoe brands, garments otherwise, `BRAND_ALSO` per brand), small items
  (socks, bags, hats) last.
- A brand's own shop wins over a model-line guess ("Aviator Zip Sweatshirt" at GANT was read as Ray-Ban, a Steve Madden
  "SAMBA" jacket as Adidas); "Outdoor Revolution" is a brand (it was read as Nike Revolution and led the query "נייקי").
- Numbers: "50 ליטר", "29" after "אופני", a number with a bag / suitcase are numbers of the name, not clothes sizes; "7 ס"מ" is dropped.
- "ערב" and "פוך" are real words again ("שמלת ערב", "מעיל פוך"); "קטנה", "לטיסה", "ספר" are soft.
- New: Ray-Ban, Gucci, "סטיב מדן", "דרייפיט", "ספידקרוס", "אביאטור", "וויפרר".

Still the engine's:
1. **"נורת פייס" is answered from another vertical** (two The North Face backpacks from קרביץ, brand unknown) although
   `apparel.understand` reads the brand and sets `cue`. With `search_live` sending a query to one open vertical, a query whose
   apparel reading has a brand must go to fashion / sports when that vertical is open.
2. **Colour of the asked variant**: "שמלה אדומה" returns a dress that comes in red, shown with its default title and picture.
   The result must carry the matching variant's colour (and its image where the store gives one) so the page can show it.
3. **Grouping in the shopper test (12 failures)**: "נייקי פגסוס 41", "ניו באלאנס 530", "הוקה בונדי 8" lead with a single-store
   MallShoes / Sneakers Online row. Those stores give no style code, so they cannot join a group; the cheapest single row
   then outranks the grouped product. Required: when a model query has both grouped and ungrouped results, a group of 2+
   stores goes first (the shopper asked to compare), single-store rows after, each side by price.
4. §3 (relax a model word), §4 (spelling repair: "נעלי גולף" -> pointed heels), §7b (grouping by name) — unchanged from above.
5. "מזוודה קטנה לטיסה" -> a trolley cool-box first: `head_type` is in the rank facts; a row whose head noun is not the asked type
   must not be "certain" (§1b).

---

# Round 4 — the independent tester's 200 queries are now a second test set

`python catalog/tests/fashion_tester_queries.py <catalogue>` (or `--live https://51-17-133-113.sslip.io` for the deployed engine,
`--replay` to judge the tester's own recorded cards). It reads only what a shopper sees — title, price, store of the first five
cards — and names one cause per failure. Calibration: on the tester's recorded cards it gives 59 % where the tester gave 53 %,
same right / not-right verdict on 184 of 200 (it is softer on brand: it fails a brand query only when the first card plainly
shows another brand). New rounds in `qa/testers/fashion*.jsonl` are folded in with `--build`.

On the server's file of 10 December 11:43, engine as on disk:

| set | deployed (tester, v49) | on disk with this round's apparel.py |
|---|---|---|
| tester's 200 | 53 % by eye (59 % by this runner on the same cards) | **142 / 200 = 71.0 %** |
| the 567 | — | 529 / 567 = 93.3 % |

What moved 59 -> 71 is apparel.py only (not yet committed when the tester ran): "Nike" no longer led by Outdoor Revolution,
sprays / stickers / LEGO / cleaning stones flagged as add-ons, "Shoe Bag תיק נעליים" is a bag, a brand + model query ranks the
thing before its wallet, "ציוד ל…", "יש לכם …?", "קלות", "למתחילים", "עם כיסים", "דו חלקי" no longer empty the page,
"אולטרה בוסט", "מרקיוריאל", "פדל", "גרביי", "שטיח יוגה", "נעלי מגרש סינתטי" are mended.

The 58 that still fail are the engine's, in three changes:

**A. One card per style — 41 failures ("not merged").** Two of the first five cards have the same title and the same price: the
store lists each colour as its own product (Fox, Castro, Renuar, ZIP, Delta, Foot Locker, Nike). Required in
`_group_by_model` / `_present`: after ranking, collapse rows that share store + normalised title + price (and rows that share
`Facts.identity` without its colour part) into ONE card carrying `more_colours: [{colour, url, image, price}]`; the page shows
"עוד צבעים". The card keeps the row that matches the asked colour when the query names one (this also fixes
"חולצת פולו נייבי" -> a grey card, "כובע נייבי" -> a black one: 2 failures). Never merge across stores without an identity, never
sum or mix their prices. Test: `fashion_tester_queries.py` shows 0 "not merged".

**B. Relaxation that keeps the type and says what it dropped — 13 failures ("nothing found").**
"עניבה לקיץ", "מעיל בהדפס פרחים", "סנפירים למתחילים", "נעלי ריקוד עד 100", "reebok חולצת טי", "Nike ארנק",
"אדידס אולטרה בוסט" (titles write "Ultraboost" / "Ultra Boost": try the joined and the split form of two adjacent words),
and five children's sizes: "מעיל לילד 12", "מעיל לילד 9", "סנדלים לתינוקת 10", "סנדלים לילד 10", "מגפיים לילדה 11".
Ladder in `_find_apparel`, each step only when the one before found nothing:
1. as typed; 2. one spelling repair; 3. drop `asked.words` one at a time (never the type, the brand or the gender);
4. drop the size / the number, and return `size_missing: "12"`; 5. drop the brand only when a type remains, and say so.
Every relaxed answer carries `relaxed: [dropped words]` for the page ("לא מצאנו 'לקיץ', מציגים עניבות"). A children's number
(2-16 with a children's word) is an age / children's size: match `s:` facets "12", "12y", "12-13"; when the store gives no
sizes fall to step 4 rather than read 12 as a model number ("נעליים לתינוקת 12" -> "Downshifter 12").

**C. The thing itself before its add-on, in the picks too — the tester's "cheapest card always leads".**
`rank_key` already puts add-ons (`Facts.accessory`), small items and other nouns last, and now does so for brand + model queries.
But the labelled picks ("cheapest", "popular", "premium") are chosen over all hits: the "cheapest" pick must be the cheapest among
the rows of the BEST rank class present (`out.rank` minimum), not the cheapest hit. Same for a price-capped query
("נעלי בפחות מ-250": the cap filters, the rank class still decides who is "cheapest"). Left for the engine after that:
"גלגיליים" -> a bicycle sprocket (spelling repair, §4), "נייקי פנטום" / "אסיקס נימבוס" (another shop's product named Phantom /
Nimbus under the brand filter: the brand facet must come from the product's brand, not from a model-line word — apparel.py now
lets a brand's own shop win, but a multi-brand shop's "NIMBUS RAIN MAKER" still reads as Asics; require the brand word in the
title or the store's brand field when the row's own noun is not a shoe).
