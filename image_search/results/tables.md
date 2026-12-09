## אמת מידה (ground truth)

שאילתות: 100 · קודי יצרן משותפים: 49 · זוגות בין חנויות: 52 · מוצרים בגלריה: 36336

| סוג | שאילתות |
|---|---|
| נעליים | 91 |
| ביגוד | 8 |
| אחר (תיקים, אביזרים, ציוד) | 1 |

| חנות | שאילתות |
|---|---|
| megasport | 24 |
| crocs | 22 |
| weshoes | 22 |
| skechers | 17 |
| footlocker | 13 |
| sneakersonline | 1 |
| underarmour | 1 |

| מותג | שאילתות |
|---|---|
| crocs | 44 |
| skechers | 36 |
| adidas | 12 |
| nike | 6 |
| under armour | 2 |

## דיוק לפי מודל (תמונת חנות א' → אותו פריט בחנות ב')

### הכול

| מודל | שאילתות | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | כשהצילום שונה (מספר: ראשון) | ראשון = אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|---|
| siglip2-b16 | 100 | 88.0% | 80.2%–93.0% | 95.0% | 97.0% | 36: 66.7% | 2.0% |

### נעליים

| מודל | שאילתות | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | כשהצילום שונה (מספר: ראשון) | ראשון = אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|---|
| siglip2-b16 | 91 | 92.3% | 85.0%–96.2% | 97.8% | 97.8% | 31: 77.4% | 2.2% |

### ביגוד

| מודל | שאילתות | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | כשהצילום שונה (מספר: ראשון) | ראשון = אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|---|
| siglip2-b16 | 8 | 37.5% | 13.7%–69.4% | 62.5% | 87.5% | 5: 0.0% | 0.0% |

### אחר (תיקים, אביזרים, ציוד)

| מודל | שאילתות | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | כשהצילום שונה (מספר: ראשון) | ראשון = אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|---|
| siglip2-b16 | 1 | 100.0% | 20.7%–100.0% | 100.0% | 100.0% | 0: — | 0.0% |

## מהירות וזיכרון (נמדד על שרת ההרצה של GitHub)

| מודל | משפחה | רישיון | ממדים | פרמטרים (מיליונים) | שניות לתמונה, 2 ליבות | שניות לתמונה, ליבה 1 | זיכרון אחרי טעינה (MB) | שיא זיכרון (MB) |
|---|---|---|---|---|---|---|---|---|
| siglip2-b16 | SigLIP 2 (Google), base | apache-2.0 | 768 | 92.9 | 0.1414 | 0.2284 | 1055 | 3562 |

מעבדים: Intel(R) Xeon(R) 6975P-C

## דחיסה: גודל ל-400,000 מוצרים ומחיר בדיוק (ראשון / ב-10 הראשונים, כל השאילתות)

| מודל | דחיסה | בתים למוצר | MB ל-400 אלף | ראשון | ב-10 | ראשון נעליים | ראשון ביגוד |
|---|---|---|---|---|---|---|---|
| siglip2-b16 | float32 | 3072 | 1171.9 | 88.0% | 97.0% | 92.3% | 37.5% |
| siglip2-b16 | float16 | 1536 | 585.9 | 88.0% | 97.0% | 92.3% | 37.5% |
| siglip2-b16 | int8 | 768 | 293.0 | 87.0% | 97.0% | 91.2% | 37.5% |
| siglip2-b16 | pca256-float16 | 512 | 195.3 | 87.0% | 97.0% | 91.2% | 37.5% |
| siglip2-b16 | pca256-int8 | 256 | 97.7 | 87.0% | 97.0% | 91.2% | 37.5% |
| siglip2-b16 | pca128-float16 | 256 | 97.7 | 88.0% | 97.0% | 92.3% | 37.5% |
| siglip2-b16 | pca128-int8 | 128 | 48.8 | 88.0% | 97.0% | 92.3% | 37.5% |
| siglip2-b16 | pca64-float16 | 128 | 48.8 | 88.0% | 96.0% | 92.3% | 37.5% |
| siglip2-b16 | pca64-int8 | 64 | 24.4 | 88.0% | 96.0% | 92.3% | 37.5% |

## מה מעלה דיוק (שני המודלים הטובים)

### siglip2-b16

| ניסוי | שאילתות | ראשון | ב-3 | ב-10 | נעליים (מספר: ראשון) | ביגוד (מספר: ראשון) |
|---|---|---|---|---|---|---|
| baseline | 100 | 88.0% | 95.0% | 97.0% | 91: 92.3% | 8: 37.5% |
| kind_recognised | 100 | 88.0% | 94.0% | 96.0% | 91: 93.4% | 8: 25.0% |
| kind_from_catalogue | 100 | 87.0% | 93.0% | 95.0% | 91: 93.4% | 8: 25.0% |
| kind_and_gender_from_catalogue | 100 | 88.0% | 93.0% | 95.0% | 91: 94.5% | 8: 25.0% |
| brand_known | 100 | 90.0% | 95.0% | 97.0% | 91: 92.3% | 8: 62.5% |
| colour_known | 100 | 88.0% | 95.0% | 98.0% | 91: 92.3% | 8: 37.5% |
| brand_and_colour_known | 100 | 90.0% | 96.0% | 98.0% | 91: 92.3% | 8: 62.5% |
| crop_query_and_gallery | 100 | 89.0% | 96.0% | 96.0% | 91: 91.2% | 8: 62.5% |
| crop_query_only | 100 | 85.0% | 90.0% | 95.0% | 91: 86.8% | 8: 62.5% |
| several_images_per_product | 100 | 89.0% | 96.0% | 98.0% | 91: 92.3% | 8: 50.0% |

זיהוי סוג המוצר לפי השכנים הקרובים: 99.0% · {"products_with_extra_images": 433, "extra_images": 1615}

## סף "זה הדגם"

