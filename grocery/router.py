"""grocery/router.py - FastAPI router.  Mount in server.py:  from grocery.router import router; app.include_router(router)
Reads only the SQLite database (GROCERY_DB, default grocery/grocery.db).  No outgoing network calls."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

try:
    from . import basket
except ImportError:                       # run as a plain module in tests
    import basket  # type: ignore

HERE = os.path.dirname(os.path.abspath(__file__))
router = APIRouter(prefix="/grocery", tags=["grocery"])
_cache = {"path": None, "mtime": None, "db": None, "cat": None}


def db_path():
    return os.environ.get("GROCERY_DB", os.path.join(HERE, "grocery.db"))


_lock = threading.Lock()


def _build(p, m):
    db = sqlite3.connect("file:%s?mode=ro" % p.replace("\\", "/"), uri=True, check_same_thread=False)
    cat = basket.Catalog(db)                       # ~10-20 s for 140k products: never on a user's request if avoidable
    _cache.update(path=p, mtime=m, db=db, cat=cat)


def _rebuild_bg(p, m):
    def run():
        with _lock:
            if _cache["mtime"] != m:
                try:
                    _build(p, m)
                except Exception:
                    pass
    threading.Thread(target=run, daemon=True).start()


def get_db():
    p = db_path()
    if not os.path.exists(p):
        raise HTTPException(503, "מסד המחירים עדיין לא נטען")
    m = os.path.getmtime(p)
    if _cache["db"] is not None and _cache["path"] == p and _cache["mtime"] != m:
        _rebuild_bg(p, m)                          # the daily swap: keep serving the old catalogue until the new one is ready
    elif _cache["db"] is None or _cache["path"] != p:
        with _lock:
            if _cache["db"] is None or _cache["path"] != p:
                try:
                    _build(p, m)
                except sqlite3.OperationalError:
                    raise HTTPException(503, "שכבת המוצרים עדיין לא נבנתה (products.py)")
    return _cache["db"], _cache["cat"]


def warm_up():
    """load the catalogue right after start-up so the first shopper does not wait."""
    def run():
        try:
            if os.path.exists(db_path()):
                get_db()
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


warm_up()


class BasketRequest(BaseModel):
    items: Any                         # free text, or a list of lines
    location: Any                      # "עיר" or {"city": ..} or {"lat":..,"lon":..}
    radius_km: Optional[float] = 10
    choices: Optional[dict] = None     # {"אורז": "בסמטי"} -> the shopper picked a kind for that line; the basket is recalculated


def _online_path():
    p = os.path.join(os.path.dirname(os.path.abspath(db_path())), "online.db")
    return p if os.path.exists(p) else None


def _images(db, req):
    """pictures for the barcodes in the answer: cached Open Food Facts links (images.db next to the database)."""
    try:
        from . import images as imgmod
    except ImportError:
        import images as imgmod  # type: ignore
    p = os.path.join(os.path.dirname(os.path.abspath(db_path())), "images.db")
    if not os.path.exists(p):
        return None
    return _LazyImages(imgmod, p)


class _LazyImages:
    """dict-like: looks barcodes up only when asked."""
    def __init__(self, mod, path):
        self.mod, self.path, self.cache = mod, path, {}

    def get(self, barcode):
        if not barcode:
            return None
        if barcode not in self.cache:
            self.cache[barcode] = self.mod.lookup(self.path, [barcode]).get(barcode)
        return self.cache[barcode]

    def __bool__(self):
        return True


@router.post("/basket")
def post_basket(req: BasketRequest):
    db, cat = get_db()
    items = req.items
    if req.choices:
        lines = basket.split_lines(items) if isinstance(items, str) else [str(x) for x in items]
        ch = {basket.norm(k): str(v) for k, v in req.choices.items()}
        items = [(l + " " + ch[basket.norm(l)]) if basket.norm(l) in ch else l for l in lines]
    try:
        return basket.compare(db, cat, items, req.location, min(max(req.radius_km or 10, 1), 60), geo=basket.load_geo(db_path()), images=_images(db, req), online_db=_online_path())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/branches")
def get_branches(city: Optional[str] = None, chain: Optional[str] = None, limit: int = Query(100, le=500)):
    db, _ = get_db()
    q = ("SELECT c.name,b.name,b.address,b.city,b.prices_at,c.online_url FROM branches b JOIN chains c ON c.id=b.chain_id "
         "WHERE b.prices_at IS NOT NULL")
    args = []
    if city:
        q += " AND b.city LIKE ?"; args.append("%" + city + "%")
    if chain:
        q += " AND c.name LIKE ?"; args.append("%" + chain + "%")
    q += " ORDER BY c.name,b.city LIMIT ?"; args.append(limit)
    return [dict(chain=r[0], branch=r[1], address=r[2], city=r[3], prices_as_of=basket.fmt_time(r[4]), order_online=r[5])
            for r in db.execute(q, args)]


_health = {"at": 0, "val": None}


@router.get("/health")
def get_health():
    if _health["val"] is not None and time.time() - _health["at"] < 600:
        return _health["val"]
    p = db_path()
    if not os.path.exists(p):
        return dict(ok=False, reason="no database")
    db, _ = get_db()
    one = lambda s: db.execute(s).fetchone()[0]
    chains = [dict(chain=r[0], branches=r[1], oldest=basket.fmt_time(r[2]), newest=basket.fmt_time(r[3]))
              for r in db.execute("SELECT c.name,COUNT(b.id),MIN(b.prices_at),MAX(b.prices_at) FROM chains c LEFT JOIN branches b "
                                  "ON b.chain_id=c.id AND b.prices_at IS NOT NULL GROUP BY c.id")]
    newest = one("SELECT MAX(prices_at) FROM branches")
    d = os.path.dirname(os.path.abspath(p))
    val = dict(ok=True, branches=one("SELECT COUNT(*) FROM branches WHERE prices_at IS NOT NULL"), products=one("SELECT COUNT(*) FROM products"),
               prices=one("SELECT COALESCE(SUM(rows),0) FROM files WHERE kind LIKE 'price%'"), newest=basket.fmt_time(newest),
               stale=bool(newest and time.time() - newest > 36 * 3600), chains=chains,
               pictures_cached=os.path.exists(os.path.join(d, "images.db")), online_prices=os.path.exists(os.path.join(d, "online.db")))
    _health.update(at=time.time(), val=val)
    return val


@router.get("/locate")
def get_locate(q: str = Query(..., min_length=3, max_length=120)):
    """address -> coordinates for the basket form.  Uses a permanent cache; a cache miss makes ONE rate-limited
    OpenStreetMap request (free).  Kept out of /basket so that /basket itself never touches the network."""
    try:
        from . import geocode
    except ImportError:
        import geocode  # type: ignore
    ll = geocode.locate(q, db_path())
    if not ll:
        raise HTTPException(404, "לא מצאנו את הכתובת. נסו רחוב ומספר ועיר.")
    return dict(lat=ll[0], lon=ll[1])


@router.get("/intent")
def get_intent(q: str = Query(..., max_length=600)):
    """is the main search box text a shopping list?  -> {is_list, items, reason}"""
    try:
        from . import intent
    except ImportError:
        import intent  # type: ignore
    return intent.shopping_list_intent(q)


@router.get("/types")
def get_types(q: str = Query(..., max_length=100)):
    """kinds of a generic product, for the picker: GET /grocery/types?q=אורז -> [{label, choice}].
    The page then re-posts /grocery/basket with choices={"אורז": "בסמטי"}."""
    _, cat = get_db()
    return basket.type_options(cat, q)
