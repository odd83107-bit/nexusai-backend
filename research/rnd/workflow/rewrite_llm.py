"""Run an open LLM (GGUF via llama-cpp-python, CPU) over queries; print one JSON parse per line.
usage: rewrite_llm.py model.gguf queries.jsonl out.jsonl"""
import json, sys, time
from llama_cpp import Llama
VERTS = "electronics, fashion, sports, furniture, home, office, baby, games, books, music, pharma, pets"
SYS = f"""You rewrite Israeli shoppers' search queries for a price-comparison catalogue whose product titles are mostly Hebrew.
Return JSON only: {{"rewrite": short query in the words store titles use (Hebrew type noun, brand in its usual catalogue spelling, keep model numbers, sizes and colours), "vertical": one of [{VERTS}], "type": product type in Hebrew, "brand": brand or "", "model": model code or "", "attrs": {{}}, "budget_max": number or null}}.
Drop words that only describe use or wishes ("למתחילים", "טובה", "תביא לי"). Fix spelling and keyboard slips. Translate English queries to Hebrew catalogue words.
Choose the vertical where such products are sold, not where the shopper typed it (irons → electronics, office chairs → furniture, diapers → pharma)."""
SHOTS = [("טלפון סמסונג עד 1500", "electronics", {"rewrite": "טלפון סלולרי Samsung עד 1500 שקל", "vertical": "electronics", "type": "טלפון סלולרי", "brand": "Samsung", "model": "", "attrs": {}, "budget_max": 1500}),
         ("אוזניות בלוטוס לריצה", "electronics", {"rewrite": "אוזניות ספורט אלחוטיות", "vertical": "electronics", "type": "אוזניות", "brand": "", "model": "", "attrs": {"use": "ריצה"}, "budget_max": None}),
         ("ספה פינתית אפורה", "home", {"rewrite": "ספה פינתית אפור", "vertical": "furniture", "type": "ספה", "brand": "", "model": "", "attrs": {"colour": "אפור", "shape": "פינתית"}, "budget_max": None}),
         ("adidas samba", "sports", {"rewrite": "נעלי Adidas Samba", "vertical": "sports", "type": "נעליים", "brand": "Adidas", "model": "Samba", "attrs": {}, "budget_max": None})]
llm = Llama(model_path=sys.argv[1], n_ctx=2048, n_threads=4, verbose=False)
out = open(sys.argv[3], "w", encoding="utf-8")
for line in open(sys.argv[2], encoding="utf-8"):
    r = json.loads(line)
    msgs = [{"role": "system", "content": SYS}]
    for q, v, a in SHOTS:
        msgs += [{"role": "user", "content": json.dumps({"query": q, "typed_in": v}, ensure_ascii=False)},
                 {"role": "assistant", "content": json.dumps(a, ensure_ascii=False)}]
    msgs.append({"role": "user", "content": json.dumps({"query": r["q"], "typed_in": r["vertical"]}, ensure_ascii=False)})
    t = time.time()
    try:
        res = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=160, response_format={"type": "json_object"})
    except ValueError:   # chat templates without a system role (Mistral / DictaLM): fold it into the first user turn
        m2 = [dict(m) for m in msgs[1:]]; m2[0]["content"] = SYS + chr(10) * 2 + m2[0]["content"]
        res = llm.create_chat_completion(messages=m2, temperature=0, max_tokens=160, response_format={"type": "json_object"})
    txt = res["choices"][0]["message"]["content"]
    try: parse = json.loads(txt)
    except Exception: parse = {"raw": txt}
    out.write(json.dumps({**r, "parse": parse, "sec": round(time.time() - t, 2), "tokens": res["usage"]["completion_tokens"]}, ensure_ascii=False) + "\n"); out.flush()
