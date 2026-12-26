"""Tests for the report of words whose thorn may have been read as b or p."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "bin" / "thorn_report.py"
spec = importlib.util.spec_from_file_location("thorn_report", SCRIPT)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def _line(body: str, head: str = "k") -> str:
    return f"k@{body}@{head}"


def _corpus(*extra: str) -> list[str]:
    common = [_line(f"<B>k.</B> :-- þæs ðe þā þu wæs {i}") for i in range(300)]
    return [*common, *[_line(b) for b in extra]]


def _words(lines):
    return {(r["token"], r["suggestion"]) for r in report.candidates(lines)}


def test_a_rare_word_whose_thorn_form_is_common_is_reported():
    lines = _corpus("<B>k.</B> :-- Hē sæde bæs wordes")
    assert ("bæs", "þæs") in _words(lines)


def test_the_suggestion_keeps_a_capital_and_a_macron():
    lines = _corpus("<B>k.</B> :-- Pæs wordes", "<B>k.</B> :-- bū cwæð")
    assert {("Pæs", "Þæs"), ("bū", "þū")} <= _words(lines)


def test_a_word_that_is_common_itself_is_not_reported():
    lines = _corpus(*["<B>k.</B> :-- be þe be" for _ in range(20)])
    assert ("be", "þe") not in _words(lines)


def test_an_english_word_seen_in_italics_is_not_reported():
    lines = _corpus("<B>k.</B> :-- <I>a gap, gap, gap</I> and gap")
    lines += [_line("<B>k.</B> :-- gaþ")] * 10
    assert ("gap", "gaþ") not in _words(lines)
    assert ("gap", "gaþ") in _words(_corpus("<B>k.</B> :-- and gap") + lines[-10:])


def test_italic_and_bold_text_is_not_searched_for_old_english():
    lines = _corpus("<B>k.</B> <I>Hē sæde bæs</I> and <B>bæs.</B>")
    assert ("bæs", "þæs") not in _words(lines)


def test_a_short_word_needs_a_very_common_variant():
    lines = _corpus("<B>k.</B> :-- Hē sæde pu wordes")
    assert ("pu", "þu") not in _words([_line("<B>k.</B> :-- pu")] * 1 + lines[:5])
    assert ("pu", "þu") in _words(lines)


def test_each_row_names_the_line_the_key_and_the_context():
    lines = _corpus("<B>k.</B> :-- Hē sæde bæs wordes")
    (row,) = [r for r in report.candidates(lines) if r["token"] == "bæs"]
    assert row["line"] == str(len(lines))
    assert row["key"] == "k"
    assert "sæde bæs wordes" in row["context"]
    assert row["where"] == "body"


def test_bracketed_etymology_and_cognate_text_is_not_searched():
    lines = _corpus("<B>k.</B> :-- Hē sæde [<I>O. H. Ger.</I> bæs, bū] wordes")
    assert ("bæs", "þæs") not in _words(lines)
