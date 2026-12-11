"""One-time city-centre geocoding via OpenStreetMap Nominatim (free, 1 req/s, identified UA).
Result cached in data/geo.json {city name: [lat, lon]}; only cities not cached are requested."""
from __future__ import annotations
import json, os, sqlite3, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "data")


def data_dir(db_path=None):
    """geocoding files live next to the database, so they survive container restarts."""
    p = db_path or os.environ.get("GROCERY_DB")
    return os.path.dirname(os.path.abspath(p)) if p else SEED


def _read(db_path, name):
    for d in (data_dir(db_path), SEED):
        f = os.path.join(d, name)
        if os.path.exists(f):
            return json.load(open(f, encoding="utf-8"))
    return {}


def _write(db_path, name, obj):
    for d in (data_dir(db_path), os.path.join(__import__("tempfile").gettempdir(), "grocery")):
        try:
            os.makedirs(d, exist_ok=True)
            json.dump(obj, open(os.path.join(d, name), "w", encoding="utf-8"), ensure_ascii=False)
            return
        except OSError:
            continue
UA = "ActolyxBot/1.0 (+https://actolyx.com)"

def geocode(db_path):
    geo = _read(db_path, "geo.json")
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
        _write(db_path, "geo.json", geo)
    return geo



# ---------------------------------------------------------------- addresses
_last = [0.0]


def _nominatim(q):
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)                      # Nominatim policy: max 1 request / second
    _last[0] = time.time()
    u = "https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=il&q=" + urllib.parse.quote(q)
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30).read())
    return [float(d[0]["lat"]), float(d[0]["lon"])] if d else None


def locate(q, db_path=None):
    """free-text Israeli address -> [lat, lon] | None.  Cached forever (addresses do not move)."""
    key = " ".join((q or "").split())
    if len(key) < 3:
        return None
    cache = _read(db_path, "addr_cache.json")
    if key in cache:
        return cache[key]
    try:
        cache[key] = _nominatim(key + ", ישראל")
    except Exception:
        return None                           # do not cache failures
    _write(db_path, "addr_cache.json", cache)
    return cache[key]


def geocode_branches(db_path, limit=None):
    """daily job: street-level coordinates for every branch that has an address (cached, so only new branches cost time)."""
    db = sqlite3.connect(db_path)
    rows = db.execute("SELECT id,address,city FROM branches WHERE lat IS NULL AND address IS NOT NULL AND address!='' AND city!='' "
                      "AND city IS NOT NULL AND prices_at IS NOT NULL").fetchall()
    done = 0
    for bid, addr, city in rows[:limit]:
        a = addr.split(",")[0].strip()
        if a.startswith("http"):
            continue
        ll = locate("%s, %s" % (a, city), db_path)
        if ll:
            db.execute("UPDATE branches SET lat=?,lon=? WHERE id=?", (ll[0], ll[1], bid))
            done += 1
            if done % 25 == 0:
                db.commit()
    db.commit()
    return done


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "--branches":
        print("branches geocoded:", geocode_branches(sys.argv[1], int(sys.argv[3]) if len(sys.argv) > 3 else None))
    else:
        r = geocode(sys.argv[1]); print(len(r), sum(1 for v in r.values() if v))
