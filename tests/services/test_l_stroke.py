"""Tests for restoring the abbreviation ł that OCR read as a bare ``l``."""

from __future__ import annotations

import pytest

from boslexicon.services.l_stroke import LStrokeRestorer


@pytest.fixture
def restorer() -> LStrokeRestorer:
    return LStrokeRestorer()


def _line(body: str, key: str = "k", head: str = "k") -> str:
    return f"{key}@{body}@{head}"


class TestRestores:
    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            ("<B>k.</B> :-- Gēmde l hǣlde hiā, Lk. 6, 1.", "Gēmde ł hǣlde hiā"),
            ("<B>k.</B> :-- (wyrcas l winnes, Lind.)", "(wyrcas ł winnes, Lind.)"),
            ("<B>k.</B> :-- Cūðlīce l for ðon", "Cūðlīce ł for ðon"),
            ("<B>k.</B> :-- Dynt l smæll mid", "Dynt ł smæll mid"),
        ],
    )
    def test_a_one_letter_word_between_two_words_becomes_l_stroke(
        self, restorer, body, expected
    ):
        assert expected in restorer.restore(_line(body))

    def test_a_capitalised_word_that_is_not_a_book_name_still_counts(self, restorer):
        body = "<B>k.</B> :-- Spync l Spynga, Lind.: spyng"
        assert "Spync ł Spynga" in restorer.restore(_line(body))

    def test_it_looks_across_italic_tags_for_the_neighbouring_words(self, restorer):
        body = "<B>k.</B> :-- <I>bipennes</I> l <I>secures,</I> Hpt."
        assert "<I>bipennes</I> ł <I>secures,</I>" in restorer.restore(_line(body))

    def test_every_one_in_a_line_is_restored(self, restorer):
        body = "<B>k.</B> :-- Defruto l felde l þiffe"
        assert "Defruto ł felde ł þiffe" in restorer.restore(_line(body))

    def test_the_length_does_not_change(self, restorer):
        line = _line("<B>k.</B> :-- Gēmde l hǣlde")
        assert len(restorer.restore(line)) == len(line)


class TestLeavesAlone:
    @pytest.mark.parametrize(
        "body",
        [
            "<B>k.</B> :-- cite, Bt. 32, l; Fox 114, 9.",
            "<B>k.</B> :-- Ors. l, 12 ; S. 54, 4.",
            "<B>k.</B> sense. (l) an object :-- text",
            "<B>k.</B> sense. (l a) with dat. :-- text",
            "<B>k.</B> :-- Lk. p. 6, l. Gēmde hǣlde",
            "<B>k.</B> <I>Add:</I> VII l a. add :-- On ǣlcum",
            "<B>k.</B> <I>Add:</I> I l a. add :-- Gelamp",
            "<B>k.</B> <I>f. l. ' and add</I> :-- text",
            "<B>l</B> a letter :-- text",
            "<B>k.</B> :-- Hml. Th. ii. 30, 12 l.",
            "<B>k.</B> :-- all well, wel and hell",
            "<B>k.</B> :-- panis, l Kings 19, 6), Hml. S.",
            "<B>k.</B> :-- <I>spiritus,</I> l Pet. 3, 4), Hml. Th.",
            "<B>k.</B> :-- <I>found,</I> l Macc. 2, 63), Hml. S.",
        ],
    )
    def test_a_line_that_only_looks_like_it_has_one_is_unchanged(self, restorer, body):
        line = _line(body)
        assert restorer.restore(line) == line

    def test_the_key_and_the_headword_field_are_never_touched(self, restorer):
        line = "a l b@<B>k.</B> :-- Gēmde l hǣlde@a l b"
        restored = restorer.restore(line)
        assert restored.startswith("a l b@")
        assert restored.endswith("@a l b")
        assert "Gēmde ł hǣlde" in restored


class TestPositions:
    def test_positions_index_the_whole_line(self, restorer):
        line = _line("<B>k.</B> :-- Gēmde l hǣlde")
        (at,) = restorer.positions(line)
        assert line[at] == "l"
        assert line[at - 1] == " "
        assert line[at + 1] == " "
