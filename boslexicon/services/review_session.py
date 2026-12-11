"""
The state behind the snippet review screen: a queue of flagged windows.

A :class:`ReviewSession` walks one flag's ledger rows. It groups the rows by
raw line, plans snippet windows around each line's flags with a
:class:`~boslexicon.services.review_window.WindowPlanner`, and offers the
current window as a :class:`ReviewStep`. It never imports Textual, Rich or
click, and it never edits the data file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from boslexicon.reconcile.edit import splice_line
from boslexicon.reconcile.ledger import (
    LEDGER_FILENAME,
    Failure,
    Instance,
    atomic_write_text,
    failures_for,
    record_splice,
)
from boslexicon.services.review_window import Window, WindowPlanner

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence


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


#: The first bold span of a raw line's content, the line's own headword.
_BOLD_SPAN = re.compile(r"<B>(.*?)</B>")

#: Any markup tag inside the bold span.
_TAG = re.compile(r"<[^>]*>")

#: Where a bold span's first headword ends: the first comma, semicolon,
#: colon or full stop (``weorþian, wurþian``, ``mæsse : I``, ``wiþ. I``).
_HEADWORD_END = re.compile(r"[,;:.]")


def line_headword(raw_line: str) -> str:
    """
    Return the headword a raw line spells for itself, for the site search.

    A line reads ``key@<B>headword,</B> ...``. The key is ASCII
    (``aefdyne``); the bold headword keeps the letters the site uses
    (``æf-dȳne``), so it is the better search query.

    Args:
        raw_line: One ledger row's whole raw line.

    Returns:
        The first ``<B>...</B>`` span after the first ``@``, with tags and
        square brackets removed, cut at its first ``,``, ``;``, ``:`` or
        ``.``, and stripped. :func:`opening_token` when the line has no
        ``@``, no bold span, or an empty one.

    """
    key = opening_token(raw_line)
    if key == raw_line:
        return key
    match = _BOLD_SPAN.search(raw_line, len(key))
    if match is None:
        return key
    text = _TAG.sub("", match.group(1)).replace("[", "").replace("]", "")
    headword = _HEADWORD_END.split(text, maxsplit=1)[0].strip()
    return headword or key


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
    return _LineIndex(data_file).number(raw_line)


#: A file's stat fingerprint: modification time (ns), size, inode.
Signature = tuple[int, int, int]


def _signature(path: Path) -> Signature | None:
    """
    Take a cheap fingerprint of a file without reading it.

    The inode is part of it, so a file replaced by an atomic rename is
    noticed even when its size and modification time match the old one.

    Args:
        path: The file to stat.

    Returns:
        The modification time in nanoseconds, the size in bytes and the
        inode number, or ``None`` when the file does not exist.

    """
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return (stat.st_mtime_ns, stat.st_size, stat.st_ino)


class _LineIndex:
    """
    Map each line of a data file to where it first occurs and how often.

    The file is read once per stat signature (modification time, size and
    inode);
    a rewritten file is read again on the next lookup.

    Args:
        data_file: The dictionary text file to index.

    """

    def __init__(self, data_file: Path) -> None:
        """
        Store the path; nothing is read until the first lookup.

        Args:
            data_file: The dictionary text file to index.

        """
        #: The dictionary text file to index.
        self._data_file = data_file
        #: The signature the index was built from.
        self._signature: Signature | None = None
        #: Line text to its first 1-based index and its occurrence count.
        self._lines: dict[str, tuple[int, int]] = {}
        #: Whether the index has been built at least once.
        self._built = False

    def number(self, raw_line: str) -> int | None:
        """
        Look up the 1-based index of a line that occurs exactly once.

        Args:
            raw_line: The exact raw line to find.

        Returns:
            The line number, or ``None`` when the line is missing or occurs
            more than once.

        """
        self._refresh()
        found = self._lines.get(raw_line)
        if found is None or found[1] != 1:
            return None
        return found[0]

    def unique(self, raw_lines: Collection[str]) -> set[str]:
        """
        Pick out the lines that occur exactly once in the file.

        Args:
            raw_lines: The exact raw lines to look up.

        Returns:
            The members of ``raw_lines`` that are in the data file exactly
            once.

        """
        self._refresh()
        return {
            line
            for line in raw_lines
            if (found := self._lines.get(line)) is not None and found[1] == 1
        }

    def _refresh(self) -> None:
        """Rebuild the index when the data file's signature changed."""
        signature = _signature(self._data_file)
        if not self._built or signature != self._signature:
            self._build()
            self._signature = signature

    def _build(self) -> None:
        """Read the data file and index its lines."""
        text = self._data_file.read_text(encoding="utf-8")
        lines: dict[str, tuple[int, int]] = {}
        for index, line in enumerate(text.splitlines(), start=1):
            first, count = lines.get(line, (index, 0))
            lines[line] = (first, count + 1)
        self._lines = lines
        self._built = True


