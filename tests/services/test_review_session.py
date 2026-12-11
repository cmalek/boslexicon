"""Tests for the review session queue."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from boslexicon.reconcile import ledger
from boslexicon.reconcile.ledger import Failure, _save_ledger, failures_for
from boslexicon.services.review_session import (
    LedgerWriteFailed,
    ReviewSession,
    line_headword,
)
from boslexicon.services.review_window import WindowPlanner

FLAG = "UNCERTAIN"
_WORDS = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do "


def _filler(length: int) -> str:
    return (_WORDS * (length // len(_WORDS) + 1))[:length]


def _line(head: str, flag_offsets: list[int], length: int = 1500) -> str:
    """Build ``head@`` plus filler with the flag planted at each offset."""
    raw = head + "@" + _filler(length)
    for off in flag_offsets:
        raw = raw[:off] + FLAG + raw[off + len(FLAG) :]
    return raw


def _row(raw: str, offset: int, **kwargs: object) -> Failure:
    return Failure(
        raw_line=raw,
        offset=offset,
        flag=FLAG,
        reason="anchor",
        query_words=(),
        field=None,
        passage=None,
        **kwargs,  # type: ignore[arg-type]
    )


def _session(tmp_path: Path, lines: list[str], rows: list[Failure]) -> ReviewSession:
    data = tmp_path / "data.txt"
    data.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _save_ledger(tmp_path, rows)
    return ReviewSession(data, tmp_path, FLAG)


def test_current_is_first_ledger_row_with_a_snippet_around_the_flag(
    tmp_path: Path,
) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    session = _session(tmp_path, [raw, other], [_row(raw, 700), _row(other, 700)])
    step = session.current
    assert step is not None
    assert [f.raw_line for f in step.failures] == [raw]
    assert FLAG in step.snippet
    assert step.snippet == raw[step.window.start : step.window.end]
    assert len(step.snippet) < len(raw)
    assert session.remaining == 2


def test_close_flags_share_one_step(tmp_path: Path) -> None:
    raw = _line("alpha", [700, 731])
    session = _session(tmp_path, [raw], [_row(raw, 700), _row(raw, 731)])
    step = session.current
    assert step is not None
    assert len(step.failures) == 2
    assert step.snippet.count(FLAG) == 2
    assert step.line_flags == 1


def test_distant_flags_are_separate_steps_in_line_order(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 300), _row(raw, 1200)])
    first = session.current
    assert first is not None
    assert (first.position, first.line_flags) == (1, 2)
    session.skip()
    second = session.current
    assert second is not None
    assert (second.position, second.line_flags) == (2, 2)
    assert [f.offset for f in second.failures] == [1200]


def test_skip_hides_the_row_and_counts_it(tmp_path: Path) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    session.skip()
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == b
    assert session.skipped == 1
    assert session.remaining == 1
    session.skip()
    assert session.current is None
    assert (session.skipped, session.remaining) == (2, 0)


def test_new_session_starts_with_skipped_zero(tmp_path: Path) -> None:
    a = _line("alpha", [700])
    session = _session(tmp_path, [a], [_row(a, 700)])
    session.skip()
    fresh = ReviewSession(session.data_file, tmp_path, FLAG)
    assert fresh.skipped == 0
    assert fresh.remaining == 1
    assert fresh.completed == 0


def test_back_returns_to_the_previous_skipped_row(tmp_path: Path) -> None:
    a, b, c = (_line(h, [700]) for h in ("alpha", "beta", "gamma"))
    session = _session(tmp_path, [a, b, c], [_row(a, 700), _row(b, 700), _row(c, 700)])
    assert session.back() is False
    session.skip()
    session.skip()
    assert session.back() is True
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == b
    assert session.skipped == 1
    assert session.back() is True
    assert session.current is not None
    assert session.current.failures[0].raw_line == a
    assert session.back() is False


def test_skip_survives_a_re_keyed_row(tmp_path: Path) -> None:
    a = _line("alpha", [700])
    b = _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    session.skip()
    edited = a.replace("lorem", "LOREM", 1)
    rekeyed = _row(edited, 700, origin_raw_line=a, origin_offset=700)
    session.data_file.write_text(f"{edited}\n{b}\n", encoding="utf-8")
    _save_ledger(tmp_path, [rekeyed, _row(b, 700)])
    assert session.skipped == 1
    assert session.remaining == 1
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == b


def test_widen_and_narrow_change_the_snippet_but_reset_restores_it(
    tmp_path: Path,
) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    before = session.current
    assert before is not None
    session.widen()
    wider = session.current
    assert wider is not None
    assert len(wider.snippet) > len(before.snippet)
    session.reset()
    assert session.current == before
    session.narrow()
    narrower = session.current
    assert narrower is not None
    assert len(narrower.snippet) < len(before.snippet)
    session.reset()
    assert session.current == before


def test_widen_merges_the_next_flag_into_the_step(tmp_path: Path) -> None:
    raw = _line("alpha", [500, 900], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 500), _row(raw, 900)])
    first = session.current
    assert first is not None
    assert len(first.failures) == 1
    assert first.line_flags == 2
    for _ in range(3):
        session.widen()
    merged = session.current
    assert merged is not None
    assert len(merged.failures) == 2
    assert merged.snippet.count(FLAG) == 2
    session.reset()
    again = session.current
    assert again is not None
    assert len(again.failures) == 1


def test_whole_line_toggle_sets_window_to_the_full_line(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 300), _row(raw, 1200)])
    session.toggle_whole_line()
    step = session.current
    assert step is not None
    assert (step.window.start, step.window.end) == (0, len(raw))
    assert step.window.offsets == (300, 1200)
    assert step.snippet == raw
    session.toggle_whole_line()
    back = session.current
    assert back is not None
    assert back.window.end < len(raw)


def test_headword_and_line_number(tmp_path: Path) -> None:
    a = _line("alpha", [700])
    b = _line("beta", [700])
    twice = _line("gamma", [700])
    missing = _line("delta", [700])
    session = _session(
        tmp_path,
        ["first line", a, b, twice, twice],
        [_row(a, 700), _row(twice, 700), _row(missing, 700)],
    )
    step = session.current
    assert step is not None
    assert step.headword == "alpha"
    assert step.line_number == 2
    # A row whose line occurs twice, or not at all, cannot be edited, so it
    # is never offered.
    assert session.remaining == 1
    session.skip()
    assert session.current is None
    assert session.remaining == 0


def test_headword_is_whole_line_without_an_at_sign(tmp_path: Path) -> None:
    raw = "no at sign " + FLAG + " here"
    session = _session(tmp_path, [raw], [_row(raw, raw.index(FLAG))])
    step = session.current
    assert step is not None
    assert step.headword == raw


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("aefdyne@<B>æf-dȳne,</B> es; <I>m.</I> text@æf-dyne", "æf-dȳne"),
        ("cwithan@<B>cwīþan.</B> <I>Add:</I> <B>I.</B> text", "cwīþan"),
        ("maesse@<B>mæsse : I</B> text", "mæsse"),
        ("sprott@<B>sprot[t]</B> text", "sprott"),
        ("abelgan@<B>ā-belgan..</B> text", "ā-belgan"),
        ("weorthian@<B>weorþian, wurþian</B> text", "weorþian"),
        ("x@<B><I>Ǣ</I>r-ildo;</B> text", "Ǣr-ildo"),
        ("plain@no bold here", "plain"),
        ("empty@<B>,</B> text", "empty"),
        ("no at sign <B>bold</B>", "no at sign <B>bold</B>"),
    ],
)
def test_line_headword_is_the_first_bold_span_or_the_key(raw, expected) -> None:
    assert line_headword(raw) == expected


def test_step_carries_the_line_headword_for_lookup(tmp_path: Path) -> None:
    raw = "aefdyne@<B>æf-dȳne,</B> " + _line("x", [300])[2:]
    session = _session(tmp_path, [raw], [_row(raw, raw.index(FLAG))])
    step = session.current
    assert step is not None
    assert step.headword == "aefdyne"
    assert step.lookup_word == "æf-dȳne"


def test_cursor_line_is_preferred_for_the_next_step(tmp_path: Path) -> None:
    a = _line("alpha", [700])
    b = _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    session._cursor_line = b  # Task 5's save path sets this.
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == b
    session._cursor_line = "a line with no rows"
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == a


class _Counter:
    """Count ledger loads and data-file reads made through patched hooks."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, data_file: Path) -> None:
        self.ledger_loads = 0
        self.data_reads = 0
        real_load = ledger._load_ledger
        real_read = Path.read_text

        def load(directory: Path) -> list[Failure]:
            self.ledger_loads += 1
            return real_load(directory)

        def read(path: Path, *args: Any, **kwargs: Any) -> str:
            if path == data_file:
                self.data_reads += 1
            return real_read(path, *args, **kwargs)

        monkeypatch.setattr(ledger, "_load_ledger", load)
        monkeypatch.setattr(Path, "read_text", read)


