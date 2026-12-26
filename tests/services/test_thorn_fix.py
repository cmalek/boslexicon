"""Tests for applying reviewed thorn corrections to data lines."""

from __future__ import annotations

from boslexicon.models.thorn_fix import ThornRow
from boslexicon.services.thorn_fix import ThornFixer, read_thorn_rows

CONTEXT = 30


def _row(line: str, token: str, suggestion: str, where: str = "body") -> ThornRow:
    """Build the row the report would write for the first `token` of a field."""
    key, _, rest = line.partition("@")
    body, _, head = rest.rpartition("@")
    field = body if where == "body" else head
    start = field.index(token)
    context = field[max(0, start - CONTEXT) : start + len(token) + CONTEXT]
    return ThornRow(1, key, where, token, suggestion, context)


BODY = "k@<B>k.</B> :-- Hē sæde and sæde eft sæde bæs wordes, and later bæs eft@k"
HEAD = "worpigcaerse@<B>worpig-cǣrse,</B> <I>n.</I> a herb@worpig-cærse"


class TestBodyRows:
    def test_only_the_word_at_the_row_s_place_is_changed(self):
        fixed = ThornFixer().fix(BODY, [_row(BODY, "bæs", "þæs")])
        assert fixed is not None
        assert fixed.line == BODY.replace("sæde bæs", "sæde þæs")
        assert "later bæs eft" in fixed.line

    def test_a_row_whose_context_is_not_in_the_line_does_not_apply(self):
        row = _row(BODY, "bæs", "þæs")
        other = BODY.replace("sæde", "sǣde")
        assert ThornFixer().fix(other, [row]) is None

    def test_the_length_and_key_do_not_change(self):
        fixed = ThornFixer().fix(BODY, [_row(BODY, "bæs", "þæs")])
        assert len(fixed.line) == len(BODY)
        assert fixed.line.startswith("k@")


class TestRepeatedWords:
    def test_two_rows_for_one_word_twice_in_a_window_each_take_one(self):
        line = "k@<B>k.</B> :-- bæs and bæs@k"
        rows = [_row(line, "bæs", "þæs"), _row(line, "bæs", "þæs")]
        fixed = ThornFixer().fix(line, rows)
        assert fixed.line == "k@<B>k.</B> :-- þæs and þæs@k"
        assert fixed.applied == tuple(rows)

    def test_rows_close_together_do_not_spoil_each_other(self):
        line = "k@<B>k.</B> :-- Hē sæde bæs and pær eft@k"
        rows = [_row(line, "bæs", "þæs"), _row(line, "pær", "þær")]
        assert ThornFixer().fix(line, rows).line == (
            "k@<B>k.</B> :-- Hē sæde þæs and þær eft@k"
        )


class TestHeadwordRows:
    def test_the_field_the_first_bold_span_and_the_key_all_follow(self):
        fixed = ThornFixer().fix(HEAD, [_row(HEAD, "worpig", "worþig", "headword")])
        assert fixed is not None
        assert fixed.line == (
            "worthigcaerse@<B>worþig-cǣrse,</B> <I>n.</I> a herb@worþig-cærse"
        )

    def test_a_capital_in_the_bold_span_stays_a_capital(self):
        line = "worpigcaerse@<B>Worpig-cǣrse,</B> n.@worpig-cærse"
        fixed = ThornFixer().fix(line, [_row(line, "worpig", "worþig", "headword")])
        assert "<B>Worþig-cǣrse,</B>" in fixed.line

    def test_a_key_that_is_not_the_folded_headword_is_left_alone(self):
        line = "other@<B>worpig-cǣrse,</B> n.@worpig-cærse"
        fixed = ThornFixer().fix(line, [_row(line, "worpig", "worþig", "headword")])
        assert fixed.line.startswith("other@")

    def test_a_headword_row_and_a_body_row_on_one_line_both_apply(self):
        line = "haep@<B>hǣp</B> a thing :-- Hē sæde hæp wordes@hæp"
        rows = [_row(line, "hæp", "hæþ", "headword"), _row(line, "hæp", "hæþ")]
        fixed = ThornFixer().fix(line, rows)
        assert fixed.line == "haeth@<B>hǣþ</B> a thing :-- Hē sæde hæþ wordes@hæþ"
        assert fixed.applied == tuple(rows)


class TestReading:
    def test_rows_are_read_from_the_tab_separated_report(self, tmp_path):
        path = tmp_path / "r.tsv"
        path.write_text(
            "line\tkey\twhere\ttoken\tsuggestion\tseen\tsuggestion_seen\tscore\t"
            "context\n"
            "7\tk\tbody\tbæs\tþæs\t1\t2400\t2400\tHē sæde bæs wordes\n",
            encoding="utf-8",
        )
        assert read_thorn_rows(path) == [
            ThornRow(7, "k", "body", "bæs", "þæs", "Hē sæde bæs wordes")
        ]


class TestOnlyPlainText:
    def test_a_body_row_never_edits_the_same_word_inside_a_bold_span(self):
        line = "hlop@<B>-hlōp.</B> v. brȳd-hlōp.@-hlop"
        body = "<B>-hlōp.</B> v. brȳd-hlōp."
        row = ThornRow(1, "hlop", "body", "hlōp", "hlōþ", body)
        fixed = ThornFixer().fix(line, [row])
        assert fixed.line == "hlop@<B>-hlōp.</B> v. brȳd-hlōþ.@-hlop"

    def test_nor_inside_italics_or_brackets(self):
        line = "k@<B>k.</B> <I>bæs</I> [bæs] and bæs@k"
        body = "<B>k.</B> <I>bæs</I> [bæs] and bæs"
        row = ThornRow(1, "k", "body", "bæs", "þæs", body)
        assert ThornFixer().fix(line, [row]).line == (
            "k@<B>k.</B> <I>bæs</I> [bæs] and þæs@k"
        )
