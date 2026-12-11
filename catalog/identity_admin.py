"""Admin endpoints for the manual identity rules (`catalog/identity_rules.py`).

Add to server.py with two lines:

    from catalog import identity_admin
    app.include_router(identity_admin.router)

The path starts with /admin, so guard.py already asks for the admin key. A rule applies the next time the index is
built (the next merge/refresh, or `catalog_index.load()`); set `identity_admin.on_change` to a function that starts a
reload if it should be immediate.
"""
from __future__ import annotations

import csv
import io
from typing import Callable, Optional

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from . import identity_rules

router = APIRouter(prefix="/admin/identity", tags=["identity"])
on_change: Optional[Callable[[], None]] = None


class Product(BaseModel):
    store: str
    sku: str


class Pair(BaseModel):
    a: Product
    b: Product
    note: str = ""
    who: str = ""


class One(BaseModel):
    a: Product
    note: str = ""
    who: str = ""


def _done(rule: dict) -> dict:
    if on_change:
        on_change()
    return {"rule": rule, "applies": "at the next index build" if on_change is None else "reload started"}


def _add(kind: str, a: Product, b: Product | None, note: str, who: str) -> dict:
    try:
        rule = identity_rules.add(kind, (a.store, a.sku), (b.store, b.sku) if b else None, note, who)
    except identity_rules.Conflict as exc:
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return _done(rule)


@router.get("/rules")
def rules() -> dict:
    found = identity_rules.load_all()
    return {"count": len(found), "path": str(identity_rules.data_path()), "rules": found}


@router.get("/product")
def product(store: str, sku: str) -> dict:
    return {"rules": identity_rules.touching(store, sku)}


@router.post("/link")
def link(body: Pair) -> dict:
    """The two products are one item (MUST_LINK)."""
    return _add("must", body.a, body.b, body.note, body.who)


@router.post("/split")
def split(body: Pair) -> dict:
    """The two products are not one item (CANNOT_LINK): the second leaves the first's group."""
    return _add("cannot", body.a, body.b, body.note, body.who)


@router.post("/alone")
def alone(body: One) -> dict:
    """The product stands by itself."""
    return _add("alone", body.a, None, body.note, body.who)


@router.delete("/rules/{rule_id}")
def delete(rule_id: str) -> dict:
    if not identity_rules.remove(rule_id):
        raise HTTPException(404, "no such server rule (a rule of catalog/identity_rules.json is removed by editing the file)")
    if on_change:
        on_change()
    return {"removed": rule_id}


@router.post("/import")
def import_csv(text: str = Body(..., media_type="text/csv")) -> dict:
    """Lines: kind,store_a,sku_a,store_b,sku_b,note  (kind = must | cannot | alone; store_b/sku_b empty for alone)."""
    added, errors = 0, []
    for n, row in enumerate(csv.reader(io.StringIO(text)), 1):
        if not row or row[0].strip().startswith("#") or row[0].strip().lower() == "kind":
            continue
        row = [c.strip() for c in row] + [""] * 6
        try:
            kind = row[0].lower()
            b = (row[3], row[4]) if kind != "alone" else None
            identity_rules.add(kind, (row[1], row[2]), b, row[5], "csv")
            added += 1
        except (identity_rules.Conflict, ValueError) as exc:
            errors.append({"line": n, "error": str(exc)})
    if added and on_change:
        on_change()
    return {"added": added, "errors": errors}