def _touch_later(path: Path) -> None:
    """Move ``path``'s mtime forward so its stat signature changes."""
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))


def test_repeated_access_loads_the_ledger_and_data_file_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    counter = _Counter(monkeypatch, session.data_file)
    for _ in range(3):
        assert session.current is not None
        assert session.remaining == 2
        assert session.skipped == 0
    session.widen()
    assert session.current is not None
    session.skip()
    assert session.current is not None
    assert session.remaining == 1
    assert counter.ledger_loads == 1
    assert counter.data_reads == 1


def test_rewritten_ledger_is_picked_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700)])
    counter = _Counter(monkeypatch, session.data_file)
    assert session.remaining == 1
    _save_ledger(tmp_path, [_row(a, 700), _row(b, 700)])
    _touch_later(tmp_path / "ledger.json")
    assert session.remaining == 2
    assert counter.ledger_loads == 2
    step = session.current
    assert step is not None
    assert counter.ledger_loads == 2


def test_rewritten_data_file_is_picked_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700)])
    counter = _Counter(monkeypatch, session.data_file)
    step = session.current
    assert step is not None
    assert step.line_number == 1
    session.data_file.write_text(f"first\n{b}\n{a}\n", encoding="utf-8")
    _touch_later(session.data_file)
    step = session.current
    assert step is not None
    assert step.line_number == 3
    assert counter.data_reads == 2


