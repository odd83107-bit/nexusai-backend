"""Publish the local catalog.db to the `catalogue-data` branch: python -m catalog.publish

Used after a crawl run from a computer in Israel, for the stores that do not answer GitHub's servers.
The running server picks the new file up within 15 minutes; nothing is redeployed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time

from . import index

REMOTE = "https://github.com/odd83107-bit/nexusai-backend.git"


def main() -> None:
    work = tempfile.mkdtemp(prefix="catalogue-data-")
    try:
        os.makedirs(os.path.join(work, "catalog"))
        shutil.copy(index.DB_PATH, os.path.join(work, "catalog", "catalog.db"))
        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=work, check=True)
        git("init", "-q")
        git("add", "catalog/catalog.db")
        git("-c", "user.name=catalogue-bot", "-c", "user.email=catalogue-bot@users.noreply.github.com",
            "commit", "-q", "-m", f"Catalogue {time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime())}")
        git("push", "-f", REMOTE, "HEAD:catalogue-data")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
