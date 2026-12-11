"""Stores that expose the Universal Commerce Protocol (every Shopify store): the official agent API.

The store publishes `/.well-known/ucp` and an MCP endpoint with a `search_catalog` tool. We identify
ourselves with the agent profile served by our backend at /ucp/agent-profile.json. No key, no fee.
There is no "list everything" call, so the catalogue is collected through category search terms.

Electronics, fashion and sports: the fixed seed lists below, as before.

Every other vertical (pharma, games, furniture, and any vertical not known here) walks the store's catalogue:
- Measured on Shopify stores (2026-12-10): every query returns at most 1,000 products (20 pages of 50); an empty
  query lists the catalogue in store order, often whole on stores under 1,000 products, but some stores end it
  early (pharm2u: 350 of 4,901); a word returns only the products that match it (often a few dozen).
- So the walk asks: the empty query, then the vertical's seeds, then the words of the store's own product titles
  (from its product sitemap - `/sitemap.xml`, listed in its robots.txt - most frequent first), and last, for products
  still missing, the first words of each missing title. It stops once it holds as many products as the sitemap
  lists, or when 40 title searches in a row bring nothing new (products the agent API does not offer - Toi Shop
  offers 545 of its 1,229).
- A store that sells several verticals under one endpoint (המשביר, שילב, הום סנטר - found by reading every
  `discovered*.json`) is asked only the vertical's seeds, and products whose Shopify category belongs to another
  vertical are left out; the empty query and the title words would bring the whole store.
- Pacing: 1.5 s between calls; a 429 waits for `Retry-After` (at most 90 s) and is retried three times.

Two switches in a store's `discovered*.json` entry (any vertical); a store without them behaves as before:
- `"fetch_type": true` - category = the store's own product type, brand = its vendor, read from the store's
  storefront files after the crawl (see `_with_type`). For stores that sell several kinds of things under one
  endpoint, so `category_map.json` can place each product, and for a brand on UCP rows.
- `"club_sale": true` - the store's sale prices are for club members only (motsesim: "כל המבצעים הם לחברי מועדון
  בלבד"): a variant whose list price is higher than its price is priced at the list price.
"""
from __future__ import annotations

import asyncio
import collections
import functools
import glob
import html
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import AsyncIterator, Optional
from urllib.parse import unquote

import httpx

from ..models import APPAREL_VERTICALS, Product, apparel_attrs, clean_text
from .extras import gtin

AGENT_PROFILE = "https://nexusai-backend-osr6.onrender.com/ucp/agent-profile.json"
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
           "User-Agent": "actolyx-price-comparison/1.0 (agent)"}
SEEDS = {
    "electronics": [
        "מקרר", "מקפיא", "מכונת כביסה", "מייבש כביסה", "מדיח כלים", "תנור", "כיריים", "קולט אדים", "מיקרוגל",
        "מזגן", "טלוויזיה", "שואב אבק", "מיקסר", "בלנדר", "מעבד מזון", "מכונת קפה", "קומקום", "טוסטר", "מגהץ",
        "מאוורר", "רדיאטור", "מפזר חום", "מטהר אוויר", "מכונת גילוח", "מייבש שיער", "סיר", "פלטה", "מיחם",
        "מחשב", "טאבלט", "טלפון", "אוזניות", "רמקול", "מסך", "מצלמה", "בר מים", "אופה לחם", "מטגנת",
    ],
}
SEEDS["fashion"] = ["שמלה", "חולצה", "מכנסיים", "ג'ינס", "חצאית", "ז'קט", "מעיל", "סוודר", "קפוצ'ון", "טי שירט",
                    "נעליים", "סניקרס", "מגפיים", "סנדלים", "תיק", "חגורה", "כובע", "הלבשה תחתונה", "פיג'מה", "בגד ים",
                    "גברים", "נשים", "ילדים", "תינוקות"]
SEEDS["sports"] = ["נעלי ריצה", "נעלי ספורט", "נעלי כדורגל", "נעלי כדורסל", "סניקרס", "טייץ", "חולצת ספורט", "מכנסי ספורט",
                   "אימונית", "גופיית ספורט", "כדור", "תיק ספורט", "ציוד כושר", "משקולות", "מזרן יוגה", "אופניים", "שחייה",
                   "טניס", "הליכון", "שעון ספורט", "Nike", "Adidas", "Puma", "New Balance", "Asics", "Under Armour"]
