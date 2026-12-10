"""Load a whole catalogue file end to end, as the server does, and report what it cost.

    python -m catalog.tests.load_full <catalogue.db>

Prints: rows in the file, products loaded (electronics / fashion and sports), products left out and problems logged,
load time, the process's peak and current memory (Windows: private bytes; elsewhere: peak resident set), and a few
searches with their timings. Exit code 0 when the load completed with an index; 1 when it did not.
Run it on a fresh copy of the server's file before every commit that touches catalog/index.py.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time


def _memory_mb() -> tuple[float, float]:
    """(current, peak) memory of this process in MB."""
    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes as wt

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        process = ctypes.windll.kernel32.GetCurrentProcess
        process.restype = wt.HANDLE
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [wt.HANDLE, ctypes.POINTER(Counters), wt.DWORD]
        info(process(), ctypes.byref(c), c.cb)
        return c.PagefileUsage / 1e6, c.PeakPagefileUsage / 1e6
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3          # kB on Linux
    try:
        with open("/proc/self/status") as fh:
            current = next(int(line.split()[1]) for line in fh if line.startswith("VmRSS")) / 1e3
    except (OSError, StopIteration):
        current = peak
    return current, peak


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv:
        print(__doc__)
        return 2
    path = os.path.abspath(argv[0])
    os.environ["CATALOG_DB"] = path
    con = sqlite3.connect(path)
    rows = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    columns = [c[1] for c in con.execute("PRAGMA table_info(products)")]
    con.close()
    from .. import index
    index.DB_PATH = path
    before, _ = _memory_mb()
    started = time.perf_counter()
    loaded = index.load()
    took = time.perf_counter() - started
    current, peak = _memory_mb()
    cat = index._index
    if cat is None:
        print(f"FAILED: no index after loading {path}")
        return 1
    clothes = cat.apparel.n - cat.apparel.skipped if cat.apparel is not None else 0
    print(f"file: {os.path.getsize(path) / 1e6:.0f} MB, {rows} rows, columns: {', '.join(columns)}")
    print(f"loaded: {loaded} products ({cat.electronics.n - cat.electronics.skipped} electronics, {clothes} fashion and sports) "
          f"in {len(index.stats()['by_store'])} stores; left out: {cat.electronics.skipped + (cat.apparel.skipped if cat.apparel else 0)}; "
          f"problems logged: {getattr(cat, 'problems', 0)}")
    print(f"load time: {took:.1f} s; process memory: {before:.0f} MB before, {current:.0f} MB after, peak {peak:.0f} MB")
    for q in ["מקרר", "אייפון 16", "מכונת כביסה זולה", "גלקסי S24", "ראוטר wifi 6", "נעלי ריצה נשים", "שמלה שחורה", "מחשב נייד מחודש"]:
        started = time.perf_counter()
        for vertical in ("electronics", None):
            found = index.search(q, 12, vertical=vertical, group_models=True)
        print(f"  {(time.perf_counter() - started) * 500:6.1f} ms  {len(found):2} results  {q}"
              + (f"  ->  {found[0]['price_text']} {found[0]['title'][:50]}" if found else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
