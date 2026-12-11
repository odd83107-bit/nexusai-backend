"""Konimbo stores (Israeli shop builder, `Server: konimbo`) — one generic crawler for every shop on the platform.

Route. Konimbo exposes no public product feed: `/items.json`, `/<category>.json` and `.xml` answer with the home
page or 403, and `sitemap.xml` lists only addresses. The shared full-catalogue route is the server-rendered
category listing: the home page links every category as `/<id>-<slug>`, each listing is paged with `?page=N`
(12 to 24 products a page, `rel="next"` on the pager) and a parent category lists the products of its
sub-categories. The search page (`/search?q=`) is disallowed by every shop's robots.txt and is never used.

Two savings keep the number of requests down: the sub-categories that a listing shows in its own
`category_children_with_image` block are not requested once that listing was walked to its last page, and any
category is left as soon as one of its pages brings no product that was not already seen.

Themes. Two tile layouts exist and many shops mix them on one page (main grid and side blocks):

  new      <div id="item_id_N" data-category-title=".." data-brand-title=".." data-item-code=".." class="layout_list_item item ..">
           price in <p class='price ..'> .. 4,249 ₪ <div class='show_eilat_price'>..</div></p>, old price in <p class='origin_price ..'>
  classic  <div id="item_id_N" class="layout_list_item css_class_..">
           price in <a class="price"><strong>499 ₪</strong></a>, old price in <span class="origin_price_number">

Handled explicitly:
  * the price is the number in the element whose class starts with `price`; the struck-through `origin_price`
    and the VAT-free Eilat price (`eilat_price`) are never taken; when the theme hides the price element the
    hidden `<span class="item_price hidden">` is read instead
  * `zero_price_link`, `item_only_contact` = true, or no price at all: "call for price", skipped
  * brand: `data-brand-title`, else the `brand_json` block (as an attribute or as element text)
  * out of stock: `<span class="stock_state ..">out_of_stock</span>`; tiles without the marker count as in stock.
    A product without managed stock also carries out_of_stock and is still sold, so, as the themes' own script
    does, the marker is ignored when the tile's `data-inventory-json` is `[]`; on tiles without that attribute
    it is believed only once some tile of the shop says in_stock (`crawl` applies this second rule)
  * tiles above the listing (`facebook_and_sort_category`) are a promoted block repeated on every page; skipped
  * images: `data-original` / `data-src` of lazy themes before `src`; `data:` placeholders are ignored
  * category: the listing's breadcrumb path plus the tile's own `data-category-title`
  * specs: the model / catalogue code in `data-item-code` and the tile's short description when the theme prints one

robots.txt of each shop is read first: its `Crawl-delay` (10 seconds on every shop seen) is honoured, never less
than 0.5 seconds between requests, and disallowed addresses are not requested. Three 403 / 429 / captcha answers in
a row stop the shop with `Blocked`.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import AsyncIterator, Optional
from urllib.parse import quote, unquote, urlsplit

import httpx

from ..models import Product, clean_text

MIN_DELAY = 0.5          # seconds between requests when robots.txt asks for nothing
MAX_DELAY = 30.0         # a larger Crawl-delay is cut to this
MAX_PAGES = 400          # pages per category
HOLD = 60                # products held back while it is unknown whether the shop manages stock
MAX_ERRORS = 3           # consecutive 403 / 429 / captcha answers before the shop is left
_URL_SAFE = "/:%?&=#+,;@!$'()*~"

_TILE = re.compile(r'(?=<div id="item_id_\d+")')
_HEAD = re.compile(r'<div id="item_id_(\d+)"([^>]*)>')
_HREF = re.compile(r"""href=["']\s*((?:https?://[^/"'\s]+)?/items/[^"'\s]+)""")
_H3 = re.compile(r"<h3(?![^>]*extra_button)[^>]*>(.*?)</h3>", re.DOTALL)
_ALT = re.compile(r"""<img[^>]*\balt=(?:"([^"]*)"|'([^']*)')""")
_PRICE_BOX = re.compile(r"""class=["']price(?:\s[^"']*)?["']""")
_NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:₪|ש\"ח|ש''ח)|₪\s*(\d[\d,]*(?:\.\d+)?)")
_HIDDEN_PRICE = re.compile(r"""class=["']item_price hidden["']>\s*(\d+(?:\.\d+)?)\s*<""")
_ONLY_CONTACT = re.compile(r"""class=["']item_only_contact[^"']*["']>\s*true\s*<""")
_STOCK = re.compile(r"""class=["']stock_state[^"']*["']>\s*([a-z_]*)\s*<""")
_INVENTORY = re.compile(r"data-inventory-json='([^']*)'")
_BRAND_ATTR = re.compile(r"data-brand-json='([^']*)'")
_BRAND_TEXT = re.compile(r"""class=["']brand_json[^"']*["']>\s*(\{[^<]*\})\s*<""")
_IMG = re.compile(r"<img\b[^>]*>")
_ICONS = re.compile(r"""<div id=["']item_icons["']>.*?</div>""", re.DOTALL)
_IMG_URL = re.compile(r"""\b(data-original|data-src|src)=["']?([^"'\s>]+)""")
_CONTENT = re.compile(r"""<(?:span|div|p)\s+class=["']list_item_content[^"']*["']>(.*?)(?:<div class=["'](?:brand_json|upgrades)|<span class=["'](?:data_record|inventory|stock_state|current_item)|<!--|</span>)""", re.DOTALL)
_CRUMBS = re.compile(r"""<ul[^>]*id=["']bread_crumbs["'][^>]*>(.*?)</ul>""", re.DOTALL)
_LI = re.compile(r"<li[^>]*>(.*?)</li>", re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"<(script|style)\b.*?</\1>", re.DOTALL)
_CATEGORY_LINK = re.compile(r"""href=["']\s*(?:https?://([^/"'\s]+))?(/(\d{3,})-[^"'\s?#]*)""")
_CHILD = re.compile(r"""class=["']category_children_with_image["']>\s*<a href=["'](?:https?://[^/"'\s]+)?/(\d+)-""")
_NEXT = re.compile(r"""<a[^>]+rel=["']next["']""")
_CAPTCHA = re.compile(r"(?i)cf-challenge|challenge-platform|just a moment\.\.\.|attention required|are you a human|px-captcha")
_LISTING_START = re.compile(r"""id=["'](?:facebook_and_sort_category|category_group3)["']""")
_LISTING_END = re.compile(r"""<div class=["']pagingWrapper["']|<!-- end layout_x_category -->""")


