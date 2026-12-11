"""Tests for ranking candidate entries by overlap with a raw line."""

from __future__ import annotations

from boslexicon.models.bt_entry import (
    BTEntry,
    BTEntryRef,
    BTEtymology,
    BTExample,
    BTGrammar,
    BTInline,
    BTSense,
)
from boslexicon.services.entry_ranker import EntryRanker

#: An anlipig-shaped raw line: tags, a sense example, and a bracketed
#: etymology holding the flag.
ROW = (
    "anlipig@<B>ān-līpig</B> (ǣn-). <I>Add: Single;</I> singulus:--ǣnlīpige "
    "men <I>singuli homines,</I> Ælfc. Gr. 284, 5. "
    "[<I>Orm.</I> [UNCERTAIN]ainlepi; : <I>A.R.</I> onlepi, elpi: "
    "<I>Laym.</I> anlæpi, ælpi]"
)


def _plain() -> BTEntry:
    """A Bosworth entry whose text mostly does not occur in the row."""
    return BTEntry(
        entry_id="001897",
        headword="ān-līpig",
        senses=[
            BTSense(
                label="I.",
                definition=[
                    BTInline(
                        text="single, sole, solitary, private, particular, "
                        "separate, apart, lonely, unique, individual"
                    )
                ],
            )
        ],
    )


def _addendum() -> BTEntry:
    """A Toller addendum whose text is nearly verbatim in the row."""
    return BTEntry(
        entry_id="038770",
        headword="ān-līpig",
        preface="Add: Single; singulus",
        senses=[
            BTSense(
                label="I.",
                examples=[
                    BTExample(
                        original=[BTInline(text="ǣnlīpige men")],
                        translation="singuli homines",
                        references=["Ælfc. Gr. 284, 5"],
                    )
                ],
            )
        ],
        etymology=BTEtymology(
            text="Orm. ainlepi; A.R. onlepi, elpi: Laym. anlæpi, ælpi"
        ),
    )


def _ids(ranked) -> list[str]:
    return [candidate.entry_id for candidate in ranked]


def test_addendum_nearly_verbatim_in_the_row_ranks_first() -> None:
    ranked = EntryRanker().rank([_plain(), _addendum()], ROW)
    assert _ids(ranked) == ["038770", "001897"]
    assert ranked[0].score > 0.9
    assert ranked[1].score < 0.5


def test_ties_keep_the_original_order() -> None:
    first = BTEntry(entry_id="000001", headword="ān-līpig")
    second = BTEntry(entry_id="000002", headword="ān-līpig")
    ranked = EntryRanker().rank([first, second], ROW)
    assert _ids(ranked) == ["000001", "000002"]
    assert ranked[0].score == ranked[1].score
    assert _ids(EntryRanker().rank([second, first], ROW)) == ["000002", "000001"]


def test_entry_without_text_scores_zero() -> None:
    empty = BTEntry(entry_id="000009", headword="")
    ranked = EntryRanker().rank([empty], ROW)
    assert ranked[0].score == 0.0


def test_navigation_and_metadata_do_not_count() -> None:
    nav_only = BTEntry(
        entry_id="000003",
        headword="x",
        linked=[BTEntryRef(entry_id="038770", headword="singuli homines")],
        similar=[BTEntryRef(entry_id="000001", headword="Single singulus")],
        previous=BTEntryRef(entry_id="000004", headword="ainlepi onlepi"),
        next=BTEntryRef(entry_id="000005", headword="anlæpi ælpi"),
    )
    ranked = EntryRanker().rank([nav_only, _plain()], ROW)
    by_id = {c.entry_id: c.score for c in ranked}
    assert by_id["000003"] == 0.0


def test_text_from_every_text_bearing_field_counts() -> None:
    grammar_only = BTEntry(
        entry_id="000006",
        headword="x",
        grammar=BTGrammar(text="singulus homines"),
    )
    nested = BTEntry(
        entry_id="000007",
        headword="x",
        senses=[
            BTSense(
                label="I.",
                children=[
                    BTSense(
                        label="a.",
                        trailing=[BTInline(text="singulus")],
                    )
                ],
            )
        ],
    )
    etymology_only = BTEntry(
        entry_id="000008",
        headword="x",
        etymology=BTEtymology(text="ainlepi onlepi"),
    )
    preface_only = BTEntry(entry_id="000010", headword="x", preface="Single")
    headword_only = BTEntry(entry_id="000011", headword="singulus")
    ranker = EntryRanker()
    for entry in (grammar_only, nested, etymology_only, preface_only, headword_only):
        assert ranker.rank([entry], ROW)[0].score > 0.0, entry.entry_id


def test_each_candidate_records_its_position_in_the_input() -> None:
    ranked = EntryRanker().rank([_plain(), _addendum()], ROW)
    assert [(c.entry_id, c.index) for c in ranked] == [("038770", 1), ("001897", 0)]


def test_markup_tags_of_the_row_are_not_words() -> None:
    table = BTEntry(entry_id="000012", headword="table")
    row = "x@<TABLE><TR><TD>unrelated</TD></TR></TABLE>"
    assert EntryRanker().rank([table], row)[0].score == 0.0


def test_linked_and_reference_inlines_are_not_entry_text() -> None:
    def entry(kind: str) -> BTEntry:
        return BTEntry(
            entry_id="000001",
            headword="word",
            senses=[
                BTSense(
                    label="I.",
                    definition=[
                        BTInline(text="meaning"),
                        BTInline(text="elsewhere another", kind=kind),
                    ],
                )
            ],
        )

    line = "word@<B>word</B> meaning"
    ranker = EntryRanker()
    (plain,) = ranker.rank([entry("plain")], line)
    (linked,) = ranker.rank([entry("linked")], line)
    (reference,) = ranker.rank([entry("reference")], line)
    assert plain.score < 1.0
    assert linked.score == reference.score == 1.0
