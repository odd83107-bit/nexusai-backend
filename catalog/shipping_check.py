"""Re-check the stores' published delivery terms against the last saved reading.

    python -m catalog.shipping_check            # compare, exit 1 when anything changed
    python -m catalog.shipping_check --accept   # compare, then save what was read as the new baseline

For every store in `shipping.json` the script fetches its `source_urls`, takes the visible
text, keeps the sentences that mention delivery / instalments / pickup, and compares their
fingerprint with `shipping_fingerprints.json`.  It never edits `shipping.json`: a change
means a person reviews the store's entry.  A changed page keeps its old baseline (so the
alert repeats on the next run) until the run is repeated with `--accept`.
Pages seen for the first time are saved as the baseline and are not reported as a change.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

_DIR = os.path.dirname(__file__)
POLICIES_PATH = os.path.join(_DIR, "shipping.json")
FINGERPRINTS_PATH = os.path.join(_DIR, "shipping_fingerprints.json")

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
PAUSE_SECONDS = 0.5
KEYWORDS = ("משלוח", "הובלה", "תשלומים", "איסוף")
BLOCKED_STATUSES = (403, 429, 503)      # the site is refusing us: leave its other pages alone
MAX_SENTENCE = 300

# Text that is never a store policy: code, vector art, form controls, and link text
# (menus, related-product titles such as "... | משלוח מהיר") which changes between visits.
_SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "select", "option", "a", "title"}
_BLOCK_TAGS = {"p", "div", "li", "br", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6",
               "section", "article", "ul", "ol", "table", "dt", "dd", "span"}
_VOID_TAGS = {"br"}

_DATE = re.compile(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}")
_NUMBER = re.compile(r"\d[\d,.]*")
_CHARSET = re.compile(rb"charset=[\"']?\s*([\w-]+)", re.I)


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS and tag not in _VOID_TAGS:
            self._skip.append(tag)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._skip:
            # close the innermost matching skipped tag (tolerates sloppy nesting)
            while self._skip and self._skip.pop() != tag:
                pass
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def decode(body: bytes, header_charset: str | None) -> str:
    """Decode with the declared charset (HTTP header, then <meta>), falling back to UTF-8."""
    names = [header_charset] if header_charset else []
    found = _CHARSET.search(body[:4096])
    if found:
        names.append(found.group(1).decode("ascii", "ignore"))
    for name in names + ["utf-8"]:
        try:
            return body.decode(name, "ignore")
        except LookupError:
            continue
    return body.decode("utf-8", "ignore")


def visible_text(html: str) -> str:
    parser = _VisibleText()
    try:
        parser.feed(html)
        parser.close()
    except Exception:       # a malformed page still yields whatever was parsed so far
        pass
    return "".join(parser.parts)


def delivery_sentences(text: str) -> list[str]:
    """Sorted unique sentences that mention delivery, instalments or pickup."""
    found = set()
    for line in text.split("\n"):
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            sentence = re.sub(r"\s+", " ", sentence).strip()
            if not sentence or not any(word in sentence for word in KEYWORDS):
                continue
            sentence = _DATE.sub("<date>", sentence)            # "order now, get it by 20/12/2026"
            if "לחודש" in sentence:                              # "₪2,899 or ₪161 a month in 18 instalments"
                sentence = _NUMBER.sub("#", sentence)
            found.add(sentence[:MAX_SENTENCE])
    return sorted(found)


def fingerprint(sentences: list[str]) -> str:
    return hashlib.sha256("\n".join(sentences).encode("utf-8")).hexdigest()


def load_json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def fetch(client: httpx.Client, url: str) -> tuple[list[str] | None, str]:
    """(sentences, "") on success, (None, reason) when the page could not be read."""
    try:
        response = client.get(url)
    except httpx.HTTPError as exc:
        return None, type(exc).__name__
    if response.status_code != 200:
        return None, "HTTP %d" % response.status_code
    return delivery_sentences(visible_text(decode(response.content, response.charset_encoding))), ""


def check(accept: bool = False, out=sys.stdout) -> int:
    policies = load_json(POLICIES_PATH)
    if not policies:
        print("cannot read %s" % POLICIES_PATH, file=out)
        return 2
    saved = load_json(FINGERPRINTS_PATH)
    changed_stores = 0
    with httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "he-IL,he;q=0.9"},
                      follow_redirects=True, timeout=30.0) as client:
        first = True
        for store, policy in policies.items():
            urls = policy.get("source_urls") or [] if isinstance(policy, dict) else []
            store_saved = saved.setdefault(store, {})
            changes: list[tuple[str, list[str], list[str]]] = []
            failures: list[str] = []
            new_pages = 0
            blocked_hosts: set[str] = set()
            for url in urls:
                host = urlsplit(url).netloc
                if host in blocked_hosts:
                    failures.append("%s (skipped: site is refusing requests)" % url)
                    continue
                if not first:
                    time.sleep(PAUSE_SECONDS)
                first = False
                try:
                    sentences, reason = fetch(client, url)
                except Exception as exc:        # one broken page must not end the whole run
                    sentences, reason = None, type(exc).__name__
                if sentences is None:
                    failures.append("%s (%s)" % (url, reason))
                    if reason in tuple("HTTP %d" % code for code in BLOCKED_STATUSES):
                        blocked_hosts.add(host)
                    continue
                record = {"hash": fingerprint(sentences), "sentences": sentences,
                          "checked_at": time.strftime("%Y-%m-%d")}
                previous = store_saved.get(url)
                if not sentences and isinstance(previous, dict) and previous.get("sentences"):
                    # the delivery text vanished altogether: a bot gate or an empty shell, not a new policy
                    failures.append("%s (page came back without any delivery text)" % url)
                    continue
                if not isinstance(previous, dict) or "hash" not in previous:
                    store_saved[url] = record
                    new_pages += 1
                elif previous["hash"] != record["hash"]:
                    old = previous.get("sentences") or []
                    changes.append((url, [s for s in old if s not in sentences],
                                    [s for s in sentences if s not in old]))
                    if accept:
                        store_saved[url] = record
                else:
                    previous["checked_at"] = record["checked_at"]

            if changes:
                changed_stores += 1
                print("%s: changed" % store, file=out)
                for url, removed, added in changes:
                    print("  %s" % url, file=out)
                    for sentence in removed:
                        print("    - old: %s" % sentence, file=out)
                    for sentence in added:
                        print("    + new: %s" % sentence, file=out)
            elif failures:
                print("%s: unreachable" % store, file=out)
            elif new_pages:
                print("%s: unchanged (baseline saved for %d new page(s))" % (store, new_pages), file=out)
            else:
                print("%s: unchanged" % store, file=out)
            for failure in failures:
                print("  could not read: %s" % failure, file=out)

    for store in [name for name in saved if name not in policies]:
        del saved[store]
    with open(FINGERPRINTS_PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(saved, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")

    if changed_stores:
        print("%d store(s) changed - review catalog/shipping.json, then run again with --accept"
              % changed_stores, file=out)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):     # Hebrew sentences on a non-UTF-8 console
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    return check(accept="--accept" in args)


if __name__ == "__main__":
    sys.exit(main())
