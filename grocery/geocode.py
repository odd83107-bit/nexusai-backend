"""One-time city-centre geocoding via OpenStreetMap Nominatim (free, 1 req/s, identified UA).
Result cached in data/geo.json {city name: [lat, lon]}; only cities not cached are requested."""
from __future__ import annotations
import json, os, sqlite3, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "data", "geo.json")
UA = "ActolyxBot/1.0 (+https://actolyx.com)"

def geocode(db_path):
    geo = json.load(open(P, encoding="utf-8")) if os.path.exists(P) else {}
    db = sqlite3.connect(db_path)
    cities = [r[0] for r in db.execute("SELECT DISTINCT city FROM branches WHERE city IS NOT NULL AND city!=''")]
    for c in cities:
        if c in geo:
            continue
        u = "https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=il&q=" + urllib.parse.quote(c + ", ישראל")
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30).read())
            geo[c] = [float(d[0]["lat"]), float(d[0]["lon"])] if d else None
        except Exception as e:
            print("fail", c, e)
        time.sleep(1.1)
        json.dump(geo, open(P, "w", encoding="utf-8"), ensure_ascii=False)
    return geo

if __name__ == "__main__":
    g = geocode(sys.argv[1]); print(len(g), sum(1 for v in g.values() if v))
