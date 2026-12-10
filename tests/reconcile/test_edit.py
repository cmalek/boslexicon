"""
Tests for :mod:`boslexicon.reconcile.edit`.

These exercise the fixture examples in
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
section 2 and the matching step of
``docs/superpowers/plans/2026-12-08-reconcile-flags.md`` (Task 6). Every
fixture is a small string built for the test; none of them read or write
``data/oe_bt.txt``.
"""
from __future__ import annotations

import pytest

from boslexicon.reconcile.edit import Edit, replace_gap, replace_line, splice_line

FLAG = "UNCERTAIN"
OTHER_FLAG = "ILLEGIBLE"


class TestReplaceGapSuccess:
    """A write happens only when every region agrees on the gap text."""

    def test_ispeniun_hispania_fixture(self):
        # ADR 0002, section 2: the fixture that becomes a plain
        # parenthetical once the gap is dropped.
        text = "head line\nIspeniun UNCERTAIN (Hispania\ntail line\n"
        regions = [
            "Ispeniun (Hispania",
            "Ispeniun (Hispania",
            "Ispeniun (Hispania",
        ]

        edit = replace_gap(text, FLAG, regions)

        assert isinstance(edit, Edit)
        assert edit.ok is True
        assert edit.reason is None
        assert edit.old_line == "Ispeniun UNCERTAIN (Hispania"
        assert "UNCERTAIN" not in edit.text
        assert "Ispeniun (Hispania" in edit.text
        assert edit.text == "head line\nIspeniun (Hispania\ntail line\n"
        assert edit.text.count("\n") == text.count("\n")
        assert edit.text.endswith("\n") == text.endswith("\n")

    def test_glued_flag_m_deorc_earfode_fixture(self):
        # The flag is glued to "deorc" with no separator, so "deorc" is
        # not its own anchor: it merges with the flag into one letter
        # run that overlaps the flag and is excluded from both anchor
        # searches. The real anchors are "M" and "earfoðe", and the raw
        # slice between them carries both the flag and "deorc".
        text = "head\nM UNCERTAINdeorc earfoðe\ntail\n"
        regions = [
            "M deorc earfoðe",
            "M deorc earfoðe",
            "M deorc earfoðe",
        ]

        edit = replace_gap(text, FLAG, regions)

        assert edit.ok is True
        assert edit.reason is None
        assert "UNCERTAIN" not in edit.text
        assert edit.text == "head\nM deorc earfoðe\ntail\n"
        assert edit.old_line == "M UNCERTAINdeorc earfoðe"
        assert edit.text.count("\n") == text.count("\n")
        assert edit.text.endswith("\n") == text.endswith("\n")

    def test_one_region_is_enough_to_agree(self):
        # "One page or more": a single region can still be an agreement.
        text = "alpha UNCERTAIN omega"
        regions = ["alpha  omega"]

        edit = replace_gap(text, FLAG, regions)

        assert edit.ok is True
        assert edit.text == "alpha  omega"


class TestReplaceGapSharedLine:
    """A flag that occurs more than once in `text` is never auto-edited."""

    def test_repeated_gap_pattern_is_shared_line(self):
        # The same anchors-plus-flag span, repeated in the text, means
        # the flag occurs more than once: refuse before any anchor is
        # even sought.
        text = (
            "Ispeniun UNCERTAIN (Hispania and again "
            "Ispeniun UNCERTAIN (Hispania"
        )
        regions = ["Ispeniun (Hispania"] * 3

        edit = replace_gap(text, FLAG, regions)

        assert edit.ok is False
        assert edit.reason == "shared-line"
        assert edit.text == text
        assert edit.old_line is None

    def test_two_distinct_flag_instances_on_one_line(self):
        text = "a UNCERTAIN b UNCERTAIN c"

        edit = replace_gap(text, FLAG, ["a  b"])

        assert edit.ok is False
        assert edit.reason == "shared-line"
        assert edit.text == text