def _same_step(shown: ReviewStep, current: ReviewStep) -> bool:
    """
    Tell whether the step on screen is still the session's current one.

    Args:
        shown: The step the screen displays.
        current: The session's current step.

    Returns:
        Whether both have the same window, raw line and snippet.

    """
    return (
        shown.window == current.window
        and shown.failures[0].raw_line == current.failures[0].raw_line
        and shown.snippet == current.snippet
    )


class _LedgerRows:
    """
    Serve one flag's ledger rows, reloading only when ``ledger.json`` changes.

    Args:
        state_dir: Where ``ledger.json`` lives.
        flag: The flag whose rows to serve.

    """

    def __init__(self, state_dir: Path, flag: str) -> None:
        """
        Store the location; nothing is read until the first access.

        Args:
            state_dir: Where ``ledger.json`` lives.
            flag: The flag whose rows to serve.

        """
        #: Where ``ledger.json`` lives.
        self._state_dir = state_dir
        #: The flag whose rows to serve.
        self._flag = flag
        #: The signature of the ledger the rows were loaded from.
        self._signature: Signature | None = None
        #: The rows loaded, in ledger order.
        self._rows: tuple[Failure, ...] = ()
        #: Whether the rows have been loaded at least once.
        self._loaded = False

    def rows(self) -> tuple[Failure, ...]:
        """
        Return the flag's rows, reloading when the ledger file changed.

        Returns:
            The flag's ledger rows, in ledger order.

        """
        signature = _signature(self._state_dir / LEDGER_FILENAME)
        if not self._loaded or signature != self._signature:
            self._rows = failures_for(self._state_dir, self._flag)
            self._signature = signature
            self._loaded = True
        return self._rows


class LedgerWriteFailed(Exception):
    """
    A save wrote the data file but could not update the ledger.

    The data file holds the new line; ``ledger.json`` (and maybe
    ``run.json``) still name the old one. The session no longer offers
    those rows, and the next ``resolve`` run repairs them. The original
    error is the exception's ``__cause__``.
    """


@dataclass(frozen=True)
class SaveResult:
    """
    The result of :meth:`ReviewSession.save`.

    Args:
        ok: Whether the snippet was written.
        reason: Why the save was refused (``flag``, ``file``, ``newline``,
            or ``stale`` when the step on screen is no longer current), or
            ``None`` on success.
        dropped: How many ledger rows the save cleared. ``0`` on failure.

    """

    #: Whether the snippet was written.
    ok: bool
    #: Why the save was refused, or ``None`` on success.
    reason: str | None
    #: How many ledger rows the save cleared.
    dropped: int


