"""What the public may not reach, and how fast one address may ask.

Three things, all applied by one middleware (see server.py):

1. Private pages. /debug/*, /admin/*, /monitor/* (shoppers' searches) and the API description pages answer only
   to the admin key: HTTP basic auth (any user name, the key as password) or the header X-Admin-Key. Only the
   SHA-256 of the key is kept here, so this file can be public; the key itself is not in the repository.
   A call from the same machine that did not pass through the front proxy (the server's own monitor) is let in.

2. A per-address rate limit, switched on by RATE_LIMIT_PER_MIN (set on the Tel Aviv server, where Caddy puts the
   visitor's address last in X-Forwarded-For). Search-like calls get that many a minute per address; everything
   else (polling a search's status, health) ten times as many. Without the variable nothing is limited.

3. The origins a browser may call us from: our site, Lovable's preview hosts, a developer's own machine.
"""
import base64
import hashlib
import hmac
import os
import re
import time

from fastapi.responses import JSONResponse

ADMIN_KEY_SHA256 = os.getenv("ADMIN_KEY_SHA256", "a27a8227514d78dbcc2f8994c9da56d221401aadc82a37828868d20e6698f910")
PRIVATE_PREFIXES = ("/debug", "/admin", "/monitor", "/docs", "/redoc", "/openapi.json")

ORIGIN_REGEX = os.getenv(
    "CORS_ORIGIN_REGEX",
    r"https://([a-z0-9-]+\.)*(actolyx\.com|lovable\.app|lovableproject\.com|lovable\.dev)"
    r"|https?://(localhost|127\.0\.0\.1)(:\d+)?"
    r"|https://[0-9-]+\.sslip\.io",
)
_ORIGIN = re.compile(ORIGIN_REGEX)

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "0") or 0)
SEARCH_PREFIXES = ("/amazon/search", "/amazon/details", "/amazon/open", "/catalog/search", "/travel/search",
                   "/food/search", "/image/")
_WINDOW = 60.0
_counts: dict[tuple[str, str], list[float]] = {}
# What the limit has refused since this process started (shown in /catalog/stats, no addresses).
STATS = {"per_minute": RATE_LIMIT_PER_MIN, "refused": 0, "refused_search": 0, "last_refused": None, "addresses_refused": 0}
_refused_addresses: set[str] = set()


def origin_allowed(origin: str | None) -> bool:
    return bool(origin) and _ORIGIN.fullmatch(origin) is not None


def _from_this_machine(request) -> bool:
    client = request.client.host if request.client else ""
    return client in ("127.0.0.1", "::1") and "x-forwarded-for" not in request.headers


def _address(request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "?"


def _has_admin_key(request) -> bool:
    key = request.headers.get("x-admin-key", "")
    auth = request.headers.get("authorization", "")
    if not key and auth.lower().startswith("basic "):
        try:
            key = base64.b64decode(auth[6:]).decode("utf-8", "replace").partition(":")[2]
        except Exception:
            key = ""
    if not key:
        return False
    return hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), ADMIN_KEY_SHA256)


def _over_limit(address: str, path: str) -> int:
    """Seconds to wait when this address has used up its minute, else 0."""
    search = path.startswith(SEARCH_PREFIXES)
    limit = RATE_LIMIT_PER_MIN if search else RATE_LIMIT_PER_MIN * 10
    now = time.monotonic()
    if len(_counts) > 20000:
        for k in [k for k, v in _counts.items() if now - v[0] > _WINDOW]:
            del _counts[k]
    slot = _counts.setdefault((address, "s" if search else "o"), [now, 0.0])
    if now - slot[0] > _WINDOW:
        slot[0], slot[1] = now, 0.0
    slot[1] += 1
    return int(_WINDOW - (now - slot[0])) + 1 if slot[1] > limit else 0


async def protect(request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or _from_this_machine(request):
        return await call_next(request)
    if path.startswith(PRIVATE_PREFIXES) and not _has_admin_key(request):
        return JSONResponse({"detail": "Not available."}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="admin"', "Cache-Control": "no-store"})
    if RATE_LIMIT_PER_MIN > 0:
        wait = _over_limit(_address(request), path)
        if wait:
            STATS["refused"] += 1
            STATS["refused_search"] += 1 if path.startswith(SEARCH_PREFIXES) else 0
            STATS["last_refused"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
            if len(_refused_addresses) < 1000:
                _refused_addresses.add(_address(request))
            STATS["addresses_refused"] = len(_refused_addresses)
            headers = {"Retry-After": str(wait)}
            if origin_allowed(request.headers.get("origin")):
                headers["Access-Control-Allow-Origin"] = request.headers["origin"]
            return JSONResponse({"detail": "Too many requests from this address, try again shortly."},
                                status_code=429, headers=headers)
    return await call_next(request)