### siglip2-b16 · one_image · חיוביות 100 · שליליות 3000

| סוג | יעד | כלל | התקבלו (חצי הבדיקה) | צדק | טווח 95% | כיסוי מההתאמות האמיתיות | טעויות: צבע אחר / פריט אחר | בלי מק"ט (לא נשפט) |
|---|---|---|---|---|---|---|---|---|
| הכול | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| הכול | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| נעליים | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| נעליים | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| ביגוד | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| ביגוד | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| אחר (תיקים, אביזרים, ציוד) | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| אחר (תיקים, אביזרים, ציוד) | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |

| ציון (מ-) | תוצאות | אותו פריט | אותו דגם (כל צבע) | אותו מותג וסוג | בלי מק"ט |
|---|---|---|---|---|---|
| 1.00 | 73 | 26.0% | 26.0% | 100.0% | 1.4% |
| 0.95 | 2416 | 3.2% | 26.7% | 94.4% | 11.3% |
| 0.90 | 5328 | 0.1% | 17.1% | 91.0% | 12.5% |
| 0.85 | 2660 | 0.0% | 9.7% | 80.0% | 17.9% |
| 0.80 | 1439 | 0.0% | 4.0% | 71.2% | 23.8% |
| 0.75 | 421 | 0.0% | 4.5% | 60.6% | 29.0% |
| 0.70 | 59 | 0.0% | 1.7% | 57.6% | 35.6% |

### siglip2-b16 · several_images · חיוביות 100 · שליליות 3000

| סוג | יעד | כלל | התקבלו (חצי הבדיקה) | צדק | טווח 95% | כיסוי מההתאמות האמיתיות | טעויות: צבע אחר / פריט אחר | בלי מק"ט (לא נשפט) |
|---|---|---|---|---|---|---|---|---|
| הכול | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| הכול | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| נעליים | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| נעליים | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| ביגוד | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| ביגוד | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| אחר (תיקים, אביזרים, ציוד) | 0.95 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |
| אחר (תיקים, אביזרים, ציוד) | 0.98 | אין מספיק נתונים / אין סף |  |  |  |  |  |  |

| ציון (מ-) | תוצאות | אותו פריט | אותו דגם (כל צבע) | אותו מותג וסוג | בלי מק"ט |
|---|---|---|---|---|---|
| 1.00 | 73 | 26.0% | 26.0% | 100.0% | 1.4% |
| 0.95 | 2445 | 3.2% | 26.7% | 94.5% | 11.1% |
| 0.90 | 5341 | 0.1% | 17.1% | 91.1% | 12.3% |
| 0.85 | 2630 | 0.0% | 9.6% | 79.8% | 17.9% |
| 0.80 | 1432 | 0.0% | 4.0% | 70.9% | 23.7% |
| 0.75 | 416 | 0.0% | 4.6% | 60.6% | 28.4% |
| 0.70 | 59 | 0.0% | 1.7% | 59.3% | 33.9% |

## תמונות שאינן תמונת החנות הראשית

### siglip2-b16 · 1615 תמונות, מהן 349 עם רקע אמיתי

