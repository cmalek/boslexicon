"""
Hold which site entry the review screen's left pane shows, and render it.

An :class:`EntryBrowser` keeps one
:class:`~boslexicon.services.entry_provider.EntryView`, the index of the
entry on show and whether its senses are expanded. It renders through
:mod:`boslexicon.cli.review_app.entry_pane` and never loads anything itself.
"""

from __future__ import annotations

from math import floor
from typing import TYPE_CHECKING, Protocol

from rich.text import Text

from boslexicon.cli.review_app.entry_pane import render_entry, render_no_entry
from boslexicon.models.entry_ranking import CLOSE_CALL_RANKS

if TYPE_CHECKING:
    from boslexicon.reconcile.ledger import Failure
    from boslexicon.services.entry_provider import EntryView

#: The site page of an entry, filled with its six-digit id.
ENTRY_URL = "https://bosworthtoller.com/{entry_id}"

#: Marks the two best-scoring entries when their scores are almost equal.
CLOSE_CALL_MARK = "close call"

#: Float noise allowed before flooring a score to a whole percent.
_PERCENT_EPSILON = 1e-9


class EntryProviderLike(Protocol):
    """
    What the app needs from an entry provider.

    :class:`~boslexicon.services.entry_provider.EntryProvider` satisfies
    it; tests pass a fake.
    """

    def for_row(self, failure: Failure) -> EntryView:
        """
        Build the entry view for a row from cached pages only.

        Args:
            failure: The ledger row on show.

        Returns:
            The entries to show.

        """
        ...  # pragma: no cover

    def lookup(
        self, failure: Failure, headword: str, key: str | None = None
    ) -> EntryView:
        """
        Look the row's entry up by headword; may go online and block.

        The app calls this on a worker thread. The real provider records
        the ids it finds in ``ledger.json`` from that thread, so the app
        refuses a save (the other ledger writer) until the lookup returns.

        Args:
            failure: The ledger row on show.
            headword: The query: the line's own bold headword, or its key.
            key: The line's record key, also accepted as a match.

        Returns:
            The entries found.

        """
        ...  # pragma: no cover


class EntryBrowser:
    """
    Step through the entries of one :class:`EntryView`.

    Stepping clamps at the first and last entry. Showing a new view returns
    to its first entry and keeps the expanded setting.
    """

    def __init__(self) -> None:
        """Start with nothing to show."""
        #: The view on show, or ``None`` before the first :meth:`show`.
        self._view: EntryView | None = None
        #: The 0-based index of the entry on show.
        self._index = 0
        #: Whether every sense is shown in full.
        self.expanded = False

    def show(self, view: EntryView | None) -> None:
        """
        Show `view` from its first entry.

        Args:
            view: The entries to show, or ``None`` to show nothing.

        """
        self._view = view
        self._index = 0

    def step(self, delta: int) -> bool:
        """
        Move to another entry, clamped to the view.

        Args:
            delta: ``-1`` for the previous entry, ``1`` for the next.

        Returns:
            Whether the entry on show changed.

        """
        count = self.count
        target = min(max(self._index + delta, 0), max(count - 1, 0))
        changed = target != self._index
        self._index = target
        return changed

    def toggle_expanded(self) -> None:
        """Switch between the matched sense only and every sense in full."""
        self.expanded = not self.expanded

    @property
    def count(self) -> int:
        """
        Count the entries in the view.

        Returns:
            The number of readable entries, ``0`` with no view.

        """
        return 0 if self._view is None else len(self._view.entries)

    @property
    def entry_id(self) -> str | None:
        """
        Name the entry on show.

        Returns:
            Its six-digit id, or ``None`` when no entry is shown.

        """
        if self._view is None or not self._view.entries:
            return None
        return self._view.entries[self._index].entry_id

    @property
    def url(self) -> str | None:
        """
        Give the site page of the entry on show.

        Returns:
            The page URL, or ``None`` when no entry is shown.

        """
        entry_id = self.entry_id
        return None if entry_id is None else ENTRY_URL.format(entry_id=entry_id)

    def title(self) -> str:
        """
        Name the entry on show and its place among the view's entries.

        Returns:
            ``entry N of M · <id> · <headword>``, or ``no entry``. With
            several candidates it ends in ``· P% match`` (the score
            floored to a whole percent) and, on the two best entries when
            their scores are close, ``· close call``.

        """
        if self._view is None or not self._view.entries:
            return "no entry"
        entry = self._view.entries[self._index]
        title = (
            f"entry {self._index + 1} of {self.count}"
            f" · {entry.entry_id} · {entry.headword}"
        )
        return title + self._badge()

    def _badge(self) -> str:
        """
        Format the match score and close-call marker of the entry on show.

        Returns:
            The header suffix, empty for a single candidate or a view
            without scores.

        """
        view = self._view
        if view is None or self.count < CLOSE_CALL_RANKS:
            return ""
        if self._index >= len(view.scores) or view.scores[0] <= 0:
            return ""
        percent = floor(view.scores[self._index] * 100 + _PERCENT_EPSILON)
        badge = f" · {percent}% match"
        if view.close_call and self._index < CLOSE_CALL_RANKS:
            badge += f" · {CLOSE_CALL_MARK}"
        return badge

    def body(self) -> Text:
        """
        Render the entry on show.

        Returns:
            The rendered entry, the view's problem in words, or empty text
            with no view.

        """
        if self._view is None:
            return Text()
        if not self._view.entries:
            return render_no_entry(self._view.problem or "")
        entry = self._view.entries[self._index]
        match = self._view.matches[self._index]
        return render_entry(entry, match, expanded=self.expanded)
