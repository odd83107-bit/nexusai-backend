# -*- coding: utf-8 -*-
"""20 multi-message conversations (3-4 messages). Expectations are the final state; dates use TODAY=2026-12-10/11 (a Thursday/Friday):
context must be kept and every change must update."""
CONVOS = [
    (['טיסה לרומא', 'בפסח', 'אנחנו 4', 'ומלון ליד הקולוסיאום'], {'intent': 'flight', 'dest': 'city:FCO', 'dep': '2027-04-22', 'ret': '2027-04-28', 'nights': 6, 'adults': 4, 'also': True}),
    (['מלון בפריז', 'מ-10 במרץ', '3 לילות', 'זוג ושני ילדים בני 5 ו-8'], {'intent': 'stay', 'dest': 'city:PAR', 'dep': '2027-03-10', 'ret': '2027-03-13', 'nights': 3, 'adults': 2, 'kids': 2, 'ages': [5, 8]}),
    (['טיסה לברצלונה', 'ב-5 במרץ', 'חזרה ב-12 במרץ', 'שני מבוגרים'], {'intent': 'flight', 'dest': 'city:BCN', 'dep': '2027-03-05', 'ret': '2027-03-12', 'nights': 7, 'adults': 2}),
    (['אני רוצה לטוס לאתונה', 'בסוף ינואר', 'לשבוע', 'לשלושה'], {'intent': 'flight', 'dest': 'city:ATH', 'dep': '2027-01-25', 'ret': '2027-02-01', 'nights': 7, 'adults': 3}),
    (['מלון באילת', 'לסופש', 'עם בריכה', 'זוג עם תינוק'], {'intent': 'stay', 'dest': 'city:ETM', 'dep': '2026-12-11', 'ret': '2026-12-12', 'nights': 1, 'adults': 2, 'inf': 1, 'amenities': ['POOL']}),
    (['טיסה ללונדון ב-1 באפריל', 'חזרה ב-8', 'ישירה בלבד', 'מחלקת עסקים'], {'intent': 'flight', 'dest': 'city:LON', 'dep': '2027-04-01', 'ret': '2027-04-08', 'nights': 7, 'adults': 1, 'direct': True, 'cabin': 'business'}),
    (['טיסה לפראג', 'ב-10 בפברואר', 'כיוון אחד', 'תוסיף חזרה ב-14'], {'intent': 'flight', 'dest': 'city:PRG', 'dep': '2027-02-10', 'ret': '2027-02-14', 'nights': 4, 'adults': 1}),
    (['מלון בבודפשט 3 לילות מ-5 במרץ', 'ל-4 אנשים', 'הכל כלול', 'תוסיף טיסה'], {'intent': 'flight', 'dest': 'city:BUD', 'dep': '2027-03-05', 'ret': '2027-03-08', 'nights': 3, 'adults': 4, 'also': True, 'boards': ['AI']}),
    (['טיסה לרומא 3-8 במרץ', 'תשנה לברלין', 'ומה לגבי פראג?', 'לשניים'], {'intent': 'flight', 'dest': 'city:PRG', 'dep': '2027-03-03', 'ret': '2027-03-08', 'nights': 5, 'adults': 2}),
    (['מלון בטבריה', 'לשבת', "עם ג'קוזי", 'זוג'], {'intent': 'stay', 'dest': 'city:TIB', 'dep': '2026-12-11', 'ret': '2026-12-12', 'nights': 1, 'adults': 2}),
    (['טיסה לדובאי', 'בפברואר', 'לשבוע', 'תקציב 800 דולר'], {'intent': 'flight', 'dest': 'city:DXB', 'nights': 7, 'adults': 1, 'month': '2027-02', 'budget': 800}),
    (['חופשה בפריז', 'בפסח', 'אנחנו זוג', 'טיסה ומלון'], {'intent': 'flight', 'dest': 'city:PAR', 'dep': '2027-04-22', 'ret': '2027-04-28', 'nights': 6, 'adults': 2, 'also': True}),
    (['טיסה לאמסטרדם ב-3 במרץ חזרה ב-8', 'אחרי 18:00', 'בלי מזוודה', 'ל-3 אנשים'], {'intent': 'flight', 'dest': 'city:AMS', 'dep': '2027-03-03', 'ret': '2027-03-08', 'nights': 5, 'adults': 3, 'baggage': 'none', 'tout': ('18:00', '23:59')}),
    (['מלון בלונדון', 'מ-1 באפריל ל-5 באפריל', 'זוג וילד בן 6', 'עוד לילה'], {'intent': 'stay', 'dest': 'city:LON', 'dep': '2027-04-01', 'ret': '2027-04-06', 'nights': 5, 'adults': 2, 'kids': 1, 'ages': [6]}),
    (['טיסה לווינה', 'ב-15 בינואר', 'חזרה אחרי שבוע', 'אולי בפברואר'], {'intent': 'flight', 'dest': 'city:VIE', 'nights': 7, 'adults': 1, 'month': '2027-02'}),
    (['מלון בים המלח', 'ל-2 לילות', 'מ-20 בינואר', 'עם ספא'], {'intent': 'stay', 'dest': 'city:DSE', 'dep': '2027-01-20', 'ret': '2027-01-22', 'nights': 2, 'adults': 2, 'amenities': ['SPA']}),
    (['טיסה לניו יורק', 'ב-3 באפריל', 'חזרה ב-12 באפריל', 'בלי הילדים'], {'intent': 'flight', 'dest': 'city:NYC', 'dep': '2027-04-03', 'ret': '2027-04-12', 'nights': 9, 'adults': 1}),
    (['אני צריך מלון בבודפשט', 'ליומיים', 'מ-5 במרץ', 'זוג'], {'intent': 'stay', 'dest': 'city:BUD', 'dep': '2027-03-05', 'ret': '2027-03-07', 'nights': 2, 'adults': 2}),
    (['טיסה לאתונה ב-21 בינואר חזרה ב-25', 'תוסיף מלון', 'עוד שני לילות', 'לארבעה'], {'intent': 'flight', 'dest': 'city:ATH', 'dep': '2027-01-21', 'ret': '2027-01-27', 'nights': 6, 'adults': 4, 'also': True}),
    (['טיסה לליסבון', 'במרץ', 'לשבוע', 'אנחנו שלושה'], {'intent': 'flight', 'dest': 'city:LIS', 'nights': 7, 'adults': 3, 'month': '2027-03'}),
]
