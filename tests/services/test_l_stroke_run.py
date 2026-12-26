"""Tests for restoring ł across a whole data file."""

from __future__ import annotations

import pytest

from boslexicon.reconcile.ledger import Failure, _load_ledger, _save_ledger
from boslexicon.services.l_stroke import LStrokeRestorer
from boslexicon.services.l_stroke_run import LStrokeRun

CHANGED = "bb@<B>bb.</B> UNCERTAIN :-- Gēmde l hǣlde hiā, Lk. 6, 1.@bb"
RESTORED = CHANGED.replace(" l ", " ł ")
PLAIN = "aa@<B>aa.</B> :-- cite, Bt. 32, l; Fox 114, 9.@aa"


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "oe_bt.txt"
    data.write_text("\n".join([PLAIN, CHANGED, PLAIN]) + "\n", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    _save_ledger(
        state,
        [
            Failure(
                raw_line=CHANGED,
                offset=CHANGED.index("UNCERTAIN"),
                flag="UNCERTAIN",
                reason="anchor",
                query_words=("hiā",),
                field="fulltext",
                passage=None,
            )
        ],
    )
    return data, state


def _run(paths, **kw):
    data, state = paths
    return LStrokeRun(LStrokeRestorer(), data_file=data, state_dir=state).run(**kw)


def test_the_file_is_rewritten_and_the_final_newline_kept(paths):
    report = _run(paths)
    text = paths[0].read_text(encoding="utf-8")
    assert text == "\n".join([PLAIN, RESTORED, PLAIN]) + "\n"
    assert (report.changed_lines, report.restored, report.written) == (1, 1, True)


def test_the_ledger_row_follows_the_changed_line(paths):
    report = _run(paths)
    (row,) = _load_ledger(paths[1])
    assert row.raw_line == RESTORED
    assert row.offset == RESTORED.index("UNCERTAIN")
    assert report.rows_rekeyed == 1


def test_a_dry_run_reports_and_writes_nothing(paths):
    before = paths[0].read_text(encoding="utf-8")
    report = _run(paths, dry_run=True)
    assert paths[0].read_text(encoding="utf-8") == before
    assert _load_ledger(paths[1])[0].raw_line == CHANGED
    assert (report.changed_lines, report.restored, report.written) == (1, 1, False)


def test_a_second_run_changes_nothing(paths):
    _run(paths)
    again = _run(paths)
    assert (again.changed_lines, again.restored, again.written) == (0, 0, False)


def test_each_change_shows_its_line_key_and_the_text_around_it(paths):
    (change,) = _run(paths, dry_run=True).changes
    assert (change.line_number, change.key) == (2, "bb")
    assert "Gēmde ł hǣlde" in change.context


def test_lines_split_on_newline_only(tmp_path):
    line = "bb@<B>bb.</B> a\u2028b :-- Gēmde l hǣlde@bb"
    data = tmp_path / "d.txt"
    data.write_text(line + "\n", encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    _run((data, state))
    assert data.read_text(encoding="utf-8") == line.replace(" l ", " ł ") + "\n"
