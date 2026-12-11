"""Second pass for queries with no candidates: probe each word in every vertical, keep the engine's own hints
(not_stocked / also_in / relaxed / read_as) as phrases too. usage: fill_candidates.py in.jsonl out.jsonl"""
import json,sys,time,re,collections,urllib.request,urllib.parse
V="electronics fashion sports furniture home office baby games books music pharma pets".split()
def get(q,v):
    u="https://51-17-133-113.sslip.io/qa/search?"+urllib.parse.urlencode({"q":q,"vertical":v,"limit":8})
    try: d=json.load(urllib.request.urlopen(u,timeout=30))
    except Exception: d={}
    time.sleep(0.55); return d
out=open(sys.argv[2],"w",encoding="utf-8")
for l in open(sys.argv[1],encoding="utf-8"):
    r=json.loads(l)
    if not r["cand_phrases"]:
        ph=collections.Counter(); vs=collections.Counter(); br=collections.Counter()
        for w in [r["q"]]+[w for w in r["q"].split() if len(w)>1 and w!=r["q"]]:
            for v in V:
                d=get(w,v)
                for h in [d.get("not_stocked")]+[str(x) for x in (d.get("relaxed") or [])][:2]:
                    if h and isinstance(h,str) and len(h)<40: ph[h]+=3
                for x in d.get("results") or []:
                    t=re.sub(r"<[^>]+>|[|–\-,()]"," ",x["title"]).split()
                    for k in (1,2,3):
                        if len(t)>=k: ph[" ".join(t[:k])]+=1
                    vs[v]+=1
                    if x.get("brand"): br[x["brand"].split("|")[0].strip()]+=1
        r["cand_phrases"]=[p for p,_ in ph.most_common(25)]; r["cand_verticals"]=[v for v,_ in vs.most_common(4)]; r["cand_brands"]=[b for b,_ in br.most_common(8)]
    out.write(json.dumps(r,ensure_ascii=False)+"\n"); out.flush()
