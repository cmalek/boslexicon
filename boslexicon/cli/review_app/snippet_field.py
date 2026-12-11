"""A one-line, Old English aware text field for editing a snippet."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from textual.widgets import TextArea

if TYPE_CHECKING:
    from textual import events
    from textual.widgets.text_area import Location

# The alias table below was taken from wyrdcraeft's
# ``wyrdcraeft/services/dictionary/browse_tui.py`` (``_OE_KEY_ALIASES``) at
# wyrdcraeft commit 153ea58cfa52de9288ab1245408d489b164628b3. Textual reports
# the Alt chords and the bare combining characters under these key names
# with ``event.character`` unset (the combining names are what a macOS
# dead-key sends), so they must be recognised by name. Wyrdcraeft's block of
# per-character names built by ``_key_name`` is intentionally omitted: the
# field takes those characters as printable input.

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

#: Each line break above, and the tab, mapped to one space for a prefill.
_PREFILL_SPACES = str.maketrans(dict.fromkeys([*_LINE_BREAKS, "\t"], " "))

#: A run of whitespace, which includes tabs and every line break above.
_WHITESPACE_RUN = re.compile(r"\s+")


def _flatten(text: str) -> str:
    """
    Make ``text`` single-line NFC, collapsing whitespace, for typed input.

    Args:
        text: Pasted or inserted text that may contain tabs, line breaks or
            decomposed letters.

    Returns:
        ``text`` with every run of whitespace, line breaks and tabs
        included, replaced by one space, in NFC.

    """
    return unicodedata.normalize("NFC", _WHITESPACE_RUN.sub(" ", text))


def _one_line(text: str) -> str:
    """
    Make ``text`` single-line NFC without touching its spaces, for a prefill.

    Args:
        text: Text loaded as the field's whole content, such as a snippet of
            a raw line.

    Returns:
        ``text`` with each line break and tab replaced by one space, in NFC.
        Runs of ordinary spaces are kept.

    """
    return unicodedata.normalize("NFC", text.translate(_PREFILL_SPACES))


class SnippetField(TextArea):
    """
    A one-line, soft-wrapped, NFC text field that accepts Old English input.

    The field never holds a line break or a tab: Enter is swallowed, Tab
    moves focus, and pasted or inserted text has each run of whitespace
    collapsed to one space. A prefill (the constructor, ``load_text`` and the
    ``text`` setter) replaces each line break and tab with one space but
    keeps runs of ordinary spaces, so saving a snippet does not change text
    the user did not touch. Every path puts the text in NFC, the prefill
    included: that normalisation is intentional, because the data file is
    NFC. Typed or inserted combining marks compose onto the preceding
    letter. The field adds no key bindings of its own; the owning app binds
    every action key. The lower-level ``insert``, ``replace`` and ``edit``
    calls are the direct document API and are deliberately not filtered.

    Args:
        text: The initial content, normalised on the way in.

    """

    def __init__(self, text: str = "") -> None:
        """
        Build an empty-cursor field holding ``text`` on one line.

        Args:
            text: The initial content, normalised on the way in.

        """
        super().__init__(
            _one_line(text),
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
        if not text:
            return
        selection = self.selection
        if not selection.is_empty:
            self._put_over(text, *sorted((selection.start, selection.end)))
            return
        row, col = self.cursor_location
        if unicodedata.combining(text[0]) and col > 0:
            line = self.document.get_line(row)
            composed = unicodedata.normalize("NFC", line[col - 1] + text)
            self.replace(composed, (row, col - 1), (row, col))
        else:
            self.insert(unicodedata.normalize("NFC", text))

    def _put_over(self, text: str, start: Location, end: Location) -> None:
        """
        Replace the range ``start`` to ``end`` with ``text`` and leave a cursor.

        A leading combining mark composes onto the letter before ``start``.

        Args:
            text: Already single-line text to put in place of the range.
            start: The (row, column) where the range starts.
            end: The (row, column) where the range ends.

        Side Effects:
            Edits the document and puts the cursor after the inserted text.

        """
        row, col = start
        if unicodedata.combining(text[0]) and col > 0:
            text = self.document.get_line(row)[col - 1] + text
            start = (row, col - 1)
        self.replace(
            unicodedata.normalize("NFC", text),
            start,
            end,
            maintain_selection_offset=False,
        )

    def load_text(self, text: str) -> None:
        """
        Load ``text`` as the whole content, on one line in NFC.

        Each line break and tab becomes one space; runs of spaces are kept.
        The ``text`` property setter delegates here.

        Args:
            text: The text to load.

        Side Effects:
            Replaces the document and clears the edit history.

        """
        super().load_text(_one_line(text))

    def action_paste(self) -> None:
        """
        Paste the clipboard as one flat NFC line.

        Side Effects:
            Edits the document unless the field is read-only.

        """
        if not self.read_only:
            self.insert_text(self.app.clipboard)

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

    async def _on_mouse_down(self, event: events.MouseDown) -> None:  # noqa: ARG002
        """
        Drop a pending dead-key mark when the user clicks in the field.

        Textual runs TextArea's own handler as well (it walks the MRO), so
        this one does not call ``super()``.

        Args:
            event: The mouse press.

        Side Effects:
            Clears the pending mark.

        """
        self._pending = None

    def _on_blur(self, event: events.Blur) -> None:  # noqa: ARG002
        """
        Drop a pending dead-key mark when the field loses focus.

        Textual runs TextArea's own handler as well, so this one does not
        call ``super()``.

        Args:
            event: The blur event.

        Side Effects:
            Clears the pending mark.

        """
        self._pending = None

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
