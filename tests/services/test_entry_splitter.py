"""Tests for splitting smashed ``oe_bt.txt`` lines into one entry per line."""

from __future__ import annotations

import pytest

from boslexicon.models.entry_split import Acceptance, Confidence
from boslexicon.services.entry_splitter import EntrySplitter, read_accepted

BEGRAFAN = (
    "begrafan@<B>be-grafan.</B> <I>Add:</I> [<I>O. Sax.</I> bi-graban: UNCERTAIN "
    "<I>O. H. Ger.</I> pi-graban <I>to bury:</I> Goth. bi-graban <I>to dig "
    "round.</I>]: <B>be-grindan.</B> <I>Dele</I> <B>I.</B> UNCERTAIN "
    "<I>and see</I> sinder <I>in Dict.</I>@be-grafan"
)


@pytest.fixture
def splitter() -> EntrySplitter:
    return EntrySplitter()


def _lines(splitter: EntrySplitter, line: str) -> list[str]:
    split = splitter.split(line)
    assert split is not None
    return [part.line for part in split.parts]


class TestSplitting:
    def test_splits_the_begrafan_begrindan_line(self, splitter):
        assert _lines(splitter, BEGRAFAN) == [
            "begrafan@<B>be-grafan.</B> <I>Add:</I> [<I>O. Sax.</I> bi-graban: "
            "UNCERTAIN <I>O. H. Ger.</I> pi-graban <I>to bury:</I> Goth. "
            "bi-graban <I>to dig round.</I>]@be-grafan",
            "begrindan@<B>be-grindan.</B> <I>Dele</I> <B>I.</B> UNCERTAIN "
            "<I>and see</I> sinder <I>in Dict.</I>@be-grindan",
        ]

    def test_splits_a_run_of_many_entries(self, splitter):
        line = "fonfyr@<B>fon-fyr.</B> v. egle: <B>font.</B> v. fant : <B>fyr.</B> v. fȳr@fon-fyr"
        assert _lines(splitter, line) == [
            "fonfyr@<B>fon-fyr.</B> v. egle@fon-fyr",
            "font@<B>font.</B> v. fant@font",
            "fyr@<B>fyr.</B> v. fȳr@fyr",
        ]

    def test_new_keys_and_headwords_follow_the_file_convention(self, splitter):
        line = "aa@<B>ā-a.</B> v. x: <B>ǣ-wīsc,</B> es; <I>f.</I> v. y@a-a"
        parts = splitter.split(line).parts
        assert (parts[1].key, parts[1].headword) == ("aewisc", "æ-wisc")

    def test_a_part_without_a_cue_still_splits_after_a_join_colon(self, splitter):
        line = "gleo@<B>gleō.</B> v. glīw: <B>gleomu.</B> <I>Add:</I> cf. glǣm@gleo"
        assert len(splitter.split(line).parts) == 2

    def test_each_part_records_where_its_body_sat_in_the_old_line(self, splitter):
        for part in splitter.split(BEGRAFAN).parts:
            assert BEGRAFAN[part.start : part.end] == part.body

    def test_splitting_a_part_again_does_nothing(self, splitter):
        for part in splitter.split(BEGRAFAN).parts:
            assert splitter.split(part.line) is None


class TestNotASplit:
    @pytest.mark.parametrize(
        "line",
        [
            "a@<B>ā</B> <I>ever.</I> <B>I.</B> <I>always</I> <B>II.</B> <I>at all</I>@a",
            "genidedlic@<B>ge-nīdedlic.</B> <I>Take here</I> <B>ge-nēdedlic</B> "
            "<I>in Dict., and add:</I> <B>ge-nȳdenlic</B> <I>is the form</I>@ge-nidedlic",
            "ae@<B>æ</B> <I>the letter.</I> The <B>ǣ</B> is often changed@ae",
            "gleo@<B>gleō.</B> v. glīw: <B>aaa.</B> v. x@gleo",
            "forbrict@<B>for-brict.</B> <I>Substitute:</I> <B>for-brīcan</B> (?); <I>p.</I> te@for-brict",
            "gehon@<B>ge-hōn, -hongian.</B> <I>Substitute</I>: <B>ge-hōn</B> "
            "<I>to hang</I> (trans.). <B>I.</B> <I>to hang</I>@ge-hon",
        ],
    )
    def test_leaves_the_line_alone(self, splitter, line):
        assert splitter.split(line) is None

    def test_a_plain_entry_is_left_alone(self, splitter):
        line = "begrindan@<B>be-grindan;</B> <I>p.</I> -grand. <B>I.</B> <I>to grind</I>@be-grindan"
        assert splitter.split(line) is None


class TestConfidence:
    NO_CUE = (
        "gerihtan@<B>ge-rihtan.</B> Hml. Th. i. 40, 29."
        "<B>ge-rinning,</B> e; <I>f. Coagulation</I> :-- x@ge-rihtan"
    )

    def test_a_boundary_with_no_join_and_no_cue_is_left_for_review(self, splitter):
        assert splitter.split(self.NO_CUE) is None
        reviewed = splitter.boundaries(self.NO_CUE)
        assert [(b.headword, b.confidence) for b in reviewed] == [
            ("ge-rinning", Confidence.REVIEW)
        ]

    def test_include_review_applies_it(self):
        split = EntrySplitter(include_review=True).split(self.NO_CUE)
        assert [part.key for part in split.parts] == ["gerihtan", "gerinning"]

    def test_a_cue_after_the_headword_makes_a_boundary_high(self, splitter):
        line = "x@<B>aaa.</B> v. b. <B>bbb.</B> <I>Add:</I> v. c@aaa"
        assert [b.confidence for b in splitter.boundaries(line)] == [Confidence.HIGH]


