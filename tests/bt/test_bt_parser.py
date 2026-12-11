"""Tests for the Bosworth-Toller entry page parser."""

from pathlib import Path

import pytest

from boslexicon.models.bt_entry import (
    BTEntry,
    BTEntryRef,
    BTEtymology,
    BTExample,
    BTInline,
    BTLink,
    BTSense,
    BTVariant,
    BTWordCategory,
)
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


def entry_page(body_html: str) -> str:
    """Build a minimal valid entry page around `body_html`."""
    return (
        "<html><body>"
        '<h1 class="btd--entry-headword">test</h1>'
        '<ul class="btd--entry-word-categories"></ul>'
        f'<section class="btd--entry-body"><div>{body_html}</div></section>'
        "</body></html>"
    )


def parse_body(body_html: str) -> BTEntry:
    """Parse a minimal page holding `body_html`."""
    return BTEntryParser().parse(entry_page(body_html), "000001")


def joined(inlines: list[BTInline]) -> str:
    """Join inline texts with single spaces."""
    return " ".join(i.text for i in inlines)


def count_senses(senses: list[BTSense]) -> int:
    """Count senses recursively."""
    return sum(1 + count_senses(s.children) for s in senses)


def max_depth(senses: list[BTSense]) -> int:
    """Return the deepest nesting level (1 for a flat list)."""
    return max((1 + max_depth(s.children) for s in senses), default=0)


def labels(senses: list[BTSense]) -> list[str]:
    """Collect labels in document order, depth first."""
    out: list[str] = []
    for s in senses:
        out.append(s.label)
        out.extend(labels(s.children))
    return out


def all_examples(senses: list[BTSense]) -> list[BTExample]:
    """Collect every example in the tree."""
    out: list[BTExample] = []
    for s in senses:
        out.extend(s.examples)
        out.extend(all_examples(s.children))
    return out


def all_definitions(senses: list[BTSense]) -> list[list[BTInline]]:
    """Collect every definition in the tree."""
    out: list[list[BTInline]] = []
    for s in senses:
        out.append(s.definition)
        out.extend(all_definitions(s.children))
    return out


def test_flat_senses_000465() -> None:
    senses = parse("000465").senses
    assert len(senses) == 1
    assert senses[0].definition[0].text.startswith("One who goes or follows after")
    assert len(senses[0].examples) == 3
    assert senses[0].examples[1].references == ["Ælfc. Gr. 47; Som. 48, 32"]


def test_bare_text_variants_048274() -> None:
    entry = parse("048274")
    senses = entry.senses
    assert [s.label for s in senses] == ["I.", "II.", "III."]
    assert senses[0].definition[0].text == "local"
    assert entry.preface == "Add:"
    assert senses[0].examples[0].references == ["Hml. Th. ii. 506, 26."]
    assert senses[1].examples[0].translation == "in articulo mortis"
    assert senses[1].examples[1].references == ["Ll. Th. i. 374, 17 : Wlfst. 75, 8."]


def test_entry_level_content_becomes_unlabelled_sense_039903() -> None:
    senses = parse("039903").senses
    assert [s.label for s in senses][:1] == [""]
    assert senses[0].definition == []
    examples = all_examples(senses[:1])
    bare = [e for e in examples if e.original_lang is None and e.original]
    assert any(joined(e.original) == "Þǽr nǽron ǽr búton" for e in bare)


def test_translation_only_example_with_references() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">def'
        '<ul class="btd--entry-sense-examples">'
        '<li class="btd--entry-sense-example">Cf. '
        '<p class="translation lang-lat" lang="lat">Si fur</p> '
        '<ul class="btd--entry-sense-references">'
        '<li class="btd--entry-sense-reference">L. Ath. iii. 6</li>;'
        '<li class="btd--entry-sense-reference"> Th. i. 218, 30.</li></ul>'
        "</li></ul></section>"
    )
    example = parse_body(body).senses[0].examples[0]
    assert example.original[0].text == "Cf."
    assert example.translation == "Si fur"
    assert example.references == ["L. Ath. iii. 6", "Th. i. 218, 30."]


def test_several_definition_divs_with_loose_text() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="II.">'
        '[breóst <div class="btd--entry-definition">'
        '<span class="equivalent lang-eng">the heart, mind</span>,</div> '
        'gehygd <div class="btd--entry-definition">thought</div>] '
        '<div class="btd--entry-definition">cogitatio</div></section>'
    )
    definition = parse_body(body).senses[0].definition
    text = joined(definition)
    positions = [
        text.index(w)
        for w in ("breóst", "the heart, mind", "gehygd", "thought", "cogitatio")
    ]
    assert positions == sorted(positions)
    assert any(i.kind == "equivalent" for i in definition)


