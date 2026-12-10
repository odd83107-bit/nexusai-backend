# רשתות כלליות, בית, חיות, משרד, גינה ותינוקות — גילוי (2026-12-10)

## בקצרה

- נבדקו 451 כתובות. 163 מהן אתרים חיים; השאר שמות שנוחשו ולא קיימים. מבין האתרים החיים, כ-90 הם חנויות רלוונטיות.
- **25 חנויות שמישות** רשומות ב-`discovered-general.json`: 18 וורדפרס ו-7 שופיפיי (UCP). בכולן נקרא דף מוצר ונראה כפתור קנייה. robots.txt מתיר את ממשק המוצרים.
- לפי `vertical`: 12 חיות (`pets`), 10 בית/מטבח/גינה (`home`), 2 משרד (`office`), 1 תינוקות (`baby`).
- **סורק ייעודי חדש לא נכתב בקבוצה הזו.** הרשת הגדולה היחידה עם מכירה באתר שנמצאה, מקס סטוק, חסומה (403).
- `display-only-general.json` לא נוצר: האתרים שנפסלו כאן אינם חנויות בתחום (רשימה למטה).

## מוכן להפעלה

| מפתח | חנות | vertical | פלטפורמה | מוצרים | הערה |
|---|---|---|---|---|---|
| gardencenter | המרכז לבית ולגינה | home | ucp | 5,562 | משתלה וציוד גינון |
| royalpet | רויאל פט | pets | woocommerce | 4,451 | |
| zoolu | זולו | pets | woocommerce | 3,949 | ברקוד ב-SKU |
| cookshop | קוק שופ | home | woocommerce | 3,913 | |
| chabadstore | חב"ד סטור | home | woocommerce | 3,716 | יודאיקה וספרי קודש |
| michlol | מכלול | office | woocommerce | 3,656 | "החל מ" בווריאנטים |
| petplanet | פט פלאנט | pets | woocommerce | 3,491 | |
| speedog | ספידוג | pets | woocommerce | 2,571 | רשת |
| jungle | ג'ונגל | pets | woocommerce | 2,200 | רשת, 14 סניפים |
| shlomitplants | משתלת שלומית | home | woocommerce | 2,073 | משלוחים בעיקר לצפון |
| petpoint | פט פוינט | pets | ucp | 1,911 | |
| hayatos | חייתוס | pets | woocommerce | 1,870 | |
| olamahay | קניון עולם החי | pets | woocommerce | 1,769 | |
| kitchenware | Kitchen Ware | home | woocommerce | 1,753 | |
| zer4u | זר פור יו | home | ucp | 1,390 | פרחים ועציצים |
| hamachsan | המחסן החד פעמי | home | woocommerce | 745 | |
| officeshop | אופיס שופ | office | woocommerce | 515 | ריהוט משרדי; "הצעת מחיר" מופיע לצד כפתור הקנייה |
| mashtelaonline | משתלה אונליין | home | ucp | 512 | |
| petsmall | PetsMall | pets | woocommerce | 465 | |
| petparadise | Pet Paradise | pets | ucp | 299 | |
| plantit | PLANT IT | home | woocommerce | 284 | |
| babyplanet | בייבי פלאנט | baby | woocommerce | 256 | |
| petco | פיטקו נצרת | pets | woocommerce | 223 | |
| tupperware | טאפרוור ישראל | home | ucp | 209 | |
| bark | BARK | pets | ucp | 27 | |

לפני ההפעלה:
- `ucp.py` צריך `SEEDS` לכל אחד מה-verticals החדשים (`pets`, `home`, `office`, `baby`).
- `extras.VERTICALS` צריך לכלול אותם, כדי שיישמר `attrs.barcode`.

## עשר הגדולות

1. המרכז לבית ולגינה (כ-5,600)
2. רויאל פט (4,451)
3. זולו (3,949)
4. קוק שופ (3,913)
5. חב"ד סטור (3,716)
6. מכלול (3,656)
7. פט פלאנט (3,491)
8. ספידוג (2,571)
9. ג'ונגל (2,200)
10. משתלת שלומית (2,073)

## צריכים סורק ייעודי (מכירה באתר נראתה, לא פלטפורמה מוכרת)

| אתר | מה | גודל לפי מפת האתר |
|---|---|---|
| animalshop.co.il | אנימל שופ, חיות | כ-6,000 |
| srm.co.il | ש.ר.מ, ציוד משרדי | כ-3,200 ("החל מ") |
| inter-pet.co.il | אינטרפט, חיות (ASP) | כ-3,100 |
| petway.co.il | PetWay, חיות | כ-2,500 |
| zooland.co.il | זולנד, חיות | כ-2,250 |
| babystav.co.il | בייבי סתיו, תינוקות | כ-1,900 |
| mazkeret.co.il | מזכרת, מוצרי אירוע | כ-1,100 |
| shulipet.co.il | שולי פט | כ-980 |
| judaicashop.co.il | משכן היודאיקה | כ-930 |
| happypet.co.il | הפי פט | כ-680 |
| babyclub.co.il | Baby Club | כ-630 |
| aquarium.co.il | אקווריום | כ-200 |
| rabina.co.il | רבינא, ריהוט וציוד משרדי | כ-150 |

אתרי Konimbo שלא נבדק בהם דף מוצר (לבדוק עם `KonimboStore`): animali.co.il, malinua-pet.co.il, ktanton.co.il (עגלות), chiko.co.il.

אתרים עם מפת אתר אבל בלי כפתור קנייה בדף שנקרא (צריך בדיקה בדפדפן): kingbaby.co.il (כ-6,200), mixmax.co.il (כ-5,000, הדף נטען ב-JS), zol.co.il (כ-6,800), kidstore.co.il, petcall.co.il.

## חסומים (לא נעקפו)

- maxstock.co.il (מקס סטוק): 403
- ikea.co.il: 403
- dollar.co.il: 403
- dekel.co.il: 403

## לא נמצא או מחוץ לתחום

- **ליאור וסופר סטוק:** לא נמצא אתר מכירה.
- **אתרים בכבר-בקטלוג:** ACE, נעמן, קרביץ, אופיס דיפו, משרדיה, פסטל, גולף (`golf.py`), שילב, מוצצים, בייבי סטאר, טויס אר אס. לא נכללו כאן.
- **נפסלו בבדיקה:**
  - stockcenter.co.il: אלקטרוניקה, "הצעת מחיר"
  - colorama.co.il: אבני חן
  - greenhome.co.il: קנאביס
  - gift-shop.co.il: שוברי מלונות
  - gifts4u.co.il: מתנות ממותגות לעסקים
  - atelier.co.il, kidum.co.il: קורסים
  - ginat.co.il: ריהוט משרדי בלי מחירים
  - judaica.co.il: 26% עם מחיר
  - petsland.co.il: "מכירה סיטונאית"
  - bigdeal.co.il: מוצרי חשמל
  - birdshop.co.il: אופנה
  - hapirat.co.il, amichai.co.il: לא קשורים
