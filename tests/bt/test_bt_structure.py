"""Tests for the split of the entry-page parser into collaborators."""

import ast
from pathlib import Path

import lxml.html
import pytest

from boslexicon.models.bt_entry import BTWordCategory
from boslexicon.services import bt_parser
from boslexicon.services.bt_markup import BTParseError, has_class
from boslexicon.services.bt_metadata import MetadataReader
from boslexicon.services.bt_regions import MissingRegionError, RegionReader
from boslexicon.services.bt_senses import SenseReader

FIXTURES = Path(__file__).parent / "fixtures"
SERVICES = Path(bt_parser.__file__).parent
MODULES = ("bt_markup", "bt_metadata", "bt_parser", "bt_regions", "bt_senses")
MAX_LINES = 60
MAX_METHODS = 20


def _page(entry_id: str) -> str:
    return (FIXTURES / f"{entry_id}.html").read_text(encoding="utf-8")


def _root(entry_id: str) -> lxml.html.HtmlElement:
    return lxml.html.fromstring(_page(entry_id))


def test_region_reader_reads_regions_and_none_when_missing() -> None:
    reader = RegionReader()
    regions = reader.read(_page("000465"))
    assert regions is not None
    assert regions.preview
    assert reader.read(_page("053802")) is None


def test_region_reader_treats_a_bad_escape_as_missing() -> None:
    document = (
        '<html><body><li class="btd--entry-sense-example">e</li>'
        '<script>window.__NUXT__=({body:"a\\x41",search:"s"});</script>'
        "</body></html>"
    )
    assert RegionReader().read(document) is None


def test_missing_region_error_is_shared() -> None:
    assert bt_parser.MissingRegionError is MissingRegionError
    assert bt_parser.BTParseError is BTParseError


def test_sense_reader_reads_the_tree_from_the_body() -> None:
    root = _root("026847")
    body = root.xpath(f"//section[{has_class('btd--entry-body')}]")[0]
    warnings: list[str] = []
    senses = SenseReader(warnings).read(body)
    assert [s.label for s in senses] == ["I.", "II."]
    assert [c.label for c in senses[1].children] == ["¶."]
    assert warnings == []


def test_sense_reader_records_warnings_in_the_list_it_was_given() -> None:
    body = lxml.html.fromstring(
        '<section class="btd--entry-body"><div>'
        '<section class="btd--entry-sense" data-num="I.">'
        '<div class="btd--entry-definition"><blink>x</blink></div>'
        "</section></div></section>"
    )
    warnings: list[str] = []
    SenseReader(warnings).read(body)
    assert warnings == ["blink."]


def test_metadata_reader_reads_header_and_sidebar_parts() -> None:
    reader = MetadataReader(_root("000465"), "000465", [])
    assert reader.headword() == "æfter-genga"
    assert reader.categories() == [BTWordCategory(pos="noun", detail="masculine")]
    assert reader.grammar() is not None
    assert [r.entry_id for r in reader.cross_references()[0]] == ["049045"]
    previous, following = reader.navigation()
    assert (previous.entry_id, following.entry_id) == ("000464", "000466")  # type: ignore[union-attr]


def test_metadata_reader_requires_a_headword() -> None:
    with pytest.raises(BTParseError):
        MetadataReader(lxml.html.fromstring("<p>x</p>"), "000001", []).headword()


def _functions(module: str) -> list[ast.FunctionDef]:
    tree = ast.parse((SERVICES / f"{module}.py").read_text(encoding="utf-8"))
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


@pytest.mark.parametrize("module", MODULES)
def test_no_function_exceeds_sixty_lines(module: str) -> None:
    long = [
        f.name
        for f in _functions(module)
        if (f.end_lineno or 0) - f.lineno + 1 > MAX_LINES
    ]
    assert long == []


@pytest.mark.parametrize("module", MODULES)
def test_no_class_has_too_many_methods(module: str) -> None:
    tree = ast.parse((SERVICES / f"{module}.py").read_text(encoding="utf-8"))
    big = {
        c.name: len([m for m in c.body if isinstance(m, ast.FunctionDef)])
        for c in ast.walk(tree)
        if isinstance(c, ast.ClassDef)
    }
    assert {k: v for k, v in big.items() if v > MAX_METHODS} == {}
