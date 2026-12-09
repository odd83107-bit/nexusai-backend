"""Stores that expose the Universal Commerce Protocol (every Shopify store): the official agent API.

The store publishes `/.well-known/ucp` and an MCP endpoint with a `search_catalog` tool. We identify
ourselves with the agent profile served by our backend at /ucp/agent-profile.json. No key, no fee.
There is no "list everything" call, so the catalogue is collected through category search terms.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import AsyncIterator

import httpx

from ..models import APPAREL_VERTICALS, Product, apparel_attrs, clean_text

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
MAX_PAGES_PER_SEED = 12


@dataclass(frozen=True)
class UcpStore:
    KEY: str
    NAME: str
    endpoint: str
    vertical: str = "electronics"

    async def _search(self, client: httpx.AsyncClient, query: str, cursor: str | None) -> dict:
        pagination = {"limit": 50}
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
                await asyncio.sleep(min(int(r.headers.get("retry-after", 20)), 90))
                continue
            if r.status_code != 200:
                return {}
            content = (r.json().get("result") or {}).get("content") or []
            return json.loads(content[0]["text"]) if content else {}
        return {}

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        seen: set[str] = set()
        for seed in SEEDS[self.vertical]:
            cursor = None
            for _ in range(MAX_PAGES_PER_SEED):
                data = await self._search(client, seed, cursor)
                for it in data.get("products") or []:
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


STORES = [
    UcpStore("kerenby", "חשמל הקרן", "https://keremby-il.myshopify.com/api/ucp/mcp"),
    UcpStore("homecenter", "הום סנטר", "https://homecenter2.myshopify.com/api/ucp/mcp"),
]
