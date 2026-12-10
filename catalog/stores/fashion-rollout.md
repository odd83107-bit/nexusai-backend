# הכנסת חנויות אופנה וספורט לסריקה בתל אביב

עודכן: 2026-12-10. מקור: `purchase-audit-fashion.json` (339 חנויות) ובדיקת סריקה של עד שתי דקות לכל חנות (בזיכרון, חנות אחת בכל פעם, `qa/fashion_probe.py`).
האחוזים הם חלק המוצרים בדגימה שיש להם את השדה. "מחיר זהה לדף" - חמישה מוצרים שמחירם נמצא בדף המוצר. "מידה" - המידות שהדגם קיים בהן; ב-WooCommerce אין מלאי לכל מידה ברשימה.

## סיכום

| קבוצה | כמה |
|---|---|
| כבר נסרקות (מתאימות) | 11 |
| מתאימות וניתנות לחיבור, עוד לא פועלות | 164 |
| לא נבדקו עד הסוף (כבויות) | 141 |
| להחלטת בעל האתר - משלוח מחו"ל / חשד להעתקים (כבויות) | 21 |
| מחיר שגוי / איסוף בלבד (כבויות) | 2 |

## מצב השרת לפני האצווה הראשונה (10.12, 03:20 UTC)

- `/catalog/stats`: 296,931 מוצרים.
- `metrics.log` (שעתיים אחרונות, 121 דגימות): זיכרון פנוי ממוצע 548MB, מינימום 232MB; ב-13 דגימות מתחת ל-350MB - **עוד לפני שנוספה חנות אופנה אחת**.
- `rounds.log` עדיין לא קיים בשרת (404) - אין עדיין זמן סבב מדוד.

## אצווה 1 - 15 חנויות (כ-37,100 מוצרים) - הופעלה 2026-12-10

נבחרו הגדולות שיש להן מאפיינים טובים. תאריך הפעלה: 2026-12-10. מספר חי: טרם.

| מפתח | חנות | מוצרים | אצווה | תמונה | מותג | צבע | מידה | מק"ט | מגדר | במלאי | מחיר זהה לדף | הערות |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| duomo | DUOMO | 2770 | 1 | 100% | 0% | 99% | 77% | 66% | 100% | 98% | 5/5 |  |
| outsiders | Outsiders | 2301 | 1 | 100% | 0% | 100% | 100% | 100% | 92% | 100% | 5/5 |  |
| blueheart | הלב הכחול | 2155 | 1 | 99% | 67% | 99% | 99% | 100% | 38% | 100% | 5/5 | הנחת מועדון רק בעגלה; המחיר שנקלט הוא הרגיל |
| lfyt | לאפייט | 1515 | 1 | 100% | 0% | 100% | 91% | 100% | 99% | 100% | 5/5 | בדף מוצג גם מחיר מועדון נמוך יותר; המחיר שנקלט הוא המחיר לכל קונה |
| outdoorrevolution | Outdoor | 1810 | 1 | 100% | 0% | 100% | 95% | 100% | 62% | 97% | 5/5 |  |
| eurosport | יורוספורט | 2354 | 1 | 100% | 16% | 0% | 98% | 100% | 100% | 100% | 5/5 |  |
| via0101 | Via | 2513 | 1 | 100% | 88% | 11% | 99% | 0% | 79% | 78% | 5/5 |  |
| hermosa | הרמוסה | 2016 | 1 | 100% | 0% | 54% | 96% | 98% | 18% | 81% | 5/5 |  |
| sportonline | ספורט אונליין | 1610 | 1 | 100% | 81% | 63% | 59% | 71% | 64% | 90% | 5/5 |  |
| aminbike | אמין אופניים | 4082 | 1 | 100% | 87% | 34% | 44% | 74% | 22% | 100% | 5/5 |  |
| allbikes | ALL BIKES | 6095 | 1 | 100% | 100% | 61% | 15% | 77% | 12% | 75% | 5/5 |  |
| eshetach | איש שטח | 1568 | 1 | 100% | 7% | 79% | 28% | 88% | 43% | 88% | 5/5 |  |
| pakalhagor | פקל חגור | 3022 | 1 | 100% | 7% | 59% | 34% | 71% | 37% | 49% | 5/5 |  |
| prorunner | פרוראנר | 1775 | 1 | 100% | 0% | 91% | 4% | 12% | 86% | 98% | 5/5 |  |
| zipnet | ZIP | 1514 | 1 | 100% | 0% | 100% | 0% | 100% | 98% | 100% | 5/5 |  |

