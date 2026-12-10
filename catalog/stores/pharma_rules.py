"""Regulation classes for the pharma vertical (pharmacy, cosmetics, perfume, personal care, baby care).

RESEARCH, NOT LEGAL ADVICE. The classes follow `pharma-discovery.md` (section "regulation"). A crawler calls
`classify(title, category)`; only "ok" products enter the catalogue. Everything else is left out until the owner
has a lawyer's opinion (supplement / otc / device / infant_formula / treatment) or for good (rx / adult / cannabis).

Classes
  ok              cosmetics, perfume, hair / skin / oral / body care, hygiene, deodorant, sun protection,
                  baby wash and diapers, make-up, nail care, shaving (not medical)
  supplement      vitamins, minerals, omega, probiotics, herbal capsules, "תוסף תזונה"      -> needs a lawyer's opinion
  otc             non-prescription medicines and their forms (drops, syrups, lozenges)     -> needs a lawyer's opinion
  device          thermometers, blood-pressure / glucose meters, tests, plasters, lenses   -> needs a lawyer's opinion
  infant_formula  breast-milk substitutes (Israeli law restricts their marketing)           -> needs a lawyer's opinion
  treatment       the title promises treatment of a disease ("לטיפול ב..." + a disease)    -> needs a lawyer's opinion
  rx              prescription medicine (never sold by a shop's open catalogue)             -> stays out
  adult           condoms, sex toys                                                         -> out of scope
"""
from __future__ import annotations

import re

_RX = re.compile(r"מרשם רופא|במרשם|לפי מרשם|\bRx\b")
_OTC = re.compile(
    r"אקמול|אקסמול|פרצטמול|נורופן|אדוויל|דקסמול|אופטלגין|איבופרופן|קלריטין|זירטק|לוראטדין|אומפרזול|לוסק|רניטק|גביסקון|"
    r"סטרפסילס|סטרפסיל|טיפות (?:עיניים|אוזניים|אף)|תרסיס לאף|תרסיס לגרון|סירופ|סרופ שיעול|פסטילי|אנטי[- ]?היסטמין|"
    r"ללא מרשם|תרופה|תרופות|משחה (?:נגד|לטיפול)|קרם לטיפול|אלרגיה|ויקס|קמילוזן|חומצות קיבה|נוגד כאב|משכך כאבים|"
    r"פנדול|אספירין|מיקרולקס|משלשל|גלולות|מרחץ עיניים|דמעות מלאכותיות|אוריקס|ספריי לאף")
_SUPP = re.compile(
    r"ויטמין|ויטמינים|אומגה|פרוביוטי|תוסף תזונה|תוספי תזונה|תוסף מזון|מולטי ?ויטמין|מגנזיום|סידן|אבץ|ברזל|מלטונין|קורקומין|"
    r"אשוואגנדה|ספירולינה|כמוסות|כמוסה|טבליות|טבליה|קפליות|קפסולות|ג'ל(?:י|ים) (?:ויטמין|לעיסה)|"
    r"קולגן (?:לשתייה|שתיה|אבקה|ל?שתיה)|קראטין (?:לשתייה)|אבקת חלבון|ג'ינסנג|אכינצאה|"
    r"\bomega\b|\bvitamin\b|\bprobiotic", re.I)
_DEVICE = re.compile(
    r"מד ?חום|מדחום|מד לחץ דם|מד סוכר|סטריפים|בדיקת הריון|בדיקת ביוץ|בדיקה ביתית|בדיקת קורונה|בדיקת אנטיגן|עדשות מגע|"
    r"נוזל לעדשות|תחבושת(?! היגיינית)|תחבושות(?! היגייניות)|פלסטר|פלסטרים|חבישה|גזה|סד |מגן ברך|מגן קרסול|מסכת (?:פנים )?רפואית|"
    r"N95|משאף|נבולייזר|מכשיר שמיעה|משאבת חלב|מוצצי? חזה|ציפוי פטמות|פד(?:ים)? הנקה|מכשיר (?:לחץ|סוכר)|מד חמצן|אוקסימטר|"
    r"גרב(?:י)? (?:לחץ|ורידים)|קביים|הליכון רפואי|כרית חימום רפואית|מזרק|מחט")
_FORMULA = re.compile(r"תמ\"ל|תמ״ל|תרכובת|נוטרילון|מטרנה|סימילאק|אפטמיל|פורמולה לתינוקות|תחליף חלב אם|\bformula\b|\bNutrilon\b|\bSimilac\b", re.I)
_TREAT = re.compile(
    r"לטיפול ב(?:אקזמה|פטרת|פטרייה|יבלות|הרפס|פסוריאזיס|כינים|כוויות|דלקת|פצעים|אקנה קשה)|אנטיביוטי|נגד פטרת|נגד פטרייה|נגד כינים|"
    r"נגד יבלות|נגד הרפס|חיטוי פצעים|מחטא פצעים|ציטרוסיל|בטאדין|סטרואיד")
_ADULT = re.compile(r"קונדום|קונדומים|ויברטור|דילדו|מסאג'? ארוטי|חומר סיכה|לוביקנט|צעצוע מין")
_CANNABIS = re.compile(r"קנאביס|קנביס|CBD|THC")

# category path words (store's own category text) that put a whole category outside "ok"
CATEGORY_OUT = (
    ("health/medicines", "otc"), ("תרופות", "otc"), ("health/supplements", "supplement"), ("תוספי תזונה", "supplement"),
    ("natural-health", "supplement"), ("medical-devices", "device"), ("medical-equipment", "device"),
    ("measuring-and-testing", "device"), ("first-aid", "device"), ("orthopedics", "device"), ("respiratory", "device"),
    ("incontinence", "device"), ("contact-lenses", "device"), ("lice", "treatment"), ("cannabis", "cannabis"),
    ("sexual-wellness", "adult"), ("medication-accessories", "otc"), ("para-medical", "device"),
)


def classify(title: str, category: str = "") -> str:
    """Return "ok" or the regulation class that keeps the product out of the catalogue (see the module text)."""
    text = f"{title or ''} {category or ''}"
    low = (category or "").lower()
    for part, cls in CATEGORY_OUT:
        if part in low:
            return cls
    if _RX.search(text):
        return "rx"
    if _CANNABIS.search(text):
        return "cannabis"
    if _ADULT.search(text):
        return "adult"
    if _FORMULA.search(text):
        return "infant_formula"
    if _TREAT.search(text):
        return "treatment"
    if _OTC.search(text):
        return "otc"
    if _DEVICE.search(text):
        return "device"
    if _SUPP.search(text):
        return "supplement"
    return "ok"
