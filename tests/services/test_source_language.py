"""Tests for the classifier of the language of the works abbreviations cite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boslexicon.models.abbreviation import SourceLanguage
from boslexicon.models.source_language_rule import KeywordRule, RuleOutcome
from boslexicon.services.abbreviation_index import AbbreviationIndex, LexiconDataError
from boslexicon.services.source_language import SourceLanguageClassifier
from boslexicon.services.source_language_rules import OE_RULES, KeywordRules
from boslexicon.settings import Settings

OE = SourceLanguage.OE
ME = SourceLanguage.ME


def _classifier(
    tmp_path: Path,
    records: list[tuple[str, str]],
    overrides: dict[str, str] | None = None,
) -> SourceLanguageClassifier:
    path = tmp_path / "abbreviations.json"
    path.write_text(
        json.dumps([{"heading": h, "spellings": [h], "text": t} for h, t in records]),
        encoding="utf-8",
    )
    override_path = None
    if overrides is not None:
        override_path = tmp_path / "overrides.json"
        override_path.write_text(json.dumps(overrides), encoding="utf-8")
    return SourceLanguageClassifier(AbbreviationIndex(path), override_path)


def _verdict(tmp_path: Path, text: str, heading: str = "X. Y."):
    classifier = _classifier(tmp_path, [(heading, text)])
    return classifier.verdict(classifier.index.records[0])


@pytest.mark.parametrize(
    ("text", "language"),
    [
        # Old English: positive evidence of an Anglo-Saxon work.
        ("The Anglo-Saxon Poem of Beowulf, edited by Thorpe.", OE),
        ("Codex Exoniensis. A Collection of poetry, by Thorpe.", OE),
        ("Ælfric's Metrical Lives of Saints, edited by Skeat, E.E.T.S.", OE),
        ("The Old English Version of Bede's Ecclesiastical History, E.E.T.S.", OE),
        ("Leechdoms, Wortcunning, and Starcraft of early England.", OE),
        ("A gloss of Habakkuk, 3, 2-19, contained in the same MS.", OE),
        ("Laws of King Alfred.", OE),
        ("Diplomatarium Anglicum Aevi Saxonici, by Benjamin Thorpe.", OE),
        ("Psalterium Davidis Latino-Saxonicum vetus.", OE),
        ("Daniel, in Thorpe's Cædmon; p. 216.", OE),
        ("The death of Byrhtnoth.", OE),
        # Middle English.
        ("The Ancren Riwle, edited for the Camden Society.", ME),
        ("The Ormulum, edited by R. M. White, Oxford, 1852.", ME),
        ("Laȝamon's Brut, edited by F. Madden.", ME),
        ("Dan Michel's Ayenbite of Inwyt, in the Kentish Dialect, E.E.T.S.", ME),
        ("Sir Ferumbras, edited by S. J. Herrtage, E.E.T.S., No. xxiv.", ME),
        ("Unnamed Middle English MS.", ME),
        ("An Old English Miscellany, edited by R. Morris. E.E.T.S.", ME),
        # Other Germanic languages.
        (
            "Héliand. Herausgegeben von Moritz Heyne. Paderborn, 1866.",
            SourceLanguage.OSAX,
        ),
        ("Heliand. Poema Saxonicum seculi noni.", SourceLanguage.OSAX),
        ("Otfrid's Krist, edited by E. G. Graff.", SourceLanguage.OHG),
        ("Icelandic; the forms are taken from Cleasby.", SourceLanguage.ON),
        ("Gothic; the text is Massmann's.", SourceLanguage.GOTH),
        ("Old Frisian; the forms are from Richthofen.", SourceLanguage.OTHER_GERMANIC),
        # Latin.
        ("Sancti Aldhelmi Opera, edited by J. A. Giles.", SourceLanguage.LAT),
        # Not texts: journals, series and reference works.
        (
            "Anglia, Zeitschrift für Englische Philologie. Halle.",
            SourceLanguage.NOT_A_TEXT,
        ),
        (
            "Englische Studien. Organ für englische Philologie.",
            SourceLanguage.NOT_A_TEXT,
        ),
        ("An Icelandic-English Dictionary, by Cleasby.", SourceLanguage.NOT_A_TEXT),
        ("Deutsche Grammatik von Dr. Jacob Grimm.", SourceLanguage.NOT_A_TEXT),
        (
            "The publications of the Early English Text Society.",
            SourceLanguage.NOT_A_TEXT,
        ),
    ],
)
def test_rules(tmp_path: Path, text: str, language: SourceLanguage) -> None:
    verdict = _verdict(tmp_path, text)
    assert verdict.language is language, verdict.evidence
    assert verdict.evidence


class TestGermanDescriptions:
    """The language of the description does not decide; the work does."""

    def test_kentish_glosses_are_old_english(self, tmp_path: Path) -> None:
        text = (
            "Kentische Glossen des neunten Jahrhunderts, published in Zeitschrift "
            "für deutsches Alterthum, by J. Zupitza."
        )
        assert _verdict(tmp_path, text).language is OE

    def test_anglo_saxon_glosses_described_in_german(self, tmp_path: Path) -> None:
        text = "Die Angelsächsischen Glossen in dem Brüsseler Codex von Aldhelms."
        assert _verdict(tmp_path, text).language is OE

    def test_anglo_saxon_rule_described_in_german(self, tmp_path: Path) -> None:
        text = "Die Angelsächsische Prosabearbeitung der Benedictinerregel."
        assert _verdict(tmp_path, text).language is OE

    def test_harley_2253_is_middle_english(self, tmp_path: Path) -> None:
        # Böddeker's "Altenglische Dichtungen" are the Harley lyrics (c.1340):
        # "altenglisch" in the 19th century included Middle English.
        text = (
            "Altenglische Dichtungen der MS, Härl. 2253, herausgegeben von "
            "K. Boddeker, Berlin, 1878."
        )
        assert _verdict(tmp_path, text).language is ME

    def test_middle_english_legend_described_in_german(self, tmp_path: Path) -> None:
        text = "Die englische Gregorlegende, herausgegeben von F. Schulz."
        assert _verdict(tmp_path, text).language is ME


class TestVersionOfLatinWork:
    def test_anglo_saxon_version_of_latin_work_is_old_english(
        self, tmp_path: Path
    ) -> None:
        text = "An Anglo-Saxon version of the Medicina de Quadrupedis of Placitus."
        assert _verdict(tmp_path, text).language is OE

    def test_latin_title_with_anglo_saxon_paraphrase(self, tmp_path: Path) -> None:
        text = "Libri Psalmorum versio antiqua Latina; cum paraphrasi Anglo-Saxonica."
        assert _verdict(tmp_path, text).language is OE


class TestUnknown:
    def test_no_evidence_is_other_with_low_confidence(self, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path, "Cited by Dr. Bosworth from Lye.")
        assert verdict.language is SourceLanguage.OTHER
        assert verdict.confidence == "low"

    def test_conflicting_evidence_is_low_confidence(self, tmp_path: Path) -> None:
        text = "Vocabularium Anglo-Saxonicum, opera Th. Benson, Oxoniae, 1701."
        verdict = _verdict(tmp_path, text)
        assert verdict.language is SourceLanguage.NOT_A_TEXT
        assert verdict.confidence == "low"


class TestCrossReferences:
    def test_equals_reference_inherits(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("L. Ælfc. P.", "Ælfric's Pastoral Epistle."),
                ("Ælf. Ep.", "= L. Ælfc. P. (q.v.)."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is OE
        assert verdict.resolved_via == "L. Ælfc. P."

    def test_v_reference_inherits(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [("Ayenb.", "Dan Michel's Ayenbite of Inwyt."), ("Ayb.", "v. Ayenb.")],
        )
        assert classifier.verdict(classifier.index.records[1]).language is ME

    def test_see_reference_inherits(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Grm. A. u. E.", "Andreas und Elene, Grimm."),
                ("Elen. Grm.", "See Grm. A. u. E."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.resolved_via == "Grm. A. u. E."

    def test_preceding_reference(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Ælfc. Gen.", "The Anglo-Saxon preface to Genesis."),
                ("Exod.", "v. preceding."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is OE
        assert verdict.resolved_via == "Ælfc. Gen."

    def test_language_label_reference(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [("Icel.", "Icelandic; Cleasby."), ("O. Nrs.", "v. Icel.")],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is SourceLanguage.ON

    def test_cycle_is_guarded(self, tmp_path: Path) -> None:
        classifier = _classifier(tmp_path, [("Aa.", "v. Bb."), ("Bb.", "= Aa.")])
        verdict = classifier.verdict(classifier.index.records[0])
        assert verdict.language is SourceLanguage.OTHER
        assert verdict.confidence == "low"
        assert any("cycle" in e for e in verdict.evidence)

    def test_unresolved_reference_falls_back_to_rules(self, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path, "v. Nowhere.")
        assert verdict.language is SourceLanguage.OTHER
        assert verdict.confidence == "low"


class TestOverrides:
    def test_override_beats_rules(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [("Orm.", "The Ormulum, edited by White.")],
            overrides={"Orm.": "lat"},
        )
        verdict = classifier.verdict(classifier.index.records[0])
        assert verdict.language is SourceLanguage.LAT
        assert verdict.evidence == ("override",)

    def test_bad_override_language_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(LexiconDataError, match="klingon") as error:
            _classifier(tmp_path, [("Orm.", "x")], overrides={"Orm.": "klingon"})
        assert "languages" in str(error.value) or ".json" in str(error.value)

    def test_a_non_string_override_value_is_an_error_not_a_traceback(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(LexiconDataError, match="override for 'Orm.'"):
            _classifier(tmp_path, [("Orm.", "x")], overrides={"Orm.": ["oe"]})  # type: ignore[dict-item]

    def test_the_shipped_overrides_name_real_headings(self) -> None:
        settings = Settings()
        classifier = SourceLanguageClassifier(
            AbbreviationIndex(Path(settings.abbreviations_file)),
            Path(settings.abbreviation_languages_file),
        )
        assert not classifier.warnings
        by_heading = {
            r.heading.strip(): classifier.verdict(r).language
            for r in classifier.index.records
        }
        assert by_heading["Chron. Abing."] is SourceLanguage.OE
        assert by_heading["Octo Vit. cap[it]."] is SourceLanguage.OE

    @pytest.mark.parametrize("content", ["[1, 2]", "{not json", '"oe"'])
    def test_override_file_must_be_a_json_object(
        self, tmp_path: Path, content: str
    ) -> None:
        path = tmp_path / "abbreviations.json"
        path.write_text(json.dumps([{"heading": "Orm.", "text": "Ormulum."}]))
        overrides = tmp_path / "bad-overrides.json"
        overrides.write_text(content, encoding="utf-8")
        with pytest.raises(LexiconDataError, match=r"bad-overrides\.json"):
            SourceLanguageClassifier(AbbreviationIndex(path), overrides)

    def test_override_for_no_heading_is_a_warning(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path, [("Orm.", "Ormulum.")], overrides={"Orm.": "me", "Nope.": "oe"}
        )
        assert len(classifier.warnings) == 1
        assert "'Nope.'" in classifier.warnings[0]
        assert "matches no heading" in classifier.warnings[0]

    def test_missing_override_file_means_none(self, tmp_path: Path) -> None:
        path = tmp_path / "abbreviations.json"
        path.write_text(json.dumps([{"heading": "Orm.", "text": "Ormulum."}]))
        classifier = SourceLanguageClassifier(
            AbbreviationIndex(path), tmp_path / "missing.json"
        )
        assert classifier.verdict(classifier.index.records[0]).language is ME

    def test_override_path_is_a_setting(self) -> None:
        assert Settings().abbreviation_languages_file == (
            "data/abbreviation_languages.json"
        )


class TestVerdicts:
    def test_verdict_of_each_record(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path, [("Orm.", "The Ormulum."), ("B.", "Beowulf.")]
        )
        records = classifier.index.records
        assert [classifier.verdict(r).language for r in records] == [ME, OE]


class TestRefinements:
    """Rules added after reviewing the classifier's verdicts on the real list."""

    def test_heading_listed_as_language_and_as_reference(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Grff.", "Althochdeutscher Sprachschatz von Graff."),
                ("O. H. Ger.", "Old High German, v. Grff."),
                ("O. H. Ger.", "v. Grff."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[2])
        assert verdict.language is SourceLanguage.OHG

    def test_same_heading_fallback(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Boutr. Scrd.", "Screadunga. Anglo-Saxonica inedita."),
                ("Boutr. Scrd.", "Screadunga, edited by Bouterwek."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is OE
        assert verdict.confidence == "low"

    def test_mention_in_shelfmark_is_skipped(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Jul.", "The Liflade of St. Juliana."),
                ("Hymn. Lye", "Hymnarium in Cott. MS. Jul. A. 6."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is SourceLanguage.OTHER

    def test_mentioned_work_fallback(self, tmp_path: Path) -> None:
        classifier = _classifier(
            tmp_path,
            [
                ("Homl. Th.", "The Homilies of Ælfric."),
                ("S. de F.", "This homily is printed Homl. Th. i. 274."),
            ],
        )
        verdict = classifier.verdict(classifier.index.records[1])
        assert verdict.language is OE
        assert verdict.resolved_via == "Homl. Th."

    def test_see_inside_a_word_is_no_cross_reference(self, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path, "Seefahrer, in the Codex Exoniensis, p. 306.")
        assert verdict.language is OE
        assert verdict.confidence == "high"

    def test_old_saxon_is_not_anglo_saxon_evidence(self, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path, "The Old Saxon poem of the Heliand.")
        assert verdict.language is SourceLanguage.OSAX
        assert verdict.confidence == "high"

    def test_glosses_published_in_a_journal_are_texts(self, tmp_path: Path) -> None:
        text = (
            "Angelsächsische Glossen, von Bouterwek mitgetheilt in Haupts Zeitschrift."
        )
        assert _verdict(tmp_path, text).language is OE

    def test_the_dictionary_means_this_dictionary(self, tmp_path: Path) -> None:
        text = "In the earlier part of the Dictionary several glossaries are cited."
        assert _verdict(tmp_path, text).language is OE

    def test_thwaites_heptateuch_is_old_english(self, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path, "Numbers, in Thwaites' Heptateuch.")
        assert verdict.language is OE

    def test_old_english_alone_is_weak_middle_english(self, tmp_path: Path) -> None:
        text = "Nugae Poeticae. Select pieces of Old English popular poetry."
        verdict = _verdict(tmp_path, text)
        assert verdict.language is ME
        assert verdict.confidence == "low"


class TestRuleModels:
    def test_rule_models_live_in_models(self) -> None:
        assert all(isinstance(rule, KeywordRule) for rule in OE_RULES)
        outcome = KeywordRules().decide("The Blickling Homilies.")
        assert isinstance(outcome, RuleOutcome)
        assert outcome.language is SourceLanguage.OE
