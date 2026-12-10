<div dir="rtl">

# קו בסיס — שאילתות כלליות (bare_queries)

נמדד ב-2026-12-10 עם `catalog/tests/bare_queries.py`, 713 שאילתות (66 ערכים ידניים עם נרדפים וביטויים מבהירים; השאר: כל סוג וכל מותג וקו מוצר).
איך נבחרו: (1) כל מילה דו-משמעית שהבעלים הזכיר ועוד כ-50 שמצאתי בקטלוג; (2) לכל אחד מ-199 סוגי החשמל עד שלושה שמות של מילה או שתיים, ורק שמות שמופיעים לפחות 25 פעם בכותרות (שמות שאף מוכר לא כותב נפסלו);
(3) 120 מותגים לבד (מותגי חשמל עם 120 מוצרים ומעלה); (4) 22 קווי מוצר ("אייפון", "ps5"). חמישה סוגים עם פחות מ-8 מוצרים לא נבדקים.
אחרי בדיקה בעין מול האתר החי (כ-40 מילים, כותרות ולא ציונים) תוקנו הטבלה והמסווג: כבל חשמל לפי מטר, גריל אוורור, לוחות כתיבה לילדים ורישומי שירות ("החלפת …") אינם המוצר;
כותרת "<חלק> ל<מכשיר>" נחשבת אביזר; מותג לבד נבדק מול סוגי המוצרים העיקריים שלו; מותג שכל מוצריו אביזרים (OtterBox) פטור; שמות נדירים ונרדפים לא אמיתיים הוסרו.
הסיווג של התוצאות הוא לפי הכותרת (`taxonomy/title_type.py`) ולכן יש בו רעש קטן (כותרות בלי שם סוג נספרות ככישלון).

א' הוא קוד העבודה המקומי (`catalog/index.py` מהעץ, בקטלוג המלא); ב' הוא האתר החי כרגע.


## א. מנוע העבודה המקומי

`python catalog/tests/bare_queries.py catalog.db`

**544 מתוך 713 עוברות (76.3%)**, סף 90%.

| קטגוריה | עוברות | סה"כ | אחוז |
|---|---|---|---|
| brand lines | 12 | 22 | 54.5% |
| brands | 77 | 120 | 64.2% |
| cameras | 16 | 24 | 66.7% |
| ambiguous words | 74 | 105 | 70.5% |
| computers | 46 | 62 | 74.2% |
| clarified phrases | 64 | 84 | 76.2% |
| general words | 10 | 13 | 76.9% |
| phones_wearables | 32 | 41 | 78.0% |
| smart_home | 22 | 28 | 78.6% |
| office | 25 | 31 | 80.6% |
| tv_audio | 30 | 36 | 83.3% |
| home_care | 6 | 7 | 85.7% |
| gaming | 12 | 14 | 85.7% |
| large_appliances | 30 | 33 | 90.9% |
| climate | 23 | 25 | 92.0% |
| small_kitchen | 47 | 50 | 94.0% |
| personal_care | 17 | 17 | 100.0% |
| tools_extra | 1 | 1 | 100.0% |

### 30 הגרועות

| שאילתה | קטגוריה | למה נכשלה | סוגי 5 הראשונות (* = אביזר/חלק) | שתי הכותרות הראשונות |
|---|---|---|---|---|
| האייר | brands | 0 מ-8 עם המותג | smart_tag air_fryer - smart_tag smart_tag | אייר טאג Apple AirTag – יחידה אחת ; אייר פרייר דיגיטלי 7.5 ליטר עם חלון צפ |
| טלוויזיות | ambiguous words | הראשונה: monitor* | monitor* - monitor* remote_control remote_control | ערכת ניקוי למסכים וטלוויזיות - כולל מב ; שירות התקנה קירית כולל מתקן קיר עבור מ |
| כרטיס מתנה | clarified phrases | הראשונה: memory_card | memory_card gpu gpu memory_card memory_card | כרטיס זיכרון Sandisk Ultra Micro SD 32 ; כרטיס מסך Gigabyte Radeon RX 9060 XT G |
| כרטיס סים | clarified phrases | הראשונה: cable* | cable* tablet smartphone* cable* | מודול סלולרי 3G תומך 2 כרטיסי סים, מסו ; טאבלט סמסונג Galaxy Tab S6 Lite 2022 / |
| מאוורר למחשב | clarified phrases | הראשונה: fan* | fan* pc_cooling* fan* fan* fan* | מאוורר למחשב נייד HP Compaq CQ510 CQ51 ; מאוורר למעבד למחשב נייד לנובו Lenovo L |
| מדפסות | ambiguous words | הראשונה: cable | cable ink_toner printer* cable printer* | כבל USB 2.0 Type A ל-Type B – אורך 1.5 ; לרכישת ראשי דיו למדפסות לחצו כאן |
| מחולל | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מחולל החלודה 5 ליטר rust spirit ; מחולל לחות אולטראסוני מקצועי 12 ק"ג לש |
| מטגנת | ambiguous words | 0 מ-3 הראשונות מהסוג | coffee_grinder meat_grinder coffee_grinder coffee_grinder coffee_grinder | מטחנת קפה ותבלינים מעוצבת ; מטחנת בשר מידאה Midea דגם MJ-MM5001W |
| מטחנות | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מטחנות מלח פלפל חשמליות מבית NAKIRI ; פולי גרינד אבקה לניקוי מטחנות קפה Puly |
| מערכת | ambiguous words | הראשונה: tv* | tv* - - camera* - | מערכת תאורה לטלוויזיות "65-"55 TV Back ; NINJA DETECT מערכת עיבוד מזון עוצמתית  |
| מקרנים | ambiguous words | 0 מ-3 הראשונות מהסוג | - tripod* projector* projector* projector* | השכרת מחשבים ניידים, מקרנים וטלפונים ס ; מעמד חצובה 1.5 מטר מתכוונן ונייד למחשב |
| עדשות | cameras | הראשונה: lens* | lens* security_camera cable lens* screen_protector | משקפי מגן פנורמיות עדשות שקופות ; מצלמת אבטחה חכמה עם 2 עדשות Tapo C246D |
| עדשות למצלמה | cameras | הראשונה: lens* | lens* camera* screen_protector lens* camera* | מגן עדשות למצלמה Ivory Mobile המותאם ל ; מגן מלא למצלמה לאייפון 17 פרו מקס כסוף |
| פלטת אינדוקציה | clarified phrases | 0 מ-3 הראשונות מהסוג | - - - | פלטת אינדוקציה פאנל טאצ' בעברית דגם 44 ; פלטת אינדוקציה פאנל טאצ' בעברית Morphy |
| קונסולות | ambiguous words | הראשונה: cable | cable gaming_headset* desktop* keyboard* gaming_headset* | כבל קונסול Gold Touch CH-CONSOLE-C USB ; אוזניות גיימינג Glorious GHS Eternal R |
| שואב ואקום | clarified phrases | הראשונה: vacuum | vacuum robot_vacuum robot_vacuum vacuum vacuum | שואב אבק שיאומי אלחוטי Xiaomi Vacuum C ; שואב אבק רובוטי Anker Eufy Robot Vacuu |
| תחנת כוח | smart_home | 0 מ-3 הראשונות מהסוג | - dock_hub - dock_hub dock_hub | תחנת טעינה ChargePlay Quad 2 HyperX ; תחנת עגינה CUDY CS700 Dual 4K 10 Gbps  |
| תחנת כח | smart_home | 0 מ-3 הראשונות מהסוג | - dock_hub - dock_hub dock_hub | תחנת טעינה ChargePlay Quad 2 HyperX ; תחנת עגינה CUDY CS700 Dual 4K 10 Gbps  |
| מערכת מצלמות | clarified phrases | הראשונה: security_camera* | security_camera* camera camera security_camera* - | מערכת הקלטה DVR אנלוגית היברידית ל2+4  ; מערכת הקלטה לשמונה מצלמות Provision 5m |
| מצלמת אינטרנט | computers | 0 מ-3 הראשונות מהסוג | - security_camera - security_camera security_camera | מצלמת גוף HD לתיעוד וידאו וקול ; מצלמת אבטחה חיצונית Xiaomi Outdoor Cam |
| משחק לנינטנדו | gaming | הראשונה: console* | console* console console* console* console* | משחק Instant Sports Paradise – Nintend ; Donkey Kong Bananza – Nintendo Switch  |
| xbox | brand lines | הראשונה: gift_card* | gift_card* headphones racing_wheel console* console | Xbox Gift Card 100ILS ; אוזניות RAZER BlackShark V3 X HyperSpe |
| כוננים | ambiguous words | הראשונה: dock_hub | dock_hub - - ssd ssd | תחנת עגינה 5Gbps ל-2 כוננים 2.5″/3.5″  ; שרת אחסון NAS Synology DiskStation DS2 |
| מסכים | ambiguous words | 0 מ-3 הראשונות מהסוג | - monitor* desktop desktop* cable | 3 מסכות צבעוניות מבד לילדים ; זרוע שולחנית ל4 מסכים LDT57-C04 LUMI |
| סיר | ambiguous words | 0 מ-3 הראשונות מהסוג | - air_fryer - - microwave | סיר לילה לילדים ; סיר טיגון ללא שמן נינג'ה Ninja Double  |
| זיכרון נייד | computers | 0 מ-3 הראשונות מהסוג | - ram ram - usb_flash | זכרון נייד Acer UM310 USB 3.2 Gen1 – ב ; זיכרון לנייד Lexar DDR5 SODIMM 16GB 56 |
| מקפיא שוכב | clarified phrases | הראשונה: freezer | freezer freezer freezer chest_freezer freezer | מקפיא/מקרר שוכב 200 ליטר לבן ECO EURO  ; מקפיא/מקרר שוכב - 508 ליטר Midea MDRC6 |
| דיפיוזר | climate | הראשונה: humidifier* | humidifier* humidifier* humidifier hair_dryer humidifier* | דיפיוזר אוניברסלי למייבש שיער ; דיפיוזר אוניברסלי לפן |
| מאוורר למעבד | computers | הראשונה: fan* | fan* pc_cooling fan* fan* fan* | מאוורר למחשב נייד HP Compaq CQ510 CQ51 ; מאוורר למעבד Antec C400 |
| מכונה | ambiguous words | 1 מ-3 הראשונות מהסוג | - - washing_machine - - | מכונה להכנת פופקורן 1200W Ivory Pop לש ; BabylissMen MT992 מכונה לעיצוב זקן נטע |

