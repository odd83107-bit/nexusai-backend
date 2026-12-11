import asyncio
import il_direct
from catalog import index as catalog_index
from catalog import refresh as catalog_refresh
import guard
from collections import deque
import builtins
import html
import json
import os
import re
import sys
import time
import uuid
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import requests
import urllib3
from cachetools import TTLCache
from deep_translator import GoogleTranslator
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, model_validator

from agent import PROVIDER_NAMES, AmazonAgent, ProductResult, VariationResult, _detect_intent, _has_negative_match

BUILD_TAG = "2026-12-11-v60-theme4-part3"

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_original_print = builtins.print


def print(*args: Any, **kwargs: Any) -> None:
    safe_args = [
        str(arg).encode("utf-8", errors="ignore").decode("utf-8", errors="replace")
        for arg in args
    ]
    try:
        _original_print(*safe_args, **kwargs)
    except UnicodeEncodeError:
        fallback_args = [
            str(arg).encode("ascii", errors="backslashreplace").decode("ascii")
            for arg in safe_args
        ]
        try:
            _original_print(*fallback_args, **kwargs)
        except Exception:
            return

FAST_SEARCH_LIMIT_PER_SITE = 3
SEARCH_CACHE_TTL_SECONDS = 60 * 60
SEARCH_CACHE_PATH = Path("search_cache.json")
INLINE_SEARCH_TIMEOUT_SECONDS = 4.0
PER_PROVIDER_TIMEOUT_SECONDS = 5.5
SLOW_PROVIDER_TIMEOUT_SECONDS = 9.0  # KSP JSON API takes ~3-5s on Railway
AMAZON_PROVIDER_TIMEOUT_SECONDS = 6.0
SEARCH_MEMORY_CACHE = TTLCache(maxsize=1000, ttl=7200)
HTTP_PROVIDER_SITES = (
    "nike",
    "adidas",
    "super_pharm",
    "ksp",
    "machsanei_hashmal",
    "max_stock",
    "zol_stock",
    "ikea",
    "ivory",
    "terminal_x",
    "be_pharm",
    "shufersal",
    "shein",
)

# Fashion sites handle English queries better; Israeli retail sites need Hebrew translation.
FASHION_HTTP_SITES = {"nike", "adidas", "terminal_x", "shein"}

# ---- Category routing ----
# אוכל: רק סופרמרקטים (XML ממשלתי)
FOOD_KEYWORDS_HE = {
    "חלב", "לחם", "ביצים", "גבינה", "יוגורט", "שמן", "קמח", "סוכר", "אורז", "פסטה",
    "קפה", "תה", "מיץ", "שוקולד", "עוגיות", "חטיף", "בשר", "עוף", "דג", "ירק",
    "פרי", "תפוח", "בננה", "תפוז", "עגבנייה", "מלפפון", "גזר", "בצל", "שום",
    "תפוחי אדמה", "אבוקדו", "לימון", "מנגו", "אבטיח", "ענבים", "תות", "תמרים",
    "אנשובי", "טונה", "שימורים", "ממרח", "חומוס", "טחינה", "שוקו", "מים מינרלים",
    "שמנת", "חמאה", "מרגרינה", "ריבה", "דבש", "סלט", "פיתה", "חלה", "דגני בוקר",
    "שקדים", "אגוזים", "פיסטוק", "קשיו",
}
FOOD_KEYWORDS_EN = {
    "milk", "bread", "eggs", "cheese", "yogurt", "oil", "flour", "sugar", "rice",
    "pasta", "coffee", "tea", "juice", "chocolate", "biscuit", "cookie", "meat",
    "chicken", "fish", "vegetable", "fruit", "apple", "banana", "orange", "tomato",
    "cucumber", "carrot", "onion", "garlic", "potato", "avocado", "lemon", "mango",
    "tuna", "canned", "butter", "cream", "jam", "honey", "cereal", "nuts", "almonds",
}
FASHION_KEYWORDS_HE = {
    "חולצה", "מכנסיים", "שמלה", "חצאית", "ג'ינס", "סווטשירט", "קפוצ'ון", "ז'קט",
    "מעיל", "גרביים", "תחתונים", "חזיית", "חגורה", "כובע", "צעיף", "כפפות",
    "בגד ים", "פיג'מה", "חליפה", "עניבה", "טי-שירט", "אסייה", "אדידס", "נייק",
}
FASHION_KEYWORDS_EN = {
    "shirt", "pants", "dress", "skirt", "jeans", "sweatshirt", "hoodie", "jacket",
    "coat", "socks", "underwear", "bra", "belt", "hat", "scarf", "gloves", "swimwear",
    "pajama", "suit", "tie", "t-shirt", "blouse", "leggings",
}
SHOES_KEYWORDS_HE = {
    "נעליים", "נעל", "סניקרס", "כפכפים", "מגפיים", "מגף", "נעלי ספורט", "נעלי ריצה",
    "נעלי עקב", "נעלי בית", "כפכף", "סנדלים", "סנדל",
}
SHOES_KEYWORDS_EN = {
    "shoes", "sneakers", "boots", "sandals", "slippers", "heels", "loafers",
    "running shoes", "sport shoes", "flip flops", "clogs",
}
ELECTRONICS_KEYWORDS_HE = {
    "מחשב", "מחשב נייד", "לפטופ", "טלפון", "סמארטפון", "אייפון", "סמסונג", "אנדרואיד",
    "טלוויזיה", "טלויזיה", "מסך", "מקרן", "אוזניות", "רמקול", "מקלדת", "עכבר",
    "טאבלט", "אייפד", "שעון חכם", "מצלמה", "דרון", "נגן", "קונסולה", "פלייסטיישן",
    "אקס בוקס", "מדפסת", "סורק", "ראוטר", "מצטרף", "חישמלי", "מכונת כביסה",
    "מייבש כביסה", "מקרר", "מדיח", "תנור", "מיקרוגל", "מזגן", "מאוורר",
    "שואב אבק", "מיקסר", "בלנדר", "מכונת קפה", "פלאפון", "מכשיר", "גיימינג",
}
ELECTRONICS_KEYWORDS_EN = {
    "laptop", "computer", "phone", "smartphone", "iphone", "samsung", "tv",
    "television", "monitor", "screen", "headphones", "speaker", "keyboard", "mouse",
    "tablet", "ipad", "smartwatch", "camera", "drone", "console", "playstation",
    "xbox", "printer", "router", "washing machine", "refrigerator", "dishwasher",
    "microwave", "air conditioner", "vacuum", "blender", "gaming", "gpu", "cpu",
    "ssd", "ram", "charger", "cable", "usb", "bluetooth", "wifi",
}


def _detect_category(query: str, hebrew_query: str) -> str:
    """מחזיר: food | fashion | shoes | electronics | general"""
    q_lower = query.lower().strip()
    h_lower = hebrew_query.lower().strip() if hebrew_query else ""
    for kw in FOOD_KEYWORDS_HE:
        if kw in h_lower:
            return "food"
    for kw in FOOD_KEYWORDS_EN:
        if kw in q_lower:
            return "food"
    for kw in ELECTRONICS_KEYWORDS_HE:
        if kw in h_lower:
            return "electronics"
    for kw in ELECTRONICS_KEYWORDS_EN:
        if kw in q_lower:
            return "electronics"
    for kw in SHOES_KEYWORDS_HE:
        if kw in h_lower:
            return "shoes"
    for kw in SHOES_KEYWORDS_EN:
        if kw in q_lower:
            return "shoes"
    for kw in FASHION_KEYWORDS_HE:
        if kw in h_lower:
            return "fashion"
    for kw in FASHION_KEYWORDS_EN:
        if kw in q_lower:
            return "fashion"
    return "general"


_ALL_PROVIDERS = {"amazon", "temu", "aliexpress", "next", "shopping_graph_il",
                  "nike", "adidas", "super_pharm", "ksp", "machsanei_hashmal",
                  "max_stock", "zol_stock", "ikea", "ivory", "terminal_x",
                  "be_pharm", "shufersal", "shein"}