class Blocked(Exception):
    pass


def _attr(attrs: str, name: str) -> str:
    m = re.search(name + r'="([^"]*)"', attrs)
    return clean_text(m.group(1)) if m else ""


def _text(fragment: str) -> str:
    return clean_text(_TAG.sub(" ", _BLOCK.sub(" ", fragment)))


def _number(text: str) -> float:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return 0.0


def _price(chunk: str) -> float:
    """The price the shopper pays now; 0 when the tile has none ("call for price")."""
    if "zero_price_link" in chunk or _ONLY_CONTACT.search(chunk):
        return 0.0
    for box in _PRICE_BOX.finditer(chunk):
        rest = chunk[box.end():box.end() + 700]
        for stop in ("eilat_price", "origin_price", "</p>", "</a>"):
            cut = rest.find(stop)
            if cut >= 0:
                rest = rest[:cut]
        m = _NUMBER.search(_TAG.sub(" ", rest))
        if m:
            value = _number(m.group(1) or m.group(2))
            if value > 0:
                return value
    hidden = _HIDDEN_PRICE.search(chunk)
    return _number(hidden.group(1)) if hidden else 0.0


def _brand(attrs: str, chunk: str) -> str:
    brand = _attr(attrs, "data-brand-title")
    if brand:
        return brand
    m = _BRAND_ATTR.search(chunk) or _BRAND_TEXT.search(chunk)
    if not m:
        return ""
    try:
        data = json.loads(clean_text(m.group(1)))
    except ValueError:
        return ""
    return clean_text(data.get("title")) if isinstance(data, dict) else ""


def _image(chunk: str, base: str) -> Optional[str]:
    for tag in _IMG.findall(_ICONS.sub(" ", chunk)):        # promotion badges are not the product photo
        found = {name: url for name, url in _IMG_URL.findall(tag)}
        url = found.get("data-original") or found.get("data-src") or found.get("src") or ""
        if not url or url.startswith("data:"):
            continue
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = base + url
        if url.startswith("http"):
            return quote(url, safe=_URL_SAFE)
    return None


