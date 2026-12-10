# -*- coding: utf-8 -*-
"""Mishloha: the catalogue server and pages it publishes for agents (https://www.mishloha.co.il/agents.md).

Read-only. Asked only when a shopper searches. The city listing page gives who delivers to a city with fee and
minimum; the MCP server gives one restaurant's menu. Nothing is stored beyond the short cache in live.py.
"""
import html as htmllib
import json
import re
import urllib.parse

from .. import config, http
from ..dishes import kosher_level

NAME = "mishloha"
SITE = "https://www.mishloha.co.il"
MCP = "https://custom-gpt.mishloha.co.il/mcp/catalog"


def mcp_call(tool, args, timeout=None):
    body = http.post_json(MCP, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": tool, "arguments": args}},
                          {"Accept": "application/json, text/event-stream"}, timeout)
    return parse_mcp(body)


def parse_mcp(body):
    line = next((l for l in body.splitlines() if l.startswith("data:")), None)
    msg = json.loads(line[5:] if line else body)
    result = msg.get("result") or {}
    if result.get("isError") or "error" in msg:
        return None
    if result.get("structuredContent"):
        return result["structuredContent"]
    try:
        return json.loads(result["content"][0]["text"])
    except (KeyError, IndexError, ValueError):
        return None


def real_image(url):
    """A published photo URL, or None for the provider's empty placeholder."""
    return url if url and url.startswith("https://") and "mish_empty" not in url else None


def card_image(segment):
    m = re.search(r"files\.mishloha\.co\.il(?:%2F|/)files(?:%2F|/)(?:rest_header|rest_logo)(?:%2F|/)[^&\"\s?]+", segment)
    return real_image("https://" + urllib.parse.unquote(m.group(0))) if m else None


def city_url(category, city):
    return "%s/%s" % (SITE, urllib.parse.quote("%s/משלוחים/%s" % (category, city.replace(" ", "-"))))


def order_url(rest_id, slug=None):
    path = "/r/%s/%s" % (rest_id, slug) if slug else "/r/%s" % rest_id
    return config.with_utm(SITE + urllib.parse.quote(path))


def parse_city_page(page):
    """Restaurant cards of a category-in-city page -> list of dicts."""
    marks = list(re.finditer(r'href="/r/(\d+)/([^"]+)"', page))
    out, seen = [], set()
    for i, m in enumerate(marks):
        rid = m.group(1)
        if rid in seen:
            continue
        seen.add(rid)
        end = marks[i + 1].start() if i + 1 < len(marks) else m.end() + 6000
        seg = page[m.end():end]
        cut = seg.find("<a ")
        text = htmllib.unescape(re.sub(r"<[^>]+>", "|", seg[:cut] if cut > 0 else seg))
        parts = [p.strip() for p in text.split("|") if p.strip() and p.strip() != ">"]
        card = {"source_id": rid, "slug": htmllib.unescape(m.group(2)), "name": None, "kosher_label": None,
                "fee": None, "min_order": None, "status": None, "time_text": None,
                "image": card_image(page[m.start():end])}
        for p in parts:
            fee = re.match(r"₪\s*([\d.]+)\s*משלוח", p)
            mn = re.match(r"₪\s*([\d.]+)\s*מינ", p)
            if fee:
                card["fee"] = float(fee.group(1))
            elif mn:
                card["min_order"] = float(mn.group(1))
            elif p == "משלוח חינם":
                card["fee"] = 0.0
            elif p.startswith("כשר") and len(p) < 25:
                card["kosher_label"] = p
            elif "סגור" in p or "תפתח" in p:
                card["status"] = p
            elif re.match(r"^\d+\s*-\s*\d+\s*דק", p):
                card["time_text"] = p
        slug_name = card["slug"].replace("-", " ")
        named = [p for p in parts if p == slug_name or p.replace("-", " ") == slug_name]
        card["name"] = named[0] if named else slug_name
        card["kosher"] = kosher_level(card["kosher_label"]) if card["kosher_label"] else None
        out.append(card)
    return out


def list_city(category, city):
    return parse_city_page(http.fetch(city_url(category, city)))


def parse_menu(payload):
    """get_restaurant_menu result -> (restaurant dict, dishes list, has_more)."""
    r = payload.get("restaurant") or {}
    dishes = [{"id": it.get("itemId"), "name": it.get("name") or "", "description": it.get("description"),
               "price": it.get("price"), "category": it.get("category"), "in_stock": it.get("inStock", True),
               "image": real_image(it.get("imageUrl"))}
              for it in payload.get("items") or [] if it.get("name")]
    rest = {"name": r.get("title"), "address": r.get("address"),
            "kosher": None if r.get("isKosher") is None else (1 if r.get("isKosher") else 0),
            "delivery": None if r.get("enableDelivery") is None else int(bool(r.get("enableDelivery"))),
            "takeaway": None if r.get("enableTakeaway") is None else int(bool(r.get("enableTakeaway")))}
    return rest, dishes, bool(payload.get("more"))


def fetch_menu(rest_id, timeout=None):
    """One call: up to 200 dishes of one restaurant."""
    payload = mcp_call("get_restaurant_menu", {"restId": int(rest_id), "limit": 200}, timeout)
    if not payload:
        return {}, []
    rest, dishes, _ = parse_menu(payload)
    return rest, dishes
