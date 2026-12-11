"""Age/gender tagger for the sidecar (idea 2). tag(title, category, description='') -> {age_min, age_max, gender, source}.
Reads marks only in age contexts (גיל/לגיל/גילאי/+/שנים/חודשים/M) and word classes (תינוק, פעוט, נוער, בנות, בנים).
Usage on the full catalogue (server/runner, not this PC): python agetag.py catalog.db out.jsonl  -> one line per (store, sku)."""
import re,sys,json,sqlite3
NUM=r"(\d{1,2})"
HEBNUM={"שנה":1,"שנתיים":2,"שלוש":3,"ארבע":4,"חמש":5,"שש":6,"שבע":7,"שמונה":8}
RULES=[
 (re.compile(r"(שנה|שנתיים|שלוש|ארבע|חמש|שש|שבע|שמונה)\s*עד\s*(שנתיים|שלוש|ארבע|חמש|שש|שבע|שמונה)"),lambda m:(HEBNUM[m[1]],HEBNUM[m[2]])),
 (re.compile(r"(?:גילאי|לגילאי|גיל|לגיל|מגיל)[\s_]*"+NUM+r"\s*[-–]\s*"+NUM),lambda m:(int(m[1]),int(m[2]))),
 (re.compile(r"(?<![\d.])"+NUM+r"\s*[-–]\s*"+NUM+r"\s*(?:שנים|שנה|Y)"),lambda m:(int(m[1]),int(m[2]))),
 (re.compile(r"(?<![\d.])"+r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s*(?:חודשים|חו'|M)\b"),lambda m:(int(m[1])/12,int(m[2])/12)),
 (re.compile(r"(?<![\d.])(\d{1,2})\s*(?:M|חודשים)\s*\+"),lambda m:(int(m[1])/12,3)),
 (re.compile(r"(?:גיל|לגיל|מגיל)\s*"+NUM+r"\s*\+?"),lambda m:(int(m[1]),99)),
 (re.compile(r"(?<![\d.\w])"+NUM+r"\s*\+(?!\d)"),lambda m:(int(m[1]),99)),
 (re.compile(r"\+\s*"+NUM+r"(?!\d)"),lambda m:(int(m[1]),99)),
 (re.compile(r"(?<![\d.])(0|18|12|6|9)\s*[-–]\s*(36|24|18|12|6)(?![\d])"),lambda m:(int(m[1])/12,int(m[2])/12)),
]
WORDS=[(re.compile(r"ילדים ונוער|לילדים ולנוער"),(3,18)),(re.compile(r"תינוק|תינוקות|נולד|יילוד|בייבי|baby",re.I),(0,1)),(re.compile(r"פעוט|פעוטות|טודלר"),(1,3)),
       (re.compile(r"גיל הרך|גן ילדים"),(2,6)),(re.compile(r"נוער|נערים|נערות|טינאייג"),(12,18)),(re.compile(r"למבוגרים|מבוגרים"),(18,99)),
       (re.compile(r"ילדים|ילדות|לילד|לילדה"),(3,12))]
GIRL=re.compile(r"לבנות|בנות|ילדות|לילדה|נערות"); BOY=re.compile(r"לבנים|בנים(?! ?גוריון)|לילד(?!ה|ים)|נערים")
NOAGE=re.compile(r"^לגו\s*[-–]\s*(?:סט כלי כתיבה|מחברת|דיספנסר|קלמר|מחזיק|בקבוק|תיק|עפרונות)|תחפושת|לפורים|פורים")
ADULT=re.compile(r"לגו\s*[-–]?\s*(?:בוטניקה|Botanicals|אייקונס|Icons|ארכיטקטורה|Architecture)",re.I)
TYPEMAP=[(re.compile(r"^(מוצץ|מחזיק(?: ל)?מוצץ|קופס[אה] למוצץ)|מוצצ"),(0,2)),(re.compile(r"^(סט )?בגד גוף|^אוברול"),(0,2)),
 (re.compile(r"עגלת תינוק|^עגלה |סלקל|^עריסה|לעריסה|למיטת תינוק|ללול|^לול"),(0,2)),(re.compile(r"^שמיכת? (?:עגלה|לעגלה|טטרה|פיקה|ג'רסי)|שמיכה לעגלה"),(0,2)),
 (re.compile(r"רעשן|נשכן|צפצפה|מובייל|^ספר (?:אמבטיה|רך|בד|עגלה|טלטול)"),(0,2)),(re.compile(r"^בקבוק (?:האכלה|הזנה|תינוק)|פטמ[הת]"),(0,2)),
 (re.compile(r"לגו דופלו|דופלו"),(1.5,5)),(re.compile(r"^פליימוביל 1.2.3"),(1.5,4)),(re.compile(r"^לגו "),(5,99)),(re.compile(r"^פליימוביל"),(4,10)),
 (re.compile(r"פאזל (\d+) ?חל"),None)]
OVERRIDE=re.compile(r"צביעה|כית?ה א|כיתה א|חוברת עבודה|חוברות")
def tag(title,category="",desc=""):
    for src,text in (("title",title),("category",category),("description",desc)):
        if not text: continue
        for rx,f in RULES:
            m=rx.search(text)
            if m:
                a,b=f(m)
                if 0<=a<=18 and a<=b: return {"age_min":round(a,2),"age_max":b,"gender":gender(title,category),"source":src}
    for src,text in (("title",title),("category",category)):
        for rx,r in WORDS:
            if text and rx.search(text):
                if r==(0,1) and OVERRIDE.search(title+" "+category): r=(4,8)
                return {"age_min":r[0],"age_max":r[1],"gender":gender(title,category),"source":src+"-word"}
    if NOAGE.search(title): return {"age_min":None,"age_max":None,"gender":gender(title,category),"source":None}
    if ADULT.search(title): return {"age_min":18,"age_max":99,"gender":None,"source":"type"}
    for rx,r in TYPEMAP:
        m=rx.search(title)
        if m and r is None:
            n=int(m[1]); r=(2,4) if n<=24 else (4,6) if n<=60 else (6,10) if n<=200 else (10,99)
        if m: return {"age_min":r[0],"age_max":r[1],"gender":gender(title,category),"source":"type"}
    return {"age_min":None,"age_max":None,"gender":gender(title,category),"source":None}
def gender(t,c):
    s=(t or "")+" "+(c or "")
    g,b=bool(GIRL.search(s)),bool(BOY.search(s))
    return "girl" if g and not b else "boy" if b and not g else None
if __name__=="__main__" and len(sys.argv)>2:
    con=sqlite3.connect(sys.argv[1]); out=open(sys.argv[2],"w",encoding="utf-8")
    cols=[r[1] for r in con.execute("PRAGMA table_info(products)")]
    dcol="description" if "description" in cols else None
    for row in con.execute(f"SELECT store, sku, title, category{', '+dcol if dcol else ''} FROM products"):
        t=tag(row[2] or "",row[3] or "",row[4] if dcol else "")
        if t["age_min"] is not None or t["gender"]: out.write(json.dumps({"store":row[0],"sku":row[1],**t},ensure_ascii=False)+"\n")
