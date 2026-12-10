"""Tests for the Bosworth-Toller entry page parser."""

from pathlib import Path

import pytest

from boslexicon.models.bt_entry import BTEntry, BTWordCategory
from boslexicon.services.bt_parser import BTEntryParser, BTParseError

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(entry_id: str) -> str:
    """Return the text of a cached entry page copied into the fixtures."""
    return (FIXTURES / f"{entry_id}.html").read_text(encoding="utf-8")


def parse(entry_id: str) -> BTEntry:
    """Parse one fixture page."""
    return BTEntryParser().parse(fixture(entry_id), entry_id)


def test_header_000465() -> None:
    entry = parse("000465")
    assert entry.headword == "æfter-genga"
    assert entry.categories == [BTWordCategory(pos="noun", detail="masculine")]
    assert entry.entry_id == "000465"


def test_two_categories_048274() -> None:
    assert [c.pos for c in parse("048274").categories] == [
        "adjective",
        "preposition",
    ]


def test_empty_categories_051647() -> None:
    assert parse("051647").categories == []


def test_notice_category_053802() -> None:
    notice = "This might be a link to, a part of or a variant of another entry."
    assert parse("053802").categories == [BTWordCategory(pos=notice, detail=None)]


@pytest.mark.parametrize(
    "document",
    ["", "<html><body><p>x</p></body></html>", '{"data": []}'],
)
def test_not_an_entry_page_raises(document: str) -> None:
    with pytest.raises(BTParseError):
        BTEntryParser().parse(document, "000001")
