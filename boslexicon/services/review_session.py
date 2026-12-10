"""
The state behind the snippet review screen: a queue of flagged windows.

A :class:`ReviewSession` walks one flag's ledger rows. It groups the rows by
raw line, plans snippet windows around each line's flags with a
:class:`~boslexicon.services.review_window.WindowPlanner`, and offers the
current window as a :class:`ReviewStep`. It never imports Textual, Rich or
click, and it never edits the data file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from boslexicon.reconcile.ledger import Failure, Instance, failures_for
from boslexicon.services.review_window import Window, WindowPlanner

if TYPE_CHECKING:
    from collections.abc import Sequence


def opening_token(raw_line: str) -> str:
    """
    Return the headword of a raw line.

    Args:
        raw_line: One ledger row's whole raw line.

    Returns:
        The text before the first ``@``, or ``raw_line`` when it has none.

    """
    at = raw_line.find("@")
    return raw_line[:at] if at != -1 else raw_line


def line_number(data_file: Path, raw_line: str) -> int | None:
    """
    Find the 1-based index of the unique exact match of a line in a file.

    Args:
        data_file: The dictionary text file to search.
        raw_line: The exact raw line to find.

    Returns:
        The line number, or ``None`` when ``raw_line`` is missing from
        ``data_file`` or occurs more than once.

    """
    text = Path(data_file).read_text(encoding="utf-8")
    matches = [
        index
        for index, line in enumerate(text.splitlines(), start=1)
        if line == raw_line
    ]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class ReviewStep:
    """
    One window of one line, as the review screen shows it.

    Args:
        failures: The ledger rows this window covers that are not skipped.
        window: The slice of the raw line to show and edit.
        snippet: The text of ``window``, exactly ``raw_line[start:end]``.
        headword: The raw line's text before its first ``@``, or the whole
            line when it has none.
        line_number: The 1-based line of the raw line in the data file, or
            ``None`` when the line is missing or occurs twice.
        position: The 1-based index of this step among the line's steps.
        line_flags: How many steps the line has (not how many flags: close
            flags share one step).

    """

    #: The ledger rows this window covers that are not skipped.
    failures: tuple[Failure, ...]
    #: The slice of the raw line to show and edit.
    window: Window
    #: The text of ``window``.
    snippet: str
    #: The raw line's text before its first ``@``.
    headword: str
    #: The 1-based line of the raw line in the data file, if unique.
    line_number: int | None
    #: The 1-based index of this step among the line's steps.
    position: int
    #: How many steps the line has.
    line_flags: int


class ReviewSession:
    """
    Walk one flag's ledger rows window by window.

    Rows are skipped by their origin, so a skip survives a re-keyed row. The
    window width and whole-line mode belong to the current step only; moving
    on with :meth:`skip` or :meth:`back`, or calling :meth:`reset`, returns
    them to their original values. Nothing is cached: the ledger and the data
    file are read each time they are needed, so edits made elsewhere show up.

    Args:
        data_file: The dictionary text file the rows belong to.
        state_dir: Where ``ledger.json`` lives.
        flag: The flag to review.
        planner: The window planner to start from, or ``None`` for the
            default one.

    """

    def __init__(
        self,
        data_file: Path,
        state_dir: Path,
        flag: str,
        planner: WindowPlanner | None = None,
    ) -> None:
        """
        Store the collaborators and start with nothing skipped.

        Args:
            data_file: The dictionary text file the rows belong to.
            state_dir: Where ``ledger.json`` lives.
            flag: The flag to review.
            planner: The window planner to start from, or ``None``.

        """
        #: The dictionary text file the rows belong to.
        self.data_file = Path(data_file)
        #: Where ``ledger.json`` lives.
        self.state_dir = Path(state_dir)
        #: The flag under review.
        self.flag = flag
        #: The planner the session started with, restored by ``reset``.
        self._original_planner = planner or WindowPlanner()
        #: The planner in use for the current step.
        self._planner = self._original_planner
        #: Whether the current step shows the whole line.
        self._whole_line = False
        #: The origins skipped, one tuple per skipped step, in skip order.
        self._skips: list[tuple[Instance, ...]] = []
        #: The raw line last saved, which the next step prefers; set by the
        #: save path.
        self._cursor_line: str | None = None
        #: How many rows have been saved this session; set by the save path.
        self._completed = 0

    @property
    def remaining(self) -> int:
        """
        Count the flag's ledger rows that are not skipped.

        Returns:
            The number of unskipped rows.

        """
        return len(self._live(failures_for(self.state_dir, self.flag)))

    @property
    def completed(self) -> int:
        """
        Count the rows saved this session.

        Returns:
            The number of saved rows.

        """
        return self._completed

    @property
    def skipped(self) -> int:
        """
        Count the rows skipped this session.

        Returns:
            The number of skipped rows.

        """
        return sum(len(step) for step in self._skips)

    @property
    def current(self) -> ReviewStep | None:
        """
        Build the step to show.

        Returns:
            The current step, or ``None`` when no unskipped row remains.

        """
        rows = failures_for(self.state_dir, self.flag)
        live = self._live(rows)
        if not live:
            return None
        line = self._choose_line(live)
        line_rows = [row for row in rows if row.raw_line == line]
        windows = self._planner.plan(line, [row.offset for row in line_rows], self.flag)
        index = self._first_live_window(windows, line_rows)
        window = (
            self._whole_window(line, line_rows) if self._whole_line else windows[index]
        )
        return self._step(line, line_rows, window, (index, len(windows)))

    def skip(self) -> None:
        """Hide the current step's rows for this session and move on."""
        step = self.current
        if step is None:
            return
        self._skips.append(tuple(row.origin for row in step.failures))
        self.reset()

    def back(self) -> bool:
        """
        Bring back the most recently skipped step.

        Returns:
            ``True`` when a skipped step was restored, ``False`` when none
            was skipped.

        """
        if not self._skips:
            return False
        self._skips.pop()
        self.reset()
        return True

    def reset(self) -> None:
        """Restore the original planner and the original window."""
        self._planner = self._original_planner
        self._whole_line = False

    def widen(self) -> None:
        """Show more context around the current step's flags."""
        self._planner = self._planner.wider()
        self._whole_line = False

    def narrow(self) -> None:
        """Show less context around the current step's flags."""
        self._planner = self._planner.narrower()
        self._whole_line = False

    def toggle_whole_line(self) -> None:
        """Switch the current step between its window and the whole line."""
        self._whole_line = not self._whole_line

    def _skipped_origins(self) -> set[Instance]:
        """
        Gather every skipped origin.

        Returns:
            The set of skipped origins.

        """
        return {origin for step in self._skips for origin in step}

    def _live(self, rows: Sequence[Failure]) -> list[Failure]:
        """
        Drop the skipped rows.

        Args:
            rows: Ledger rows of the flag, in ledger order.

        Returns:
            The rows whose origin is not skipped.

        """
        skipped = self._skipped_origins()
        return [row for row in rows if row.origin not in skipped]

    def _choose_line(self, live: Sequence[Failure]) -> str:
        """
        Pick the line to show next.

        Args:
            live: The unskipped rows, in ledger order.

        Returns:
            The line last saved when it still has an unskipped row, else the
            line of the first unskipped row.

        """
        if self._cursor_line is not None and any(
            row.raw_line == self._cursor_line for row in live
        ):
            return self._cursor_line
        return live[0].raw_line

    def _first_live_window(
        self, windows: Sequence[Window], line_rows: Sequence[Failure]
    ) -> int:
        """
        Find the first window holding an unskipped row.

        Args:
            windows: The line's planned windows, in line order.
            line_rows: Every row of the flag on the line.

        Returns:
            The index of that window.

        """
        live_offsets = {row.offset for row in self._live(line_rows)}
        for index, window in enumerate(windows):
            if live_offsets.intersection(window.offsets):
                return index
        return 0

    def _whole_window(self, line: str, line_rows: Sequence[Failure]) -> Window:
        """
        Build the window that spans the whole line.

        Args:
            line: The raw line.
            line_rows: Every row of the flag on the line.

        Returns:
            A window from 0 to the line length over the unskipped offsets.

        """
        offsets = sorted({row.offset for row in self._live(line_rows)})
        return Window(0, len(line), tuple(offsets))

    def _step(
        self,
        line: str,
        line_rows: Sequence[Failure],
        window: Window,
        place: tuple[int, int],
    ) -> ReviewStep:
        """
        Assemble a step for a window of a line.

        Args:
            line: The raw line.
            line_rows: Every row of the flag on the line.
            window: The window to show.
            place: The 0-based index of the step among the line's steps, and
                how many steps the line has.

        Returns:
            The step, with the unskipped rows the window covers.

        """
        index, count = place
        rows = [row for row in self._live(line_rows) if row.offset in window.offsets]
        return ReviewStep(
            failures=tuple(rows),
            window=window,
            snippet=line[window.start : window.end],
            headword=opening_token(line),
            line_number=line_number(self.data_file, line),
            position=index + 1,
            line_flags=count,
        )
