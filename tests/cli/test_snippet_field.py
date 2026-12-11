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
from textual.widgets.text_area import Selection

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
    # Discrete ``enter`` presses stand in for a held key: the key handler is
    # stateless, so each repeat is handled exactly like the first.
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


def test_typed_alias_over_a_selection_replaces_it_and_leaves_a_cursor() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, str]:
        await _reset(pilot, field, "abc")
        field.select_all()
        await pilot.press("alt+t")
        first = field.text
        await pilot.press("x")
        return first, field.text

    assert _run(scenario) == ("þ", "þx")


def test_paste_and_insert_text_over_a_selection_leave_a_cursor() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, str]:
        await _reset(pilot, field, "abc")
        field.select_all()
        field.insert_text("þ")
        await pilot.press("x")
        first = field.text
        await _reset(pilot, field, "abc")
        field.select_all()
        field.post_message(events.Paste("p\nq"))
        await pilot.pause()
        await pilot.press("x")
        return first, field.text

    assert _run(scenario) == ("þx", "p qx")


def test_combining_mark_over_a_selection_composes_onto_the_preceding_letter() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await _reset(pilot, field, "ab")
        field.selection = Selection((0, 1), (0, 2))
        field.insert_text(MACRON)
        return field.text

    assert _run(scenario) == "ā"


def test_ctrl_v_pastes_one_flat_nfc_line() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        pilot.app.copy_to_clipboard("a\nb\tc" + "a" + MACRON)
        await pilot.press("ctrl+v")
        return field.text

    result = _run(scenario)
    assert result == "a b cā"
    assert unicodedata.is_normalized("NFC", result)


def test_load_text_and_the_text_setter_flatten_and_normalise() -> None:
    async def scenario(
        pilot: Pilot[None],  # noqa: ARG001
        field: SnippetField,
    ) -> tuple[str, str]:
        field.text = "ba" + MACRON + "x\r\ny"
        first = field.text
        field.load_text("p\tq\n")
        return first, field.text

    # A prefill replaces each line break and tab with one space; it does not
    # collapse runs, so "\r\n" gives two spaces.
    assert _run(scenario) == ("bāx  y", "p q ")


def test_prefill_keeps_runs_of_spaces_but_paste_collapses_them() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> tuple[str, ...]:
        field.load_text("a  b   c")
        loaded = field.text
        built = SnippetField("x  y").text
        field.move_cursor((0, len(field.text)))
        field.post_message(events.Paste(" p  q"))
        await pilot.pause()
        pasted = field.text
        field.load_text("")
        field.insert_text("m   n")
        return loaded, built, pasted, field.text

    loaded, built, pasted, inserted = _run(scenario)
    assert loaded == "a  b   c"
    assert built == "x  y"
    assert pasted == "a  b   c p q"
    assert inserted == "m n"


def test_control_key_after_alt_a_does_not_compose() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("alt+a", "ctrl+e", "e")
        return field.text

    assert _run(scenario) == "e"


def test_a_pending_mark_is_dropped_when_the_field_loses_focus() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await pilot.press("alt+a")  # dead key, then focus moves away
        pilot.app.query_one("#other").focus()
        await pilot.pause()
        field.focus()
        await pilot.pause()
        await pilot.press("e")
        return field.text

    assert _run(scenario) == "e"


def test_a_pending_mark_is_dropped_by_a_click() -> None:
    async def scenario(pilot: Pilot[None], field: SnippetField) -> str:
        await _reset(pilot, field, "xy")
        await pilot.press("alt+a")
        await pilot.click(SnippetField, offset=(1, 0))
        await pilot.press("e")
        return field.text

    assert MACRON not in _run(scenario)
    assert "ē" not in _run(scenario)


def test_textarea_blur_and_mouse_down_handlers_run_once(monkeypatch) -> None:
    calls: list[str] = []
    real_blur = TextArea._on_blur
    real_down = TextArea._on_mouse_down

    def blur(self, event):
        calls.append("blur")
        return real_blur(self, event)

    async def down(self, event):
        calls.append("down")
        await real_down(self, event)

    monkeypatch.setattr(TextArea, "_on_blur", blur)
    monkeypatch.setattr(TextArea, "_on_mouse_down", down)

    async def scenario(pilot: Pilot[None], field: SnippetField) -> list[str]:
        await _reset(pilot, field, "xy")
        calls.clear()
        await pilot.click(SnippetField, offset=(1, 0))
        await pilot.pause()
        pilot.app.query_one("#other").focus()
        await pilot.pause()
        return list(calls)

    seen = _run(scenario)
    assert seen.count("down") == 1
    assert seen.count("blur") == 1