שורות ל-`enabled.txt`:

```
duomo
outsiders
blueheart
lfyt
outdoorrevolution
eurosport
via0101
hermosa
sportonline
aminbike
allbikes
eshetach
pakalhagor
prorunner
zipnet
```

## הבאות בתור (לפי גודל)

אצווה 2 המתוכננת: 15 הראשונות ברשימה שנבדקו ואין להן הערה חוסמת.

| מפתח | חנות | מוצרים | אצווה | תמונה | מותג | צבע | מידה | מק"ט | מגדר | במלאי | מחיר זהה לדף | הערות |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| trekomania | טרקומניה | 4148 | 2 | 100% | 0% | 15% | 47% | 38% | 40% | 98% | 5/5 |  |
| tzz | טקטיקל זון | 2986 | 2 | 100% | 0% | 21% | 20% | 91% | 12% | 100% | 5/5 | באנר הטבת מועדון "יותר" בדף; המחיר שנקלט הוא הרגיל |
| alpinestyle | אלפיין סטייל | 2488 | 2 | 100% | 77% | 29% | 26% | 5% | 20% | 99% | 5/5 |  |
| funkiershop | Funkier | 1807 | 2 | 100% | 0% | 21% | 55% | 9% | 43% | 93% | 5/5 |  |
| trekmarket | Trek Market | 1460 | 2 | 100% | 2% | 51% | 29% | 93% | 26% | 100% | 5/5 |  |
| newstar | ניו סטאר | 1454 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| sportyil | SPORTY.IL | 1410 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| purpleilat | Purple | 1402 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| sandisrael | Sand | 1381 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| gant | GANT | 1342 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| erroca | אירוקה | 1322 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| mastersport | מאסטר ספורט | 1222 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| annnafashion | אופנת אנה | 1199 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| rudi | רודי | 1184 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| francobane | Franco Bane | 1167 | 2 | | | | | | | | | טרם נסרקה לבדיקה |
| ricco | Ricco מותגים | 1157 |  | | | | | | | | | טרם נסרקה לבדיקה |
| tik4u | TIK4U | 1135 |  | | | | | | | | | טרם נסרקה לבדיקה |
| celio | סליו | 1120 |  | | | | | | | | | טרם נסרקה לבדיקה |
| orangeclub | OrangeClub | 1098 |  | | | | | | | | | טרם נסרקה לבדיקה |
| diesel | דיזל | 1092 |  | | | | | | | | | טרם נסרקה לבדיקה |
| uvsunway | SUNWAY | 1085 |  | | | | | | | | | טרם נסרקה לבדיקה |
| biktataor | בקתת העור | 1070 |  | | | | | | | | | טרם נסרקה לבדיקה |
| stor75 | STOR75 | 1055 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sportsokolov | ספורט סוקולוב | 1050 |  | | | | | | | | | טרם נסרקה לבדיקה |
| bianconero | ביאנקונרו | 1038 |  | | | | | | | | | טרם נסרקה לבדיקה |
| alter | אלטר | 1037 |  | | | | | | | | | טרם נסרקה לבדיקה |
| thenorthface | דה נורת' פייס | 1030 |  | | | | | | | | | טרם נסרקה לבדיקה |
| selabike | סלע בייק | 1000 |  | | | | | | | | | טרם נסרקה לבדיקה |
| nitichic | Niti Chic | 999 |  | | | | | | | | | טרם נסרקה לבדיקה |
| kiwikids | קיווי קידס (הוניגמן קידס) | 975 |  | | | | | | | | | טרם נסרקה לבדיקה |
| idosport | עידו ספורט | 973 |  | | | | | | | | | טרם נסרקה לבדיקה |
| nappa | NAPPA | 971 |  | | | | | | | | | טרם נסרקה לבדיקה |
| wind | פריגל | 928 |  | | | | | | | | | טרם נסרקה לבדיקה |
| brook36 | Brook 36 | 912 |  | | | | | | | | | טרם נסרקה לבדיקה |
| menzone | MenZone | 909 |  | | | | | | | | | טרם נסרקה לבדיקה |
| posh | POSH | 898 |  | | | | | | | | | טרם נסרקה לבדיקה |
| intersurf | אינטרסרף | 884 |  | | | | | | | | | טרם נסרקה לבדיקה |
| assafpelleg | אסף פלג | 860 |  | | | | | | | | | טרם נסרקה לבדיקה |
| leaderkids | לידר | 850 |  | | | | | | | | | טרם נסרקה לבדיקה |
| kbfashion | KB | 842 |  | | | | | | | | | טרם נסרקה לבדיקה |
| kalgav | קל גב | 841 |  | | | | | | | | | טרם נסרקה לבדיקה |
| saharashop | סהרה שופ | 826 |  | | | | | | | | | טרם נסרקה לבדיקה |
| vans | ואנס | 819 |  | | | | | | | | | טרם נסרקה לבדיקה |
| lamorin | Lamorin | 815 |  | | | | | | | | | טרם נסרקה לבדיקה |
| giliskateshop | גילי סקייטשופ | 806 |  | | | | | | | | | טרם נסרקה לבדיקה |
| readyonline | Ready Online | 796 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shiloronen | בוטיק שילה רונן | 787 |  | | | | | | | | | טרם נסרקה לבדיקה |
| udilevi | ספורט ישיר (אודי לוי) | 784 |  | | | | | | | | | טרם נסרקה לבדיקה |
| inspireint | אינספייר | 775 |  | | | | | | | | | טרם נסרקה לבדיקה |
| leejeans | Lee | 774 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sneakers | Sneakers | 768 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sockstohome | גרביים עד הבית | 761 |  | | | | | | | | | טרם נסרקה לבדיקה |
| galityaccoby | גלית יעקובי | 689 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shoesandwhos | Shoes & Who's | 688 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shreibers | גרבי שרייבר | 687 |  | | | | | | | | | טרם נסרקה לבדיקה |
| edith | Edith | 675 |  | | | | | | | | | טרם נסרקה לבדיקה |
| goluggage | גו לאגג' | 671 |  | | | | | | | | | טרם נסרקה לבדיקה |
| cameleon | קמיליון | 653 |  | | | | | | | | | טרם נסרקה לבדיקה |
| head | HEAD | 637 |  | | | | | | | | | טרם נסרקה לבדיקה |
| laborsa | לה בורסה | 636 |  | | | | | | | | | טרם נסרקה לבדיקה |
| brooks | ברוקס | 634 |  | | | | | | | | | טרם נסרקה לבדיקה |
| matzok | מצוק | 607 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sportstock | ספורט סטוק | 602 |  | | | | | | | | | טרם נסרקה לבדיקה |
| simplylove | בא מאהבה Simply Love | 594 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sportball | ספורטבול | 591 |  | | | | | | | | | טרם נסרקה לבדיקה |
| garmin | גרמין | 586 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shoestore | ShoeStore | 574 |  | | | | | | | | | טרם נסרקה לבדיקה |
| wranglerjeans | רנגלר | 572 |  | | | | | | | | | טרם נסרקה לבדיקה |
| mshoes | מרתף ההנעלה | 560 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shirahadasha | שירה חדשה | 559 |  | | | | | | | | | טרם נסרקה לבדיקה |
| arnakrishon | ארנקי ראשון | 545 |  | | | | | | | | | טרם נסרקה לבדיקה |
| playersix | PlayerSix | 540 |  | | | | | | | | | טרם נסרקה לבדיקה |
| spartatactical | ספרטה טקטיקל | 533 |  | | | | | | | | | טרם נסרקה לבדיקה |
| princessafashion | פרינססה | 529 |  | | | | | | | | | טרם נסרקה לבדיקה |
| embrya | אמבריא | 515 |  | | | | | | | | | טרם נסרקה לבדיקה |
| babybasic | Babybasic | 510 |  | | | | | | | | | טרם נסרקה לבדיקה |
| tamnoon | תמנון | 501 |  | | | | | | | | | טרם נסרקה לבדיקה |
| rabona | ראבונה | 490 |  | | | | | | | | | טרם נסרקה לבדיקה |
| operaltd | אופנת אופרה | 481 |  | | | | | | | | | טרם נסרקה לבדיקה |
| salomonsports | סלומון | 466 |  | | | | | | | | | טרם נסרקה לבדיקה |
| magicboardsco | מג'יק בורדס | 455 |  | | | | | | | | | טרם נסרקה לבדיקה |
| maccabi | חנות מכבי תל אביב | 435 |  | | | | | | | | | טרם נסרקה לבדיקה |
| icamp | I CAMP | 427 |  | | | | | | | | | טרם נסרקה לבדיקה |
| speedo | ספידו | 423 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shoes2u | Shoes2u | 408 |  | | | | | | | | | טרם נסרקה לבדיקה |
| roberto | Roberto | 408 |  | | | | | | | | | טרם נסרקה לבדיקה |
| mekimi | מקימי | 401 |  | | | | | | | | | טרם נסרקה לבדיקה |
| wilson | וילסון | 382 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sdebar | Sdebar | 378 |  | | | | | | | | | טרם נסרקה לבדיקה |
| ironfitness | IRON | 372 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shoes24 | Shoes24 | 372 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hadas | HADAS | 371 |  | | | | | | | | | טרם נסרקה לבדיקה |
| thestoreil | The Store | 364 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sneakerboxtlv | סניקרבוקס | 358 |  | | | | | | | | | טרם נסרקה לבדיקה |
| jomasport | Joma | 349 |  | | | | | | | | | טרם נסרקה לבדיקה |
| afarseck | אפרסק | 344 |  | | | | | | | | | טרם נסרקה לבדיקה |
| prettyballerinas | Pretty Ballerinas | 337 |  | | | | | | | | | טרם נסרקה לבדיקה |
| isravelo | Isravelo | 333 |  | | | | | | | | | טרם נסרקה לבדיקה |
| maayanshtub | מעיין שטוב | 331 |  | | | | | | | | | טרם נסרקה לבדיקה |
| bash | ba&sh | 323 |  | | | | | | | | | טרם נסרקה לבדיקה |
| salinka | Salinka | 321 |  | | | | | | | | | טרם נסרקה לבדיקה |
| gayaboutique | גאיה בוטיק | 300 |  | | | | | | | | | טרם נסרקה לבדיקה |
| almaonline | Alma | 300 |  | | | | | | | | | טרם נסרקה לבדיקה |
| aprilfashion | אפריל | 293 |  | | | | | | | | | טרם נסרקה לבדיקה |
| salinafashion | SALINA | 283 |  | | | | | | | | | טרם נסרקה לבדיקה |
| iritirit | אירית | 272 |  | | | | | | | | | טרם נסרקה לבדיקה |
| kisim | Kisim | 260 |  | | | | | | | | | טרם נסרקה לבדיקה |
| thesportshop | The Sport Shop | 258 |  | | | | | | | | | טרם נסרקה לבדיקה |
| reel | REEL | 251 |  | | | | | | | | | טרם נסרקה לבדיקה |
| comfortzoneboutique | קומפורט זון | 250 |  | | | | | | | | | טרם נסרקה לבדיקה |
| brachaonline | ברצ'ה | 250 |  | | | | | | | | | טרם נסרקה לבדיקה |
| surfo | Surf Cycle | 248 |  | | | | | | | | | טרם נסרקה לבדיקה |
| grassshoes | נעלי גראס | 245 |  | | | | | | | | | טרם נסרקה לבדיקה |
| totalfitness | טוטאל פיטנס | 228 |  | | | | | | | | | טרם נסרקה לבדיקה |
| orligolan | אורלי גולן | 204 |  | | | | | | | | | טרם נסרקה לבדיקה |
| bogart | בוגרט | 203 |  | | | | | | | | | טרם נסרקה לבדיקה |
| triumph | טריומף | 202 |  | | | | | | | | | טרם נסרקה לבדיקה |
| ringobag | Ringo | 200 |  | | | | | | | | | טרם נסרקה לבדיקה |
| padelzone | Padel Zone | 192 |  | | | | | | | | | טרם נסרקה לבדיקה |
| manhattango | מנהטן GO | 192 |  | | | | | | | | | טרם נסרקה לבדיקה |
| tortuga | טורטוגה | 181 |  | | | | | | | | | טרם נסרקה לבדיקה |
| bonbonfashion | בונבון | 168 |  | | | | | | | | | טרם נסרקה לבדיקה |
| nsports | NSPORTS | 164 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hagor | חגור | 158 |  | | | | | | | | | טרם נסרקה לבדיקה |
| justpadel | Just Padel | 155 |  | | | | | | | | | טרם נסרקה לבדיקה |
| vanzen | Vanzen & Friends | 136 |  | | | | | | | | | טרם נסרקה לבדיקה |
| mizuno | מיזונו | 135 |  | | | | | | | | | טרם נסרקה לבדיקה |
| tshsport | TSH Sport | 134 |  | | | | | | | | | טרם נסרקה לבדיקה |
| shoester | Shoester | 124 |  | | | | | | | | | טרם נסרקה לבדיקה |
| littleamore | Little Amore | 111 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hnr | HNR | 106 |  | | | | | | | | | טרם נסרקה לבדיקה |
| jansport | JanSport | 105 |  | | | | | | | | | טרם נסרקה לבדיקה |
| newsshoes | נעלי ניוז | 104 |  | | | | | | | | | טרם נסרקה לבדיקה |
| oritvezehava | אורית וזהבה | 97 |  | | | | | | | | | טרם נסרקה לבדיקה |
| yousport | YouSport | 94 |  | | | | | | | | | טרם נסרקה לבדיקה |
| morie | MORIÉ | 91 |  | | | | | | | | | טרם נסרקה לבדיקה |
| sman | S-MAN | 88 |  | | | | | | | | | טרם נסרקה לבדיקה |
| ifashop | חנות נבחרת ישראל | 82 |  | | | | | | | | | טרם נסרקה לבדיקה |
| dreamcatcher | Dreamcatcher | 79 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hadasaayash | SOLEIL הדסה עייש | 73 |  | | | | | | | | | טרם נסרקה לבדיקה |
| camptown | קאמפטאון | 65 |  | | | | | | | | | טרם נסרקה לבדיקה |
| salinafashion2 | סאלינה | 60 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hubboards | HUBBOARDS | 48 |  | | | | | | | | | טרם נסרקה לבדיקה |
| nefartiti | נפרטיטי | 46 |  | | | | | | | | | טרם נסרקה לבדיקה |
| hannypisante | חני פיזנטה | 44 |  | | | | | | | | | טרם נסרקה לבדיקה |