_FOOD_ONLY = {"shufersal", "super_pharm"}
_ELECTRONICS_ONLY = {"ksp", "machsanei_hashmal", "zol_stock", "ivory", "max_stock",
                     "amazon", "aliexpress", "temu", "shopping_graph_il"}
_FASHION_ONLY = {"nike", "adidas", "terminal_x", "shein", "next", "amazon",
                 "temu", "aliexpress", "shopping_graph_il"}

# אתרים שלא רלוונטיים לכל קטגוריה
CATEGORY_SKIP: dict[str, set[str]] = {
    "food": _ALL_PROVIDERS - _FOOD_ONLY,
    "electronics": {"nike", "adidas", "terminal_x", "shein", "shufersal",
                    "super_pharm", "be_pharm", "ikea", "next"},
    "fashion": {"ksp", "machsanei_hashmal", "zol_stock", "ikea", "ivory",
                "be_pharm", "shufersal", "super_pharm", "max_stock"},
    "shoes": {"ksp", "machsanei_hashmal", "zol_stock", "ikea", "ivory",
              "be_pharm", "shufersal", "super_pharm", "max_stock", "shein"},
    "general": set(),
}


# ---- Supermarket XML scraper (ממשלתי, חינמי, עובד מכל מקום) ----
import gzip
import xml.etree.ElementTree as ET
import httpx as _httpx_module

SHUFERSAL_INDEX = "https://prices.shufersal.co.il/FileObject/UpdateCategory"

async def _fetch_shufersal_xml_urls() -> list[str]:
    """מביא URLs של קבצי XML ממחירי שופרסל - מנסה מספר חנויות"""
    all_urls: list[str] = []
    store_ids = ["001", "002", "003"]
    try:
        async with _httpx_module.AsyncClient(
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
        ) as client:
            for store_id in store_ids:
                try:
                    resp = await client.get(
                        SHUFERSAL_INDEX,
                        params={"catID": "2", "storeId": store_id, "catName": "null", "shopId": "null"},
                    )
                    raw = re.findall(
                        r'href="(https://pricesprodpublic\.blob\.core\.windows\.net/[^"]+\.gz[^"]*)"',
                        resp.text,
                    )
                    from html import unescape
                    urls = [unescape(u) for u in raw[:1]]
                    if urls:
                        all_urls.extend(urls)
                        break
                except Exception:
                    continue
    except Exception as exc:
        print(f"[ShufersalXML] Index error: {exc}", flush=True)
    return all_urls[:2]


async def _search_shufersal_xml(search_term: str, limit: int) -> list[ProductResult]:
    """חיפוש מוצרים בקובץ XML של שופרסל (ממשל)"""
    urls = await _fetch_shufersal_xml_urls()
    if not urls:
        print("[ShufersalXML] No URLs found", flush=True)
        return []

    async def _one(url: str) -> list[ProductResult]:
        products = []
        try:
            async with _httpx_module.AsyncClient(
                timeout=30, headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True
            ) as client:
                resp = await client.get(url)
            if resp.status_code != 200:
                print(f"[ShufersalXML] HTTP {resp.status_code}", flush=True)
                return []
            xml_bytes = gzip.decompress(resp.content)
            root = ET.fromstring(xml_bytes)
            # Words that describe size/quantity only rank results; every other word must appear.
            def normalize_heb(s: str) -> str:
                return re.sub(r"[\"'׳״.]", "", s.lower())
            _UNITS = {"מל", "ליטר", "גרם", "גר", "קג", "קילו", "יחידות", "יח", "ml", "kg", "gr", "l"}
            tokens = [w for w in normalize_heb(search_term).split() if w]
            optional = [w for w in tokens if w in _UNITS or re.fullmatch(r"[\d%x*]+", w)]
            required = [w for w in tokens if w not in optional and len(w) > 1] or tokens
            ranked: list[tuple[int, ProductResult]] = []
            for item in root.iter("Item"):
                name_el = item.find("ItemName")
                name = (name_el.text or "").strip() if name_el is not None else ""
                if not name:
                    continue
                name_lower = normalize_heb(name)
                if not all(w in name_lower for w in required):
                    continue
                rank = sum(1 for w in optional if w in name_lower)
                price_el = item.find("ItemPrice")
                price_str = (price_el.text or "").strip() if price_el is not None else ""
                try:
                    price = float(price_str)
                    price_display = f"₪{price:.2f}"
                except (ValueError, TypeError):
                    price_display = None
                nexus_id = f"shufersal_xml_{uuid.uuid4().hex[:10]}"
                ranked.append((rank, ProductResult(
                    nexus_id=nexus_id,
                    site="shufersal_xml",
                    provider_name="שופרסל (מחירים)",
                    title=name,
                    price=price_display,
                    url="https://www.shufersal.co.il",
                    image=None,
                    variations=[],
                )))
            ranked.sort(key=lambda pair: -pair[0])
            products = [prod for _, prod in ranked[:limit]]
            print(f"[ShufersalXML] Found {len(products)} for '{search_term}'", flush=True)
        except Exception as exc:
            print(f"[ShufersalXML] Parse error: {exc}", flush=True)
        return products

    all_results = await asyncio.gather(*[_one(u) for u in urls], return_exceptions=True)
    merged: list[ProductResult] = []
    seen_names: set[str] = set()
    for r in all_results:
        if isinstance(r, list):
            for p in r:
                if p.title not in seen_names:
                    seen_names.add(p.title)
                    merged.append(p)
    return merged[:limit]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=5, ge=1, le=20)

    @model_validator(mode="before")
    @classmethod
    def normalize_lovable_payload(cls, data):
        if isinstance(data, str):
            return {"query": data}
        if not isinstance(data, dict):
            return data

        if "query" in data:
            return data

        for key in ("productName", "product_name", "product", "name", "search", "text", "message"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return {**data, "query": value}

        return data


class DetailsRequest(BaseModel):
    nexus_id: str = Field(min_length=1)


class VariationResponse(BaseModel):
    type: str
    label: str
    in_stock: bool
    price: str | None


class ProductResponse(BaseModel):
    nexus_id: str
    site: str
    provider_name: str
    title: str
    price: str | None
    image: str | None
    url: str | None = None
    # Same-model comparison across stores (catalogue results only)
    model: str | None = None
    stores_count: int | None = None
    saving: float | None = None
    comparison_text: str | None = None
    other_offers: list[dict] | None = None
    pick: str | None = None          # cheapest | popular | premium
    pick_label: str | None = None
    # Final price as the buyer pays it
    shipping_text: str | None = None      # "משלוח חינם" / "משלוח ₪29" / "דמי משלוח נקבעים בקופה"
    total_text: str | None = None         # product + delivery, only when delivery costs money
    instalments_text: str | None = None
    pickup_text: str | None = None
    delivery_text: str | None = None
    condition: str | None = None          # None = new; refurbished / display / used / open_box / surplus / compatible
    condition_text: str | None = None


class SearchResponse(BaseModel):
    results: list[ProductResponse]


class SearchTaskResponse(BaseModel):
    task_id: str
    status: str


class SearchStatusResponse(BaseModel):
    task_id: str
    status: str
    results: list[ProductResponse] | None = None
    error: str | None = None
    message: str | None = None      # a plain sentence for the shopper when there is nothing to show


class DetailsResponse(ProductResponse):
    variations: list[VariationResponse]


agent = AmazonAgent()
product_registry: dict[str, ProductResult] = {}
search_tasks: dict[str, dict[str, Any]] = {}
agent_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _load_then_refresh() -> None:
        # In the background: a large catalogue takes many seconds to index and must not delay start-up.
        # A load that fails must not stop the refresh loop: it keeps trying the published catalogue,
        # and the error is shown in /catalog/stats until a load succeeds.
        try:
            loaded = await asyncio.to_thread(catalog_index.load)
            print(f"[Catalog] Loaded {loaded} products", flush=True)
        except Exception as exc:
            catalog_refresh.STATE["load_error"] = f"{type(exc).__name__}: {exc}"[:300]
            print(f"[Catalog] LOAD FAILED: {catalog_refresh.STATE['load_error']}", flush=True)
        await catalog_refresh.run_forever()

    refresher = asyncio.create_task(_load_then_refresh())
    await agent.start()
    yield
    refresher.cancel()
    await agent.stop()


app = FastAPI(title="Autonomous Shopping Agent", version="0.1.0", lifespan=lifespan)

# Flights and stays, phase 0: understands the request and returns providers' booking links. No prices, no outgoing
# calls. Mounted defensively: a fault in that package must never stop the product search from starting.
try:
    from travel.router import router as _travel_router
    app.include_router(_travel_router)
    try:   # a bare place name that is also a product in our catalogue ("פוקט", "milano") is a product search
        from travel.router import set_product_probe as _set_travel_probe
        _set_travel_probe(lambda q: bool(catalog_index.search_live(q, 1, live=LIVE_VERTICALS).get("results")))
    except Exception as _probe_exc:
        print(f"[Travel] product probe not set: {_probe_exc}", flush=True)
except Exception as _travel_exc:
    print(f"[Travel] not mounted: {type(_travel_exc).__name__}: {_travel_exc}", flush=True)

# Food: dishes, prices and delivery terms from restaurants' own ordering systems; same defensive mounting.
try:
    from food.router import router as _food_router
    app.include_router(_food_router)
except Exception as _food_exc:
    print(f"[Food] not mounted: {type(_food_exc).__name__}: {_food_exc}", flush=True)

# Grocery basket: which supermarket branch is cheapest for a shopping list (official price-transparency files).
try:
    from grocery.router import router as _grocery_router
    app.include_router(_grocery_router)
except Exception as _grocery_exc:
    print(f"[Grocery] not mounted: {type(_grocery_exc).__name__}: {_grocery_exc}", flush=True)
# Browsers may call us only from our own site, Lovable's preview hosts and a developer's machine (see guard.py).
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=guard.ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_headers(request, call_next):
    if request.method == "OPTIONS":
        response = Response(status_code=200)
        origin = request.headers.get("origin")
        if guard.origin_allowed(origin):
            response.headers["Access-Control-Allow-Private-Network"] = "true"
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "*"
            response.headers["Access-Control-Allow-Headers"] = "*"
            response.headers["Access-Control-Max-Age"] = "600"
        response.headers["Vary"] = "Origin"
        return response
    response = await call_next(request)
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


# Private pages need the admin key; one address cannot flood the search (see guard.py). Added last = runs first.
app.middleware("http")(guard.protect)

# Search by photo (image_search/router.py): /image/search and /image/health. Off until IMAGE_SEARCH=1, so mounting
# it loads nothing. A missing package must never take the product search down with it.
try:
    from image_search.router import router as image_router
    app.include_router(image_router)
except Exception as exc:  # noqa: BLE001
    print(f"[image_search] not mounted: {type(exc).__name__}: {exc}", flush=True)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "build": BUILD_TAG, "commit": os.getenv("GIT_SHA", "")[:7],"shopping_graph_il": str("shopping_graph_il" in PROVIDER_NAMES)}




