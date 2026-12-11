"""Tests for the rule deciding whether an untagged example is Old English."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from boslexicon.models.untagged_example import UntaggedTreatment
from boslexicon.services.abbreviation_index import AbbreviationIndex
from boslexicon.services.source_language import SourceLanguageClassifier
from boslexicon.services.untagged_examples import UntaggedExampleRule

if TYPE_CHECKING:
    from pathlib import Path

#: Hand-written records: Old English, Middle English, unknown and reference.
RECORDS = [
    ("Exon. Th.", "Codex Exoniensis, edited by Thorpe."),
    ("Gü.", "Legend of St. Guthlac, from Codex Exoniensis, p. 104."),
    ("Orm.", "The Ormulum, edited by R. M. White."),
    ("Shrn.", "The Shrine, by O. Cockayne."),
    ("Wanl. Cat.", "Wanley's Catalogue of manuscripts."),
    ("Icel.", "Icelandic; the forms are from Cleasby."),
    ("Tynd.", "Tyndal's translation of the Gospels."),
    ("Jul.", "The Liflade of St. Juliana, E.E.T.S."),
    ("Jul.", "The legend of St. Juliana, in Codex Exoniensis, p. 242."),
    ("H. R.", "Legends of the Holy Rood, edited by R. Morris, E.E.T.S., No. 46."),
    ("O. E. Homl.", "Old English Homilies, edited by R. Morris, E.E.T.S."),
    ("Octo Vit. cap.", "A homily De octo vitiis, printed in O. E. Homl. i. 296."),
    ("Chron. Abing.", "Chronicon Monasterii de Abingdon, edited by J. Stevenson."),
    ("A. D.", "Altenglische Dichtungen der MS. Harl. 2253, von K. Böddeker."),
]


@pytest.fixture
def rule(tmp_path: Path) -> UntaggedExampleRule:
    path = tmp_path / "abbreviations.json"
    path.write_text(
        json.dumps([{"heading": h, "spellings": [h], "text": t} for h, t in RECORDS]),
        encoding="utf-8",
    )
    index = AbbreviationIndex(path)
    return UntaggedExampleRule(index, SourceLanguageClassifier(index))


class TestDecide:
    def test_old_english_attribution_converts(self, rule: UntaggedExampleRule) -> None:
        decision = rule.decide("Nō ic ēow sweord. Exon. Th. 120, 21 ; Gú. 275.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_unattributed_example_converts(self, rule: UntaggedExampleRule) -> None:
        decision = rule.decide("Gif hwá synderlíce")
        assert decision.treatment is UntaggedTreatment.CONVERT
        assert decision.reason == "no attribution"

    def test_middle_english_attribution_keeps(self, rule: UntaggedExampleRule) -> None:
        decision = rule.decide("Crist hise name shollde wharrfenn. Orm. 13289.")
        assert decision.treatment is UntaggedTreatment.KEEP
        assert "Orm." in decision.reason

    def test_unknown_language_attribution_is_unresolved(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Hwæt sē. Shrn. 163, 27.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_known_other_language_attribution_keeps(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("And he sayde. Tynd. 3, 4.")
        assert decision.treatment is UntaggedTreatment.KEEP

    def test_spelling_shared_with_an_old_english_work_converts(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Frægn heó hwonan his cyme wǽre, Jul. 259.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_reference_work_attribution_is_unresolved(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Hwæt sē. Wanl. Cat. 27, 9.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_language_label_keeps(self, rule: UntaggedExampleRule) -> None:
        decision = rule.decide("(Cf. Icel. Þú hefir mjök stungizk til þessa máls.)")
        assert decision.treatment is UntaggedTreatment.KEEP
        assert "Icel." in decision.reason

    def test_label_beats_old_english_attribution(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("(Goth, ga-fáhan: O. Sax. gi-fáhan.) Exon. Th. 1, 2")
        assert decision.treatment is UntaggedTreatment.KEEP

    def test_label_only_inside_brackets_converts_outside(
        self, rule: UntaggedExampleRule
    ) -> None:
        text = "In connexion. [Cf. O. H. Ger. heim-bringa] :-- Ne hí ne béoþ"
        decision = rule.decide(text)
        assert decision.treatment is UntaggedTreatment.OUTSIDE_BRACKETS


class TestFixRound1:
    def test_holy_rood_is_old_english(self, rule: UntaggedExampleRule) -> None:
        decision = rule.decide("Hit wæs gedón máre. H. R. 11, 20.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_low_confidence_other_language_is_unresolved(
        self, rule: UntaggedExampleRule
    ) -> None:
        # Octo Vit. is Middle English only by a mention: low confidence.
        decision = rule.decide("Ne bið hé gesǽlig. Octo Vit. cap. 3.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_override_decides(self, tmp_path: Path) -> None:
        path = tmp_path / "abbreviations.json"
        path.write_text(
            json.dumps(
                [{"heading": h, "spellings": [h], "text": t} for h, t in RECORDS]
            ),
            encoding="utf-8",
        )
        overrides = tmp_path / "languages.json"
        overrides.write_text(json.dumps({"Chron. Abing.": "oe"}), encoding="utf-8")
        index = AbbreviationIndex(path)
        rule = UntaggedExampleRule(index, SourceLanguageClassifier(index, overrides))
        decision = rule.decide("Ic Eádwig cyning. Chron. Abing. i. 237, 8.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_anno_domini_is_not_an_attribution(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Hér, A. D. 937, Æðelstán cyning lǽdde fyrde")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_attribution_not_at_the_end_is_ignored(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Hé cwæð Orm. 2718 and eft gód is hé.")
        assert decision.treatment is UntaggedTreatment.CONVERT

    def test_reason_names_every_work_the_spelling_names(
        self, rule: UntaggedExampleRule
    ) -> None:
        decision = rule.decide("Frægn heó hwonan, Jul. 259.")
        assert decision.reason == "attributed to Jul. (Jul.: me, Jul.: oe)"


class TestProtectedSpans:
    def test_attribution_abbreviations_are_protected(
        self, rule: UntaggedExampleRule
    ) -> None:
        text = "wǽpen. Exon. Th. 120, 21 ; Gú. 275."
        spans = rule.protected_spans(text)
        assert [text[s:e] for s, e in spans] == ["Exon. Th.", "Gú."]
