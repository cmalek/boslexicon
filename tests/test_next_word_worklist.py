"""Tests for the print-dictionary work list of "next word" notes."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "bin" / "next_word_worklist.py"
spec = importlib.util.spec_from_file_location("next_word_worklist", SCRIPT)
worklist = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worklist)

LINES = [
    "aa@<B>aa.</B> a thing@aa",
    "bb@<B>bb.</B> <I>Add:</I> v. next word.@bb",
    "cc@<B>cc.</B> See preceding word, and v. following word.@cc",
]


def test_each_note_becomes_one_row_with_its_kind_and_neighbours():
    rows = worklist.rows(LINES)
    assert [
        (r["kind"], r["headword"], r["file_prev"], r["file_next"]) for r in rows
    ] == [
        ("next", "bb", "aa", "cc"),
        ("preceding", "cc", "bb", ""),
        ("following", "cc", "bb", ""),
    ]


def test_the_guess_is_the_neighbour_the_kind_points_to():
    guesses = [r["guess"] for r in worklist.rows(LINES)]
    assert guesses == ["cc", "bb", ""]


def test_a_line_without_a_note_gives_no_row():
    assert worklist.rows(LINES[:1]) == []
