# -*- coding: utf-8 -*-
"""FastAPI router for travel search, phase 0. The main session mounts it:

    from travel.router import router as travel_router
    app.include_router(travel_router)

Makes NO outgoing network call: it only reads the request, parses it with rules and builds link strings.
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from .answer import answer
from .links import VERIFICATION

router = APIRouter()


class TravelSearch(BaseModel):
    query: str
    context: Optional[Dict[str, Any]] = None


@router.post("/travel/search")
def travel_search(body: TravelSearch) -> Dict[str, Any]:
    return answer(body.query, body.context)


@router.get("/travel/health")
def travel_health() -> Dict[str, Any]:
    ids = {"TRAVELPAYOUTS_MARKER": "aviasales", "BOOKING_AID": "booking", "EXPEDIA_CAMREF": "expedia",
           "AGODA_CID": "agoda"}
    return {"ok": True, "phase": 0, "prices": False, "network_calls": False,
            "partner_ids_set": {v: bool((os.environ.get(k) or "").strip()) for k, v in ids.items()},
            "link_formats": VERIFICATION,
            "unverified_providers_on": os.environ.get("TRAVEL_ENABLE_UNVERIFIED") == "1"}