@app.post("/admin/clear-cache")
async def clear_cache() -> dict:
    """נקה את כל ה-cache (זיכרון + דיסק)"""
    SEARCH_MEMORY_CACHE.clear()
    if SEARCH_CACHE_PATH.exists():
        SEARCH_CACHE_PATH.unlink()
    return {"status": "cleared", "message": "Cache cleared"}


@app.get("/debug/category")
async def debug_category(q: str = "חלב תנובה") -> dict:
    """בדיקת זיהוי קטגוריה"""
    source_lang = _detect_source_language(q)
    hebrew_q = _translate_text(q, source=source_lang, target="iw") if source_lang == "en" else q
    category = _detect_category(q, hebrew_q)
    skip = CATEGORY_SKIP.get(category, set())
    return {
        "query": q,
        "source_language": source_lang,
        "hebrew_query": hebrew_q,
        "detected_category": category,
        "skip_providers": sorted(skip),
        "active_providers": sorted(set(["shufersal_xml", "amazon", "temu", "aliexpress", "next",
                                         "shopping_graph_il", *HTTP_PROVIDER_SITES]) - skip),
    }


@app.get("/debug/serpapi")
async def debug_serpapi(q: str = "אוזניות") -> dict:
    import os
    import httpx
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        return {"error": "SERPAPI_API_KEY not set"}
    params = {
        "engine": "google_shopping",
        "q": q,
        "api_key": api_key,
        "google_domain": "google.co.il",
        "gl": "il",
        "hl": "he",
        "num": 5,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get("https://serpapi.com/search.json", params=params)
        data = r.json()
        items = data.get("shopping_results", []) or []
        return {
            "status": r.status_code,
            "items_count": len(items),
            "first_3": [{"title": i.get("title","")[:60], "source": i.get("source",""), "price": i.get("price","")} for i in items[:3]],
            "error": data.get("error"),
        }
    except Exception as exc:
        return {"error": str(exc)}

@app.get("/debug/fetch-test", response_class=HTMLResponse)
async def debug_fetch_test() -> str:
    return """
<!doctype html>
<html lang="he" dir="rtl">
<head>
  <meta charset="utf-8" />
  <title>NexusAI Fetch Test</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 900px; margin: 40px auto; line-height: 1.5; }
    button { padding: 10px 16px; margin: 8px 0; cursor: pointer; }
    pre { background: #111827; color: #e5e7eb; padding: 16px; border-radius: 8px; white-space: pre-wrap; direction: ltr; text-align: left; }
    input { padding: 10px; min-width: 280px; }
  </style>
</head>
<body>
  <h1>NexusAI Local Fetch Test</h1>
  <p>אם הבדיקה הזו עובדת אבל Lovable עדיין מציג Failed to fetch, הבעיה היא בקוד/סביבת Lovable ולא בשרת המקומי.</p>
  <input id="query" value="test" />
  <button onclick="runSearch()">בדיקת חיפוש</button>
  <button onclick="runHealth()">בדיקת Health</button>
  <pre id="output">מוכן לבדיקה...</pre>
  <script>
    const output = document.getElementById("output");
    const show = (value) => output.textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2);

    async function runHealth() {
      try {
        const res = await fetch("http://127.0.0.1:8000/health");
        show({ status: res.status, headers: Object.fromEntries(res.headers.entries()), body: await res.json() });
      } catch (error) {
        show("HEALTH FAILED: " + (error && error.message ? error.message : error));
      }
    }

    async function runSearch() {
      try {
        const query = document.getElementById("query").value || "test";
        const res = await fetch("http://127.0.0.1:8000/amazon/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query, limit: 20 })
        });
        show({ status: res.status, headers: Object.fromEntries(res.headers.entries()), body: await res.json() });
      } catch (error) {
        show("SEARCH FAILED: " + (error && error.message ? error.message : error));
      }
    }
  </script>
</body>
</html>
"""


@app.post("/amazon/open")
async def open_amazon() -> dict[str, str]:
    try:
        url = await agent.open_amazon()
        return {"url": url}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


CATALOG_RESULT_LIMIT = 12
CATALOG_MIN_HITS = 1
LEGACY_SEARCH = os.getenv("LEGACY_SEARCH", "0") == "1"
# Verticals shoppers can search. A vertical is crawled first and switched on here only after its search rules are tested.
LIVE_VERTICALS = ["electronics", "pharma", "games", "fashion", "sports", "furniture", "home"]  # owner opened 2026-12-11
# routing between verticals (search_live). Off since 10.12: it answered "not stocked" for electronics models whose name
# holds a fashion word ("Apple Watch SE"). Back on when the engine's fix is committed and verified.
ROUTED_SEARCH = os.getenv("ROUTED_SEARCH", "1") == "1"


# Stop-gap until the index groups models strictly: a comparison is only shown when the group is believable.
_GENERIC_MODEL = re.compile(r"^(?:\d+(?:GB|TB)?(?:NVME|SSD|HDD|EMMC)|\d+(?:GB|TB|MB|MAH|HZ|MM|CM|W|V|BTU|MP|K|L)|(?:AX|AC|BE|DDR)\d+|\d+X\d+|I\d{4,}[A-Z]*|[BHXZ]\d{3}M?)$", re.I)
_CONDITION_WORD = re.compile(r"תצוגה|מחודש|מוחדש|מציאון|יד שני|משומש|עודפים|תואם|refurbished|renewed|open box", re.I)
_MAX_OFFER_RATIO = 1.5


def _believable_comparison(hit: dict) -> dict:
    """Keep a cross-store comparison only when it is honest: a real model code, a new unit in the lead, and offers
    within reach of the group's median. An offer far above the median (a list or financed price) is dropped, not the
    whole comparison; the saving is measured against the median of what remains, not the dearest store."""
    others = hit.get("other_offers") or []
    if not others:
        return hit
    plain = {**hit, "other_offers": [], "saving": None, "stores_count": None, "best_instalments": None}
    if _GENERIC_MODEL.match(str(hit.get("model") or "").replace("-", "").replace(" ", "")) or _CONDITION_WORD.search(hit.get("title") or ""):
        return plain
    base = hit.get("price") or 0
    prices = sorted([base] + [o.get("price") or 0 for o in others])
    median = prices[len(prices) // 2]
    kept = [o for o in others if 0 < (o.get("price") or 0) <= median * _MAX_OFFER_RATIO]
    if not base or not kept:
        return plain
    rest = sorted(o["price"] for o in kept)
    saving = round(rest[len(rest) // 2] - base)
    return {**hit, "other_offers": kept, "stores_count": len(kept) + 1, "saving": saving if saving > 0 else None}


_CONDITION_HE = {"refurbished": "מחודש", "display": "מוצר תצוגה", "used": "משומש", "open_box": "אריזה פתוחה", "surplus": "עודפים", "compatible": "תואם (לא מקורי)"}


def _catalog_search(query: str) -> list[ProductResponse]:
    """Answer from our own crawled catalogue when it covers the query; otherwise fall through to live search."""
    try:
        try:   # one vertical answers; a word of a closed vertical answers nothing rather than junk from another vertical
            if not ROUTED_SEARCH:
                raise RuntimeError("routing switched off")
            hits = catalog_index.search_live(query, CATALOG_RESULT_LIMIT, live=LIVE_VERTICALS, group_models=True)["results"]
        except Exception as route_exc:
            print(f"[Catalog] search_live failed, plain search used: {route_exc}", flush=True)
            hits = [h for v in LIVE_VERTICALS for h in catalog_index.search(query, CATALOG_RESULT_LIMIT, vertical=v, group_models=True)]
    except Exception as exc:
        print(f"[Catalog] search failed: {exc}", flush=True)
        return []
    if len(hits) < CATALOG_MIN_HITS:
        return []
    results = [
        ProductResult(
            nexus_id=f"catalog_{h['store']}_{h['sku']}", site=h["store"], title=h["title"], price=h["price_text"],
            url=h["url"], image=h["image"], variations=[], provider_name=h["store_name"],
        )
        for h in hits
    ]
    _store_products(results)
    responses = []
    for r, h in zip(results, hits):
        h = _believable_comparison(h)
        others = h.get("other_offers") or []
        text = None
        if others:
            scope = "כולל משלוח" if h.get("shipping_all_known") else "לפי מחיר המוצר"
            parts = [f"הזול ביותר מתוך {h['stores_count']} חנויות {scope}"]
            parts += [f"ב{o['store_name']} {o['total_text'] if h.get('shipping_all_known') else o['price_text']}" for o in others[:3]]
            if h.get("saving"):
                parts.append(f"חיסכון עד ₪{h['saving']:,.0f}")
            text = " · ".join(parts)
        fee = h.get("shipping_fee")
        instalments_text = f"עד {h['instalments']} תשלומים" if h.get("instalments") else None
        better = h.get("best_instalments")
        if better:
            extra = f"ב{better['store_name']} עד {better['instalments']} תשלומים"
            instalments_text = f"{instalments_text} · {extra}" if instalments_text else extra
        pickup = h.get("pickup")
        responses.append(ProductResponse(
            nexus_id=r.nexus_id, site=r.site, provider_name=r.provider_name or r.site, title=r.title, price=r.price,
            image=r.image, url=r.url, model=h.get("model"), stores_count=h.get("stores_count"),
            saving=h.get("saving") or None, comparison_text=text, other_offers=others or None,
            pick=h.get("pick"), pick_label=h.get("pick_label"),
            shipping_text=h.get("shipping_text") or None,
            condition=h.get("condition"), condition_text=_CONDITION_HE.get(h.get("condition") or ""),
            total_text=f"סה\"כ כולל משלוח {h['total_text']}" if fee else None,
            instalments_text=instalments_text,
            delivery_text=f"אספקה: {h['delivery_days']}" if h.get("delivery_days") else None,
            pickup_text="יש איסוף עצמי" if pickup else ("אין איסוף עצמי, משלוח בלבד" if pickup is False else None),
        ))
    return responses


_QA_GATE = asyncio.Semaphore(1)
_qa_waiting = 0


def _qa_answer(q: str, limit: int, vertical: str) -> dict:
    """The whole routed answer for one vertical (relaxed words, other kinds, what the text was read as)."""
    try:
        return dict(catalog_index.search_live(q, limit, live=(vertical,), group_models=True))
    except Exception as exc:                                       # never worse than the plain search
        return {"results": catalog_index.search(q, limit, vertical=vertical, group_models=True), "error": str(exc)}


@app.get("/qa/search")
async def qa_search(q: str, vertical: str = "electronics", limit: int = 12) -> dict:
    """For the test sessions: the same grouped search the site runs, on any crawled vertical, open or closed. Read-only."""
    # Testers never starve shoppers: one test search at a time, off the event loop, and a short queue. When more
    # than four are already waiting the caller is told to come back (429) instead of piling up.
    global _qa_waiting
    if _qa_waiting >= 4:
        raise HTTPException(status_code=429, detail="Test searches are queued up, try again in a moment.", headers={"Retry-After": "2"})
    _qa_waiting += 1
    try:
        async with _QA_GATE:
            started = time.perf_counter()
            answer = await asyncio.to_thread(_qa_answer, q, min(limit, 30), vertical)
    finally:
        _qa_waiting -= 1
    hits = answer.get("results") or []
    answer.update({"query": q, "vertical": vertical, "ms": round((time.perf_counter() - started) * 1000, 1), "count": len(hits)})
    return answer


@app.get("/catalog/search")
async def catalog_search(q: str, limit: int = 20) -> dict:
    started = time.perf_counter()
    # only verticals that are open to the public: crawled-but-closed ones (fashion, pharma, games, furniture) stay out
    hits = [h for v in LIVE_VERTICALS for h in catalog_index.search(q, min(limit, 100), vertical=v)][: min(limit, 100)]
    return {"query": q, "ms": round((time.perf_counter() - started) * 1000, 1), "count": len(hits), "results": hits}


UCP_VERSION = "2026-08-25"
UCP_AGENT_PROFILE = {
    "ucp": {
        "version": UCP_VERSION,
        "services": {
            "dev.ucp.shopping": [{
                "version": UCP_VERSION,
                "spec": f"https://ucp.dev/{UCP_VERSION}/specification/overview/",
                "transport": "mcp",
                "schema": f"https://ucp.dev/{UCP_VERSION}/services/shopping/mcp.openrpc.json",
            }],
        },
        "capabilities": {
            "dev.ucp.shopping.catalog.search": [{
                "version": UCP_VERSION,
                "spec": f"https://ucp.dev/{UCP_VERSION}/specification/catalog/search",
                "schema": f"https://ucp.dev/{UCP_VERSION}/schemas/shopping/catalog_search.json",
            }],
        },
        "payment_handlers": {},
    },
}


@app.get("/ucp/agent-profile.json")
async def ucp_agent_profile() -> JSONResponse:
    """Our identity card for stores that expose the Universal Commerce Protocol (all Shopify stores)."""
    return JSONResponse(UCP_AGENT_PROFILE, headers={"Cache-Control": "public, max-age=3600"})


SEARCH_LOG: deque[dict] = deque(maxlen=1000)
SLOW_SEARCH_SECONDS = 5.0


def _log_search(query: str, source: str, started: float, results: int, error: str | None = None) -> None:
    SEARCH_LOG.append({
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "query": query, "source": source,
        "seconds": round(time.perf_counter() - started, 2), "results": results, "error": error,
    })


@app.get("/monitor/searches")
async def monitor_searches(limit: int = 200, problems_only: bool = False) -> dict:
    """What visitors searched since the server started, and which searches went wrong."""
    rows = list(SEARCH_LOG)
    problems = [r for r in rows if r["error"] or r["results"] == 0 or r["seconds"] > SLOW_SEARCH_SECONDS]
    shown = problems if problems_only else rows
    return {
        "build": BUILD_TAG, "catalogue": catalog_index.stats(), "catalogue_refresh": catalog_refresh.STATE,
        "searches": len(rows), "failed": sum(1 for r in rows if r["error"]),
        "no_results": sum(1 for r in rows if not r["error"] and r["results"] == 0),
        "slow": sum(1 for r in rows if r["seconds"] > SLOW_SEARCH_SECONDS),
        "from_catalogue": sum(1 for r in rows if r["source"] == "catalog"),
        "rows": shown[-limit:][::-1],
    }


@app.get("/catalog/stats")
async def catalog_stats() -> dict:
    stats = dict(catalog_index.stats())
    state = catalog_refresh.STATE
    stats["refresh"] = {k: state.get(k) for k in ("status", "last_check", "last_update", "source", "load_error")}
    stats["rate_limit"] = dict(guard.STATS)
    stats["healthy"] = stats.get("products", 0) > 0 and not str(state.get("status", "")).startswith(("error", "rejected", "download failed"))
    return stats


@app.post("/amazon/search", response_model=SearchTaskResponse)
async def search_amazon(request: SearchRequest, http_request: Request) -> SearchTaskResponse:
    print(
        f"[Search] Incoming headers user_agent={http_request.headers.get('user-agent')!r} "
        f"origin={http_request.headers.get('origin')!r} referer={http_request.headers.get('referer')!r}",
        flush=True,
    )
    task_id = uuid.uuid4().hex
    started = time.perf_counter()
    # In a worker thread: a slow search must not stop every other request (status polls, health) meanwhile.
    catalog_results = await asyncio.to_thread(_catalog_search, request.query)
    if catalog_results:
        _log_search(request.query, "catalog", started, len(catalog_results))
        print(f"[Search] method=Catalog query='{request.query}' results={len(catalog_results)}", flush=True)
        search_tasks[task_id] = {"status": "completed", "results": catalog_results, "error": None}
        return SearchTaskResponse(task_id=task_id, status="completed")
    if not LEGACY_SEARCH:      # the old web-search path is switched off, not removed: LEGACY_SEARCH=1 brings it back
        _log_search(request.query, "none", started, 0)
        print(f"[Search] method=None query='{request.query}' results=0 (not in catalogue)", flush=True)
        missing = None
        try:
            try:
                missing = catalog_index.search_live(request.query, 1, live=LIVE_VERTICALS).get("not_stocked") if ROUTED_SEARCH else None
            except Exception:
                missing = None
            if not missing:
                missing = catalog_index.known_type_not_stocked(request.query, vertical="electronics")
        except Exception as exc:
            print(f"[Search] known_type_not_stocked failed: {exc}", flush=True)
        note = f"אין לנו כרגע {missing}" if missing else None
        search_tasks[task_id] = {"status": "completed", "results": [], "error": None, "message": note}
        return SearchTaskResponse(task_id=task_id, status="completed")
    cache_key = _search_cache_key(request.query, min(request.limit, FAST_SEARCH_LIMIT_PER_SITE))
    cached_results = _read_cached_search(cache_key)
    if cached_results is not None:
        print(f"[Search] method=Cache query='{request.query}' results={len(cached_results)}", flush=True)
        _restore_cached_products(cache_key)
        search_tasks[task_id] = {"status": "completed", "results": cached_results, "error": None}
        return SearchTaskResponse(task_id=task_id, status="completed")

    search_tasks[task_id] = {"status": "pending", "results": None, "error": None}
    task = asyncio.create_task(_run_search_task(task_id, request.query, min(request.limit, FAST_SEARCH_LIMIT_PER_SITE), cache_key))
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=INLINE_SEARCH_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        return SearchTaskResponse(task_id=task_id, status=search_tasks[task_id]["status"])

    return SearchTaskResponse(task_id=task_id, status=search_tasks[task_id]["status"])


@app.get("/amazon/status/{task_id}", response_model=SearchStatusResponse)
async def amazon_search_status(task_id: str) -> SearchStatusResponse:
    task = search_tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Unknown task_id.")

    return SearchStatusResponse(
        task_id=task_id,
        status=task["status"],
        results=task["results"],
        error=task["error"],
        message=task.get("message"),
    )


@app.post("/amazon/details", response_model=DetailsResponse)
async def amazon_details(request: DetailsRequest, http_request: Request) -> DetailsResponse:
    print(
        f"[Details] Incoming headers user_agent={http_request.headers.get('user-agent')!r} "
        f"origin={http_request.headers.get('origin')!r} referer={http_request.headers.get('referer')!r} "
        f"ngrok_skip={http_request.headers.get('ngrok-skip-browser-warning')!r}",
        flush=True,
    )
    received_nexus_id = request.nexus_id
    print(f"[Details] Received nexus_id repr={received_nexus_id!r}", flush=True)
    if received_nexus_id.startswith("catalog_"):
        store, _, sku = received_nexus_id[len("catalog_"):].partition("_")
        hit = catalog_index.get(store, sku)
        if hit is None:
            raise HTTPException(status_code=404, detail="Product is no longer in the catalogue.")
        return DetailsResponse(
            nexus_id=received_nexus_id, site=hit["store"], provider_name=hit["store_name"], title=hit["title"],
            price=hit["price_text"], image=hit["image"], url=hit["url"], variations=[],
        )
    print(f"[Details] Registry size={len(product_registry)} contains={received_nexus_id in product_registry}", flush=True)
    result = product_registry.get(received_nexus_id)
    if result is None:
        result = _restore_product_by_nexus_id(received_nexus_id)
    if result is None or not result.url:
        print(f"[Details] Registry miss for nexus_id repr={received_nexus_id!r}", flush=True)
        print(f"[Details] Known registry ids={list(product_registry.keys())[:10]!r}", flush=True)
        raise HTTPException(status_code=404, detail="Unknown or expired nexus_id. Search again before requesting details.")

    print(f"[Details] Matched nexus_id repr={result.nexus_id!r}", flush=True)
    print(f"[Details] Registry URL={result.url}", flush=True)
    try:
        if result.site == "aliexpress":
            variations = await agent.get_aliexpress_variations(result.url)
        elif result.site == "next":
            variations = await agent.get_next_variations(result.url)
        elif result.site == "amazon":
            variations = await agent.get_variations(result.url)
        elif result.site in HTTP_PROVIDER_SITES:
            variations = await agent.get_http_provider_variations(result.site, result.url)
        else:
            variations = []
        result.variations = variations
        response = _to_details_response(result, "en")
        print(f"[Details] Response JSON={response.model_dump_json().encode('ascii', errors='backslashreplace').decode('ascii')}", flush=True)
        return response
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _to_response(result: ProductResult, source_language: str) -> ProductResponse:
    title = _translate_text(result.title, source="en", target=source_language) if source_language != "en" else result.title
    return ProductResponse(
        nexus_id=result.nexus_id,
        site=result.site,
        provider_name=result.provider_name or PROVIDER_NAMES.get(result.site, result.site),
        title=title,
        price=result.price,
        image=result.image,
        url=result.url,
    )


HEBREW_TO_ENGLISH_FALLBACK = {
    "אוזניות": "headphones",
    "מחשב נייד": "laptop",
    "מכונת כביסה": "washing machine",
    "שעון יד": "watch",
    "מקלדת bluetooth": "bluetooth keyboard",
    "מקלדת בלוטות'": "bluetooth keyboard",
    "חולצה": "t-shirt",
    "נעלי אדידס": "adidas",
    "נעלי ריצה": "running shoes",
    "פנס ראש": "headlamp",
    "מצלמה": "camera",
    "מסך מחשב": "computer monitor",
    "מסרק חשמלי": "electric comb",
    "מגבת": "towel",
    "כוס תרמית": "thermos",
    "מטען לאייפון": "iphone charger",
    "מכונת קפה": "coffee machine",
    "דיסק קשיח": "external hard drive",
    "מזרן": "mattress",
    "עיפרון": "pencil",
    "מברשת שיניים חשמלית": "electric toothbrush",
    "מברשת שיניים": "toothbrush",
    "בקבוק מים": "water bottle",
    "נעלי ריצה": "running shoes",
    "סניקרס": "sneakers",
    "אייפון": "iphone",
}

def _search_query_for_amazon(query: str, source_language: str) -> str:
    normalized = query.strip().lower()
    overrides = {
        "מגף אוסטרלי": "Australian boot Blundstone",
        "מגפיים אוסטרליות": "Australian boots Blundstone",
        "מגפיים אוסטרליים": "Australian boots Blundstone",
    }
    if normalized in overrides:
        return overrides[normalized]
    if source_language == "en":
        return query
    if normalized in HEBREW_TO_ENGLISH_FALLBACK:
        return HEBREW_TO_ENGLISH_FALLBACK[normalized]
    translated = _translate_text(query, source=source_language, target="en")
    return translated if translated.strip() else query


async def _noop() -> list[ProductResult]:
    return []


async def _run_with_timeout(name: str, coro, timeout: float) -> list[ProductResult]:
    try:
        result = await asyncio.wait_for(coro, timeout=timeout)
        print(f"[{name}] Completed results={len(result)}", flush=True)
        return result
    except asyncio.TimeoutError:
        print(f"[{name}] Timeout after {timeout}s", flush=True)
        return []
    except Exception as exc:
        print(f"[{name}] Failed: {exc}", flush=True)
        return []


async def _run_search_task(task_id: str, query: str, limit: int, cache_key: str) -> None:
    search_tasks[task_id]["status"] = "running"
    task_started = time.perf_counter()
    try:
        source_language = _detect_source_language(query)
        amazon_query = _search_query_for_amazon(query, source_language)
        hebrew_query = _translate_text(query, source=source_language, target="iw") if source_language == "en" else query
        print(f"[Search] Original query='{query}' en='{amazon_query}' he='{hebrew_query}'", flush=True)
        per_site_limit = FAST_SEARCH_LIMIT_PER_SITE
        intent = _detect_intent(query) or _detect_intent(amazon_query)
        skip_providers: set[str] = intent["skip_providers"] if intent else set()
        if intent:
            print(f"[Intent] Detected intent={intent['name']!r} skip={skip_providers}", flush=True)
        shopping_il_query = hebrew_query if hebrew_query else amazon_query

        # ---- Category routing ----
        category = _detect_category(query, hebrew_query)
        cat_skip = CATEGORY_SKIP.get(category, set())
        skip_providers = skip_providers | cat_skip
        print(f"[Category] category={category!r} extra_skip={cat_skip}", flush=True)

        def _http_query_for_site(site: str) -> str:
            if site in FASHION_HTTP_SITES:
                return amazon_query if source_language == "iw" else query
            return hebrew_query

        # food: search supermarket XML first, skip non-food providers
        shufersal_task = (
            _run_with_timeout("shufersal_xml", _search_shufersal(hebrew_query or query, per_site_limit * 3), 30.0)
            if category == "food" else _run_with_timeout("shufersal_xml", _noop(), 1.0)
        )

        provider_tasks = [
            shufersal_task,
            _run_with_timeout("amazon", _fast_search_amazon(amazon_query, per_site_limit) if "amazon" not in skip_providers else _noop(), AMAZON_PROVIDER_TIMEOUT_SECONDS),
            _run_with_timeout("temu", _fast_search_temu(amazon_query, per_site_limit) if "temu" not in skip_providers else _noop(), PER_PROVIDER_TIMEOUT_SECONDS),
            _run_with_timeout("aliexpress", _fast_search_aliexpress(amazon_query, per_site_limit) if "aliexpress" not in skip_providers else _noop(), PER_PROVIDER_TIMEOUT_SECONDS),
            _run_with_timeout("next", _fast_search_next(hebrew_query, per_site_limit) if "next" not in skip_providers else _noop(), PER_PROVIDER_TIMEOUT_SECONDS),
            _run_with_timeout("shopping_graph_il", _fast_search_shopping_graph_il(shopping_il_query, per_site_limit) if "shopping_graph_il" not in skip_providers else _noop(), PER_PROVIDER_TIMEOUT_SECONDS),
            _run_with_timeout("zap", _fast_search_zap(shopping_il_query, per_site_limit) if category != "food" and "zap" not in skip_providers else _noop(), SLOW_PROVIDER_TIMEOUT_SECONDS),
            *[
                _run_with_timeout(
                    site,
                    _fast_search_http_provider(site, _http_query_for_site(site), per_site_limit) if site not in skip_providers else _noop(),
                    SLOW_PROVIDER_TIMEOUT_SECONDS if site in {"ksp", "machsanei_hashmal"} else PER_PROVIDER_TIMEOUT_SECONDS,
                )
                for site in HTTP_PROVIDER_SITES
            ],
        ]
        site_results = await asyncio.gather(*provider_tasks)
        results: list[ProductResult] = []
        counts: dict[str, int] = {}
        sites = ["shufersal_xml", "amazon", "temu", "aliexpress", "next", "shopping_graph_il", "zap", *HTTP_PROVIDER_SITES]
        for index, site in enumerate(sites):
            provider_result = site_results[index]
            if not isinstance(provider_result, list):
                counts[site] = 0
                continue
            relevant_results = []
            for result in provider_result:
                if result.site not in (site, "shufersal", "shufersal_xml"):
                    continue
                # Supermarket sources already filtered by keyword match
                if result.site in ("shufersal", "shufersal_xml", "zap"):
                    relevant_results.append(result)
                    continue
                if _has_negative_match(query, result.title) or _has_negative_match(amazon_query, result.title):
                    print(f"[Filter] Negative match dropped from {site}: {result.title!r}", flush=True)
                    continue
                if not (AmazonAgent.is_title_relevant(query, result.title)
                        or AmazonAgent.is_title_relevant(hebrew_query, result.title)
                        or AmazonAgent.is_title_relevant(amazon_query, result.title)):
                    print(f"[Filter] Dropped unrelated item from {site}: {result.title!r}", flush=True)
                    continue
                print(f"[Filter] Kept {result.title!r} for query {query!r}", flush=True)
                relevant_results.append(result)
            print(f"[Search Summary] {site}: raw={len(provider_result)} filtered={len(relevant_results)}", flush=True)
            capped = relevant_results[:per_site_limit]
            counts[site] = len(capped)
            results.extend(capped)
        print(
            f"[Search] Aggregated {counts} total={len(results)}",
            flush=True,
        )
        _store_products(results)
        response_results = [_to_response(result, source_language) for result in results]
        search_tasks[task_id]["results"] = response_results
        if response_results:
            _write_cached_search(cache_key, response_results, results)
        search_tasks[task_id]["status"] = "completed"
        _log_search(query, "live", task_started, len(response_results))
    except Exception as exc:
        search_tasks[task_id]["error"] = str(exc)
        search_tasks[task_id]["status"] = "failed"
        _log_search(query, "live", task_started, 0, str(exc))


def _direct_to_results(items: list[dict]) -> list[ProductResult]:
    return [
        ProductResult(
            nexus_id=i["nexus_id"], site=i["site"], title=i["title"], price=i["price"],
            url=i["url"], image=i["image"], variations=[], provider_name=i["provider_name"],
        )
        for i in items
    ]


async def _fast_search_zap(query: str, limit: int) -> list[ProductResult]:
    return _direct_to_results(await il_direct.search_zap(query, limit * 2))


async def _search_shufersal(query: str, limit: int) -> list[ProductResult]:
    """Live Shufersal catalogue first (prices + images + product links), XML price files as fallback."""
    try:
        live = _direct_to_results(await il_direct.search_shufersal_live(query, limit))
    except Exception as exc:
        print(f"[ShufersalLive] Failed: {exc}", flush=True)
        live = []
    return live or await _search_shufersal_xml(query, limit)


@app.get("/debug/direct")
async def debug_direct(q: str) -> dict:
    import time as _t
    t0 = _t.time(); zap = await il_direct.search_zap(q, 3); t1 = _t.time()
    shuf = await il_direct.search_shufersal_live(q, 3); t2 = _t.time()
    return {"last_errors": il_direct.LAST_ERRORS[-6:], "zap": zap, "zap_seconds": round(t1 - t0, 2), "shufersal": shuf, "shufersal_seconds": round(t2 - t1, 2)}


async def _fast_search_temu(query: str, limit: int) -> list[ProductResult]:
    print(f"[Temu Search] Wrapper invoked query={query!r} limit={limit}", flush=True)
    try:
        return await agent.fast_search_temu(query=query, limit=limit)
    except Exception as exc:
        print(f"[Temu Search] Wrapper failed: {exc}", flush=True)
        return []


async def _fast_search_aliexpress(query: str, limit: int) -> list[ProductResult]:
    try:
        async with agent_lock:
            return await agent.fast_search_aliexpress(query=query, limit=limit)
    except Exception as exc:
        print(f"[AliExpress Search] Failed: {exc}", flush=True)
        return []


async def _fast_search_next(query: str, limit: int) -> list[ProductResult]:
    try:
        return await agent.fast_search_next(query=query, limit=limit)
    except Exception as exc:
        print(f"[Next Search] Failed: {exc}", flush=True)
        return []


_ISRAEL_EC2_SITES = {"ksp", "ivory", "terminal_x", "nike", "adidas"}
_ISRAEL_EC2_SITE_MAP = {"terminal_x": "terminal-x", "nike": "nike"}

async def _fast_search_via_ec2_israel(site: str, query: str, limit: int) -> list[ProductResult]:
    """Route to EC2 Israel VPS to bypass geo-blocking on Israeli stores."""
    import os
    base_url = os.environ.get("ISRAEL_SCRAPER_URL", "http://51.17.133.113:8000")
    ec2_site = _ISRAEL_EC2_SITE_MAP.get(site, site.replace("_", "-"))
    url = f"{base_url}/scrape/{ec2_site}"
    try:
        async with __import__("httpx").AsyncClient(timeout=12) as client:
            r = await client.get(url, params={"q": query})
            data = r.json()
            results = []
            for item in data.get("results", [])[:limit]:
                item_name = item.get("name", "") or ""
                item_url = item.get("url", "") or ""
                raw_price = item.get("price")
                price_str = f"₪{float(raw_price):.2f}" if raw_price not in (None, "", 0) else None
                nexus_id = AmazonAgent._build_nexus_id(site, item_url or item_name)
                results.append(ProductResult(
                    nexus_id=nexus_id,
                    site=site,
                    title=item_name,
                    price=price_str,
                    url=item_url if item_url.startswith("http") else None,
                    image=item.get("image"),
                    variations=[],
                    provider_name=item.get("store") or PROVIDER_NAMES.get(site, site),
                ))
            print(f"[EC2-IL {site}] Got {len(results)} results via Israeli IP", flush=True)
            return results
    except Exception as exc:
        print(f"[EC2-IL {site}] Failed: {exc}", flush=True)
        return []


async def _fast_search_http_provider(site: str, query: str, limit: int) -> list[ProductResult]:
    # Try EC2 Israel first for geo-blocked Israeli stores
    if site in _ISRAEL_EC2_SITES:
        ec2_results = await _fast_search_via_ec2_israel(site, query, limit)
        if ec2_results:
            return ec2_results
        # Fallback to direct scrape (may fail due to geo-block)
    try:
        return await agent.fast_search_http_provider(site=site, query=query, limit=limit)
    except Exception as exc:
        print(f"[{site} Search] Failed: {exc}", flush=True)
        return []


async def _fast_search_shopping_graph_il(query: str, limit: int) -> list[ProductResult]:
    try:
        return await agent.fast_search_shopping_graph_il(query=query, limit=limit)
    except Exception as exc:
        print(f"[ShoppingIL] Wrapper failed: {exc}", flush=True)
        return []


async def _fast_search_amazon(query: str, limit: int) -> list[ProductResult]:
    print(f"[Amazon Search] Starting query={query!r} limit={limit}", flush=True)
    try:
        http_results = await _fast_search_amazon_http_async(query, limit)
        print(f"[Amazon Search] HTTP returned {len(http_results)} results", flush=True)
        if http_results:
            return http_results
    except Exception as exc:
        print(f"[Amazon Search] HTTP failed: {exc}", flush=True)
    print("[Amazon Search] SerpAPI fallback", flush=True)
    try:
        async with agent_lock:
            serpapi_results = await agent.fast_search_amazon_serpapi(query=query, limit=limit)
        if serpapi_results:
            return serpapi_results
    except Exception as exc:
        print(f"[Amazon Search] SerpAPI failed: {exc}", flush=True)
    return []


async def _fast_search_amazon_http_async(query: str, limit: int) -> list[ProductResult]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    url = f"https://www.amazon.com/s?k={quote_plus(query)}"
    print(f"[Amazon httpx] Requesting {url}", flush=True)
    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=3.5, verify=False) as client:
        response = await client.get(url)
    print(f"[Amazon httpx] status={response.status_code} len={len(response.text)}", flush=True)
    if response.status_code >= 400:
        return []
    return _parse_amazon_html(response.text, limit)


def _parse_amazon_html(html_text: str, limit: int) -> list[ProductResult]:
    results: list[ProductResult] = []
    cards = re.findall(
        r'<div[^>]+data-component-type="s-search-result"[\s\S]*?</div>\s*</div>\s*</div>\s*</div>',
        html_text,
    )
    for card in cards:
        if len(results) >= limit:
            break
        title_match = re.search(r'<h2[\s\S]*?<span[^>]*>(.*?)</span>', card)
        href_match = re.search(r'<a[^>]+class="[^"]*a-link-normal[^"]*"[^>]+href="([^"]+)"', card)
        image_match = re.search(r'<img[^>]+class="[^"]*s-image[^"]*"[^>]+data-a-dynamic-image="([^"]+)"', card)
        if not image_match:
            image_match = re.search(r'<img[^>]+class="[^"]*s-image[^"]*"[^>]+src="([^"]+)"', card)
        price_match = re.search(r'<span[^>]+class="a-offscreen"[^>]*>(.*?)</span>', card)
        if not title_match:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip()
        if not title:
            continue
        href = html.unescape(href_match.group(1)) if href_match else None
        prod_url = f"https://www.amazon.com{href}" if href and href.startswith("/") else href
        prod_url = AmazonAgent.normalize_product_url(prod_url)
        price_str = html.unescape(price_match.group(1)).strip() if price_match else None
        results.append(ProductResult(
            nexus_id=AmazonAgent._build_nexus_id("amazon", prod_url or title),
            site="amazon", title=title, price=price_str, url=prod_url,
            image=None, variations=[], provider_name="Amazon",
        ))
    return results


def _fast_search_amazon_http(query: str, limit: int) -> list[ProductResult]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    url = f"https://www.amazon.com/s?k={quote_plus(query)}"
    print(f"[Amazon HTTP] Requesting {url}", flush=True)
    response = requests.get(
        url,
        headers=headers,
        timeout=3,
        verify=False,
    )
    print(f"[Amazon HTTP] status={response.status_code} cards={len(re.findall(r'<div[^>]+data-component-type="s-search-result"', response.text))} len={len(response.text)}", flush=True)
    response.raise_for_status()

    results: list[ProductResult] = []
    cards = re.findall(
        r'<div[^>]+data-component-type="s-search-result"[\s\S]*?</div>\s*</div>\s*</div>\s*</div>',
        response.text,
    )
    for card in cards:
        title_match = re.search(r'<h2[\s\S]*?<span[^>]*>(.*?)</span>', card)
        href_match = re.search(r'<a[^>]+class="[^"]*a-link-normal[^"]*"[^>]+href="([^"]+)"', card)
        image_match = re.search(r'<img[^>]+class="[^"]*s-image[^"]*"[^>]+data-a-dynamic-image="([^"]+)"', card)
        if not image_match:
            image_match = re.search(r'<img[^>]+class="[^"]*s-image[^"]*"[^>]+src="([^"]+)"', card)
        price_match = re.search(r'<span[^>]+class="a-offscreen"[^>]*>(.*?)</span>', card)
        if not title_match:
            continue

        title = html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip()
        if not title:
            continue

        href = html.unescape(href_match.group(1)) if href_match else None
        url = f"https://www.amazon.com{href}" if href and href.startswith("/") else href
        url = AmazonAgent.normalize_product_url(url)
        if image_match:
            raw_image = html.unescape(image_match.group(1))
            # data-a-dynamic-image is JSON: {"https://...":[[w,h],...], ...}
            try:
                import json as _json
                dyn = _json.loads(raw_image)
                if isinstance(dyn, dict) and dyn:
                    image = max(dyn.keys(), key=lambda u: (dyn[u][0][0] if dyn[u] else 0))
                else:
                    image = raw_image
            except Exception:
                image = raw_image
        else:
            image = None
        price = html.unescape(price_match.group(1)).strip() if price_match else None
        nexus_id = AmazonAgent._build_nexus_id("amazon", url or title)

        results.append(
            ProductResult(
                nexus_id=nexus_id,
                site="amazon",
                title=title,
                price=price,
                url=url,
                image=image,
                variations=[],
            )
        )
        if len(results) >= limit:
            break

    return results


async def _fast_search_placeholder(site: str, query: str, limit: int) -> list[ProductResult]:
    return []


def _to_details_response(result: ProductResult, source_language: str) -> DetailsResponse:
    product = _to_response(result, source_language)
    return DetailsResponse(
        nexus_id=product.nexus_id,
        site=product.site,
        provider_name=product.provider_name,
        title=product.title,
        price=product.price,
        image=product.image,
        variations=[_variation_to_response(variation, source_language) for variation in result.variations],
    )


def _store_products(results: list[ProductResult]) -> None:
    for result in results:
        if _is_valid_nexus_product(result):
            product_registry[result.nexus_id] = result


def _is_valid_nexus_product(result: ProductResult) -> bool:
    if result.site == "amazon":
        return result.nexus_id.startswith("amazon_") and bool(result.url and result.url.startswith("https://www.amazon.com/"))
    if result.site == "aliexpress":
        return result.nexus_id.startswith("aliexpress_") and bool(result.url and result.url.startswith("https://www.aliexpress.com/item/"))
    if result.site == "next":
        return result.nexus_id.startswith("next_") and bool(result.url and result.url.startswith("https://www.next.co.il/"))
    if result.site in ("shufersal", "shufersal_xml"):
        return result.nexus_id.startswith("shufersal_") and bool(result.title)
    if result.site in HTTP_PROVIDER_SITES:
        return result.nexus_id.startswith(f"{result.site}_") and bool(result.url and result.url.startswith("https://"))
    return False


def _search_cache_key(query: str, limit: int) -> str:
    # Include BUILD_TAG so deployments auto-invalidate stale cache
    return f"{BUILD_TAG}::{query.strip().lower()}::{limit}"


def _read_cached_search(cache_key: str) -> list[ProductResponse] | None:
    entry = SEARCH_MEMORY_CACHE.get(cache_key)
    source = "memory"
    if entry is None:
        entry = _load_search_cache().get(cache_key)
        source = "disk"
    if not entry:
        return None
    if time.time() - entry.get("created_at", 0) > SEARCH_CACHE_TTL_SECONDS:
        SEARCH_MEMORY_CACHE.pop(cache_key, None)
        return None
    cached_results = entry.get("results", [])
    if not cached_results:
        return None
    # cache_key format: BUILD_TAG::query::limit — extract query (index 1)
    parts = cache_key.split("::", 2)
    original_query = parts[1] if len(parts) >= 2 else cache_key
    normalized_results = []
    for item in cached_results:
        if "provider_name" not in item:
            item = {**item, "provider_name": PROVIDER_NAMES.get(item.get("site"), item.get("site", ""))}
        if not AmazonAgent.is_title_relevant(original_query, item.get("title", "")):
            print(f"[Filter] Dropped unrelated cached item from {item.get('site')}: {item.get('title')!r}", flush=True)
            continue
        normalized_results.append(ProductResponse(**item))
    if normalized_results:
        SEARCH_MEMORY_CACHE[cache_key] = entry
        print(f"[Cache] Hit from {source} key={cache_key} results={len(normalized_results)}", flush=True)
    return normalized_results or None


def _write_cached_search(cache_key: str, results: list[ProductResponse], products: list[ProductResult]) -> None:
    cache = _load_search_cache()
    entry = {
        "created_at": time.time(),
        "results": [result.model_dump() for result in results],
        "products": [
            {
                "nexus_id": product.nexus_id,
                "site": product.site,
                "provider_name": product.provider_name or PROVIDER_NAMES.get(product.site, product.site),
                "title": product.title,
                "price": product.price,
                "url": product.url,
                "image": product.image,
                "variations": [],
            }
            for product in products
        ],
    }
    cache[cache_key] = entry
    SEARCH_MEMORY_CACHE[cache_key] = entry
    SEARCH_CACHE_PATH.write_text(json.dumps(cache), encoding="utf-8")


def _load_search_cache() -> dict[str, Any]:
    if not SEARCH_CACHE_PATH.exists():
        return {}
    try:
        return json.loads(SEARCH_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _restore_product_by_nexus_id(nexus_id: str) -> ProductResult | None:
    entries = list(SEARCH_MEMORY_CACHE.values())
    entries.extend(_load_search_cache().values())
    for entry in entries:
        if time.time() - entry.get("created_at", 0) > SEARCH_CACHE_TTL_SECONDS:
            continue
        for product in entry.get("products", []):
            if product.get("nexus_id") != nexus_id:
                continue
            try:
                result = ProductResult(**product)
            except TypeError:
                return None
            if _is_valid_nexus_product(result):
                product_registry[result.nexus_id] = result
                print(f"[Details] Restored nexus_id from cache repr={result.nexus_id!r}", flush=True)
                return result
    return None


def _restore_cached_products(cache_key: str) -> None:
    entry = SEARCH_MEMORY_CACHE.get(cache_key)
    if entry is None:
        entry = _load_search_cache().get(cache_key)
    if not entry or time.time() - entry.get("created_at", 0) > SEARCH_CACHE_TTL_SECONDS:
        return
    for product in entry.get("products", []):
        try:
            result = ProductResult(**product)
        except TypeError:
            continue
        if _is_valid_nexus_product(result):
            product_registry[result.nexus_id] = result


def _variation_to_response(variation: VariationResult, source_language: str) -> VariationResponse:
    label = _translate_text(variation.label, source="en", target=source_language) if source_language != "en" else variation.label
    return VariationResponse(type=variation.type, label=label, in_stock=variation.in_stock, price=variation.price)


def _detect_source_language(text: str) -> str:
    if any("\u0590" <= character <= "\u05ff" for character in text):
        return "iw"
    if text.isascii():
        return "en"
    return "auto"


def _translate_text(text: str, source: str, target: str) -> str:
    if not text.strip() or source == target:
        return text
    original_get = requests.get
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    def netfree_get(*args: Any, **kwargs: Any):
        kwargs.setdefault("verify", False)
        return original_get(*args, **kwargs)

    try:
        requests.get = netfree_get
        return _translator(source, target).translate(text)
    except Exception:
        return text
    finally:
        requests.get = original_get


@lru_cache(maxsize=32)
def _translator(source: str, target: str) -> GoogleTranslator:
    return GoogleTranslator(source=source, target=target)
