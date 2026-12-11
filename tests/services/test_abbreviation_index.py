"""Tests for the index of Bosworth-Toller's list of abbreviations."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from boslexicon.models.abbreviation import Abbreviation
from boslexicon.services.abbreviation_index import (
    AbbreviationIndex,
    LexiconDataError,
    fold_abbreviation,
)
from boslexicon.settings import Settings

if TYPE_CHECKING:
    from pathlib import Path

#: Hand-written records in the shape of the real file.
RECORDS = [
    {
        "heading": "A. R.",
        "spellings": ["A. R."],
        "text": "The Ancren Riwle, edited for the Camden Society.",
    },
    {
        "heading": "&AElig;lfc. Gr.",
        "spellings": ["&AElig;lfc. Gr."],
        "text": "&AElig;lfric's Grammar, referred to at first in Somner.",
    },
    {
        "heading": "Blickl. Homl. or Homl. Blick.",
        "spellings": ["Blickl. Homl.", "Homl. Blick."],
        "text": "The Blickling Homilies, edited by R. Morris, E.E.T.S.",
    },
    {
        "heading": "Homl. Blick.",
        "spellings": ["Homl. Blick."],
        "text": "v. Blickl. Homl.",
    },
    {
        "heading": "Exon.; Th. (later Exon. Th.).",
        "spellings": ["Exon.", "Th.", "Exon. Th."],
        "text": "Codex Exoniensis. A Collection of Anglo-Saxon poetry.",
    },
    {"heading": "G&uuml;.", "spellings": ["G&uuml;."], "text": "St. Guthlac."},
    {"heading": "Orm.", "spellings": ["Orm."], "text": "The Ormulum, edited by White."},
    {"heading": "Orm.", "spellings": ["Orm."], "text": "The Ormulum, by Dr. White."},
    {"heading": "Met.", "spellings": ["Met."], "text": "The metres of Alfred."},
    {"heading": "Min.", "spellings": ["Min."], "text": "The poems of Laurence Minot."},
    {
        "heading": "A. D.",
        "spellings": ["A. D."],
        "text": "Altenglische Dichtungen der MS. Harl. 2253, von K. B&ouml;ddeker.",
    },
    {"heading": "B.", "spellings": ["B."], "text": "Beowulf."},
    {
        "heading": "Icel.",
        "spellings": ["Icel."],
        "text": "Icelandic; the forms are taken from Cleasby and Vigfusson.",
    },
    {"heading": "Goth.", "spellings": ["Goth."], "text": "Gothic; Massmann. v. Dief."},
    {"heading": "O. H. Ger.", "spellings": ["O. H. Ger."], "text": "Old High German."},
    {"heading": "O. Sax.", "spellings": ["O. Sax."], "text": "v. H&eacute;l."},
    {"heading": "W. S.", "spellings": ["W. S."], "text": "West-Saxon."},
    {
        "heading": "L. Eth. i-ix.",
        "spellings": ["L. Eth. i.", "L. Eth. ii."],
        "text": "Laws.",
    },
]


@pytest.fixture
def index(tmp_path: Path) -> AbbreviationIndex:
    path = tmp_path / "abbreviations.json"
    path.write_text(json.dumps(RECORDS), encoding="utf-8")
    return AbbreviationIndex(path)


class TestBadFile:
    @pytest.mark.parametrize(
        "content", ["{not json", '{"heading": "A."}', "[1]", '[{"text": "x"}]']
    )
    def test_invalid_file_names_the_file(self, tmp_path: Path, content: str) -> None:
        path = tmp_path / "broken-abbreviations.json"
        path.write_text(content, encoding="utf-8")
        with pytest.raises(LexiconDataError, match=r"broken-abbreviations\.json"):
            AbbreviationIndex(path)

    def test_missing_file_names_the_file(self, tmp_path: Path) -> None:
        with pytest.raises(LexiconDataError, match=r"gone\.json"):
            AbbreviationIndex(tmp_path / "gone.json")


class TestFold:
    def test_spaces_and_trailing_dot_do_not_matter(self) -> None:
        assert fold_abbreviation("A. R.") == fold_abbreviation("A.R.")
        assert fold_abbreviation("a. r.") == fold_abbreviation("A. R")

    def test_ash_spellings_fold_together(self) -> None:
        assert fold_abbreviation("Ælfc.") == fold_abbreviation("AElfc.")
        assert fold_abbreviation("Ælfc.") == fold_abbreviation("Aelfc.")
        assert fold_abbreviation("Ǣlfc.") == fold_abbreviation("aelfc")

    def test_marks_are_ignored(self) -> None:
        assert fold_abbreviation("Gú.") == fold_abbreviation("Gü.")

    def test_trailing_semicolon_is_dropped(self) -> None:
        assert fold_abbreviation("Exon.;") == fold_abbreviation("Exon.")


class TestLoading:
    def test_entities_are_unescaped(self, index: AbbreviationIndex) -> None:
        (record,) = index.lookup("Ælfc. Gr.")
        assert record.heading == "Ælfc. Gr."
        assert record.text.startswith("Ælfric's Grammar")

    def test_records_keep_file_position(self, index: AbbreviationIndex) -> None:
        assert [r.position for r in index.records[:2]] == [0, 1]

    def test_default_path_is_a_setting(self) -> None:
        settings = Settings()
        assert settings.abbreviations_file == (
            "data/bosworth_and_toller_abbreviations.json"
        )

    def test_setting_can_be_overridden(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("BOSLEXICON_ABBREVIATIONS_FILE", "/x/abbr.json")
        assert Settings().abbreviations_file == "/x/abbr.json"


class TestLookup:
    def test_heading_matches(self, index: AbbreviationIndex) -> None:
        (record,) = index.lookup("A.R.")
        assert isinstance(record, Abbreviation)
        assert record.heading == "A. R."

    def test_every_spelling_matches(self, index: AbbreviationIndex) -> None:
        found = index.lookup("Homl. Blick.")
        assert {r.heading for r in found} == {
            "Blickl. Homl. or Homl. Blick.",
            "Homl. Blick.",
        }

    def test_ash_written_two_ways_matches(self, index: AbbreviationIndex) -> None:
        assert index.lookup("AElfc. Gr.") == index.lookup("Ælfc. Gr.")
        assert index.lookup("Aelfc. Gr.")

    def test_repeated_heading_returns_all(self, index: AbbreviationIndex) -> None:
        assert len(index.lookup("Orm.")) == 2

    def test_unknown_returns_empty(self, index: AbbreviationIndex) -> None:
        assert index.lookup("Zzz.") == ()


class TestFindAttribution:
    def test_lowercase_word_is_not_a_capitalised_heading(
        self, index: AbbreviationIndex
    ) -> None:
        assert index.find_attributions("Ic eom mín 3 ágen") == []

    def test_anno_domini_before_a_year_is_not_an_attribution(
        self, index: AbbreviationIndex
    ) -> None:
        assert index.find_attributions("Hér, A. D. 937, Æðelstán cyning") == []

    def test_a_d_before_a_page_reference_is_an_attribution(
        self, index: AbbreviationIndex
    ) -> None:
        found = index.find_attribution("Wynter wakeneþ al my care, A. D. 98, 3.")
        assert found is not None
        assert found.abbreviation.heading == "A. D."

    def test_attribution_must_be_at_the_end(self, index: AbbreviationIndex) -> None:
        assert index.find_attribution("Hé cwæð Orm. 2718 and eft gód is hé.") is None

    def test_further_references_may_follow(self, index: AbbreviationIndex) -> None:
        found = index.find_attribution("Hwæt. Orm. 2718, 2720; ii. 3, and p. 4.")
        assert found is not None
        assert found.abbreviation.heading == "Orm."

    def test_trailing_reference_is_found(self, index: AbbreviationIndex) -> None:
        found = index.find_attribution("His noma wæs mǣre. Blickl. Homl. 219, 4.")
        assert found is not None
        assert found.abbreviation.heading == "Blickl. Homl. or Homl. Blick."

    def test_longest_abbreviation_wins(self, index: AbbreviationIndex) -> None:
        found = index.find_attribution("Nō ic ēow sweord. Exon. Th. 120, 21")
        assert found is not None
        assert "Exon. Th." in found.abbreviation.spellings

    def test_last_attribution_is_the_one_returned(
        self, index: AbbreviationIndex
    ) -> None:
        found = index.find_attribution("worulde wǣpen. Exon. Th. 120, 21 ; Gú. 275.")
        assert found is not None
        assert found.abbreviation.heading == "Gü."

    def test_roman_numeral_reference(self, index: AbbreviationIndex) -> None:
        found = index.find_attribution("Gif hwā. L. Eth. ii. 25")
        assert found is not None
        assert found.abbreviation.heading == "L. Eth. i-ix."

    def test_overlapping_matches_keep_the_longer(self, tmp_path: Path) -> None:
        # "Lchdm." is followed by the roman "iii." and "Lchdm. iii." by
        # "162": the two spans end at different tokens but overlap.
        records = [
            {"heading": "Lchdm.", "spellings": ["Lchdm."], "text": "Leechdoms."},
            {
                "heading": "Lchdm. iii.",
                "spellings": ["Lchdm. iii."],
                "text": "v. Lchdm.",
            },
        ]
        path = tmp_path / "abbreviations.json"
        path.write_text(json.dumps(records), encoding="utf-8")
        found = AbbreviationIndex(path).find_attributions("spræc. Lchdm. iii. 162, 1.")
        assert [(m.start, m.end) for m in found] == [(7, 18)]

    def test_dotless_abbreviation_before_number(self, index: AbbreviationIndex) -> None:
        found = index.find_attribution("Gūðlāc his mōd gerehte, Gú 66.")
        assert found is not None
        assert found.abbreviation.heading == "Gü."

    def test_single_letter_heading_is_not_an_attribution(
        self, index: AbbreviationIndex
    ) -> None:
        assert index.find_attribution("Worlde geweorces, 5415 ; B. 2711.") is None

    def test_word_without_reference_is_not_an_attribution(
        self, index: AbbreviationIndex
    ) -> None:
        assert index.find_attribution("The metres of Orm are long") is None

    def test_word_followed_by_comma_and_number_is_not_one(
        self, index: AbbreviationIndex
    ) -> None:
        assert index.find_attribution("Crist hise name wharrfenn, Orm, 13289.") is None

    def test_no_attribution(self, index: AbbreviationIndex) -> None:
        assert index.find_attribution("Ic hæbbe feste on gemynde,") is None

    def test_all_attributions_have_spans(self, index: AbbreviationIndex) -> None:
        text = "wǣpen. Exon. Th. 120, 21 ; Gú. 275."
        spans = [(m.start, m.end) for m in index.find_attributions(text)]
        assert [text[s:e] for s, e in spans] == ["Exon. Th.", "Gú."]

    def test_leading_bracket_is_not_part_of_span(
        self, index: AbbreviationIndex
    ) -> None:
        text = "hwæt (Met. 7, 31)"
        (match,) = index.find_attributions(text)
        assert text[match.start : match.end] == "Met."


def label(index: AbbreviationIndex, text: str) -> str | None:
    """The first foreign-language label in `text`, or ``None``."""
    found = index.find_language_labels(text)
    return found[0][0] if found else None


class TestFindLanguageLabel:
    def test_icelandic_label(self, index: AbbreviationIndex) -> None:
        text = "(Cf. Icel. Þú hefir mjök stungizk til þessa máls.)"
        assert label(index, text) == "Icel."

    def test_label_followed_by_comma(self, index: AbbreviationIndex) -> None:
        assert label(index, "(Goth, ga-fáhan: x)") == "Goth."

    def test_label_without_spaces(self, index: AbbreviationIndex) -> None:
        assert label(index, "gi-fáhan O.H.Ger. x") == "O. H. Ger."

    def test_every_label_with_its_span(self, index: AbbreviationIndex) -> None:
        text = "(Goth, ga-fáhan: O. Sax. gi-fáhan.)"
        assert index.find_language_labels(text) == [
            ("Goth.", 1, 5),
            ("O. Sax.", 17, 23),  # a final dot is optional, so not spanned
        ]

    def test_named_constant_labels(self, index: AbbreviationIndex) -> None:
        assert label(index, "cf. Lat. caput") == "Lat."
        assert label(index, "cf. M. H. Ger. x") == "M. H. Ger."
        assert label(index, "cf. O. Sax. x") == "O. Sax."

    def test_old_english_dialect_is_not_a_foreign_label(
        self, index: AbbreviationIndex
    ) -> None:
        assert label(index, "the W. S. form hēafod") is None

    def test_case_and_whole_token_matter(self, index: AbbreviationIndex) -> None:
        assert label(index, "a Gothic aurbi") is None
        assert label(index, "goth. lat. icel.") is None
        assert label(index, "Latin glosses") is None

    def test_no_label(self, index: AbbreviationIndex) -> None:
        assert label(index, "Hē wæs Drihtne fylgende.") is None


class TestListEntities:
    def test_yogh_and_acute_suffix_are_unescaped(self, tmp_path: Path) -> None:
        path = tmp_path / "a.json"
        records = [
            {"heading": "Laym.", "spellings": ["Laym."], "text": "La&yogh;amon's Brut"},
            {
                "heading": "L. O. D.",
                "spellings": [],
                "text": "the D&uuml;ns&aelig;-acute;tas",
            },
        ]
        path.write_text(json.dumps(records), encoding="utf-8")
        index = AbbreviationIndex(path)
        assert index.records[0].text == "Laȝamon's Brut"
        assert index.records[1].text == "the Dünsǽtas"


class TestMentionsAndLeading:
    def test_mentions_need_a_dot(self, index: AbbreviationIndex) -> None:
        text = "This homily is printed in Blickl. Homl. and Orm"
        found = [m.abbreviation.heading for m in index.find_mentions(text)]
        assert found == ["Blickl. Homl. or Homl. Blick."]

    def test_mention_before_comma(self, index: AbbreviationIndex) -> None:
        (match,) = index.find_mentions("Canticum, in Exon. Th., q. v.")
        assert "Exon. Th." in match.abbreviation.spellings

    def test_lookup_leading_takes_longest(self, index: AbbreviationIndex) -> None:
        records, matched = index.lookup_leading("Exon. Th. (q.v.).")
        assert matched == "Exon. Th."
        assert records[0].heading.startswith("Exon.")

    def test_lookup_leading_reads_commas_as_dots(
        self, index: AbbreviationIndex
    ) -> None:
        records, _ = index.lookup_leading("Blickl, Homl,")
        assert records

    def test_lookup_leading_unknown(self, index: AbbreviationIndex) -> None:
        assert index.lookup_leading("Hymnarium in Cott.") == ((), "")
