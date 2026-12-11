"""Settings of search-by-photo: which model serves which catalogue vertical, where the data files live, the labels.

One "engine" is one vectors file. Fashion and sports share an engine (shoes are sold under both); every other
vertical of the catalogue is its own engine and appears by itself once its products are fingerprinted.
"""
from __future__ import annotations

import os

REPO = "odd83107-bit/nexusai-backend"
RELEASE_TAG = "image-search-data"
RELEASE_URL = f"https://github.com/{REPO}/releases/download/{RELEASE_TAG}"
CATALOGUE_URL = "https://51-17-133-113.sslip.io/data/catalog/catalog.db.gz"

DIM = 128                                   # stored dimensions (the model gives 768; see REPORT.md, compression table)
ENGINE_OF_VERTICAL = {"fashion": "fashion", "sports": "fashion"}
# engine -> model key of image_search.common.MODELS. An engine that is not listed uses DEFAULT_MODEL.
ENGINE_MODEL = {"fashion": "fashion-siglip"}
DEFAULT_MODEL = "fashion-siglip"
INGEST_ENGINES = ()                         # what the scheduled job fingerprints; empty = every vertical of the catalogue
MODEL_REVISION = "v1"                      # bump to re-fingerprint everything with a new export of a model

LABEL_FOUND = "מצאנו את המוצר"
LABEL_HIGH = "התאמה גבוהה"
LABEL_SIMILAR = "דומה"
LABELS = {"found": LABEL_FOUND, "high": LABEL_HIGH, "similar": LABEL_SIMILAR}
# Which label a category may carry is measured, not set here: image_search/labels.py writes labels.json with a score
# threshold per engine and kind. These kinds never say more than "דומה" whatever the numbers (clothing: 66.7% first
# hit on 51 test products in the pilot).
SIMILAR_ONLY = {"fashion": ("clothing", "other")}
MAX_RESULTS = 4
EXTRA_IMAGES = 3                            # more images per product, where the store's own JSON lists them
EXTRA_FOR = {"fashion": ("clothing",),     # engine -> kinds that get them, "*" = every kind (measured: clothing 66.7% -> 88.2%)
             "furniture": ("*",)}           # being measured (12.2026); electronics follows if it helps


def wants_extra(engine: str, kind: str) -> bool:
    kinds = EXTRA_FOR.get(engine, ())
    return "*" in kinds or kind in kinds


def engine_of(vertical: str) -> str:
    vertical = (vertical or "").strip().lower()
    return ENGINE_OF_VERTICAL.get(vertical, vertical)


def model_of(engine: str) -> str:
    return ENGINE_MODEL.get(engine, DEFAULT_MODEL)


def model_version(key: str) -> str:
    return f"{key}-{MODEL_REVISION}"


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()
