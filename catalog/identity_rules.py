"""Manual identity rules: which two products are the same item (MUST_LINK) and which are not (CANNOT_LINK).

A rule names products by (store key, sku), so it survives every crawl and every rebuild of the index. Rules win over
whatever the automatic grouping decided:

    must    the two products are one item, whatever the prices and titles say
    cannot  the two products are never one item (the second is taken out of the first one's group)
    alone   the product stands by itself, in no group

The file is a JSON list. The repository carries a baseline (`catalog/identity_rules.json`, edited by hand and by
commits); the server keeps the rules added through the admin endpoints in a second file outside the repository
(`IDENTITY_RULES_PATH`, default `/var/lib/nexus/identity_rules.json` when that folder exists), because a deploy
replaces the repository. Both are read; the admin endpoints write only the second.

Use from the index builder (one place, after the automatic grouping, before the index is made):

    wanted = identity_rules.wanted()                 # frozenset of (store, sku): only these rows need remembering
    ...in add():  if (store, sku) in wanted: self.ruled[(store, sku)] = n
    ...in finish(), after _settle_groups():
        identity_rules.apply(self.group, lambda s, k: self.ruled.get((s, k)), dead=self.dead)

`apply` changes `group` in place and returns a report; it never raises on a bad rule.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

KINDS = ("must", "cannot", "alone")
BASELINE_PATH = Path(__file__).with_name("identity_rules.json")
_LOCK = threading.Lock()


def data_path() -> Path:
    """Where the admin endpoints write. A server folder outside the repository when it exists."""
    env = os.environ.get("IDENTITY_RULES_PATH", "").strip()
    if env:
        return Path(env)
    server = Path("/var/lib/nexus")
    return server / "identity_rules.json" if server.is_dir() else BASELINE_PATH


def rule_id(kind: str, a: tuple[str, str], b: tuple[str, str] | None) -> str:
    pair = sorted([a, b]) if b is not None and kind != "alone" else [a]
    return hashlib.sha1(json.dumps([kind, pair], ensure_ascii=False).encode("utf-8")).hexdigest()[:10]


def _clean(rule: dict) -> dict | None:
    """A rule in canonical form, or None when it is not usable."""
    try:
        kind = str(rule["kind"]).strip().lower()
        if kind not in KINDS:
            return None
        a = (str(rule["a"][0]).strip(), str(rule["a"][1]).strip())
        b = None
        if kind != "alone":
            b = (str(rule["b"][0]).strip(), str(rule["b"][1]).strip())
            if not all(b) or b == a:
                return None
        if not all(a):
            return None
    except (KeyError, IndexError, TypeError):
        return None
    out = {"id": rule_id(kind, a, b), "kind": kind, "a": list(a), "note": str(rule.get("note") or "")[:300],
           "who": str(rule.get("who") or "")[:60], "when": str(rule.get("when") or "")}
    if b is not None:
        out["b"] = list(b)
    return out


def _read(path: Path) -> list[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rules = [_clean(r) for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []
    return [r for r in rules if r]


def load_all() -> list[dict]:
    """Baseline plus server rules, without duplicates (the baseline comes first)."""
    seen: dict[str, dict] = {}
    for path in (BASELINE_PATH, data_path()):
        if path.exists():
            for r in _read(path):
                seen.setdefault(r["id"], r)
    return list(seen.values())


_wanted_cache: tuple[tuple, frozenset] | None = None


def wanted() -> frozenset:
    """(store, sku) of every product a rule names; the builder remembers the row number of these only."""
    global _wanted_cache
    stamp = tuple((str(p), p.stat().st_mtime_ns if p.exists() else 0) for p in (BASELINE_PATH, data_path()))
    if _wanted_cache is None or _wanted_cache[0] != stamp:
        names = set()
        for r in load_all():
            names.add(tuple(r["a"]))
            if "b" in r:
                names.add(tuple(r["b"]))
        _wanted_cache = (stamp, frozenset(names))
    return _wanted_cache[1]


class Report(dict):
    """Counts and problems of one `apply`."""

    def __init__(self) -> None:
        super().__init__(rules=0, must=0, cannot=0, alone=0, unresolved=0, conflicts=[])


def apply(group, row_of: Callable[[str, str], int | None], rules: Iterable[dict] | None = None, dead=()) -> Report:
    """Apply the rules to `group` (a list or array('i') of one group number per row), in place.

    1. must: every pair is joined (a chain a-b, b-c makes one group; the first rule's group number is kept).
    2. cannot: when the two rows are still in one group, the second leaves it and stands alone (-(row + 1), the
       number the index already uses for a row by itself). A pair that a must-chain joins is a conflict: must wins and
       the pair is reported.
    3. alone: the row leaves its group.
    A rule whose product is not in the catalogue now (out of stock, store off) is counted in `unresolved` and kept.
    """
    report = Report()
    rules = load_all() if rules is None else [r for r in (_clean(x) for x in rules) if r]
    report["rules"] = len(rules)
    dead = set(dead) if dead else ()

    def rows_of(rule: dict):
        a = row_of(*rule["a"])
        b = row_of(*rule["b"]) if "b" in rule else None
        bad = a is None or a in dead or ("b" in rule and (b is None or b in dead))
        return (None, None) if bad else (a, b)

    # 1. must-link: union-find over group numbers
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    joined_rows: list[tuple[int, int]] = []
    for rule in rules:
        if rule["kind"] != "must":
            continue
        a, b = rows_of(rule)
        if a is None:
            report["unresolved"] += 1
            continue
        ga, gb = find(group[a]), find(group[b])
        if ga != gb:
            parent[gb] = ga                      # the first rule's number survives
        joined_rows.append((a, b))
        report["must"] += 1
    if parent:
        targets = {g: find(g) for g in list(parent)}
        for n, g in enumerate(group):
            t = targets.get(g)
            if t is not None and t != g:
                group[n] = t
    def tied(a: int, b: int) -> bool:
        """True when must-rules put these two rows in one group on purpose."""
        if not joined_rows:
            return False
        comp: dict[int, int] = {}

        def croot(x: int) -> int:
            while comp.get(x, x) != x:
                x = comp[x]
            return x
        for p, q in joined_rows:
            rp, rq = croot(p), croot(q)
            if rp != rq:
                comp[rq] = rp
        return croot(a) == croot(b)

    # 2. cannot-link and 3. alone
    for rule in rules:
        if rule["kind"] == "must":
            continue
        a, b = rows_of(rule)
        if a is None:
            report["unresolved"] += 1
            continue
        if rule["kind"] == "alone":
            group[a] = -(a + 1)
            report["alone"] += 1
        else:
            if group[a] == group[b]:
                if tied(a, b):
                    report["conflicts"].append({"id": rule["id"], "a": rule["a"], "b": rule["b"],
                                                "why": "a must-rule joins the pair; must wins"})
                    continue
                group[b] = -(b + 1)
            report["cannot"] += 1
    return report


# ------------------------------------------------------------------ writing (used by the admin endpoints)

def _write(path: Path, rules: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(rules, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


class Conflict(Exception):
    """A new rule contradicts a rule that is already there."""


def add(kind: str, a: tuple[str, str], b: tuple[str, str] | None = None, note: str = "", who: str = "") -> dict:
    rule = _clean({"kind": kind, "a": a, "b": b, "note": note, "who": who,
                   "when": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    if rule is None:
        raise ValueError("rule is not usable: kind must/cannot/alone, store and sku non-empty, two different products")
    with _LOCK:
        everything = load_all()
        opposite = {"must": "cannot", "cannot": "must"}.get(kind)
        if opposite and b is not None:
            twin = rule_id(opposite, a, b)
            if any(r["id"] == twin for r in everything):
                raise Conflict(f"the opposite rule ({opposite}) exists for this pair; remove it first")
        if any(r["id"] == rule["id"] for r in everything):
            return rule                           # already there: adding twice is not an error
        path = data_path()
        mine = _read(path) if path.exists() else []
        mine.append(rule)
        _write(path, mine)
    return rule


def remove(rid: str) -> bool:
    """Remove a server rule. Baseline rules are removed by editing `catalog/identity_rules.json`."""
    with _LOCK:
        path = data_path()
        mine = _read(path) if path.exists() else []
        kept = [r for r in mine if r["id"] != rid]
        if len(kept) == len(mine):
            return False
        _write(path, kept)
    return True


def touching(store: str, sku: str) -> list[dict]:
    key = [store, sku]
    return [r for r in load_all() if r["a"] == key or r.get("b") == key]
