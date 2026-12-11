# Data sources and licences

| File | Content | Source | Licence |
|---|---|---|---|
| `places.py` | ~60 cities/airports (IATA codes), 30 countries, Israeli regions, Hebrew names and spellings | Written by hand for actolyx. IATA codes are public facts. | Our own work. No third-party file is bundled. |
| (reference only) | OurAirports `airports.csv` | https://ourairports.com/data/ | Public domain; use it to extend the list later (not copied here). |

Hebrew spellings/aliases are our own list of common spellings and typos; extend `places.py` when logs show new ones.


## מלונות בישראל — בדיקת מקורות נוספים (11.12.2026)

* **Hotellook / Travelpayouts:** סגור. תוכנית השותפים נסגרה ב-20.10.2025, ה-API כבוי ולא מחזיר נתונים (https://support.travelpayouts.com/hc/en-us/articles/29534131568530-FAQ-on-the-closure-of-Hotellook). לא מקור.
* **קטלוג Bazak** (https://bazak.ai/.well-known/ard.json): שרתי MCP פתוחים של dapaz, fattal, israir, keter (+gb, nl), ophir, wallashops, zap. מלונות — רק פתאל (כבר מחובר). אין שרת של ישרוטל, דן, לאונרדו (שייך לפתאל), רויאל ביץ' ואחרים.
* **ישרוטל:** אין API ציבורי ואין MCP; robots.txt אוסר חיפוש (`/search-results/`, `SearchQuery`). אין גישה אוטומטית — קישור עמוק לדף שלהם בלבד, אם נמצא פורמט קישור ללא חיפוש.
* **נשארים:** קישורי Booking / Expedia / Google Hotels (כבר), ורשימת 491 מלונות מ-OSM (ללא מחירים).
