"""Regulation classes for the pharma vertical (pharmacy, cosmetics, perfume, personal care, baby care, health).

RESEARCH, NOT LEGAL ADVICE. `classify(title, category)` names the regulation class of a product; `allowed(cls)` says
whether that class enters the catalogue. The owner decided on 2026-12-10 (actolyx does not sell, it links to licensed
stores): supplements, non-prescription medicines, infant formula, medical devices and equipment, and dermo-cosmetics /
treatment-claim products are INCLUDED; prescription medicines and medical cannabis stay OUT.

ONE PLACE TO SWITCH A CLASS ON OR OFF: the `ENABLED` table below. Every crawler writes the class of a regulated
product into `Product.specs` as `reg:<class>`, so the index can also hide or review a class without a re-crawl.

Classes
  ok              cosmetics, perfume, hair / skin / oral / body care, hygiene, deodorant, sun protection,
                  baby wash and diapers, make-up, nail care, shaving
  supplement      vitamins, minerals, omega, probiotics, herbal capsules, "תוסף תזונה"
  otc             non-prescription medicines and their forms (drops, syrups, lozenges)
  device          thermometers, blood-pressure / glucose meters, tests, plasters, lenses, orthopaedics
  infant_formula  breast-milk substitutes (marketing rules apply, see pharma-discovery.md)
  treatment       the title promises treatment of a disease ("לטיפול ב..." + a disease)
  biocide         mosquito repellents, disinfectants (not decided by the owner: off)
  rx              prescription medicine                                    -> always out
  cannabis        medical cannabis, CBD                                    -> always out
  adult           condoms, sex toys (not part of the task)                 -> off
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
_BIOCIDE = re.compile(r"דוחה? יתושים|נגד יתושים|דוחה? חרקים|קוטל חרקים|חומר חיטוי|ספריי חיטוי")

# The switchboard. True = the class enters the catalogue (tagged `reg:<class>`); False = left out.
ENABLED = {
    "ok": True,
    "supplement": True,        # owner's decision 2026-12-10
    "otc": True,               # owner's decision 2026-12-10
    "device": True,            # owner's decision 2026-12-10
    "infant_formula": True,    # owner's decision 2026-12-10
    "treatment": True,         # dermo-cosmetics and treatment-claim products, owner's decision 2026-12-10
    "biocide": False,          # not decided
    "adult": False,            # not part of the task
    "rx": False,               # never
    "cannabis": False,         # never
}
REGULATED = ("supplement", "otc", "device", "infant_formula", "treatment", "biocide")


def allowed(cls: str) -> bool:
    return bool(ENABLED.get(cls, False))


def tag(cls: str) -> str:
    """The note a crawler adds to `specs` for a regulated product ("" for ordinary products)."""
    return "reg:" + cls if cls in REGULATED else ""


# category path words (store's own category text) that put a whole category outside "ok"
CATEGORY_OUT = (
    ("health/medicines", "otc"), ("תרופות", "otc"), ("health/supplements", "supplement"), ("תוספי תזונה", "supplement"),
    ("natural-health", "supplement"), ("medical-devices", "device"), ("medical-equipment", "device"),
    ("measuring-and-testing", "device"), ("first-aid", "device"), ("orthopedics", "device"), ("respiratory", "device"),
    ("incontinence", "device"), ("contact-lenses", "device"), ("lice", "treatment"), ("cannabis", "cannabis"),
    ("sexual-wellness", "adult"), ("medication-accessories", "otc"), ("para-medical", "device"),
    ("mosquitoes-repellent", "biocide"), ("דוחי יתושים", "biocide"), ("optics", "device"), ("אופטיקה", "device"),
    ("אורטופדיה", "device"), ("מכשור רפואי", "device"), ("ויטמינים", "supplement"), ("מוצרי בית מרקחת", "otc"),
    ("מזון תינוקות", "ok"),
)


def classify(title: str, category: str = "") -> str:
    """Return "ok" or the regulation class that keeps the product out of the catalogue (see the module text)."""
    text = f"{title or ''} {category or ''}"
    low = (category or "").lower()
    if _RX.search(text):
        return "rx"
    if _CANNABIS.search(text) or "cannabis" in low:
        return "cannabis"
    if _ADULT.search(text):
        return "adult"
    if _FORMULA.search(title or ""):
        return "infant_formula"
    for part, cls in CATEGORY_OUT:
        if part in low and cls != "ok":
            return cls
    if _BIOCIDE.search(text):
        return "biocide"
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