def breadcrumb(body: str) -> str:
    """The listing's own category path, without the home-page crumb."""
    m = _CRUMBS.search(body)
    if not m:
        return ""
    crumbs = [_text(li) for li in _LI.findall(m.group(1))]
    return " > ".join(c for c in crumbs[1:] if c)


def has_next(body: str) -> bool:
    return bool(_NEXT.search(body))


def category_links(body: str, base: str) -> list[str]:
    """Category paths (`/<id>-<slug>`) linked from a page, in page order, one per category id."""
    host = urlsplit(base).netloc.lower()
    bare = host[4:] if host.startswith("www.") else host
    seen: set[str] = set()
    out: list[str] = []
    for link_host, path, number in _CATEGORY_LINK.findall(body):
        link_host = link_host.lower()
        if link_host and link_host not in (host, bare, "www." + bare):
            continue
        if number in seen:
            continue
        seen.add(number)
        out.append(path)
    return out


def parse(body: str, base: str, key: str, name: str, vertical: str = "electronics", category: str = "") -> list[Product]:
    """Products of one listing page. `category` is the listing's path when the caller already knows it."""
    path = category or breadcrumb(body)
    out: list[Product] = []
    seen: set[str] = set()
    starts = list(_LISTING_START.finditer(body))
    if starts:                           # tiles above the listing are a promoted block repeated on every page
        body = body[starts[-1].end():]
    chunks = _TILE.split(body)[1:]
    if chunks:
        end = _LISTING_END.search(chunks[-1])
        if end:
            chunks[-1] = chunks[-1][:end.start()]
    for chunk in chunks:
        head = _HEAD.match(chunk)
        href = _HREF.search(chunk)
        if not (head and href) or head.group(1) in seen:
            continue
        attrs = head.group(2)
        heading = _H3.search(chunk)
        title = _text(heading.group(1)) if heading else ""
        if not title:
            alt = _ALT.search(chunk)
            title = clean_text((alt.group(1) or alt.group(2)) if alt else "")
        price = _price(chunk)
        if not title or price <= 0:
            continue
        link = href.group(1)
        if link.startswith("/"):
            link = base + link
        own = _attr(attrs, "data-category-title")
        if own and own not in [part.strip() for part in path.split(">")]:
            full = (path + " > " + own) if path else own
        else:
            full = path or own
        stock = _STOCK.search(chunk)
        inventory = _INVENTORY.search(chunk)
        out_of_stock = bool(stock) and stock.group(1) == "out_of_stock" and not (inventory and inventory.group(1).strip() == "[]")
        code = _attr(attrs, "data-item-code")
        content = _CONTENT.search(chunk)
        blurb = _text(content.group(1))[:300] if content else ""
        seen.add(head.group(1))
        out.append(Product(
            store=key, store_name=name, sku=head.group(1), title=title, price=price,
            url=quote(link, safe=_URL_SAFE), image=_image(chunk, base), brand=_brand(attrs, chunk),
            category=full, vertical=vertical, in_stock=not out_of_stock,
            specs=" ".join(part for part in (code, blurb) if part),
        ))
    return out


class Robots:
    """The `User-agent: *` group of a robots.txt: Crawl-delay and Allow / Disallow with `*` and `$`."""

    def __init__(self, text: str = ""):
        self.delay = 0.0
        self.rules: list[tuple[int, bool, "re.Pattern[str]"]] = []
        ours = False
        previous_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            field, value = [part.strip() for part in line.split(":", 1)]
            field = field.lower()
            if field == "user-agent":
                ours = (ours and previous_was_agent) or value == "*"
                previous_was_agent = True
                continue
            previous_was_agent = False
            if not ours:
                continue
            if field == "crawl-delay":
                try:
                    self.delay = float(value)
                except ValueError:
                    pass
            elif field in ("allow", "disallow") and value:
                pattern = re.escape(value).replace(r"\*", ".*")
                if pattern.endswith(r"\$"):
                    pattern = pattern[:-2] + "$"
                self.rules.append((len(value), field == "allow", re.compile(pattern)))

    def allowed(self, path: str) -> bool:
        best = (-1, True)
        for length, allow, pattern in self.rules:
            if pattern.match(path) and (length, allow) > best:
                best = (length, allow)
        return best[1]