@dataclass(frozen=True)
class ReviewStep:
    """
    One window of one line, as the review screen shows it.

    Args:
        failures: The ledger rows this window covers that are not skipped.
        window: The slice of the raw line to show and edit.
        snippet: The text of ``window``, exactly ``raw_line[start:end]``.
        headword: The raw line's text before its first ``@`` (its record
            key), or the whole line when it has none.
        lookup_word: The query ``F5`` sends: :func:`line_headword` of the
            raw line, which falls back to ``headword``.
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
    #: The query ``F5`` sends: the line's own bold headword, or the key.
    lookup_word: str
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
    them to their original values. Skipping in whole-line mode skips every
    unskipped row of the line, and :meth:`back` restores them together.

    The ledger rows and a line index of the data file are cached, each keyed
    by the file's stat signature (modification time, size and inode). Every access
    does one cheap ``stat`` per file and re-reads only a file whose signature
    changed, so edits made elsewhere, including by the save path, show up.

    A row whose raw line is not in the data file exactly once, or whose
    offset does not point at the flag, is never offered, counted by
    ``remaining`` or skipped. That is what a crash
    between the data-file write and the ledger write leaves behind; the
    next ``resolve`` run repairs those rows.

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
        #: The cached ledger rows of the flag.
        self._ledger = _LedgerRows(self.state_dir, flag)
        #: The cached line index of the data file.
        self._lines = _LineIndex(self.data_file)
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
        #: How many steps of the cursor line were saved in a row; set by the
        #: save path, which starts again from one when it saves another line.
        #: Kept while another line is shown, so ``back`` to the cursor line
        #: shows its old position.
        self._line_saved = 0
        #: How many rows have been saved this session; set by the save path.
        self._completed = 0

    @property
    def remaining(self) -> int:
        """
        Count the flag's ledger rows that are not skipped.

        Returns:
            The number of unskipped rows.

        """
        return len(self._live(self._ledger.rows()))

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
        Count the rows skipped this session that are still in the ledger.

        A save whose window covers a skipped row clears that row too, and
        ``completed`` counts it, so it no longer counts as skipped.

        A row whose raw line is no longer in the data file exactly once
        (left by a half-save) is not counted, as ``remaining`` does not
        count it either.

        Returns:
            The number of skipped origins that an offered ledger row still
            has.

        """
        rows = self._ledger.rows()
        present = self._lines.unique({row.raw_line for row in rows})
        origins = {
            row.origin for row in rows if row.raw_line in present and self._on_flag(row)
        }
        return len(self._skipped_origins() & origins)

    @property
    def current(self) -> ReviewStep | None:
        """
        Build the step to show.

        Returns:
            The current step, or ``None`` when no unskipped row remains.

        """
        rows = self._ledger.rows()
        live = self._live(rows)
        if not live:
            return None
        line = self._choose_line(live)
        saved = self._line_saved if line == self._cursor_line else 0
        line_rows = [row for row in rows if row.raw_line == line and self._on_flag(row)]
        windows = self._planner.plan(line, [row.offset for row in line_rows], self.flag)
        index = self._first_live_window(windows, line_rows)
        window = (
            self._whole_window(line, line_rows) if self._whole_line else windows[index]
        )
        return self._step(
            line, line_rows, window, (index + saved, len(windows) + saved)
        )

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

    def save(self, snippet: str, expected: ReviewStep | None = None) -> SaveResult:
        """
        Write an edited snippet over the current step's window.

        The data file is rewritten atomically, then the ledger is re-keyed.
        A refusal changes nothing. On success, widening and whole-line mode
        are reset and the next step is the saved line's next window, if it
        still has an unskipped row. ``completed`` rises by the rows the
        ledger dropped, including a skipped row inside the saved window.
        Each save counts as one step of its line in this session's
        ``position`` and ``line_flags``.

        Args:
            snippet: The text that replaces the current window. It must
                hold no line break and must not contain the flag.
            expected: The step the snippet was edited on, or ``None``. When
                it no longer matches :attr:`current` (window, raw line or
                snippet), the save is refused as ``stale``.

        Side Effects:
            On success, rewrites the data file, and may rewrite
            ``ledger.json`` and ``run.json``.

        Raises:
            OSError: The data file could not be read or written; the data
                file, the ledger and the session are unchanged.
            LedgerWriteFailed: The data file was written but the ledger
                update failed with any error; the session's counts and
                cursor are unchanged, and the window is reset as the step
                has moved on.

        Returns:
            A :class:`SaveResult`. With no current step, the reason is
            ``file``.

        """
        step = self.current
        if step is None:
            return SaveResult(ok=False, reason="file", dropped=0)
        if expected is not None and not self.is_current(expected):
            return SaveResult(ok=False, reason="stale", dropped=0)
        old_line = step.failures[0].raw_line
        start, end = step.window.start, step.window.end
        text = self.data_file.read_text(encoding="utf-8")
        edit = splice_line(text, old_line, start, end, snippet, self.flag)
        if not edit.ok:
            return SaveResult(ok=False, reason=edit.reason, dropped=0)
        atomic_write_text(self.data_file, edit.text)
        new_line = old_line[:start] + snippet + old_line[end:]
        dropped = self._record(old_line, new_line, step.window, snippet)
        self._completed += dropped
        carried = self._line_saved if old_line == self._cursor_line else 0
        self._line_saved = carried + 1
        self._cursor_line = new_line
        self.reset()
        return SaveResult(ok=True, reason=None, dropped=dropped)

    def _record(
        self, old_line: str, new_line: str, window: Window, snippet: str
    ) -> int:
        """
        Re-key the ledger after the data file took a save.

        Args:
            old_line: The raw line before the save.
            new_line: The raw line after it.
            window: The window the snippet replaced.
            snippet: The text that replaced it.

        Side Effects:
            May rewrite ``ledger.json`` and ``run.json``; on failure,
            resets the window, as the step has moved on.

        Raises:
            LedgerWriteFailed: The ledger update failed with any error.

        Returns:
            How many ledger rows the save cleared.

        """
        try:
            return record_splice(
                self.state_dir,
                self.flag,
                old_line,
                new_line,
                window.start,
                window.end,
                snippet,
            )
        except Exception as exc:
            self.reset()
            raise LedgerWriteFailed(str(exc)) from exc

    def is_current(self, step: ReviewStep) -> bool:
        """
        Tell whether `step` is still the step the session offers.

        Args:
            step: A step taken from :attr:`current` earlier, such as the one
                a screen displays.

        Returns:
            Whether :attr:`current` has the same window, raw line and
            snippet as `step`.

        """
        current = self.current
        return current is not None and _same_step(step, current)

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
        Drop the skipped rows and the rows whose line is not in the file.

        A save that crashed between the file write and the ledger write
        leaves rows keyed to a line the file no longer holds exactly once.
        Such a row cannot be edited, so it is never offered; ``remaining``,
        ``current`` and ``skip`` all see the same rows through here.

        Args:
            rows: Ledger rows of the flag, in ledger order.

        Returns:
            The rows whose origin is not skipped, whose raw line is in
            the data file exactly once, and whose offset is on the flag.

        """
        skipped = self._skipped_origins()
        present = self._lines.unique({row.raw_line for row in rows})
        return [
            row
            for row in rows
            if row.origin not in skipped
            and row.raw_line in present
            and self._on_flag(row)
        ]

    def _on_flag(self, row: Failure) -> bool:
        """
        Tell whether a row's offset points at the flag in its raw line.

        A malformed ledger row (offset off the line, or not on the flag)
        cannot be windowed or saved, so it is hidden like a row whose line
        left the file, rather than raised into the screen.

        Args:
            row: A ledger row of the flag.

        Returns:
            ``True`` when ``raw_line[offset:]`` starts with the flag.

        """
        offset = row.offset
        return offset >= 0 and row.raw_line.startswith(self.flag, offset)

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
            lookup_word=line_headword(line),
            line_number=self._lines.number(line),
            position=index + 1,
            line_flags=count,
        )
