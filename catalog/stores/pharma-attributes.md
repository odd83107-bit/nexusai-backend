# Pharma vertical — what shoppers search by, what "the same item" is, and the pitfalls (2026-12-10)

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