class TestAccepted:
    NO_CUE = TestConfidence.NO_CUE
    TWICE = "aa@<B>aa.</B> v. x: <B>bb.</B> <I>Add:</I> v. y: <B>bb.</B> <I>Add:</I> v. z@aa"

    def _only(self, line):
        (boundary,) = EntrySplitter().boundaries(line)
        return boundary

    def test_a_review_boundary_the_person_accepted_is_applied(self):
        boundary = self._only(self.NO_CUE)
        accepted = frozenset(
            {Acceptance("gerihtan", "ge-rinning", 1, boundary.context)}
        )
        split = EntrySplitter(accepted=accepted).split(self.NO_CUE)
        assert [part.key for part in split.parts] == ["gerihtan", "gerinning"]

    @pytest.mark.parametrize(
        "pick",
        [
            lambda c: Acceptance("other", "ge-rinning", 1, c),
            lambda c: Acceptance("gerihtan", "ge-rinnan", 1, c),
            lambda c: Acceptance("gerihtan", "ge-rinning", 2, c),
            lambda c: Acceptance("gerihtan", "ge-rinning", 1, c + "x"),
        ],
    )
    def test_a_row_that_differs_in_any_part_is_not_applied(self, pick):
        context = self._only(self.NO_CUE).context
        splitter = EntrySplitter(accepted=frozenset({pick(context)}))
        assert splitter.split(self.NO_CUE) is None

    def test_a_row_whose_context_was_cut_short_still_applies(self):
        context = self._only(self.NO_CUE).context
        assert len(context) > 12
        accepted = frozenset({Acceptance("gerihtan", "ge-rinning", 1, context[:-12])})
        split = EntrySplitter(accepted=accepted).split(self.NO_CUE)
        assert [part.key for part in split.parts] == ["gerihtan", "gerinning"]

    def test_a_row_context_that_differs_before_its_end_is_not_applied(self):
        context = self._only(self.NO_CUE).context
        accepted = frozenset(
            {Acceptance("gerihtan", "ge-rinning", 1, "X" + context[1:-12])}
        )
        assert EntrySplitter(accepted=accepted).split(self.NO_CUE) is None

    def test_boundaries_count_repeats_of_one_headword_in_a_line(self):
        found = EntrySplitter().boundaries(self.TWICE)
        assert [(b.headword, b.occurrence) for b in found] == [("bb", 1), ("bb", 2)]

    def test_occurrence_zero_accepts_every_repeat(self):
        first, second = EntrySplitter().boundaries(self.TWICE)
        splitter = EntrySplitter(accepted=frozenset({Acceptance("aa", "bb", 0, "")}))
        assert splitter.accepts("aa", first)
        assert splitter.accepts("aa", second)

    def test_an_occurrence_accepts_only_that_repeat(self):
        first, second = EntrySplitter().boundaries(self.TWICE)
        splitter = EntrySplitter(accepted=frozenset({Acceptance("aa", "bb", 2, "")}))
        assert not splitter.accepts("aa", first)
        assert splitter.accepts("aa", second)


class TestReadAccepted:
    def test_reads_key_headword_occurrence_and_context(self, tmp_path):
        path = tmp_path / "review.tsv"
        path.write_text(
            "12\tgerihtan\tge-rinning\t2\t'some ctx'\n\n40\tbearde\tbearn\t1\t''\n",
            encoding="utf-8",
        )
        assert read_accepted(path) == frozenset(
            {
                Acceptance("gerihtan", "ge-rinning", 2, "some ctx"),
                Acceptance("bearde", "bearn", 1, ""),
            }
        )

    def test_a_four_column_file_reads_every_repeat_with_its_context(self, tmp_path):
        path = tmp_path / "review.tsv"
        path.write_text("12\tgerihtan\tge-rinning\t'ctx'\n", encoding="utf-8")
        assert read_accepted(path) == frozenset(
            {Acceptance("gerihtan", "ge-rinning", 0, "ctx")}
        )


class TestGePrefixOrder:
    """Toller sorts ``ge-`` words under the letter after the prefix."""

    FERE = (
        "fere@<B>-fēre.</B> v. ge-fēre; <I>m. A companion:</I> <B>ge-fēre;</B> "
        "<I>n. A society:</I> <B>feredness.</B> v. forþ-feredness.@fere,-fere"
    )

    def test_an_entry_after_a_ge_word_sorts_by_the_letters_after_the_prefix(self):
        found = EntrySplitter().boundaries(self.FERE)
        assert [b.headword for b in found] == ["ge-fere", "feredness"]

    def test_a_word_that_really_sorts_earlier_is_still_rejected(self):
        line = "fere@<B>fēre.</B> v. a: <B>ge-fēre.</B> v. b: <B>fer.</B> v. c@fere"
        found = EntrySplitter().boundaries(line)
        assert [b.headword for b in found] == ["ge-fere"]

    def test_a_word_in_order_with_the_prefix_kept_is_still_found(self):
        line = "gewyrht@<B>ge-wyrht.</B> v. a: <B>gibb.</B> v. b@gewyrht"
        found = EntrySplitter().boundaries(line)
        assert [b.headword for b in found] == ["gibb"]