## אחרונות - כמעט בלי מאפיינים (קשה לחפש בהן)

| מפתח | חנות | מוצרים | אצווה | תמונה | מותג | צבע | מידה | מק"ט | מגדר | במלאי | מחיר זהה לדף | הערות |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mommyshop | הממלכה הקסומה MommyShop | 19484 | אחרונה | 100% | 0% | 0% | 0% | 100% | 38% | 30% | 5/5 | כמעט בלי מאפיינים (אין מותג, צבע, מידה), רק 30% במלאי, 19 אלף מוצרים - מכביד על השרת |
| zzol | ספורט אנד זול | 1679 | אחרונה | 100% | 0% | 0% | 0% | 100% | 6% | 89% | 5/5 | אין מותג, צבע, מידה או מגדר |
| arba4 | ארבע4 אאוטלט | 2605 | אחרונה | 100% | 0% | 0% | 3% | 100% | 67% | 100% | 5/5 | אין מותג, צבע או מידה |
| yamitsport | ימית ספורט | 1472 | אחרונה | 100% | 0% | 1% | 0% | 55% | 3% | 100% | 5/5 | אין מותג, צבע או מידה |

## צריכות סורק בכתיבת יד

| חנות | מצב |
|---|---|
| Terminal X (`terminalx.py`) | הסורק כתוב; צריך מגבלת זמן ארוכה יותר לחנות; לא רשום - אצל המשלב |
| Urbanica (`urbanica.py`) | כנ"ל |
| נייקי, ניו באלאנס, קסטרו, גולף, אלדו, קרטר'ס, אינטימה, גלי, דלתא, ריקושט ואחרות | כבר נרשמו בידי המשלב |

