"""Tests for applying reviewed thorn corrections across a data file."""

from __future__ import annotations

import pytest

from boslexicon.models.thorn_fix import ThornRow
from boslexicon.reconcile.ledger import Failure, _load_ledger, _save_ledger
from boslexicon.services.thorn_fix import ThornFixer
from boslexicon.services.thorn_fix_run import ThornFixRun

A = "aa@<B>aa.</B> a thing@aa"
BODY = "bb@<B>bb.</B> UNCERTAIN :-- Hē sæde bæs wordes@bb"
HEAD = "worpigcaerse@<B>worpig-cǣrse,</B> UNCERTAIN a herb@worpig-cærse"
M = "worr@<B>worr.</B> a thing@worr"
Z = "zz@<B>zz.</B> a thing@zz"
HEAD_FIXED = "worthigcaerse@<B>worþig-cǣrse,</B> UNCERTAIN a herb@worþig-cærse"


def _row(line: str, token: str, suggestion: str, where: str = "body") -> ThornRow:
    key, _, rest = line.partition("@")
    body, _, head = rest.rpartition("@")
    field = body if where == "body" else head
    start = field.index(token)
    context = field[max(0, start - 30) : start + len(token) + 30]
    return ThornRow(1, key, where, token, suggestion, context)


def _failure(line: str) -> Failure:
    return Failure(
        raw_line=line,
        offset=line.index("UNCERTAIN"),
        flag="UNCERTAIN",
        reason="anchor",
        query_words=("x",),
        field="fulltext",
        passage=None,
    )


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "oe_bt.txt"
    data.write_text("\n".join([A, BODY, HEAD, M, Z]) + "\n", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    _save_ledger(state, [_failure(BODY), _failure(HEAD)])
    return data, state


ROWS = [_row(BODY, "bæs", "þæs"), _row(HEAD, "worpig", "worþig", "headword")]


def _run(paths, rows=ROWS, **kw):
    data, state = paths
    return ThornFixRun(ThornFixer(), data_file=data, state_dir=state).run(rows, **kw)


def test_a_body_fix_changes_the_line_in_place(paths):
    _run(paths)
    lines = paths[0].read_text(encoding="utf-8").split("\n")
    assert BODY.replace("bæs", "þæs") in lines
    assert lines.index(BODY.replace("bæs", "þæs")) == 1


def test_a_headword_fix_moves_the_line_to_its_sorted_place(paths):
    report = _run(paths)
    lines = paths[0].read_text(encoding="utf-8").split("\n")
    assert lines == [A, BODY.replace("bæs", "þæs"), M, HEAD_FIXED, Z, ""]
    assert report.moved_lines == 1


def test_the_file_stays_in_key_order_and_keeps_its_final_newline(paths):
    _run(paths)
    text = paths[0].read_text(encoding="utf-8")
    keys = [ln.partition("@")[0] for ln in text.removesuffix("\n").split("\n")]
    assert keys == sorted(keys)
    assert text.endswith("\n")


def test_ledger_rows_follow_their_lines_with_the_right_offsets(paths):
    report = _run(paths)
    rows = _load_ledger(paths[1])
    new_body = BODY.replace("bæs", "þæs")
    assert [r.raw_line for r in rows] == [new_body, HEAD_FIXED]
    assert [r.offset for r in rows] == [
        new_body.index("UNCERTAIN"),
        HEAD_FIXED.index("UNCERTAIN"),
    ]
    assert report.rows_rekeyed == 2


def test_a_dry_run_reports_and_writes_nothing(paths):
    before = paths[0].read_text(encoding="utf-8")
    report = _run(paths, dry_run=True)
    assert paths[0].read_text(encoding="utf-8") == before
    assert _load_ledger(paths[1])[0].raw_line == BODY
    assert (report.fixed_lines, report.applied, report.written) == (2, 2, False)


def test_a_second_run_reports_every_row_as_unmatched_and_changes_nothing(paths):
    _run(paths)
    after = paths[0].read_text(encoding="utf-8")
    again = _run(paths)
    assert again.written is False
    assert len(again.unmatched) == 2
    assert paths[0].read_text(encoding="utf-8") == after


def test_a_row_for_a_missing_line_is_unmatched(paths):
    stray = ThornRow(1, "nokey", "body", "bæs", "þæs", "bæs")
    report = _run(paths, [*ROWS, stray])
    assert report.unmatched == (stray,)
    assert report.applied == 2


def test_identical_rows_for_two_lines_with_one_key_both_count_as_matched(tmp_path):
    first = "worpigcaerse@<B>worpig-cǣrse,</B> a herb@worpig-cærse"
    second = "worpigcaerse@<B>worpig-cǣrse.</B> Add: x@worpig-cærse"
    data = tmp_path / "d.txt"
    data.write_text("\n".join([first, second]) + "\n", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    rows = [
        _row(first, "worpig", "worþig", "headword"),
        _row(second, "worpig", "worþig", "headword"),
    ]
    report = ThornFixRun(ThornFixer(), data_file=data, state_dir=state).run(rows)
    assert (report.fixed_lines, report.applied, report.unmatched) == (2, 2, ())
