"""Macron-converted entries still match, rank and underline a row's own text."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.style import Style

from boslexicon.cli.review_app.entry_pane import render_entry
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_ranker import EntryRanker
from boslexicon.services.folding import (
    fold_headword,
    fold_headword_ascii,
    fold_text,
    word_forms,
)
from boslexicon.services.sense_match import SenseMatch, SenseMatcher

if TYPE_CHECKING:
    from rich.text import Text

    from boslexicon.models.bt_entry import BTEntry

FIXTURES = Path(__file__).resolve().parents[1] / "bt" / "fixtures"

#: Acute spelling on the left, the macron spelling the parser now stores on
#: the right.
SPELLINGS = [
    ("án-lípig", "ān-līpig"),
    ("eáde", "ēade"),
    ("Deáðe", "Dēaðe"),
    ("seó", "sēo"),
    ("hió", "hīo"),
    ("ié", "īe"),
    ("ag-lǽca", "ag-lǣca"),
]


def _parse(name: str) -> BTEntry:
    document = (FIXTURES / f"{name}.html").read_text(encoding="utf-8")
    return BTEntryParser().parse(document, name[:6])


def _underlined(text: Text) -> list[str]:
    found = []
    for span in text.spans:
        style = span.style
        if isinstance(style, str):
            style = Style.parse(style)
        if style.underline:
            found.append(text.plain[span.start : span.end])
    return found


def test_every_fold_ignores_the_acute_or_macron_spelling() -> None:
    for acute, macron in SPELLINGS:
        assert fold_text(acute) == fold_text(macron)
        assert fold_headword(acute) == fold_headword(macron)
        assert fold_headword_ascii(acute) == fold_headword_ascii(macron)
        assert word_forms(acute) == word_forms(macron)


def test_a_macron_row_matches_an_entry_converted_by_the_parser() -> None:
    entry = _parse("048274")
    first = entry.senses[1].examples[0].original
    assert "Dēaðe gehende" in " ".join(i.text for i in first)
    in_macrons = SenseMatcher().match(entry, ["dēaðe", "gehende"])
    in_acutes = SenseMatcher().match(entry, ["deáðe", "gehende"])
    assert in_macrons.path == (1,)
    assert in_macrons.absent == ()
    assert (in_macrons.path, in_macrons.absent) == (in_acutes.path, in_acutes.absent)


def test_the_row_headword_with_a_short_vowel_underlines_the_converted_grammar() -> None:
    entry = BTEntryParser().parse(
        (FIXTURES / "oe_orthography.html").read_text(encoding="utf-8"), "000001"
    )
    assert entry.headword == "ān-līpig"
    match = SenseMatch(path=None, present=("ān-lipig", "ānlȳpig"), absent=())
    underlined = _underlined(render_entry(entry, match))
    # <B>ān-lipig</B> in the row; the entry's grammar line spells ān-līpig.
    assert "ān-līpig" in underlined


def test_the_ranker_scores_a_row_the_same_in_either_spelling() -> None:
    entry = _parse("048274")
    in_macrons = "gehende@<B>ge-hende</B> Dēaðe gehende <I>in articulo mortis</I>"
    in_acutes = "gehende@<B>ge-hende</B> Deáðe gehende <I>in articulo mortis</I>"
    macron_score = EntryRanker().rank([entry], in_macrons)[0].score
    assert macron_score == EntryRanker().rank([entry], in_acutes)[0].score
    # The converted entry's own words still count: without "Dēaðe" the row
    # shares fewer of them.
    without = "gehende@<B>ge-hende</B> gehende <I>in articulo mortis</I>"
    assert EntryRanker().rank([entry], without)[0].score < macron_score