SEEDS["pharma"] = [
    "שמפו", "מרכך", "מסכה לשיער", "שמן לשיער", "ספריי לשיער", "צבע לשיער", "סרום", "קרם פנים", "קרם לחות", "קרם לילה",
    "קרם עיניים", "קרם גוף", "קרם ידיים", "קרם רגליים", "קרם הגנה", "ניקוי פנים", "מי פנים", "טונר", "מסיר איפור",
    "מסכת פנים", "פילינג", "אנטי אייג'ינג", "מסקרה", "שפתון", "גלוס", "מייקאפ", "פודרה", "סומק", "ברונזר", "צללית",
    "אייליינר", "עיפרון גבות", "לק", "בושם", "בושם לאישה", "בושם לגבר", "אדפ", "אדט", "טסטר", "דאודורנט", "סבון",
    "ג'ל רחצה", "תחליב גוף", "משחת שיניים", "מברשת שיניים", "מי פה", "גילוח", "אפטרשייב", "זקן", "חיתולים",
    "מגבונים", "קרם החתלה", "ויטמין", "תוסף תזונה", "אומגה", "פרוביוטיקה", "קולגן", "שמן אתרי",
    "shampoo", "conditioner", "serum", "cream", "lotion", "cleanser", "toner", "sunscreen", "spf", "mascara",
    "lipstick", "foundation", "perfume", "parfum", "edp", "edt", "deodorant", "body wash", "soap", "scrub",
    "toothpaste", "vitamin", "supplement", "collagen",
]
SEEDS["games"] = [
    "צעצוע", "משחק", "משחק קופסא", "משחק חשיבה", "משחק קלפים", "משחק זיכרון", "פאזל", "לגו", "אבני בניין", "הרכבה",
    "בובה", "בובת פרווה", "דמות", "פיגורה", "מכונית", "רכב", "רכבת", "מסלול", "דינוזאור", "יצירה", "צביעה",
    "פלסטלינה", "ערכת מדע", "רובוט", "שלט רחוק", "כדור", "משחק מים", "טרמפולינה", "קורקינט", "תחפושת", "מטבח",
    "פליימוביל", "ברבי", "הוט ווילס", "פוקימון", "קלפים", "פופ", "פאנקו", "אנימה", "פלייסטיישן", "נינטנדו",
    "קונסולה", "בקר", "משחק וידאו", "משחקי תינוקות", "תינוק",
    "toy", "game", "board game", "card game", "puzzle", "lego", "duplo", "technic", "doll", "plush", "figure",
    "car", "train", "robot", "pokemon", "funko", "pop", "anime", "one piece", "playstation", "ps5", "ps4",
    "nintendo switch", "xbox", "controller", "marvel", "star wars", "disney",
]
SEEDS["furniture"] = [
    "ספה", "ספה פינתית", "כורסה", "כורסת טלוויזיה", "ריקליינר", "פינת אוכל", "שולחן", "שולחן אוכל", "שולחן סלון",
    "שולחן קפה", "שולחן צד", "שולחן כתיבה", "כיסא", "כסא", "כיסא בר", "כיסא משרדי", "שרפרף", "ספסל", "פוף", "מיטה",
    "מיטה זוגית", "מיטת יחיד", "מיטה וחצי", "מזרן", "מזרון", "טופר", "ראש מיטה", "בסיס מיטה", "ארון", "ארון בגדים",
    "ארון הזזה", "שידה", "שידת לילה", "קומודה", "מזנון", "ספרייה", "מדף", "כוננית", "מראה", "שטיח", "וילון",
    "תאורה", "מנורה", "מנורת רצפה", "נברשת", "גוף תאורה", "כרית", "שמיכה", "פוך", "מצעים", "סט מצעים", "סדין",
    "מגבת", "חלוק", "ריהוט גן", "מערכת ישיבה", "ערסל", "נדנדה", "אחסון", "סל", "מתלה", "קולב", "עציץ", "אגרטל",
    "כלי הגשה", "צלחת", "כוס", "סכו\"ם", "סיר", "מחבת", "חדר ילדים", "מיטת תינוק", "עריסה", "שידת החתלה",
    "sofa", "armchair", "table", "chair", "stool", "bed", "mattress", "wardrobe", "dresser", "shelf", "desk",
    "lamp", "rug", "cushion", "pillow", "duvet", "bedding", "towel", "mirror", "outdoor",
]
# Any vertical without a list of its own: broad words most shops' titles contain.
GENERIC_SEEDS = [
    "חדש", "מבצע", "סט", "מארז", "זוג", "גדול", "קטן", "שחור", "לבן", "אפור", "כחול", "ירוק", "אדום", "ורוד", "זהב",
    "ילדים", "נשים", "גברים", "בית", "מתנה", "מקורי", "set", "new", "black", "white", "gift", "pack", "mini", "pro",
]
MAX_PAGES_PER_SEED = 12             # electronics / fashion / sports, as before

