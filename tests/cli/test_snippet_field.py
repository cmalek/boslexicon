"""
Pilot tests for :class:`boslexicon.cli.review_app.snippet_field.SnippetField`.

The first nine tests reproduce the nine cases of
``docs/superpowers/spikes/2026-12-09-textarea-spike.py``. No test touches
the network or the repository's data files.
"""

from __future__ import annotations

import asyncio
import unicodedata
from typing import TYPE_CHECKING, Any

from textual import events
from textual.app import App, ComposeResult
from textual.keys import _character_to_key
from textual.widgets import TextArea

from boslexicon.cli.review_app.snippet_field import OE_KEY_ALIASES, SnippetField

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from textual.pilot import Pilot

MACRON = chr(0x0304)
DOT_ABOVE = chr(0x0307)
LS = chr(0x2028)
PS = chr(0x2029)


class _Harness(App[None]):
    """A field followed by a second focusable widget."""

    def compose(self) -> ComposeResult:
        yield SnippetField()
        yield TextArea("other", id="other")


def _run(scenario: Callable[[Pilot[None], SnippetField], Awaitable[Any]]) -> Any:
    """Run ``scenario`` against a focused, empty field and return its result."""

    async def _go() -> Any:
        app = _Harness()
        async with app.run_test(size=(100, 20)) as pilot:
            field = app.query_one(SnippetField)
            field.focus()
            await pilot.pause()
            return await scenario(pilot, field)

    return asyncio.run(_go())


async def _reset(pilot: Pilot[None], field: SnippetField, text: str = "") -> None:
    field.text = text
    field.focus()
    await pilot.pause()


def test_literal_oe_and_greek_characters_are_typed() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("þ", "ð", "æ", "ā", "ǣ", "α", "ω")  # noqa: RUF001
        return field.text

    assert _run(scenario) == "þðæāǣαω"


def test_typed_combining_mark_composes_to_nfc() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("a", MACRON)
        return field.text

    assert _run(scenario) == "ā"


def test_alt_aliases_give_thorn_eth_and_ash() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("alt+t", "alt+d", "alt+apostrophe")
        return field.text

    assert _run(scenario) == "þðæ"


def test_alt_a_then_e_gives_e_macron() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("alt+a", "e")
        return field.text

    assert _run(scenario) == "ē"


def test_paste_is_nfc_and_flat() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        field.post_message(events.Paste("ba" + MACRON + "x\ny  z"))
        await pilot.pause()
        return field.text

    result = _run(scenario)
    assert result == "bāx y z"
    assert unicodedata.is_normalized("NFC", result)


def test_enter_inserts_nothing() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("x", "enter", "y")
        return field.text

    assert _run(scenario) == "xy"


def test_tab_moves_focus_and_inserts_nothing() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, Any]:
        await pilot.press("x", "tab")
        return field.text, pilot.app.focused.id  # type: ignore[union-attr]

    assert _run(scenario) == ("x", "other")


def test_ctrl_e_leaves_text_alone() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, str]:
        await pilot.press("b", "a")
        before = field.text
        await pilot.press("ctrl+e")
        return before, field.text

    before, after = _run(scenario)
    assert after == before == "ba"


def test_alt_a_after_a_letter_composes_onto_the_next_key_only() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("a", "alt+a", "i")
        return field.text

    assert _run(scenario) == "aī"


def test_held_enter_and_crlf_paste_never_add_a_break() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("x", "enter", "enter", "enter", "enter", "ctrl+j", "y")
        field.post_message(
            events.Paste("p\r\nq\rr" + LS + "s" + PS + "t\x85u\x0bv\x0cw\tz\n\n")
        )
        await pilot.pause()
        return field.text

    result = _run(scenario)
    assert result == "xyp q r s t u v w z "
    assert not any(ch in result for ch in "\n\r\t\x0b\x0c\x85" + LS + PS)


def test_combining_key_names_are_in_the_alias_table() -> None:
    assert _character_to_key(MACRON) == "combining_macron"
    assert _character_to_key(DOT_ABOVE) == "combining_dot_above"
    assert OE_KEY_ALIASES["combining_macron"] == MACRON
    assert OE_KEY_ALIASES["combining_dot_above"] == DOT_ABOVE


def test_insert_text_inserts_at_the_cursor_and_composes() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, str]:
        await _reset(pilot, field, "ab")
        field.move_cursor((0, 1))
        field.insert_text("þ")
        first = field.text
        await _reset(pilot, field, "a")
        field.move_cursor((0, 1))
        field.insert_text(MACRON)
        return first, field.text

    assert _run(scenario) == ("aþb", "ā")
