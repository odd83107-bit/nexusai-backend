# ENGINE_SPEC — resolving a bare query from `default_meanings.json`

For the search-engine session. English, exact, short. Data: `catalog/taxonomy/default_meanings.json` (+ `types_extra.json`).
Acceptance: `python catalog/tests/bare_queries.py <catalog.db>` ≥ 90% (exit code 0); no category below 85%.
Reference classifier for tests only (not for production): `catalog/taxonomy/title_type.py`.

## 1. When it applies

Take the query after the usual cleaning (price / sort / filler words stripped via `query_words.json`, Hebrew prefixes
removed only when the rest is a known word, `taxo.norm`). Then, in this order:

1. The whole remaining text equals an entry's `q` or one of its `aliases` → **bare query**, section 2.
2. It equals a brand name of `brand_entries[].names` (any spelling, incl. misspellings of `brands.json`) → **brand query**, section 4.
3. It equals a name of a `line_entries[]` → **line query**, section 4.
4. Otherwise the remaining text contains an entry's `q` plus other words → section 3.
5. Anything else (a type name from `types.json`, a model code, several words) → unchanged behaviour.

Equal means equal: `תנור 60 ס"מ` or `תנור בוש` are not bare queries (they are the entry plus a filter, section 3).

## 2. Bare query: rank by tier, then by the usual order

Every product gets a type once, at index time (the rules of `taxonomy/README.md` section B: the first noun of the title
is the type; "ל…/עבור/תואם", an accessory word before the noun, or a type with `accessory_for` makes it an accessory).
For an entry E:

| tier | products | position |
|---|---|---|
| 0 | `E.expect` types, role = product | first |
| 1 | `E.also_ok` types, role = product | after all of tier 0 |
| 2 | every other type, and untyped titles | after tier 1 |
| 3 | `E.forbid_lead` types | after tier 2 |
| 4 | accessories / parts / services (any type) | last |

Inside a tier: the engine's usual order, except that a product priced below 40% of its type's `price_range.low` goes to
the end of its tier (this is what puts a ₪1 steel cable, a ₪29 "heater" and a ₪19 phone stand behind real products —
today they lead because the list is cheapest-first). When `E.expect` has several types they are equally likely: do not
rank one type above another; for the first 6 slots take products round-robin by type so the first screen shows every reading
(`מחשב` → notebook, desktop, notebook …; `כרטיס` → graphics card, memory card …). `kind: "no_default"` entries
(`ערכה`, `סט`) are not ranked at all: show the results grouped by type, largest group first.

Everything that is not tier 0 and not tier 1 may instead be shown as a separate row "אולי חיפשת: תנורי חימום (585)",
with counts from the live index; the main list then contains tiers 0–1 only, and tiers 2–4 appear after "show more".
Never mix two readings of different `expect` groups in one list (README section A.7).

## 3. A clarifying word switches the entry

An entry carries `clarify: [{phrase, words, expect}]`. If the query is `q` plus **one or more of `words`**
(compare after `taxo.norm`, with prefixes removed: `לאמבטיה` = `אמבטיה`), the clarify item replaces E for ranking:
its `expect` is tier 0, E's own `expect` types move to `forbid_lead`. `תנור אינפרא` → `space_heater`;
`תנור טוסטר` → `toaster_oven`; `מייבש שיער` → `hair_dryer`; `מקרר יין` → `wine_fridge`.
If several clarify items match, the one with the most matching words wins; a tie → the first listed.

Words that do **not** switch the entry — they stay filters over the default ranking: a brand (`תנור בוש`), a size or
number (`תנור 60`, `מקרר 500 ליטר`), a colour, a price (`עד 3000`), a sort word (`זול`, `הכי טוב`), a catalogue attribute
(`אינדוקציה` on `כיריים`). A word that is none of these and is not in a `clarify` list: keep E, require the word in the title
as today, and if nothing matches fall back to E without it (and say so).

## 4. Brands and lines

**Brand alone** (`סמסונג`, `bosch`, `אפל`): not a type. Show the brand's own products only (title or brand field carries
a name from `names`), grouped by type, groups ordered by the brand's `main_types` (largest first, accessory types excluded),
with the first screen = the two best products of each of the 4 largest groups, then the rest group by group. Accessories
and parts of the brand's products (cases, chargers, spare batteries for its laptops, "for Samsung" titles) come last, after
every real product — `Apple כיסוי לטאבלט` must not be the first answer to `אפל`. Exception: `accessory_brand: true`
(OtterBox, Spigen …): the brand's accessories are its products. Misspelt or Hebrew-spelt brand names resolve through
`brands.json` before any fuzzy matching (`האייר` → Haier, never AirTag / air fryer).

**Line alone** (`אייפון`, `גלקסי`, `ps5`, `airpods`): `line_entries[].expect` is tier 0 (the phone, the tablet, the console);
accessories "for iPhone" are tier 4 even though the word is in the title. A `gift card`, `case`, `earphones compatible with iPhone`
never leads.