# The catalogue walk (every vertical other than electronics / fashion / sports)
WALK_PAGES = 20                     # a query never returns more than 1,000 products (20 x 50)
WALK_DELAY = 1.5                    # seconds between calls
WALK_MAX_CALLS = 2500               # per store, all phases together
STORE_WORDS = 300                   # most frequent title words asked
TITLE_SEARCHES = 1500               # searches for single missing products
TITLE_MISS_RUN = 40                 # ... given up after this many in a row bring nothing new
COMPLETE = 0.98                     # share of the sitemap's products at which the walk stops
OLD_VERTICALS = ("electronics", "fashion", "sports")
# Shopify Standard Product Taxonomy top levels a vertical may take from a store that sells several verticals
# (aa apparel, bt baby & toddler, el electronics, fr furniture, hb health & beauty, hg home & garden,
#  me media, tg toys & games, ae arts & entertainment, na uncategorized).
TAXONOMY = {"pharma": ("hb", "bt", "na"), "games": ("tg", "me", "el", "ae", "na"), "furniture": ("fr", "hg", "bt", "na")}
# ... and, for such a store's products without a Shopify category, the starts of title words that show the product
# belongs to the vertical (a word of the title must begin with one of them).
FIT_STEMS = {
    "pharma": (
        "שמפו", "מרכך", "מסכ", "סרום", "קרם", "טונר", "איפור", "מסקר", "שפתון", "גלוס", "מייקאפ", "פודר", "סומק",
        "ברונזר", "צללית", "אייליינר", "עיפרון", "עפרון", "לק ", "בושם", "בשמ", "אדפ", "אדט", "דאודורנט", "סבון",
        "תחליב", "פילינג", "משחת", "גילוח", "אפטרשייב", "חיתול", "מגבונ", "ויטמין", "תוסף", "שמן", "ג'ל", "קונסילר",
        "פריימר", "ספריי", "טיפוח", "shampoo", "conditioner", "serum", "cream", "lotion", "mascara", "lipstick",
        "perfume", "parfum", "edp", "edt", "deodorant", "soap", "vitamin",
    ),
    "games": (
        "צעצוע", "משחק", "פאזל", "לגו", "בובה", "בובת", "בובות", "דמות", "דמויות", "פיגור", "מכונית", "רכבת", "דינוזאור",
        "יציר", "צביע", "פלסטלינ", "רובוט", "קלפ", "פופ", "פאנקו", "פליימוביל", "ברבי", "קוביות", "אבני",
        "toy", "game", "puzzle", "lego", "doll", "plush", "figure", "funko", "pokemon", "playmobil",
    ),
    "furniture": (
        "ספה", "ספות", "כורס", "ריקליינר", "שולחן", "שולחנות", "כיסא", "כיסאות", "כסא", "כסאות", "שרפרף", "ספסל",
        "פוף", "מיטה", "מיטת", "מיטות", "מזרן", "מזרון", "טופר", "ארון", "ארונות", "שידה", "שידת", "שידות", "קומוד",
        "מזנון", "ספרייה", "ספריה", "מדף", "מדפים", "כוננית", "מראה", "שטיח", "וילון", "מנורה", "מנורת", "נברשת",
        "תאורה", "כרית", "כריות", "שמיכ", "פוך", "מצע", "סדין", "מגבת", "מגבות", "חלוק", "ריהוט", "ערסל", "נדנד",
        "עציץ", "אגרטל", "מפת", "פינת ישיבה", "פינת אוכל", "עריסה",
        "sofa", "armchair", "table", "chair", "stool", "bed", "mattress", "wardrobe", "dresser", "shelf", "desk",
        "lamp", "rug", "cushion", "pillow", "duvet", "mirror",
    ),
}
_STOP_WORDS = frozenset((
    "the", "and", "for", "with", "from", "set", "new", "pcs", "של", "עם", "על", "את", "או", "גם", "כל", "לא", "יח",
    "מ\"ל", "ס\"מ", "מל", "סמ", "ml", "cm", "gr", "גרם",
))