def _fix(snippet: str) -> str:
    return snippet.replace(FLAG, "fixed")


def test_save_splices_and_drops_the_cleared_rows(tmp_path: Path) -> None:
    raw = _line("alpha", [700, 731])
    other = _line("beta", [700])
    session = _session(
        tmp_path, [raw, other], [_row(raw, 700), _row(raw, 731), _row(other, 700)]
    )
    step = session.current
    assert step is not None
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.reason, result.dropped) == (True, None, 2)
    new_line = raw[: step.window.start] + _fix(step.snippet) + raw[step.window.end :]
    assert session.data_file.read_text(encoding="utf-8") == f"{new_line}\n{other}\n"
    assert session.completed == 2
    assert [row.raw_line for row in failures_for(tmp_path, FLAG)] == [other]


def test_save_surfaces_the_next_flag_on_the_same_line_immediately(
    tmp_path: Path,
) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    other = _line("beta", [700])
    session = _session(
        tmp_path, [raw, other], [_row(raw, 300), _row(other, 700), _row(raw, 1200)]
    )
    step = session.current
    assert step is not None
    assert (step.position, step.line_flags) == (1, 2)
    assert session.save(_fix(step.snippet)).ok
    new_line = session.data_file.read_text(encoding="utf-8").splitlines()[0]
    assert new_line != raw
    nxt = session.current
    assert nxt is not None
    assert nxt.failures[0].raw_line == new_line
    assert (nxt.position, nxt.line_flags) == (2, 2)
    assert new_line[nxt.failures[0].offset :].startswith(FLAG)
    # The saved line's remaining flag comes before the other line's row.
    assert nxt.line_number == 1


def test_save_resets_widening_for_the_next_step(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 300), _row(raw, 1200)])
    session.widen()
    session.toggle_whole_line()
    step = session.current
    assert step is not None
    assert (step.window.start, step.window.end) == (0, len(raw))
    assert session.save(_fix(step.snippet)).ok
    assert session._whole_line is False
    assert session._planner is session._original_planner


