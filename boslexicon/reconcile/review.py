"""
``boslexicon reconcile review FLAG``: the one Textual screen a person uses
to replace a whole raw line that ``resolve`` would not write.

This module reads and writes only ``data_file`` and the reconcile state
directory (``ledger.json`` and ``run.json``, through
:mod:`boslexicon.reconcile.ledger`). It does not import
:mod:`boslexicon.reconcile.fetch` and never opens the network. See
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
section 5, and the remediation-screen paragraphs of section 4 and
section 6, for the decision this implements.
"""
from __future__ import annotations

import contextlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Static, TextArea

from boslexicon.reconcile.edit import replace_line
from boslexicon.reconcile.ledger import Failure, failures_for, record_review
from boslexicon.reconcile.lock import acquire

#: Widget ids, shared between `ReviewApp` and its tests.
HEADER_ID = "header"
REASON_ID = "reason"
PASSAGE_ID = "passage"
RAW_LINE_ID = "raw_line"


def _atomic_write_text(path: Path, text: str) -> None:
    """Replace `path` with `text` by writing a temp file and renaming it."""
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=directory, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp_path.unlink()
        raise


def opening_token(raw_line: str) -> str:
    """
    The raw text before the first ``@`` on `raw_line`.

    Args:
        raw_line: One ledger row's whole raw line.

    Returns:
        `raw_line` itself when it has no ``@``.

    """
    at = raw_line.find("@")
    return raw_line[:at] if at != -1 else raw_line


def line_number(data_file: Path, raw_line: str) -> int | None:
    """
    The 1-based index of the unique exact match of `raw_line` in
    `data_file`.

    Args:
        data_file: The dictionary text file to search.
        raw_line: The exact raw line to find.

    Returns:
        ``None`` when `raw_line` is missing from `data_file`, or occurs
        more than once there.

    """
    text = Path(data_file).read_text(encoding="utf-8")
    matches = [
        index
        for index, line in enumerate(text.splitlines(), start=1)
        if line == raw_line
    ]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class SaveResult:
    """
    The result of :func:`save_line`.

    Attributes:
        ok: Whether the replacement was written.
        reason: Why it was refused, from
            :meth:`~boslexicon.reconcile.edit.replace_line`'s
            :class:`~boslexicon.reconcile.edit.Edit`, or ``None`` on
            success.
        dropped: How many ledger rows were dropped for the old line.
            ``0`` on failure.

    """

    ok: bool
    reason: str | None
    dropped: int


def save_line(
    data_file: Path,
    state_dir: Path,
    flag: str,
    old_line: str,
    new_line: str,
) -> SaveResult:
    """
    Replace `old_line` with `new_line` in `data_file`, and drop every
    ledger row for `old_line`.

    This is the one thing a ``review`` save does: it reuses
    :func:`~boslexicon.reconcile.edit.replace_line` for the unique-line,
    flag-still-present, and file-shape checks, and
    :func:`~boslexicon.reconcile.ledger.record_review` for the ledger
    drop and any repair it records. On failure, `data_file` and the
    ledger are both left exactly as they were.

    Args:
        data_file: The dictionary text file to edit.
        state_dir: Where ``ledger.json`` and ``run.json`` live.
        flag: The flag `new_line` must not contain.
        old_line: The exact raw line being replaced. Must occur exactly
            once in `data_file`.
        new_line: The submitted replacement line.

    Side Effects:
        On success, rewrites `data_file`, and may rewrite `state_dir`'s
        ``ledger.json`` and, when a repair is recorded, ``run.json``.

    Returns:
        A :class:`SaveResult`.

    """
    data_file = Path(data_file)
    text = data_file.read_text(encoding="utf-8")
    edit = replace_line(text, old_line, new_line, flag)
    if not edit.ok:
        return SaveResult(ok=False, reason=edit.reason, dropped=0)

    _atomic_write_text(data_file, edit.text)
    assert edit.old_line is not None  # noqa: S101
    dropped = record_review(Path(state_dir), flag, edit.old_line)
    return SaveResult(ok=True, reason=None, dropped=dropped)


