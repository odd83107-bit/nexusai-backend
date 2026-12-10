# Words where the catalogue, not the search, is the problem

For the crawler / catalogue owners. Counts are electronics-vertical rows of the catalogue file of 2026-12-10 (274,618 rows; 59,186 = 21.5% carry no product type at all; 16,310 titles have no Hebrew letter).
Found while building `default_meanings.json`; each line says what to fix at the source (title, category, type, price).

| word the shopper types | what the catalogue holds | rows / stores | fix |
|---|---|---|---|
| תנור | halogen / quartz / infrared heaters sold as "תנור …" at ₪29–₪99 (47 rows under ₪100 in 16 stores; Electro Hanan EL-8 listed at ₪29 on shazar, ₪49 on bug) | 585 heater rows; 47 under ₪100 | prices look like instalment or deposit values — check the price field of `shazar`, `bug`; put heaters in category "תנורי חימום" so "תנור" alone is never a heater |
| מייבש | dish-drying racks "מייבש כלים", nail-polish dryer | 27 + 1 | not appliances: category "כלי בית", not electronics |
| פלטה | paint-mixing palettes, table tops "פלטה צבע לבן לשולחן", hinge plates, "פלטה לחצובה", welding plates | 167 titles start with פלטה in 23 stores, most are not appliances | hardware / art supplies out of electronics; keep "פלטת שבת" / "פלטה חשמלית" as the appliance |
| מחשב | pocket / scientific / financial calculators titled "מחשב כיס / מדעי / פיננסי" (Casio) | ~100 in 5 stores | title "מחשבון" |
| מקרר | CPU coolers titled "מקרר מעבד" (Noctua, Antec); cube / mini-bar fridges titled "מקרר קובייה / קוביה / מיני בר" not typed as a small fridge | 2 + 23 | CPU cooler → "קירור למעבד"; add "קוביה / מיני בר" to the small-fridge type (see `name_additions`) |
| שואב | "שואב אוויר" blowers and "שואב אוויר D" at ₪42–₪92 (not vacuum cleaners), car mini-vacuums | 22 in 5 stores | type "מפוח / מנפח", not "שואב" |
| מצלמה | laptop webcam boards "מצלמה למחשב נייד Lenovo ThinkPad … לוח מצלמה פנימית" at ₪29; "מצלמה המדמה מצלמת אבטחה" (dummy) | 3 + few | spare parts: "חלק חילוף למחשב נייד" |
| מסך | touch-screen replacements "מסך מגע ZY לאייפון 16 פרו מקס", green screen "מסך ירוק", projector screens; "מסך אינטרקום" | 156 "מסך מגע …" in 25 stores + 30 green / intercom | parts / photo gear: separate categories; title "מסך חלופי ל…" |
| טלפון | "טלפון סלולרי Samsung A56 שקוף Cover Original" (a case); phones sold with a free case in the title ("+כיסוי יוקרתי+מגן מסך") are fine, covers titled "טלפון" are not | 7 | rename covers to "כיסוי ל…" |
| טאבלט | LCD writing / drawing pads "טאבלט ציור וכתיבה 10"" (Velo) at ₪39–₪45; graphics tablets "טאבלט ציור" | 11 in 2 stores | toys / drawing: type "לוח כתיבה / טאבלט גרפי", not "טאבלט" |
| גריל | ventilation grilles "גריל אלומיניום 15/15 … רשת נגד חרקים" | 4 | hardware |
| כבל | electrical wire sold by the metre: "כבל פנדל", "כבל פיקוד 4 גידים", "כבל פלדה" at ₪1–₪4 | 113 in 22 stores | construction supplies out of "כבל"; keep USB / HDMI / charging cables |
| שעון | shabbat timers "שעון שבת", hourglass, socket timers | 28 in 10 stores | type "טיימר שבת" next to "שעון חכם" |
| קפה | coffee beans, capsules and instant coffee in an electronics catalogue | 166 in 12 stores | groceries out of electronics (or a food vertical) |
| מחולל | "מחולל קיטור" (steam generators of irons), "מחולל לחות" (humidity), rust-converter spray "מחולל החלודה" — no electric generator is titled "מחולל" | 19 | generators are titled "גנרטור" (66 rows); add the synonym in the engine |
| מדחס | fridge and wine-cabinet titles that mention "מדחס" as a feature (≈100 of 168 rows); real air compressors titled "מדחס אוויר / קומפרסור" are untyped | 168 | `air_compressor` added to `types_extra.json`; crawlers: do not put the compressor feature at the start of a fridge title |
| ספק | one type "ספק כוח" holds PC power supplies and DC / CCTV / phone adapters ("ספק כח 5V 0.6A לטלפוני Yealink") | 1,368 | split "ספק כוח למחשב" from "שנאי / מתאם AC-DC" |
| סוללה | 797 rows of laptop / camera / phone replacement batteries next to the 881 AA / AAA / coin cells | 797 | type "סוללה חלופית" so "סוללה" alone is a battery cell |
| שירותים | "החלפת מסך למחשב Yoga …" (₪1,239–₪1,300), "החלפת שקע", "החלפת פאנל", "השכרת מחשבים", "שירות התקנה" | 2,077 rows in 21 stores | repair / rental / installation listings are not products — drop from the feed or mark `service` |
| Latin-only titles | "Samsung Galaxy …", "Apple iPhone …", "iPad …", "Nintendo Switch OLED …" without the Hebrew noun; they get no type without the brand lines | 16,310 titles without Hebrew; 736 rows of the four lines above | add the Hebrew noun at crawl time ("טלפון סלולרי", "טאבלט", "קונסולה") |
| untyped | toys / collectibles ("בובת Funko", "בובת Labubu" 516), lighting ("גוף תאורה", "מנורת …"), bags ("תיק גב", "תיק צילום"), tools, home goods, shoes — out of this taxonomy | 59,186 rows | decide per category whether it belongs in the electronics catalogue; those that do need a type |
| בידורית, קטלן, סילונית, אוקסימטר | names in `types.json` that almost nobody writes in a title (< 25 title uses) | — | not a catalogue problem; the control ignores them |

Notes
* Many titles are "<brand> <model> <noun>" ("BOSCH Serie 2 BGC05AAA2 שואב אבק נגרר"): the engine must type by the noun anywhere in the title, not only at its start.
* Prices: the live site sorts a word like "תנור" cheapest-first, so every price that is wrong by a factor of ten reaches the top. Please check the heater rows above.