| תמונה | קבוצה | מה נחשב נכון | סוג | שאילתות | ראשון | טווח 95% | ב-3 | ב-10 |
|---|---|---|---|---|---|---|---|---|
| full_image | all_other_images | other_store | הכול | 1615 | 54.0% | 51.6%–56.4% | 70.1% | 80.3% |
| full_image | all_other_images | other_store | נעליים | 1462 | 56.6% | 54.1%–59.2% | 73.0% | 83.1% |
| full_image | all_other_images | other_store | ביגוד | 149 | 28.9% | 22.2%–36.6% | 41.6% | 53.0% |
| full_image | all_other_images | any_store | הכול | 1615 | 61.7% | 59.3%–64.1% | 77.3% | 86.1% |
| full_image | all_other_images | any_store | נעליים | 1462 | 62.6% | 60.1%–65.0% | 78.2% | 86.5% |
| full_image | all_other_images | any_store | ביגוד | 149 | 54.4% | 46.4%–62.2% | 69.8% | 81.9% |
| full_image | scene_background | other_store | הכול | 349 | 37.0% | 32.1%–42.1% | 52.4% | 67.3% |
| full_image | scene_background | other_store | נעליים | 201 | 42.8% | 36.1%–49.7% | 60.2% | 77.1% |
| full_image | scene_background | other_store | ביגוד | 144 | 29.2% | 22.4%–37.1% | 41.7% | 53.5% |
| full_image | scene_background | any_store | הכול | 349 | 55.0% | 49.8%–60.2% | 71.6% | 83.4% |
| full_image | scene_background | any_store | נעליים | 201 | 55.7% | 48.8%–62.4% | 73.1% | 83.6% |
| full_image | scene_background | any_store | ביגוד | 144 | 54.9% | 46.7%–62.8% | 70.1% | 82.6% |
| full_image | plain_background | other_store | הכול | 1266 | 58.7% | 56.0%–61.4% | 75.0% | 83.9% |
| full_image | plain_background | other_store | נעליים | 1261 | 58.8% | 56.1%–61.5% | 75.1% | 84.1% |
| full_image | plain_background | other_store | ביגוד | 5 | 20.0% | 3.6%–62.4% | 40.0% | 40.0% |
| full_image | plain_background | any_store | הכול | 1266 | 63.6% | 60.9%–66.2% | 78.9% | 86.8% |
| full_image | plain_background | any_store | נעליים | 1261 | 63.7% | 61.0%–66.3% | 79.0% | 86.9% |
| full_image | plain_background | any_store | ביגוד | 5 | 40.0% | 11.8%–76.9% | 60.0% | 60.0% |
| cropped_query | all_other_images | other_store | הכול | 1615 | 52.6% | 50.1%–55.0% | 66.6% | 79.6% |
| cropped_query | all_other_images | other_store | נעליים | 1462 | 54.9% | 52.4%–57.5% | 69.4% | 82.3% |
| cropped_query | all_other_images | other_store | ביגוד | 149 | 30.2% | 23.4%–38.0% | 40.3% | 54.4% |
| cropped_query | all_other_images | any_store | הכול | 1615 | 58.7% | 56.3%–61.1% | 72.4% | 85.0% |
| cropped_query | all_other_images | any_store | נעליים | 1462 | 59.7% | 57.2%–62.2% | 73.3% | 85.5% |
| cropped_query | all_other_images | any_store | ביגוד | 149 | 49.7% | 41.7%–57.6% | 63.8% | 79.2% |
| cropped_query | scene_background | other_store | הכול | 349 | 36.7% | 31.8%–41.9% | 49.0% | 66.8% |
| cropped_query | scene_background | other_store | נעליים | 201 | 40.8% | 34.2%–47.7% | 54.2% | 75.1% |
| cropped_query | scene_background | other_store | ביגוד | 144 | 31.2% | 24.2%–39.2% | 41.7% | 55.6% |
| cropped_query | scene_background | any_store | הכול | 349 | 49.6% | 44.4%–54.8% | 65.9% | 82.0% |
| cropped_query | scene_background | any_store | נעליים | 201 | 49.8% | 42.9%–56.6% | 67.2% | 83.6% |
| cropped_query | scene_background | any_store | ביגוד | 144 | 50.0% | 41.9%–58.1% | 64.6% | 79.2% |
| cropped_query | plain_background | other_store | הכול | 1266 | 57.0% | 54.2%–59.7% | 71.5% | 83.2% |
| cropped_query | plain_background | other_store | נעליים | 1261 | 57.2% | 54.4%–59.9% | 71.8% | 83.4% |
| cropped_query | plain_background | other_store | ביגוד | 5 | 0.0% | 0.0%–43.4% | 0.0% | 20.0% |
| cropped_query | plain_background | any_store | הכול | 1266 | 61.2% | 58.5%–63.9% | 74.2% | 85.8% |
| cropped_query | plain_background | any_store | נעליים | 1261 | 61.3% | 58.6%–64.0% | 74.3% | 85.8% |
| cropped_query | plain_background | any_store | ביגוד | 5 | 40.0% | 11.8%–76.9% | 40.0% | 80.0% |
| full_image | sixty | other_store | הכול | 60 | 31.7% | 21.3%–44.2% | 48.3% | 58.3% |
| full_image | sixty | other_store | נעליים | 32 | 28.1% | 15.6%–45.4% | 50.0% | 65.6% |
| full_image | sixty | other_store | ביגוד | 26 | 34.6% | 19.4%–53.8% | 46.2% | 50.0% |
| full_image | sixty | any_store | הכול | 60 | 53.3% | 40.9%–65.4% | 68.3% | 83.3% |
| full_image | sixty | any_store | נעליים | 32 | 43.8% | 28.2%–60.7% | 68.8% | 81.2% |
| full_image | sixty | any_store | ביגוד | 26 | 65.4% | 46.2%–80.6% | 69.2% | 84.6% |

## עשרים שאילתות לדוגמה

1. שאילתה: [מגה ספורט: נעלי ספורט GLIDE-STEP FLOW - ילדות](https://www.megasport.co.il/products/sk303677llgy) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK303677LLGY_1.png?v=1788335193) · מק"ט `skechers:303677L-LGY` · הפריט הנכון הגיע למקום 1 (ציון 0.984): [סקצ'רס: נעלי ספורט סקוץ' / Glide-Step Flow](https://www.skechers.co.il/products/303677llgy)
   - 1) 0.984 · ✓ אותו פריט · [סקצ'רס: נעלי ספורט סקוץ' / Glide-Step Flow](https://www.skechers.co.il/products/303677llgy)
   - 2) 0.947 · ✗ פריט אחר · [סקצ'רס: נעלי ספורט סקוץ' / Glide-Step Flow](https://www.skechers.co.il/products/404172lltgy)
   - 3) 0.946 · ✗ פריט אחר · [פוט לוקר: Glide-Step Flow סניקרס](https://footlocker.co.il/products/f355960002)
2. שאילתה: [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-15) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/10001-86A-1.jpg?v=1787844005) · מק"ט `crocs:10001-86A` · הפריט הנכון הגיע למקום 1 (ציון 1.0): [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-8)
   - 1) 1.0 · ✓ אותו פריט · [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-8)
   - 2) 0.973 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע גויאבה](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-7)
   - 3) 0.973 · ≈ אותו דגם, צבע אחר · [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע גויאבה](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-14)
3. שאילתה: [פוט לוקר: Runfalcon 6 נעלי ריצה](https://footlocker.co.il/products/f342650012) · [תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/KI1780_1_FOOTWEAR_Photography_SideLateralCenterView_white.jpg?v=1785657124) · מק"ט `adidas:KI1780` · הפריט הנכון הגיע למקום 1 (ציון 0.986): [מגה ספורט: נעלי ספורט RUNFALCON 6 - תינוקות בנות](https://www.megasport.co.il/products/adki1780)
   - 1) 0.986 · ✓ אותו פריט · [מגה ספורט: נעלי ספורט RUNFALCON 6 - תינוקות בנות](https://www.megasport.co.il/products/adki1780)
   - 2) 0.951 · ✗ פריט אחר · [מגה ספורט: נעלי ספורט RUNFALCON 5 - תינוקות](https://www.megasport.co.il/products/adjp9407)
   - 3) 0.95 · ? בלי מק"ט יצרן · [פוט לוקר: RUNFALCON 6 נעלי ריצה](https://footlocker.co.il/products/f342630012)
