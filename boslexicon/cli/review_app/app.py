"""
The two-pane snippet review screen of ADR 0004.

:class:`ReviewApp` is display and wiring only: every decision belongs to the
injected :class:`~boslexicon.services.review_session.ReviewSession` and the
injected entry provider. The header and reason strip are rendered by
:mod:`~boslexicon.cli.review_app.header`, the entry pane's state lives in
:class:`~boslexicon.cli.review_app.entry_browser.EntryBrowser`, and the key
table is :data:`REVIEW_BINDINGS`.
"""

from __future__ import annotations

import webbrowser
from functools import partial
from typing import TYPE_CHECKING, ClassVar

from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, ProgressBar, Static
from textual.widgets.text_area import Selection
from textual.worker import Worker, WorkerState

from boslexicon.cli.review_app.entry_browser import EntryBrowser, EntryProviderLike
from boslexicon.cli.review_app.header import Counts, render_header, render_reasons
from boslexicon.cli.review_app.layout import (
    GREEK_LETTERS,
    OE_LETTERS,
    REVIEW_BINDINGS,
    InsertButton,
    RawPane,
    ReviewScreen,
)
from boslexicon.cli.review_app.raw_pane import render_raw
from boslexicon.cli.review_app.reasons import REASON_WORDS, reason_words
from boslexicon.cli.review_app.snippet_field import SnippetField
from boslexicon.cli.review_app.theme import WYRDCRAEFT_THEME, WYRDCRAEFT_THEME_NAME
from boslexicon.services.review_session import LedgerWriteFailed

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.binding import BindingType
    from textual.screen import Screen

    from boslexicon.reconcile.ledger import Failure
    from boslexicon.services.entry_provider import EntryView
    from boslexicon.services.review_session import ReviewSession, ReviewStep

__all__ = ["REASON_WORDS", "REVIEW_BINDINGS", "EntryProviderLike", "ReviewApp"]

#: The status shown while an ``F5`` lookup runs.
LOOKING_UP = "looking up…"

#: The status when ``Ctrl+S`` is pressed during a lookup.
SAVE_WAITS = "lookup running — saving waits until it finishes"

#: The status when ``F5`` is pressed during a lookup.
STILL_RUNNING = "a lookup is still running"

#: The status when a save wrote the data file but not the ledger.
HALF_SAVED = (
    "the data file was written but the ledger was not updated ({error}) — "
    "run `resolve` again to repair; do not save this line again"
)

#: The status when a save failed before the data file was written.
NOT_SAVED_UNCHANGED = "not saved — the data file was not changed: {error}"

#: The status line's first message.
WELCOME = "Ctrl+Q quits"


