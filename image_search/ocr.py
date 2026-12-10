"""Optional: read a model or style code that is visible in the shopper's photo (a label, a box) and find it in the
catalogue. Off unless IMAGE_SEARCH_OCR=1 and the package `rapidocr-onnxruntime` is installed; the photo is read in
memory like everything else. A picture cannot tell a 128 GB phone from a 256 GB one - a printed code can."""
from __future__ import annotations

import re
from typing import Dict, List

import numpy as np

_reader = None
_NOT_CODE = re.compile(r"[^A-Z0-9]")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/._]{3,}")


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:                                      # noqa: BLE001
        return False


def read(image) -> List[str]:
    """The lines of text found in a PIL image."""
    global _reader
    if _reader is None:
        from rapidocr_onnxruntime import RapidOCR
        _reader = RapidOCR()
    result, _ = _reader(np.asarray(image.convert("RGB"))[:, :, ::-1])
    return [str(line[1]) for line in result or []]


def plain(code: str) -> str:
    return _NOT_CODE.sub("", code.upper())


def is_code(text: str) -> bool:
    return len(text) >= 6 and sum(c.isdigit() for c in text) >= 2 and sum(c.isalpha() for c in text) >= 1


def code_table(groups: List[str]) -> Dict[str, int]:
    """Catalogue codes as they would be read off a label: "nike:CW2288-111" and "m:RT42CG6004S9" -> letters and digits."""
    table: Dict[str, int] = {}
    for n, name in enumerate(groups):
        code = plain(name.split(":", 1)[-1])
        if is_code(code):
            table.setdefault(code, n)
    return table


def codes_in(lines: List[str], table: Dict[str, int]) -> List[int]:
    found: List[int] = []
    for line in lines:
        tokens = [plain(t) for t in _TOKEN.findall(line)]
        for candidate in tokens + [a + b for a, b in zip(tokens, tokens[1:])]:
            if candidate in table and table[candidate] not in found:
                found.append(table[candidate])
    return found