4. שאילתה: [מגה ספורט: נעלי סניקרס - נשים](https://www.megasport.co.il/products/sk73667nyel) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK73667NYEL_1_2.png?v=1755650200) · מק"ט `skechers:73667N-YEL` · הפריט הנכון הגיע למקום 1 (ציון 0.962): [סקצ'רס: סניקרס / Uno - Night Shades](https://www.skechers.co.il/products/73667nyel)
   - 1) 0.962 · ✓ אותו פריט · [סקצ'רס: סניקרס / Uno - Night Shades](https://www.skechers.co.il/products/73667nyel)
   - 2) 0.927 · ≈ אותו דגם, צבע אחר · [סקצ'רס: סניקרס / Uno - Night Shades](https://www.skechers.co.il/products/73667norg)
   - 3) 0.916 · ✗ פריט אחר · [סקצ'רס: סניקרס נשים / Uno Bright Air](https://www.skechers.co.il/products/177125yel)
5. שאילתה: [WeShoes: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://weshoes.co.il/products/crocs-swiftwater-sandal-kpkpym-lnshym-qrvqs-rtsv-vt-5) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/203998-462-1_73405160-adc4-4529-85b0-4f6ecae9ee59.jpg?v=1747894555) · מק"ט `crocs:203998-462` · הפריט הנכון הגיע למקום 1 (ציון 0.998): [קרוקס: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://crocs.co.il/products/crocs-swiftwater-sandal-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A8%D7%A6%D7%95%D7%A2%D7%95%D7%AA)
   - 1) 0.998 · ✓ אותו פריט · [קרוקס: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://crocs.co.il/products/crocs-swiftwater-sandal-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A8%D7%A6%D7%95%D7%A2%D7%95%D7%AA)
   - 2) 0.943 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע אפור בהיר](https://crocs.co.il/products/crocs-swiftwater-sandal-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A8%D7%A6%D7%95%D7%A2%D7%95%D7%AA-%D7%91%D7%A6%D7%91%D7%A2-%D7%90%D7%A4%D7%95%D7%A8-%D7%91%D7%94%D7%99%D7%A8)
   - 3) 0.935 · ? בלי מק"ט יצרן · [המשביר 365: סנדלי סוויפטווטר לנשים Swiftwater Sandal / קרוקס](https://365mashbir.co.il/products/crocs-swiftwater-sandal-%D7%95%D7%A2%D7%95%D7%AA)
6. שאילתה: [פוט לוקר: HYPERBOOST RUN נעלי ריצה](https://footlocker.co.il/products/f342300031) · [תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/HQ9505_1_FOOTWEAR_Photography_SideLateralCenterView_white.jpg?v=1787136259) · מק"ט `adidas:HQ9505` · הפריט הנכון הגיע למקום 1 (ציון 0.984): [מגה ספורט: נעלי ריצה מקצועיות HYPERBOOST RUN - נשים](https://www.megasport.co.il/products/adhq9505)
   - 1) 0.984 · ✓ אותו פריט · [מגה ספורט: נעלי ריצה מקצועיות HYPERBOOST RUN - נשים](https://www.megasport.co.il/products/adhq9505)
   - 2) 0.97 · ? בלי מק"ט יצרן · [פוט לוקר: HYPERBOOST RUN נעלי ריצה](https://footlocker.co.il/products/f342290016)
   - 3) 0.954 · ≈ אותו דגם, צבע אחר · [מגה ספורט: נעלי ריצה מקצועיות HYPERBOOST RUN - נשים](https://www.megasport.co.il/products/adhq7714)
7. שאילתה: [WeShoes: Crocs Siren Studded Clog - כפכפי פלטפורמה סיירן קרוקס בעיטור ניטים לנש](https://weshoes.co.il/products/209017-001) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/209017-001-1.jpg?v=1784639748) · מק"ט `crocs:209017-001` · הפריט הנכון הגיע למקום 1 (ציון 1.0): [קרוקס: Crocs Siren Studded Clog - כפכפי פלטפורמה סיירן קרוקס בעיטור ניטים לנש](https://crocs.co.il/products/209017-001)
   - 1) 1.0 · ✓ אותו פריט · [קרוקס: Crocs Siren Studded Clog - כפכפי פלטפורמה סיירן קרוקס בעיטור ניטים לנש](https://crocs.co.il/products/209017-001)
   - 2) 0.915 · ✗ פריט אחר · [WeShoes: Crocs Siren Clog - כפכפי קרוקס פלטפורמה בצבע סגול איריס כהה](https://weshoes.co.il/products/crocs-siren-clog-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A4%D7%9C%D7%98%D7%A4%D7%95%D7%A8%D7%9E%D7%94)
   - 3) 0.906 · ✗ פריט אחר · [קרוקס: Crocs Classic Stacked Clog - כפכפי פלטפורמה קרוקס לנשים בצבע שחור/שחור](https://crocs.co.il/products/211355-060)
8. שאילתה: [מגה ספורט: נעלי ספורט SKECHERS METEOR-LIGHTS - תינוקות](https://www.megasport.co.il/products/sk403848nslbk) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK403848NSLBK_1.jpg?v=1756646073) · מק"ט `skechers:403848N-SLBK` · הפריט הנכון הגיע למקום 1 (ציון 0.993): [סקצ'רס: סניקרס סליפ-אין עם אורות לתינוקות / Meteor-Lights Brisk-Beams](https://www.skechers.co.il/products/403848nslbk)
   - 1) 0.993 · ✓ אותו פריט · [סקצ'רס: סניקרס סליפ-אין עם אורות לתינוקות / Meteor-Lights Brisk-Beams](https://www.skechers.co.il/products/403848nslbk)
   - 2) 0.964 · ✗ פריט אחר · [סקצ'רס: סניקרס סליפ-אין עם אורות לילדים / Meteor-Lights Brisk-Beams](https://www.skechers.co.il/products/403848lslbk)
   - 3) 0.932 · ≈ אותו דגם, צבע אחר · [סקצ'רס: סניקרס סליפ-אין עם אורות לתינוקות / Meteor-Lights Brisk-Beams](https://www.skechers.co.il/products/403848nnvbk)
9. שאילתה: [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK221262BKGY_1.png?v=1788959058) · מק"ט `skechers:221262B-KGY` · הפריט הנכון הגיע למקום 2 (ציון 0.976): [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy)
   - 1) 0.988 · ✗ פריט אחר · [מגה ספורט: נעלי ריצה CONSISTENT 3 - נשים](https://www.megasport.co.il/products/sk129052blk)
   - 2) 0.976 · ✓ אותו פריט · [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy)
   - 3) 0.972 · ✗ פריט אחר · [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/129052blk)
10. שאילתה: [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/M2001BLK.jpg?v=1777904740) · מק"ט `skechers:2001B-LK` · הפריט הנכון הגיע למקום 4 (ציון 0.935): [מגה ספורט: מכנס ספורט קצרים עם טייץ - גברים](https://www.megasport.co.il/products/skm2001blk)
   - 1) 0.949 · ✗ פריט אחר · [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001nvy)
   - 2) 0.944 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס קצר עם לוגו](https://www.skechers.co.il/products/m266blk)
   - 3) 0.938 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס GO STRETCH קצר](https://www.skechers.co.il/products/sh2blk)
11. שאילתה: [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-8) · [תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/10001-86A-1.jpg?v=1787750507) · מק"ט `crocs:10001-86A` · הפריט הנכון הגיע למקום 1 (ציון 1.0): [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-15)
   - 1) 1.0 · ✓ אותו פריט · [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע אבן שמש](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-15)
   - 2) 0.973 · ≈ אותו דגם, צבע אחר · [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע גויאבה](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-14)
   - 3) 0.973 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע גויאבה](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-7)
