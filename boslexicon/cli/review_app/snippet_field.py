"""A one-line, Old English aware text field for editing a snippet."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from textual.widgets import TextArea

if TYPE_CHECKING:
    from textual import events

# The alias table below was taken from wyrdcraeft's
# ``wyrdcraeft/services/dictionary/browse_tui.py`` (``_OE_KEY_ALIASES``) at
# wyrdcraeft commit 153ea58cfa52de9288ab1245408d489b164628b3. Textual reports
# the Alt chords and the bare combining characters under these key names
# with ``event.character`` unset (the combining names are what a macOS
# dead-key sends), so they must be recognised by name.

#: Key names mapped to the Old English text (or combining mark) they insert.
OE_KEY_ALIASES: dict[str, str] = {
    "alt+apostrophe": "æ",
    "alt+shift+apostrophe": "Æ",
    "alt+d": "ð",
    "alt+shift+d": "Ð",
    "alt+t": "þ",
    "alt+shift+t": "Þ",
    "alt+a": "\u0304",
    "alt+w": "\u0307",
    "combining_macron": "\u0304",
    "combining_dot_above": "\u0307",
}

#: Aliases that wait for the next key and combine with it (dead keys).
_DEAD_KEYS = frozenset({"alt+a", "alt+w"})

#: Characters that would start a new line if they reached the document.
_LINE_BREAKS = frozenset("\n\r\x0b\x0c\x85" + chr(0x2028) + chr(0x2029))

#: A run of whitespace, which includes tabs and every line break above.
_WHITESPACE_RUN = re.compile(r"\s+")


def _flatten(text: str) -> str:
    """
    Make ``text`` single-line NFC.

    Args:
        text: Text that may contain tabs, line breaks or decomposed letters.

    Returns:
        ``text`` with every run of whitespace, line breaks and tabs
        included, replaced by one space, in NFC.

    """
    return unicodedata.normalize("NFC", _WHITESPACE_RUN.sub(" ", text))


class SnippetField(TextArea):
    """
    A one-line, soft-wrapped, NFC text field that accepts Old English input.

    The field never holds a line break or a tab: Enter is swallowed, pasted
    breaks and tabs become one space, and Tab moves focus. Typed or inserted
    combining marks compose onto the preceding letter. The field adds no key
    bindings of its own; the owning app binds every action key.

    Args:
        text: The initial content, normalised on the way in.

    """

    def __init__(self, text: str = "") -> None:
        """
        Build an empty-cursor field holding ``text`` flattened to one line.

        Args:
            text: The initial content, normalised on the way in.

        """
        super().__init__(
            _flatten(text),
            soft_wrap=True,
            tab_behavior="focus",
            show_line_numbers=False,
        )
        #: A combining mark waiting for the next key (set by Alt+a or Alt+w).
        self._pending: str | None = None

    def insert_text(self, text: str) -> None:
        """
        Insert ``text`` at the cursor as typing would.

        The text is flattened to one line, put in NFC, and a leading
        combining mark composes onto the letter before the cursor. A
        non-empty selection is replaced.

        Args:
            text: The text to insert.

        Side Effects:
            Edits the document and moves the cursor past the insertion.

        """
        if text:
            self._put(_flatten(text))

    def _put(self, text: str) -> None:
        """
        Insert ``text``, composing a leading combining mark onto the previous letter.

        Args:
            text: Already single-line text to insert at the cursor.

        Side Effects:
            Edits the document and moves the cursor past the insertion.

        """
        selection = self.selection
        if not selection.is_empty:
            self.replace(unicodedata.normalize("NFC", text), *selection)
            return
        row, col = self.cursor_location
        if unicodedata.combining(text[0]) and col > 0:
            line = self.document.get_line(row)
            composed = unicodedata.normalize("NFC", line[col - 1] + text)
            self.replace(composed, (row, col - 1), (row, col))
        else:
            self.insert(unicodedata.normalize("NFC", text))

    @staticmethod
    def _consume(event: events.Event) -> None:
        """
        Mark ``event`` handled so no other handler or binding sees it.

        Args:
            event: The event to stop.

        Side Effects:
            Stops the event and prevents default handling.

        """
        event.stop()
        event.prevent_default()

    async def _on_key(self, event: events.Key) -> None:
        """
        Handle Enter, Old English aliases and combining marks before TextArea.

        Args:
            event: The key event delivered to the focused field.

        Side Effects:
            May edit the document and set or clear the pending dead-key mark.

        """
        if event.key == "enter" or event.character in _LINE_BREAKS:
            self._consume(event)
            return
        alias = OE_KEY_ALIASES.get(event.key) if event.character is None else None
        typed = event.character if event.is_printable else None
        target = typed or alias
        if self._pending and target:
            self._put(unicodedata.normalize("NFC", target + self._pending))
            self._pending = None
        elif alias and event.key in _DEAD_KEYS:
            self._pending = alias
        elif alias:
            self._put(alias)
        elif typed and unicodedata.combining(typed):
            self._put(typed)
        else:
            self._pending = None
            await super()._on_key(event)
            return
        self._consume(event)

    async def _on_paste(self, event: events.Paste) -> None:
        """
        Insert pasted text flattened to one line in NFC.

        Args:
            event: The paste event delivered to the focused field.

        Side Effects:
            Edits the document and moves the cursor past the pasted text.

        """
        self.insert_text(event.text)
        self._consume(event)