## 5. When the type has no stock

Count in the **live index**, not in the file counts. If every type of `E.expect` has no in-stock product (or the entry
is a `thin_types` type, fewer than 8 products): answer "אין לנו כרגע <name_he>" and show the `nearest` types / `also_ok` that
have stock. Do not fall back to a text match on the word (that is how "מחולל" returns rust remover and humidity generators,
"קפה" coffee beans, "מדחס" fridge titles). If only accessories exist: "יש לנו רק אביזרים ל-<name_he>". If some `expect` types
have stock and others do not, rank by the ones that do and say nothing.

## 6. Synonyms and spelling the engine must know (found by the control)

These bare queries return nothing useful today because the word is not a title word. Map them before searching:
`מחולל`, `גנרטור` → `power_station`; `מדחס`, `קומפרסור` → `air_compressor` (new type in `types_extra.json`; a title that
says "מדחס" only as a feature of a fridge stays a fridge); `מיבש`, `מייבשים` → `מייבש`; `כירים` = `כיריים`; `תחנת כוח`/`תחנת כח`
→ `power_station` (today it returns docking stations). Plurals: `טלפונים`, `מקרנים`, `מטחנות`, `מדפסות`, `טלוויזיות`,
`קונסולות` must resolve to the singular entry (today `מקרנים` → a notebook first, `מדפסות` → a cable first).
Name additions for `types.json` (not applied there; add to the type's `names`): `mini_fridge` ← "מקרר קוביה", "מקרר מיני בר", "מקרר סטודנט";
`display_fridge` ← "מקרר ויטרינה" with "/" variants ("מקרר/מקפיא תצוגה").

## 7. Acceptance

* `bare_queries.py` pass rate ≥ 90% on the full catalogue; each category ≥ 85%.
* `תנור` → first 8 are ovens (built-in, free-standing, combi); `תנור חימום` → heaters; the heaters never lead `תנור`.
* `מייבש` → clothes dryers first, then (`also_ok`) washer-dryers; hair dryers / food dehydrators / dish racks after.
* No accessory, part, service listing ("החלפת …", "השכרת …") or untyped title among the first 3 of any entry.
* Timing: the entries are a dictionary lookup; no extra pass over the catalogue per query.

## 8. Round 2 (after build v37)

* Roles are now three: `product`, `accessory`, `part` (spare part: "דלת מייבש כביסה", "גלגל … פלטה", "ידית לתנור", "חלק חילוף", "מקורי ל…"). Tier 4 holds both; the top picks (cheapest / recommended cards) must be `product` only.
* The head of the title decides the type: a spec ("16GB RAM") or an included item after "עם / כולל / +" never does.
* A brand line is not a type name: it is read only when the title has no type name, and the lines of `line_rules.json` `spanning` never decide. A title opening with a console platform that is not a console is a `video_game`.
* `types_extra.json` now carries `name_additions` (e.g. "תנור תליה / הלוגן / קוורץ / אמבטיה" → `space_heater`, "פלטת אינדוקציה" → `portable_cooktop`, "כרטיס מתנה / גיפט קארד" → `gift_card`) and `refine_by_word`.
* "תחנת כוח" stays `power_station`: the catalogue has 238 such titles in 23 stores (Bluetti, Jackery, EcoFlow), most as "<model> תחנת כוח ניידת" with the noun at the end; the docking stations are the wrong answer.
* The whole live path is checked by `bare_queries.py --shopper <base URL>` (three top cards).

## 9. Brand spellings (`brand_aliases.json`)

* Resolve brand words through this table before any spelling repair, in every vertical. Compare after `taxo.norm`, then with
  spaces removed against `joined` and against every form without its spaces ("פליי מוביל", "אקס בוקס", "לארוש פוזה").
  Order of trust: `latin` / `he` with source field, brands, exception, title; then `misspellings`; then `rule` forms.
* A resolved brand becomes the brand filter: match the product's brand field against `field_values`, and titles against
  `latin` + `he` (many fashion and furniture rows have no brand field).
* `not_stocked`: a known brand with fewer than 30 titles ("סטיב מדן", "אקמול", "נורופן"). Answer "אין לנו כרגע <brand>";
  never repair it to a similar word (today "אקמול" becomes KAMIL soap, "גוטשי" becomes "ג'קט גוטי").
* `stores`: a shop that is its own brand ("קארה" = KARE, "עמינח" is a brand counted in titles) — filter by store.
* `lines`: "גלקסי זי פליפ", "שאנל מספר 5", "מונופולי". `type_misspellings`: "דיסק ון קי", "labtop" (also in `types_extra.json`).
* `brand_groups`: "בושם ערבי" = perfume (`expect` of the pharma entry) restricted to these brand ids.
* Vertical dictionaries: a type's `names` now carry the words titles really use ("מנורת", "גוף תאורה", "pendant lamp",
  "framed picture"). A bare word must be searched by the names of its expected types, not by the word itself — "מנורה"
  finds nothing today because no title says "מנורה".

