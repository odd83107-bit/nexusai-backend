"""Fashion audience tagger: tag(title, category) -> man | woman | boy | girl | baby | kids | unisex | None (+source).
Order: baby words, kids words (+gender), then adult gender words; title first, then category. Hebrew words need a non-letter boundary."""
import re
H=r"(?<![֐-׿])"; E=r"(?![֐-׿])"
BABY=re.compile(H+r"(?:תינוק|תינוקות|תינוקת|בייבי|פעוט|פעוטות)"+E+r"|baby|newborn|\b\d{1,2}\s*-\s*\d{1,2}\s*(?:M|חודשים)\b|\bNB\b",re.I)
GIRL=re.compile(H+r"(?:ילדה|ילדות|לילדה|לנערה|נערות|בנות|לבנות)"+E+r"|\bgirls?\b",re.I)
BOY=re.compile(H+r"(?:ילד|לילד|נערים|לנער|בנים|לבנים)"+E+r"|\bboys?\b",re.I)
KIDS=re.compile(H+r"(?:ילדים|לילדים|נוער|לנוער)"+E+r"|\bkids\b|\bjunior\b|\byouth\b|\bJR\b",re.I)
WOMAN=re.compile(H+r"(?:נשים|לנשים|לאישה|אישה|נשי|נשית)"+E+r"|\bwomen'?s?\b|\bwomen’s\b|\bwmns\b|\bladies\b|\bfemale\b",re.I)
MAN=re.compile(H+r"(?:גברים|לגברים|לגבר|גבר)"+E+r"|(?<!wo)\bmen'?s?\b|(?<!wo)\bmen’s\b|\bmale\b|gender-men",re.I)
UNI=re.compile(H+r"(?:יוניסקס|יוניסקסית)"+E+r"|\bunisex\b",re.I)
WTYPE=re.compile(H+r"(?:שמלה|שמלת|חצאית|חזייה|חזיית|ביקיני|גוזייה|גוזיית|בגד ים שלם|טייץ גרביון|גרביון)"+E)
def tag(title, category=""):
    for src,t in (("title",title or ""),("category",category or "")):
        if not t: continue
        if BABY.search(t): return {"audience":"baby","source":src}
        g,b,k=bool(GIRL.search(t)),bool(BOY.search(t)),bool(KIDS.search(t))
        if g and not b: return {"audience":"girl","source":src}
        if b and not g: return {"audience":"boy","source":src}
        if k or (g and b): return {"audience":"kids","source":src}
        if UNI.search(t): return {"audience":"unisex","source":src}
        w,m=bool(WOMAN.search(t)),bool(MAN.search(t))
        if w and not m: return {"audience":"woman","source":src}
        if m and not w: return {"audience":"man","source":src}
        if w and m: return {"audience":"unisex","source":src}
    if WTYPE.search(title or ""): return {"audience":"woman","source":"type"}
    return {"audience":None,"source":None}

if __name__=="__main__":
    import sys,json,sqlite3
    con=sqlite3.connect(sys.argv[1]); out=open(sys.argv[2],"w",encoding="utf-8")
    for store,sku,title,cat in con.execute("SELECT store, sku, title, category FROM products"):
        t=tag(title or "",cat or "")
        if t["audience"]: out.write(json.dumps({"store":store,"sku":sku,**t},ensure_ascii=False)+"\n")