12. שאילתה: [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע ירוק פונד](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%99%D7%A8%D7%95%D7%A7-%D7%A4%D7%95%D7%A0%D7%93) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/10001-3YO-1.jpg?v=1787843930) · מק"ט `crocs:10001-3YO` · הפריט הנכון הגיע למקום 1 (ציון 1.0): [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע ירוק פונד](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%99%D7%A8%D7%95%D7%A7-%D7%A4%D7%95%D7%A0%D7%93)
   - 1) 1.0 · ✓ אותו פריט · [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע ירוק פונד](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%99%D7%A8%D7%95%D7%A7-%D7%A4%D7%95%D7%A0%D7%93)
   - 2) 0.982 · ✗ פריט אחר · [קרוקס: Crocs Classic Clog T - כפכפי קרוקס קלאסיים מידות קטנות לילדים בצבע אפו](https://crocs.co.il/products/crocs-classic-clog-t-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%9E%D7%99%D7%93%D7%95%D7%AA-%D7%A7%D7%98%D7%A0%D7%95%D7%AA-%D7%9C%D7%99%D7%9C%D7%93%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%90%D7%A4%D7%95%D7%A8-%D7%9E%D7%9C%D7%98)
   - 3) 0.982 · ✗ פריט אחר · [קרוקס: Crocs Classic Clog K - כפכפי קרוקס קלאסיים לילדים בצבע אפור מלט](https://crocs.co.il/products/crocs-classic-clog-k-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%9C%D7%99%D7%9C%D7%93%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%90%D7%A4%D7%95%D7%A8-%D7%9E%D7%9C%D7%98)
13. שאילתה: [מגה ספורט: נעלי ספורט GO RUN 400 V2 - ילדים](https://www.megasport.co.il/products/sk405090lgybk) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/27_3fe3fb7b-a5d4-49d3-bbeb-f50816bd217b.png?v=1787838574) · מק"ט `skechers:405090L-GYBK` · הפריט הנכון הגיע למקום 1 (ציון 0.989): [סקצ'רס: נעלי ספורט סקוץ' / GOrun 400 V.2](https://www.skechers.co.il/products/405090lgybk)
   - 1) 0.989 · ✓ אותו פריט · [סקצ'רס: נעלי ספורט סקוץ' / GOrun 400 V.2](https://www.skechers.co.il/products/405090lgybk)
   - 2) 0.954 · ✗ פריט אחר · [סקצ'רס: נעלי ספורט סקוץ' / GORUN 400 V2 - Quanta-Stride](https://www.skechers.co.il/products/405084lblk)
   - 3) 0.953 · ✗ פריט אחר · [מגה ספורט: נעלי ספורט GORUN 400 V2 - ילדים](https://www.megasport.co.il/products/sk403899lccbk)
14. שאילתה: [מגה ספורט: נעלי ספורט DURAMO SL2 - תינוקות](https://www.megasport.co.il/products/adki3282) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/adki3282_1.png?v=1776770831) · מק"ט `adidas:KI3282` · הפריט הנכון הגיע למקום 1 (ציון 0.985): [פוט לוקר: DURAMO נעלי ריצה](https://footlocker.co.il/products/f321850013)
   - 1) 0.985 · ✓ אותו פריט · [פוט לוקר: DURAMO נעלי ריצה](https://footlocker.co.il/products/f321850013)
   - 2) 0.952 · ✗ פריט אחר · [מגה ספורט: נעלי ספורט RUNFALCON 6 - תינוקות בנות](https://www.megasport.co.il/products/adki1780)
   - 3) 0.942 · ✗ פריט אחר · [פוט לוקר: DURAMO נעלי ריצה](https://footlocker.co.il/products/f321860013)
15. שאילתה: [סקצ'רס: סניקרס סליפ-אין / BOBS B Flex - Linear Force](https://www.skechers.co.il/products/117391wht) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/117391W_WHT_HERO_LG_large_59f9a447-ee5d-4c54-b334-8d70d2dc9859.jpg?v=1796720175) · מק"ט `skechers:117391W-HT` · הפריט הנכון הגיע למקום 1 (ציון 0.981): [מגה ספורט: נעלי סניקרס SLIP-INS - נשים](https://www.megasport.co.il/products/sk117391wht)
   - 1) 0.981 · ✓ אותו פריט · [מגה ספורט: נעלי סניקרס SLIP-INS - נשים](https://www.megasport.co.il/products/sk117391wht)
   - 2) 0.939 · ✗ פריט אחר · [סקצ'רס: סניקרס סליפ-אין / BOBS B Flex - Linear Force](https://www.skechers.co.il/products/117391blk)
   - 3) 0.936 · ✗ פריט אחר · [סקצ'רס: סניקרס סליפ-אין / BOBS B Flex - Linear Force](https://www.skechers.co.il/products/117391bbk)
16. שאילתה: [מגה ספורט: נעלי ריצה GLIDE-STEP PRO - נשים](https://www.megasport.co.il/products/sk150428ltgy) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/sk150428ltgy_1.png?v=1773648174) · מק"ט `skechers:150428L-TGY` · הפריט הנכון הגיע למקום 1 (ציון 0.981): [סקצ'רס: נעלי ספורט סליפ-אין / Glide-Step Pro - Pure Motion](https://www.skechers.co.il/products/150428ltgy)
   - 1) 0.981 · ✓ אותו פריט · [סקצ'רס: נעלי ספורט סליפ-אין / Glide-Step Pro - Pure Motion](https://www.skechers.co.il/products/150428ltgy)
   - 2) 0.956 · ✗ פריט אחר · [סקצ'רס: נעלי ספורט סליפ-אין / Slip-ins: Glide-Step Pro](https://www.skechers.co.il/products/150420tpmt)
   - 3) 0.951 · ✗ פריט אחר · [סקצ'רס: נעלי ספורט סליפ-אין / Arch Fit Glide-Step Pro](https://www.skechers.co.il/products/150730lbmt)
17. שאילתה: [סקצ'רס: סניקרס סקוץ תינוקות / SELECTORS - Reset Achieved](https://www.skechers.co.il/products/303573nblk) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/303573N_BLK_HERO_LG_large_5db17eca-66ed-4350-b6a2-2b2caf16fa84.jpg?v=1754826638) · מק"ט `skechers:303573N-BLK` · הפריט הנכון הגיע למקום 1 (ציון 0.987): [מגה ספורט: נעלי ספורט SELECTORS - תינוקות](https://www.megasport.co.il/products/sk303573nblk)
   - 1) 0.987 · ✓ אותו פריט · [מגה ספורט: נעלי ספורט SELECTORS - תינוקות](https://www.megasport.co.il/products/sk303573nblk)
   - 2) 0.947 · ✗ פריט אחר · [סקצ'רס: סניקרס סקוץ' / Selectors - Reset Achieved](https://www.skechers.co.il/products/403615lbkrd)
   - 3) 0.944 · ≈ אותו דגם, צבע אחר · [מגה ספורט: נעלי ספורט SELECTORS תינוקות](https://www.megasport.co.il/products/sk303573nlav)
18. שאילתה: [WeShoes: Crocs Getaway Patent Strappy - כפכפי קרוקס לנשים בצבע שחור](https://weshoes.co.il/products/211296-001) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/211296-001-1.jpg?v=1744827339) · מק"ט `crocs:211296-001` · הפריט הנכון הגיע למקום 1 (ציון 1.0): [קרוקס: Crocs Getaway Patent Strappy - כפכפי קרוקס לנשים בצבע שחור](https://crocs.co.il/products/211296-001)
   - 1) 1.0 · ✓ אותו פריט · [קרוקס: Crocs Getaway Patent Strappy - כפכפי קרוקס לנשים בצבע שחור](https://crocs.co.il/products/211296-001)
   - 2) 0.883 · ? בלי מק"ט יצרן · [WeShoes: Seventy Nine - כפכפי פלטפורמה איילין סבנטי ניין לנשים בצבע שחור](https://weshoes.co.il/products/seventy-nine-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A4%D7%9C%D7%98%D7%A4%D7%95%D7%A8%D7%9E%D7%94-%D7%90%D7%99%D7%99%D7%9C%D7%99%D7%9F-%D7%A1%D7%91%D7%A0%D7%98%D7%99-%D7%A0%D7%99%D7%99%D7%9F-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D)
   - 3) 0.866 · ✗ פריט אחר · [קרוקס: Crocs Brooklyn Buckle Low Low - כפכפי קרוקס ברוקלין לנשים בצבע שחור](https://crocs.co.il/products/211215-001)
19. שאילתה: [פוט לוקר: Lite Pro סניקרס](https://footlocker.co.il/products/f352150002) · [תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/TRIUMPH23-2026-07-12T155529.184.jpg?v=1783860945) · מק"ט `skechers:404015L-BLK` · הפריט הנכון הגיע למקום 1 (ציון 0.991): [סקצ'רס: סניקרס סקוץ' / Sketch-Lite Pro - Sprint Surge](https://www.skechers.co.il/products/404015lblk)
   - 1) 0.991 · ✓ אותו פריט · [סקצ'רס: סניקרס סקוץ' / Sketch-Lite Pro - Sprint Surge](https://www.skechers.co.il/products/404015lblk)
   - 2) 0.981 · ✓ אותו פריט · [מגה ספורט: נעלי ספורט SKECH-LITE PRO - ילדים](https://www.megasport.co.il/products/sk404015lblk)
   - 3) 0.951 · ≈ אותו דגם, צבע אחר · [פוט לוקר: Lite Pro Sprint Surge סניקרס](https://footlocker.co.il/products/f352160003)
20. שאילתה: [קרוקס: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://crocs.co.il/products/crocs-swiftwater-sandal-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A8%D7%A6%D7%95%D7%A2%D7%95%D7%AA) · [תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/203998-462-1.jpg?v=1796116829) · מק"ט `crocs:203998-462` · הפריט הנכון הגיע למקום 1 (ציון 0.998): [WeShoes: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://weshoes.co.il/products/crocs-swiftwater-sandal-kpkpym-lnshym-qrvqs-rtsv-vt-5)
   - 1) 0.998 · ✓ אותו פריט · [WeShoes: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע כחול נייבי/לב](https://weshoes.co.il/products/crocs-swiftwater-sandal-kpkpym-lnshym-qrvqs-rtsv-vt-5)
   - 2) 0.94 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Swiftwater Sandal - כפכפים לנשים קרוקס רצועות בצבע אפור בהיר](https://crocs.co.il/products/crocs-swiftwater-sandal-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A8%D7%A6%D7%95%D7%A2%D7%95%D7%AA-%D7%91%D7%A6%D7%91%D7%A2-%D7%90%D7%A4%D7%95%D7%A8-%D7%91%D7%94%D7%99%D7%A8)
   - 3) 0.933 · ? בלי מק"ט יצרן · [המשביר 365: סנדלי סוויפטווטר לנשים Swiftwater Sandal / קרוקס](https://365mashbir.co.il/products/crocs-swiftwater-sandal-%D7%95%D7%A2%D7%95%D7%AA)

## כישלונות

1. שאילתה: [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK221262BKGY_1.png?v=1788959058) · מק"ט `skechers:221262B-KGY` · הפריט הנכון הגיע למקום 2 (ציון 0.976): [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy)
   - 1) 0.988 · ✗ פריט אחר · [מגה ספורט: נעלי ריצה CONSISTENT 3 - נשים](https://www.megasport.co.il/products/sk129052blk)
   - 2) 0.976 · ✓ אותו פריט · [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy)
   - 3) 0.972 · ✗ פריט אחר · [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/129052blk)
2. שאילתה: [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/M2001BLK.jpg?v=1777904740) · מק"ט `skechers:2001B-LK` · הפריט הנכון הגיע למקום 4 (ציון 0.935): [מגה ספורט: מכנס ספורט קצרים עם טייץ - גברים](https://www.megasport.co.il/products/skm2001blk)
   - 1) 0.949 · ✗ פריט אחר · [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001nvy)
   - 2) 0.944 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס קצר עם לוגו](https://www.skechers.co.il/products/m266blk)
   - 3) 0.938 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס GO STRETCH קצר](https://www.skechers.co.il/products/sh2blk)
3. שאילתה: [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lbksl) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/403908L_BKSL_HERO_LG_large_9f6d6bd0-64c8-4a51-9823-3e75e1d99289.jpg?v=1756805743) · מק"ט `skechers:403908L-BKSL` · הפריט הנכון הגיע למקום 2 (ציון 0.976): [מגה ספורט: נעלי סניקרס BOUNDER TREKZIC - תינוקות](https://www.megasport.co.il/products/sk403908lbksl)
   - 1) 0.981 · ✗ פריט אחר · [סקצ'רס: סניקרס סקוץ' תינוקות / Bounder - Trekzic](https://www.skechers.co.il/products/403908nbksl)
   - 2) 0.976 · ✓ אותו פריט · [מגה ספורט: נעלי סניקרס BOUNDER TREKZIC - תינוקות](https://www.megasport.co.il/products/sk403908lbksl)
   - 3) 0.963 · ≈ אותו דגם, צבע אחר · [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lccor)