## כבויות - להחלטת בעל האתר (משלוח מחו"ל / חשד להעתקים / מוכר לא מאומת)

| מפתח | חנות | פועלת היום | משלוח | הסיבה |
|---|---|---|---|---|
| mallshoes | MallShoes קניון המותגים | כן | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://mallshoes.co.il/shop/nike-air-force-1-low-white/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 10/10; סימני תשלום: paypal, |
| footarmy | FootArmy | כן | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://footarmy.net/p/%d7%97%d7%9c%d7%99%d7%a4%d7%aa-%d7%99%d7%9c%d7%93%d7%99%d7%9d-%d7%a8%d7%99%d7%90%d7%9c-: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| sneakersonline | Sneakers Online | כן | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://sneakersonline.co.il/product/nike-air-jordan-bag-2/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 4/4; סימני תשלום: ביט, ת |
| fanshop | FanShop | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://www.fanshop.co.il/p/%d7%97%d7%95%d7%9c%d7%a6%d7%aa-%d7%9e%d7%a9%d7%97%d7%a7-%d7%90%d7%a8%d7%92%d7%a0%d: מחיר מוצג, כפתור הוספה לסל; סימני תשלום: |
| zolpo | זולפה | לא | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://zolpo.co.il/shop/%d7%9e%d7%95%d7%aa%d7%92%d7%99%d7%9d-outlet/guess/%d7%aa%d7%99%d7%a7-%d7%a6%d7%93-%d7: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| zaboos | Zaboos Sports | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 15/20 עם מחיר, מטבע ILS; דף מוצר https://zaboos.com/shop/%d7%9b%d7%9c%d7%9c%d7%99/%d7%94%d7%a4%d7%95%d7%a2%d7%9c-%d7%aa%d7%9c-%d7%90%d7%91%d7%9: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| walks | Walks | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://walks.co.il/product/adidas-campuse-grey-black-vojcs-wk/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 20/20. |
| minimog | minimog | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 18/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://minimog.co.il/product/on-cloudtilt-all-black-%d7%a0%d7%a2%d7%9c%d7%99-%d7%a1%d7%a4%d7%95%d7%a8%d7%98-%: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| mayers | MAYERS | לא | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://mayers.co.il/p/%d7%90%d7%93%d7%99%d7%93%d7%a1-%d7%a1%d7%9e%d7%91%d7%94/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 15/1 |
| newshoes | NewShoes | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://newshoes.co.il/product/nike-air-force-1/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 17/17; סימני תשלום: ביט, max. |
| shoesx | ShoesX | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://shoesx.co.il/product/nike-mind-001-black-%d7%9b%d7%a4%d7%9b%d7%a4%d7%99%d7%9d-%d7%a0%d7%99%d7%99%d7%a7: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| jerseyniho | ג'רזי ניחו | לא | לא ידוע | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://jerseyniho.com/product/mystery-retro-adults/: מחיר מוצג, כפתור קנייה לא זוהה ב-HTML, בחירת מידה/אפשרות; סימני תשלום: paypal, ביט, apple pay, goo |
| liberokits | ליברו | לא | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://www.liberokits.com/product/%d7%97%d7%95%d7%9c%d7%a6%d7%aa-%d7%9b%d7%93%d7%95%d7%a8%d7%92%d7%9c-%d7%91%: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/א |
| stepzone | STEPZONE | לא | כנראה מחו"ל | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://stepzone.co.il/p/%d7%90%d7%93%d7%99%d7%93%d7%a1-%d7%a1%d7%9e%d7%91%d7%94/: מחיר מוצג, כפתור הוספה לסל, בחירת מידה/אפשרות; וריאציות במלאי בדף: 15 |
| machsanhayevuan42 | מחסן היבואן 42 | לא | כנראה מהארץ | Shopify UCP (https://machsanhayevuan42.com/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 50/50 מוצרים עם וריאנט זמין, 129/310 מידות/וריאנטים זמינים, מטבע ILS. |
| platinexpress | פלטין אקספרס | לא | כנראה מהארץ | Shopify UCP (https://www.platinexpress.co.il/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 50/50 מוצרים עם וריאנט זמין, 231/406 מידות/וריאנטים זמינים, מטבע ILS. |
| sportxisrael | SportX | לא | כנראה מהארץ | Shopify UCP (https://sportx-israel.com/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 50/50 מוצרים עם וריאנט זמין, 287/288 מידות/וריאנטים זמינים, מטבע ILS. |
| thefutbolistacloset | The Futbolista Closet | לא | כנראה מהארץ | Shopify UCP (https://thefutbolistacloset.com/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 63/65 מוצרים עם וריאנט זמין, 512/522 מידות/וריאנטים זמינים, מטבע ILS. |
| penaltees | Penaltees | לא | כנראה מהארץ | Shopify UCP (https://penaltees.com/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 50/50 מוצרים עם וריאנט זמין, 152/152 מידות/וריאנטים זמינים, מטבע ILS. |
| hoopers | Hoopers | לא | כנראה מהארץ | Shopify UCP (https://hoopers.co.il/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 50/50 מוצרים עם וריאנט זמין, 248/273 מידות/וריאנטים זמינים, מטבע ILS. |
| jerseys | Jerseys | לא | כנראה מהארץ | Shopify UCP (https://www.jerseys.co.il/.well-known/ucp): יכולת checkout קיימת, משלוח (fulfillment) מוצהר; search_catalog: 52/52 מוצרים עם וריאנט זמין, 339/339 מידות/וריאנטים זמינים, מטבע ILS. |

שלוש מהן (mallshoes, footarmy, sneakersonline) פועלות היום - ההחלטה אצל בעל האתר.

## כבויות - בעיה במחיר או בקנייה

| מפתח | חנות | הסיבה |
|---|---|---|
| nofbendrimer | נוף בנדרימר | Store API: 20/20 ניתנים לרכישה, 20/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://www.nofbendrimer.co.il/shop/%d7%91%d7%95%d7%91%d7%95-%d7%a0%d7%9e%d7%95%d7%9a-%d7%a9%d7%97%d7%95%d7%a8: מחיר מוצג, כפתור הוספה לסל; סימני תשלום: ביט. |
| kettlebell | קטלבלס | Store API: 20/20 ניתנים לרכישה, 16/20 במלאי, 20/20 עם מחיר, מטבע ILS; דף מוצר https://kettlebell.co.il/product/j4/: מחיר מוצג, כפתור הוספה לסל. |

## כבויות - לא נבדקו עד הסוף (141)

רובן חנויות Shopify שחסמו בקשות אוטומטיות (429 / אתגר Cloudflare), ולכן דף המוצר לא נצפה. לא יופעלו עד בדיקה בדפדפן רגיל.

yodfat, propassion, evengear, zedekfashion, familyshoes, shoesonline, columbia, saucony, energym, ripcurl, elital, bashgal, fitbander, strongful, zsport, raven, juvactivewear, dpactivewear, deer, aztec, omersport, arosport, marsportwear, anjaly, yogastore, vlinksshop, talisport, dugit2, tennistore, smashitpadel, tennisguys, allforpadelisrael, bikesonline, zilkasport, lapidot, ultrawave, ghostpro, originals, nako, xtazy, adikastyle, twentyfourseven, maniajeans, noizz, shilav, storyonline, razili, ronenchen, commeilfaut, maskit, alembika, hagara, bananhot, gottex, nimrod, tevanaot, blundstone, daniellalehavi, nununuworld, afrodita, bonitademas, yaelorgad, pepejeans, cstyle, mazalhazut, icecube, addictonline, blueberrytlv, worker, replayjeans, kidichic, keds, hipsterstyle, flipperkids, blackandwhiteisrael, zamsh, bunique, bgoodonline, interfashion, femina, chozen, binaandbino, lorens, aimeetlv, elibitton, hannyklein, zoyaonline, candid, nine72, twentysix26, bringwear, zoharatights, celiadee, groovim, republicstore, tikhatikim, chilla, gentleman, avishagarbel, seestarz, monsoleiloutfit, adeline, gitydan, tamaraisrael, datiya, levitex, miainspiration, fashionclub, likaswimwear, noyka, almaola, morenad, bagly, bagstore, biagini, queensizefashion, mikai, monalizafashion, momafashion, galitafashion, storesisters, vamosfashion, avidoronline, bingoshoes, mrshoes, gertrudshop, diklakedem, mimosa, belleandsue, artwear, dalitpeer, gallerdesign, alefalef, marilen, glorykids, milushop, cicilya, laisla, motsesim, reefisrael, ortokal

