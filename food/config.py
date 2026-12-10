"""Settings, all overridable by environment variables."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.environ.get("FOOD_DB", os.path.join(BASE_DIR, "food.db"))
INGEST_PAUSE = float(os.environ.get("FOOD_INGEST_PAUSE", "5"))     # seconds between pages of the daily refresh

# Generic client name, no personal contact detail.
USER_AGENT = os.environ.get("FOOD_USER_AGENT", "Mozilla/5.0 (compatible; food-catalog-client/1.0)")
HTTP_TIMEOUT = float(os.environ.get("FOOD_HTTP_TIMEOUT", "20"))

# Live side.
LIVE_TIMEOUT = float(os.environ.get("FOOD_LIVE_TIMEOUT", "12"))
LIVE_CACHE_SECONDS = int(os.environ.get("FOOD_LIVE_CACHE_SECONDS", "900"))
LIVE_PER_MINUTE = int(os.environ.get("FOOD_LIVE_PER_MINUTE", "60"))

MENUS_PER_SEARCH = int(os.environ.get("FOOD_LIVE_MENUS_PER_SEARCH", "30"))   # menus read for one search
SEARCH_SECONDS = float(os.environ.get("FOOD_SEARCH_SECONDS", "10"))         # time a search may spend reading menus
PARALLEL_READS = int(os.environ.get("FOOD_PARALLEL_READS", "5"))             # menus read at the same time
# "later": a search reads menus from the fast catalogue server and the restaurants' own pages (exact delivery
# terms) are read afterwards in the background; "now": the own page is read inside the search (slow).
TERMS_MODE = os.environ.get("FOOD_TERMS_MODE", "later")
CACHE_MAX_ENTRIES = 300

UTM = "utm_source=actolyx"


def source_on(name, kind="LIVE"):
    """Off switch per source: FOOD_LIVE_MISHLOHA=0, FOOD_LIVE_WHITELABEL=0."""
    return os.environ.get("FOOD_%s_%s" % (kind, name.upper()), "1") not in ("0", "false", "off", "")


def with_utm(url):
    if not url or "utm_source=" in url:
        return url
    return url + ("&" if "?" in url else "?") + UTM
