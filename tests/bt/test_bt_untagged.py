"""Tests that the parser converts untagged examples only when Old English."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from boslexicon.services.abbreviation_index import AbbreviationIndex
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.oe_orthography import OEOrthography
from boslexicon.services.source_language import SourceLanguageClassifier

if TYPE_CHECKING:
    from pathlib import Path

    from boslexicon.models.bt_entry import BTExample

#: Hand-written records.
RECORDS = [
    ("Exon. Th.", "Codex Exoniensis, edited by Thorpe."),
    ("Gü.", "Legend of St. Guthlac, from Codex Exoniensis, p. 104."),
    ("Orm.", "The Ormulum, edited by R. M. White."),
    ("Icel.", "Icelandic; the forms are from Cleasby."),
]


def page(*items: str, loose: str = "") -> str:
    """Build an entry page whose one sense lists `items` as examples."""
    lis = "".join(f'<li class="btd--entry-sense-example">{i}</li>' for i in items)
    return (
        '<html><body><h1 class="btd--entry-headword">test</h1>'
        '<section class="btd--entry-body"><div>'
        '<section class="btd--entry-sense" data-num="I.">'
        f'<ul class="btd--entry-sense-examples">{lis}{loose}</ul>'
        "</section></div></section></body></html>"
    )


@pytest.fixture
def parser(tmp_path: Path) -> BTEntryParser:
    path = tmp_path / "abbreviations.json"
    path.write_text(
        json.dumps([{"heading": h, "spellings": [h], "text": t} for h, t in RECORDS]),
        encoding="utf-8",
    )
    index = AbbreviationIndex(path)
    return BTEntryParser(
        abbreviations=index, source_languages=SourceLanguageClassifier(index)
    )


def examples(parser: BTEntryParser, document: str) -> list[BTExample]:
    return parser.parse(document, "000001").senses[0].examples


def text(example: BTExample) -> str:
    return " ".join(i.text for i in example.original)


def test_old_english_example_converts_but_keeps_its_attribution(
    parser: BTEntryParser,
) -> None:
    (example,) = examples(
        parser,
        page('<p class="original">Nó ic éow sweord. Exon. Th. 120, 21 ; Gú. 275.</p>'),
    )
    assert text(example) == "Nō ic ēow sweord. Exon. Th. 120, 21 ; Gú. 275."


def test_icelandic_example_stays_unconverted(parser: BTEntryParser) -> None:
    original = "(Cf. Icel. Þú hefir mjök stungizk til þessa máls.)"
    (example,) = examples(parser, page(f'<p class="original">{original}</p>'))
    assert text(example) == original


def test_middle_english_attribution_stays_unconverted(parser: BTEntryParser) -> None:
    original = "Þatt wǽre modiȝnesse. Orm. 2718."
    (example,) = examples(parser, page(f'<p class="original">{original}</p>'))
    assert text(example) == original


def test_unattributed_example_converts(parser: BTEntryParser) -> None:
    (example,) = examples(parser, page("Gif hwá"))
    assert text(example) == "Gif hwā"


def test_bracketed_label_converts_outside_the_brackets(parser: BTEntryParser) -> None:
    original = "Bring hám. [Cf. Icel. heim-bringa] :-- Ne hí ne béoþ"
    (example,) = examples(parser, page(f'<p class="original">{original}</p>'))
    assert text(example) == "Bring hām. [Cf. Icel. heim-bringa] :-- Ne hī ne bēoþ"


def test_loose_text_follows_the_same_rule(parser: BTEntryParser) -> None:
    (example,) = examples(parser, page(loose="Cf. Icel. mál"))
    assert text(example) == "Cf. Icel. mál"


def test_oen_example_is_always_converted(parser: BTEntryParser) -> None:
    original = "Þatt wǽre. Orm. 2718."
    (example,) = examples(
        parser, page(f'<p class="original" lang="oen">{original}</p>')
    )
    assert text(example) == "Þatt wǣre. Orm. 2718."


def test_without_the_services_every_untagged_example_converts() -> None:
    original = "(Cf. Icel. Þú hefir máls.)"
    (example,) = examples(BTEntryParser(), page(f'<p class="original">{original}</p>'))
    assert text(example) == "(Cf. Icel. Þū hefir māls.)"


def test_to_macrons_except_keeps_spans() -> None:
    converter = OEOrthography()
    source = "Hé. Gú. 2"
    assert converter.to_macrons_except(source, [(4, 7)]) == "Hē. Gú. 2"