## 10. Query forms (`catalog/taxonomy/query_forms.py`) — what the engine calls, and when

Standard library only; data in `query_forms.json`, `synonyms.json`, `standard_subtypes.json`, `price_words.json`
(built by `build_query_forms.py <catalog.db>`); cases in `query_cases.json`, run by `check.py`.

| step | call | when | what to do with the result |
|---|---|---|---|
| 1 | `rest, limits = qf.parse_budget(query)` | always, first | search `rest`; `limits` = `max` / `min` / `around` (±20%) / `sort` (`cheapest`, `expensive`). A number followed by a unit of measure is left in the text. |
| 2 | `qf.synonyms(text)` / `qf.singular(word)` | on the cleaned text, before the dictionary lookup | a synonym group gives the type id and every spelling that means it — search by the type; `singular` gives the dictionary form of a plural ("רמקולים" → "רמקול"), None when the plural is the name ("אוזניות"). |
| 3 | `qf.hebrew_to_latin(text)` | whenever the text has a Hebrew word that is not a product-type word | forms, best first: search each and keep the first that finds products. The first form already carries the catalogue's own code when it knows it ("אוזניות סוני אקס אם 6" → "אוזניות sony 1000xm6", as titles write "WH-1000XM6"). Type words stay Hebrew. If no form finds anything, the refusal names the Latin form, not what was typed. |
| 4 | `qf.spacing_forms(text)` | when the text, or one of its words, matches nothing | "flip6" → "flip 6", "wh1000xm5" → "wh 1000xm5", "jblflip" → "jbl flip", "אוזניותבלוטוס" → "אוזניות בלוטוס", "איר פודס" → "אירפודס". Better still, compare model codes by `qf.flat()` (letters and digits only) on both sides. |
| 5 | `qf.keyboard_swap(text)` | last, only when nothing at all matched | "nerr" → "מקרר", "חנך" → "jbl". Use the swap only if it finds products; None for mixed-script text. |
| 6 | `qf.standard(word)` / `qf.is_standard(word, title)` | when ranking a bare word | `standard_subtype` is the type that fills the first results; a product whose title has one of `by_name_only_title_words`, or whose type is in `by_name_only_types`, is shown only when the shopper typed that word ("מקרר" never opens with a cube fridge; "מצלמה" is a stills camera, CCTV by name only). |

Owner's ruling applied to the electronics dictionary: "מצלמה" now expects `camera` only; `security_camera`, `webcam`, `dashcam` moved to `forbid_lead`.

Known limits: model lines come from titles that name the brand in Latin (584 brands, 2,695 lines); a line's Hebrew spelling
is by rule unless listed in `query_forms_manual.LINE_SPELLINGS`, so an unusual pronunciation may be missing — add it there.
Letter names that are also Hebrew words ("אל", "אם", "או") are read as letters only next to a brand, a model word, another
letter or a number.

## 11. Brand alone in Hebrew, and consumables by number (round 26 / 28 of the browser tester)

* `qf.resolve_brand(text)` — call when the whole cleaned query is one unknown word or phrase, **before** any fuzzy repair
  or word-by-word matching. It returns the brand(s), best first: `how: "alias"` = a listed spelling of `brand_aliases.json`
  (1,102 brands with 30+ products; known spellings plus rule transliteration); `how: "sound"` = no listed spelling, but the
  Hebrew word sounds like a Latin brand of the catalogue (every brand with 5+ products is in the index, `more_brands`).
  Then search by `latin` as a brand filter (title or brand field), main products first (section 4). One spelling can name two
  brands ("בוס": Hugo Boss, Bose) — take the one stocked in the vertical being answered. `products: 0` = a known brand
  we do not stock: "אין לנו כרגע". A "sound" hit is a guess: use it only if it finds products.
  This is what stops "רייזר" → a GPU riser bracket, "סטיל סריז" → a Remington "Style series" shaver, "אוגרין" → "Green" switches.
* Consumables: `qf.synonyms("מחסנית")` → `ink_toner` (also "ראש דיו", "דיו", "טונר", "מחסנית צבעונית").
  `qf.number_must_match(query, type_id, role)` is True for ink, toner, drum, filters, battery codes, vacuum bags, covers
  and spare parts when the query carries a model number (`qf.model_numbers`). Then show only products for which
  `qf.exact_number_ok(query, title)` holds ("62" is in "62", "62XL", not in "GT52" / "123" / "620"); if none:
  "לא מצאנו בדיוק HP 62 — אלה דגמים אחרים" above the near ones, never silently. Data: `exact_number.json`.
