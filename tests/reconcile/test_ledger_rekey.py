"""Tests for re-keying ledger and run records after a line's text changes."""

from __future__ import annotations

from pathlib import Path

from boslexicon.reconcile.ledger import (
    Failure,
    Instance,
    Run,
    _load_ledger,
    _load_run,
    _save_ledger,
    _save_run,
    rekey_lines,
)

OLD = "k@<B>k.</B> Gēmde l hǣlde UNCERTAIN hiā@k"
NEW = "k@<B>k.</B> Gēmde ł hǣlde UNCERTAIN hiā@k"
OTHER = "z@<B>z.</B> UNCERTAIN@z"


def _row(line: str, origin: str | None = None) -> Failure:
    return Failure(
        raw_line=line,
        offset=line.index("UNCERTAIN"),
        flag="UNCERTAIN",
        reason="anchor",
        query_words=("hiā",),
        field="fulltext",
        passage=None,
        entry_ids=("000001",),
        origin_raw_line=origin,
        origin_offset=None if origin is None else origin.index("UNCERTAIN"),
    )


def _state(tmp_path: Path, rows: list[Failure]) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    _save_ledger(state, rows)
    return state


def test_a_row_moves_to_the_new_text_with_its_offset_and_ids(tmp_path):
    state = _state(tmp_path, [_row(OLD), _row(OTHER)])
    changed = rekey_lines(state, {OLD: NEW})
    first, second = _load_ledger(state)
    assert changed == 1
    assert first.raw_line == NEW
    assert first.offset == NEW.index("UNCERTAIN")
    assert first.entry_ids == ("000001",)
    assert second == _row(OTHER)


def test_an_origin_line_is_re_keyed_too(tmp_path):
    state = _state(tmp_path, [_row(OTHER, origin=OLD)])
    rekey_lines(state, {OLD: NEW})
    (row,) = _load_ledger(state)
    assert row.origin_raw_line == NEW


def test_the_run_snapshot_follows_the_new_text(tmp_path):
    state = _state(tmp_path, [_row(OLD)])
    here = Instance(OLD, OLD.index("UNCERTAIN"))
    _save_run(state, Run("UNCERTAIN", "running", (here,), (here,), (here,)))
    rekey_lines(state, {OLD: NEW})
    moved = Instance(NEW, NEW.index("UNCERTAIN"))
    run = _load_run(state)
    assert run.start == run.successes == run.repairs == (moved,)


def test_nothing_is_written_when_no_line_matches(tmp_path):
    state = _state(tmp_path, [_row(OTHER)])
    before = (state / "ledger.json").read_bytes()
    assert rekey_lines(state, {OLD: NEW}) == 0
    assert (state / "ledger.json").read_bytes() == before


def test_a_longer_new_line_shifts_the_offsets_by_the_difference(tmp_path):
    longer = "kk" + NEW[1:]  # one more character in the key, before the flag
    state = _state(tmp_path, [_row(OLD, origin=OLD)])
    here = Instance(OLD, OLD.index("UNCERTAIN"))
    _save_run(state, Run("UNCERTAIN", "running", (here,), (), ()))
    rekey_lines(state, {OLD: longer})
    (row,) = _load_ledger(state)
    assert row.offset == longer.index("UNCERTAIN")
    assert row.origin_offset == longer.index("UNCERTAIN")
    assert _load_run(state).start == (Instance(longer, longer.index("UNCERTAIN")),)