def test_save_is_visible_to_the_same_session(tmp_path: Path) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    first = session.current
    assert first is not None
    assert first.failures[0].raw_line == a
    assert session.save(_fix(first.snippet)).ok
    assert session.remaining == 1
    step = session.current
    assert step is not None
    assert step.failures[0].raw_line == b
    assert step.line_number == 2


def _snapshot(tmp_path: Path, session: ReviewSession) -> tuple[bytes, bytes]:
    return (
        session.data_file.read_bytes(),
        (tmp_path / "ledger.json").read_bytes(),
    )


def test_refusal_keeps_everything(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    step = session.current
    assert step is not None
    before = _snapshot(tmp_path, session)

    assert session.save(step.snippet).reason == "flag"
    assert session.save(_fix(step.snippet) + "\nx").reason == "newline"
    assert session.current == step
    assert _snapshot(tmp_path, session) == before


def test_save_after_the_line_left_the_file_has_no_step(tmp_path: Path) -> None:
    """
    A line replaced on disk is no longer offered, so ``save`` has no step.

    The ``file`` reason here comes from ``save``'s no-current-step early
    return, not from ``splice_line``; see
    ``test_splice_time_file_refusal_leaves_everything_untouched`` for that.
    """
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    step = session.current
    assert step is not None
    session.data_file.write_text("something else\n", encoding="utf-8")
    before = _snapshot(tmp_path, session)
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.reason, result.dropped) == (False, "file", 0)
    assert _snapshot(tmp_path, session) == before
    assert session.completed == 0
    assert session.current is None
    assert session.remaining == 0


def test_splice_time_file_refusal_leaves_everything_untouched(
    tmp_path: Path,
) -> None:
    """
    ``splice_line`` refuses with ``file`` when the file changed under the cache.

    The data file is rewritten with a different line of the same size and
    its modification time is put back, so the session's stat-keyed cache
    still offers the step. ``save`` reads the file, ``splice_line`` finds
    the line gone and refuses.
    """
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    step = session.current
    assert step is not None
    stat = session.data_file.stat()
    changed = raw.replace("alpha", "ALPHA", 1)
    assert len(changed) == len(raw)
    session.data_file.write_text(changed + "\n", encoding="utf-8")
    os.utime(session.data_file, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert session.data_file.stat().st_size == stat.st_size
    before = _snapshot(tmp_path, session)

    assert session.current == step  # The cache still offers the stale step.
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.reason, result.dropped) == (False, "file", 0)
    assert _snapshot(tmp_path, session) == before
    assert session.completed == 0
    assert session.current == step


def test_pasted_line_break_is_refused_not_written(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    step = session.current
    assert step is not None
    before = _snapshot(tmp_path, session)
    result = session.save(_fix(step.snippet) + "\r\n")
    assert (result.ok, result.reason) == (False, "newline")
    assert _snapshot(tmp_path, session) == before


def test_save_with_no_step_is_refused(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    session.skip()
    assert session.current is None
    result = session.save("anything")
    assert (result.ok, result.reason, result.dropped) == (False, "file", 0)


def test_whole_line_save_is_a_full_line_splice(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 300), _row(raw, 1200)])
    session.toggle_whole_line()
    step = session.current
    assert step is not None
    assert step.snippet == raw
    replacement = "alpha@wholly new"
    result = session.save(replacement)
    assert (result.ok, result.dropped) == (True, 2)
    assert session.data_file.read_text(encoding="utf-8") == replacement + "\n"
    assert failures_for(tmp_path, FLAG) == ()
    assert session.completed == 2
    assert session.current is None


def test_saving_a_merged_step_clears_a_previously_skipped_row_it_covers(
    tmp_path: Path,
) -> None:
    """
    A skipped row inside a saved window is dropped like any other row.

    ``record_splice`` drops by flag within the window, so the skipped row
    goes with its neighbours and is counted in ``completed``.
    """
    raw = _line("alpha", [300, 1200], length=2000)
    session = _session(tmp_path, [raw], [_row(raw, 300), _row(raw, 1200)])
    session.skip()
    assert session.skipped == 1
    session.toggle_whole_line()
    step = session.current
    assert step is not None
    assert [f.offset for f in step.failures] == [1200]
    assert step.snippet == raw
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.dropped) == (True, 2)
    assert failures_for(tmp_path, FLAG) == ()
    assert session.completed == 2


