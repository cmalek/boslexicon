"""Tests that run the parser over every cached entry page."""

import hashlib
import json
from pathlib import Path

import pytest

from boslexicon.services.bt_parser import BTEntryParser

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "reconcile" / "cache"
GOLDEN = Path(__file__).parent / "fixtures" / "region_hashes.json"

pytestmark = pytest.mark.skipif(
    not CACHE.is_dir(), reason="reconcile/cache/ is not present"
)


def test_regions_match_golden_hashes() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    parser = BTEntryParser()
    for page in sorted(CACHE.glob("*.html")):
        regions = parser.regions(page.read_text(encoding="utf-8"))
        expected = golden[page.stem]
        if expected is None:
            assert regions is None, page.stem
        else:
            assert regions is not None, page.stem
            joined = "\x00".join([regions.preview, regions.examples, regions.search])
            assert hashlib.sha256(joined.encode()).hexdigest() == expected, page.stem
