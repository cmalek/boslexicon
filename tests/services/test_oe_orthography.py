"""Tests for the acute-to-macron spelling of Old English text."""

from __future__ import annotations

import unicodedata

import pytest

from boslexicon.services.oe_orthography import OEOrthography

CONVERTER = OEOrthography()

#: Every acuted vowel and its macron, lower and upper case.
VOWELS = [
    ("á", "ā"),
    ("é", "ē"),
    ("í", "ī"),
    ("ó", "ō"),
    ("ú", "ū"),
    ("ý", "ȳ"),
    ("ǽ", "ǣ"),
    ("Á", "Ā"),
    ("É", "Ē"),
    ("Í", "Ī"),
    ("Ó", "Ō"),
    ("Ú", "Ū"),
    ("Ý", "Ȳ"),
    ("Ǽ", "Ǣ"),
]

#: The four long diphthongs, with the case forms the data has.
DIPHTHONGS = [
    ("eá", "ēa"),
    ("ió", "īo"),
    ("eó", "ēo"),
    ("ié", "īe"),
    ("Eá", "Ēa"),
    ("Ió", "Īo"),
    ("Eó", "Ēo"),
    ("Ié", "Īe"),
    ("eÓ", "ēO"),
    ("EÓ", "ĒO"),
    ("EÁ", "ĒA"),
    ("IÓ", "ĪO"),
    ("IÉ", "ĪE"),
    ("iÉ", "īE"),
]


@pytest.mark.parametrize(("acute", "macron"), VOWELS)
def test_each_acuted_vowel_becomes_its_macron(acute: str, macron: str) -> None:
    assert CONVERTER.to_macrons(f"b{acute}c") == f"b{macron}c"


@pytest.mark.parametrize(("acute", "macron"), VOWELS)
def test_decomposed_input_converts_to_composed_output(acute: str, macron: str) -> None:
    decomposed = unicodedata.normalize("NFD", f"b{acute}c")
    assert decomposed != f"b{acute}c"
    result = CONVERTER.to_macrons(decomposed)
    assert result == f"b{macron}c"
    assert unicodedata.is_normalized("NFC", result)


@pytest.mark.parametrize(("acute", "macron"), DIPHTHONGS)
def test_long_diphthongs_take_the_mark_on_the_first_vowel(
    acute: str, macron: str
) -> None:
    assert CONVERTER.to_macrons(f"s{acute}x") == f"s{macron}x"


def test_decomposed_diphthong_converts() -> None:
    word = unicodedata.normalize("NFD", "seóþan")
    assert CONVERTER.to_macrons(word) == "sēoþan"


def test_diphthong_swap_runs_before_the_generic_rule() -> None:
    # Applying only the generic rule would give "eā" and "iō".
    assert CONVERTER.to_macrons("eáge") == "ēage"
    assert CONVERTER.to_macrons("hió") == "hīo"


def test_non_diphthong_acutes_are_not_swapped() -> None:
    assert CONVERTER.to_macrons("áe") == "āe"
    assert CONVERTER.to_macrons("oé") == "oē"
    assert CONVERTER.to_macrons("ée") == "ēe"
    assert CONVERTER.to_macrons("iá") == "iā"
    assert CONVERTER.to_macrons("ao") == "ao"


def test_a_sentence_converts_word_by_word() -> None:
    assert (
        CONVERTER.to_macrons("Se ðá ánlýpig eáde hí nǽnne")
        == "Se ðā ānlȳpig ēade hī nǣnne"
    )


def test_headword_with_hyphens_and_capitals() -> None:
    assert CONVERTER.to_macrons("ÁN-LÍPIG") == "ĀN-LĪPIG"
    assert CONVERTER.to_macrons("ag-lǽca") == "ag-lǣca"


def test_existing_macrons_are_unchanged() -> None:
    assert CONVERTER.to_macrons("ēa ān-līpig ǣ ȳ") == "ēa ān-līpig ǣ ȳ"


@pytest.mark.parametrize(
    "mark",
    ["̄", "̆", "̈", "̌", "̃", "̨", "̀"],
)
def test_other_combining_marks_are_left_alone(mark: str) -> None:
    text = f"a{mark}b"
    assert CONVERTER.to_macrons(text) == unicodedata.normalize("NFC", text)
    assert "́" not in CONVERTER.to_macrons(text)


def test_other_marks_survive_next_to_an_acute() -> None:
    text = "äá"  # a with diaeresis, a with acute
    assert CONVERTER.to_macrons(text) == "äā"


def test_text_without_marks_and_empty_text_are_unchanged() -> None:
    assert CONVERTER.to_macrons("") == ""
    assert CONVERTER.to_macrons("plain ASCII, þæt ðonne ȝ") == (
        "plain ASCII, þæt ðonne ȝ"
    )


@pytest.mark.parametrize(
    "text",
    ["eáge", "án-lípig, -lýpig", "EÓ eÓ Ié", "ǽ Ǽ", "ēa á", "mínum"],
)
def test_conversion_is_idempotent(text: str) -> None:
    once = CONVERTER.to_macrons(text)
    assert CONVERTER.to_macrons(once) == once


def test_outside_brackets_leaves_the_bracketed_gloss_alone() -> None:
    text = "án-lípig, -lýpig; adj. [án one; hlíp, hlýp]"
    assert (
        CONVERTER.to_macrons_outside_brackets(text)
        == "ān-līpig, -lȳpig; adj. [án one; hlíp, hlýp]"
    )


def test_outside_brackets_handles_several_and_unclosed_brackets() -> None:
    assert CONVERTER.to_macrons_outside_brackets("á [é] í [ó") == "ā [é] ī [ó"
    assert CONVERTER.to_macrons_outside_brackets("[á] é") == "[á] ē"
    assert CONVERTER.to_macrons_outside_brackets("") == ""


def test_output_is_nfc_even_when_a_mark_follows_the_converted_vowel() -> None:
    # e + a-acute + diaeresis: the diphthong swap leaves a + diaeresis behind.
    text = "e\u00e1\u0308"
    once = CONVERTER.to_macrons(text)
    assert unicodedata.is_normalized("NFC", once)
    assert CONVERTER.to_macrons(once) == once


def test_nested_brackets_are_skipped_by_depth() -> None:
    assert CONVERTER.to_macrons_outside_brackets("[é [í] ó] é") == "[é [í] ó] ē"
    assert CONVERTER.to_macrons_outside_brackets("é [á [é") == "ē [á [é"


def test_a_stray_closing_bracket_does_not_open_a_passage() -> None:
    assert CONVERTER.to_macrons_outside_brackets("é] á") == "ē] ā"


def test_a_decomposed_bracketed_passage_is_composed_but_not_converted() -> None:
    text = unicodedata.normalize("NFD", "á [á] é")
    result = CONVERTER.to_macrons_outside_brackets(text)
    assert result == "ā [á] ē"
    assert unicodedata.is_normalized("NFC", result)