def test_unknown_element_is_kept_and_warned() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">'
        '<div class="btd--entry-definition">'
        '<blink class="btd--new">odd</blink></div></section>'
    )
    entry = parse_body(body)
    assert "odd" in joined(entry.senses[0].definition)
    assert len(entry.warnings) == 1
    assert "blink" in entry.warnings[0]
    assert "btd--new" in entry.warnings[0]


def test_oe_originals_use_macrons_048274() -> None:
    examples = all_examples(parse("048274").senses)
    oe = [e for e in examples if e.original_lang == "oen"]
    originals = " ".join(joined(e.original) for e in oe)
    assert "hālig" in originals
    assert not any(ch in originals for ch in "áéíóúýǽ")
    translations = " ".join(e.translation or "" for e in examples)
    assert not any(ch in translations for ch in "āēīōūȳǣ")


def test_irregular_labels_026847() -> None:
    senses = parse("026847").senses
    assert labels(senses) == ["I.", "II.", "¶."]
    assert [c.label for c in senses[1].children] == ["¶."]


def test_deep_tree_054891() -> None:
    senses = parse("054891").senses
    assert count_senses(senses) == 40
    assert max_depth(senses) >= 2


def test_citation_and_equivalent_spans_000465() -> None:
    senses = parse("000465").senses
    definitions = all_definitions(senses)
    assert any(i.kind == "equivalent" for d in definitions for i in d)
    examples = all_examples(senses)
    assert any(i.kind == "citation" for e in examples for i in e.original)


def test_grammar_and_wright_000465() -> None:
    entry = parse("000465")
    assert entry.grammar is not None
    assert entry.grammar.variants == [BTVariant(text="an", full="æftergengan")]
    assert "genga goer" in entry.grammar.text
    assert entry.wright == [BTLink(name="§567;", url="/000465#wright-pp318")]


def test_no_grammar_is_none() -> None:
    entry = parse("051647")
    assert entry.grammar is None
    assert entry.wright == []


def test_plain_etymology_055718() -> None:
    assert parse("055718").etymology == BTEtymology(text="[From Latin.]", items=[])


def test_structured_etymology_026847() -> None:
    etymology = parse("026847").etymology
    assert etymology is not None
    assert len(etymology.items) == 2
    assert all(item.sources for item in etymology.items)
    assert any(item.forms for item in etymology.items)
    assert etymology.text.startswith("[O. Frs.")
    # the three Middle English items sit in sense I., after its examples
    embedded = parse("026847").senses[0].trailing
    assert [i.kind for i in embedded] == ["etymology"]


def test_no_etymology_is_none_000465() -> None:
    assert parse("000465").etymology is None


def test_derived_forms_011037() -> None:
    assert parse("011037").derived_forms == ["here-flȳma"]


def test_linked_entries_026847_and_000465() -> None:
    byrd = parse("026847")
    assert byrd.linked == [BTEntryRef(entry_id="005586", headword="byrd-scype")]
    genga = parse("000465")
    assert genga.linked == [BTEntryRef(entry_id="049045", headword="-genga")]
    assert byrd.similar == []
    assert genga.similar == []


def test_similar_entries_051655() -> None:
    entry = parse("051655")
    assert entry.similar == [BTEntryRef(entry_id="018439", headword="healsed")]
    assert entry.linked == []


def test_linked_only_body_has_no_senses_and_no_warnings() -> None:
    entry = parse("linked_only")
    assert entry.similar == [
        BTEntryRef(entry_id="057770", headword="scip-āc"),
        BTEntryRef(entry_id="001171", headword="ag-"),
    ]
    assert entry.linked == []
    assert entry.senses == []
    assert entry.preface is None
    assert entry.warnings == []


def test_links_information_navigation_000465() -> None:
    entry = parse("000465")
    assert [link.name for link in entry.dictionary_links] == [
        "oed",
        "ned",
        "med",
        "doe",
        "doec",
        "pie",
    ]
    assert entry.information is not None
    assert (entry.information.citation or "").startswith("Bosworth, Joseph.")
    assert entry.information.checked == "1"
    assert entry.information.scanned_page == "/images-dictionary/bt_b0011.jpg"
    assert entry.previous == BTEntryRef(entry_id="000464", headword=None)
    assert entry.next == BTEntryRef(entry_id="000466", headword=None)


def test_navigation_048274() -> None:
    entry = parse("048274")
    assert entry.previous == BTEntryRef(entry_id="048273", headword=None)
    assert entry.next == BTEntryRef(entry_id="048275", headword=None)


def test_regions_none_when_missing_053802() -> None:
    entry = parse("053802")
    assert entry.regions is None


def test_regions_present_000465() -> None:
    regions = parse("000465").regions
    assert regions is not None
    assert regions.preview
    assert regions.examples
    assert regions.search