def test_saved_count_resets_when_the_line_changes(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    other = _line("beta", [700])
    session = _session(
        tmp_path, [raw, other], [_row(raw, 300), _row(raw, 1200), _row(other, 700)]
    )
    step = session.current
    assert step is not None
    assert session.save(_fix(step.snippet)).ok
    nxt = session.current
    assert nxt is not None
    assert (nxt.position, nxt.line_flags) == (2, 2)
    assert session.save(_fix(nxt.snippet)).ok
    last = session.current
    assert last is not None
    assert last.failures[0].raw_line == other
    assert (last.position, last.line_flags) == (1, 1)


def test_each_save_counts_as_one_step(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200, 1700], length=2500)
    session = _session(
        tmp_path, [raw], [_row(raw, 300), _row(raw, 1200), _row(raw, 1700)]
    )
    first = session.current
    assert first is not None
    assert (first.position, first.line_flags) == (1, 3)
    assert session.save(_fix(first.snippet)).ok
    nxt = session.current
    assert nxt is not None
    assert (nxt.position, nxt.line_flags) == (2, 3)


def test_pasted_tab_saves_but_other_breaks_are_refused(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    step = session.current
    assert step is not None
    before = _snapshot(tmp_path, session)
    for bad in ("\r", "\u2028"):
        result = session.save(_fix(step.snippet) + bad)
        assert (result.ok, result.reason) == (False, "newline")
        assert _snapshot(tmp_path, session) == before
    assert session.save(_fix(step.snippet) + "\t").ok


def _crash_after_file_write(
    monkeypatch: pytest.MonkeyPatch, session: ReviewSession, crashing: str
) -> str:
    """
    Save the current step, with one ledger-module write failing after the file's.

    ``record_splice`` saves ``run.json`` (``_save_run``) first and
    ``ledger.json`` (``_save_ledger``) second, so the crash window has two
    halves: crashing ``_save_ledger`` leaves the run updated and the ledger
    stale; crashing ``_save_run`` leaves both stale.

    Args:
        monkeypatch: The fixture used to make the write raise.
        session: The session whose current step is saved.
        crashing: The ledger function that raises, ``_save_run`` or
            ``_save_ledger``.

    Returns:
        The new line the data file now holds.

    """
    step = session.current
    assert step is not None

    def boom(*_args: object) -> None:
        msg = "disk went away"
        raise OSError(msg)

    with monkeypatch.context() as patch:
        patch.setattr(ledger, crashing, boom)
        with pytest.raises(LedgerWriteFailed, match="disk went away"):
            session.save(_fix(step.snippet))
    return session.data_file.read_text(encoding="utf-8").splitlines()[0]


@pytest.mark.parametrize(
    ("crashing", "run_saved"),
    [
        # Second half of the window: run.json already holds the repair.
        ("_save_ledger", True),
        # First half: run.json is stale too, so only the resume records it.
        ("_save_run", False),
    ],
)
def test_crash_after_file_write_before_ledger_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crashing: str, run_saved: bool
) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    pending = _line("gamma", [700])
    rows = [_row(raw, 700), _row(other, 700)]
    session = _session(tmp_path, [raw, other, pending], rows)
    # ``pending`` is a start instance with no row yet, so the run stays running.
    start = (*(row.instance for row in rows), ledger.Instance(pending, 700))
    ledger._save_run(
        tmp_path,
        ledger.Run(flag=FLAG, status="running", start=start, successes=(), repairs=()),
    )
    new_line = _crash_after_file_write(monkeypatch, session, crashing)
    assert new_line != raw

    # The file moved on; the ledger did not.
    assert [row.raw_line for row in failures_for(tmp_path, FLAG)] == [raw, other]
    # Before ``open_run``: ``record_splice`` saves the run before the ledger,
    # so the repair is in run.json only when the ledger write was what crashed.
    before = ledger._load_run(tmp_path)
    assert before is not None
    expected = (ledger.Instance(raw, 700),) if run_saved else ()
    assert before.repairs == expected

    fresh = ReviewSession(session.data_file, tmp_path, FLAG)
    step = fresh.current
    assert step is not None
    assert [row.raw_line for row in step.failures] == [other]
    assert step.line_number == 2
    assert fresh.remaining == 1
    fresh.skip()
    assert fresh.current is None
    assert (fresh.remaining, fresh.skipped) == (0, 1)

    data_lines = session.data_file.read_text(encoding="utf-8").splitlines()
    instances = [
        ledger.Instance(line, line.index(FLAG)) for line in data_lines if FLAG in line
    ]
    opened = ledger.open_run(tmp_path, FLAG, instances)
    assert opened.must_exit is False
    assert opened.to_fetch == (ledger.Instance(pending, 700),)
    run = ledger._load_run(tmp_path)
    assert run is not None
    assert run.status == "running"
    assert run.repairs == (ledger.Instance(raw, 700),)
    assert [row.raw_line for row in failures_for(tmp_path, FLAG)] == [other]


