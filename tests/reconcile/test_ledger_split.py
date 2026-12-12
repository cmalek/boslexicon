"""Tests for re-keying ledger rows after a line is split into entries."""

from __future__ import annotations

from pathlib import Path

from boslexicon.reconcile.ledger import (
    Failure,
    _load_ledger,
    _save_ledger,
    record_splits,
)
from boslexicon.services.entry_splitter import EntrySplitter

LINE = (
    "begrafan@<B>be-grafan.</B> <I>Add:</I> [bi-graban: UNCERTAIN pi-graban]: "
    "<B>be-grindan.</B> <I>Dele</I> <B>I.</B> UNCERTAIN <I>and see</I> sinder@be-grafan"
)
OTHER = "begrindan@<B>be-grindan;</B> UNCERTAIN to grind@be-grindan"


def _row(line: str, offset: int, ids: tuple[str, ...] = ("003454",)) -> Failure:
    return Failure(
        raw_line=line,
        offset=offset,
        flag="UNCERTAIN",
        reason="shared-line",
        query_words=("bi-graban",),
        field="fulltext",
        passage=None,
        entry_ids=ids,
    )


def _state(tmp_path: Path, rows: list[Failure]) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    _save_ledger(state, rows)
    return state


def _parts():
    return EntrySplitter().split(LINE).parts


class TestRecordSplits:
    def _both(self, tmp_path):
        first = LINE.index("UNCERTAIN")
        second = LINE.index("UNCERTAIN", first + 1)
        state = _state(tmp_path, [_row(LINE, first), _row(LINE, second, ("039786",))])
        return state, first, second

    def test_each_row_moves_onto_the_part_that_holds_its_flag(self, tmp_path):
        state, _, _ = self._both(tmp_path)
        dropped = record_splits(state, {LINE: _parts()})
        rows = _load_ledger(state)
        part0, part1 = _parts()
        assert dropped == 0
        assert [r.raw_line for r in rows] == [part0.line, part1.line]
        for row in rows:
            assert row.raw_line[row.offset : row.offset + 9] == "UNCERTAIN"

    def test_rows_keep_their_entry_ids_and_remember_their_origin(self, tmp_path):
        state, first, second = self._both(tmp_path)
        record_splits(state, {LINE: _parts()})
        rows = _load_ledger(state)
        assert [r.entry_ids for r in rows] == [("003454",), ("039786",)]
        assert [(r.origin_raw_line, r.origin_offset) for r in rows] == [
            (LINE, first),
            (LINE, second),
        ]

    def test_rows_on_other_lines_are_untouched(self, tmp_path):
        other = _row(OTHER, OTHER.index("UNCERTAIN"), ())
        state = _state(tmp_path, [_row(LINE, LINE.index("UNCERTAIN")), other])
        record_splits(state, {LINE: _parts()})
        assert other in _load_ledger(state)

    def test_a_row_outside_every_part_is_dropped_and_counted(self, tmp_path):
        state = _state(tmp_path, [_row(LINE, len(LINE) - 3)])
        assert record_splits(state, {LINE: _parts()}) == 1
        assert _load_ledger(state) == []

    def test_a_ledger_with_no_split_line_is_not_rewritten(self, tmp_path):
        state = _state(tmp_path, [_row(OTHER, OTHER.index("UNCERTAIN"), ())])
        path = state / "ledger.json"
        before = path.read_bytes()
        assert record_splits(state, {LINE: _parts()}) == 0
        assert path.read_bytes() == before
