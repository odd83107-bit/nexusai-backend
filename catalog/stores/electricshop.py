"""Electric Shop (electricshop.co.il) — server-rendered category pages (pages are windows-1255).

No JSON. robots.txt disallows the search (`items.asp?IsPostback=true`, `/items~`) and filtered listings and
asks for `Crawl-delay: 7`, so the catalogue is read from the category pages linked in the home page menu
(`/category/<slug>`), seven seconds apart. A category page shows 40 products and links the next one in
`<div class='paging-div'><a href=".../category/<slug>/page/N" class='nextpage'>`. Each product is
an `<li itemident="<id>" class="boxItem ...">`; its link carries the data as attributes: `ee_list_itemname`,
`ee_list_itemid` (model code), `ee_list_itembrand`, `ee_list_category`; the price is in
`<span class="priceholder" price="...">` and the image in `data-src`.

The site has a bot gate: some requests (seen on deeper `/page/N` pages) get a short "Loading..." page that
wants a browser to run a script (`/eshop_gate.asp`) and set a cookie. The crawl never does that: a gated
page ends that category, and MAX_ERRORS gated or 403/429 answers in a row stop the whole crawl (`Blocked`).
So coverage is what the site serves freely: every category's first 40 products and most deeper pages.
"""
from __future__ import annotations

import asyncio
import re
from typing import AsyncIterator
from urllib.parse import quote, unquote

import httpx

from ..models import Product, clean_text

KEY = "electricshop"
NAME = "אלקטריק שופ"
BASE = "https://www.electricshop.co.il"
DELAY = 7.0              # robots.txt: Crawl-delay: 7
MAX_PAGES = 15           # 40 products per page
MAX_ERRORS = 3           # consecutive 403/429 answers before the crawl gives up
_URL_SAFE = "/:%?&=#+,;@!$'()*~"


class Blocked(Exception):
    pass


def category_links(home: str) -> list[str]:
    found: dict[str, None] = {}
    for href in re.findall(r'href="(?:https://www\.electricshop\.co\.il)?/category/([^"#?/]+)"', home):
        found[unquote(href)] = None
    return list(found)


def is_gate(body: str) -> bool:
    """The site's "Loading..." bot-gate page instead of the page that was asked for."""
    return len(body) < 20000 and "eshop_gate.asp" in body


def next_page(body: str) -> str | None:
    m = re.search(r"class='paging-div'>\s*<a\s+href=\"([^\"]+)\"\s+class='nextpage'", body)
    if not m:
        return None
    url = m.group(1)
    if url.startswith("/"):
        url = BASE + url
    return quote(unquote(url), safe=_URL_SAFE) if url.startswith(BASE + "/category/") else None


def _attr(chunk: str, name: str) -> str:
    m = re.search(name + r'="([^"]*)"', chunk)
    return clean_text(m.group(1)) if m else ""


def parse(body: str, category: str) -> list[Product]:
    out: list[Product] = []
    for chunk in re.split(r'(?=<li\s+itemident="\d+"\s+class="boxItem)', body)[1:]:
        sku = re.match(r'<li\s+itemident="(\d+)"', chunk)
        href = re.search(r"class=\"ee_product_click\"\s+href='([^']+)'", chunk)
        price = re.search(r'class="priceholder"[^>]*\sprice="([\d.]+)"', chunk)
        title = _attr(chunk, "ee_list_itemname")
        if not (sku and href and price and title):
            continue
        value = float(price.group(1))
        if value <= 0:
            continue
        image = re.search(r'data-src="([^"]+)"', chunk)
        img = image.group(1) if image else ""
        if img.startswith("/"):
            img = BASE + img
        link = href.group(1)
        if link.startswith("/"):
            link = BASE + link
        out.append(Product(
            store=KEY, store_name=NAME, sku=sku.group(1), title=title, price=value,
            url=quote(unquote(link), safe=_URL_SAFE),
            image=quote(img, safe=_URL_SAFE) if img.startswith("http") else None,
            brand=_attr(chunk, "ee_list_itembrand"),
            category=_attr(chunk, "ee_list_category").replace("/", " > ") or category, vertical="electronics",
            specs=_attr(chunk, "ee_list_itemid"),
        ))
    return out


async def _fetch(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET with one retry after a pause when the connection itself fails (timeouts, resets)."""
    try:
        return await client.get(url, **kwargs)
    except httpx.TransportError:
        await asyncio.sleep(30)
        return await client.get(url, **kwargs)


async def crawl(client: httpx.AsyncClient) -> AsyncIterator[Product]:
    errors = 0
    home = await _fetch(client, BASE + "/")
    await asyncio.sleep(DELAY)
    if home.status_code != 200:
        return
    seen: set[str] = set()
    for slug in category_links(home.text):
        url: str | None = f"{BASE}/category/{quote(slug)}"
        for _ in range(MAX_PAGES):
            r = await _fetch(client, url)
            await asyncio.sleep(DELAY)
            if r.status_code in (403, 429) or is_gate(r.text):
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{KEY}: repeated bot gate / HTTP {r.status_code}, stopping")
                break
            errors = 0
            if r.status_code != 200:
                break
            products = parse(r.text, slug.replace("-", " "))
            for p in products:
                if p.sku not in seen:
                    seen.add(p.sku)
                    yield p
            url = next_page(r.text)
            if not products or not url:
                break