class TestReplaceGapRegionDisagreement:
    """Every anchor word must occur once per region, and slices must match."""

    def test_region_where_an_anchor_repeats_is_a_failure(self):
        # Even though an earlier span in the bad region happens to look
        # right, "M" occurs twice there, so the first match is not used.
        text = "M UNCERTAINdeorc earfoðe"
        good_region = "M deorc earfoðe"
        bad_region_m_occurs_twice = "M is M deorc earfoðe"

        edit = replace_gap(
            text, FLAG, [good_region, bad_region_m_occurs_twice, good_region]
        )

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text

    def test_acute_on_site_does_not_match_macron_in_file(self):
        # The file anchor carries a macron (mīnum); the region spells it
        # with an acute (mínum) instead, so the anchor is not found.
        text = "mīnum UNCERTAIN word"

        edit = replace_gap(text, FLAG, ["mínum word"])

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text

    def test_eth_in_file_does_not_match_thorn_on_site(self):
        text = "eorð UNCERTAIN word"

        edit = replace_gap(text, FLAG, ["eorþ word"])

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text

    def test_disagreeing_region_slices_are_a_failure(self):
        text = "M UNCERTAINdeorc earfoðe"

        edit = replace_gap(
            text, FLAG, ["M deorc earfoðe", "M  earfoðe", "M deorc earfoðe"]
        )

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text

    def test_substring_inside_a_longer_word_is_not_an_occurrence(self):
        # "is" is the left anchor. One region only has those letters as
        # part of "mistlice", never as its own word, so it must not
        # satisfy the anchor even though the other regions agree.
        text = "is UNCERTAIN word"
        good_region = "is  word"
        bad_region_substring_only = "mistlice  word"

        edit = replace_gap(
            text, FLAG, [good_region, bad_region_substring_only, good_region]
        )

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text

    def test_empty_regions_is_not_agreement(self):
        text = "M UNCERTAINdeorc earfoðe"

        edit = replace_gap(text, FLAG, [])

        assert edit.ok is False
        assert edit.reason == "anchor"
        assert edit.text == text


class TestReplaceGapItalicAndBoundary:
    """A flag inside italics, or glued to a record boundary, is refused."""

    def test_italic_flag_is_a_failure(self):
        # "<I>" opens before the flag and does not close before it, so
        # the flag sits in italics, tracked from the start of the text.
        text = "foo <I>bar UNCERTAIN baz</I> qux"

        edit = replace_gap(text, FLAG, ["bar baz"])

        assert edit.ok is False
        assert edit.reason == "italic"
        assert edit.text == text

    def test_flag_closes_italics_before_itself_is_not_italic(self):
        # "<I>" opens and "</I>" closes, both well before the flag, so
        # the flag itself is outside italics. "bar" stays farther away,
        # inside the closed italics, and is not the nearest anchor, so
        # the raw slice between the real anchors carries no tag either.
        text = "foo <I>bar</I> baz UNCERTAIN qux"

        edit = replace_gap(text, FLAG, ["baz qux"])

        assert edit.ok is True
        assert edit.reason is None

    def test_flag_against_record_boundary_at_sign(self):
        # "UNCERTAIN@byld" is the flag standing against a record's
        # opening "@key", not a flag with a gap to resolve.
        text = "foo UNCERTAIN@byld bar"

        edit = replace_gap(text, FLAG, ["foo bar"])

        assert edit.ok is False
        assert edit.reason == "boundary"
        assert edit.text == text


class TestReplaceGapTag:
    """A raw slice that still carries a tag is a failure, not a write."""

    def test_tag_between_the_flag_and_the_next_word_is_a_failure(self):
        # The historical fixture: "<I>" sits between the flag and
        # "Hispania", so the raw slice between the anchors carries that
        # tag. This is a ledger case, not the plain fixture.
        text = "Ispeniun UNCERTAIN <I>Hispania</I> tail"

        edit = replace_gap(text, FLAG, ["Ispeniun Hispania"])

        assert edit.ok is False
        assert edit.reason == "tag"
        assert edit.text == text


class TestReplaceGapAgreedSliceContainsFlag:
    """An agreed slice that still names the flag is refused."""

    def test_agreed_slice_containing_the_flag_string_is_a_failure(self):
        # Every region happens to agree, but the agreed text itself
        # contains the literal flag string, so the write is refused.
        text = "a UNCERTAIN b"

        edit = replace_gap(text, FLAG, ["a UNCERTAIN b", "a UNCERTAIN b"])

        assert edit.ok is False
        assert edit.reason == "flag"
        assert edit.text == text


class TestReplaceGapFileShape:
    """A write that would change the newline count or trailing newline is refused."""

    def test_agreed_slice_with_a_newline_the_raw_slice_lacks(self):
        text = "a UNCERTAIN b"

        edit = replace_gap(text, FLAG, ["a \nb", "a \nb"])

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text


class TestReplaceLineSuccess:
    """`replace_line` swaps one whole raw line for another."""

    def test_replaces_the_one_occurrence(self):
        text = "head\nold line with UNCERTAIN\ntail\n"

        edit = replace_line(
            text,
            old_line="old line with UNCERTAIN",
            new_line="new line, resolved",
            flag=FLAG,
        )

        assert edit.ok is True
        assert edit.reason is None
        assert edit.text == "head\nnew line, resolved\ntail\n"
        assert edit.old_line == "old line with UNCERTAIN"
        assert edit.text.count("\n") == text.count("\n")
        assert edit.text.endswith("\n") == text.endswith("\n")

    def test_a_different_flag_may_remain_in_the_new_line(self):
        text = "head\nline with UNCERTAIN\ntail\n"

        edit = replace_line(
            text,
            old_line="line with UNCERTAIN",
            new_line=f"line with {OTHER_FLAG}",
            flag=FLAG,
        )

        assert edit.ok is True
        assert OTHER_FLAG in edit.text


