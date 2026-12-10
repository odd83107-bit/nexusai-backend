# Lovable prompt — food search page (Hebrew, RTL)

Add a page "אוכל" at `/food` to the existing actolyx site. Hebrew, right-to-left, same look as the product search page.

**Search box:** one free-text field, placeholder "מה בא לך? למשל: פיצה משפחתית בפתח תקווה". Under it three example chips that fill the box: "המבורגר כשר בתל אביב", "סושי עד 80 שקל בפתח תקווה", "המבורגר בברגר קינג אשדוד".

**Request:** `POST {API_BASE}/food/search` with JSON `{"q": "<text>", "limit": 20}`.

**Response:** `{query, count, results[], notes[], live}`. Each result: `restaurant, address, dish (or null), description, dish_price (or null), delivery_fee (or null), total (or null), min_order, below_minimum, time, status_now, kosher (0/1/2/null), kosher_label, source_label, order_url, image (URL or null), price_missing, fee_text, delivery_fee_max, total_from, min_note, freshness`. The search is live and can take up to 8 seconds: show a loader "בודקים מחירים אצל המסעדות…".

**Result card (one per restaurant, in the order received — do not re-sort):**
- Delivery line: print `fee_text` exactly as received ("משלוח 18 ₪", "משלוח 12–18 ₪", "משלוח מ-10 ₪", "משלוח חינם", "דמי משלוח: באתר ההזמנה"). Never compute or print a delivery fee yourself and never print "חינם" unless `fee_text` says so.
- Total: when `total_from` is true the fee is a range, so print the range of the total: "₪{total}–₪{total_max} כולל משלוח" (for example "₪35–₪67 כולל משלוח") — never the low number alone, and no "הכי זול" badge on such a card unless it is first in the list. When `other_city` is true add a small grey tag "מ{city}" next to the restaurant name (the restaurant sits in a neighbouring town). When `total` is null but `dish_price` exists print "₪60 + דמי משלוח" — not "כולל משלוח".
- When `min_note` is not null show it as an orange line on the card ("מינימום הזמנה 50 ₪") right under the price, so a ₪21 dish is not read as a ₪21 order.
- Photo: `image` on the card's leading side, square, 96px on mobile / 128px on desktop, rounded, `object-fit: cover`, `loading="lazy"`, alt = dish name. It is the dish photo when the source has one, otherwise the restaurant's photo or logo. Load it straight from the URL (hot-link; never copy or proxy the file). When `image` is null or fails to load show a neutral plate icon on a light grey square — never a broken image.
- Results with `price_missing: true` always arrive last. Put them under a separate heading "מסעדות נוספות — בלי מחיר כרגע", as smaller grey cards with the restaurant photo, "משלוח ₪{delivery_fee}" and the order button. Never show them among priced cards and never give them the "הכי זול" badge.
- Big: `total` as "₪72 כולל משלוח". If `total` is null but `dish_price` exists show "₪60" with a grey tag "דמי משלוח לא ידועים". If `dish_price` is null (menu not checked) show no price, only "משלוח ₪{delivery_fee}" and the text "מחיר המנה באתר המסעדה" — a smaller, quieter card.
- Small grey text: the `freshness` string as is ("נבדק לפני 3 דקות" or "עודכן ב-10.12.2026"); nothing when null.
- Line: dish name · "מנה ₪{dish_price} + משלוח ₪{delivery_fee}" (write "משלוח חינם" when 0).
- Restaurant name, address, and small tags: `kosher_label` if present; "מינימום ₪{min_order}" if present, in orange when `below_minimum`; `time` if present; `status_now` in red if present (for example "המסעדה סגורה ותפתח ב-10:00").
- Button "להזמנה ב{source_label}" opening `order_url` in a new tab. We never take the order ourselves.
- The first card gets a badge "הכי זול" only when its `total` is not null.

**Notes:** show every string of `notes[]` in a quiet info box above the results, as is. They tell the shopper when a city or address is needed.

**Empty and error states:** `count == 0` → show the notes and the example chips. Network error → "לא הצלחנו לחפש כרגע, נסו שוב".

No sponsored labels, no ads, no ranking changes on the client.