4. שאילתה: [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D) · [תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/10001-001-1_947a4129-42cd-4aff-97d7-1fc2e0443002.JPG?v=1787843746) · מק"ט `crocs:10001-001` · הפריט הנכון הגיע למקום 18 (ציון 0.736): [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8)
   - 1) 0.785 · ≈ אותו דגם, צבע אחר · [WeShoes: Crocs Classic - נעלי קרוקס קלאסיים בצבע לבן](https://weshoes.co.il/products/crocs-classic-n-ly-qrvqs-qlsyym-3)
   - 2) 0.785 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Classic - נעלי קרוקס קלאסיים בצבע לבן](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%9C%D7%91%D7%9F)
   - 3) 0.782 · ≈ אותו דגם, צבע אחר · [WeShoes: Crocs Classic - נעלי קרוקס קלאסיים בצבע לבנדר](https://weshoes.co.il/products/crocs-classic-n-ly-qrvqs-qlsyym-4)
5. שאילתה: [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy) · [תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/221262_BKGY_HERO_LG_large_143fe910-5d82-45ce-9177-e790bbd15211.jpg?v=1796136983) · מק"ט `skechers:221262B-KGY` · הפריט הנכון הגיע למקום 3 (ציון 0.976): [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy)
   - 1) 0.987 · ✗ פריט אחר · [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/129052blk)
   - 2) 0.976 · ✗ פריט אחר · [מגה ספורט: נעלי ריצה CONSISTENT 3 - נשים](https://www.megasport.co.il/products/sk129052blk)
   - 3) 0.976 · ✓ אותו פריט · [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy)
