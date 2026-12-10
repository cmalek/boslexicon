"""Tests for picking the sense that matches the query words."""

from __future__ import annotations

from pathlib import Path

from boslexicon.models.bt_entry import BTEntry, BTExample, BTInline, BTSense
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
