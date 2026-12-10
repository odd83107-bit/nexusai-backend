# -*- coding: utf-8 -*-
"""Restaurant chains' own ordering sites on Mishloha's white-label system.

Read only when a shopper asks for that chain in a city: the chain's branch list, then the one branch page.
Each branch page carries a schema.org Restaurant block with address, hours, kashrut and the menu.
"""
import html as htmllib
import json
import re

from .. import config
from ..dishes import kosher_level, norm

NAME = "whitelabel"
# chain -> its public branch list. Only ordering sites seen to answer openly.
CHAINS = {
    "ברגר קינג": {"branches": "https://order.burgerking.co.il/branchespage/burgerking", "base": "https://order.burgerking.co.il",
                  "aliases": ["ברגר קינג", "בורגר קינג", "burger king"]},
    "אמריקן פיצה": {"branches": "https://order.plweb.online/branchesPage/americanpizza", "base": "https://order.plweb.online",
                    "aliases": ["אמריקן פיצה", "american pizza"]},
}


def find_chain(text):
    t = norm(text).lower()
    for chain, c in CHAINS.items():
        for a in c["aliases"]:
            if a in t:
                return chain, a
    return None, None


def parse_branches(page):
    """Branch list page -> [{'id', 'name', 'takeaway'}]"""
    out, seen = [], set()
    for m in re.finditer(r'href="/wl/(\d+)"[^>]*>([^<]{2,80})<', page):
        name = norm(htmllib.unescape(m.group(2)))
        if m.group(1) in seen or not name:
            continue
        seen.add(m.group(1))
        out.append({"id": m.group(1), "name": name, "takeaway": name.endswith("T.A")})
    return out


def pick_branch(branches, city, pickup=False):
    hits = [b for b in branches if city and norm(city) in b["name"]]
    same = [b for b in hits if b["takeaway"] == pickup]
    return (same or hits or [None])[0]


def parse_branch(page, url):
    """-> (restaurant dict, dishes list) or (None, [])."""
    block, chain = None, None
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Restaurant" and block is None:
            block = data
        elif isinstance(data, dict) and data.get("@type") == "Organization":
            chain = data.get("name")
    if not block:
        return None, []
    addr = block.get("address") or {}
    labels = [f.get("name") for f in block.get("amenityFeature") or [] if f.get("value") and "כשר" in (f.get("name") or "")]
    label = labels[0] if labels else None
    rest = {"source_id": str(block.get("branchCode") or url.rstrip("/").split("/")[-1]), "name": block.get("name"),
            "chain": chain, "address": addr.get("streetAddress"), "city": addr.get("addressLocality"),
            "kosher_label": label, "kosher": kosher_level(label) if label else None,
            "hours": block.get("openingHours") or None, "order_url": config.with_utm(block.get("url") or url),
            "image": block.get("image") or block.get("logo")}
    dishes = []
    for sec in (block.get("hasMenu") or {}).get("hasMenuSection") or []:
        for it in sec.get("hasMenuItem") or []:
            offer = it.get("offers") or {}
            try:
                price = float(offer.get("price"))
            except (TypeError, ValueError):
                continue
            dishes.append({"name": it.get("name") or "", "description": it.get("description"), "price": price,
                           "category": sec.get("name"), "in_stock": "OutOfStock" not in (offer.get("availability") or ""),
                           "image": it.get("image") if it.get("image") and "mish_empty" not in it.get("image") else None})
    return rest, dishes


def own_page_url(mishloha_rest_id):
    """Every Mishloha restaurant also has its own ordering page on the white-label system."""
    return "https://order.plweb.online/wl/%s" % mishloha_rest_id


def parse_fees(page):
    """The restaurant page's own delivery terms: {'fee_low', 'fee_high', 'free', 'min_order', 'time_text'}.

    "₪18 משלוח", "₪12-18 משלוח", "משלוח חינם", "₪75 מינימום", "30-55 דקות למשלוח". Missing parts stay None."""
    fee = re.search(r"₪\s*([\d.]+)(?:\s*[-–]\s*([\d.]+))?\s*משלוח", page)
    mn = re.search(r"₪\s*([\d.]+)(?:\s*[-–]\s*([\d.]+))?\s*מינ", page)      # "₪70-140 מינימום"
    tm = re.search(r"(\d+\s*[-–]\s*\d+)\s*דקות למשלוח", page)
    out = {"fee_low": None, "fee_high": None, "free": False, "min_order": float(mn.group(1)) if mn else None,
           "min_order_max": float(mn.group(2)) if mn and mn.group(2) else None,
           "time_text": (tm.group(1).replace(" ", "") + " דק'") if tm else None}
    if fee:
        out["fee_low"] = float(fee.group(1))
        out["fee_high"] = float(fee.group(2)) if fee.group(2) else out["fee_low"]
    elif re.search(r">\s*משלוח חינם\s*<", page):
        out.update(fee_low=0.0, fee_high=0.0, free=True)
    return out