6. שאילתה: [Sneakers Online: נעלי אדידס קמפוס / Adidas Campus 00’s Gy0042](https://sneakersonline.co.il/product/adidas-campus-00s-grey-2/) · [תמונה](https://sneakersonline.co.il/wp-content/uploads/2023/06/adidas-campus-00s-crystal-white-core-black.webp) · מק"ט `adidas:GY0042` · הפריט הנכון הגיע למקום 2 (ציון 0.961): [פוט לוקר: CAMPUS 00s סניקרס](https://footlocker.co.il/products/campus-00s-w-5)
   - 1) 0.972 · ? בלי מק"ט יצרן · [MallShoes קניון המותגים: אדידס קמפוס- ADIDAS CAMPUSE Grey/Black](https://mallshoes.co.il/shop/%d7%90%d7%93%d7%99%d7%93%d7%a1-%d7%a7%d7%9e%d7%a4%d7%95%d7%a1-adidas-campuse-grey-black/)
   - 2) 0.961 · ✓ אותו פריט · [פוט לוקר: CAMPUS 00s סניקרס](https://footlocker.co.il/products/campus-00s-w-5)
   - 3) 0.949 · ? בלי מק"ט יצרן · [פוט לוקר: CAMPUS 00s סניקרס](https://footlocker.co.il/products/f215320002)