def test_nested_boxes_and_inline_references_are_inline_kinds() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">'
        'text <section class="btd--entry-grammar-box">'
        '<div class="btd--entry-section-title">Grammar</div>'
        '<section class="btd--entry-grammar">cyrran, to turn</section></section>'
        '<section class="btd--entry-linked">cf. mund-byrd</section>'
        '<ul class="btd--entry-sense-references">'
        '<li class="btd--entry-sense-reference">Bd. 4, 22.</li></ul>'
        '<div class="btd--entry-definition">a<span class="citation"></span>b</div>'
        "</section>"
        '<li class="btd--entry-sense-example">loose example</li>'
    )
    entry = parse_body(body)
    kinds = {i.kind: i.text for i in entry.senses[-1].definition}
    assert kinds["grammar"] == "cyrran, to turn"
    assert kinds["linked"] == "cf. mund-byrd"
    assert kinds["reference"] == "Bd. 4, 22."
    assert entry.grammar is None
    assert entry.linked == []
    assert entry.warnings == []
    assert entry.senses[0].label == ""
    assert joined(entry.senses[0].examples[0].original) == "loose example"


def test_loose_text_in_reference_list_continues_the_reference() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">def'
        '<ul class="btd--entry-sense-examples">'
        '<li class="btd--entry-sense-example">'
        '<p class="original">x</p>'
        '<ul class="btd--entry-sense-references">'
        '<li class="btd--entry-sense-reference">Ors. 1, 1</li>; '
        '<li class="btd--entry-sense-reference">Bos. 21,</li> 8-15.</ul>'
        "</li></ul></section>"
    )
    refs = parse_body(body).senses[0].examples[0].references
    assert refs == ["Ors. 1, 1", "Bos. 21, 8-15."]


def test_loose_text_between_examples_is_kept_as_an_example() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">def'
        '<ul class="btd--entry-sense-examples">¶ Associated with :'
        '<li class="btd--entry-sense-example"><p class="original">x</p></li>'
        ", and then "
        '<li class="btd--entry-sense-example"><p class="original">y</p></li>'
        "</ul></section>"
    )
    examples = parse_body(body).senses[0].examples
    assert [joined(e.original) for e in examples] == [
        "¶ Associated with :",
        "x",
        ", and then",
        "y",
    ]


def test_unknown_section_beside_the_body_is_warned() -> None:
    document = entry_page("").replace(
        "</div></section>",
        '</div><div class="btd--two-columns-md-gap">'
        '<section class="btd--entry-usage">USAGE</section></div></section>',
    )
    entry = BTEntryParser().parse(document, "000001")
    assert entry.warnings == ["section.btd--entry-usage"]


@pytest.mark.parametrize(
    "example",
    [
        '<p class="original">x</p><p class="translation">a<blink>b</blink></p>',
        '<p class="original">x</p><ul class="btd--entry-sense-references">'
        '<li class="btd--entry-sense-reference">R<blink>b</blink></li></ul>',
        '<p class="original">x</p><ul class="btd--entry-sense-references">'
        "<blink>b</blink></ul>",
    ],
)
def test_unknown_element_in_example_parts_is_warned(example: str) -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">d'
        '<ul class="btd--entry-sense-examples">'
        f'<li class="btd--entry-sense-example">{example}</li></ul></section>'
    )
    assert any("blink" in w for w in parse_body(body).warnings)


def test_unknown_element_in_an_embedded_box_is_warned() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">d'
        '<section class="btd--entry-linked">cf. <blink>x</blink></section>'
        "</section>"
    )
    assert any("blink" in w for w in parse_body(body).warnings)


def test_bad_js_escape_in_the_payload_means_no_regions() -> None:
    document = (
        '<html><body><li class="btd--entry-sense-example">e</li>'
        '<script>window.__NUXT__=({body:"a\\x41",search:"s"});</script>'
        "</body></html>"
    )
    assert BTEntryParser().regions(document) is None


def test_entry_level_examples_keep_page_order() -> None:
    body = (
        '<li class="btd--entry-sense-example">first</li>'
        '<ul class="btd--entry-sense-examples">'
        '<li class="btd--entry-sense-example">second</li></ul>'
        '<li class="btd--entry-sense-example">third</li>'
    )
    examples = parse_body(body).senses[0].examples
    assert [joined(e.original) for e in examples] == ["first", "second", "third"]


def test_ignored_classes_are_kept_as_text_without_a_warning() -> None:
    body = (
        '<section class="btd--entry-sense" data-num="I.">'
        '<div class="btd--entry-definition">a'
        '<span class="btd--add-comma">b</span></div></section>'
    )
    entry = parse_body(body)
    assert "b" in joined(entry.senses[0].definition)
    assert entry.warnings == []