class TestReplaceLineRefusals:
    """`replace_line` refuses a repeated old line or a flagged new line."""

    def test_new_line_still_containing_the_flag_is_refused(self):
        text = "head\nold line with UNCERTAIN\ntail\n"

        edit = replace_line(
            text,
            old_line="old line with UNCERTAIN",
            new_line="still has UNCERTAIN in it",
            flag=FLAG,
        )

        assert edit.ok is False
        assert edit.reason == "flag"
        assert edit.text == text

    def test_old_line_occurring_twice_is_refused(self):
        text = "repeated line\nmiddle\nrepeated line\n"

        edit = replace_line(
            text, old_line="repeated line", new_line="fixed line", flag=FLAG
        )

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text

    def test_old_line_missing_is_refused(self):
        text = "head\ntail\n"

        edit = replace_line(
            text, old_line="not present", new_line="fixed line", flag=FLAG
        )

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text

    def test_line_count_change_is_refused(self):
        # The replacement carries an embedded newline the original line
        # did not have, so the line count would change.
        text = "head\nold line\ntail\n"

        edit = replace_line(
            text, old_line="old line", new_line="new\nline", flag=FLAG
        )

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text


class TestSpliceLine:
    """`splice_line` swaps one window of one whole raw line."""

    def test_splice_replaces_only_the_window(self):
        old_line = "alpha UNCERTAIN beta gamma"
        text = f"head\n{old_line}\ntail\n"
        start = old_line.index("UNCERTAIN")
        end = start + len("UNCERTAIN beta")

        edit = splice_line(text, old_line, start, end, "BETA", FLAG)

        new_line = old_line[:start] + "BETA" + old_line[end:]
        assert edit.ok is True
        assert edit.reason is None
        assert edit.old_line == old_line
        assert edit.text == f"head\n{new_line}\ntail\n"
        assert edit.text.count("\n") == text.count("\n")
        assert edit.text.endswith("\n")

    def test_splice_refuses_when_snippet_still_has_flag(self):
        text = "head\nold UNCERTAIN line\ntail\n"

        edit = splice_line(text, "old UNCERTAIN line", 0, 3, "UNCERTAIN", FLAG)

        assert edit.ok is False
        assert edit.reason == "flag"
        assert edit.text == text

    @pytest.mark.parametrize(
        "char",
        [
            "\n",
            "\r",
            "\x0b",
            "\x0c",
            "\x1c",
            "\x1d",
            "\x1e",
            "\x85",
            "\u2028",
            "\u2029",
        ],
    )
    def test_splice_refuses_every_line_break_character(self, char):
        text = "head\nold UNCERTAIN line\ntail\n"

        edit = splice_line(text, "old UNCERTAIN line", 0, 3, f"a{char}b", FLAG)

        assert edit.ok is False
        assert edit.reason == "newline"
        assert edit.text == text

    def test_splice_allows_a_tab(self):
        text = "head\nold UNCERTAIN line\ntail\n"

        edit = splice_line(text, "old UNCERTAIN line", 0, 3, "a\tb", FLAG)

        assert edit.ok is True

    @pytest.mark.parametrize("snippet", ["a\nb", "a\rb"])
    def test_splice_refuses_newline(self, snippet):
        text = "head\nold UNCERTAIN line\ntail\n"

        edit = splice_line(text, "old UNCERTAIN line", 0, 3, snippet, FLAG)

        assert edit.ok is False
        assert edit.reason == "newline"
        assert edit.text == text

    def test_splice_refuses_non_unique_line(self):
        text = "repeated line\nmiddle\nrepeated line\n"

        edit = splice_line(text, "repeated line", 0, 8, "fixed", FLAG)

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text

    def test_splice_matches_whole_lines_only(self):
        # "abc" is a substring of the only line, but is not a line.
        text = "head\nxabcx\ntail\n"

        edit = splice_line(text, "abc", 0, 1, "z", FLAG)

        assert edit.ok is False
        assert edit.reason == "file"
        assert edit.text == text

    def test_splice_allows_a_different_flag_to_remain(self):
        text = "head\nold UNCERTAIN line\ntail\n"

        edit = splice_line(text, "old UNCERTAIN line", 0, 3, "ILLEGIBLE", FLAG)

        assert edit.ok is True
        assert edit.text == "head\nILLEGIBLE UNCERTAIN line\ntail\n"