def test_crashed_save_on_one_of_two_flags_drops_the_other_as_a_repair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Known, accepted cost of a crash between the two writes.

    The save cleared the flag at offset 300 and rewrote the line, but the
    ledger still holds both rows under the old line. Neither row is
    offered, and ``open_run`` drops both as repairs, though the flag at
    offset 1200 is still in the file. The next ``resolve`` run finds it as
    a fresh instance and judges it again.
    """
    raw = _line("alpha", [300, 1200], length=2000)
    pending = _line("gamma", [700])
    rows = [_row(raw, 300), _row(raw, 1200)]
    session = _session(tmp_path, [raw, pending], rows)
    ledger._save_run(
        tmp_path,
        ledger.Run(
            flag=FLAG,
            status="running",
            start=(*(row.instance for row in rows), ledger.Instance(pending, 700)),
            successes=(),
            repairs=(),
        ),
    )
    step = session.current
    assert step is not None
    assert [row.offset for row in step.failures] == [300]
    new_line = _crash_after_file_write(monkeypatch, session, "_save_ledger")
    assert new_line.count(FLAG) == 1

    fresh = ReviewSession(session.data_file, tmp_path, FLAG)
    assert fresh.current is None
    assert fresh.remaining == 0

    opened = ledger.open_run(
        tmp_path,
        FLAG,
        [
            ledger.Instance(new_line, new_line.index(FLAG)),
            ledger.Instance(pending, 700),
        ],
    )
    run = ledger._load_run(tmp_path)
    assert run is not None
    assert set(run.repairs) == {ledger.Instance(raw, 300), ledger.Instance(raw, 1200)}
    assert failures_for(tmp_path, FLAG) == ()
    assert opened.to_fetch == (ledger.Instance(pending, 700),)


def test_save_refuses_a_step_that_is_no_longer_current(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    session = _session(tmp_path, [raw, other], [_row(raw, 700), _row(other, 700)])
    before = session.data_file.read_text(encoding="utf-8")
    shown = session.current
    assert shown is not None
    session.skip()
    result = session.save(_fix(shown.snippet), expected=shown)
    assert (result.ok, result.reason, result.dropped) == (False, "stale", 0)
    assert session.data_file.read_text(encoding="utf-8") == before
    assert len(failures_for(tmp_path, FLAG)) == 2
    assert session.completed == 0


def test_save_with_the_current_step_as_expected_saves(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    shown = session.current
    assert shown is not None
    result = session.save(_fix(shown.snippet), expected=shown)
    assert result.ok
    assert result.dropped == 1


def test_a_ledger_failure_of_any_kind_after_the_file_write_is_signalled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    session = _session(tmp_path, [raw, other], [_row(raw, 700), _row(other, 700)])
    step = session.current
    assert step is not None

    def corrupt(*_args: object) -> None:
        msg = "ledger is not valid JSON"
        raise ValueError(msg)

    monkeypatch.setattr(ledger, "_save_ledger", corrupt)
    with pytest.raises(LedgerWriteFailed, match="not valid JSON") as caught:
        session.save(_fix(step.snippet))
    assert isinstance(caught.value.__cause__, ValueError)
    assert session.data_file.read_text(encoding="utf-8").splitlines()[0] != raw
    assert session.completed == 0


def test_skipped_counts_only_skips_still_in_the_ledger(tmp_path: Path) -> None:
    raw = _line("alpha", [400, 800])
    other = _line("beta", [700])
    rows = [_row(raw, 400), _row(raw, 800), _row(other, 700)]
    session = _session(tmp_path, [raw, other], rows)
    session.skip()
    assert session.skipped == 1
    step = session.current
    assert step is not None
    assert step.window.offsets == (800,)
    while step.window.start > 400:
        session.widen()
        step = session.current
        assert step is not None
    # The widened window covers the skipped flag, so the save clears it too.
    result = session.save(step.snippet.replace(FLAG, "fixed"))
    assert result.ok
    assert result.dropped == 2
    assert session.completed == 2
    assert session.skipped == 0
    assert session.remaining == 1
    assert session.completed + session.skipped + session.remaining == len(rows)


def test_back_after_a_cross_line_skip_keeps_the_saved_count(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 1200], length=2000)
    other = _line("beta", [700])
    session = _session(
        tmp_path, [raw, other], [_row(raw, 300), _row(raw, 1200), _row(other, 700)]
    )
    first = session.current
    assert first is not None
    assert session.save(_fix(first.snippet)).ok
    second = session.current
    assert second is not None
    assert (second.position, second.line_flags) == (2, 2)
    session.skip()
    moved = session.current
    assert moved is not None
    assert moved.failures[0].raw_line == other
    assert session.back()
    restored = session.current
    assert restored is not None
    assert restored.failures[0].raw_line == second.failures[0].raw_line
    assert (restored.position, restored.line_flags) == (2, 2)


def test_skipped_ignores_rows_whose_line_left_the_file(tmp_path: Path) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    session.skip()
    assert session.skipped == 1
    # Something rewrote the alpha line behind the ledger's back (a half-save).
    session.data_file.write_text(f"{_fix(a)}\n{b}\n", encoding="utf-8")
    os.utime(session.data_file, ns=(1, 1))
    assert session.skipped == 0
    assert session.remaining == 1


def test_a_failed_ledger_write_resets_the_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    session = _session(tmp_path, [raw, other], [_row(raw, 700), _row(other, 700)])
    session.toggle_whole_line()
    step = session.current
    assert step is not None
    assert step.snippet == raw

    def boom(*_args: object) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(ledger, "_save_ledger", boom)
    with pytest.raises(LedgerWriteFailed):
        session.save(_fix(step.snippet), expected=step)
    nxt = session.current
    assert nxt is not None
    assert nxt.failures[0].raw_line == other
    assert nxt.snippet != other


def test_a_replaced_data_file_with_the_same_size_and_time_is_reread(
    tmp_path: Path,
) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, 700), _row(b, 700)])
    assert session.remaining == 2
    old = session.data_file.stat()
    swapped = a.replace("lorem", "LOREM", 1)  # same length
    replacement = tmp_path / "data.new"
    replacement.write_text(f"{swapped}\n{b}\n", encoding="utf-8")
    os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
    replacement.replace(session.data_file)
    assert session.data_file.stat().st_size == old.st_size
    assert session.data_file.stat().st_mtime_ns == old.st_mtime_ns
    # The alpha row's line is gone from the file, so it is not offered.
    assert session.remaining == 1


def test_skip_while_widened_skips_the_merged_step_and_back_restores_it(
    tmp_path: Path,
) -> None:
    raw = _line("alpha", [400, 800])
    other = _line("beta", [700])
    session = _session(
        tmp_path, [raw, other], [_row(raw, 400), _row(raw, 800), _row(other, 700)]
    )
    step = session.current
    assert step is not None
    while len(step.failures) < 2:
        session.widen()
        step = session.current
        assert step is not None
    session.skip()
    assert session.skipped == 2
    nxt = session.current
    assert nxt is not None
    assert nxt.failures[0].raw_line == other
    # The skip reset the widening: the next line shows its default window.
    assert nxt.window == WindowPlanner().plan(other, [700], FLAG)[0]
    assert session.back()
    back = session.current
    assert back is not None
    assert [f.offset for f in back.failures] == [400]
    assert session.skipped == 0


def test_narrowing_stops_at_the_floor_and_keeps_the_flag(tmp_path: Path) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700)])
    sizes = []
    for _ in range(10):
        session.narrow()
        step = session.current
        assert step is not None
        assert FLAG in step.snippet
        sizes.append(len(step.snippet))
    assert sizes[-1] == sizes[-2] == sizes[-5]
    assert sizes[-1] < 2 * 20 + len(FLAG) + 2 * 12


def test_duplicate_rows_share_one_step_and_one_save_clears_both(
    tmp_path: Path,
) -> None:
    raw = _line("alpha", [700])
    session = _session(tmp_path, [raw], [_row(raw, 700), _row(raw, 700)])
    step = session.current
    assert step is not None
    assert len(step.failures) == 2
    assert step.window.offsets == (700,)
    assert (step.position, step.line_flags) == (1, 1)
    assert session.remaining == 2
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.dropped) == (True, 2)
    assert session.current is None


def test_a_merged_save_counts_as_one_step(tmp_path: Path) -> None:
    raw = _line("alpha", [300, 331, 1500], length=2000)
    rows = [_row(raw, 300), _row(raw, 331), _row(raw, 1500)]
    session = _session(tmp_path, [raw], rows)
    first = session.current
    assert first is not None
    assert len(first.failures) == 2
    assert (first.position, first.line_flags) == (1, 2)
    result = session.save(_fix(first.snippet))
    assert (result.ok, result.dropped) == (True, 2)
    nxt = session.current
    assert nxt is not None
    assert (nxt.position, nxt.line_flags) == (2, 2)
    assert session.completed == 2


def test_crash_with_a_finished_run_hides_the_stale_row_until_resolve_drops_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _line("alpha", [700])
    other = _line("beta", [700])
    rows = [_row(raw, 700), _row(other, 700)]
    session = _session(tmp_path, [raw, other], rows)
    finished = ledger.Run(
        flag=FLAG,
        status="finished",
        start=tuple(row.instance for row in rows),
        successes=(),
        repairs=(),
    )
    ledger._save_run(tmp_path, finished)
    new_line = _crash_after_file_write(monkeypatch, session, "_save_ledger")
    monkeypatch.undo()
    # A finished run is never touched by the splice.
    assert ledger._load_run(tmp_path) == finished
    assert [row.raw_line for row in failures_for(tmp_path, FLAG)] == [raw, other]

    fresh = ReviewSession(session.data_file, tmp_path, FLAG)
    assert fresh.remaining == 1
    step = fresh.current
    assert step is not None
    assert step.failures[0].raw_line == other

    # The next resolve starts a new run from the file as it is: the stale
    # row's line is gone, so it is dropped as a plain row, not a repair.
    instances = [ledger.Instance(other, 700)]
    if FLAG in new_line:
        instances.append(ledger.Instance(new_line, new_line.index(FLAG)))
    opened = ledger.open_run(tmp_path, FLAG, instances)
    assert opened.must_exit is False
    assert [row.raw_line for row in failures_for(tmp_path, FLAG)] == [other]
    run = ledger._load_run(tmp_path)
    assert run is not None
    assert run.repairs == ()


@pytest.mark.parametrize("bad_offset", [5, 99999, -3])
def test_a_row_whose_offset_is_not_on_its_flag_is_hidden(
    tmp_path: Path, bad_offset: int
) -> None:
    a, b = _line("alpha", [700]), _line("beta", [700])
    session = _session(tmp_path, [a, b], [_row(a, bad_offset), _row(b, 700)])
    step = session.current
    assert step is not None
    assert [f.raw_line for f in step.failures] == [b]
    assert session.remaining == 1
    session.skip()
    assert session.current is None
    assert session.skipped == 1


def test_a_bad_row_beside_a_good_one_on_the_same_line_is_hidden(
    tmp_path: Path,
) -> None:
    a = _line("alpha", [700])
    session = _session(tmp_path, [a], [_row(a, 700), _row(a, 99999)])
    step = session.current
    assert step is not None
    assert [f.offset for f in step.failures] == [700]
    assert step.window.offsets == (700,)
    assert session.remaining == 1
