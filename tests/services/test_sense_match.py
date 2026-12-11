"""Tests for picking the sense that matches the query words."""

from __future__ import annotations

from pathlib import Path

from boslexicon.models.bt_entry import (
    BTEntry,
    BTEtymology,
    BTExample,
    BTInline,
    BTSense,
)
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.sense_match import SenseMatch, SenseMatcher

FIXTURE = Path(__file__).parents[1] / "bt" / "fixtures" / "048274.html"


def _entry(*senses: BTSense) -> BTEntry:
    return BTEntry(entry_id="000001", headword="x", senses=list(senses))


def _sense(text: str, **kwargs: object) -> BTSense:
    return BTSense(
        label="I.",
        definition=[BTInline(text=text)],
        **kwargs,  # type: ignore[arg-type]
    )


def test_ge_hende_has_si_but_not_thonne() -> None:
    entry = BTEntryParser().parse(FIXTURE.read_text(encoding="utf-8"), "048274")
    match = SenseMatcher().match(entry, ["þonne", "sȳ"])
    assert match == SenseMatch(path=(1,), present=("sȳ",), absent=("þonne",))


def test_ties_go_to_the_first_sense() -> None:
    entry = _entry(_sense("alpha beta"), _sense("alpha beta"))
    assert SenseMatcher().match(entry, ["alpha", "beta"]).path == (0,)


def test_best_score_beats_page_order() -> None:
    entry = _entry(_sense("alpha"), _sense("alpha beta"))
    assert SenseMatcher().match(entry, ["alpha", "beta"]).path == (1,)


def test_no_sense_scores_gives_none_path() -> None:
    entry = _entry(_sense("alpha"))
    match = SenseMatcher().match(entry, ["zzz"])
    assert match == SenseMatch(path=None, present=(), absent=("zzz",))


def test_words_do_not_match_across_a_word_boundary() -> None:
    entry = _entry(_sense("ge hende"))
    match = SenseMatcher().match(entry, ["gehende"])
    assert match.path is None
    assert match.absent == ("gehende",)


def test_short_words_match_whole_words_only() -> None:
    assert SenseMatcher().match(_entry(_sense("gesyne")), ["sȳ"]).path is None
    assert SenseMatcher().match(_entry(_sense("sý")), ["sȳ"]).path == (0,)


def test_hyphen_is_a_word_boundary() -> None:
    entry = _entry(_sense("ge-hende"))
    assert SenseMatcher().match(entry, ["hende"]).path == (0,)


def test_child_sense_is_found_and_parent_wins_a_tie() -> None:
    child = _sense("alpha")
    parent = _sense("alpha", children=[child])
    assert SenseMatcher().match(_entry(parent), ["alpha"]).path == (0,)
    bare = _sense("other", children=[_sense("x"), child])
    assert SenseMatcher().match(_entry(bare), ["alpha"]).path == (0, 1)


def test_parent_text_does_not_include_children() -> None:
    entry = _entry(_sense("other", children=[_sense("alpha")]), _sense("alpha"))
    assert SenseMatcher().match(entry, ["alpha"]).path == (0, 0)


def test_examples_translation_and_trailing_text_count() -> None:
    example = BTExample(
        original=[BTInline(text="Hé cwæð")],
        translation="in articulo",
    )
    entry = _entry(
        _sense("zzz"),
        _sense("zzz", examples=[example]),
        _sense("zzz", trailing=[BTInline(text="tail")]),
    )
    matcher = SenseMatcher()
    assert matcher.match(entry, ["cwæþ"]).path == (1,)
    assert matcher.match(entry, ["articulo"]).path == (1,)
    assert matcher.match(entry, ["tail"]).path == (2,)


def test_present_and_absent_keep_the_words_as_given() -> None:
    entry = _entry(_sense("Þonne"))
    match = SenseMatcher().match(entry, ["ðonne", "nope"])
    assert match.present == ("ðonne",)
    assert match.absent == ("nope",)


# Bracketed flags: look in the etymology ------------------------------------


def _with_etymology(text: str, *senses: BTSense) -> BTEntry:
    return BTEntry(
        entry_id="000001",
        headword="x",
        senses=list(senses),
        etymology=BTEtymology(text=text),
    )


PASSAGE = ("Orm", "Ainlepi", "onlepi", "elpi")
ETYMOLOGY = "Orm. ainlepi; A.R. onlepi, elpi: Laym. anlæpi"
#: The passage words that are not source labels.
CONTENT = ("Ainlepi", "onlepi", "elpi")


def test_bracketed_passage_is_found_in_the_etymology_when_no_sense_matches() -> None:
    entry = _with_etymology(ETYMOLOGY, _sense("single sole"))
    match = SenseMatcher().match(entry, ["munecas"], passage_words=PASSAGE)
    assert match.path is None
    assert match.etymology == CONTENT


def test_etymology_words_keep_the_spelling_of_the_passage() -> None:
    entry = _with_etymology("orm ainlepi onlepi elpi", _sense("zzz"))
    match = SenseMatcher().match(entry, ["munecas"], passage_words=PASSAGE)
    assert match.etymology == CONTENT


