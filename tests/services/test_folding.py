"""Tests for the text folds the review lookup and match use."""

from __future__ import annotations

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
