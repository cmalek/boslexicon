"""Tests for telling the ge- prefix before a long vowel from a diphthong."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from boslexicon.models.ge_prefix import GeStem, GeStemKind
from boslexicon.services.ge_prefix_lexicon import GePrefixLexicon, GeStemCollector
from boslexicon.services.ge_stem_matcher import GeStemMatcher
from boslexicon.services.oe_orthography import OEOrthography

if TYPE_CHECKING:
    from pathlib import Path

#: Hand-written lines in the shape of data/oe_bt.txt.
LINES = [
    "geahnian@<B>ge-āgnian,</B> -āhnian; p. ode To own, possess@geagnian",
    "geaxian@<B>ge-axian,</B> -ascian; p. ode To ask, learn@geaxian",
    "axian@<B>āxian,</B> v. āscian@axian",
    "ascian@<B>āscian,</B> p. ode To ask@ascian",
    "gearian@<B>ge-ārian,</B> p. ode To honour, spare@gearian",
    "geascian@<B>ge-ǣsce,</B> e; f. An inquiry@geaesce",
    "gear@<B>geār,</B> es; n. A year@gear",
    "geaenan@<B>ge-ǣnan</B> (?) to unite oneself@geaenan",
    "gean@<B>ge-an,</B> v. ge-unnan@gean",
    "geornian@<B>ge-orn,</B> adj. Eager@georn",
    "Some line without a bold headword",
]


@pytest.fixture
def data_file(tmp_path: Path) -> Path:
    path = tmp_path / "oe_bt.txt"
    path.write_text("\n".join(LINES) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def lexicon(data_file: Path) -> GePrefixLexicon:
    return GePrefixLexicon(data_file)


class TestCollector:
    def test_marked_hyphenated_form_is_a_stem(self) -> None:
        stems = GeStemCollector().collect(["ge-āhnian"])
        assert stems == {"ahnian": GeStem(form="ge-āhnian", kind=GeStemKind.MARKED)}

    def test_site_acute_counts_as_marked(self) -> None:
        assert "agnian" in GeStemCollector().collect(["ge-ágnian"])

    def test_variant_tail_takes_the_prefix(self) -> None:
        stems = GeStemCollector().collect(["ge-āgnian", "-āhnian"])
        assert stems["ahnian"].kind is GeStemKind.VARIANT

    def test_unmarked_or_unprefixed_forms_are_not_stems(self) -> None:
        assert GeStemCollector().collect(["ge-an", "geār", "āxian", "ge-ēacnian"]) == {}


class TestLexicon:
    def test_marked_stems_and_variants(self, lexicon: GePrefixLexicon) -> None:
        stems = lexicon.stems
        assert stems["agnian"].kind is GeStemKind.MARKED
        assert stems["ahnian"].kind is GeStemKind.VARIANT
        assert stems["arian"].kind is GeStemKind.MARKED
        assert stems["æsce"].kind is GeStemKind.MARKED

    def test_unmarked_stem_counts_when_marked_elsewhere(
        self, lexicon: GePrefixLexicon
    ) -> None:
        # ge-axian is unmarked in the file, but āxian is marked.
        assert lexicon.stems["axian"].kind is GeStemKind.UNMARKED
        assert lexicon.stems["ascian"].kind is GeStemKind.UNMARKED

    def test_short_or_unprefixed_words_are_not_stems(
        self, lexicon: GePrefixLexicon
    ) -> None:
        assert {"an", "orn", "ar"}.isdisjoint(lexicon.stems)

    def test_file_is_read_once(self, data_file: Path) -> None:
        lexicon = GePrefixLexicon(data_file)
        first = lexicon.stems
        data_file.write_text("", encoding="utf-8")
        assert lexicon.stems is first


class TestMatcher:
    @pytest.fixture
    def stems(self, lexicon: GePrefixLexicon) -> dict[str, GeStem]:
        return dict(lexicon.stems)

    @pytest.mark.parametrize(
        ("token", "how", "stem"),
        [
            ("geáhnian", "exact", "ahnian"),
            ("geáhnode", "skeleton", "ahnian"),
            ("Geágnode", "skeleton", "agnian"),
            ("geágniað", "skeleton", "agnian"),
            ("Geáxode", "skeleton", "axian"),
            ("geácsode", "skeleton", "axian"),
            ("geárode", "skeleton", "arian"),
            ("geáscodon", "skeleton", "ascian"),
        ],
    )
    def test_prefix_reading(
        self, stems: dict[str, GeStem], token: str, how: str, stem: str
    ) -> None:
        match = GeStemMatcher().match(token, stems)
        assert match is not None
        assert (match.how, match.stem) == (how, stem)

    @pytest.mark.parametrize(
        "token",
        ["geár", "geára", "geárum", "geárríme", "geáp", "geómor", "geán", "geánes"],
    )
    def test_diphthong_reading(self, stems: dict[str, GeStem], token: str) -> None:
        assert GeStemMatcher().match(token, stems) is None

    def test_noun_stem_takes_only_a_whole_ending(self) -> None:
        # gēan-dȳne is a compound of gēan, not ge- + a noun stem in -and-.
        stems = {"anda": GeStem(form="ge-ānda", kind=GeStemKind.MARKED)}
        assert GeStemMatcher().match("geándýne", stems) is None
        assert GeStemMatcher().match("geándele", stems) is None
        match = GeStemMatcher().match("geándan", stems)
        assert match is not None
        assert match.how == "skeleton"

    def test_a_may_stand_for_ae_with_two_consonants(self) -> None:
        stems = {"æscian": GeStem(form="ge-ǣscian", kind=GeStemKind.MARKED)}
        assert GeStemMatcher().match("geáscode", stems) is not None

    def test_noun_stem_with_no_ending(self) -> None:
        stems = {"agen": GeStem(form="ge-āgen", kind=GeStemKind.MARKED)}
        assert GeStemMatcher().match("geágn", stems) is not None

    def test_token_without_ge_and_long_vowel_never_matches(
        self, stems: dict[str, GeStem]
    ) -> None:
        assert GeStemMatcher().match("gehnode", stems) is None


class TestOrthography:
    @pytest.fixture
    def bound(self, lexicon: GePrefixLexicon) -> OEOrthography:
        return OEOrthography().with_ge_stems(lexicon.stems)

    def test_prefix_reading_keeps_the_vowel_long(self, bound: OEOrthography) -> None:
        assert bound.to_macrons("Hé hit geáhnode") == "Hē hit geāhnode"
        assert bound.to_macrons("Geáxode") == "Geāxode"

    def test_diphthong_reading_is_unchanged(self, bound: OEOrthography) -> None:
        assert bound.to_macrons("on geáre and geárríme") == "on gēare and gēarrīme"

    def test_without_stems_every_ge_is_a_diphthong(self) -> None:
        assert OEOrthography().to_macrons("geáhnode") == "gēahnode"

    def test_hyphenated_and_other_tokens_are_untouched(
        self, bound: OEOrthography
    ) -> None:
        assert bound.to_macrons("ge-áhnian heáfod") == "ge-āhnian hēafod"

    def test_brackets_and_except_spans_use_the_stems(
        self, bound: OEOrthography
    ) -> None:
        assert bound.to_macrons_outside_brackets("geáhnode [geáhnode]") == (
            "geāhnode [geáhnode]"
        )
        assert bound.to_macrons_except("geáhnode Gú. 3", [(9, 12)]) == (
            "geāhnode Gú. 3"
        )
