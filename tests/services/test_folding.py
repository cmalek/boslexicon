"""Tests for the text folds the review lookup and match use."""

from __future__ import annotations

import unicodedata

from boslexicon.reconcile import fetch
from boslexicon.services import folding


def test_fold_text_and_fold_headword() -> None:
    assert folding.fold_text("Ðǽre") == folding.fold_text("þære")
    assert folding.fold_text("a b") == "a b"
    assert folding.fold_headword("ge-hende") == "gehende"
    assert folding.fold_headword("Gehende") == "gehende"
    assert folding.fold_headword("ge-hende") == folding.fold_headword("Gehende")
    assert folding.fold_headword("a - b") == "ab"
    assert fetch.ETH_THORN_FOLD is folding.ETH_THORN_FOLD


def test_fold_headword_ascii_spells_ae_th_and_oe_as_record_keys_do() -> None:
    ascii_fold = folding.fold_headword_ascii
    assert ascii_fold("æf-dȳne") == ascii_fold("aefdyne") == "aefdyne"
    assert ascii_fold("cwīðan") == ascii_fold("cwithan") == "cwithan"
    assert ascii_fold("fæþm") == ascii_fold("faethm") == "faethm"
    assert ascii_fold("Ǣr-ildo") == "aerildo"
    assert ascii_fold("Þing") == "thing"
    assert ascii_fold("Sunnan-dœg") == "sunnandoeg"
    assert ascii_fold("ge-hende") == ascii_fold("gehende") == "gehende"
    # Optional letters, doubt marks and quotes in a headword are dropped.
    assert ascii_fold("andet(t)ing") == "andetting"
    assert ascii_fold("sprot[t]") == "sprott"
    assert ascii_fold("and-sacu (?)") == "andsacu"
    assert ascii_fold("'feallend-lic") == "feallendlic"
    # The older fold is unchanged.
    assert folding.fold_headword("æf-dȳne") == "æfdyne"


def test_fold_text_keeps_thorn_and_yogh_and_drops_combining_marks() -> None:
    assert folding.fold_text("Þing") == "þing"
    assert folding.fold_text("þ") == "þ"
    assert folding.fold_text("\u021cear") == "ȝear"  # capital yogh
    assert folding.fold_text("ȝ") != "g"  # yogh is a letter of its own
    decomposed = unicodedata.normalize("NFD", "dǽd sȳ")
    assert decomposed != "dǽd sȳ"
    assert folding.fold_text(decomposed) == folding.fold_text("dǽd sȳ") == "dæd sy"
    assert folding.fold_text("é̄") == "e"  # stacked marks


def test_fold_headword_ascii_keeps_yogh() -> None:
    assert folding.fold_headword_ascii("ȝe-ar") == "ȝear"
