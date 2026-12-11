"""Grounded rewrite: the model may only use words of the query or of catalogue phrases retrieved for it
(queries180_grounded.jsonl from build_candidates.py). A post-filter drops any other word.
usage: rewrite_grounded.py model.gguf queries_grounded.jsonl out.jsonl"""
import json, sys, time, re
from llama_cpp import Llama
SYS = """You fix Israeli shoppers' search queries for a price-comparison catalogue.
You get the query, the section it was typed in, and CANDIDATES: phrases, sections and brands that really occur in the catalogue near this query.
Pick the candidate phrase that names what the shopper wants (product type) and the right section, keep brand / model / size / colour / budget from the query, drop wishes and filler.
Use only words from the query or from the candidates. If no candidate fits, return the query unchanged.
Return JSON only: {"rewrite": "...", "vertical": "...", "type": "...", "brand": "...", "budget_max": null}"""
SHOT_U = {"query": "דמבלים", "typed_in": "sports", "phrases": ["משקולות יד", "זוג משקולות", "מוט משקולות", "דאבל לניירד"], "sections": ["sports", "electronics"], "brands": ["Adidas"]}
SHOT_A = {"rewrite": "משקולות יד", "vertical": "sports", "type": "משקולות", "brand": "", "budget_max": None}
llm = Llama(model_path=sys.argv[1], n_ctx=3072, n_threads=4, verbose=False)
def chat(msgs):
    try: return llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=120, response_format={"type": "json_object"})
    except ValueError:
        m2 = [dict(m) for m in msgs[1:]]; m2[0]["content"] = SYS + chr(10) * 2 + m2[0]["content"]
        return llm.create_chat_completion(messages=m2, temperature=0, max_tokens=120, response_format={"type": "json_object"})
out = open(sys.argv[3], "w", encoding="utf-8")
for line in open(sys.argv[2], encoding="utf-8"):
    r = json.loads(line)
    u = {"query": r["q"], "typed_in": r["vertical"], "phrases": r["cand_phrases"], "sections": r["cand_verticals"], "brands": r["cand_brands"]}
    msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": json.dumps(SHOT_U, ensure_ascii=False)},
            {"role": "assistant", "content": json.dumps(SHOT_A, ensure_ascii=False)}, {"role": "user", "content": json.dumps(u, ensure_ascii=False)}]
    t = time.time(); res = chat(msgs); txt = res["choices"][0]["message"]["content"]
    try: p = json.loads(txt)
    except Exception: p = {}
    allowed = set(r["q"].split()) | {w for ph in r["cand_phrases"] + r["cand_brands"] for w in ph.split()}
    rw = " ".join(w for w in str(p.get("rewrite") or "").split() if w in allowed or re.fullmatch(r"[\d.,₪]+|שקל|עד", w)) or r["q"]
    v = p.get("vertical") if p.get("vertical") in r["cand_verticals"] + [r["vertical"]] else r["vertical"]
    p.update({"rewrite": rw, "vertical": v})
    out.write(json.dumps({**{k: r[k] for k in ("i", "q", "vertical")}, "parse": p, "raw": txt, "sec": round(time.time() - t, 2)}, ensure_ascii=False) + "\n"); out.flush()
