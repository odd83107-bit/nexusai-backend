# חיפוש לפי תמונה לאופנה ונעליים — דוח פיילוט מדוד

תאריך: 10 בדצמבר 2026. כל המספרים כאן הם מהרצות שעשיתי על שרתי ההרצה של GitHub: [הרצת שלב 2](https://github.com/odd83107-bit/nexusai-backend/actions/runs/48427947931) ו[מדידת הגדלים](https://github.com/odd83107-bit/nexusai-backend/actions/runs/48475626680). הטבלאות המלאות וקובצי המספרים נמצאים בענף `image-pilot-data`, בתיקייה [image_search/results](https://github.com/odd83107-bit/nexusai-backend/blob/image-pilot-data/image_search/results/tables.md).

## השורה התחתונה

1. **נעליים, תמונת חנות:** הפריט הנכון בחנות אחרת הגיע ראשון ב-94.1% מהמקרים (417 מ-443, טווח 91.5%–96.0%) ובשלושת הראשונים ב-99.1%. זה טוב מספיק כדי להציג 3–4 מועמדים.
2. **ביגוד, תמונת חנות:** ראשון ב-66.7% בלבד (34 מ-51, טווח 53%–78%). עם כמה תמונות לכל מוצר זה עולה ל-88.2% (45 מ-51). המדגם קטן וכולו בגדי ספורט, ולכן המספר הזה אינו ודאי.
3. **תמונות דמויות-קונה** (תמונות משניות של החנויות, עם רקע אמיתי או על דוגמן): הפריט הנכון ראשון ב-59% בנעליים (201 תמונות) וב-63% בביגוד (144 תמונות). זה לא מספיק כדי לומר לקונה "זה הדגם".
4. **לא נמצא סף ציון שבו "זה הדגם" נכון ב-95% מהמקרים.** גם כשהציון הוא 1.00 רק 65% מהתוצאות הן אותו מק"ט, כי אותה תמונה משמשת לדגמי גברים, נשים וילדים ולצבעים קרובים. ההמלצה: להציג מועמדים עם התוויות "התאמה גבוהה" ו"דומה", בלי להכריז על דגם מתמונה בלבד.
5. **המודל המומלץ:** Marqo FashionSigLIP (רישיון Apache-2.0). 0.16 שניות לתמונה על 2 ליבות, כ-0.9 GB זיכרון, 128 בתים למוצר (49 MB ל-400 אלף מוצרים), וחיפוש מדויק ב-8 מילישניות.

## מה נבדק ואיך

- **הקטלוג:** 38,665 שורות אופנה וספורט מ-14 חנויות (הקובץ משרת תל אביב), מהן 38,649 עם תמונה. אחרי תקרה של 6,000 מוצרים לחנות נשארו 36,340, ומהם הורדו 36,336 תמונות. אף חנות לא חסמה.
- **הגלריה:** כל 36,336 המוצרים מתחרים בכל חיפוש: 16,066 נעליים, 16,052 פריטי ביגוד ו-4,222 אחרים.
- **אמת המידה:** מוצרים משתי חנויות שונות עם אותו מק"ט יצרן (אותו דגם ואותו צבע), לפי `catalog.apparel`. נמצאו 246 מק"טים משותפים, 253 זוגות בין חנויות ו-496 מוצרי בדיקה: 443 נעליים, 51 ביגוד, 2 אחרים.
- **שאילתה:** תמונת המוצר בחנות אחת. התשובה נכונה כשחוזר הרישום של אותו מק"ט בחנות אחרת. הרישומים של אותו מק"ט באותה חנות מוסתרים, וכל השאר מתחרה, כולל אותו דגם בצבעים אחרים.
- **בדיקה בעין:** עברתי על 30 זוגות אקראיים של אמת המידה. בכל ה-30 שני הצדדים הם אותו פריט באותו צבע.

מאיפה באים מוצרי הבדיקה:

| חנות | מוצרי בדיקה |
|---|---|
| crocs | 130 |
| weshoes | 130 |
| megasport | 104 |
| skechers | 69 |
| footlocker | 48 |
| underarmour | 14 |
| sneakersonline | 1 |

| מותג | מוצרי בדיקה |
|---|---|
| crocs | 260 |
| skechers | 146 |
| adidas | 38 |
| under armour | 28 |
| nike | 24 |

**מגבלה חשובה:** 260 מתוך 496 מוצרי הבדיקה הם קרוקס (קרוקס מול WeShoes), וכל הביגוד הוא בגדי ספורט של נייקי, אנדר ארמור וסקצ'רס. לרשתות האופנה (פוקס, רנואר, Factory 54, המשביר) אין מק"ט יצרן משותף עם חנות אחרת, ולכן שמלות, ג'ינסים וחולצות אופנה לא נמדדו כלל.

## דיוק לפי מודל

"ראשון" פירושו שהפריט הנכון קיבל את הציון הגבוה ביותר. "כשהצילום שונה" הם המקרים שבהם שתי החנויות לא משתמשות באותה תמונה בדיוק.

### נעליים (443 שאילתות)

| מודל | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | ראשון כשהצילום שונה | ראשון הוא אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|
| CLIP B/32 (OpenAI) | 90.5% | 87.4%–92.9% | 95.0% | 96.8% | 75.4% מ-122 | 3 מ-443 |
| SigLIP 2 B/32 (Google) | 88.5% | 85.2%–91.1% | 94.6% | 98.0% | 74.4% מ-121 | 13 מ-443 |
| SigLIP 2 B/16 (Google) | 91.4% | 88.4%–93.7% | 98.0% | 99.6% | 82.8% מ-122 | 8 מ-443 |
| SigLIP 2 L/16 (Google) | 90.3% | 87.2%–92.7% | 97.3% | 99.6% | 81.7% מ-120 | 12 מ-443 |
| DINOv2 S/14 (Meta) | 90.7% | 87.7%–93.1% | 95.0% | 96.6% | 71.9% מ-121 | 9 מ-443 |
| DINOv2 B/14 (Meta) | 88.3% | 84.9%–90.9% | 92.8% | 95.7% | 66.4% מ-122 | 12 מ-443 |
| Marqo FashionSigLIP | 94.1% | 91.5%–96.0% | 99.1% | 99.8% | 85.1% מ-121 | 3 מ-443 |

### ביגוד (51 שאילתות)

| מודל | ראשון | טווח 95% | ב-3 הראשונים | ב-10 הראשונים | ראשון כשהצילום שונה | ראשון הוא אותו דגם בצבע אחר |
|---|---|---|---|---|---|---|
| CLIP B/32 (OpenAI) | 62.7% | 49.0%–74.7% | 70.6% | 74.5% | 50.0% מ-36 | 0 מ-51 |
| SigLIP 2 B/32 (Google) | 60.8% | 47.1%–73.0% | 66.7% | 70.6% | 50.0% מ-36 | 0 מ-51 |
| SigLIP 2 B/16 (Google) | 60.8% | 47.1%–73.0% | 70.6% | 86.3% | 44.4% מ-36 | 0 מ-51 |
| SigLIP 2 L/16 (Google) | 64.7% | 51.0%–76.4% | 74.5% | 84.3% | 52.8% מ-36 | 2 מ-51 |
| DINOv2 S/14 (Meta) | 66.7% | 53.0%–78.0% | 70.6% | 70.6% | 52.8% מ-36 | 0 מ-51 |
| DINOv2 B/14 (Meta) | 66.7% | 53.0%–78.0% | 70.6% | 70.6% | 52.8% מ-36 | 1 מ-51 |
| Marqo FashionSigLIP | 66.7% | 53.0%–78.0% | 78.4% | 90.2% | 52.8% מ-36 | 1 מ-51 |

- ב-338 מתוך 496 השאילתות שתי החנויות משתמשות באותה תמונה. שם FashionSigLIP צודק ב-97.6%. המבחן האמיתי הוא 158 השאילתות עם צילום שונה: 85.1% בנעליים (121) ו-52.8% בביגוד (36).
- **תיקו:** בנעליים, ב-401 מ-443 המקרים התוצאה הראשונה היא אותו מק"ט (90.5%). ב-16 מקרים נוספים הפריט הנכון קיבל ציון זהה לפריט אחר, כי אותה תמונה בדיוק משמשת לשני מק"טים. הם נספרו כהצלחה ב-94.1%.
- ההבדלים בין ארבעת המודלים המובילים בנעליים קטנים מטווח אי-הוודאות. FashionSigLIP מוביל בעקביות, גם בנעליים וגם בתמונות דמויות-קונה.
- המודל הגדול (SigLIP 2 L/16) אינו מדויק יותר מהבסיסי, והוא איטי פי 5 עד 8.

## מהירות, זיכרון ורישיונות

נמדד על שרתי ההרצה של GitHub (4 ליבות; המדידה הוגבלה ל-2 ליבות ולליבה אחת), תמונה אחת בכל פעם. הרישיון הוא מה שמפורסם לכל מודל ב-Hugging Face.

| מודל | רישיון | ממדים | פרמטרים (מיליונים) | שניות לתמונה, 2 ליבות | שניות לתמונה, ליבה 1 | זיכרון אחרי טעינה (MB) | זיכרון אחרי תמונות בודדות (MB) | שיא בעיבוד בקבוצות (MB) |
|---|---|---|---|---|---|---|---|---|
| CLIP B/32 (OpenAI) | apache-2.0 | 512 | 87.8 | 0.0894 | 0.1396 | 943 | 982 | 1617 |
| SigLIP 2 B/32 (Google) | apache-2.0 | 768 | 94.6 | 0.1012 | 0.1638 | 1022 | 1079 | 3535 |
| SigLIP 2 B/16 (Google) | apache-2.0 | 768 | 92.9 | 0.2157 | 0.3905 | 926 | 982 | 3433 |
| SigLIP 2 L/16 (Google) | apache-2.0 | 1024 | 316.0 | 1.2222 | 2.2686 | 2959 | 2999 | 7322 |
| DINOv2 S/14 (Meta) | apache-2.0 | 384 | 21.6 | 0.0665 | 0.1201 | 539 | 589 | 623 |
| DINOv2 B/14 (Meta) | apache-2.0 | 768 | 85.7 | 0.2708 | 0.4995 | 807 | 867 | 1137 |
| Marqo FashionSigLIP | apache-2.0 | 768 | 92.9 | 0.1577 | 0.2456 | 825 | 890 | 2019 |

כל שבעת המודלים ברישיון Apache-2.0, שמתיר שימוש מסחרי. המעבדים בשרתי ההרצה היו AMD EPYC ו-Intel Xeon; המעבד של שרת תל אביב לא נמדד.

## דחיסה: גודל הקובץ ומחיר בדיוק

FashionSigLIP. `pca128` פירושו הקטנה מ-768 ל-128 ממדים; `int8` הוא בית אחד לכל ממד.

| דחיסה | בתים למוצר | MB ל-400 אלף מוצרים | ראשון, נעליים | ראשון, ביגוד | ב-10 הראשונים, הכול |
|---|---|---|---|---|---|
| float32 | 3072 | 1171.9 | 94.1% | 66.7% | 98.8% |
| float16 | 1536 | 585.9 | 94.1% | 66.7% | 98.8% |
| int8 | 768 | 293.0 | 94.1% | 66.7% | 98.6% |
| pca256-float16 | 512 | 195.3 | 94.6% | 74.5% | 98.6% |
| pca256-int8 | 256 | 97.7 | 94.6% | 72.5% | 98.6% |
| pca128-float16 | 256 | 97.7 | 94.8% | 74.5% | 98.6% |
| pca128-int8 | 128 | 48.8 | 95.0% | 74.5% | 98.6% |
| pca64-float16 | 128 | 48.8 | 95.0% | 72.5% | 98.6% |
| pca64-int8 | 64 | 24.4 | 95.0% | 72.5% | 98.6% |

הדחיסה ל-128 ממדים ב-int8 (קובץ קטן פי 24) לא פגעה בדיוק: 95.0% בנעליים מול 94.1% בלי דחיסה, הבדל שבתוך הרעש. טבלת הדחיסה של שאר המודלים נמצאת ב[טבלאות המלאות](https://github.com/odd83107-bit/nexusai-backend/blob/image-pilot-data/image_search/results/tables.md).

## מה מעלה דיוק

### Marqo FashionSigLIP

| ניסוי | ראשון, נעליים (443) | ב-3, נעליים | ראשון, ביגוד (51) | ב-3, ביגוד |
|---|---|---|---|---|
| בסיס: תמונה אחת, בלי סינון | 94.1% | 99.1% | 66.7% | 78.4% |
| כמה תמונות לכל מוצר בגלריה | 94.1% | 99.1% | 88.2% | 92.2% |
| חיתוך המוצר, בשאילתה ובגלריה | 94.8% | 99.6% | 74.5% | 78.4% |
| חיתוך בשאילתה בלבד | 93.0% | 99.1% | 74.5% | 78.4% |
| סינון לסוג המוצר שהחיפוש מזהה בעצמו | 93.7% | 98.2% | 62.7% | 74.5% |
| סינון לסוג המוצר (ידוע מראש) | 94.6% | 99.1% | 62.7% | 74.5% |
| סינון לסוג ולמגדר (ידועים מראש) | 95.7% | 99.1% | 64.7% | 74.5% |
| המותג ידוע | 95.5% | 99.1% | 68.6% | 82.3% |
| הצבע ידוע | 94.1% | 99.1% | 66.7% | 74.5% |
| המותג והצבע ידועים | 95.5% | 99.1% | 68.6% | 80.4% |

### DINOv2 S/14 (Meta)

| ניסוי | ראשון, נעליים (443) | ב-3, נעליים | ראשון, ביגוד (51) | ב-3, ביגוד |
|---|---|---|---|---|
| בסיס: תמונה אחת, בלי סינון | 90.7% | 95.0% | 66.7% | 70.6% |
| כמה תמונות לכל מוצר בגלריה | 91.6% | 96.2% | 90.2% | 92.2% |
| חיתוך המוצר, בשאילתה ובגלריה | 94.1% | 96.8% | 66.7% | 68.6% |
| חיתוך בשאילתה בלבד | 82.6% | 91.0% | 66.7% | 70.6% |
| סינון לסוג המוצר שהחיפוש מזהה בעצמו | 90.7% | 95.0% | 62.7% | 66.7% |
| סינון לסוג המוצר (ידוע מראש) | 90.7% | 95.0% | 62.7% | 66.7% |
| סינון לסוג ולמגדר (ידועים מראש) | 91.9% | 95.3% | 62.7% | 66.7% |
| המותג ידוע | 91.9% | 95.3% | 66.7% | 70.6% |
| הצבע ידוע | 90.7% | 95.3% | 60.8% | 62.7% |
| המותג והצבע ידועים | 91.9% | 95.3% | 64.7% | 68.6% |

- **כמה תמונות למוצר** הוא השיפור הגדול היחיד, והוא בביגוד: מ-66.7% ל-88.2% (מ-34 ל-45 מתוך 51). בנעליים אין שינוי. הסיבה: בביגוד חנות אחת מצלמת מקרוב וחנות אחרת דמות מלאה, ואחת התמונות המשניות בדרך כלל דומה. נבדק עם 1,615 תמונות נוספות של 433 מוצרי הבדיקה בלבד.
- **חיתוך המוצר** (U2-Net קטן, 0.27 שניות לתמונה) מוסיף מעט: בנעליים 94.8% מול 94.1%, בביגוד 74.5% מול 66.7% (4 פריטים). חיתוך בשאילתה בלבד, בלי לחתוך את הגלריה, מזיק.
- **מותג ידוע** מוסיף כנקודה וחצי בנעליים. **צבע ידוע** לא מוסיף, כי המודל כבר מבחין בצבע.
- **סינון לפי סוג** לא מוסיף, כי המודל כמעט לא מתבלבל בין נעל לבגד: הוא מזהה את הסוג נכון ב-98.8% מהמקרים. סינון לפי מגדר מוסיף כנקודה וחצי בנעליים.

## הסף ל"זה הדגם"

חיפשתי כלל מהצורה "ציון התוצאה הראשונה לפחות t, והפער מהתוצאה הבאה לפחות g", שצודק ב-95% לפחות. הכלל נבחר על חצי מהמק"טים ונבדק על החצי השני. לבדיקה נוספו 3,000 מוצרים שקיימים רק בחנות אחת, כי אצלם כל "זה הדגם" הוא טעות.

**התוצאה: אין כלל כזה**, לא לנעליים ולא לביגוד, לא עם תמונה אחת ולא עם כמה תמונות, בשני המודלים. הטבלה מראה למה. היא סופרת את ארבע התוצאות הראשונות של כל שאילתה לפי הציון שלהן (FashionSigLIP, תמונה אחת):

| ציון | תוצאות | אותו מק"ט | אותו דגם, כל צבע | אותו מותג ואותו סוג | בלי מק"ט (לא נשפט) |
|---|---|---|---|---|---|
| 1.00 ומעלה | 210 | 64.8% | 64.8% | 99.5% | 1.4% |
| 0.95–1.00 | 1784 | 17.9% | 42.1% | 94.8% | 11.9% |
| 0.90–0.95 | 4842 | 0.6% | 21.4% | 92.3% | 14.6% |
| 0.85–0.90 | 3781 | 0.1% | 14.5% | 86.4% | 16.9% |
| 0.80–0.85 | 1937 | 0.1% | 7.8% | 70.6% | 27.7% |
| 0.75–0.80 | 1055 | 0.0% | 5.6% | 65.8% | 28.2% |
| 0.70–0.75 | 316 | 0.0% | 1.9% | 54.7% | 35.4% |
| 0.65–0.70 | 49 | 0.0% | 0.0% | 40.8% | 53.1% |

- גם ציון 1.00, כלומר אותה תמונה בדיוק, הוא אותו מק"ט רק ב-65% מהמקרים. החנויות משתמשות באותה תמונה לנעל הגברים ולנעל הנשים, למידות ילדים ותינוקות, ולפעמים לשני צבעים קרובים. לכל אלה מק"ט ומחיר שונים, ותמונה לא יכולה להבדיל ביניהם.
- מה שהציון כן אומר באמינות: מציון 0.95 ומעלה, 95% מהתוצאות הן מאותו מותג ומאותו סוג.

### הכלל המוצע למקרה הלא-בטוח (כלומר תמיד)

- להציג 3–4 מועמדים, בלי להכריז "זה הדגם".
- תוצאה בציון 0.95 ומעלה מקבלת את התווית **"התאמה גבוהה"**. כל השאר מקבלות **"דומה"**.
- מה זה נותן, בתמונת חנות: הפריט הנכון נמצא בין שלושת הראשונים ב-99.1% מהנעליים וב-78.4% מהביגוד (עם כמה תמונות למוצר: 92.2% בביגוד).
- כדי לומר "זה הדגם" צריך אות נוסף שאינו תמונה: מק"ט שהקונה מקליד או מצלם מהתווית, או בחירה של מגדר ומידה. את זה לא מדדתי.

## תמונות דמויות-קונה

לא היו לי צילומי טלפון של קונים. במקומם השתמשתי ב-1,615 התמונות המשניות שהחנויות עצמן מפרסמות למוצרי הבדיקה: סוליה, תקריב, נעל על רגל, בגד על דוגמן. 349 מהן עם רקע שאינו חלק ("רקע אמיתי"). זה קרוב לצילום של קונה, אבל לא זהה: צילום טלפון אמיתי יהיה כנראה קשה יותר.

| קבוצה | סוג | תמונות | ראשון | טווח 95% | ב-3 | ב-10 | ראשון, רק הרישום בחנות האחרת |
|---|---|---|---|---|---|---|---|
| רקע אמיתי | נעליים | 201 | 59.2% | 52.3%–65.8% | 77.1% | 85.1% | 50.7% |
| רקע אמיתי | ביגוד | 144 | 63.2% | 55.1%–70.6% | 71.5% | 77.8% | 37.5% |
| רקע חלק (זווית אחרת, סוליה) | נעליים | 1261 | 73.0% | 70.5%–75.4% | 82.5% | 89.3% | 69.1% |

"ראשון" כאן פירושו שרישום כלשהו של אותו פריט, בכל חנות, הגיע ראשון. העמודה האחרונה מחמירה: רק הרישום בחנות שלא צילמה את התמונה.

**שישים התמונות שנבדקו בעין** (59 מהן עם רקע אמיתי, תמונה אחת למוצר, מפוזרות בין חנויות): הפריט הנכון ראשון ב-55.0% (טווח 42.5%–66.9%), בשלושת הראשונים ב-71.7%. נעליים: 50.0% מ-32. ביגוד: 61.5% מ-26. מה שראיתי בעין: תמונות סוליה ותקריבי בד נכשלות כמעט תמיד; נעל על רגל ובגד על דוגמן מצליחים ברוב המקרים.

- **חיתוך השאילתה לא עזר** בתמונות האלה: 61.6% עם חיתוך מול 60.7% בלי.
- **DINOv2 נכשל כאן לגמרי:** 19.4% בנעליים ו-22.2% בביגוד עם רקע אמיתי, אף שבתמונות חנות הוא שני בדיוק. הוא מתאים תמונות דומות, לא מוצרים. זו הסיבה העיקרית לבחור ב-FashionSigLIP.

## עשרים שאילתות לדוגמה

FashionSigLIP, נבחרו באקראי. ✓ אותו מק"ט · ≈ אותו דגם בצבע אחר · ✗ פריט אחר · ? רישום בלי מק"ט.

1. [מגה ספורט: נעלי ספורט GLIDE-STEP LIGHTS - ילדות](https://www.megasport.co.il/products/sk303730lltpk) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/sk303730lltpk_1.png?v=1787822166)), מק"ט `skechers:303730L-LTPK`. הנכון במקום 1: [סקצ'רס: נעלי סקוץ' אורות / Glide-Step Lights](https://www.skechers.co.il/products/303730lltpk). שלושת הראשונים: 1) ✓ 0.978 [סקצ'רס](https://www.skechers.co.il/products/303730lltpk) · 2) ≈ 0.932 [מגה ספורט](https://www.megasport.co.il/products/sk303730laqmt) · 3) ≈ 0.926 [סקצ'רס](https://www.skechers.co.il/products/303730laqmt)
2. [מגה ספורט: נעלי ספורט SKECH FAST - תינוקות](https://www.megasport.co.il/products/sk407315nbblm) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK407315NBBLM_1_c97b7918-99ad-41f4-9af2-5cb0137d27ba.png?v=1768738609)), מק"ט `skechers:407315N-BBLM`. הנכון במקום 1: [סקצ'רס: נעלי סקוץ' תינוקות / Skech Fast - Brisk Buddies](https://www.skechers.co.il/products/407315nbblm). שלושת הראשונים: 1) ✓ 0.963 [סקצ'רס](https://www.skechers.co.il/products/407315nbblm) · 2) ≈ 0.914 [סקצ'רס](https://www.skechers.co.il/products/407315nccyl) · 3) ✗ 0.907 [סקצ'רס](https://www.skechers.co.il/products/403926nbllm)
3. [קרוקס: Crocs Furever Crush - כפכפי פלטפורמה קרוקס קראש עם פרווה לנש](https://crocs.co.il/products/crocs-furever-crush-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A4%D7%9C%D7%98%D7%A4%D7%95%D7%A8%D7%9E%D7%94-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%A8%D7%90%D7%A9-%D7%A2%D7%9D-%D7%A4%D7%A8%D7%95%D7%95%D7%94-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/208446-001-1.jpg?v=1731597683)), מק"ט `crocs:208446-001`. הנכון במקום 1: [WeShoes: Crocs Furever Crush - כפכפי פלטפורמה קרוקס קראש עם פרווה לנש](https://weshoes.co.il/products/208446-001). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/208446-001) · 2) ✗ 0.959 [קרוקס](https://crocs.co.il/products/211753-001) · 3) ✗ 0.927 [קרוקס](https://crocs.co.il/products/212854-001)
4. [קרוקס: Crocs Bistro Pro LiteRid Clog - נעלי טבחים קרוקס ביסטרו סולי](https://crocs.co.il/products/crocs-bistro-pro-literid-clog-%D7%A0%D7%A2%D7%9C%D7%99-%D7%98%D7%91%D7%97%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%91%D7%99%D7%A1%D7%98%D7%A8%D7%95-%D7%A1%D7%95%D7%9C%D7%99%D7%94-%D7%9E%D7%95%D7%A0%D7%A2%D7%AA-%D7%94%D7%97%D7%9C%D7%A7%D7%94-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/205669-001-1.jpg?v=1778502013)), מק"ט `crocs:205669-001`. הנכון במקום 1: [WeShoes: Crocs Bistro Pro LiteRid Clog - נעלי טבחים קרוקס ביסטרו סולי](https://weshoes.co.il/products/crocs-bistro-pro-literid-clog-n-ly-tbkhym-qrvqs-bystrv-svlyh-mvn-t-hkhlqh-btsb-shkhvr). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/crocs-bistro-pro-literid-clog-n-ly-tbkhym-qrvqs-bystrv-svlyh-mvn-t-hkhlqh-btsb-shkhvr) · 2) ≈ 0.89 [WeShoes](https://weshoes.co.il/products/crocs-bistro-pro-literid-clog-n-ly-tbkhym-qrvqs-bystrv-svlyh-mvn-t-hkhlqh) · 3) ✗ 0.87 [קרוקס](https://crocs.co.il/products/crocs-bistro-%D7%A0%D7%A2%D7%9C%D7%99-%D7%98%D7%91%D7%97%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%91%D7%99%D7%A1%D7%98%D7%A8%D7%95-%D7%A1%D7%95%D7%9C%D7%99%D7%94-%D7%9E%D7%95%D7%A0%D7%A2%D7%AA-%D7%94%D7%97%D7%9C%D7%A7%D7%94-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8)
5. [מגה ספורט: נעלי ספורט BOUNDER - תינוקות](https://www.megasport.co.il/products/sk303585nblk) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK303585NBLK_1.png?v=1754397578)), מק"ט `skechers:303585N-BLK`. הנכון במקום 1: [סקצ'רס: נעלי סליפ-אין תינוקות / Bounder - Simple Cute](https://www.skechers.co.il/products/303585nblk). שלושת הראשונים: 1) ✓ 0.942 [סקצ'רס](https://www.skechers.co.il/products/303585nblk) · 2) ✗ 0.933 [סקצ'רס](https://www.skechers.co.il/products/303585lblk) · 3) ✗ 0.903 [סקצ'רס](https://www.skechers.co.il/products/403822nbblm)
6. [סקצ'רס: נעלי ריצה סליפ-אין / GOrun - Max Run](https://www.skechers.co.il/products/221000nat) ([תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/221000_NAT_HERO_LG_large_56af167a-8d1b-4059-be21-04d20f645055.jpg?v=1787654381)), מק"ט `skechers:221000N-AT`. הנכון במקום 1: [מגה ספורט: נעלי ריצה סליפ-אין MAX RUN - גברים](https://www.megasport.co.il/products/sk221000nat). שלושת הראשונים: 1) ✓ 0.987 [מגה ספורט](https://www.megasport.co.il/products/sk221000nat) · 2) ✗ 0.967 [סקצ'רס](https://www.skechers.co.il/products/129200nat) · 3) ✗ 0.931 [סקצ'רס](https://www.skechers.co.il/products/129200bkw)
7. [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע חום לאטה](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-3) ([תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/10001-2Q9-1.jpg?v=1787843867)), מק"ט `crocs:10001-2Q9`. הנכון במקום 1: [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע חום לאטה](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-1). שלושת הראשונים: 1) ✓ 1.0 [קרוקס](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-1) · 2) ≈ 0.858 [קרוקס](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%9C%D7%91%D7%9F) · 3) ≈ 0.858 [WeShoes](https://weshoes.co.il/products/crocs-classic-n-ly-qrvqs-qlsyym-3)
8. [מגה ספורט: נעלי ספורט SKECHERS METEOR-LIGHTS - תינוקות](https://www.megasport.co.il/products/sk403848nslbk) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK403848NSLBK_1.jpg?v=1756646073)), מק"ט `skechers:403848N-SLBK`. הנכון במקום 1: [סקצ'רס: סניקרס סליפ-אין עם אורות לתינוקות / Meteor-Lights Brisk-Beam](https://www.skechers.co.il/products/403848nslbk). שלושת הראשונים: 1) ✓ 0.999 [סקצ'רס](https://www.skechers.co.il/products/403848nslbk) · 2) ✗ 0.94 [סקצ'רס](https://www.skechers.co.il/products/403848lslbk) · 3) ≈ 0.913 [סקצ'רס](https://www.skechers.co.il/products/403848nnvbk)
9. [קרוקס: Miami Thong Sandal Crocs - סנדלי אצבע קרוקס לנשים בצבע שחור](https://crocs.co.il/products/miami-thong-sandal-crocs-%D7%A1%D7%A0%D7%93%D7%9C%D7%99-%D7%90%D7%A6%D7%91%D7%A2-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/209793-001-1.jpg?v=1719148980)), מק"ט `crocs:209793-001`. הנכון במקום 1: [WeShoes: Miami Thong Sandal Crocs - סנדלי אצבע קרוקס לנשים בצבע שחור](https://weshoes.co.il/products/209793-001). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/209793-001) · 2) ✗ 0.907 [קרוקס](https://crocs.co.il/products/crocs-miami-toe-loop-sandal-%D7%A1%D7%A0%D7%93%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%9E%D7%99%D7%90%D7%9E%D7%99-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8) · 3) ? 0.86 [סטיב מאדן](https://stevemadden.co.il/products/kenley-v-dolce-vita-%D7%97%D7%95%D7%9D)
10. [קרוקס: Crocs Brooklyn Woven Upper Low Wedge - סנדלי פלטפורמה קרוקס ](https://crocs.co.il/products/209977-060) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/209977-060-1.jpg?v=1742484044)), מק"ט `crocs:209977-060`. הנכון במקום 1: [WeShoes: Crocs Brooklyn Woven Upper Low Wedge - סנדלי פלטפורמה קרוקס ](https://weshoes.co.il/products/209977-060). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/209977-060) · 2) ? 0.95 [המשביר 365](https://365mashbir.co.il/products/crocs-brooklyn-woven-upper-low) · 3) ≈ 0.881 [WeShoes](https://weshoes.co.il/products/209977-212)
11. [WeShoes: Crocs Disney Lilo & Stitch Classic Clog - כפכפי קרוקס קלוג ל](https://weshoes.co.il/products/213006-90h) ([תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/213006-90H-1.jpg?v=1780323337)), מק"ט `crocs:213006-90H`. הנכון במקום 1: [קרוקס: Crocs Disney Lilo & Stitch Classic Clog - כפכפי קרוקס קלוג ל](https://crocs.co.il/products/213006-90h). שלושת הראשונים: 1) ✓ 1.0 [קרוקס](https://crocs.co.il/products/213006-90h) · 2) ✗ 0.963 [קרוקס](https://crocs.co.il/products/213008-90h) · 3) ✗ 0.92 [קרוקס](https://crocs.co.il/products/211692-90h)
12. [קרוקס: Crocs Rain Boot Kids - מגפי גשם לילדים קרוקס בצבע נייבי](https://crocs.co.il/products/crocs-rain-boot-kids-%D7%9E%D7%92%D7%A4%D7%99-%D7%92%D7%A9%D7%9D-%D7%9C%D7%99%D7%9C%D7%93%D7%99%D7%9D-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%91%D7%A6%D7%91%D7%A2-%D7%A0%D7%99%D7%99%D7%91%D7%99) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/12803-410-1.jpg?v=1697563722)), מק"ט `crocs:12803-410`. הנכון במקום 1: [WeShoes: Crocs Rain Boot Kids - מגפי גשם לילדים קרוקס בצבע נייבי](https://weshoes.co.il/products/crocs-rain-boot-kids-mgpy-gshm-lyldym-qrvqs). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/crocs-rain-boot-kids-mgpy-gshm-lyldym-qrvqs) · 2) ✗ 0.965 [קרוקס](https://crocs.co.il/products/211052-410) · 3) ✗ 0.965 [קרוקס](https://crocs.co.il/products/211056-410)
13. [סקצ'רס: סניקרס סליפ-אין / BOBS B Flex - Linear Force](https://www.skechers.co.il/products/117391wht) ([תמונה](https://cdn.shopify.com/s/files/1/0519/7896/1049/files/117391W_WHT_HERO_LG_large_59f9a447-ee5d-4c54-b334-8d70d2dc9859.jpg?v=1796720175)), מק"ט `skechers:117391W-HT`. הנכון במקום 1: [מגה ספורט: נעלי סניקרס SLIP-INS - נשים](https://www.megasport.co.il/products/sk117391wht). שלושת הראשונים: 1) ✓ 0.976 [מגה ספורט](https://www.megasport.co.il/products/sk117391wht) · 2) ✗ 0.896 [סקצ'רס](https://www.skechers.co.il/products/117715ww) · 3) ✗ 0.895 [סקצ'רס](https://www.skechers.co.il/products/117391blk)
14. [פוט לוקר: HANDBALL SPEZIAL סניקרס](https://footlocker.co.il/products/f294900003) ([תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/JI2895_1_FOOTWEAR_Photography_SideLateralCenterView_grey.jpg?v=1753618133)), מק"ט `adidas:JI2895`. הנכון במקום 1: [מגה ספורט: נעלי סניקרס HANDBALL SPEZIAL - ילדים](https://www.megasport.co.il/products/adji2895). שלושת הראשונים: 1) ✓ 0.99 [מגה ספורט](https://www.megasport.co.il/products/adji2895) · 2) ≈ 0.952 [פוט לוקר](https://footlocker.co.il/products/f294890002) · 3) ? 0.942 [פוט לוקר](https://footlocker.co.il/products/handball-spezial-c-1)
15. [פוט לוקר: ONE SHORT טייץ](https://footlocker.co.il/products/f309560002) ([תמונה](https://cdn.shopify.com/s/files/1/0644/6376/5657/files/AURORA_IO1292-010_PHSYD001-2000.jpg?v=1772557848)), מק"ט `nike:IO1292-010`. הנכון במקום 1: [מגה ספורט: טייץ קצר - נשים](https://www.megasport.co.il/products/niio1292010). שלושת הראשונים: 1) ✓ 0.961 [מגה ספורט](https://www.megasport.co.il/products/niio1292010) · 2) ? 0.857 [פוט לוקר](https://footlocker.co.il/products/f309140002) · 3) ? 0.837 [סקצ'רס](https://www.skechers.co.il/products/w297blk)
16. [מגה ספורט: נעלי ריצה סליפ-אין MAX RUN - גברים](https://www.megasport.co.il/products/sk221000nat) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK221000NAT_5.png?v=1787822882)), מק"ט `skechers:221000N-AT`. הנכון במקום 1: [סקצ'רס: נעלי ריצה סליפ-אין / GOrun - Max Run](https://www.skechers.co.il/products/221000nat). שלושת הראשונים: 1) ✓ 0.987 [סקצ'רס](https://www.skechers.co.il/products/221000nat) · 2) ✗ 0.964 [סקצ'רס](https://www.skechers.co.il/products/129200nat) · 3) ✗ 0.928 [מגה ספורט](https://www.megasport.co.il/products/sk221000bkw)
17. [מגה ספורט: נעלי ספורט GLIDE-STEP FLOW - ילדים](https://www.megasport.co.il/products/sk404172lblk) ([תמונה](https://cdn.shopify.com/s/files/1/0661/7166/6568/files/SK404172LBLK_1.png?v=1787839446)), מק"ט `skechers:404172L-BLK`. הנכון במקום 1: [פוט לוקר: Glide-Step Flow סניקרס](https://footlocker.co.il/products/f355960002). שלושת הראשונים: 1) ✓ 0.989 [פוט לוקר](https://footlocker.co.il/products/f355960002) · 2) ✓ 0.983 [סקצ'רס](https://www.skechers.co.il/products/404172lblk) · 3) ✗ 0.958 [מגה ספורט](https://www.megasport.co.il/products/sk303677lblk)
18. [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע סגול לילה](https://crocs.co.il/products/crocs-classic-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A1%D7%92%D7%95%D7%9C-%D7%9C%D7%99%D7%9C%D7%94) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/10001-5CI-1.jpg?v=1787750490)), מק"ט `crocs:10001-5CI`. הנכון במקום 1: [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע סגול לילה](https://weshoes.co.il/products/crocs-classic-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A1%D7%92%D7%95%D7%9C-%D7%9C%D7%99%D7%9C%D7%94). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/crocs-classic-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A1%D7%92%D7%95%D7%9C-%D7%9C%D7%99%D7%9C%D7%94) · 2) ≈ 0.964 [WeShoes](https://weshoes.co.il/products/crocs-classic-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A1%D7%92%D7%95%D7%9C-%D7%9E%D7%99%D7%A1%D7%98%D7%99) · 3) ≈ 0.964 [קרוקס](https://crocs.co.il/products/crocs-classic-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A1%D7%92%D7%95%D7%9C-%D7%9E%D7%99%D7%A1%D7%98%D7%99)
19. [WeShoes: Crocs Classic Platform Clog - כפכפי פלטפורמה קרוקס לנשים בצב](https://weshoes.co.il/products/crocs-classic-platform-clog-kpkpy-pltpvrmh-qrvqs-lnshym-1) ([תמונה](https://cdn.shopify.com/s/files/1/0651/1752/0106/files/206750-100-1_fc4b9daa-8009-4393-b709-e169cc94cbdb.JPG?v=1772464545)), מק"ט `crocs:206750-100`. הנכון במקום 1: [קרוקס: Crocs Classic Platform Clog - כפכפי פלטפורמה קרוקס לנשים בצב](https://crocs.co.il/products/crocs-classic-platform-clog-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A4%D7%9C%D7%98%D7%A4%D7%95%D7%A8%D7%9E%D7%94-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%9C%D7%91%D7%9F). שלושת הראשונים: 1) ✓ 1.0 [קרוקס](https://crocs.co.il/products/crocs-classic-platform-clog-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A4%D7%9C%D7%98%D7%A4%D7%95%D7%A8%D7%9E%D7%94-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%9C%D7%A0%D7%A9%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%9C%D7%91%D7%9F) · 2) ✗ 0.954 [קרוקס](https://crocs.co.il/products/crocs-classic-clog-k-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%9C%D7%99%D7%9C%D7%93%D7%99%D7%9D-3) · 3) ✗ 0.954 [קרוקס](https://crocs.co.il/products/crocs-classic-clog-t-%D7%9B%D7%A4%D7%9B%D7%A4%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%9E%D7%99%D7%93%D7%95%D7%AA-%D7%A7%D7%98%D7%A0%D7%95%D7%AA-%D7%9C%D7%99%D7%9C%D7%93%D7%99%D7%9D-2)
20. [קרוקס: Crocs Classic - כפכפי קרוקס קלאסים בצבע חום לאטה](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-1) ([תמונה](https://cdn.shopify.com/s/files/1/0738/6156/2681/files/10001-2Q9-1.jpg?v=1787750445)), מק"ט `crocs:10001-2Q9`. הנכון במקום 1: [WeShoes: Crocs Classic - כפכפי קרוקס קלאסים בצבע חום לאטה](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-3). שלושת הראשונים: 1) ✓ 1.0 [WeShoes](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-3) · 2) ≈ 0.858 [WeShoes](https://weshoes.co.il/products/crocs-classic-n-ly-qrvqs-qlsyym-3) · 3) ≈ 0.858 [קרוקס](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%9C%D7%91%D7%9F)

## כישלונות ולמה

ב-43 מתוך 496 השאילתות הפריט הנכון לא הגיע ראשון (FashionSigLIP). עברתי על 40 מהם ברשימה ועל 30 בתמונות. הסיבות, לפי מה שראיתי:

- **אותה נעל במק"ט אחר** (הקבוצה הגדולה בנעליים): דגם גברים מול דגם נשים (סקצ'רס 221262 מול 129052), מידות ילדים מול תינוקות (403908L מול 403908N). התמונות זהות או כמעט זהות, והמחיר שונה. תמונה לא יכולה להכריע כאן.
- **רישום בלי מק"ט שהוא כנראה אותו פריט:** בפוט לוקר ובקניון המותגים יש רישומים של אותה נעל (Campus 00s, Adizero Evo SL) שהקטלוג לא חילץ להם מק"ט. הם נספרו כטעות, אבל בעין הם נראים נכונים. לכן הדיוק האמיתי בנעליים מעט גבוה מהמדוד.
- **ביגוד שחור חלק:** טי-שירט שחור, טייץ שחור ומכנסי ספורט שחורים של אותו מותג נראים זהים. בחלק מהמקרים הפריט הנכון ירד למקום 70 ואף 500, כשחנות אחת מצלמת את הבגד שטוח וחנות אחרת על דוגמן בגוף מלא.
- **תמונה ראשית שאינה המוצר לבדו:** קרוקס קלאסי שחור שהתמונה הראשית שלו ב-WeShoes היא רגל על שרפרף.
- **צבע קרוב:** מעט מאוד. רק ב-4 מ-496 השאילתות התוצאה הראשונה היא אותו דגם בצבע אחר.

ארבעים הכישלונות, עם הקישורים:

1. [מגה ספורט: נעלי סניקרס CAMPUS 00S - ילדות](https://www.megasport.co.il/products/adji4330), מק"ט `adidas:JI4330`. הנכון במקום 2 (ציון 0.961). ראשון: ? 0.967 [פוט לוקר: CAMPUS 00s J סניקרס](https://footlocker.co.il/products/f246350008)
2. [סקצ'רס: סניקרס סקוץ' תינוקות / Microspec Advance](https://www.skechers.co.il/products/403926nnvor), מק"ט `skechers:403926N-NVOR`. הנכון במקום 6 (ציון 0.93). ראשון: ≈ 0.951 [סקצ'רס: סניקרס סקוץ' תינוקות / Microspec Advance](https://www.skechers.co.il/products/403926nbllm)
3. [מגה ספורט: מכנסיים קצרים - נשים](https://www.megasport.co.il/products/skw2001blk), מק"ט `skechers:2001B-LK`. הנכון במקום 215 (ציון 0.728). ראשון: ? 0.882 [סקצ'רס: מכנס אינטרלוק קצר](https://www.skechers.co.il/products/w292blk)
4. [פוט לוקר: PRO MID RISE טייץ](https://footlocker.co.il/products/f310070002), מק"ט `nike:IQ0886-010`. הנכון במקום 2 (ציון 0.871). ראשון: ✗ 0.877 [מגה ספורט: טייץ אימון ארוך - נשים](https://www.megasport.co.il/products/nifv7382010)
5. [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy), מק"ט `skechers:221262B-KGY`. הנכון במקום 2 (ציון 0.972). ראשון: ✗ 0.985 [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/129052blk)
6. [מגה ספורט: חולצת ספורט קצרה - גברים](https://www.megasport.co.il/products/niif2082010), מק"ט `nike:IF2082-010`. הנכון במקום 10 (ציון 0.846). ראשון: ✗ 0.884 [מגה ספורט: חולצת ספורט קצרה - גברים](https://www.megasport.co.il/products/niio1425010)
7. [סקצ'רס: נעלי ריצה / GOrun Consistent 2.0 - Arveda](https://www.skechers.co.il/products/128650wlv), מק"ט `skechers:128650W-LV`. הנכון במקום 2 (ציון 0.939). ראשון: ✗ 0.939 [סקצ'רס: נעלי ריצה / GOrun Consistent 2.0 - Arveda](https://www.skechers.co.il/products/128650nat)
8. [סקצ'רס: מכנס ספורט עם טייץ](https://www.skechers.co.il/products/m2001blk), מק"ט `skechers:2001B-LK`. הנכון במקום 4 (ציון 0.913). ראשון: ? 0.943 [סקצ'רס: מכנס GO STRETCH קצר](https://www.skechers.co.il/products/sh2blk)
9. [סקצ'רס: נעלי סליפ-אין תינוקות / Bounder - Simple Cute](https://www.skechers.co.il/products/303585nblk), מק"ט `skechers:303585N-BLK`. הנכון במקום 2 (ציון 0.942). ראשון: ✗ 0.983 [סקצ'רס: נעלי סליפ-אין בנות / Bounder - Simple Cute](https://www.skechers.co.il/products/303585lblk)
10. [WeShoes: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://weshoes.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%99%D7%9D), מק"ט `crocs:10001-001`. הנכון במקום 9 (ציון 0.74). ראשון: ✗ 0.765 [קרוקס: Crocs Xboxx Classic Clog - כפכפי קלוג קרוקס אקס בוקס בצבע שח](https://crocs.co.il/products/211439-001)
11. [פוט לוקר: SPORTSWEAR CLUB חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-black), מק"ט `nike:AR4997-013`. הנכון במקום 4 (ציון 0.9). ראשון: ? 0.951 [פוט לוקר: Sportswear Club חולצת טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-white)
12. [מגה ספורט: חולצת טי-שירט קצרה - גברים](https://www.megasport.co.il/products/niar4997051), מק"ט `nike:AR4997-051`. הנכון במקום 502 (ציון 0.734). ראשון: ? 0.879 [פוט לוקר: Sportswear Club טי שירט](https://footlocker.co.il/products/m-nsw-club-tee-5)
13. [Sneakers Online: נעלי אדידס קמפוס / Adidas Campus 00’s Gy0042](https://sneakersonline.co.il/product/adidas-campus-00s-grey-2/), מק"ט `adidas:GY0042`. הנכון במקום 2 (ציון 0.945). ראשון: ? 0.975 [MallShoes קניון המותגים: אדידס קמפוס- ADIDAS CAMPUSE Grey/Black](https://mallshoes.co.il/shop/%d7%90%d7%93%d7%99%d7%93%d7%a1-%d7%a7%d7%9e%d7%a4%d7%95%d7%a1-adidas-campuse-grey-black/)
14. [מגה ספורט: מכנסי דגמ"ח - גברים](https://www.megasport.co.il/products/nifn3805010), מק"ט `nike:FN3805-010`. הנכון במקום 70 (ציון 0.748). ראשון: ? 0.828 [פוט לוקר: CLUB FLEECE CARGO מכנסיים קצרים](https://footlocker.co.il/products/f307110032)
15. [אנדר ארמור: מכנסי ג'וגר פוטר לגברים](https://underarmour.co.il/products/ua-unstoppable-flc-jgr-eu-1389353-110), מק"ט `under armour:1389353-110`. הנכון במקום 10 (ציון 0.883). ראשון: ≈ 0.919 [אנדר ארמור: מכנסי ג'וגר פוטר לגברים](https://underarmour.co.il/products/ua-unstoppable-flc-jgr-eu-1389353-025)
16. [פוט לוקר: CLUB CARGO מכנסיים](https://footlocker.co.il/products/m-nk-club-bb-cargo-pant), מק"ט `nike:FN3805-010`. הנכון במקום 34 (ציון 0.748). ראשון: ? 0.82 [פוט לוקר: CLUB מכנסיים ארוכים](https://footlocker.co.il/products/f336320005)
17. [פוט לוקר: DRI-FIT UV MILER חולצת ריצה](https://footlocker.co.il/products/f306960003), מק"ט `nike:DV9315-410`. הנכון במקום 3 (ציון 0.881). ראשון: ✗ 0.913 [מגה ספורט: חולצת ספורט קצרה - גברים](https://www.megasport.co.il/products/niif2082410)
18. [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע שחור](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A9%D7%97%D7%95%D7%A8), מק"ט `crocs:10001-001`. הנכון במקום 477 (ציון 0.74). ראשון: ≈ 0.948 [קרוקס: Crocs Classic - נעלי קרוקס קלאסים בצבע נייבי](https://crocs.co.il/products/crocs-classic-%D7%A0%D7%A2%D7%9C%D7%99-%D7%A7%D7%A8%D7%95%D7%A7%D7%A1-%D7%A7%D7%9C%D7%90%D7%A1%D7%99%D7%9D-%D7%91%D7%A6%D7%91%D7%A2-%D7%A0%D7%99%D7%99%D7%91%D7%99)
19. [מגה ספורט: נעלי ריצה GOWALK GLIDE -STEP 2.0 - נשים](https://www.megasport.co.il/products/sk125122bkrg), מק"ט `skechers:125122B-KRG`. הנכון במקום 3 (ציון 0.939). ראשון: ✗ 0.945 [סקצ'רס: נעלי ריצה סליפ-אין / Max Cushioning Glide-Step - Hartford](https://www.skechers.co.il/products/129403bkw)
20. [פוט לוקר: ADIZERO EVO SL סניקרס](https://footlocker.co.il/products/f306240016), מק"ט `adidas:JH6208`. הנכון במקום 2 (ציון 0.978). ראשון: ? 0.993 [פוט לוקר: ADIZERO EVO SL נעלי ריצה](https://footlocker.co.il/products/f306230016)
21. [פוט לוקר: CAMPUS 00s סניקרס](https://footlocker.co.il/products/campus-00s-el-c-1), מק"ט `adidas:JI4330`. הנכון במקום 2 (ציון 0.961). ראשון: ? 0.965 [פוט לוקר: CAMPUS 00s J סניקרס](https://footlocker.co.il/products/f246350008)
22. [סקצ'רס: מכנס פוטר](https://www.skechers.co.il/products/m2004blk), מק"ט `skechers:2004B-LK`. הנכון במקום 2 (ציון 0.924). ראשון: ? 0.944 [סקצ'רס: מכנסי פוטר](https://www.skechers.co.il/products/pt272blk)
23. [מגה ספורט: חולצת טי-שירט קצרה - גברים](https://www.megasport.co.il/products/niar4997013), מק"ט `nike:AR4997-013`. הנכון במקום 2 (ציון 0.9). ראשון: ? 0.902 [פוט לוקר: CLUB טי שירט עם לוגו](https://footlocker.co.il/products/k-nsw-tee-emb-futura-lbr-2)
24. [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy), מק"ט `skechers:221262B-KGY`. הנכון במקום 2 (ציון 0.972). ראשון: ✗ 0.976 [מגה ספורט: נעלי ריצה CONSISTENT 3 - נשים](https://www.megasport.co.il/products/sk129052blk)
25. [מגה ספורט: נעלי ריצה מקצועיות ADIZERO EVO SL - נשים](https://www.megasport.co.il/products/adki6929), מק"ט `adidas:KI6929`. הנכון במקום 3 (ציון 0.973). ראשון: ≈ 0.976 [מגה ספורט: נעלי ריצה מקצועיות ADIZERO EVO SL - גברים](https://www.megasport.co.il/products/adki6901)
26. [פוט לוקר: CAMPUS 00s סניקרס](https://footlocker.co.il/products/campus-00s-w-5), מק"ט `adidas:GY0042`. הנכון במקום 2 (ציון 0.945). ראשון: ? 0.948 [MallShoes קניון המותגים: אדידס קמפוס- ADIDAS CAMPUSE Grey/Black](https://mallshoes.co.il/shop/%d7%90%d7%93%d7%99%d7%93%d7%a1-%d7%a7%d7%9e%d7%a4%d7%95%d7%a1-adidas-campuse-grey-black/)
27. [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/129052blk), מק"ט `skechers:129052B-LK`. הנכון במקום 3 (ציון 0.962). ראשון: ✗ 0.985 [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262bkgy)
28. [מגה ספורט: מכנסיים ארוכים - גברים](https://www.megasport.co.il/products/ua1386557289), מק"ט `under armour:1386557-289`. הנכון במקום 2 (ציון 0.84). ראשון: ✗ 0.853 [אנדר ארמור: אימונית לגברים](https://underarmour.co.il/products/ua-rival-knit-track-suit-1357139-587)
29. [אנדר ארמור: מכנסי ג'וגר ארוגים לגברים](https://underarmour.co.il/products/ua-vibe-woven-jogger-1386557-289), מק"ט `under armour:1386557-289`. הנכון במקום 6 (ציון 0.84). ראשון: ✗ 0.864 [אנדר ארמור: מכנסיים לגברים](https://underarmour.co.il/products/ua-ua-velociti-storm-pants-6015108-001)
30. [מגה ספורט: נעלי סניקרס BOUNDER TREKZIC - תינוקות](https://www.megasport.co.il/products/sk403908lbksl), מק"ט `skechers:403908L-BKSL`. הנכון במקום 2 (ציון 0.972). ראשון: ✗ 0.989 [סקצ'רס: סניקרס סקוץ' תינוקות / Bounder - Trekzic](https://www.skechers.co.il/products/403908nbksl)
31. [סקצ'רס: סניקרס סקוץ' / Bounder - Trekzic](https://www.skechers.co.il/products/403908lbksl), מק"ט `skechers:403908L-BKSL`. הנכון במקום 2 (ציון 0.972). ראשון: ✗ 0.975 [סקצ'רס: סניקרס סקוץ' תינוקות / Bounder - Trekzic](https://www.skechers.co.il/products/403908nbksl)
32. [פוט לוקר: Sportswear Club טישירט](https://footlocker.co.il/products/f327970002), מק"ט `nike:AR4997-051`. הנכון במקום 69 (ציון 0.734). ראשון: ✗ 0.801 [אנדר ארמור: מכנסיים קצרים לגברים](https://underarmour.co.il/products/ua-ua-unstoppable-woven-shorts-6009361-001)
33. [מגה ספורט: חולצת ספורט קצרה - גברים](https://www.megasport.co.il/products/nidv9315410), מק"ט `nike:DV9315-410`. הנכון במקום 2 (ציון 0.881). ראשון: ✗ 0.887 [מגה ספורט: מכנסי ספורט 2-1 - גברים](https://www.megasport.co.il/products/niif2044010)
34. [מגה ספורט: נעלי ריצה CONSISTENT 3 - נשים](https://www.megasport.co.il/products/sk129052blk), מק"ט `skechers:129052B-LK`. הנכון במקום 2 (ציון 0.962). ראשון: ✗ 0.976 [מגה ספורט: נעלי ריצה CONSISTENT 3 - גברים](https://www.megasport.co.il/products/sk221262bkgy)
35. [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline](https://www.skechers.co.il/products/221262nvy), מק"ט `skechers:221262N-VY`. הנכון במקום 2 (ציון 0.963). ראשון: ✗ 0.97 [סקצ'רס: נעלי ריצה / GOrun Consistent 3 - Rushline.](https://www.skechers.co.il/products/129052nvy)
36. [סקצ'רס: נעלי ריצה סליפ-אין / GOrun- Max Run](https://www.skechers.co.il/products/221000bkw), מק"ט `skechers:221000B-KW`. הנכון במקום 2 (ציון 0.988). ראשון: ✗ 0.989 [סקצ'רס: נעלי ריצה סליפ-אין / GOrun - Max Run](https://www.skechers.co.il/products/129200bkw)
37. [פוט לוקר: Miler טי שירט](https://footlocker.co.il/products/f316620002), מק"ט `nike:IF2082-010`. הנכון במקום 6 (ציון 0.846). ראשון: ? 0.899 [פוט לוקר: Miler טי שירט](https://footlocker.co.il/products/f316630016)
38. [פוט לוקר: Adizero EVO SL WOVEN נעלי ריצה](https://footlocker.co.il/products/f334850016), מק"ט `adidas:KI6928`. הנכון במקום 2 (ציון 0.979). ראשון: ? 0.981 [פוט לוקר: Adizero EVO SL WOVEN נעלי ריצה](https://footlocker.co.il/products/f334840016)
39. [סקצ'רס: נעלי ספורט / Arch Fit 2.0](https://www.skechers.co.il/products/232700bkw), מק"ט `skechers:232700B-KW`. הנכון במקום 8 (ציון 0.944). ראשון: ✗ 0.971 [סקצ'רס: נעלי ספורט סליפ-אין / Arch Fit 2.0 - Lestur](https://www.skechers.co.il/products/232712blk)
40. [פוט לוקר: Max Cushioning Endeavour נעלי ריצה](https://footlocker.co.il/products/f351760002), מק"ט `skechers:220613W-WBKW`. הנכון במקום 2 (ציון 0.991). ראשון: ✗ 0.992 [סקצ'רס: נעלי ספורט / Max Cushioning Endeavour](https://www.skechers.co.il/products/220613bkw)

## תכנון ההגשה

### מה שמור ואיך מחפשים

- לכל תמונת מוצר נשמרת טביעה של 128 בתים (FashionSigLIP, מוקטנת ל-128 ממדים, int8). קובץ אחד רציף לכל מנוע, ולצידו קובץ מזהי מוצרים באותו סדר.
- החיפוש מדויק: מכפלה אחת של הטביעה של הקונה בכל הקובץ ובחירת העשרה הגבוהים. אין אינדקס מקורב, אין שירות נוסף ואין תלות חדשה מלבד numpy.
- התוצאה היא רשימת מזהי מוצרים עם ציון. היא נכנסת לאותו מסלול שמציג היום תוצאות חיפוש טקסט, כולל הקיבוץ למוצר אחד בכמה חנויות.

נמדד על 400,000 טביעות (הטביעות האמיתיות של המדגם, משוכפלות עם רעש):

| אחסון | זיכרון (MB) | מילישניות לחיפוש, 2 ליבות | מילישניות לחיפוש, ליבה 1 |
|---|---|---|---|
| 768 ממדים, float32 | 1172 | 26.4 | 36.1 |
| 768 ממדים, int8 | 293 | 119.4 | 127.9 |
| 256 ממדים, float32 | 391 | 9.9 | 13.4 |
| 256 ממדים, int8 | 98 | 44.8 | 40.4 |
| 128 ממדים, float32 | 195 | 5.3 | 7.6 |
| 128 ממדים, int8 | 49 | 8.4 | 9.8 |

float16 חוסך חצי מהזיכרון של float32 אבל איטי פי 15 עד 20 ב-numpy, ולכן אינו מומלץ.

### איפה מחשבים את הטביעה של התמונה שהקונה מעלה

- חישוב טביעה אחת לקח 0.1577 שניות על 2 ליבות ו-0.2456 שניות על ליבה אחת בשרת ההרצה. התהליך תפס 825 MB אחרי טעינת המודל ו-890 MB אחרי עיבוד תמונות בודדות. טעינת המודל לקחה 8.89 שניות, פעם אחת בעלייה.
- יחד עם חיפוש של כ-10 מילישניות, התשובה לקונה היא כרבע שנייה של חישוב. היעד של שנייה אחת ריאלי על מעבד דומה לזה של שרת ההרצה. על שרת תל אביב לא מדדתי.
- **שרת תל אביב הנוכחי (t3.small, כ-1.9 GB) לא מתאים כמו שהוא:** המודל לבדו צריך כ-0.9 GB לצד החיפוש הקיים. צריך שרת עם לפחות 4 GB זיכרון, או תהליך נפרד על מכונה קטנה נוספת. זו החלטה של הבעלים; לא קראתי דף מחירים ולכן אין כאן מחיר.
- התמונה של הקונה מוקטנת ל-448 פיקסלים בזיכרון, מחושבת ונזרקת. היא לא נשמרת בדיסק ולא נכתבת ליומן.
- בלי חיתוך (U2-Net): הוא מוסיף 0.27 שניות ולא שיפר תמונות דמויות-קונה.

## יצירת הטביעות בזמן הסריקה, לא בזמן החיפוש

הטביעות של מוצרי הקטלוג מחושבות פעם אחת, כשהמוצר נסרק לראשונה. בזמן החיפוש מחשבים רק את הטביעה של התמונה שהקונה העלה.

### התהליך

1. **הסורק** (כל 4 שעות, בשרת תל אביב) שומר לכל מוצר את כתובות התמונות. אחרי כל סבב הוא כותב רשימת "לחישוב": מוצרים חדשים, ומוצרים שכתובת התמונה שלהם השתנתה. ההשוואה היא לפי כתובת התמונה, בלי להוריד אותה.
2. **החישוב נעשה מחוץ לשרת ההגשה**, בתהליך GitHub Actions שמופעל בסוף הסבב: מוריד רק את התמונות שברשימה (בנימוס, כמו בפיילוט), מחשב טביעות, ומפרסם קובץ תוספת קטן: מזהי מוצרים ו-128 בתים לכל תמונה.
3. **שרת ההגשה** מושך את קובץ התוספת, מוסיף אותו לסוף קובץ הטביעות ומסמן מוצרים שנמחקו. פעם ביום הקובץ נכתב מחדש בלי המחוקים. השרת לא מריץ מודל על מוצרי קטלוג אף פעם.
4. **מוצר חדש** מופיע מיד בחיפוש הטקסט, ובחיפוש התמונה אחרי שהתוספת מגיעה, כלומר בתוך סבב סריקה אחד.

### קצב, כפי שנמדד בפיילוט

- הורדה: 36,336 תמונות ב-2,039 שניות מ-14 חנויות, 3 בקשות במקביל לחנות (1,648 MB).
- חישוב: שרת הרצה אחד (4 ליבות) עיבד את 36,336 התמונות ב-82 דקות, כולל ההתקנה והורדת הקבצים. זה כ-440 תמונות בדקה.
- **מילוי ראשוני** של 400 אלף תמונות הוא לכן כ-15 שעות של שרת הרצה אחד, או פחות משעה וחצי ב-12 שרתים במקביל (חישוב מהקצב הנמדד, לא הרצה).
- **עדכון שוטף:** כמה אלפי תמונות חדשות בסבב הן דקות בודדות בשרת הרצה אחד.
- אם רוצים לא להיות תלויים ב-GitHub: אותו תהליך רץ על שרת סריקה קטן. הוא צריך כ-2 GB זיכרון פנויים בעיבוד בקבוצות (נמדד שיא של 2,019 MB).

### אחסון

- קובץ הטביעות: 128 בתים לתמונה. קובץ המזהים: 8 בתים לתמונה. קובץ ההקטנה (ממוצע ומטריצה של 128×768) קבוע, כ-0.4 MB, ונושא מספר גרסה.
- כל שורה נושאת את גרסת המודל. החלפת מודל פירושה חישוב מחדש של הכול, ולכן שומרים את שני הקבצים זה לצד זה עד שהחדש מלא.
- **שני מנועים נפרדים, אופנה ורהיטים, באותו מבנה קובץ.** איחוד בעתיד הוא שרשור של שני הקבצים עם עמודת ענף, בתנאי ששניהם משתמשים באותו מודל. אם לרהיטים ייבחר מודל אחר, האיחוד הוא שני חיפושים ומיזוג התוצאות.

### מה שרת ההגשה צריך ב-500 אלף, מיליון ו-2 מיליון מוצרים

נמדד בהרצה נפרדת: טביעות של 128 ממדים, חיפוש אחד בכל פעם על 2 ליבות (Intel(R) Xeon(R) 6975P-C). הנתונים הם הטביעות האמיתיות של המדגם, משוכפלות עם רעש עד לגודל הנדרש. "זהה למדויק" אומר באיזו מידה האינדקס המקורב מחזיר את אותן עשר תוצאות כמו החיפוש המדויק.

| מוצרים | שיטה | זיכרון (MB) | מילישניות לחיפוש (חציון) | מילישניות (אחוזון 95) | זהה למדויק, 10 ראשונים | שניות בנייה (4 ליבות) |
|---|---|---|---|---|---|---|
| 500,000 | מדויק, float32 | 244 | 8.99 | 9.37 | 100% | — |
| 500,000 | מדויק, int8 (המומלץ) | 61 | 18.11 | 18.65 | 96.0% | — |
| 500,000 | מקורב HNSW, float32 | 313 | 0.06 | 0.08 | 98.9% | 11.7 |
| 500,000 | מקורב HNSW, int8 | 130 | 0.06 | 0.09 | 96.0% | 9.2 |
| 500,000 | מקורב IVF, int8 | 66 | 0.13 | 0.17 | 97.4% | 23.9 |
| 1,000,000 | מדויק, float32 | 488 | 14.29 | 14.77 | 100% | — |
| 1,000,000 | מדויק, int8 (המומלץ) | 122 | 36.61 | 37.23 | 90.8% | — |
| 1,000,000 | מקורב HNSW, float32 | 626 | 0.07 | 0.1 | 98.2% | 26.9 |
| 1,000,000 | מקורב HNSW, int8 | 260 | 0.06 | 0.09 | 91.1% | 23.0 |
| 1,000,000 | מקורב IVF, int8 | 132 | 0.22 | 0.26 | 94.7% | 40.2 |
| 2,000,000 | מדויק, float32 | 977 | 30.58 | 32.92 | 100% | — |
| 2,000,000 | מדויק, int8 (המומלץ) | 244 | 74.39 | 75.77 | 85.5% | — |
| 2,000,000 | מקורב HNSW, float32 | 1252 | 0.07 | 0.11 | 98.5% | 59.8 |
| 2,000,000 | מקורב HNSW, int8 | 519 | 0.06 | 0.09 | 86.8% | 50.6 |
| 2,000,000 | מקורב IVF, int8 | 262 | 0.31 | 0.37 | 93.3% | 75.0 |

- **חיפוש מדויק מספיק בכל הגדלים האלה.** גם ב-2 מיליון מוצרים הוא לוקח 31 מילישניות ב-float32 (977 MB) או 74 מילישניות ב-int8 (244 MB). מול היעד של שנייה אחת, ומול 160 מילישניות לחישוב הטביעה, זה זניח.
- **אינדקס מקורב מהיר פי מאה ויותר** (פחות ממילישנייה), אבל הוא לא חוסך זיכרון: HNSW תופס יותר מהחיפוש המדויק באותו דיוק מספרי, ורק IVF דומה לו. הוא גם מוסיף תלות (faiss), בנייה מחדש אחרי שינויים, ומפספס חלק מהתוצאות.
- **ההמלצה:** חיפוש מדויק ב-int8 עד 2 מיליון מוצרים. אם הזיכרון מאפשר, float32 מהיר פי שניים. אינדקס מקורב (IVF ב-int8) כדאי רק אם יהיו הרבה חיפושים בו-זמנית או הרבה יותר מ-2 מיליון תמונות.
- העמודה "זהה למדויק" נמוכה ב-int8 בגלל הנתונים המלאכותיים: כל טביעה אמיתית משוכפלת עשרות פעמים עם רעש קטן, ולכן יש הרבה כמעט-תיקו. התוצאה הראשונה זהה ב-100% מהמקרים בחיפוש המדויק, ועל הנתונים האמיתיים int8 לא פגע בדיוק (ראו טבלת הדחיסה).
- אם שומרים כמה תמונות לכל מוצר, מספר השורות הוא מספר התמונות ולא מספר המוצרים: 500 אלף מוצרים עם 4 תמונות הם השורה של 2 מיליון.

## רהיטים

הסעיף הזה הוא תכנון, לא מדידה: קטלוג הרהיטים עוד לא קיים. הוא נשען על ההערות של סשן חנויות הרהיטים ב-`catalog/stores/furniture-attributes.md` (מדגם של 300 מוצרים מארבע חנויות).

### במה רהיטים שונים מאופנה

- **כמעט אין "אותו דגם".** רוב הרהיטים הם מותג פרטי של חנות אחת, ורק מוצר אחד מ-300 נשא מק"ט. המשימה היא "מצא דומה": אותו סוג, סגנון, צבע וצורה.
- **היוצאים מן הכלל**, שבהם כן יש אותו פריט בכמה חנויות: מזרנים של מותגים (פולירון, סילי, עמינח), ויבואן שמוכר דרך כמה חנויות באותה תמונה (בראדקס ושופרסל). שם התמונה זהה, ולפי מה שנמדד כאן תמונה זהה נמצאת ב-98% מהמקרים.
- **צילומי אווירה:** סלון שלם עם ספה, שטיח, שולחן ומנורה. בנעליים חיתוך כמעט לא עזר; ברהיטים הוא צפוי להיות הכרחי, כי צריך לבחור איזה חפץ בתמונה הוא המוצר. U2-Net שבדקתי כאן מוצא "את מה שבולט", לא חפץ מסוים, ולכן לא יספיק.
- **זוויות:** אותה ספה מצולמת מהחזית, מהצד ובפינת חדר. לכן כל התמונות של המוצר צריכות טביעה, לא רק הראשונה (בממשקי החנויות יש 3 עד 8 תמונות למוצר).
- **מה שתמונה לא יודעת:** מידות. "ספה דומה" ברוחב 160 וברוחב 280 נראות אותו דבר. המידות חייבות לבוא מהטקסט ולשמש כסינון.
- **חדר וסוג:** תוצאה דומה צריכה להיות מאותו סוג פריט. הסינון לפי סוג, שלא עזר באופנה, צפוי לעזור כאן.

### הבדיקה שהייתי מריץ כשהקטלוג יהיה קיים

1. **אותו פריט:** זוגות של יבואן בשתי חנויות (בראדקס מול שופרסל, Home Decor מול שקם אלקטריק) ומזרני מותג לפי מותג, דגם ומידה. המדד זהה לזה של הדוח הזה: ראשון, בשלושה, בעשרה, עם ספירה וטווח.
2. **אותו מוצר מתמונה אחרת:** תמונת אווירה של מוצר כשאילתה, והמטרה היא הרישום של אותו מוצר לפי התמונה הראשית שלו. זה מודד זוויות וחדרים בלי צורך בתיוג ידני.
3. **דומה:** מדגם של 200 שאילתות, ולכל אחת חמש התוצאות הראשונות. בדיקה אוטומטית: אותו סוג פריט, ואותו חומר וצבע כשהם ידועים מהמאפיינים. בדיקה בעין של 50 מהן: "הייתי מציג את זה לקונה, כן או לא".
4. **חיתוך:** אותן בדיקות עם תמונה שלמה, עם חיתוך של החפץ הגדול, ועם חיתוך לפי סוג המוצר הידוע מהקטלוג.

### המודל שהייתי מנסה ראשון

SigLIP 2 B/16 (Apache-2.0), מודל כללי. בפיילוט הזה הוא היה השני בדיוק אחרי FashionSigLIP בנעליים, ובאותו גודל ומהירות. FashionSigLIP אומן על אופנה ואין סיבה שיהיה טוב ברהיטים, ו-DINOv2 נכשל בתמונות עם רקע אמיתי, שהן רוב תמונות הרהיטים. לחיתוך הייתי בודק גלאי חפצים שמקבל את שם הסוג ("ספה", "שולחן") במקום U2-Net. אם SigLIP 2 יתאים גם לאופנה במחיר של נקודות בודדות, שני המנועים יוכלו להתאחד לקובץ אחד; את זה יכריע המבחן.

## מגבלות הפיילוט

- הביגוד נמדד על 51 מוצרים בלבד, כולם בגדי ספורט של שלושה מותגים. אין מדידה לאופנה רגילה.
- יותר מחצי מבדיקת הנעליים היא קרוקס מול WeShoes, ששתיהן משתמשות באותן תמונות. המבחן הקשה יותר (צילום שונה) הוא 121 נעליים: 85.1%.
- "תמונות דמויות-קונה" הן תמונות משניות של חנויות, לא צילומי טלפון.
- הגלריה היא 36 אלף מוצרים. בקטלוג של 400 אלף יהיו יותר פריטים דומים, והדיוק צפוי לרדת במידה שלא מדדתי.
- מהירות המודל נמדדה על שרתי ההרצה של GitHub, לא על שרת תל אביב.
- לא בדקתי מחירים של שרתים, ולכן אין בדוח עלויות בשקלים או בדולרים.

## מה הבעלים צריך להחליט

1. **האם להשיק חיפוש תמונה לנעליים כ"מועמדים"**, 3–4 תוצאות עם התוויות "התאמה גבוהה" ו"דומה", בלי ההבטחה "זה הדגם". לפי המדידה, לזה הוא טוב מספיק.
2. **איפה מחשבים את הטביעה של התמונה שהקונה מעלה:** שרת תל אביב הנוכחי קטן מדי. צריך שרת עם 4 GB לפחות, או מכונה קטנה נוספת.
3. **האם לשמור בסריקה את כל תמונות המוצר ולא רק את הראשונה.** זה השיפור הגדול היחיד שנמדד לביגוד (מ-67% ל-88%), והוא תנאי לרהיטים.
4. **האם להשקיע בבדיקת ביגוד אמיתית** לפני שמבטיחים משהו על ביגוד: צריך כמה מאות זוגות של אותו בגד בשתי חנויות, מתויגים ביד או לפי ברקוד, כי לרשתות האופנה אין מק"ט משותף.
