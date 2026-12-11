"""Tests that the entry parser spells Old English with macrons, and only that."""

from __future__ import annotations

from pathlib import Path

from boslexicon.models.bt_entry import BTEntry, BTEntryRef, BTInline, BTSense
from boslexicon.services.bt_parser import BTEntryParser

FIXTURES = Path(__file__).parent / "fixtures"

#: A small hand-written page (``fixtures/oe_orthography.html``). Every acute in
#: it is either Old English (and must become a macron) or not (and must stay).
PAGE = (FIXTURES / "oe_orthography.html").read_text(encoding="utf-8")


def parse() -> BTEntry:
    """Parse the hand-written page."""
    return BTEntryParser().parse(PAGE, "000001")


def first_sense() -> BTSense:
    """Return the page's labelled sense."""
    return next(s for s in parse().senses if s.label == "I.")


def test_headword_is_spelled_with_macrons() -> None:
    assert parse().headword == "ān-līpig"


def test_grammar_converts_outside_the_bracket_only() -> None:
    grammar = parse().grammar
    assert grammar is not None
    assert grammar.text == "ān-līpig, -lȳpig; adj. [án one; hlíp, hlýp]"
    assert [(v.text, v.full) for v in grammar.variants] == [("-lȳpig", "ānlȳpig")]


def test_etymology_keeps_its_acutes() -> None:
    etymology = parse().etymology
    assert etymology is not None
    assert "áinlif from án one" in etymology.text
    assert [item.forms for item in etymology.items] == [["áinlif"]]


def test_derived_forms_and_cross_references_are_converted() -> None:
    entry = parse()
    assert entry.derived_forms == ["ge-būan"]
    assert entry.linked == [
        BTEntryRef(entry_id="000700", headword="ag-lǣca"),
        BTEntryRef(entry_id="001888", headword="ēa-līpig"),
    ]


def test_definition_converts_oe_spans_and_keeps_english() -> None:
    definition = first_sense().definition
    assert BTInline(text="solitary at the café", kind="equivalent") in definition
    assert BTInline(text="sōcn", kind="citation") in definition
    plain = [i.text for i in definition if i.kind == "plain"]
    assert any("bútan" in text for text in plain)
    assert any(i.kind == "linked" and "sār" in i.text for i in definition)


def test_embedded_etymology_and_reference_boxes_keep_their_acutes() -> None:
    boxes = {i.kind: i.text for i in first_sense().definition}
    assert boxes["etymology"] == "[ R. Glouc. ók : Dut. eek]"
    assert boxes["reference"] == "And gýn sóðre"


def test_embedded_grammar_box_converts_outside_its_brackets_only() -> None:
    boxes = {i.kind: i.text for i in first_sense().definition}
    assert boxes["grammar"] == "mīn, āc ; g. āces [ók : áke] ; m."


def test_oe_example_original_is_converted() -> None:
    example = first_sense().examples[0]
    assert example.original_lang == "oen"
    text = " ".join(i.text for i in example.original)
    assert text == "Se ðā ānlȳpig ēade, stēap [MS. ānlȳpi]"
    assert BTInline(text="ānlȳpig", kind="citation") in example.original


def test_example_translation_and_references_keep_their_acutes() -> None:
    example = first_sense().examples[0]
    assert example.translation == "the café man, eá"
    assert example.references == ["Gú. 641"]


def test_example_without_a_language_is_converted_like_an_oen_one() -> None:
    # The site omits the language of some Old English quotations, so a lang-less
    # example is read as Old English. Its translation and references would not be.
    example = first_sense().examples[1]
    assert example.original_lang is None
    assert [(i.text, i.kind) for i in example.original] == [
        ("Gif hwā", "plain"),
        ("synderlīce", "citation"),
    ]


def test_loose_example_text_between_list_items_is_converted() -> None:
    example = first_sense().examples[2]
    assert example.original_lang is None
    assert [i.text for i in example.original] == ["Hē lǣg būtan ānre"]
