# -*- coding: utf-8 -*-
"""The ONLY place in travel/ that opens a network connection. Adapters receive `request` as an argument,
so tests pass a double and never go out."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional, Tuple

CLIENT_NAME = "actolyx.com price comparison"      # generic and honest; no personal detail in code


def user_agent() -> str:
    """Client name. A contact is added only if the owner sets TRAVEL_CONTACT (never written in code)."""
    contact = (os.environ.get("TRAVEL_CONTACT") or "").strip()[:80]
    return CLIENT_NAME + (" (%s)" % contact if contact else "")
MAX_BYTES = 2_000_000


def request(method: str, url: str, headers: Optional[Dict[str, str]] = None, json_body: Any = None,
            timeout: float = 6.0) -> Tuple[int, Dict[str, str], str]:
    """Return (status, headers, text). Raises OSError / TimeoutError on transport failure."""
    if not url.startswith("https://"):
        raise ValueError("https only")
    h = {"User-Agent": user_agent(), "Accept": "application/json"}
    h.update(headers or {})
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(MAX_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, ""
