"""Tests that the parser reads ``ge`` + acuted vowel with the entry's evidence."""

from __future__ import annotations

from typing import TYPE_CHECKING

from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.ge_prefix_lexicon import GePrefixLexicon

if TYPE_CHECKING:
    from pathlib import Path


def page(headword: str, example: str, extra: str = "") -> str:
    """Build an entry page with one tagged example and optional sidebar."""
    return (
        f'<html><body><h1 class="btd--entry-headword">{headword}</h1>'
        '<section class="btd--entry-body"><div>'
        '<section class="btd--entry-sense" data-num="I.">'
        '<ul class="btd--entry-sense-examples"><li class="btd--entry-sense-example">'
        f'<p class="original" lang="oen">{example}</p></li></ul>'
        f"</section></div></section>{extra}</body></html>"
    )


def example_text(parser: BTEntryParser, document: str) -> str:
    entry = parser.parse(document, "000001")
    return " ".join(i.text for i in entry.senses[0].examples[0].original)


def test_headword_is_evidence_for_its_own_examples() -> None:
    document = page("ge-áhnian", "Hé hit geáhnode")
    assert example_text(BTEntryParser(), document) == "Hē hit geāhnode"


def test_linked_headword_is_evidence() -> None:
    linked = (
        '<section class="btd--entry-linked">'
        '<div class="btd--entry-section-title">Linked entries</div>'
        'v. <a href="/12345">ge-ágnian</a></section>'
    )
    document = page("ágnian", "Hé hit geágnode", linked)
    assert example_text(BTEntryParser(), document) == "Hē hit geāgnode"


def test_data_file_lexicon_is_evidence(tmp_path: Path) -> None:
    data_file = tmp_path / "oe_bt.txt"
    data_file.write_text(
        "geahnian@<B>ge-āhnian,</B> p. ode To own@geahnian\n", encoding="utf-8"
    )
    parser = BTEntryParser(ge_lexicon=GePrefixLexicon(data_file))
    document = page("test", "Hé hit geáhnode on geáre")
    assert example_text(parser, document) == "Hē hit geāhnode on gēare"


def test_without_evidence_ge_is_a_diphthong() -> None:
    document = page("test", "Hé hit geáhnode")
    assert example_text(BTEntryParser(), document) == "Hē hit gēahnode"
