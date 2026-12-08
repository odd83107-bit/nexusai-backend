"""Direct, key-less search against Israeli sites (no paid search API)."""
from __future__ import annotations

import hashlib
import html
import os
import re
from urllib.parse import quote

import httpx

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/json,*/*",
    "Accept-Language": "he-IL,he;q=0.9,en;q=0.8",
}
_BIDI = re.compile(r"[‎‏‪-‮]")
_client: httpx.AsyncClient | None = None
LAST_ERRORS: list[str] = []


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(headers=_HEADERS, follow_redirects=True, timeout=12.0, http2=False)
    return _client


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _BIDI.sub("", html.unescape(text or ""))).strip()


def _nid(site: str, value: str) -> str:
    return f"{site}_{hashlib.sha1(value.encode('utf-8')).hexdigest()[:16]}"


async def _get(url: str, timeout: float) -> httpx.Response | None:
    """Direct fetch; on block/failure retry through the Israeli relay if one is configured."""
    try:
        r = await _get_client().get(url, timeout=timeout)
        if r.status_code == 200:
            return r
        LAST_ERRORS.append(f"HTTP {r.status_code} server={r.headers.get('server')} {url[:60]} body={r.text[:120]!r}")
        print(f"[IL-Direct] HTTP {r.status_code} for {url[:80]}", flush=True)
    except Exception as exc:
        LAST_ERRORS.append(f"{type(exc).__name__} {exc} {url[:60]}")
        del LAST_ERRORS[:-20]
        print(f"[IL-Direct] {type(exc).__name__} for {url[:80]}: {exc}", flush=True)
    relay = os.environ.get("ISRAEL_FETCH_URL")
    if not relay:
        return None
    try:
        r = await _get_client().get(relay, params={"url": url}, timeout=timeout)
        return r if r.status_code == 200 else None
    except Exception as exc:
        print(f"[IL-Direct] relay failed: {exc}", flush=True)
        return None


def parse_zap(body: str, limit: int) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    chunks = re.split(r'<div class="card-v2 card-v2--', body)[1:]
    for chunk in chunks:
        chunk = chunk[:9000]
        href = re.search(r'href="(/(?:fs|model\.aspx)\?[^"]+)"', chunk)
        price = re.search(r'card-v2__price-amount[^>]*>\s*([\d,.]+)', chunk)
        title = re.search(r'class="card-v2__title">\s*<a[^>]*>(.*?)</a>', chunk, re.DOTALL)
        if not (href and price and title):
            continue
        name = _clean(re.sub(r"<[^>]+>", "", title.group(1)))
        link = "https://www.zap.co.il" + html.unescape(href.group(1))
        if not name or link in seen:
            continue
        seen.add(link)
        img = re.search(r'<img src="(https://img\.zap\.co\.il/pics/[^"]+)"', chunk, re.IGNORECASE)
        store = re.search(r'data-site-?name="([^"]+)"', chunk)
        is_compare = "/model.aspx" in link
        store_name = _clean(store.group(1)) if store else ""
        if is_compare:
            provider = "זאפ השוואת מחירים"
            price_text = f"החל מ-₪{price.group(1)}"
        else:
            provider = f"{store_name} (דרך זאפ)" if store_name else "זאפ"
            price_text = f"₪{price.group(1)}"
        out.append({
            "nexus_id": _nid("zap", link),
            "site": "zap",
            "title": name,
            "price": price_text,
            "url": link,
            "image": img.group(1) if img else None,
            "provider_name": provider,
        })
        if len(out) >= limit:
            break
    return out


async def search_zap(query: str, limit: int, timeout: float = 7.0) -> list[dict]:
    r = await _get("https://www.zap.co.il/search.aspx?keyword=" + quote(query), timeout)
    if r is None:
        return []
    body = r.content.decode("utf-8", errors="replace")
    items = parse_zap(body, limit)
    print(f"[Zap] query={query!r} final={str(r.url)[:70]} items={len(items)}", flush=True)
    return items


async def search_shufersal_live(query: str, limit: int, timeout: float = 12.0) -> list[dict]:
    r = await _get(
        "https://www.shufersal.co.il/online/he/search/results?q=" + quote(query) + f"&limit={max(limit, 5)}",
        timeout,
    )
    if r is None:
        return []
    try:
        data = r.json()
    except Exception:
        return []
    out: list[dict] = []
    for it in data.get("results", []) or []:
        name = _clean(it.get("name") or "")
        price = (it.get("price") or {}).get("value")
        if not name or price is None:
            continue
        brand = _clean(it.get("brandName") or "")
        unit = _clean(it.get("unitDescription") or "")
        title = " ".join(p for p in (name, brand, unit) if p and p not in name)
        if title != name:
            title = f"{name} {title}" if not title.startswith(name) else title
        image = None
        for im in it.get("images") or []:
            if im.get("url"):
                image = im["url"]
                break
        code = it.get("code") or name
        out.append({
            "nexus_id": _nid("shufersal", str(code)),
            "site": "shufersal",
            "title": title,
            "price": f"₪{float(price):.2f}",
            "url": f"https://www.shufersal.co.il/online/he/p/{code}" if it.get("code") else "https://www.shufersal.co.il",
            "image": image,
            "provider_name": "שופרסל",
        })
        if len(out) >= limit:
            break
    print(f"[ShufersalLive] query={query!r} items={len(out)}", flush=True)
    return out