### כל הכשלונות (169)

- האייר (brands): 0 מ-8 עם המותג — smart_tag air_fryer - smart_tag
- טלוויזיות (ambiguous words): הראשונה: monitor* — monitor* - monitor* remote_control
- כרטיס מתנה (clarified phrases): הראשונה: memory_card — memory_card gpu gpu memory_card
- כרטיס סים (clarified phrases): הראשונה: cable* — cable* tablet smartphone* cable*
- מאוורר למחשב (clarified phrases): הראשונה: fan* — fan* pc_cooling* fan* fan*
- מדפסות (ambiguous words): הראשונה: cable — cable ink_toner printer* cable
- מחולל (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מטגנת (ambiguous words): 0 מ-3 הראשונות מהסוג — coffee_grinder meat_grinder coffee_grinder coffee_grinder
- מטחנות (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מערכת (ambiguous words): הראשונה: tv* — tv* - - camera*
- מקרנים (ambiguous words): 0 מ-3 הראשונות מהסוג — - tripod* projector* projector*
- עדשות (cameras): הראשונה: lens* — lens* security_camera cable lens*
- עדשות למצלמה (cameras): הראשונה: lens* — lens* camera* screen_protector lens*
- פלטת אינדוקציה (clarified phrases): 0 מ-3 הראשונות מהסוג — - - -
- קונסולות (ambiguous words): הראשונה: cable — cable gaming_headset* desktop* keyboard*
- שואב ואקום (clarified phrases): הראשונה: vacuum — vacuum robot_vacuum robot_vacuum vacuum
- תחנת כוח (smart_home): 0 מ-3 הראשונות מהסוג — - dock_hub - dock_hub
- תחנת כח (smart_home): 0 מ-3 הראשונות מהסוג — - dock_hub - dock_hub
- מערכת מצלמות (clarified phrases): הראשונה: security_camera* — security_camera* camera camera security_camera*
- מצלמת אינטרנט (computers): 0 מ-3 הראשונות מהסוג — - security_camera - security_camera
- משחק לנינטנדו (gaming): הראשונה: console* — console* console console* console*
- xbox (brand lines): הראשונה: gift_card* — gift_card* headphones racing_wheel console*
- כוננים (ambiguous words): הראשונה: dock_hub — dock_hub - - ssd
- מסכים (ambiguous words): 0 מ-3 הראשונות מהסוג — - monitor* desktop desktop*
- סיר (ambiguous words): 0 מ-3 הראשונות מהסוג — - air_fryer - -
- זיכרון נייד (computers): 0 מ-3 הראשונות מהסוג — - ram ram -
- מקפיא שוכב (clarified phrases): הראשונה: freezer — freezer freezer freezer chest_freezer
- דיפיוזר (climate): הראשונה: humidifier* — humidifier* humidifier* humidifier hair_dryer
- מאוורר למעבד (computers): הראשונה: fan* — fan* pc_cooling fan* fan*
- מכונה (ambiguous words): 1 מ-3 הראשונות מהסוג — - - washing_machine -
- מעמד לטלפון (phones_wearables): 1 מ-3 הראשונות מהסוג — phone_holder smartphone* console* smartphone*
- מעמד למסך (office): הראשונה: phone_holder — phone_holder monitor* monitor_arm monitor*
- סטיילוס (phones_wearables): 1 מ-3 הראשונות מהסוג — stylus stylus* stylus* stylus*
- שעונים (ambiguous words): הראשונה: monitor* — monitor* smartwatch cable charger
- מטען נייד (clarified phrases): הראשונה: charger — charger charger charger power_bank
- tablet (phones_wearables): הראשונה: phone_case* — phone_case* - tablet tablet
- גימבל (cameras): 1 מ-3 הראשונות מהסוג — gimbal gimbal* gimbal* gimbal
- טלפון כשר (clarified phrases): 1 מ-3 הראשונות מהסוג — feature_phone smartphone smartphone smartphone
- מיקרופונים (cameras): 1 מ-3 הראשונות מהסוג — microphone speaker* party_speaker party_speaker
- נינגה גריל (small_kitchen): 1 מ-3 הראשונות מהסוג — air_fryer grill_electric grill_electric grill_electric
- פלטת גריל (clarified phrases): הראשונה: grill_electric* — grill_electric* grill_electric gas_grill* gas_grill*
- רב שקע (smart_home): 1 מ-3 הראשונות מהסוג — - extension_cord - -
- מגן מצלמה (phones_wearables): הראשונה: lens* — lens* lens* lens* screen_protector
- galaxy (brand lines): 1 מ-3 הראשונות מהסוג — smartwatch smartphone stylus* tablet
- printer (office): 1 מ-3 הראשונות מהסוג — printer instant_camera printer_3d ink_toner*
- גלקסי (brand lines): 1 מ-3 הראשונות מהסוג — smartwatch smartphone stylus* tablet
- מייצב (cameras): הראשונה: gimbal* — gimbal* gimbal* gimbal gimbal*
- מכונת שטיפה (home_care): 1 מ-3 הראשונות מהסוג — floor_washer shaver pressure_washer floor_washer
- מקפיא תעשייתי (large_appliances): 1 מ-3 הראשונות מהסוג — display_fridge freezer freezer freezer
- מקרר לרכב (clarified phrases): 1 מ-3 הראשונות מהסוג — car_fridge refrigerator refrigerator refrigerator
- סוללה (ambiguous words): הראשונה: batteries* — batteries* batteries* batteries power_bank
- כירים (ambiguous words): 0 מ-3 הראשונות מהסוג — cooktop cooktop cooktop cooktop
- ויטרינה (large_appliances): 1 מ-3 הראשונות מהסוג — display_fridge refrigerator refrigerator mini_fridge
- מתג חכם (smart_home): 1 מ-3 הראשונות מהסוג — - smart_plug - smart_plug
- קירור למעבד (computers): הראשונה: cpu* — cpu* pc_cooling pc_cooling* pc_cooling
- שואב שוטף (clarified phrases): הראשונה: robot_vacuum — robot_vacuum vacuum floor_washer vacuum
- שולחן כתיבה (office): הראשונה: desk* — desk* desk desk* desk
- תיק מחשב (computers): הראשונה: laptop* — laptop* laptop* laptop_bag laptop*
- apple watch (brand lines): הראשונה: watch_band* — watch_band* smartwatch smartwatch watch_band*
- כביסה (ambiguous words): הראשונה: dryer* — dryer* dryer washing_machine -
- מיבש (ambiguous words): הראשונה: hair_dryer — hair_dryer dryer dryer hair_dryer
- מייבש (ambiguous words): הראשונה: hair_dryer — hair_dryer dryer dryer hair_dryer
- מייבשים (ambiguous words): הראשונה: hair_dryer — hair_dryer dryer dryer hair_dryer
- מסנן אוויר (climate): 25% מ-8 מהסוג — air_purifier air_purifier air_purifier* air_purifier*
- מפצל (computers): 25% מ-8 מהסוג — extension_cord dock_hub dock_hub extension_cord
- סלולר (phones_wearables): 25% מ-8 מהסוג — smartphone sim_card smartphone cable
- פד לעכבר (computers): הראשונה: mouse* — mouse* mouse_pad mouse_pad mouse*
- רמקולים למחשב (tv_audio): הראשונה: speaker* — speaker* speaker speaker speaker*
- כונן חיצוני (clarified phrases): הראשונה: dock_hub — dock_hub external_drive - -
- מפסק חכם (smart_home): 1 מ-3 הראשונות מהסוג — - smart_plug - -
- סוללות (ambiguous words): הראשונה: batteries* — batteries* batteries batteries* batteries
- רצועה (general words): 1 מ-3 הראשונות מהסוג — - - watch_band watch_band
- anker (brands): אביזר בשלוש הראשונות — charger power_station charger speaker
- universe (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — coffee_grinder food_processor air_cooler fan
- לנובו (brands): אביזר בשלוש הראשונות — - mouse* headphones* ssd*
- keyboard (computers): 37% מ-8 מהסוג — keyboard keyboard mouse* keyboard*
- lg oled (brand lines): 37% מ-8 מהסוג — monitor tv tv monitor
- גופרו (brand lines): הראשונה: phone_case — phone_case action_camera action_camera action_camera
- טלפונים (ambiguous words): 37% מ-8 מהסוג — smartphone smartphone smartphone* tripod*
- מזגנים (ambiguous words): 37% מ-8 מהסוג — air_conditioner remote_control air_conditioner remote_control
- מסך מחשב (clarified phrases): הראשונה: monitor* — monitor* monitor monitor monitor*
- מקרר ויטרינה (clarified phrases): הראשונה: refrigerator — refrigerator display_fridge display_fridge refrigerator
- קירור נוזלי (computers): 37% מ-8 מהסוג — pc_cooling pc_cooling* pc_cooling pc_cooling*
- מקלדות (general words): 40% מ-8 מהסוג — keyboard keyboard keyboard* keyboard*
- playstation (brand lines): הראשונה: gift_card — gift_card gaming_headset console console
- זרוע לטלוויזיה (tv_audio): 1 מ-3 הראשונות מהסוג — tv_mount tv* tv* tv_mount
- כיסא משרדי (office): 1 מ-3 הראשונות מהסוג — office_chair gaming_chair gaming_chair office_chair
- כרטיסי זיכרון (computers): 1 מ-3 הראשונות מהסוג — all_in_one memory_card memory_card* memory_card
- מאוורר למארז (computers): 1 מ-3 הראשונות מהסוג — pc_cooling fan fan pc_cooling
- עט מגע (phones_wearables): 1 מ-3 הראשונות מהסוג — stylus stylus* stylus* stylus
- פלייסטיישן (brand lines): הראשונה: gift_card — gift_card gaming_headset console console
- שעונים חכמים (phones_wearables): הראשונה: monitor* — monitor* smartwatch cable smartwatch
- תג איתור (phones_wearables): הראשונה: smart_tag* — smart_tag* smart_tag - smart_tag
- soundbar (tv_audio): 50% מ-8 מהסוג — monitor soundbar soundbar remote_control
- זרוע למסך (office): 50% מ-8 מהסוג — monitor_arm monitor* monitor_arm monitor_arm
- כבל מאריך (clarified phrases): 50% מ-8 מהסוג — extension_cord extension_cord extension_cord* extension_cord
- מחשב מורכב (computers): 50% מ-8 מהסוג — desktop ram* desktop ram*
- מקרן (ambiguous words): 50% מ-8 מהסוג — projector soundbar projector soundbar
- משחק ps5 (gaming): הראשונה: console* — console* video_game video_game console*
- משטח לעכבר (clarified phrases): הראשונה: mouse* — mouse* mouse_pad mouse_pad mouse*
- סים (phones_wearables): 50% מ-8 מהסוג — sim_card sim_card sim_card* sim_card
- שואב רובוטי (clarified phrases): 50% מ-8 מהסוג — robot_vacuum robot_vacuum vacuum robot_vacuum
- תאורה חכמה (smart_home): 50% מ-8 מהסוג — smart_bulb smart_bulb alarm_sensor smart_bulb
- למינציה (office): הראשונה: laminator* — laminator* laminator laminator laminator
- מסך טלוויזיה (clarified phrases): הראשונה: monitor — monitor tv tv tv
- משטח עכבר (computers): הראשונה: mouse* — mouse* mouse_pad mouse_pad mouse*
- beko (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — cooktop dishwasher dryer cooktop
- braun (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - chopper shaver -
- canon (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - camera - tripod
- delonghi (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — toaster coffee_machine microwave coffee_machine
- dreame (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - coffee_machine vacuum hair_dryer
- fujicom (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - tv freezer -
- graetz (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — fan_heater shabbat_plate fan kettle
- hemilton (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — coffee_grinder portable_cooktop mixer iron
- hyundai (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — portable_cooktop mini_fridge cooktop iron
- lenovo (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - monitor - cable
- midea (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater oven range_hood fan
- morphy richards (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hand_blender microwave toaster_oven toaster
- philips (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — shaver iron - hand_blender
- selmor (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater - deep_fryer emergency_light
- sony (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — console - - console
- xiaomi (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - monitor robot_vacuum -
- אסוס (brands): אביזר בשלוש הראשונות — laptop_bag batteries* desktop charger
- בקו (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — cooktop dishwasher dryer cooktop
- בראון (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - chopper shaver -
- ברוויל (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — coffee_grinder juicer microwave toaster
- גרמין (brands): אביזר בשלוש הראשונות — smartwatch charger cable -
- גרץ (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — fan_heater portable_cooktop microwave hand_mixer
- דלונגי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — toaster coffee_machine microwave coffee_machine
- דרימי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — iron coffee_machine robot_vacuum electric_toothbrush
- וואל (brands): אביזר בשלוש הראשונות — - hair_clipper hair_clipper* hair_clipper*
- יונדאי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — epilator radiator floor_washer landline_phone
- מזגן (ambiguous words): 1 מ-3 הראשונות מהסוג — portable_ac air_conditioner central_ac portable_ac
- מידאה (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater oven range_hood fan
- מכשיר טיגון (small_kitchen): 1 מ-3 הראשונות מהסוג — deep_fryer air_fryer air_fryer deep_fryer
- מצלמות (ambiguous words): 1 מ-3 הראשונות מהסוג — action_camera camera webcam action_camera
- מקרר תצוגה (large_appliances): 1 מ-3 הראשונות מהסוג — display_fridge refrigerator refrigerator display_fridge
- סוני (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — console - - console
- סיר טיגון (small_kitchen): 1 מ-3 הראשונות מהסוג — air_fryer air_fryer deep_fryer deep_fryer
- סלמור (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater - - emergency_light
- פיליפס (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — shaver iron - hand_blender
- קאסו (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — milk_frother - coffee_machine milk_frother
- שיאומי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - monitor robot_vacuum -
- שעון (ambiguous words): 37% מ-8 מהסוג — smartwatch smartwatch smartwatch -
- מיקרופון דש (cameras): הראשונה: microphone* — microphone* microphone microphone microphone*
- עדשה (general words): הראשונה: lens* — lens* lens lens lens*
- צג (computers): הראשונה: cable* — cable* monitor monitor monitor
- מסנן (ambiguous words): 50% מ-8 מהסוג — air_purifier air_purifier air_purifier -
- מקררים (ambiguous words): 50% מ-8 מהסוג — refrigerator refrigerator refrigerator display_fridge
- ספק כוח למחשב (clarified phrases): 50% מ-8 מהסוג — psu psu psu psu*
- קיט מצלמה (cameras): 50% מ-8 מהסוג — camera camera camera camera
- תנורים (ambiguous words): 50% מ-8 מהסוג — oven oven oven space_heater
- kindle (brand lines): הראשונה: tripod* — tripod* ereader ereader ereader
- בקר (ambiguous words): הראשונה: smart_plug* — smart_plug* controller controller controller
- בקרים (ambiguous words): הראשונה: smart_plug* — smart_plug* controller controller controller
- זוג רמקולים (tv_audio): הראשונה: speaker* — speaker* hifi hifi hifi
- כרטיס רשת (computers): הראשונה: laptop* — laptop* network_switch network_switch network_switch
- מקרן נייד (tv_audio): הראשונה: projector* — projector* projector projector projector
- מתאם רשת (computers): הראשונה: cable — cable network_switch network_switch network_switch
- סאונדבר (tv_audio): הראשונה: soundbar* — soundbar* soundbar soundbar soundbar
- קינדל (brand lines): הראשונה: tripod* — tripod* ereader ereader ereader
- רחפן (cameras): הראשונה: drone* — drone* drone drone drone
- apple (brands): אביזר בשלוש הראשונות — phone_case smartphone smartphone cable
- garmin (brands): אביזר בשלוש הראשונות — alarm_sensor* smartwatch smartwatch alarm_sensor*
- wahl (brands): אביזר בשלוש הראשונות — hair_clipper* hair_clipper shaver hair_styler
- westinghouse (brands): אביזר בשלוש הראשונות — ceiling_fan remote_control ceiling_fan ceiling_fan
- אפל (brands): אביזר בשלוש הראשונות — phone_case smartphone smartphone cable
- קנון (brands): אביזר בשלוש הראשונות — ink_toner camera camera ink_toner
- רובורוק (brands): אביזר בשלוש הראשונות — robot_vacuum* floor_washer floor_washer floor_washer

## ב. האתר החי

`python catalog/tests/bare_queries.py --live https://51-17-133-113.sslip.io`

**465 מתוך 713 עוברות (65.2%)**, סף 90%.

| קטגוריה | עוברות | סה"כ | אחוז |
|---|---|---|---|
| brand lines | 3 | 22 | 13.6% |
| brands | 46 | 120 | 38.3% |
| ambiguous words | 54 | 105 | 51.4% |
| cameras | 14 | 24 | 58.3% |
| computers | 42 | 62 | 67.7% |
| phones_wearables | 29 | 41 | 70.7% |
| gaming | 10 | 14 | 71.4% |
| clarified phrases | 62 | 84 | 73.8% |
| general words | 10 | 13 | 76.9% |
| office | 24 | 31 | 77.4% |
| smart_home | 22 | 28 | 78.6% |
| tv_audio | 29 | 36 | 80.6% |
| home_care | 6 | 7 | 85.7% |
| large_appliances | 29 | 33 | 87.9% |
| climate | 22 | 25 | 88.0% |
| small_kitchen | 46 | 50 | 92.0% |
| personal_care | 16 | 17 | 94.1% |
| tools_extra | 1 | 1 | 100.0% |

### 30 הגרועות

| שאילתה | קטגוריה | למה נכשלה | סוגי 5 הראשונות (* = אביזר/חלק) | שתי הכותרות הראשונות |
|---|---|---|---|---|
| apple watch | brand lines | הראשונה: smartwatch* | smartwatch* smartwatch* smartwatch* watch_band* watch_band* | UGREEN Magnetic Charging Module for Ap ; PureGear Bands 3 pack Set for Apple Wa |
| garmin | brands | 0 מ-8 עם המותג | smartwatch smartwatch smartwatch smartwatch smartwatch | Lemon Jelly Fenix Slide -כפכפי פלטפורמ ; Lemon Jelly Fenix Slide -כפכפי פלטפורמ |
| ipad | brand lines | הראשונה: stylus | stylus stylus stylus stylus stylus | עט מגע טאץ' עם מחזיק לסמארטפון ואייפד  ; עט מגע טאץ' עם מחזיק לסמארטפון ואייפד  |
| אייפד | brand lines | הראשונה: stylus | stylus stylus stylus stylus stylus | עט מגע טאץ' עם מחזיק לסמארטפון ואייפד  ; עט מגע טאץ' עם מחזיק לסמארטפון ואייפד  |
| גרמין | brands | 0 מ-8 עם המותג | smartwatch smartwatch smartwatch smartwatch smartwatch | Lemon Jelly Fenix Slide -כפכפי פלטפורמ ; Lemon Jelly Fenix Slide -כפכפי פלטפורמ |
| דיסק | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | דיסק פיבר שחור C "4.5 גרעינים שונים ; דיסק חיתוך ברזל DLX 4.5 – 1/8 גמל שריד |
| האייר | brands | 0 מ-8 עם המותג | smart_tag smart_tag smart_tag smart_tag smart_tag | אייר טאג אפל יחידה אחת Apple AirTag (2 ; אייר טאג Apple AirTag 2 |
| טאבלט | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | טאבלט ציור וכתיבה 10" שחור דיגיטלי עם  ; טאבלט ציור וכתיבה 10" כחול דיגיטלי עם  |
| טאבלטים | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | טאבלט ציור וכתיבה 10" שחור דיגיטלי עם  ; טאבלט ציור וכתיבה 10" כחול דיגיטלי עם  |
| טלוויזיות | ambiguous words | הראשונה: monitor* | monitor* - monitor* remote_control remote_control | ערכת ניקוי למסכים וטלוויזיות - כולל מב ; שירות התקנה קירית כולל מתקן קיר עבור מ |
| כביסה | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | גלגל לחבל כביסה גלגל פלוס 500304 ; גלגל כביסה פלסטיק |
| כרטיס מתנה | clarified phrases | 0 מ-3 הראשונות מהסוג | - - laptop* memory_card memory_card | כרטיס קרבה מייפייר כרטיסי קרבה HIKVISI ; כרטיס קול חיצוני USB 2.0 וירטואלי 7.1  |
| כרטיס סים | clarified phrases | הראשונה: cable* | cable* tablet smartphone* cable* | מודול סלולרי 3G תומך 2 כרטיסי סים, מסו ; טאבלט סמסונג Galaxy Tab S6 Lite 2022 / |
| מאוורר למחשב | clarified phrases | הראשונה: fan* | fan* fan* fan* fan* fan* | מאוורר למחשב נייד HP Compaq CQ510 CQ51 ; מאוורר למחשב נייד אייסר (לאייסר) Acer  |
| מדפסות | ambiguous words | הראשונה: cable | cable ink_toner printer* cable printer* | כבל USB 2.0 Type A ל-Type B – אורך 1.5 ; לרכישת ראשי דיו למדפסות לחצו כאן |
| מחולל | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מחולל החלודה 5 ליטר rust spirit ; מחולל לחות אולטראסוני מקצועי 3 ק"ג לשע |
| מטגנת | ambiguous words | 0 מ-3 הראשונות מהסוג | coffee_grinder coffee_grinder coffee_grinder - - | מטחנת תבלינים מזכוכית מכסה פלסטיק ; מטחנת קפה ותבלינים EL-2002 150W אלקטרו |
| מטחנות | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מטחנות מלח פלפל חשמליות מבית NAKIRI ; פולי גרינד אבקה לניקוי מטחנות קפה Puly |
| מיבש | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מייבש כלים פלסטיק קטן 8.5 36 סמ ; מייבש כלים פלסטיק קטן כולל מגש 36.5/30 |
| מייבש | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מייבש כלים פלסטיק קטן 8.5 36 סמ ; מייבש כלים פלסטיק קטן כולל מגש 36.5/30 |
| מייבשים | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מייבש כלים פלסטיק קטן 8.5 36 סמ ; מייבש כלים פלסטיק קטן כולל מגש 36.5/30 |
| מכונה | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | מכונה להכנת פופקורן 1200W Ivory Pop לש ; מכונה לעיצוב זקן של פיליפס PHILIPS BT1 |
| מערכת | ambiguous words | הראשונה: presenter* | presenter* smartphone* - - - | מערכת שעות מחיק מגנטי + טוש ללוח מחיק  ; מערכת פילטרים מקצועית לסמארטפון NiSi P |
| מצלמת וידאו | cameras | 0 מ-3 הראשונות מהסוג | - webcam webcam security_camera webcam | מצלמת גוף HD לתיעוד וידאו וקול ; מצלמת רשת Full HD 1080P עם מיקרופונים  |
| מקרנים | ambiguous words | 0 מ-3 הראשונות מהסוג | - tripod* projector* projector* projector* | השכרת מחשבים ניידים, מקרנים וטלפונים ס ; מעמד חצובה 1.5 מטר מתכוונן ונייד למחשב |
| סיר | ambiguous words | 0 מ-3 הראשונות מהסוג | - - - - - | סיר לילה לילדים ; סיר הגשה נירוסטה ידיות זהב 17 ס״מ Drea |
| עדשות למצלמה | cameras | הראשונה: lens* | lens* screen_protector lens* camera* camera* | מגן עדשות למצלמה Ivory Mobile המותאם ל ; מגן זכוכית מלא למצלמה לאייפון אייר להג |
| פלטת אינדוקציה | clarified phrases | 0 מ-3 הראשונות מהסוג | - - - | פלטת אינדוקציה פאנל טאצ' בעברית דגם 44 ; פלטת אינדוקציה פאנל טאצ' בעברית Morphy |
| קונסולות | ambiguous words | 0 מ-3 הראשונות מהסוג | monitor cable keyboard* gaming_headset* gaming_headset* | מגני מסך למשפחת קונסולות Nintendo Swit ; כבל קונסול Gold Touch CH-CONSOLE-C USB |
| שואב ואקום | clarified phrases | הראשונה: vacuum | vacuum vacuum vacuum vacuum vacuum | שואב אבק אלחוטי עוצמתי – NY-6610 VACUU ; שואב אבק אלחוטי שיאומי נטען נייד Xiaom |

### כל הכשלונות (248)

- apple watch (brand lines): הראשונה: smartwatch* — smartwatch* smartwatch* smartwatch* watch_band*
- garmin (brands): 0 מ-8 עם המותג — smartwatch smartwatch smartwatch smartwatch
- ipad (brand lines): הראשונה: stylus — stylus stylus stylus stylus
- אייפד (brand lines): הראשונה: stylus — stylus stylus stylus stylus
- גרמין (brands): 0 מ-8 עם המותג — smartwatch smartwatch smartwatch smartwatch
- דיסק (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- האייר (brands): 0 מ-8 עם המותג — smart_tag smart_tag smart_tag smart_tag
- טאבלט (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- טאבלטים (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- טלוויזיות (ambiguous words): הראשונה: monitor* — monitor* - monitor* remote_control
- כביסה (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- כרטיס מתנה (clarified phrases): 0 מ-3 הראשונות מהסוג — - - laptop* memory_card
- כרטיס סים (clarified phrases): הראשונה: cable* — cable* tablet smartphone* cable*
- מאוורר למחשב (clarified phrases): הראשונה: fan* — fan* fan* fan* fan*
- מדפסות (ambiguous words): הראשונה: cable — cable ink_toner printer* cable
- מחולל (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מטגנת (ambiguous words): 0 מ-3 הראשונות מהסוג — coffee_grinder coffee_grinder coffee_grinder -
- מטחנות (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מיבש (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מייבש (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מייבשים (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מכונה (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- מערכת (ambiguous words): הראשונה: presenter* — presenter* smartphone* - -
- מצלמת וידאו (cameras): 0 מ-3 הראשונות מהסוג — - webcam webcam security_camera
- מקרנים (ambiguous words): 0 מ-3 הראשונות מהסוג — - tripod* projector* projector*
- סיר (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- עדשות למצלמה (cameras): הראשונה: lens* — lens* screen_protector lens* camera*
- פלטת אינדוקציה (clarified phrases): 0 מ-3 הראשונות מהסוג — - - -
- קונסולות (ambiguous words): 0 מ-3 הראשונות מהסוג — monitor cable keyboard* gaming_headset*
- שואב ואקום (clarified phrases): הראשונה: vacuum — vacuum vacuum vacuum vacuum
- שעון (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- שעונים (ambiguous words): אין תוצאות — 
- תחנת כוח (smart_home): הראשונה: dock_hub — dock_hub dock_hub dock_hub dock_hub
- תחנת כח (smart_home): הראשונה: dock_hub — dock_hub dock_hub dock_hub dock_hub
- iphone (brand lines): 0 מ-3 הראשונות מהסוג — headphones headphones headphones smartphone
- lg oled (brand lines): 0 מ-3 הראשונות מהסוג — monitor monitor monitor monitor
- printer (office): הראשונה: camera* — camera* cable cable printer
- tablet (phones_wearables): הראשונה: stylus — stylus stylus smartphone* smartphone*
- vivobook (brand lines): הראשונה: laptop* — laptop* laptop* fan* fan*
- אייפון (brand lines): 0 מ-3 הראשונות מהסוג — headphones headphones headphones smartphone
- זוג רמקולים (tv_audio): הראשונה: hifi* — hifi* hifi* hifi* hifi*
- זיכרון (ambiguous words): 0 מ-3 הראשונות מהסוג — - - usb_flash -
- זכרון (ambiguous words): 0 מ-3 הראשונות מהסוג — - - usb_flash -
- מסנן (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- משחק לנינטנדו (gaming): הראשונה: console* — console* console* console* console*
- עדשות (cameras): הראשונה: lens* — lens* lens* screen_protector screen_protector
- galaxy (brand lines): 0 מ-3 הראשונות מהסוג — monitor monitor monitor smartphone
- גלקסי (brand lines): 0 מ-3 הראשונות מהסוג — monitor monitor monitor smartphone
- טלפון (ambiguous words): הראשונה: landline_phone — landline_phone landline_phone landline_phone landline_phone
- מייצב (cameras): הראשונה: gimbal* — gimbal* gimbal* gimbal* gimbal*
- פלטת גריל (clarified phrases): הראשונה: grill_electric* — grill_electric* gas_grill* gas_grill* gas_grill*
- רצועה (general words): 0 מ-3 הראשונות מהסוג — - - - -
- כבל (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- כבלים (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - -
- כונן (ambiguous words): 0 מ-3 הראשונות מהסוג — usb_flash usb_flash - -
- מערכת מצלמות (clarified phrases): הראשונה: security_camera* — security_camera* security_camera* - camera*
- מצלמות אבטחה (smart_home): הראשונה: cable* — cable* remote_control psu security_camera
- רמקולים רצפתיים (tv_audio): 0 מ-3 הראשונות מהסוג — speaker speaker speaker hifi
- xbox (brand lines): 1 מ-3 הראשונות מהסוג — console console* console* console*
- דיפיוזר (climate): הראשונה: humidifier* — humidifier* humidifier* humidifier hair_dryer
- מסכים (ambiguous words): הראשונה: cable — cable monitor microwave microwave
- מקרן (ambiguous words): 1 מ-3 הראשונות מהסוג — projector space_heater space_heater space_heater
- סלולרי (phones_wearables): 1 מ-3 הראשונות מהסוג — smartphone phone_case headphones screen_protector
- soundbar (tv_audio): 0 מ-3 הראשונות מהסוג — speaker remote_control monitor soundbar
- מיקרופון (cameras): הראשונה: microphone* — microphone* microphone* microphone* microphone
- שולחן עבודה (office): 0 מ-3 הראשונות מהסוג — - - - -
- mouse (computers): הראשונה: mouse_pad — mouse_pad mouse mouse* mouse
- playstation (brand lines): 1 מ-3 הראשונות מהסוג — console console* console* console
- זיכרון נייד (computers): 1 מ-3 הראשונות מהסוג — usb_flash - - -
- טלפון כשר (clarified phrases): הראשונה: smartphone — smartphone feature_phone smartphone smartphone
- מעמד לטלפון (phones_wearables): הראשונה: smartphone* — smartphone* smartphone* phone_holder phone_holder
- מעמד למסך (office): הראשונה: monitor* — monitor* monitor_arm monitor* phone_holder
- פלייסטיישן (brand lines): 1 מ-3 הראשונות מהסוג — console console* console* console
- תיק מחשב (computers): 1 מ-3 הראשונות מהסוג — laptop_bag laptop* laptop* laptop*
- projector (tv_audio): הראשונה: projector* — projector* projector* projector* projector
- גריל (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - grill_electric
- גרילים (ambiguous words): 0 מ-3 הראשונות מהסוג — - - - grill_electric
- הגה (general words): הראשונה: racing_wheel* — racing_wheel* racing_wheel* racing_wheel* racing_wheel
- טבעת חכמה (phones_wearables): הראשונה: smartphone* — smartphone* smartphone* smartphone* fitness_band
- כרטיס (ambiguous words): 0 מ-3 הראשונות מהסוג — - - laptop* memory_card
- זרוע למסך (office): הראשונה: monitor* — monitor* monitor* monitor_arm monitor*
- מאוורר למעבד (computers): הראשונה: fan* — fan* fan* pc_cooling pc_cooling
- מגן (ambiguous words): 1 מ-3 הראשונות מהסוג — - smartphone* screen_protector screen_protector
- מחשב נייח (clarified phrases): 1 מ-3 הראשונות מהסוג — desktop ram* ram* desktop
- מיקרופונים (cameras): 1 מ-3 הראשונות מהסוג — microphone speaker* party_speaker party_speaker
- מסך (ambiguous words): 1 מ-3 הראשונות מהסוג — monitor monitor* monitor* monitor*
- מסך טלוויזיה (clarified phrases): הראשונה: monitor — monitor monitor tv monitor
- מקרר ויטרינה (clarified phrases): הראשונה: refrigerator — refrigerator refrigerator display_fridge mini_fridge
- נינגה גריל (small_kitchen): הראשונה: pizza_oven* — pizza_oven* air_fryer grill_electric grill_electric
- ספק כוח למחשב (clarified phrases): הראשונה: charger — charger psu psu* psu
- רמקול (ambiguous words): הראשונה: speaker* — speaker* speaker* speaker speaker
- רמקולים (ambiguous words): הראשונה: speaker* — speaker* speaker* speaker speaker
- שואב שוטף (clarified phrases): הראשונה: vacuum — vacuum robot_vacuum floor_washer vacuum
- כירים (ambiguous words): 0 מ-3 הראשונות מהסוג — cooktop cooktop cooktop cooktop
- גויסטיק (gaming): 1 מ-3 הראשונות מהסוג — controller controller* - controller
- גימבל (cameras): הראשונה: gimbal* — gimbal* gimbal gimbal* gimbal
- כונן חיצוני (clarified phrases): 1 מ-3 הראשונות מהסוג — external_drive - - dock_hub
- מחשב מורכב (computers): 1 מ-3 הראשונות מהסוג — desktop ram* ram* ram*
- מחשב מיני (computers): 1 מ-3 הראשונות מהסוג — desktop ram* ram* ram*
- מקפיא תעשייתי (large_appliances): 1 מ-3 הראשונות מהסוג — display_fridge freezer freezer display_fridge
- מקרר לרכב (clarified phrases): 1 מ-3 הראשונות מהסוג — car_fridge refrigerator refrigerator refrigerator
- משחק ps5 (gaming): הראשונה: console* — console* console* video_game video_game
- מתג חכם (smart_home): 1 מ-3 הראשונות מהסוג — - smart_plug - smart_plug
- שולחן כתיבה (office): הראשונה: desk* — desk* desk* desk desk
- מצלמה (ambiguous words): 0 מ-3 הראשונות מהסוג — webcam webcam camera* camera
- macbook (brand lines): 25% מ-8 מהסוג — laptop fan* laptop ssd*
- כוננים (ambiguous words): הראשונה: dock_hub — dock_hub ssd ssd -
- למינציה (office): 25% מ-8 מהסוג — laminator laminator* laminator laminator*
- מקבוק (brand lines): 25% מ-8 מהסוג — laptop fan* laptop ssd*
- פד לעכבר (computers): 25% מ-8 מהסוג — mouse_pad mouse_pad mouse* mouse*
- תנור (ambiguous words): 25% מ-8 מהסוג — oven space_heater oven space_heater
- תנורים (ambiguous words): 25% מ-8 מהסוג — oven space_heater oven space_heater
- ps5 (brand lines): 1 מ-3 הראשונות מהסוג — psu console console* console*
- מיקרופון דש (cameras): 1 מ-3 הראשונות מהסוג — microphone microphone* microphone* microphone
- מפסק חכם (smart_home): 1 מ-3 הראשונות מהסוג — smart_plug - - -
- מקפיא שוכב (clarified phrases): הראשונה: freezer — freezer chest_freezer freezer freezer
- שולחן משרדי (office): 1 מ-3 הראשונות מהסוג — - desk - -
- anker (brands): אביזר בשלוש הראשונות — charger - - -
- asus (brands): אביזר בשלוש הראשונות — laptop* cable ssd ssd
- beko (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — kettle cooktop cooktop cooktop
- bosch (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hand_mixer coffee_grinder coffee_grinder hand_mixer
- braun (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - hair_clipper
- delonghi (brands): אביזר בשלוש הראשונות — coffee_machine* - coffee_grinder fan_heater
- dji (brands): אביזר בשלוש הראשונות — - phone_holder lens action_camera
- dreame (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - hair_styler hair_dryer vacuum
- fujicom (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - -
- graetz (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — fan_heater fan_heater kettle kettle
- haier (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — microwave microwave microwave microwave
- hemilton (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — coffee_grinder iron coffee_grinder coffee_grinder
- hyundai (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — iron hand_mixer hair_clipper hand_blender
- midea (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — fan_heater fan_heater fan fan
- normande (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — coffee_grinder kettle iron hand_mixer
- roborock (brands): אביזר בשלוש הראשונות — robot_vacuum* robot_vacuum* vacuum* floor_washer
- samsung (brands): אביזר בשלוש הראשונות — laptop cable laptop cable
- sauter (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — portable_cooktop blender toaster kettle
- sony (brands): אביזר בשלוש הראשונות — lens* memory_card memory_card headphones
- אל גי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — -
- אסוס (brands): אביזר בשלוש הראשונות — network_switch* laptop* laptop* laptop*
- בוש (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hand_mixer coffee_grinder coffee_grinder hand_mixer
- בלנדר מקצועי (small_kitchen): 0 מ-3 הראשונות מהסוג — hand_blender hand_blender hand_blender hand_blender
- בקו (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — kettle cooktop cooktop cooktop
- בראון (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - hair_clipper
- ברוויל (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - coffee_machine*
- גורניה (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — kettle kettle kettle kettle
- גרץ (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — toaster fan_heater hand_mixer hand_blender
- דאבו (brands): אביזר בשלוש הראשונות — - hand_blender mixer* milk_frother
- דיסק קשיח (computers): 0 מ-3 הראשונות מהסוג — external_drive external_drive external_drive external_drive
- דלונגי (brands): אביזר בשלוש הראשונות — coffee_machine* - coffee_grinder fan_heater
- דרימי (brands): אביזר בשלוש הראשונות — robot_vacuum* robot_vacuum* robot_vacuum* robot_vacuum*
- וואל (brands): אביזר בשלוש הראשונות — hair_clipper* hair_clipper* hair_clipper* hair_clipper*
- יוניברס (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — toaster toaster - kettle
- לנובו (brands): אביזר בשלוש הראשונות — - mouse* headphones* ssd*
- מדפסת (ambiguous words): 0 מ-3 הראשונות מהסוג — label_printer label_printer label_printer label_printer
- מזגן נסתר (climate): 0 מ-3 הראשונות מהסוג — air_conditioner air_conditioner air_conditioner air_conditioner
- מידאה (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — fan_heater fan_heater fan fan
- מיקסר מקצועי (small_kitchen): 0 מ-3 הראשונות מהסוג — hand_mixer hand_mixer hand_mixer hand_mixer
- מצלמות (ambiguous words): 0 מ-3 הראשונות מהסוג — webcam action_camera webcam action_camera
- נורמנדה (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — kettle iron kettle iron
- סאוטר (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — sandwich_maker sandwich_maker citrus_juicer sandwich_maker
- סוני (brands): אביזר בשלוש הראשונות — lens* memory_card memory_card headphones
- סמסונג (brands): אביזר בשלוש הראשונות — laptop cable laptop cable
- פוגיקום (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hair_clipper hair_dryer hair_styler mini_fridge
- פנסוניק (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - -
- קאסו (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — milk_frother milk_frother microwave microwave
- קנון (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - - -
- keyboard (computers): 37% מ-8 מהסוג — keyboard keyboard mouse* keyboard*
- גופרו (brand lines): הראשונה: phone_case — phone_case action_camera action_camera remote_control
- טלפונים (ambiguous words): 37% מ-8 מהסוג — smartphone smartphone tripod* -
- מכונת שטיפה (home_care): 37% מ-8 מהסוג — floor_washer floor_washer pressure_washer pressure_washer
- סטיילוס (phones_wearables): הראשונה: stylus* — stylus* stylus stylus tablet*
- סלולר (phones_wearables): 37% מ-8 מהסוג — smartphone smartphone sim_card smartphone
- קירור נוזלי (computers): 37% מ-8 מהסוג — pc_cooling pc_cooling pc_cooling* pc_cooling*
- מקלדות (general words): 40% מ-8 מהסוג — keyboard keyboard keyboard* keyboard*
- ויטרינה (large_appliances): 1 מ-3 הראשונות מהסוג — display_fridge refrigerator refrigerator display_fridge
- כבל usb (phones_wearables): 1 מ-3 הראשונות מהסוג — extension_cord cable extension_cord cable
- כרטיסי זיכרון (computers): 1 מ-3 הראשונות מהסוג — all_in_one memory_card* memory_card memory_card
- מזגן נייד (clarified phrases): הראשונה: air_conditioner — air_conditioner air_conditioner portable_ac portable_ac
- מיקרופון אלחוטי (cameras): 1 מ-3 הראשונות מהסוג — microphone microphone* microphone* microphone
- מסחטת פירות (small_kitchen): 1 מ-3 הראשונות מהסוג — - - juicer juicer
- מקרן נייד (tv_audio): 1 מ-3 הראשונות מהסוג — soundbar projector* projector projector
- מקרר אינטגרלי (large_appliances): 1 מ-3 הראשונות מהסוג — wine_fridge wine_fridge refrigerator refrigerator
- מתאם רשת (computers): הראשונה: cable — cable cable network_switch network_switch
- מתקן מים (large_appliances): הראשונה: pc_cooling* — pc_cooling* radiator* water_bar water_bar
- קולט לחות (climate): 1 מ-3 הראשונות מהסוג — range_hood dehumidifier range_hood dehumidifier
- רמקול חכם (clarified phrases): הראשונה: speaker* — speaker* speaker* smart_speaker smart_speaker
- שעונים חכמים (phones_wearables): הראשונה: monitor* — monitor* cable smartwatch smartwatch
- laptop (computers): 50% מ-8 מהסוג — laptop laptop* laptop laptop
- זיכרון למחשב (clarified phrases): 50% מ-8 מהסוג — ram ram usb_flash* ram
- זכרון למחשב (computers): 50% מ-8 מהסוג — ram ram usb_flash* ram
- מאוורר (ambiguous words): 50% מ-8 מהסוג — fan fan pc_cooling pc_cooling
- מאווררים (ambiguous words): 50% מ-8 מהסוג — fan fan pc_cooling pc_cooling
- מזגנים (ambiguous words): 50% מ-8 מהסוג — air_conditioner air_cooler air_conditioner air_conditioner
- מחשב נייד (clarified phrases): 50% מ-8 מהסוג — laptop laptop* laptop laptop
- מסך למחשב (computers): הראשונה: monitor* — monitor* monitor monitor monitor
- מסך מחשב (clarified phrases): הראשונה: monitor* — monitor* monitor monitor monitor
- סים (phones_wearables): 50% מ-8 מהסוג — sim_card sim_card sim_card* sim_card
- ערכת טיפוח (personal_care): 50% מ-8 מהסוג — hair_clipper - hair_clipper hair_clipper
- רכזת usb (computers): 50% מ-8 מהסוג — dock_hub - dock_hub -
- תאורה חכמה (smart_home): 50% מ-8 מהסוג — smart_bulb smart_bulb alarm_sensor alarm_sensor
- טלפון סלולרי (phones_wearables): הראשונה: phone_case* — phone_case* smartphone smartphone smartphone
- apple (brands): אביזר בשלוש הראשונות — - laptop cable* laptop*
- blomberg (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — oven washing_machine oven oven
- hisense (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — soundbar soundbar air_conditioner tv
- lenovo (brands): אביזר בשלוש הראשונות — ssd laptop cable laptop
- lg (brands): אביזר בשלוש הראשונות — remote_control monitor vacuum vacuum
- morphy richards (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hand_blender microwave toaster_oven sandwich_maker
- panasonic (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — hifi hair_clipper hifi landline_phone
- philips (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - shaver shaver
- selmor (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater emergency_light fan_heater fan_heater
- sharp (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — microwave vacuum vacuum microwave
- tornado (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - air_conditioner air_conditioner
- universe (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — chopper fan coffee_machine coffee_machine
- xiaomi (brands): אביזר בשלוש הראשונות — monitor printer* speaker robot_vacuum*
- אפל (brands): אביזר בשלוש הראשונות — - laptop cable* laptop*
- בלומברג (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — oven washing_machine oven oven
- הייסנס (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — soundbar soundbar air_conditioner tv
- המילטון (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — emergency_light sandwich_maker toaster fan_heater
- טורנדו (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - air_conditioner air_conditioner
- טי סי אל (brands): אביזר בשלוש הראשונות — remote_control remote_control tv tv
- יונדאי (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — epilator sandwich_maker landline_phone space_heater
- מורפי ריצרדס (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — kettle toaster coffee_grinder coffee_grinder
- סלמור (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — space_heater emergency_light fan_heater fan_heater
- פיליפס (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — - - shaver shaver
- שארפ (brands): השלוש הראשונות לא ממוצרי המותג העיקריים — microwave vacuum vacuum microwave
- שיאומי (brands): אביזר בשלוש הראשונות — monitor printer* speaker robot_vacuum*
- מקרר (ambiguous words): 37% מ-8 מהסוג — refrigerator refrigerator refrigerator wine_fridge
- מקררים (ambiguous words): 37% מ-8 מהסוג — refrigerator refrigerator refrigerator wine_fridge
- קיט מצלמה (cameras): 37% מ-8 מהסוג — camera camera camera video_doorbell
- רמקול נייד (tv_audio): 37% מ-8 מהסוג — speaker speaker speaker speaker*
- רמקולים למחשב (tv_audio): 37% מ-8 מהסוג — speaker speaker speaker speaker*
- מארז גיימינג (computers): הראשונה: monitor* — monitor* pc_case pc_case phone_case*
- צג (computers): הראשונה: cable* — cable* monitor monitor monitor
- משחק לפלייסטיישן (gaming): 50% מ-8 מהסוג — video_game video_game video_game console*
- משטח לעכבר (clarified phrases): 50% מ-8 מהסוג — mouse_pad mouse_pad mouse_pad mouse*
- gopro (brand lines): הראשונה: action_camera* — action_camera* action_camera action_camera action_camera
- kindle (brand lines): הראשונה: tripod* — tripod* ereader ereader ereader
- אוזניה (ambiguous words): הראשונה: headphones* — headphones* headphones headphones headphones
- בקר (ambiguous words): הראשונה: smart_plug* — smart_plug* controller controller controller
- בקרים (ambiguous words): הראשונה: smart_plug* — smart_plug* controller controller controller
- כרטיס רשת (computers): הראשונה: laptop* — laptop* network_switch network_switch network_switch
- מגן מצלמה (phones_wearables): הראשונה: lens* — lens* screen_protector screen_protector screen_protector
- מחשב aio (computers): הראשונה: ram* — ram* all_in_one all_in_one all_in_one
- קינדל (brand lines): הראשונה: tripod* — tripod* ereader ereader ereader
- תג איתור (phones_wearables): הראשונה: smart_tag* — smart_tag* smart_tag smart_tag smart_tag
- dyson (brands): אביזר בשלוש הראשונות — vacuum* vacuum vacuum hair_dryer
- wahl (brands): אביזר בשלוש הראשונות — hair_clipper* shaver hair_styler hair_clipper
- דייסון (brands): אביזר בשלוש הראשונות — vacuum* vacuum vacuum hair_dryer
- רובורוק (brands): אביזר בשלוש הראשונות — robot_vacuum* floor_washer floor_washer floor_washer


## ג. סבב שני — 2026-12-10, אחרי חיבור המילון למנוע (build v37) ותיקון המסווג

המסווג תוקן (ראש הכותרת קובע; חלקי חילוף בתפקיד `part`; קו מוצר אינו שם סוג; משחקי PS5 הם משחקים), הטבלה עודכנה (711 שאילתות), ונוסף מצב `--shopper` שבודק את שלושת הכרטיסים הראשונים במסלול החי.

### מנוע מקומי, קטלוג מלא: 701 מתוך 711 (98.6%)

| category | pass | total | rate |
|---|---|---|---|
| smart_home | 25 | 28 | 89.3% |
| brand lines | 21 | 22 | 95.5% |
| cameras | 23 | 24 | 95.8% |
| small_kitchen | 49 | 50 | 98.0% |
| ambiguous words | 103 | 105 | 98.1% |
| computers | 61 | 62 | 98.4% |
| clarified phrases | 82 | 83 | 98.8% |
| general words | 13 | 13 | 100.0% |
| large_appliances | 33 | 33 | 100.0% |
| home_care | 7 | 7 | 100.0% |
| climate | 24 | 24 | 100.0% |
| tv_audio | 36 | 36 | 100.0% |
| phones_wearables | 41 | 41 | 100.0% |
| gaming | 14 | 14 | 100.0% |
| office | 31 | 31 | 100.0% |
| personal_care | 17 | 17 | 100.0% |
| tools_extra | 1 | 1 | 100.0% |
| brands | 120 | 120 | 100.0% |

- כרטיס מתנה (clarified phrases): הראשונה: memory_card — memory_card gpu gpu memory_card gpu
- קונסולות (ambiguous words): 0 מ-3 הראשונות מהסוג — - - video_game video_game -
- תחנת כוח (smart_home): 0 מ-3 הראשונות מהסוג — - dock_hub - dock_hub dock_hub
- תחנת כח (smart_home): 0 מ-3 הראשונות מהסוג — - dock_hub - dock_hub dock_hub
- מצלמת אינטרנט (computers): 0 מ-3 הראשונות מהסוג — - camera - camera security_camera
- מדפסת תמונות (cameras): 1 מ-3 הראשונות מהסוג — printer instant_camera printer printer printer
- מצלמות (ambiguous words): הראשונה: security_camera* — security_camera* security_camera* security_camera camera security_camera
- מצלמות אבטחה (smart_home): 50% מ-8 מהסוג — security_camera security_camera camera security_camera security_camera
- בלנדר מקצועי (small_kitchen): 1 מ-3 הראשונות מהסוג — hand_blender blender hand_blender hand_blender blender
- גופרו (brand lines): 37% מ-8 מהסוג — action_camera action_camera action_camera cable cable

### המסלול החי של הקונה (`--shopper`, שלושת הכרטיסים הראשונים): 670 מתוך 711 (94.2%)

נמדד רגע לפני שני תיקוני המסווג האחרונים (מפרט "512GB SSD" שקבע סוג, וכותרת בלי סוג שנספרה כאביזר), ולכן כמה שורות (xbox, xiaomi, חצובה, עט מגע) הן רעש של הגרסה הקודמת.

| category | pass | total | rate |
|---|---|---|---|
| cameras | 20 | 24 | 83.3% |
| ambiguous words | 92 | 105 | 87.6% |
| smart_home | 25 | 28 | 89.3% |
| brand lines | 20 | 22 | 90.9% |
| phones_wearables | 38 | 41 | 92.7% |
| gaming | 13 | 14 | 92.9% |
| brands | 112 | 120 | 93.3% |
| clarified phrases | 79 | 83 | 95.2% |
| computers | 60 | 62 | 96.8% |
| tv_audio | 35 | 36 | 97.2% |
| general words | 13 | 13 | 100.0% |
| large_appliances | 33 | 33 | 100.0% |
| home_care | 7 | 7 | 100.0% |
| small_kitchen | 50 | 50 | 100.0% |
| climate | 24 | 24 | 100.0% |
| office | 31 | 31 | 100.0% |
| personal_care | 17 | 17 | 100.0% |
| tools_extra | 1 | 1 | 100.0% |

- כרטיס מתנה (clarified phrases): הראשונה: memory_card — memory_card gpu gpu gpu memory_card
- קונסולות (ambiguous words): הראשונה: - — - video_game - video_game -
- תחנת כוח (smart_home): הראשונה: dock_hub — dock_hub dock_hub power_station - ssd*
- תחנת כח (smart_home): הראשונה: dock_hub — dock_hub dock_hub power_station - ssd*
- חצובה למצלמה (cameras): הראשונה: smartphone* — smartphone* - tripod smartphone* smartphone*
- מצלמת אינטרנט (computers): 1 מ-3 הראשונות מהסוג — camera camera webcam webcam webcam
- פלטה (ambiguous words): הראשונה: shabbat_plate* — shabbat_plate* shabbat_plate shabbat_plate shabbat_plate* -
- xbox (brand lines): 1 מ-3 הראשונות מהסוג — ssd ssd console ssd console
- otterbox (brands): אביזר בשלוש הראשונות — phone_case* smartphone* phone_case smartphone* smartphone*
- אוטרבוקס (brands): אביזר בשלוש הראשונות — phone_case* smartphone* phone_case smartphone* smartphone*
- מדפסת תמונות (cameras): 37% מ-8 מהסוג — printer instant_camera instant_camera printer printer
- מסחטת הדרים (clarified phrases): 1 מ-3 הראשונות מהסוג — citrus_juicer - - citrus_juicer citrus_juicer
- קונסולה (ambiguous words): הראשונה: console* — console* video_game console console console
- חצובה (cameras): 50% מ-8 מהסוג — tripod tripod* tripod smartphone* tripod
- חצובה מקצועית (cameras): 50% מ-8 מהסוג — tripod tripod* tripod smartphone* tripod
- מנעול חכם (smart_home): 50% מ-8 מהסוג — smart_lock smart_lock* smart_lock smart_lock smart_lock*
- קונסולת משחק (gaming): 1 מ-3 הראשונות מהסוג — console video_game ssd video_game console
- כבל (ambiguous words): הראשונה: printer* — printer* cable cable ups* printer*
- כבלים (ambiguous words): הראשונה: printer* — printer* cable cable ups* printer*
- מצלמות (ambiguous words): הראשונה: - — - camera camera security_camera* camera
- מצלמת אבטחה (clarified phrases): הראשונה: camera — camera security_camera security_camera security_camera camera
- צג (computers): הראשונה: - — - monitor monitor monitor monitor
- גופרו (brand lines): 37% מ-8 מהסוג — action_camera action_camera action_camera action_camera* action_camera*
- כבל usb (phones_wearables): הראשונה: printer* — printer* cable cable cable cable
- כוננים (ambiguous words): הראשונה: ssd* — ssd* external_drive external_drive external_drive ssd*
- סלולר (phones_wearables): הראשונה: - — - smartphone smartphone - smartphone
- שלט רחוק (tv_audio): 50% מ-8 מהסוג — remote_control remote_control remote_control remote_control camera*
- xiaomi (brands): אביזר בשלוש הראשונות — - tv tv smartphone tv
- כביסה (ambiguous words): הראשונה: dryer* — dryer* dryer dryer washing_machine dryer
- מיבש (ambiguous words): הראשונה: dryer* — dryer* dryer dryer dryer dryer
- מייבש (ambiguous words): הראשונה: dryer* — dryer* dryer dryer dryer dryer
- מייבש כביסה (clarified phrases): הראשונה: dryer* — dryer* dryer dryer dryer dryer
- מייבשים (ambiguous words): הראשונה: dryer* — dryer* dryer dryer dryer dryer
- עט מגע (phones_wearables): הראשונה: smartphone* — smartphone* stylus stylus stylus stylus
- שיאומי (brands): אביזר בשלוש הראשונות — - tv tv smartphone tv
- תנור (ambiguous words): הראשונה: space_heater — space_heater oven oven oven oven
- תנורים (ambiguous words): הראשונה: space_heater — space_heater oven oven oven oven
- blomberg (brands): אביזר בשלוש הראשונות — freezer* refrigerator refrigerator refrigerator refrigerator
- hemilton (brands): אביזר בשלוש הראשונות — sandwich_maker space_heater - space_heater space_heater
- בלומברג (brands): אביזר בשלוש הראשונות — freezer* refrigerator refrigerator refrigerator refrigerator
- המילטון (brands): אביזר בשלוש הראשונות — sandwich_maker space_heater - space_heater space_heater


## ד. סבב שלישי — 2026-12-10, אחרי v41 (כרטיסי הראש מהסוג הצפוי)

מנוע מקומי, קטלוג מלא, `bare_queries.py --picks`: **705 מתוך 711 עוברות (99.2%)**; **כרטיס ראשון ושלושת הנבחרים נקיים ב-698 מתוך 711 שאילתות (98.2%)**, לעומת 679 (95.5%) בתחילת הסבב.
תוקנו במסווג ובטבלה 19 מתוך 32 התקלות; 13 הנותרות הן של המנוע (הכותרת מסווגת נכון, והמנוע בחר בה):

- מקרר משרדי         popular: refrigerator | מקרר אינטגרלי משרדי 130 ליטר Beko BU1104N בקו לבן
- עכבר               popular: keyboard | סט מקלדת ועכבר אלחוטי ארגונומי Logitech MK850 Blue
- כרטיס מתנה         cheapest: memory_card | כרטיס זכרון SANDISK Extreme PRO microSD UHS-I V30  ; popular: gpu | כרטיס מסך Gigabyte Radeon RX 9060 XT GAMING OC 16G ; premium: gpu | כרטיס מסך Gigabyte RTX 5070 Ti Windforce 3 SFF 16G
- סוללה              popular: batteries* | סוללה מקורית למחשב נייד 11.55V 96Wh Laptop Battery
- מיקסר מקצועי       cheapest: hand_mixer | מיקסר ידני חזק מבית BOSCH בוש דגם MFQ36400
- בלנדר מקצועי       cheapest: hand_blender | מוט בלנדר רב תכליתי כולל אביזרים Gold Line ATL-648 ; premium: hand_blender | בלנדר מוט כולל אביזרים Braun 1200W בראון Series 9
- עכבר אלחוטי        popular: keyboard | סט מקלדת ועכבר אלחוטי ארגונומי Logitech MK850 Blue
- מצלמת אינטרנט      cheapest: - | מצלמת גוף HD לתיעוד וידאו וקול ; popular: camera | מצלמת אבטחה חיצונית Xiaomi Outdoor Camera CW300 יב ; premium: - | מצלמת PTZ AHD 2MP זום X20 Provision ZE-20A-2(IR)
- חצובה              popular: tripod* | מעמד חצובה לטלוויזיה עד 70 EAZO FS600
- חצובה מקצועית      popular: tripod* | מעמד חצובה לטלוויזיה עד 70 EAZO FS600
- תחנת כוח           cheapest: - | תחנת טעינה ChargePlay Quad 2 HyperX ; popular: dock_hub | תחנת עגינה CUDY CS700 Dual 4K 10 Gbps USB-C Dock ; premium: - | תחנת עבודה - Lenovo ThinkCenter Neo 50t Gen4 I5-14
- תחנת כח            cheapest: - | תחנת טעינה ChargePlay Quad 2 HyperX ; popular: dock_hub | תחנת עגינה CUDY CS700 Dual 4K 10 Gbps USB-C Dock ; premium: - | תחנת עבודה - Lenovo ThinkCenter Neo 50t Gen4 I5-14
- שולחן חשמלי        popular: desk* | בסיס לשולחן חשמלי M10-23DE שחור – 2 מנועים, עד 100

שש השאילתות שנכשלות בבדיקת 8 הראשונות: כרטיס מתנה, תחנת כוח, תחנת כח, מצלמת אינטרנט, בלנדר מקצועי, גופרו.

</div>
