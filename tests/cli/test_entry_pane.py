"""
Tests for :mod:`boslexicon.cli.review_app.entry_pane`.

Entries come from the saved site fixtures or are built in memory; no test
touches the network or the data files.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from rich.style import Style

from boslexicon.cli.review_app.entry_pane import (
    INLINE_STYLES,
    render_entry,
    render_no_entry,
)
from boslexicon.models.bt_entry import (
    BTEntry,
    BTEtymology,
    BTExample,
    BTInline,
    BTSense,
)
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_provider import PROBLEMS
from boslexicon.services.sense_match import SenseMatch, SenseMatcher

if TYPE_CHECKING:
    from rich.text import Text

FIXTURES = Path(__file__).parent.parent / "bt" / "fixtures"


def _parse(entry_id: str) -> BTEntry:
    document = (FIXTURES / f"{entry_id}.html").read_text(encoding="utf-8")
    return BTEntryParser().parse(document, entry_id)


def _underlined(text: Text) -> list[str]:
    """Return the plain text of every underlined span."""
    found = []
    for span in text.spans:
        style = span.style
        if isinstance(style, str):
            style = Style.parse(style)
        if style.underline:
            found.append(text.plain[span.start : span.end])
    return found


@pytest.fixture
def gehende() -> BTEntry:
    return _parse("048274")


def test_matched_sense_is_expanded_and_others_collapsed(gehende):
    match = SenseMatch(path=(1,), present=("gehende",), absent=())
    plain = render_entry(gehende, match).plain
    assert "Dēaðe gehende" in plain
    assert "in articulo mortis" in plain
    assert "Ll. Th. i. 374, 17" in plain
    assert "▶ II." in plain
    assert "I. local (6 examples)" in plain
    assert "Hē becōm tō ānre birig" not in plain
    assert "III. marking kinship, association, &c. (1 example)" in plain


def test_expanded_shows_every_sense(gehende):
    match = SenseMatch(path=(1,), present=(), absent=())
    plain = render_entry(gehende, match, expanded=True).plain
    assert "Hē becōm tō ānre birig" in plain
    assert "Dēaðe gehende" in plain
    assert "gehendor ðurh cȳððe" in plain
    assert "(6 examples)" not in plain


def test_absent_words_banner(gehende):
    match = SenseMatcher().match(gehende, ["sȳ", "þonne"])
    assert match.absent == ("þonne",)
    plain = render_entry(gehende, match).plain
    assert "þonne: absent" in plain
    assert "sȳ: found" in plain
    assert "sȳ: absent" not in plain


def test_absent_banner_lists_unmatched_query_with_its_words(gehende):
    match = SenseMatch(path=None, present=(), absent=("sȳ", "þonne"))
    plain = render_entry(gehende, match).plain
    assert "sȳ: absent" in plain
    assert "þonne: absent" in plain
    assert "▶" not in plain


def _bracketed_entry() -> BTEntry:
    return BTEntry(
        entry_id="000001",
        headword="ān-līpig",
        senses=[BTSense(label="I.", definition=[BTInline(text="single")])],
        etymology=BTEtymology(text="Orm. ainlepi; A.R. onlepi, elpi"),
    )


def test_etymology_match_adds_to_the_no_sense_banner():
    match = SenseMatch(
        path=None,
        present=(),
        absent=("munecas",),
        etymology=("Orm", "ainlepi"),
    )
    plain = render_entry(_bracketed_entry(), match).plain
    assert "bracketed passage found in the etymology" in plain
    # The reviewer still sees that no sense holds the query words.
    assert "no sense holds a query word" in plain
    assert "munecas: absent" in plain


def test_etymology_match_underlines_the_passage_words_in_the_etymology():
    match = SenseMatch(
        path=None,
        present=(),
        absent=("munecas",),
        etymology=("Orm", "ainlepi"),
    )
    assert _underlined(render_entry(_bracketed_entry(), match)) == ["Orm", "ainlepi"]


def test_without_an_etymology_match_the_banner_is_unchanged():
    match = SenseMatch(path=None, present=(), absent=("munecas",))
    plain = render_entry(_bracketed_entry(), match).plain
    assert "no sense holds a query word" in plain
    assert "bracketed passage" not in plain


def test_query_words_are_underlined_across_acute_and_macron(gehende):
    match = SenseMatcher().match(gehende, ["sȳ"])
    assert match.path == (1,)
    text = render_entry(gehende, match)
    assert "sȳ" in _underlined(text)
    assert "swȳðe" not in _underlined(text)


def test_query_word_inside_a_longer_word_is_not_underlined():
    entry = BTEntry(
        entry_id="000001",
        headword="gesyne",
        senses=[
            BTSense(
                label="I.",
                definition=[BTInline(text="visible, gesyne sy sý")],
            )
        ],
    )
    match = SenseMatch(path=(0,), present=("sȳ",), absent=())
    text = render_entry(entry, match)
    plain = text.plain
    assert _underlined(text) == ["sy", "sý"]
    assert plain.count("gesyne") == 2


def test_labels_are_verbatim():
    entry = _parse("026847")
    match = SenseMatch(path=(0,), present=(), absent=())
    lines = render_entry(entry, match).plain.splitlines()
    # Each label leads its own line (after the marker), so "I." is not
    # satisfied by the "I." inside "II.".
    for label in ("I.", "II.", "¶."):
        assert any(line.lstrip(" ▶").startswith(f"{label} ") for line in lines), label


def test_header_shows_headword_chips_and_brackets_stay_literal():
    entry = _parse("026847")
    plain = render_entry(entry, SenseMatch((0,), (), ())).plain
    assert plain.splitlines()[0] == "scipe [noun · masculine]"


def test_markup_like_brackets_in_page_text_stay_literal():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[
            BTSense(label="I.", definition=[BTInline(text="[bold]not bold[/bold]")])
        ],
    )
    text = render_entry(entry, SenseMatch((0,), (), ()))
    assert "[bold]not bold[/bold]" in text.plain


def test_inline_kinds_are_styled_apart():
    entry = _parse("026847")
    text = render_entry(entry, SenseMatch((0,), (), ()), expanded=True)
    by_text = {
        text.plain[s.start : s.end]: str(s.style)
        for s in text.spans
        if text.plain[s.start : s.end] in ("pay", "Scipe")
    }
    assert by_text["pay"] != by_text["Scipe"]


#: The style each inline kind must render with, written out so a changed
#: style table fails here.
PINNED_STYLES = {
    "plain": "",
    "equivalent": "green",
    "cognate": "magenta",
    "citation": "cyan",
    "grammar": "yellow",
    "etymology": "italic yellow",
    "linked": "blue",
    "reference": "dim",
}


def test_the_pinned_styles_cover_every_kind():
    assert set(PINNED_STYLES) == set(INLINE_STYLES)


@pytest.mark.parametrize("kind", sorted(PINNED_STYLES))
def test_each_inline_kind_carries_its_pinned_style(kind):
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[BTSense(label="I.", definition=[BTInline(text="word", kind=kind)])],
    )
    text = render_entry(entry, SenseMatch((0,), (), ()))
    styles = [str(s.style) for s in text.spans if text.plain[s.start : s.end] == "word"]
    assert styles == ([PINNED_STYLES[kind]] if PINNED_STYLES[kind] else [])


def test_no_banner_when_every_query_word_is_found(gehende):
    match = SenseMatch(path=(1,), present=("gehende",), absent=())
    plain = render_entry(gehende, match).plain
    assert ": found" not in plain
    assert ": absent" not in plain
    assert "no sense holds" not in plain


def test_an_entry_with_no_senses_shows_only_the_header():
    entry = BTEntry(entry_id="000001", headword="ác")
    plain = render_entry(entry, SenseMatch(None, (), ())).plain
    assert plain.splitlines() == ["ác", "no sense holds a query word"]


def test_an_example_without_a_language_tag_has_no_tag():
    match = SenseMatch(path=(0,), present=(), absent=())
    lines = render_entry(_one_sense(lang=None), match).plain.splitlines()
    assert "    gód dǽd" in lines


def test_child_sense_shows_ancestors_collapsed():
    child = BTSense(label="a.", definition=[BTInline(text="inner")])
    entry = BTEntry(
        entry_id="000002",
        headword="x",
        senses=[
            BTSense(label="I.", definition=[BTInline(text="outer")], children=[child])
        ],
    )
    plain = render_entry(entry, SenseMatch((0, 0), (), ())).plain
    assert "  I. outer" in plain
    assert "\n  ▶ a. inner" in plain


@pytest.mark.parametrize(
    ("problem", "needle"),
    [
        ("no entry recorded", "F5"),
        ("page not cached", "not cached"),
        ("unreadable page", "could not be read"),
        ("lookup failed", "failed"),
        ("no entry found", "no entry"),
    ],
)
def test_no_entry_messages(problem, needle):
    assert needle in render_no_entry(problem).plain


def test_no_entry_recorded_offers_f5_and_link_entries():
    plain = render_no_entry("no entry recorded").plain
    assert "Press F5 to look it up" in plain
    assert "boslexicon reconcile link-entries FLAG" in plain
    assert "set the look-up key" not in plain


def test_no_entry_messages_are_distinct_and_unknown_does_not_raise():
    messages = {render_no_entry(problem).plain for problem in PROBLEMS}
    assert len(messages) == len(PROBLEMS)
    assert "something else" in render_no_entry("something else").plain


def _one_sense(*, preface: str | None = None, lang: str | None = None) -> BTEntry:
    return BTEntry(
        entry_id="000001",
        headword="dǽd",
        preface=preface,
        senses=[
            BTSense(
                label="I.",
                definition=[BTInline(text="a deed", kind="plain")],
                examples=[
                    BTExample(
                        original=[BTInline(text="gód dǽd", kind="plain")],
                        original_lang=lang,
                    )
                ],
            )
        ],
    )


def test_the_old_english_language_tag_reads_oe():
    match = SenseMatch(path=(0,), present=(), absent=())
    plain = render_entry(_one_sense(lang="oen"), match).plain
    assert "OE gód dǽd" in plain
    assert "oen" not in plain


def test_an_unknown_language_tag_is_shown_as_it_is():
    match = SenseMatch(path=(0,), present=(), absent=())
    assert "lat gód dǽd" in render_entry(_one_sense(lang="lat"), match).plain


def test_the_preface_is_labelled_as_a_supplement_note():
    match = SenseMatch(path=(0,), present=(), absent=())
    plain = render_entry(_one_sense(preface="Add:"), match).plain
    assert "Supplement: Add:" in plain.splitlines()


def test_a_match_path_off_the_sense_tree_is_reported():
    match = SenseMatch(path=(5,), present=("dǽd",), absent=())
    plain = render_entry(_one_sense(), match).plain
    assert "matched sense is not on this page" in plain


def test_a_decomposed_word_is_underlined_whole():
    entry = _one_sense()
    nfd = unicodedata.normalize("NFD", "gód dǽd")
    entry.senses[0].examples[0].original[0] = BTInline(text=nfd, kind="plain")
    match = SenseMatch(path=(0,), present=("dǽd",), absent=())
    assert unicodedata.normalize("NFD", "dǽd") in _underlined(
        render_entry(entry, match)
    )


def test_no_space_is_added_after_an_opening_bracket():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[
            BTSense(
                label="I.",
                definition=[
                    BTInline(text="a thing ("),
                    BTInline(text="hand", kind="equivalent"),
                    BTInline(text=") or ["),
                    BTInline(text="foot", kind="equivalent"),
                    BTInline(text="]"),
                ],
            )
        ],
    )
    plain = render_entry(entry, SenseMatch((0,), (), ())).plain
    assert "a thing (hand) or [foot]" in plain


def test_an_empty_inline_run_does_not_glue_its_neighbours():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[
            BTSense(
                label="I.",
                definition=[
                    BTInline(text="alpha"),
                    BTInline(text=""),
                    BTInline(text="beta"),
                ],
            )
        ],
    )
    plain = render_entry(entry, SenseMatch((0,), (), ())).plain
    assert "alpha beta" in plain


def test_a_hyphenated_query_word_is_underlined_whole():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[BTSense(label="I.", definition=[BTInline(text="an ān-līpig man")])],
    )
    match = SenseMatch(path=(0,), present=("ān-līpig",), absent=())
    assert _underlined(render_entry(entry, match)) == ["ān-līpig"]


def test_a_part_of_a_hyphenated_word_is_underlined_alone():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[BTSense(label="I.", definition=[BTInline(text="ge-hende near")])],
    )
    match = SenseMatch(path=(0,), present=("hende",), absent=())
    assert _underlined(render_entry(entry, match)) == ["hende"]


def test_matcher_and_pane_agree_on_hyphenated_words():
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        senses=[BTSense(label="I.", definition=[BTInline(text="ān-līpig, ge-hende")])],
    )
    match = SenseMatcher().match(entry, ["ān-līpig", "hende", "gehende"])
    assert match.present == ("ān-līpig", "hende")
    assert _underlined(render_entry(entry, match)) == ["ān-līpig", "hende"]