7. שאילתה: [מגה ספורט: מכנסיים קצרים - נשים](https://www.megasport.co.il/products/skw2001blk) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SKW2001BLK_1.png?v=1779691143) · מק"ט `skechers:2001B-LK` · הפריט הנכון הגיע למקום 63 (ציון 0.793): [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk)
   - 1) 0.902 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס אינטרלוק קצר](https://www.skechers.co.il/products/w292blk)
   - 2) 0.885 · ? בלי מק"ט יצרן · [סטיב מאדן: מכנסי טרנינג קצרים לנשים STM2117101 בשחור](https://stevemadden.co.il/products/w-short-pants-stm2117101-%D7%A9%D7%97%D7%95%D7%A8)
   - 3) 0.875 · ? בלי מק"ט יצרן · [סטיב מאדן: מכנסיים קצרים בצבע שחור STM2127721](https://stevemadden.co.il/products/striped-shorts-stm2127721-black)
8. שאילתה: [מגה ספורט: מכנס ספורט קצרים עם טייץ - גברים](https://www.megasport.co.il/products/skm2001blk) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SKM2001BLK_1.png?v=1792920810) · מק"ט `skechers:2001B-LK` · הפריט הנכון הגיע למקום 2 (ציון 0.935): [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk)
   - 1) 0.94 · ✗ פריט אחר · [מגה ספורט: מכנסי ספורט קצרים - גברים](https://www.megasport.co.il/products/re100242114)
   - 2) 0.935 · ✓ אותו פריט · [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk)
   - 3) 0.917 · ? בלי מק"ט יצרן · [סקצ'רס: מכנס קצר עם לוגו](https://www.skechers.co.il/products/m266blk)
9. שאילתה: [פוט לוקר: SPORTSWEAR CLUB חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-black) · [תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/AURORA_AR4997-013_PHSFH001-2000.jpg?v=1793196064) · מק"ט `nike:AR4997-013` · הפריט הנכון הגיע למקום 8 (ציון 0.905): [מגה ספורט: חולצת טי-שירט קצרה - גברים](https://www.megasport.co.il/products/niar4997013)
   - 1) 0.97 · ? בלי מק"ט יצרן · [פוט לוקר: Sportswear Club חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-white)
   - 2) 0.921 · ? בלי מק"ט יצרן · [המשביר 365: טישירט Nike Sportswear לגברים / נייקי](https://365mashbir.co.il/products/m-nsw-tee-icon-futura)
   - 3) 0.92 · ? בלי מק"ט יצרן · [פוט לוקר: SPORTSWEAR CLUB טי שירט](https://footlocker.co.il/products/f315240031)
10. שאילתה: [מגה ספורט: חולצת טי-שירט קצרה - גברים](https://www.megasport.co.il/products/niar4997013) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/NIAR4997013_1.png?v=1755487223) · מק"ט `nike:AR4997-013` · הפריט הנכון הגיע למקום 3 (ציון 0.905): [פוט לוקר: SPORTSWEAR CLUB חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-black)
   - 1) 0.913 · ? בלי מק"ט יצרן · [פוט לוקר: SPORTSWEAR PREMIUM ESSENTIALS טי שירט](https://footlocker.co.il/products/f316910017)
   - 2) 0.909 · ? בלי מק"ט יצרן · [פוט לוקר: CLUB טי שירט עם לוגו](https://footlocker.co.il/products/k-nsw-tee-emb-futura-lbr-2)
   - 3) 0.905 · ✓ אותו פריט · [פוט לוקר: SPORTSWEAR CLUB חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-black)
11. שאילתה: [מגה ספורט: נעלי סניקרס BOUNDER TREKZIC - תינוקות](https://www.megasport.co.il/products/sk403908lbksl) · [תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK403908LBKSL_1.png?v=1778572077) · מק"ט `skechers:403908L-BKSL` · הפריט הנכון הגיע למקום 2 (ציון 0.976): [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lbksl)
   - 1) 0.994 · ✗ פריט אחר · [סקצ'רס: סניקרס סקוץ' תינוקות / Bounder - Trekzic](https://www.skechers.co.il/products/403908nbksl)
   - 2) 0.976 · ✓ אותו פריט · [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lbksl)
   - 3) 0.949 · ≈ אותו דגם, צבע אחר · [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lbbk)
12. שאילתה: [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8) · [תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/10001-001-1.JPG?v=1697563634) · מק"ט `crocs:10001-001` · הפריט הנכון הגיע למקום 796 (ציון 0.736): [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D)
   - 1) 0.963 · ≈ אותו דגם, צבע אחר · [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע נייבי](https://weshoes.co.il/products/crocs-classic-n-ly-qrvqs-qlsyym-2)
   - 2) 0.963 · ≈ אותו דגם, צבע אחר · [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע נייבי](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A0%D7%99%D7%99%D7%91%D7%99)
   - 3) 0.954 · ✗ פריט אחר · [WeShoes: Crocs Classic Glitter Clog - כפכפי קלוג קרוקס נצנצים לנשים בצבע שחור](https://weshoes.co.il/products/crocs-classic-glitter-clog-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%9C%D7%95%D7%92-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A0%D7%A6%D7%A0%D7%A6%D7%99%D7%9D-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-1)
