"""
The review screen's key table and its small widgets.

:data:`REVIEW_BINDINGS` is every key of the screen; the action keys bind on
the app and the focus keys on :class:`ReviewScreen`.
"""

from __future__ import annotations

from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Button

#: Old English letters and macron vowels on the first insert row.
OE_LETTERS = ("æ", "þ", "ð", "ȝ", "ā", "ē", "ī", "ō", "ū", "ȳ")

#: Greek letters on the second insert row.
GREEK_LETTERS = tuple("αβγδεζηθικλμνξοπρστυφχψω")

#: Every key of the screen, in footer order: save, the F keys and quit
#: first, so they fit a narrow footer; a Mac keyboard may send media
#: functions for the F keys, and the footer entry is then the way to reach
#: them. Every action key is an app-level priority
#: binding, so it wins over the snippet field's ``TextArea`` keys and over
#: Textual's command palette (``Ctrl+P``). ``Tab`` and ``Shift+Tab`` are
#: ordinary bindings, so focus moves as Textual expects.
REVIEW_BINDINGS: list[BindingType] = [
    Binding("ctrl+s", "save", "save", priority=True),
    Binding("f2", "previous_entry", "prev entry", priority=True),
    Binding("f3", "next_entry", "next entry", priority=True),
    Binding("f4", "toggle_senses", "senses", priority=True),
    Binding("f5", "lookup", "look up", priority=True),
    Binding("f8", "narrow", "narrow", priority=True),
    Binding("f9", "widen", "widen", priority=True),
    Binding("ctrl+q", "quit", "quit", priority=True),
    Binding("ctrl+n", "skip", "skip", priority=True),
    Binding("ctrl+p", "back_to_skipped", "back", priority=True),
    Binding("ctrl+r", "reset", "reset", priority=True),
    Binding("ctrl+l", "whole_line", "line", priority=True),
    Binding("ctrl+o", "open_site", "site", priority=True),
    Binding("tab", "app.focus_next", "pane", key_display="tab"),
    Binding("shift+tab", "app.focus_previous", "pane", key_display="⇧tab"),
]


class InsertButton(Button, can_focus=False):
    """
    A button that types one letter into the snippet field.

    It never takes focus, so the field keeps its cursor.

    Args:
        letter: The text the button inserts.

    """

    def __init__(self, letter: str) -> None:
        """
        Build a compact button labelled with `letter`.

        Args:
            letter: The text the button inserts.

        """
        super().__init__(letter, compact=True, classes="insert")
        #: The text the button inserts.
        self.letter = letter


class RawPane(VerticalScroll):
    """The scrollable raw-line pane; Enter expands or folds it."""

    #: Enter toggles the fold of the raw line.
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "app.toggle_raw", "expand", show=False),
    ]


class ReviewScreen(Screen[None], inherit_bindings=False):
    """
    The app's one screen, without the default screen's hidden keys.

    The default screen binds ``Tab`` and ``Shift+Tab`` hidden, which would
    shadow the app's shown ones in the footer.
    """
