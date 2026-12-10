"""Tests for the Bosworth-Toller entry models."""

import pytest
from pydantic import ValidationError

from boslexicon.models.bt_entry import BTExample, BTInline, BTSense


def _sense() -> BTSense:
    example = BTExample(
        original=[BTInline(text="word")],
        original_lang="ang",
        translation="a word",
        references=["Ll. Th. i. 1"],
    )
    child = BTSense(
        label="a.",
        definition=[BTInline(text="child")],
        examples=[example],
        children=[],
    )
    return BTSense(
        label="I.",
        definition=[BTInline(text="parent")],
        examples=[],
        children=[child],
    )


def test_nested_sense_round_trips() -> None:
    s = _sense()
    assert BTSense.model_validate(s.model_dump()) == s
    assert s.children[0].label == "a."


def test_models_are_frozen() -> None:
    s = _sense()
    with pytest.raises(ValidationError):
        s.label = "x"  # type: ignore[misc]
