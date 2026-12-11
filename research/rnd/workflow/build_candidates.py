"""Grounding candidates per query, from the live engine (/qa/search, ≤2 req/s): search the whole query and each word,
in the typed vertical and in all verticals, and keep the most frequent 1–3-word title openings + brands seen.
usage: build_candidates.py queries.jsonl out.jsonl"""
import json,sys,time,re,collections,urllib.request,urllib.parse
V="electronics fashion sports furniture home office baby games books music pharma pets".split()
def get(q,v):
    u="https://51-17-133-113.sslip.io/qa/search?"+urllib.parse.urlencode({"q":q,"vertical":v,"limit":12})
    try: d=json.load(urllib.request.urlopen(u,timeout=30))
    except Exception: d={}
    time.sleep(0.55); return d.get("results") or []
out=open(sys.argv[2],"w",encoding="utf-8")
for l in open(sys.argv[1],encoding="utf-8"):
    r=json.loads(l); ph=collections.Counter(); vs=collections.Counter(); br=collections.Counter()
    words=[w for w in r["q"].split() if len(w)>1]
    probes=[(r["q"],r["vertical"]),(r["q"],"all")]+[(w,"all") for w in words if len(words)>1]
    for q,v in probes:
        for x in get(q,v):
            t=re.sub(r"<[^>]+>|[|–\-,()]"," ",x["title"]).split()
            for k in (1,2,3):
                if len(t)>=k: ph[" ".join(t[:k])]+=1
            vs[x.get("vertical")]+=1
            if x.get("brand"): br[x["brand"].split("|")[0].strip()]+=1
    r["cand_phrases"]=[p for p,_ in ph.most_common(25)]; r["cand_verticals"]=[v for v,_ in vs.most_common(4)]; r["cand_brands"]=[b for b,_ in br.most_common(8)]
    out.write(json.dumps(r,ensure_ascii=False)+"\n"); out.flush()