class ReviewApp(App[None], inherit_bindings=False):
    """
    The snippet review screen: header, two panes, the field and the footer.

    ``lookup`` is called only from ``F5`` and only on a worker thread; the
    entry pane at each step is filled from ``for_row``. A window change
    (``F8``, ``F9``, ``Ctrl+L``) prefills the field again and discards an
    unsaved edit, and says so in the status line.

    Args:
        session: The review queue to walk.
        entries: Supplies the parsed site entries for a row.

    """

    #: The command palette is off: ``Ctrl+P`` goes back.
    ENABLE_COMMAND_PALETTE = False

    #: The screen's key table.
    BINDINGS: ClassVar[list[BindingType]] = REVIEW_BINDINGS

    #: The screen's layout.
    CSS = """
    #header { height: auto; padding: 0 1; background: $surface; }
    #progress { height: 1; padding: 0 1; }
    #progress Bar { width: 1fr; }
    #reasons { height: auto; max-height: 4; padding: 0 1; color: $text-muted; }
    #panes { height: 1fr; }
    #entry-pane, #raw-pane { width: 1fr; border: round $border-blurred; }
    #entry-pane:focus, #raw-pane:focus { border: round $border; }
    #field { height: 6; }
    .insert-row { height: 1; }
    InsertButton { min-width: 3; width: 3; height: 1; }
    #status { height: 1; padding: 0 1; color: $primary; }
    """

    def __init__(self, session: ReviewSession, entries: EntryProviderLike) -> None:
        """
        Store the collaborators; nothing is read until the app mounts.

        Args:
            session: The review queue to walk.
            entries: Supplies the parsed site entries for a row.

        """
        super().__init__()
        #: The review queue to walk.
        self._session = session
        #: Supplies the parsed site entries for a row.
        self._entries = entries
        #: The step on show, or ``None`` when nothing is left.
        self._step: ReviewStep | None = None
        #: The row the entry pane was last filled for.
        self._entry_row: Failure | None = None
        #: Which entry the left pane shows.
        self._browser = EntryBrowser()
        #: Whether the raw pane shows the whole line unfolded.
        self._raw_expanded = False
        #: A status shown in the header while work runs, such as a lookup.
        self._busy: str | None = None

    def compose(self) -> ComposeResult:
        """
        Lay out the screen top to bottom.

        Yields:
            The header, progress bar, reason strip, panes, field, insert
            rows, status line and footer.

        """
        yield Static(id="header")
        yield ProgressBar(id="progress", show_eta=False)
        yield Static(id="reasons")
        with Horizontal(id="panes"):
            with VerticalScroll(id="entry-pane"):
                yield Static(id="entry")
            with RawPane(id="raw-pane"):
                yield Static(id="raw")
        field = SnippetField()
        field.id = "field"
        yield field
        for letters in (OE_LETTERS, GREEK_LETTERS):
            with Horizontal(classes="insert-row"):
                for letter in letters:
                    yield InsertButton(letter)
        # Statuses carry error text from the system; show it literally.
        yield Static(id="status", markup=False)
        yield Footer(compact=True)

    def get_default_screen(self) -> Screen[None]:
        """
        Use :class:`ReviewScreen` as the one screen.

        Returns:
            A new :class:`ReviewScreen`.

        """
        return ReviewScreen()

    @property
    def field(self) -> SnippetField:
        """
        Return the snippet field.

        Returns:
            The screen's one :class:`SnippetField`.

        """
        return self.query_one(SnippetField)

    def on_mount(self) -> None:
        """Apply the theme, show the first step and focus the field."""
        self.register_theme(WYRDCRAEFT_THEME)
        self.theme = WYRDCRAEFT_THEME_NAME
        self._refresh_step(WELCOME)
        self.field.focus()

    # Showing a step ------------------------------------------------------

    def _refresh_step(self, status: str = "") -> None:
        """
        Read the session's current step and redraw everything for it.

        Args:
            status: The message for the status line.

        """
        self._step = self._session.current
        self._raw_expanded = False
        self._show_header()
        self.query_one("#reasons", Static).update(render_reasons(self._step))
        self._show_raw()
        self._load_entries()
        self._prefill()
        if self._step is None:
            finished = "nothing left to review — Ctrl+Q quits"
            status = f"{status} — {finished}" if status else finished
        self._set_status(status)

    def _show_header(self) -> None:
        """Redraw the header line and the progress bar."""
        session = self._session
        counts = Counts(session.completed, session.skipped, session.remaining)
        self.query_one("#header", Static).update(
            render_header(self._step, session.flag, counts, busy=self._busy)
        )
        self.query_one(ProgressBar).update(
            total=max(counts.total, 1), progress=counts.done
        )

    def _show_raw(self) -> None:
        """Redraw the raw-line pane for the current step."""
        pane = self.query_one("#raw-pane", RawPane)
        raw = self.query_one("#raw", Static)
        step = self._step
        if step is None:
            pane.border_title = "raw line"
            raw.update("")
            return
        line = step.failures[0].raw_line
        number = "?" if step.line_number is None else step.line_number
        fold = "expanded" if self._raw_expanded else "Enter expands"
        pane.border_title = f"raw line {number} · {fold}"
        raw.update(
            render_raw(
                line,
                self._session.flag,
                step.window.offsets,
                expanded=self._raw_expanded,
            )
        )

    def _load_entries(self) -> None:
        """Fill the entry pane from cached pages when the row changed."""
        row = None if self._step is None else self._step.failures[0]
        if row == self._entry_row:
            return
        self._entry_row = row
        self._browser.show(None if row is None else self._entries.for_row(row))
        self._show_entry()

    def _show_entry(self) -> None:
        """Redraw the entry pane from the browser."""
        pane = self.query_one("#entry-pane", VerticalScroll)
        pane.border_title = self._browser.title()
        self.query_one("#entry", Static).update(self._browser.body())
        pane.scroll_home(animate=False)

    def _prefill(self) -> None:
        """Load the step's snippet into the field with the flag selected."""
        field = self.field
        if self._step is None:
            field.load_text("")
            field.read_only = True
            field.border_title = "snippet"
            return
        field.read_only = False
        field.load_text(self._step.snippet)
        whole = self._step.window.start == 0 and self._step.window.end == len(
            self._step.failures[0].raw_line
        )
        field.border_title = "whole line" if whole else "snippet"
        flag = self._session.flag
        # Select the row's own flag: an earlier copy in the window may be one
        # that was skipped or is not flagged any more.
        at = self._step.failures[0].offset - self._step.window.start
        if field.text[at : at + len(flag)] != flag:
            at = field.text.find(flag)
        if at >= 0:
            end = at + len(flag)
            field.selection = Selection((0, at), (0, end))

    def _set_status(self, message: str) -> None:
        """
        Show `message` in the status line.

        Args:
            message: The text to show.

        """
        self.query_one("#status", Static).update(message)

    # Queue actions -------------------------------------------------------

    def action_save(self) -> None:
        """Save the field over the current window, or show why not."""
        if self._step is None:
            return
        if self._busy is not None:
            # The provider's lookup writes ``ledger.json`` on the worker
            # thread; a save writes it too, so it waits rather than race.
            self._set_status(SAVE_WAITS)
            return
        try:
            result = self._session.save(self.field.text, expected=self._step)
        except LedgerWriteFailed as exc:
            self._after_failed_save(HALF_SAVED.format(error=exc))
            return
        except Exception as exc:  # noqa: BLE001
            # Deliberately broad: whatever failed before the data file was
            # written must not take the screen down with the edit on it.
            self._after_failed_save(NOT_SAVED_UNCHANGED.format(error=exc))
            return
        if result.ok:
            self._refresh_step(f"saved — {result.dropped} cleared")
        elif result.reason == "stale":
            self._refresh_step(f"not saved: {reason_words(result.reason)}")
        else:
            self._set_status(f"not saved: {reason_words(result.reason)}")

    def _after_failed_save(self, message: str) -> None:
        """
        Report a save that raised, and redraw when the step moved on.

        A save whose ledger update failed leaves the session on another
        step, so the screen must follow it; a save that failed before the
        file write leaves the step, and the edit in the field, in place.

        Args:
            message: The status to show.

        """
        try:
            stayed = self._step is not None and self._session.is_current(self._step)
        except Exception:  # noqa: BLE001
            # The ledger or the data file cannot be read now: keep the screen
            # as it is rather than crash with the message unshown.
            stayed = True
        if stayed:
            self._set_status(message)
        else:
            self._refresh_step(message)

    def action_skip(self) -> None:
        """Skip the current step for this session."""
        if self._step is None:
            return
        self._session.skip()
        self._refresh_step("skipped")

    def action_back_to_skipped(self) -> None:
        """Bring back the most recently skipped step."""
        if self._session.back():
            self._refresh_step("back to the last skipped flag")
        else:
            self._set_status("nothing skipped to go back to")

    def action_reset(self) -> None:
        """Return the window and the field to the step's original snippet."""
        if self._step is None:
            return
        self._session.reset()
        self._refresh_step("snippet reset")

    def _change_window(self, change: Callable[[], None]) -> None:
        """
        Apply a window change and prefill the field again.

        Args:
            change: The session method to call, such as
                ``self._session.narrow``.

        """
        if self._step is None:
            return
        change()
        self._refresh_step("snippet reset to new window")

    def action_narrow(self) -> None:
        """Show less context around the flag."""
        self._change_window(self._session.narrow)

    def action_widen(self) -> None:
        """Show more context around the flag."""
        self._change_window(self._session.widen)

    def action_whole_line(self) -> None:
        """Switch between the window and the whole line."""
        self._change_window(self._session.toggle_whole_line)

    # Pane actions --------------------------------------------------------

    def action_toggle_raw(self) -> None:
        """Expand or fold the raw-line pane."""
        if self._step is None:
            return
        self._raw_expanded = not self._raw_expanded
        self._show_raw()

    def action_previous_entry(self) -> None:
        """Show the previous recorded entry."""
        if self._browser.step(-1):
            self._show_entry()

    def action_next_entry(self) -> None:
        """Show the next recorded entry."""
        if self._browser.step(1):
            self._show_entry()

    def action_toggle_senses(self) -> None:
        """Expand or collapse every sense of the entry on show."""
        self._browser.toggle_expanded()
        self._show_entry()

    def action_open_site(self) -> None:
        """
        Open the entry on show in the web browser.

        Side Effects:
            Asks the system browser to open the page; nothing when no entry
            is shown.

        """
        url = self._browser.url
        if url is None:
            self._set_status("no entry to open")
            return
        webbrowser.open(url)
        self._set_status(f"opened {url}")

    # Lookup --------------------------------------------------------------

    def action_lookup(self) -> None:
        """
        Look the row's entry up on a worker thread.

        The provider's ``lookup`` may go online and records the ids it finds
        in ``ledger.json`` from the worker thread, so ``Ctrl+S`` (the only
        other ledger writer) is refused until it finishes. One lookup runs
        at a time.

        """
        if self._step is None:
            return
        if self._busy is not None:
            self._set_status(STILL_RUNNING)
            return
        self._busy = LOOKING_UP
        self._show_header()
        self._set_status(LOOKING_UP)
        step = self._step
        work = partial(
            self._lookup_thread, step.failures[0], step.lookup_word, step.headword
        )
        self.run_worker(work, thread=True, group="lookup", exit_on_error=False)

    def _lookup_thread(self, failure: Failure, headword: str, key: str) -> None:
        """
        Run the provider's lookup and hand the result to the app thread.

        Args:
            failure: The row to look up.
            headword: The query: the line's own bold headword, or its key.
            key: The line's record key, also accepted as a match.

        """
        try:
            view = self._entries.lookup(failure, headword, key)
        except Exception as exc:  # noqa: BLE001
            # Deliberately broad: an error escaping a worker thread would
            # leave the lookup marked as running for the rest of the session.
            self._from_thread(self._lookup_failed, str(exc))
            return
        self._from_thread(self._lookup_done, failure, view)

    def _from_thread(self, callback: object, *args: object) -> None:
        """
        Call `callback` on the app thread, unless the app has stopped.

        Args:
            callback: The method to call.
            args: Its arguments.

        """
        try:
            self.call_from_thread(callback, *args)  # type: ignore[arg-type]
        except RuntimeError:
            return

    def _lookup_done(self, failure: Failure, view: EntryView) -> None:
        """
        Show a finished lookup when its row is still on show.

        Args:
            failure: The row the lookup was for.
            view: The entries found.

        """
        self._busy = None
        self._show_header()
        if self._step is None or self._step.failures[0] != failure:
            self._set_status("lookup finished for a row no longer shown")
            return
        if view.entries or not self._browser.count:
            self._browser.show(view)
            self._show_entry()
        current = self._session.current
        self._entry_row = None if current is None else current.failures[0]
        found = view.problem or f"{len(view.entries)} found"
        if view.problem and view.detail:
            found = f"{view.problem} — {view.detail}"
        self._set_status(f"lookup: {found}")

    def _lookup_failed(self, message: str) -> None:
        """
        Report a lookup whose result could not be recorded.

        Args:
            message: The error text.

        """
        self._busy = None
        self._show_header()
        self._set_status(f"lookup failed: {message}")

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        """
        Clear the lookup status if a lookup worker ended without reporting.

        Args:
            event: The worker's state change.

        """
        worker = event.worker
        ended = event.state in {WorkerState.ERROR, WorkerState.CANCELLED}
        if worker.group == "lookup" and ended and self._busy is not None:
            self._lookup_failed(str(worker.error or "lookup stopped"))

    # Insert row ----------------------------------------------------------

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """
        Type an insert button's letter into the field.

        Args:
            event: The press of a button.

        """
        if isinstance(event.button, InsertButton):
            event.stop()
            self.field.insert_text(event.button.letter)
            self.field.focus()