@dataclass(frozen=True)
class KonimboStore:
    KEY: str
    NAME: str
    base: str
    vertical: str = "electronics"

    def parse(self, body: str, category: str = "") -> list[Product]:
        return parse(body, self.base, self.KEY, self.NAME, self.vertical, category)

    async def crawl(self, client: httpx.AsyncClient) -> AsyncIterator[Product]:
        base = self.base.rstrip("/")
        robots = Robots()
        try:
            r = await client.get(base + "/robots.txt")
            if r.status_code == 200 and "<html" not in r.text[:500].lower():
                robots = Robots(r.text)
        except httpx.HTTPError:
            pass
        delay = min(max(robots.delay, MIN_DELAY), MAX_DELAY)
        errors = 0
        last_answer = {"status": None, "head": "", "size": 0}    # what the shop last sent, to say why a crawl found nothing

        async def fetch(path: str) -> Optional[str]:
            """Body of a page of this shop, None when it is unavailable; raises Blocked on repeated refusals."""
            nonlocal errors
            if not robots.allowed(unquote(path)) or not robots.allowed(path):
                return None
            await asyncio.sleep(delay)
            try:
                r = await client.get(base + path)
            except httpx.HTTPError:
                await asyncio.sleep(30)
                try:
                    r = await client.get(base + path)
                except httpx.HTTPError:
                    return None
            last_answer.update(status=r.status_code, size=len(r.text),
                               head=" ".join(r.text[:300].split())[:160])
            refused = r.status_code in (403, 429) or (
                'id="item_id_' not in r.text and len(r.text) < 60000 and bool(_CAPTCHA.search(r.text)))
            if refused:
                errors += 1
                if errors >= MAX_ERRORS:
                    raise Blocked(f"{self.KEY}: repeated HTTP {r.status_code} or captcha, stopping")
                return None
            errors = 0
            return r.text if r.status_code == 200 else None

        def why(what: str) -> str:
            return (f"{self.KEY}: {what}; last answer HTTP {last_answer['status']}, {last_answer['size']} bytes, "
                    f"starts {last_answer['head']!r}")

        if not robots.allowed("/"):
            raise RuntimeError(f"{self.KEY}: robots.txt disallows the home page")
        home = await fetch("/")
        if home is None:            # an empty crawl must say why, never look like a shop without products
            raise RuntimeError(why("home page unavailable"))
        seen: set[str] = set()
        held: list[Product] = []                 # products marked out_of_stock, until the marker proves meaningful
        tracked = False
        trusted: Optional[bool] = None           # False once the out_of_stock marker proved meaningless
        queue = category_links(home, base)
        if not queue:               # a challenge or holding page answers 200 but links no category
            raise RuntimeError(why("home page links no category"))
        known = {path[1:].split("-", 1)[0] for path in queue}
        position = 0
        covered: set[str] = set()                # sub-categories of a category that was walked to its last page
        while position < len(queue):
            category = queue[position]
            position += 1
            if category[1:].split("-", 1)[0] in covered:
                continue
            children: list[str] = []
            for number in range(1, MAX_PAGES + 1):
                body = await fetch(category if number == 1 else f"{category}?page={number}")
                if body is None:
                    break
                if number == 1:                  # sub-categories that the home-page menu does not link
                    children = _CHILD.findall(body)
                    for path in category_links(body, base):
                        if path[1:].split("-", 1)[0] not in known:
                            known.add(path[1:].split("-", 1)[0])
                            queue.append(path)
                if not tracked and ">in_stock<" in body.replace(" ", ""):
                    tracked = True               # the shop manages stock, so its out_of_stock marker means something
                    for p in held:
                        yield p
                    held = []
                fresh = 0
                for p in parse(body, base, self.KEY, self.NAME, self.vertical):
                    if p.sku in seen:
                        continue
                    seen.add(p.sku)
                    fresh += 1
                    if p.in_stock or tracked or trusted is False:
                        if trusted is False:
                            p.in_stock = True
                        yield p
                    else:
                        held.append(p)
                if not tracked and len(held) >= HOLD:    # enough tiles and none in stock: the marker means nothing here
                    trusted = False
                    for p in held:
                        p.in_stock = True
                        yield p
                    held = []
                if not has_next(body):
                    covered.update(children)     # a category lists the products of its sub-categories
                    break
                if not fresh:
                    break
        for p in held:                           # no product of the shop ever said in_stock: stock is not managed
            p.in_stock = True
            yield p