class ReviewSession:
    """
    One ``review`` session's state: which of `flag`'s ledger rows this
    session has skipped, and how many it has saved.

    A new session starts `skipped` and `completed` at ``0``, so a row
    skipped in an earlier session is back in `remaining`. `remaining`
    and `current` are read fresh from ``ledger.json`` on every access,
    so a save made elsewhere (there is none, since ``review`` holds the
    pid lock) or by this session's own :meth:`save` is reflected right
    away.
    """

    def __init__(self, data_file: Path, state_dir: Path, flag: str) -> None:
        self.data_file = Path(data_file)
        self.state_dir = Path(state_dir)
        self.flag = flag
        self._skipped: set[tuple[str, int]] = set()
        self.completed = 0

    def _candidates(self) -> list[Failure]:
        rows = failures_for(self.state_dir, self.flag)
        return [row for row in rows if (row.raw_line, row.offset) not in self._skipped]

    @property
    def remaining(self) -> int:
        """How many of `flag`'s ledger rows this session has not skipped."""
        return len(self._candidates())

    @property
    def skipped(self) -> int:
        """How many rows this session has skipped."""
        return len(self._skipped)

    @property
    def current(self) -> Failure | None:
        """The next row to show, or ``None`` when none remain."""
        candidates = self._candidates()
        return candidates[0] if candidates else None

    def opening_token(self) -> str | None:
        """:func:`opening_token` of :attr:`current`'s raw line, or ``None``."""
        current = self.current
        return opening_token(current.raw_line) if current is not None else None

    def line_number(self) -> int | None:
        """:func:`line_number` of :attr:`current`'s raw line, or ``None``."""
        current = self.current
        if current is None:
            return None
        return line_number(self.data_file, current.raw_line)

    def skip(self) -> None:
        """
        Leave :attr:`current` in the ledger, and no longer count it in
        `remaining` this session.
        """
        current = self.current
        if current is not None:
            self._skipped.add((current.raw_line, current.offset))

    def save(self, new_line: str) -> SaveResult:
        """
        Save `new_line` as the replacement for :attr:`current`'s raw
        line.

        Side Effects:
            See :func:`save_line`. On success, adds the dropped-row
            count to :attr:`completed`.

        Raises:
            RuntimeError: There is no current row to save against.

        """
        current = self.current
        if current is None:
            msg = "No current entry to save."
            raise RuntimeError(msg)

        result = save_line(
            self.data_file, self.state_dir, self.flag, current.raw_line, new_line
        )
        if result.ok:
            self.completed += result.dropped
        return result


def _format_header(session: ReviewSession) -> str:
    current = session.current
    if current is None:
        return (
            f"{session.flag}    no entries remain    "
            f"remaining: 0    completed: {session.completed}    "
            f"skipped: {session.skipped}"
        )
    token = opening_token(current.raw_line)
    line_no = line_number(session.data_file, current.raw_line)
    line_display = str(line_no) if line_no is not None else "none"
    return (
        f"{token}    line {line_display}    {session.flag}    "
        f"remaining: {session.remaining}    completed: {session.completed}    "
        f"skipped: {session.skipped}"
    )


class ReviewApp(App[None]):
    """
    The one remediation screen: a header with the headword key, the
    line's current number, the flag, and the three session counts, and
    a body with the reason, the site passage or ``none``, and the raw
    line in a text area.
    """

    BINDINGS = [  # noqa: RUF012
        Binding("ctrl+s", "save_entry", "Save", priority=True),
        Binding("enter", "skip_entry", "Skip", priority=True),
        Binding("ctrl+q", "quit_review", "Quit", priority=True),
    ]

    def __init__(self, session: ReviewSession) -> None:
        super().__init__()
        self.session = session

    def compose(self) -> ComposeResult:
        yield Static(id=HEADER_ID)
        yield Static(id=REASON_ID)
        yield Static(id=PASSAGE_ID)
        yield TextArea(id=RAW_LINE_ID)
        yield Footer()

    def on_mount(self) -> None:
        self._refresh()

    def _refresh(self) -> None:
        current = self.session.current
        self.query_one(f"#{HEADER_ID}", Static).update(_format_header(self.session))
        if current is None:
            self.query_one(f"#{REASON_ID}", Static).update("")
            self.query_one(f"#{PASSAGE_ID}", Static).update("")
            self.query_one(f"#{RAW_LINE_ID}", TextArea).text = ""
            return
        self.query_one(f"#{REASON_ID}", Static).update(current.reason)
        self.query_one(f"#{PASSAGE_ID}", Static).update(current.passage or "none")
        self.query_one(f"#{RAW_LINE_ID}", TextArea).text = current.raw_line

    def action_save_entry(self) -> None:
        if self.session.current is None:
            return
        new_line = self.query_one(f"#{RAW_LINE_ID}", TextArea).text
        result = self.session.save(new_line)
        if result.ok:
            self._refresh()
        else:
            self.query_one(f"#{REASON_ID}", Static).update(f"refused: {result.reason}")

    def action_skip_entry(self) -> None:
        if self.session.current is None:
            return
        self.session.skip()
        self._refresh()

    def action_quit_review(self) -> None:
        self.exit()


def run_review(flag: str, *, data_file: Path, state_dir: Path) -> None:
    """
    Run one ``review`` session for `flag`.

    Args:
        flag: One of :data:`boslexicon.reconcile.resolve.FLAGS`.
        data_file: The dictionary text file a save edits.
        state_dir: Where ``ledger.json``, ``run.json``, and
            ``reconcile.lock`` live.

    Side Effects:
        Acquires `state_dir`'s pid lock for the duration of the call.
        Opens no network connection. May rewrite `data_file`,
        ``ledger.json``, and ``run.json``, once per save.

    """
    data_file = Path(data_file)
    state_dir = Path(state_dir)

    with acquire(state_dir):
        session = ReviewSession(data_file, state_dir, flag)
        ReviewApp(session).run()
