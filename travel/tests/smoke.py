import sys, json, datetime
sys.path.insert(0, ".")
from travel.answer import answer
T = datetime.date(2026,12,10)
for q in sys.argv[1:]:
    r = answer(q, None, T)
    print(q, "=>", r["status"], r["intent"], "|", r["understood"], "| Q:", r["question"])
    for c in r["providers"]: print("   ", c["url"])
