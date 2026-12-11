"""Tests that the entry parser spells Old English with macrons, and only that."""

from __future__ import annotations

from boslexicon.models.bt_entry import BTEntry, BTEntryRef, BTInline, BTSense
from boslexicon.services.bt_parser import BTEntryParser

#: A small hand-written page. Every acute in it is either Old English (and
#: must become a macron) or not (and must stay). The comments say which.
PAGE = """<!doctype html><html><body>
<h1 class="btd--entry-headword">án-lípig</h1>
<ul class="btd--entry-word-categories"><li><strong>adjective</strong></li></ul>
<section class="btd--entry-grammar-box"><div class="btd--entry-section-title">
Grammar</div><section class="btd--entry-grammar btd--old-english" lang="oen"
><span class="base">án-lípig,
</span><span class="variant" data-full="ánlýpig">-lýpig</span>; adj.
[án one; hlíp, hlýp]</section></section>
<div class="btd--two-columns-md-gap">
<section class="btd--entry-etymology"><div class="btd--entry-section-title">
Etymology</div><div class="btd--entry-etymology-item">
<span class="btd--entry-etymology-source">Goth.</span>
<span class="cognate">áinlif</span> from án one</div></section>
<section class="btd--entry-derived-forms"><span class="btd--entry-derived-form"
>ge-búan</span></section>
<section class="btd--entry-linked"><div class="btd--entry-section-title">
Linked entries</div>v. <a href="/700">ag-lǽca</a>, <a href="/1888">eá-lípig</a>
</section>
</div>
<section class="btd--entry-body"><div>
<section class="btd--entry-sense" data-num="I."><div class="btd--entry-definition">
<span class="equivalent lang-eng">solitary at the café</span>; the word bútan,
<span class="citation">sócn</span>
<section class="btd--entry-linked">(v. <a href="/9">sár</a>)</section>
<section class="btd--entry-etymology">[ R. Glouc. ók : Dut. eek]</section>
<ul class="btd--entry-sense-references">And gýn sóðre</ul>
</div><ul class="btd--entry-sense-examples">
<li class="btd--entry-sense-example">
<p class="original btd--old-english" lang="oen">Se ðá <span class="citation"
>ánlýpig</span> eáde, <b>steáp</b> [MS. ánlýpi]</p>
<p class="translation lang-eng" lang="eng">the café man, eá</p>
<ul class="btd--entry-sense-references"><li class="btd--entry-sense-reference"
>Gú. 641</li></ul></li>
<li class="btd--entry-sense-example">Gif hwá <span class="citation">synderlíce</span>
</li></ul></section></div></section>
</body></html>"""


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


def test_example_without_a_language_converts_only_its_oe_spans() -> None:
    example = first_sense().examples[1]
    assert example.original_lang is None
    assert [(i.text, i.kind) for i in example.original] == [
        ("Gif hwá", "plain"),
        ("synderlīce", "citation"),
    ]
