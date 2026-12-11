"""Tests for finding the bracketed passage around a flag."""

from __future__ import annotations

import unicodedata

from boslexicon.models.bt_entry import BTEntry, BTEtymology
from boslexicon.services.bracket_passage import BracketPassage
from boslexicon.services.sense_match import SenseMatcher

FLAG = "UNCERTAIN"


def _words(line: str, flag: str = FLAG) -> tuple[str, ...]:
    return BracketPassage().words(line, line.index(flag), flag)


def test_flag_inside_a_bracket_gives_the_bracket_words_around_it() -> None:
    line = "foo bar. [<I>Orm.</I> UNCERTAIN ainlepi; : <I>A.R.</I> onlepi] baz quux"
    assert _words(line) == ("Orm", "ainlepi", "onlepi")


def test_the_flags_own_brackets_are_not_the_etymology_bracket() -> None:
    line = "x [<I>Orm.</I> [UNCERTAIN]ainlepi; onlepi] y"
    assert _words(line) == ("Orm", "ainlepi", "onlepi")
    assert _words("plain [UNCERTAIN]ainlepi text") == ()


def test_a_flag_outside_any_bracket_gives_nothing() -> None:
    assert _words("before UNCERTAIN after [other words] end") == ()


def test_a_bracket_closed_before_the_flag_does_not_count() -> None:
    assert _words("[closed words] then UNCERTAIN more words") == ()


def test_a_closed_inner_bracket_is_part_of_the_passage() -> None:
    line = "[outer [inner] UNCERTAIN tail] after"
    assert _words(line) == ("outer", "inner", "tail")


def test_the_innermost_open_bracket_is_the_passage() -> None:
    line = "[alpha [beta UNCERTAIN gamma] delta] after"
    assert _words(line) == ("beta", "gamma")


def test_only_words_near_the_flag_are_taken() -> None:
    earlier = " ".join(chr(97 + n) * 3 for n in range(20))  # aaa bbb ... ttt
    later = " ".join("x" + chr(97 + n) + "y" for n in range(20))  # xay xby ...
    words = _words(f"[{earlier} UNCERTAIN near {later}]")
    assert "ttt" in words  # just before the flag
    assert "near" in words
    assert "xay" in words  # just after it
    assert "aaa" not in words  # more than sixty characters before it
    assert "xty" not in words  # more than sixty characters after it


def test_an_unclosed_bracket_runs_to_the_end_of_the_line() -> None:
    assert _words("[open UNCERTAIN to the end") == ("open", "the", "end")


#: A bracketed passage whose 60-character windows both end inside a word:
#: ``lengthyfrag`` before the flag and ``trailingfrag`` after it.
CUT_LINE = (
    "[lengthyfrag "
    + "ab " * 14
    + "alpha beta UNCERTAIN gamma delta "
    + "ab " * 14
    + "trailingfrag more]"
)


def test_a_word_cut_by_the_window_edge_is_dropped() -> None:
    assert _words(CUT_LINE) == ("alpha", "beta", "gamma", "delta")


def test_a_word_cut_by_the_window_does_not_sink_the_etymology_match() -> None:
    entry = BTEntry(
        entry_id="000001",
        headword="x",
        etymology=BTEtymology(text="alpha beta"),
    )
    words = _words(CUT_LINE)
    match = SenseMatcher().match(entry, ["q"], passage_words=words)
    assert match.etymology == ("alpha", "beta")


def test_a_window_that_reaches_the_bracket_edge_keeps_its_first_word() -> None:
    assert _words("[edgeword UNCERTAIN other]") == ("edgeword", "other")


def test_markup_tags_are_not_words() -> None:
    line = "[<TABLE><TR><TD>alpha</TD> UNCERTAIN beta</TR></TABLE>] after"
    assert _words(line) == ("alpha", "beta")


def test_the_window_counts_characters_after_the_tags_are_removed() -> None:
    line = "[alpha " + "<TD>" * 30 + "beta UNCERTAIN gamma " + "<TD>" * 30 + "delta]"
    assert _words(line) == ("alpha", "beta", "gamma", "delta")


def test_a_decomposed_line_gives_the_same_words_as_a_composed_one() -> None:
    line = "[x cyníng " + "a b " * 12 + "UNCERTAIN]"
    nfd = unicodedata.normalize("NFD", line)
    assert _words(line) == ("cyníng",)
    assert _words(nfd) == ("cyníng",)


def test_html_entities_are_read_as_their_letters() -> None:
    assert _words("[Fran&ccedil;ais UNCERTAIN cyning &amp; more]") == (
        "Français",
        "cyning",
        "more",
    )
