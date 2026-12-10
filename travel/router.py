# -*- coding: utf-8 -*-
"""FastAPI router for travel search, phase 0. The main session mounts it:

    from travel.router import router as travel_router
    app.include_router(travel_router)

The parser, link and answer code make NO network call. Since phase 1 the router adds `itineraries` (flights) and
`stays` (hotels) through travel/live, the only code allowed to go out: one read-only search per shopper search and
source, cached, rate-limited. Switches: TRAVEL_LIVE=0 (everything off), TRAVEL_LIVE_ISRAIR=0, TRAVEL_LIVE_ELAL=0,
TRAVEL_LIVE_FATTAL=0 (see travel/README.md). With everything off no connection is ever opened.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from .answer import answer
from .links import VERIFICATION
from .live.service import add_live, default_service

router = APIRouter()


def set_product_probe(fn) -> None:
    """The server may pass `fn(query) -> bool` (True = the catalogue has exact matches for the whole query).
    A place name inside a product name is then not read as travel without a travel word or a date."""
    from . import parser
    parser.PRODUCT_PROBE = fn


class TravelSearch(BaseModel):
    query: str
    context: Optional[Dict[str, Any]] = None
    live: bool = True          # false: answer at once (understanding + links), no source is asked
    only: Optional[List[str]] = None   # ask just these sources, e.g. ["israir"], then ["elal"] (two-stage fill)


@router.post("/travel/search")
def travel_search(body: TravelSearch) -> Dict[str, Any]:
    only = [x for x in (body.only or []) if x in ("israir", "elal", "fattal", "travelpayouts")] or None
    return add_live(answer(body.query, body.context), live=body.live, only=only)


@router.get("/travel/health")
def travel_health() -> Dict[str, Any]:
    ids = {"TRAVELPAYOUTS_MARKER": "aviasales", "BOOKING_AID": "booking", "EXPEDIA_CAMREF": "expedia",
           "AGODA_CID": "agoda"}
    live = default_service().stats()
    live_on = any(v["enabled"] for v in list(live["sources"].values()) + list(live["stay_sources"].values()))
    return {"ok": True, "phase": 1 if live_on else 0, "prices": live_on, "network_calls": live_on, "live": live,
            "partner_ids_set": {v: bool((os.environ.get(k) or "").strip()) for k, v in ids.items()},
            "link_formats": VERIFICATION,
            "unverified_providers_on": os.environ.get("TRAVEL_ENABLE_UNVERIFIED") == "1"}
