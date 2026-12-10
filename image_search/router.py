"""FastAPI router of search-by-photo. The main session mounts it in server.py:

    from image_search.router import router as image_router
    app.include_router(image_router)

    POST /image/search   a photo -> at most four catalogue products with an honest label each
    GET  /image/health   what is loaded, how much memory the process holds

It is OFF until the environment says IMAGE_SEARCH=1: the model and the vectors take memory, so switching it on is a
decision. When on, loading starts in the background at import and the product search is never delayed by it.

The photo may arrive as multipart/form-data (field `image`, optional fields `vertical`, `hint`, `box`), as the raw
bytes of the request body (the fields then go in the query string), or as JSON {"image_base64": "..."}.
"""
from __future__ import annotations

import base64
import binascii
import json
from email.parser import BytesParser
from email.policy import HTTP
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import config
from .service import BadImage, Busy, NotReady, Service

MAX_UPLOAD = 8 * 1024 * 1024


def read_upload(content_type: str, body: bytes) -> Tuple[bytes, Dict[str, str]]:
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind == "multipart/form-data":
        message = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
        image, fields = b"", {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            data = part.get_payload(decode=True) or b""
            if name in ("image", "file", "photo") and not image:
                image = data
            elif name:
                fields[str(name)] = data.decode("utf-8", "replace").strip()
        return image, fields
    if kind == "application/json":
        data = json.loads(body.decode("utf-8"))
        text = str(data.get("image_base64") or data.get("image") or "")
        if text.startswith("data:"):
            text = text.split(",", 1)[-1]
        return base64.b64decode(text), {k: str(v) for k, v in data.items() if k in ("vertical", "hint", "box") and v is not None}
    return body, {}


def parse_box(text: str) -> Optional[Tuple[float, float, float, float]]:
    try:
        values = [float(v) for v in str(text).replace(";", ",").split(",")]
    except ValueError:
        return None
    return tuple(values) if len(values) == 4 and values[0] < values[2] and values[1] < values[3] else None      # type: ignore[return-value]


def _say(status: int, state: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": state, "message": message, "results": []})


def make_router(service: Optional[Service], enabled: bool = True) -> APIRouter:
    router = APIRouter()

    @router.post("/image/search")
    async def image_search(request: Request) -> Any:
        if not enabled or service is None:
            return _say(503, "disabled", "חיפוש לפי תמונה עדיין לא הופעל.")
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_UPLOAD * 1.4:
            return _say(413, "too_large", "התמונה גדולה מדי. אפשר להעלות תמונה עד 8MB.")
        body = await request.body()
        try:
            raw, fields = read_upload(request.headers.get("content-type", ""), body)
        except (ValueError, binascii.Error, UnicodeDecodeError):
            return _say(400, "bad_request", "לא הצלחנו לקרוא את התמונה.")
        del body
        for name in ("vertical", "hint", "box"):
            if name not in fields and request.query_params.get(name):
                fields[name] = request.query_params[name]
        if not raw:
            return _say(400, "bad_request", "לא התקבלה תמונה.")
        if len(raw) > MAX_UPLOAD:
            return _say(413, "too_large", "התמונה גדולה מדי. אפשר להעלות תמונה עד 8MB.")
        try:
            return await run_in_threadpool(service.search, raw, fields.get("vertical", ""), fields.get("hint", ""), parse_box(fields.get("box", "")))
        except NotReady:
            return _say(503, "loading", "חיפוש לפי תמונה נטען. נסו שוב בעוד דקה.")
        except Busy:
            return _say(429, "busy", "יש עומס רגעי. נסו שוב בעוד כמה שניות.")
        except BadImage:
            return _say(400, "bad_image", "הקובץ אינו תמונה שאפשר לקרוא. נסו JPG או PNG.")
        except Exception as exc:                           # noqa: BLE001 — only the kind of fault is printed, never the photo
            print(f"[Image] search failed: {type(exc).__name__}", flush=True)
            return _say(500, "error", "משהו השתבש בחיפוש לפי תמונה. נסו שוב.")

    @router.get("/image/health")
    def image_health() -> Dict[str, Any]:
        if not enabled or service is None:
            return {"status": "disabled", "enabled": False, "how": "set IMAGE_SEARCH=1 in the backend's environment"}
        return dict(service.health(), enabled=True)

    return router


ENABLED = config.env("IMAGE_SEARCH").lower() in ("1", "on", "true", "yes")
service: Optional[Service] = None
if ENABLED:
    from . import ocr as _ocr
    _reads = _ocr.read if config.env("IMAGE_SEARCH_OCR").lower() in ("1", "on", "true", "yes") and _ocr.available() else None
    service = Service(config.env("IMAGE_SEARCH_DATA"), config.env("IMAGE_SEARCH_CACHE"), int(config.env("IMAGE_SEARCH_THREADS", "2") or 2),
                      read_text=_reads)
    service.start()
router = make_router(service, ENABLED)
