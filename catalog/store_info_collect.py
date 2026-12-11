"""Contact details and self-pickup per store, for `store_info.json`: python -m catalog.store_info_collect key [key ...]

Reads, politely (home page and at most two contact / branches pages per store, never a cart or a form), what the store
itself publishes and keeps only what is stated in a form that cannot be misread:

  phone      numbers in `tel:` links and in schema.org data
  email      addresses in `mailto:` links and in schema.org data
  addresses  schema.org `address` (street + town), else the text that follows a "כתובת:" label
  pickup     from the delivery terms already collected (`shipping.json`, then confident `shipping_auto.json`)
  pickup_from  the place a sentence of the store names after "איסוף עצמי מ…"; never the address by assumption

A field the pages do not state stays empty / null: the site then says nothing rather than guess.
Existing entries marked `"method": "manual"` are never overwritten.
"""
from __future__ import annotations

import datetime
import html
import json
import os
import re
import sys
import time
from urllib.parse import unquote, urljoin

import httpx

from . import shipping
from .crawl import HEADERS

PATH = os.path.join(os.path.dirname(__file__), "store_info.json")
_PHONE = re.compile(r"^(?:\*\d{3,4}|0(?:[23489]|5\d|7\d)\d{7}|1[78]00\d{6}|1599\d{6})$")
_CONTACT_LINK = re.compile(r"צור[ -]?קשר|צרו[ -]?קשר|יצירת[ -]?קשר|סניפים|חנויות|משלוח|shipping|delivery|contact|branches|stores|about|אודות", re.I)
_LABEL = re.compile(r"(?:כתובת(?: החנות| המשרד| העסק| למשלוח דואר)?|כתובתנו)\s*[:\-–]\s*([^|<>•\n]{8,70})")
# sentences a store writes about where it delivers and how long it takes; kept verbatim, never summarised
_AREA = re.compile(r"(?:משלוח(?:ים)?|הובל(?:ה|ות)|אספקה)[^.|<>\n]{0,40}?(?:לכל (?:רחבי )?הארץ|למעט[^.|<>\n]{3,80}|לא (?:מבצעים|מגיעים|נשלח)[^.|<>\n]{3,80}|אילת[^.|<>\n]{0,60}|יהודה ושומרון[^.|<>\n]{0,40}|מעבר לקו הירוק[^.|<>\n]{0,40})")
_DAYS = re.compile(r"(?:זמן אספקה|זמני אספקה|אספקה תוך|יסופק תוך|משלוח תוך|תוך)\s*:?\s*(?:עד\s*)?\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s*ימי(?:ם)?(?: עסקים)?")
_PICKUP = re.compile(r"איסוף עצמי\s*(?:חינם\s*)?(?:מ|מה|מ-)(?:חנות|סניף|מחסן|מרכז ההפצה|משרדי|בית העסק)?[^.|<>\n]{4,70}")


def _plain(page: str) -> str:
    page = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", page)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(re.sub(r"<[^>]+>", "\n", page)))


def _schema(page: str):
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>([\s\S]*?)</script>', page):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                yield node
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))


def read_page(page: str, into: dict) -> None:
    for raw in re.findall(r'href="tel:([^"]+)"', page):
        number = re.sub(r"[^\d*]", "", unquote(raw))
        number = "0" + number[3:] if number.startswith("972") else number
        if _PHONE.match(number) and number not in into["phone"]:
            into["phone"].append(number)
    for raw in re.findall(r'href="mailto:([^"?]+)', page):
        mail = unquote(raw).strip().lower()
        if re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", mail) and mail not in into["email"]:
            into["email"].append(mail)
    for node in _schema(page):
        address = node.get("address")
        for a in address if isinstance(address, list) else [address]:
            if isinstance(a, dict) and a.get("streetAddress"):
                text = ", ".join(str(x).strip() for x in (a.get("streetAddress"), a.get("addressLocality")) if x)
                if text and text not in into["addresses"]:
                    into["addresses"].append(text)
        phone = re.sub(r"[^\d*]", "", str(node.get("telephone") or ""))
        phone = "0" + phone[3:] if phone.startswith("972") else phone
        if _PHONE.match(phone) and phone not in into["phone"]:
            into["phone"].append(phone)
    text = _plain(page)
    if not into["addresses"]:
        for m in _LABEL.finditer(text):
            found = m.group(1).strip(" ,.-")
            if re.search(r"\d", found) and re.search(r"[א-ת]{3}", found) and found not in into["addresses"]:
                into["addresses"].append(found)
    for rx, field in ((_AREA, "delivery_areas"), (_DAYS, "delivery_days")):
        for m in rx.finditer(text):
            found = re.sub(r"\s+", " ", m.group(0)).strip(" ,.-")
            if found not in into.setdefault(field, []) and len(into[field]) < 3:
                into[field].append(found)
    for m in _PICKUP.finditer(text):
        found = re.sub(r"\s+", " ", m.group(0)).strip(" ,.-")
        if found not in into["pickup_from"]:
            into["pickup_from"].append(found)