@dataclass(frozen=True)
class UcpStore:
    KEY: str
    NAME: str
    endpoint: str
    vertical: str = "electronics"

    async def _search(self, client: httpx.AsyncClient, query: str, cursor: str | None, limit: int = 50) -> dict:
        pagination = {"limit": limit}
        if cursor:
            pagination["cursor"] = cursor
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_catalog", "arguments": {
            "meta": {"ucp-agent": {"profile": AGENT_PROFILE}},
            "catalog": {"query": query, "context": {"address_country": "IL", "language": "he", "currency": "ILS"},
                        "pagination": pagination},
        }}}
        for attempt in range(4):
            r = await client.post(self.endpoint, json=body, headers=HEADERS)
            if r.status_code == 429:
                try:
                    wait = int(r.headers.get("retry-after", 20))
                except ValueError:
                    wait = 20
                await asyncio.sleep(min(max(wait, 1), 90))
                continue
            if r.status_code != 200:
                return {}
            try:
                content = (r.json().get("result") or {}).get("content") or []
                return json.loads(content[0]["text"]) if content else {}
            except (ValueError, KeyError, TypeError, AttributeError):
                return {}
        return {}

    def _flag(self, name: str) -> bool:
        """A switch from the store's entry in `discovered*.json` (`fetch_type`, `club_sale`); off when absent."""
        return bool(_store_flags().get((self.KEY, self.endpoint), {}).get(name))

    def _prepared(self, it: dict) -> dict:
        """`club_sale`: the store's sale prices are for club members only, so a variant whose list price is higher
        than its price is priced at the list price (what any shopper pays). Other stores: unchanged."""
        if not isinstance(it, dict) or not self._flag("club_sale"):
            return it
        variants = []
        for v in it.get("variants") or []:
            listed = (v.get("list_price") or {}).get("amount") if isinstance(v, dict) else None
            price = (v.get("price") or {}).get("amount") if isinstance(v, dict) else None
            if listed and price and listed > price:
                v = dict(v, price=dict(v["price"], amount=listed))
                v.pop("list_price", None)
            variants.append(v)
        return dict(it, variants=variants)

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        if not self._flag("fetch_type"):
            async for product in self._crawl(client):
                yield product
            return
        # The store's own type / vendor are read first: right after a crawl the store's storefront answers 429
        # (Shilav, measured), so the file is asked while the store is fresh, and joined to the rows at the end.
        known, state = await _read_types(client, self.KEY, self.endpoint)
        rows = [product async for product in self._crawl(client)]
        for product in await _join_types(client, self.KEY, rows, known, state):
            yield product

    async def _crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        if self.vertical not in OLD_VERTICALS:
            async for product in self._walk(client):
                yield product
            return
        seen: set[str] = set()
        for seed in SEEDS[self.vertical]:
            cursor = None
            for _ in range(MAX_PAGES_PER_SEED):
                data = await self._search(client, seed, cursor)
                for it in data.get("products") or []:
                    it = self._prepared(it)
                    pid = str(it.get("id", "")).rsplit("/", 1)[-1]
                    variants = it.get("variants") or []
                    available = [v for v in variants if (v.get("availability") or {}).get("available")]
                    amounts = [v["price"]["amount"] for v in (available or variants) if (v.get("price") or {}).get("amount")]
                    title = clean_text(it.get("title"))
                    if not pid or pid in seen or not title or not amounts or not it.get("url"):
                        continue
                    seen.add(pid)
                    media = [m.get("url") for m in it.get("media") or [] if m.get("type") == "image" and m.get("url")]
                    tags = [clean_text(t) for t in it.get("tags") or []]
                    description = clean_text(re.sub(r"<[^>]+>", " ", (it.get("description") or {}).get("html") or ""))
                    if self.vertical in APPAREL_VERTICALS:      # electronics rows stay exactly as they were
                        yield Product(
                            store=self.KEY, store_name=self.NAME, sku=pid, title=title, price=min(amounts) / 100,
                            url=it["url"], image=media[0] if media else None, brand="", category=" > ".join(tags[:4]),
                            vertical=self.vertical, in_stock=bool(available), attrs=_apparel(it, variants, tags, min(amounts) / 100),
                        )
                        continue
                    yield Product(
                        store=self.KEY, store_name=self.NAME, sku=pid, title=title, price=min(amounts) / 100,
                        url=it["url"], image=media[0] if media else None, brand="", category=" > ".join(tags[:4]),
                        vertical=self.vertical, in_stock=bool(available),
                        specs=(" | ".join(tags) + " | " + description)[:2000],
                    )
                page = data.get("pagination") or {}
                cursor = page.get("cursor")
                if not page.get("has_next_page") or not cursor:
                    break
                await asyncio.sleep(1.0)
            await asyncio.sleep(1.0)

    # ── the catalogue walk (see the module docstring) ────────────────────────────────────────────────────────────

    def _product(self, it: dict) -> Optional[Product]:
        pid = str(it.get("id", "")).rsplit("/", 1)[-1]
        variants = [v for v in it.get("variants") or [] if isinstance(v, dict)]
        available = [v for v in variants if (v.get("availability") or {}).get("available")]
        amounts = [v["price"]["amount"] for v in (available or variants) if (v.get("price") or {}).get("amount")]
        title = clean_text(it.get("title"))
        if not pid or not title or not amounts or not it.get("url"):
            return None
        media = [m.get("url") for m in it.get("media") or [] if m.get("type") == "image" and m.get("url")]
        tags = [clean_text(t) for t in it.get("tags") or []]
        description = clean_text(re.sub(r"<[^>]+>", " ", (it.get("description") or {}).get("html") or ""))
        price = min(amounts) / 100
        return Product(
            store=self.KEY, store_name=self.NAME, sku=pid, title=title, price=price,
            url=it["url"], image=media[0] if media else None, brand="", category=" > ".join(tags[:4]),
            vertical=self.vertical, in_stock=bool(available), specs=(" | ".join(tags) + " | " + description)[:2000],
            attrs=_general(it, variants, tags, price, self.vertical),
        )

    async def _ask(self, client: httpx.AsyncClient, query: str, state: dict, pages: int = WALK_PAGES,
                   limit: int = 50) -> list[Product]:
        """New products of one query, paged to its end (at most `pages`)."""
        out: list[Product] = []
        cursor = None
        for _ in range(pages):
            if state["calls"] >= WALK_MAX_CALLS:
                break
            data = await self._search(client, query, cursor, limit)
            state["calls"] += 1
            await asyncio.sleep(WALK_DELAY)
            for it in data.get("products") or []:
                if not isinstance(it, dict):
                    continue
                pid = str(it.get("id", "")).rsplit("/", 1)[-1]
                if not pid or pid in state["seen"]:
                    continue
                state["seen"].add(pid)
                if it.get("handle"):
                    state["handles"].add(str(it["handle"]))
                if state["mixed"] and not _taxonomy_ok(it, self.vertical):
                    continue          # another department of a store that sells several verticals
                product = self._product(self._prepared(it))
                if product:
                    out.append(product)
            page = data.get("pagination") or {}
            cursor = page.get("cursor")
            if not page.get("has_next_page") or not cursor:
                break
        return out

    async def _walk(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        mixed = self.endpoint in _shared_endpoints()
        state = {"calls": 0, "seen": set(), "handles": set(), "mixed": mixed}
        titles = {} if mixed else await _sitemap_titles(client, self.endpoint)
        target = len(titles)

        def done() -> bool:
            return state["calls"] >= WALK_MAX_CALLS or bool(target) and len(state["handles"]) >= target * COMPLETE

        queries = [] if mixed else [""]
        queries += SEEDS.get(self.vertical) or GENERIC_SEEDS
        if not mixed:
            queries += _title_words(titles.values())
        for query in queries:
            if done():
                break
            for product in await self._ask(client, query, state):
                yield product
        if mixed or not target:
            return
        misses = searched = 0
        for handle, title in titles.items():
            if done() or searched >= TITLE_SEARCHES or misses >= TITLE_MISS_RUN:
                break
            if handle in state["handles"] or not title:
                continue
            before = len(state["handles"])
            for product in await self._ask(client, _title_phrase(title), state, pages=1, limit=10):
                yield product
            searched += 1
            misses = 0 if len(state["handles"]) > before else misses + 1


def _apparel(it: dict, variants: list, tags: list, price: float) -> str:
    """Every size / colour variant with its stock and price, the variant SKUs, the tags and the list price."""
    names: list[str] = []
    for v in variants:
        for o in v.get("options") or []:
            if o.get("name") and o["name"] not in names:
                names.append(o["name"])
    rows, skus = [], []
    for v in variants[:120]:
        labels = {o.get("name"): clean_text(str(o.get("label") or ""))[:40] for o in v.get("options") or []}
        amount = (v.get("price") or {}).get("amount")
        rows.append([[labels.get(n, "") for n in names], 1 if (v.get("availability") or {}).get("available") else 0,
                     amount / 100 if amount else None])
        sku = clean_text(str(v.get("sku") or ""))[:60]
        if sku and sku not in skus and len(skus) < 60:
            skus.append(sku)
    listed = [((v.get("list_price") or {}).get("amount") or 0) / 100 for v in variants]
    top = max(listed, default=0)
    return apparel_attrs(
        skus=skus, handle=str(it.get("handle") or "")[:120], tags=[t for t in tags if 0 < len(t) <= 60][:40],
        list=top if top > price else None, on=[clean_text(n)[:30] for n in names], v=rows,
    )


_DIM_WORD = r"(אורך|רוחב|גובה|עומק|קוטר|עובי|length|width|height|depth|diameter)"
_DIMENSION = re.compile(_DIM_WORD + r"[^\d\n]{0,12}?(\d{1,4}(?:[.,]\d{1,2})?)\s*(ס\"מ|ס''מ|סמ|סנטימטר|cm|מ\"מ|מ''מ|mm|מטר|מ'|m)?",
                        re.IGNORECASE)
_MEASURE = re.compile(r"(?<![\d.])(\d{2,4}(?:[.,]\d)?)\s*[xX×*/]\s*(\d{2,4}(?:[.,]\d)?)(?:\s*[xX×*/]\s*(\d{2,4}(?:[.,]\d)?))?"
                      r"\s*(ס\"מ|ס''מ|סמ|cm|מ\"מ|mm)?")
_MATERIAL = re.compile(r"(?:חומר(?:ים)?|חומרי גלם|עשוי(?:ה|ים|ות)? מ|בד|ריפוד|שלדה|גימור|material|fabric|finish|frame)"
                       r"\s*[:\-–]\s*([^\n.;|]{2,60})", re.IGNORECASE)
_DIM_NAMES = {"length": "אורך", "width": "רוחב", "height": "גובה", "depth": "עומק", "diameter": "קוטר"}


def _furniture(it: dict, names: list) -> dict:
    """Dimensions (cm) and material, only where the product's description or options state them."""
    text = html.unescape(re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", (it.get("description") or {}).get("html") or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    facts: dict = {}
    dims: dict = {}
    for word, number, unit in _DIMENSION.findall(text):
        value = float(number.replace(",", "."))
        unit = (unit or "").lower()
        if unit in ("מ\"מ", "מ''מ", "mm"):
            value /= 10
        elif unit in ("מטר", "מ'", "m"):
            value *= 100
        name = _DIM_NAMES.get(word.lower(), word)
        if 0 < value <= 1000 and name not in dims:
            dims[name] = round(value, 1)
    if dims:
        facts["dims"] = dims
    measure = _MEASURE.search(text) or _MEASURE.search(clean_text(it.get("title")))
    if measure:
        facts["size"] = "x".join(x.replace(",", ".") for x in measure.groups()[:3] if x)
    materials = [clean_text(m)[:60] for m in _MATERIAL.findall(text)]
    for n in names:                                  # an option called "חומר" / "Material"
        if re.search(r"חומר|material|fabric|בד", n, re.IGNORECASE):
            materials += [clean_text(o.get("label"))[:40] for v in it.get("variants") or []
                          for o in v.get("options") or [] if o.get("name") == n and o.get("label")]
    materials = list(dict.fromkeys(m for m in materials if m))[:6]
    if materials:
        facts["material"] = materials
    return facts


def _general(it: dict, variants: list, tags: list, price: float, vertical: str) -> str:
    """`attrs` of a non-electronics, non-apparel product: raw SKU(s), barcode, options and variants, list price, the
    store's Shopify category; for furniture the stated dimensions and material. The agent API gives no vendor field,
    so `brand` is written only when a tag names it ("brand:X" / "מותג:X")."""
    names: list[str] = []
    for v in variants:
        for o in v.get("options") or []:
            if o.get("name") and o["name"] not in names and o["name"] != "Title":
                names.append(o["name"])
    rows, skus = [], []
    for v in variants[:120]:
        labels = {o.get("name"): clean_text(str(o.get("label") or ""))[:40] for o in v.get("options") or []}
        amount = (v.get("price") or {}).get("amount")
        if names:
            rows.append([[labels.get(n, "") for n in names], 1 if (v.get("availability") or {}).get("available") else 0,
                         amount / 100 if amount else None])
        sku = clean_text(str(v.get("sku") or ""))[:60]
        if sku and sku not in skus and len(skus) < 60:
            skus.append(sku)
    listed = [((v.get("list_price") or {}).get("amount") or 0) / 100 for v in variants]
    top = max(listed, default=0)
    barcode = next((g for g in map(gtin, skus) if g), "")
    brand = next((t.split(":", 1)[1].strip() for t in tags if re.match(r"(?i)(brand|vendor|מותג)\s*:", t)), "")
    category = next((str(c.get("value") or "").rsplit("/", 1)[-1] for c in it.get("categories") or []
                     if isinstance(c, dict) and c.get("taxonomy") == "shopify"), "")
    extra = _furniture(it, names) if vertical == "furniture" else {}
    return apparel_attrs(
        sku=skus[0] if skus else None, skus=skus if len(skus) > 1 else None, barcode=barcode, brand=brand,
        handle=str(it.get("handle") or "")[:120], tags=[t for t in tags if 0 < len(t) <= 60][:40],
        list=top if top > price else None, on=[clean_text(n)[:30] for n in names] or None, v=rows or None,
        taxonomy=category, **extra,
    )


def _taxonomy_ok(it: dict, vertical: str) -> bool:
    """For a store that sells several verticals: keep a product without a Shopify category, or whose category's top
    level belongs to this vertical."""
    allowed = TAXONOMY.get(vertical)
    codes = [str(c.get("value") or "").rsplit("/", 1)[-1].split("-", 1)[0] for c in it.get("categories") or []
             if isinstance(c, dict) and c.get("taxonomy") == "shopify"]
    if not allowed:
        return True
    if any(code in allowed and code != "na" for code in codes):
        return True
    if codes and not any(code in allowed for code in codes):
        return False                                 # a category of another vertical
    return _title_fits(str(it.get("title") or ""), vertical)    # no category, or "uncategorized"


def _title_fits(title: str, vertical: str) -> bool:
    """A word of the title begins with one of the vertical's stems (a Hebrew one-letter prefix ו / ה / ל / ב / מ / ש
    in front of it is allowed); two-word stems are matched as a phrase."""
    stems = FIT_STEMS.get(vertical)
    if not stems:
        return True
    text = " " + re.sub(r"[^\w'\"]+", " ", title.lower()) + " "
    for stem in stems:
        if " " in stem:
            if " " + stem in text:
                return True
        elif re.search(r"\s[והלבמש]?" + re.escape(stem), text):
            return True
    return False


@functools.lru_cache(maxsize=1)
def _shared_endpoints() -> frozenset:
    """Endpoints listed under more than one vertical (department stores), read from every `discovered*.json`."""
    verticals: dict[str, set] = collections.defaultdict(set)
    for store in STORES:
        verticals[store.endpoint].add(store.vertical)
    for path in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "discovered*.json")):
        name = os.path.basename(path)
        file_vertical = name[len("discovered-"):-len(".json")] if name.startswith("discovered-") else "electronics"
        if file_vertical.isdigit():
            file_vertical = "electronics"
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
        except (OSError, ValueError):
            continue
        for e in entries if isinstance(entries, list) else []:
            if isinstance(e, dict) and e.get("platform") == "ucp" and e.get("endpoint"):
                verticals[e["endpoint"]].add(e.get("vertical") or file_vertical)
    return frozenset(ep for ep, found in verticals.items() if len(found) > 1)