def test_a_sense_that_matches_keeps_the_etymology_out_of_it() -> None:
    entry = _with_etymology(ETYMOLOGY, _sense("munecas"))
    match = SenseMatcher().match(entry, ["munecas"], passage_words=PASSAGE)
    assert match.path == (0,)
    assert match.etymology == ()


def test_without_a_bracket_the_etymology_is_not_searched() -> None:
    entry = _with_etymology(ETYMOLOGY, _sense("zzz"))
    assert SenseMatcher().match(entry, ["munecas"]).etymology == ()


def test_an_entry_without_etymology_has_no_etymology_match() -> None:
    entry = _entry(_sense("zzz"))
    match = SenseMatcher().match(entry, ["munecas"], passage_words=PASSAGE)
    assert match.etymology == ()


def test_the_etymology_must_hold_at_least_half_of_the_passage_words() -> None:
    entry = _with_etymology("ainlepi onlepi", _sense("zzz"))
    matcher = SenseMatcher()
    found = matcher.match(entry, ["q"], passage_words=CONTENT)
    assert found.etymology == ("Ainlepi", "onlepi")
    five = (*CONTENT, "extra", "more")
    assert matcher.match(entry, ["q"], passage_words=five).etymology == ()


def test_a_one_word_passage_never_uses_the_etymology() -> None:
    entry = _with_etymology("meet", _sense("zzz"))
    match = SenseMatcher().match(entry, ["q"], passage_words=("meet",))
    assert match.etymology == ()


def test_one_matching_word_of_a_two_word_passage_is_not_enough() -> None:
    entry = _with_etymology("Icel. something else", _sense("zzz"))
    match = SenseMatcher().match(entry, ["q"], passage_words=("Icel", "cedil"))
    assert match.etymology == ()
    # Even a label plus a content word that both occur is one real word.
    entry = _with_etymology("Icel. cedil", _sense("zzz"))
    match = SenseMatcher().match(entry, ["q"], passage_words=("Icel", "cedil"))
    assert match.etymology == ()


def test_source_labels_are_ignored_when_counting_words_and_hits() -> None:
    entry = _with_etymology("Icel. Goth. Lat. alpha beta", _sense("zzz"))
    passage = ("Icel", "Goth", "Lat", "alpha", "beta", "gamma", "delta")
    matcher = SenseMatcher()
    # Without the labels the passage is alpha beta gamma delta: 2 of 4 hit.
    assert matcher.match(entry, ["q"], passage_words=passage).etymology == (
        "alpha",
        "beta",
    )
    only_labels = _with_etymology("Icel. Goth. Lat.", _sense("zzz"))
    assert matcher.match(only_labels, ["q"], passage_words=passage).etymology == ()


def test_a_two_word_passage_needs_both_words() -> None:
    entry = _with_etymology("alpha", _sense("zzz"))
    matcher = SenseMatcher()
    assert matcher.match(entry, ["q"], passage_words=("alpha", "beta")).etymology == ()
    both = _with_etymology("alpha beta", _sense("zzz"))
    found = matcher.match(both, ["q"], passage_words=("alpha", "beta"))
    assert found.etymology == ("alpha", "beta")


def test_an_empty_query_matches_no_sense() -> None:
    entry = _entry(_sense("alpha"))
    assert SenseMatcher().match(entry, []) == SenseMatch(
        path=None, present=(), absent=()
    )


def test_an_entry_without_senses_has_every_word_absent() -> None:
    match = SenseMatcher().match(_entry(), ["alpha", "beta"])
    assert match == SenseMatch(path=None, present=(), absent=("alpha", "beta"))


def test_a_repeated_query_word_counts_once() -> None:
    # "alpha alpha" must not outscore a sense holding two distinct words.
    entry = _entry(_sense("alpha"), _sense("alpha beta"))
    match = SenseMatcher().match(entry, ["alpha", "alpha", "beta"])
    assert match.path == (1,)
    assert match.present == ("alpha", "beta")
    assert match.absent == ()


def test_common_words_do_not_satisfy_the_etymology_fallback() -> None:
    entry = _with_etymology("and the gamma", _sense("zzz"))
    passage = ("and", "the", "alpha", "beta")
    assert SenseMatcher().match(entry, ["q"], passage_words=passage).etymology == ()


def test_common_words_are_not_counted_as_passage_words() -> None:
    entry = _with_etymology("alpha beta", _sense("zzz"))
    passage = ("and", "the", "for", "with", "alpha", "beta", "gamma")
    # Without the stopwords the passage is alpha beta gamma: 2 of 3 hit.
    found = SenseMatcher().match(entry, ["q"], passage_words=passage)
    assert found.etymology == ("alpha", "beta")


def test_a_hyphenated_query_word_matches_the_same_hyphenated_word() -> None:
    entry = _entry(_sense("other"), _sense("ān-līpig man"))
    match = SenseMatcher().match(entry, ["ān-līpig", "ge-hende"])
    assert match.path == (1,)
    assert match.present == ("ān-līpig",)
    assert match.absent == ("ge-hende",)


def test_a_hyphenated_query_word_does_not_match_its_parts_apart() -> None:
    entry = _entry(_sense("ān and līpig"))
    assert SenseMatcher().match(entry, ["ān-līpig"]).path is None