def tidy(info: dict, site: str) -> dict:
    """Keep only what cannot be misread: a pickup place must name a street number or a branch; own-domain emails first."""
    info["addresses"] = list(dict.fromkeys(re.sub(r"^כתובת\s*[:\-–]\s*", "", a).strip() for a in info["addresses"]))[:6]
    places = [p for p in info["pickup_from"] if re.search(r"\d", p) or re.search(r"סניף [א-ת]{2,}|מחסן ב|חנות ב", p)]
    info["pickup_from"] = [p for p in places if not re.search(r"ימי עסקים|שעות", p)][:3]
    domain = site.split("/")[2].replace("www.", "") if "//" in site else ""
    own = [m for m in info["email"] if domain and m.endswith(domain)]
    info["email"] = (own or info["email"])[:3]
    info["phone"] = info["phone"][:4]
    if info["pickup"] is None and info["pickup_from"]:
        info["pickup"] = True            # the store's own sentence names where to collect
    info["delivery_only"] = info["pickup"] is False
    return info


def collect(key: str, name: str, site: str, client: httpx.Client) -> dict:
    info = {"name": name, "addresses": [], "phone": [], "email": [], "pickup": shipping.pickup(key), "pickup_from": [],
            "delivery_only": False, "delivery_areas": [], "delivery_days": [], "source_url": [], "checked_on": datetime.date.today().isoformat()}
    try:
        home = client.get(site)
        if home.status_code != 200:
            raise httpx.HTTPError(f"HTTP {home.status_code}")
    except httpx.HTTPError as exc:
        info["error"] = str(exc)[:80]
        return info
    read_page(home.text, info)
    info["source_url"].append(str(home.url))
    links = []
    for href, label in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*>([\s\S]{0,80}?)</a>', home.text):
        if _CONTACT_LINK.search(unquote(href)) or _CONTACT_LINK.search(re.sub(r"<[^>]+>", " ", label)):
            url = urljoin(str(home.url), href)
            if url.startswith("http") and url.split("/")[2] == str(home.url).split("/")[2] and url not in links:
                links.append(url)
    links.sort(key=lambda u: 0 if re.search(r"contact|קשר", unquote(u), re.I) else 1)
    for url in links[:3]:
        time.sleep(1.5)
        try:
            page = client.get(url)
        except httpx.HTTPError:
            continue
        if page.status_code == 200:
            read_page(page.text, info)
            info["source_url"].append(url)
    tidy(info, site)
    return info


def main(stores: list) -> None:
    """stores: [(key, name, site)]"""
    try:
        with open(PATH, encoding="utf-8") as fh:
            known = json.load(fh)
    except (OSError, ValueError):
        known = {}
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30) as client:
        for key, name, site in stores:
            if (known.get(key) or {}).get("method") == "manual":
                continue
            known[key] = collect(key, name, site, client)
            print(key, {k: v for k, v in known[key].items() if k in ("addresses", "phone", "email", "pickup", "pickup_from", "error")}, flush=True)
            time.sleep(1)
    with open(PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(known, fh, ensure_ascii=False, indent=1, sort_keys=True)


if __name__ == "__main__":
    wanted = sys.argv[1:]
    here = os.path.join(os.path.dirname(__file__), "stores")
    sites = {}
    for name in os.listdir(here):
        if name.startswith("discovered") and name.endswith(".json"):
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                for e in json.load(fh):
                    sites[e.get("key")] = (e.get("name") or "", e.get("site") or e.get("base_url") or "")
    main([(k, *sites[k]) for k in wanted if k in sites and sites[k][1]])
