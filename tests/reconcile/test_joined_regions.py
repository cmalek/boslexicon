"""Tests for `resolve._joined_regions`, which reads regions via the parser."""

from pathlib import Path

import pytest

from boslexicon.reconcile import fetch
from boslexicon.reconcile import resolve as resolve_module
from boslexicon.reconcile.fetch import EntryPage
from boslexicon.services import bt_parser
from boslexicon.services.bt_parser import BTEntryParser, MissingRegionError

BT_FIXTURES = Path(__file__).parent.parent / "bt" / "fixtures"


def _page(entry_id: str) -> EntryPage:
    document = (BT_FIXTURES / f"{entry_id}.html").read_text(encoding="utf-8")
    return EntryPage(url=f"https://bosworthtoller.com/{entry_id}", document=document)


def test_joined_regions_raises_missing_region() -> None:
    with pytest.raises(MissingRegionError):
        resolve_module._joined_regions([_page("053802")])


def test_joined_regions_preserves_order() -> None:
    page = _page("000465")
    regions, passage = resolve_module._joined_regions([page])
    expected = BTEntryParser().regions(page.document)
    assert expected is not None
    assert regions == [expected.preview, expected.examples, expected.search]
    assert passage == "\n\n".join(regions)


def test_joined_regions_accepts_a_minimal_page() -> None:
    document = (
        '<html><body><li class="btd--entry-sense-example">e</li>'
        '<script>window.__NUXT__=(function(){return {data:[{content:{body:"p",'
        'search:"s"}}]}})();</script></body></html>'
    )
    regions, passage = resolve_module._joined_regions(
        [EntryPage(url="https://bosworthtoller.com/1", document=document)]
    )
    assert len(regions) == 3
    assert all(regions)
    assert passage


def test_missing_region_error_is_the_parser_class() -> None:
    assert resolve_module.MissingRegionError is bt_parser.MissingRegionError


def test_fetch_no_longer_reads_regions() -> None:
    assert not hasattr(fetch, "entry_regions")
    assert not hasattr(fetch, "EntryRegions")