@functools.lru_cache(maxsize=1)
def _store_flags() -> dict:
    """(store key, endpoint) -> its entry's switches (`fetch_type`, `club_sale`, `site`), from every `discovered*.json`."""
    flags: dict = {}
    for path in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "discovered*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
        except (OSError, ValueError):
            continue
        for e in entries if isinstance(entries, list) else []:
            if isinstance(e, dict) and e.get("platform") == "ucp" and e.get("key") and e.get("endpoint"):
                found = {k: e[k] for k in ("fetch_type", "club_sale", "site") if e.get(k)}
                if found:
                    flags.setdefault((e["key"], e["endpoint"]), {}).update(found)
    return flags


# ── `fetch_type`: the store's own product type and vendor ─────────────────────────────────────────────────────────
# The agent API gives neither, so a store whose products must be split by type (Shilav: strollers, toys, clothes and
# bedding under one endpoint) or that needs a brand reads them from Shopify's public storefront files and joins
# them by handle: `<site>/products.json?limit=250&page=N` first (250 products a request); only when that file is
# unavailable (404 / 401 / not JSON) `<product url>.js` per product, cached by product id across runs so only new
# products are asked. A 429 that states `Retry-After` is waited out, as the store asks (Shilav: 60 s after two
# pages); a refusal - 403, a challenge, a 429 that persists - is logged and left alone for this run: no further
# retry and no switch to the other file. The file is read before the crawl: the store's storefront and its agent
# API share one allowance.
TYPE_PAGES = 200                                    # 50,000 products
TYPE_JS_PER_RUN = 1500
TYPE_CACHE_DIR = os.environ.get("UCP_TYPE_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "actolyx-ucp"))
_log = logging.getLogger(__name__)


def _refused(r: httpx.Response) -> bool:
    return r.status_code in (403, 429, 430) or "cf-mitigated" in r.headers or (
        r.status_code == 503 and "challenge" in r.text[:2000].lower())


async def _paced_get(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET that does what a 429 asks: waits its `Retry-After` (at most 120 s) and asks again, three times at most.
    Anything else - a 403, a challenge, a 429 that persists - is returned as it is, for the caller to stop on."""
    r = await client.get(url, follow_redirects=True, timeout=60, **kwargs)
    for _ in range(3):
        if r.status_code != 429 or "cf-mitigated" in r.headers:
            break
        try:
            wait = int(r.headers.get("retry-after", ""))
        except ValueError:
            break                                    # no stated wait: a refusal
        if not 0 < wait <= 120:
            break
        await asyncio.sleep(wait + 1)
        r = await client.get(url, follow_redirects=True, timeout=60, **kwargs)
    return r


def _handle_of(url: str) -> str:
    return unquote(url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1])


async def _read_types(client: httpx.AsyncClient, key: str, endpoint: str) -> tuple:
    """(handle -> (type, vendor), state) from `products.json`; state is "ok", "refused", "failed" or "unavailable"."""
    site = str(_store_flags().get((key, endpoint), {}).get("site") or "https://" + endpoint.split("/")[2]).rstrip("/")
    known: dict = {}                                 # handle -> (type, vendor)
    state = "ok"
    for page in range(1, TYPE_PAGES + 1):
        try:
            r = await _paced_get(client, site + "/products.json", params={"limit": 250, "page": page})
        except httpx.HTTPError as exc:
            _log.warning("%s: products.json page %d failed (%s); type / vendor left as they are", key, page, exc)
            state = "failed"
            break
        await asyncio.sleep(WALK_DELAY)
        if _refused(r):
            _log.warning("%s: products.json refused (HTTP %d, retry-after %s) at page %d; type / vendor not read this run",
                         key, r.status_code, r.headers.get("retry-after"), page)
            state = "refused"
            known = {}                               # a partial file would place only some products
            break
        try:
            products = r.json().get("products") if r.status_code == 200 else None
        except ValueError:
            products = None
        if products is None:
            state = "unavailable" if page == 1 else state
            break
        for p in products:
            if isinstance(p, dict) and p.get("handle"):
                known[unquote(str(p["handle"]))] = (clean_text(p.get("product_type")), clean_text(p.get("vendor")))
        if len(products) < 250:
            break
    return known, state


async def _join_types(client: httpx.AsyncClient, key: str, rows: list, known: dict, state: str) -> list:
    """`rows` with `category` = the store's product type and `brand` = its vendor, where the store gives them."""
    if state == "unavailable":
        known = dict(known)
        known.update(await _types_from_js(client, key, rows))
    for product in rows:
        kind, vendor = known.get(_handle_of(product.url), ("", ""))
        if kind:
            product.category = kind
        if vendor:
            product.brand = vendor
    return rows


async def _types_from_js(client: httpx.AsyncClient, key: str, rows: list) -> dict:
    """handle -> (type, vendor) from `<product url>.js`, one product at a time, cached by product id."""
    path = os.path.join(TYPE_CACHE_DIR, "%s.json" % re.sub(r"[^\w-]", "_", key))
    try:
        with open(path, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    asked = 0
    for product in rows:
        if product.sku in cache or asked >= TYPE_JS_PER_RUN:
            continue
        try:
            r = await _paced_get(client, product.url.split("?", 1)[0] + ".js")
        except httpx.HTTPError:
            break
        asked += 1
        await asyncio.sleep(WALK_DELAY)
        if _refused(r):
            _log.warning("%s: product .js refused (HTTP %d) after %d products; the rest wait for the next run",
                         key, r.status_code, asked - 1)
            break
        try:
            data = r.json() if r.status_code == 200 else {}
        except ValueError:
            data = {}
        cache[product.sku] = [clean_text(data.get("type")), clean_text(data.get("vendor"))]
    try:
        os.makedirs(TYPE_CACHE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except OSError:
        pass
    return {_handle_of(p.url): tuple(cache[p.sku]) for p in rows if p.sku in cache}


async def _sitemap_titles(client: httpx.AsyncClient, endpoint: str) -> dict:
    """handle -> title of every product in the store's own sitemap (one entry per product; the sitemap repeats each
    product once per site language). {} when the sitemap cannot be read."""
    base = "https://" + endpoint.split("/")[2]
    titles: dict = {}
    try:
        index = await client.get(base + "/sitemap.xml", follow_redirects=True, timeout=40)
        await asyncio.sleep(WALK_DELAY)
        if index.status_code != 200:
            return {}
        for part in re.findall(r"<loc>([^<]*sitemap_products[^<]*)</loc>", index.text)[:30]:
            r = await client.get(html.unescape(part), follow_redirects=True, timeout=40)
            await asyncio.sleep(WALK_DELAY)
            if r.status_code != 200:
                continue
            for block in re.findall(r"<url>(.*?)</url>", r.text, re.DOTALL):
                loc = re.search(r"<loc>([^<]*/products/[^<]+)</loc>", block)
                if not loc:
                    continue
                handle = unquote(html.unescape(loc.group(1))).rstrip("/").rsplit("/", 1)[-1]   # the API's handles are decoded
                title = re.search(r"<image:title>([^<]+)</image:title>", block)
                if title and not titles.get(handle):
                    titles[handle] = clean_text(html.unescape(title.group(1)))
                titles.setdefault(handle, "")
    except httpx.HTTPError:
        return titles
    return titles


def _title_words(titles) -> list[str]:
    """The store's own title words, most frequent first (each counted once per product)."""
    counts: collections.Counter = collections.Counter()
    for title in titles:
        counts.update(set(re.findall(r"[א-ת][א-ת'\"]{2,}|[a-z][a-z']{2,}", (title or "").lower())))
    return [w for w, n in counts.most_common() if n >= 3 and w not in _STOP_WORDS][:STORE_WORDS]


def _title_phrase(title: str) -> str:
    """The first words of a title, for finding that one product."""
    words = re.findall(r"[\w'\"]+", title)
    return " ".join(words[:7])


STORES = [
    UcpStore("kerenby", "חשמל הקרן", "https://keremby-il.myshopify.com/api/ucp/mcp"),
    UcpStore("homecenter", "הום סנטר", "https://homecenter2.myshopify.com/api/ucp/mcp"),
]
