# Lovable prompt — the /food page (paste as is)

Rebuild the results part of the "אוכל" page at `/food`. Hebrew, right-to-left, same look as the product search page. The server already decides the order, the totals and which card is the cheapest. **The page must not sort, add up, or decide anything by itself — it prints what it receives.**

## 1. The search lives in the address

- The page reads `?q=` from the address. If it is there on load, put it in the search box and search at once.
- On every search, update the address to `/food?q=<the text, URL-encoded>` (push a history entry), so a result can be shared, reloaded and reached with the browser's back button.

## 2. Request and response

`POST {API_BASE}/food/search` with JSON `{"q": "<text>", "limit": 30}`. It can take up to 10 seconds: show a loader "בודקים מחירים אצל המסעדות…".

Response: `{query, count, results[], notes[], live}`. Fields of each result used by the page:

`restaurant, city, other_city, lower_dish_price, dish, description, dish_price, fee_text, total, total_max, total_from, min_text, min_note, time, status_now, kosher_label, source_label, order_url, image, price_missing, cheapest, freshness`

Show `results` **in the order received**. Never re-sort.

## 3. The card

- **Photo — every card.** `image` on the card's leading side: square, 96px on mobile and 128px on desktop, rounded, `object-fit: cover`, `loading="lazy"`, `referrerpolicy="no-referrer"`, alt = dish name. Load it straight from the URL (do not copy or proxy the file). If `image` is null or fails to load, show a neutral plate icon on a light grey square — never a broken image, never an empty gap.
- **Title:** the dish name (`dish`), and under it the restaurant name. If `other_city` is true add a small grey tag "מ{city}" after the restaurant name.
- **Price — exactly one of these three:**
  - `total` is a number and `total_from` is false → big "₪{total} כולל משלוח".
  - `total` is a number and `total_from` is true → big "מ-₪{total} כולל משלוח", and under it small grey "עד ₪{total_max}, לפי המרחק".
  - `total` is null and `dish_price` is a number → big "₪{dish_price}" and under it small grey "+ דמי משלוח".
- **Delivery line:** print `fee_text` exactly as received ("משלוח 18 ₪", "משלוח 0–32 ₪", "משלוח מ-10 ₪", "משלוח חינם", "דמי משלוח: באתר ההזמנה"). **Never write "משלוח חינם" or "₪0" yourself** — only when `fee_text` is literally "משלוח חינם". Do not read any numeric fee field.
- **Cheaper dishes without a total:** when `lower_dish_price` is a number, show a small blue line on that card: "יש גם מנות מ-₪{lower_dish_price}, בלי סכום כולל (דמי משלוח לפי מרחק) — למטה". This tells the shopper that the first card is not the cheapest dish, only the cheapest known total.
- **Dish line:** "מנה ₪{dish_price}".
- **Minimum:** if `min_text` is not null show it as a small tag ("מינימום 60–100 ₪"). If `min_note` is not null show it as an orange line right under the price ("מתחת למינימום ההזמנה (₪60)").
- Small tags when present: `kosher_label`, `time`, and `status_now` in red (for example "המסעדה סגורה ותפתח ב-10:00").
- Small grey text: `freshness` as received ("נבדק לפני 3 דקות" or "עודכן ב-10.12.2026").
- Button "להזמנה ב{source_label}" opening `order_url` in a new tab. We never take the order ourselves.
- **"הכי זול" badge:** only on the card whose `cheapest` is true. Do not work out the cheapest card on the page.

## 4. Restaurants without a price

Results with `price_missing: true` always arrive last. Put them under a separate heading "מסעדות נוספות — בלי מחיר כרגע": smaller grey cards with the photo, the restaurant name, `fee_text` and the order button. No price, no badge, never among priced cards.

## 5. Notes, empty and error states

- Show every string of `notes[]`, as received, in a quiet info box above the results.
- `count == 0` → show the notes (they say why nothing was found) and three example chips that fill the box and search: "פיצה משפחתית בפתח תקווה", "המבורגר כשר בתל אביב", "שניצל בחיפה".
- Network error → "לא הצלחנו לחפש כרגע, נסו שוב".

No sponsored labels, no ads.
