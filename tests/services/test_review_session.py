"""Tests for the review session queue."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from boslexicon.reconcile import ledger
from boslexicon.reconcile.ledger import Failure, _save_ledger, failures_for
from boslexicon.services.review_session import ReviewSession

if TYPE_CHECKING:
    import pytest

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
    session.skip()
    step = session.current
    assert step is not None
    assert (step.headword, step.line_number) == ("gamma", None)
    session.skip()
    step = session.current
    assert step is not None
    assert (step.headword, step.line_number) == ("delta", None)


def test_headword_is_whole_line_without_an_at_sign(tmp_path: Path) -> None:
    raw = "no at sign " + FLAG + " here"
    session = _session(tmp_path, [raw], [_row(raw, raw.index(FLAG))])
    step = session.current
    assert step is not None
    assert step.headword == raw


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

    session.data_file.write_text("something else\n", encoding="utf-8")
    before = _snapshot(tmp_path, session)
    result = session.save(_fix(step.snippet))
    assert (result.ok, result.reason, result.dropped) == (False, "file", 0)
    assert _snapshot(tmp_path, session) == before
    assert session.completed == 0
    assert session.current is not None
    assert session.current.failures == step.failures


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
