"""FastAPI router. In server.py:  from food.router import router as food_router; app.include_router(food_router)"""
from typing import Optional

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from . import config, live
from .search import search

router = APIRouter(prefix="/food", tags=["food"])


class FoodSearch(BaseModel):
    q: str
    limit: Optional[int] = 20


@router.post("/search")
async def food_search(body: FoodSearch):
    text = (body.q or "").strip()[:200]
    if not text:
        return {"query": None, "count": 0, "results": [], "notes": ["כתבו מה תרצו לאכול ובאיזו עיר."], "live": "skipped"}
    return await run_in_threadpool(search, text, max(1, min(body.limit or 20, 50)))


@router.get("/health")
async def food_health():
    return {"ok": True, "stores_nothing": True,
            "sources": {"mishloha": config.source_on("mishloha"), "whitelabel": config.source_on("whitelabel")},
            "per_minute_cap": config.LIVE_PER_MINUTE, "cache_seconds": config.LIVE_CACHE_SECONDS,
            "cache_entries": len(live._cache), "counters": dict(live.stats)}
