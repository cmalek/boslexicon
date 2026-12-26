"""Tests for splitting a whole data file, in sorted order, under the ledger."""

from __future__ import annotations

from pathlib import Path

import pytest

from boslexicon.models.entry_split import Acceptance
from boslexicon.reconcile.ledger import Failure, _load_ledger, _save_ledger
from boslexicon.services.entry_split_run import EntrySplitRun
from boslexicon.services.entry_splitter import EntrySplitter

BEGRAFAN = (
    "begrafan@<B>be-grafan.</B> <I>Add:</I> [bi-graban: UNCERTAIN pi-graban]: "
    "<B>be-grindan.</B> <I>Dele</I> <B>I.</B> UNCERTAIN <I>and see</I> sinder@be-grafan"
)
PART0 = (
    "begrafan@<B>be-grafan.</B> <I>Add:</I> [bi-graban: UNCERTAIN pi-graban]@be-grafan"
)
PART1 = (
    "begrindan@<B>be-grindan.</B> <I>Dele</I> <B>I.</B> UNCERTAIN "
    "<I>and see</I> sinder@be-grindan"
)
BEFORE = "begrafan@<B>be-grafan,</B> bi-grafan; <I>To bury</I>@be-grafan"
MAIN = "begrindan@<B>be-grindan;</B> <I>to grind</I>@be-grindan"
AFTER = "begripan@<B>be-grīpan;</B> <I>To gripe</I>@be-gripan"


@pytest.fixture
def data(tmp_path: Path) -> Path:
    path = tmp_path / "oe_bt.txt"
    path.write_text(f"{BEFORE}\n{BEGRAFAN}\n{MAIN}\n{AFTER}\n", encoding="utf-8")
    return path


def _run(tmp_path: Path, data: Path, **kwargs) -> EntrySplitRun:
    return EntrySplitRun(
        EntrySplitter(**kwargs), data_file=data, state_dir=tmp_path / "state"
    )


def _lines(data: Path) -> list[str]:
    return data.read_text(encoding="utf-8").split("\n")


class TestApply:
    def test_new_entries_go_in_key_order_after_lines_with_the_same_key(
        self, tmp_path, data
    ):
        _run(tmp_path, data).run()
        assert _lines(data) == [BEFORE, PART0, MAIN, PART1, AFTER, ""]

    def test_the_report_counts_what_was_done(self, tmp_path, data):
        report = _run(tmp_path, data).run()
        assert (report.split_lines, report.new_entries, report.written) == (1, 1, True)

    def test_a_second_run_finds_nothing(self, tmp_path, data):
        _run(tmp_path, data).run()
        again = _run(tmp_path, data).run()
        assert (again.split_lines, again.new_entries) == (0, 0)

    def test_a_key_after_every_line_goes_last(self, tmp_path):
        path = tmp_path / "d.txt"
        line = "aa@<B>aa.</B> v. x: <B>zz.</B> v. y@aa"
        path.write_text(line + "\nbb@<B>bb.</B> v. q@bb\n", encoding="utf-8")
        _run(tmp_path, path).run()
        assert _lines(path)[-2:] == ["zz@<B>zz.</B> v. y@zz", ""]

    def test_the_final_newline_and_odd_characters_survive(self, tmp_path):
        path = tmp_path / "d.txt"
        odd = "cc@<B>cc.</B> text\u2028more\x0cend@cc"
        path.write_text(odd + "\n" + BEGRAFAN, encoding="utf-8")  # no final newline
        _run(tmp_path, path).run()
        text = path.read_text(encoding="utf-8")
        assert odd in text.split("\n")
        assert not text.endswith("\n")


class TestDryRun:
    def test_a_dry_run_reports_but_writes_nothing(self, tmp_path, data):
        before = data.read_bytes()
        report = _run(tmp_path, data).run(dry_run=True)
        assert (report.split_lines, report.new_entries, report.written) == (1, 1, False)
        assert data.read_bytes() == before


class TestLedger:
    def _seed(self, tmp_path) -> Path:
        state = tmp_path / "state"
        state.mkdir()
        first = BEGRAFAN.index("UNCERTAIN")
        second = BEGRAFAN.index("UNCERTAIN", first + 1)
        rows = [
            Failure(BEGRAFAN, at, "UNCERTAIN", "shared-line", (), "fulltext", None)
            for at in (first, second)
        ]
        _save_ledger(state, rows)
        return state

    def test_rows_follow_their_flags_onto_the_new_lines(self, tmp_path, data):
        state = self._seed(tmp_path)
        _run(tmp_path, data).run()
        assert [r.raw_line for r in _load_ledger(state)] == [PART0, PART1]

    def test_a_dry_run_leaves_the_ledger_alone(self, tmp_path, data):
        state = self._seed(tmp_path)
        before = (state / "ledger.json").read_bytes()
        _run(tmp_path, data).run(dry_run=True)
        assert (state / "ledger.json").read_bytes() == before

    def test_a_rerun_after_a_failed_file_write_still_splits(
        self, tmp_path, data, monkeypatch
    ):
        state = self._seed(tmp_path)

        def boom(*_args, **_kwargs):
            msg = "disk full"
            raise OSError(msg)

        monkeypatch.setattr(
            "boslexicon.services.entry_split_run.atomic_write_text", boom
        )
        with pytest.raises(OSError, match="disk full"):
            _run(tmp_path, data).run()
        monkeypatch.undo()
        _run(tmp_path, data).run()
        assert PART1 in _lines(data)
        assert [r.raw_line for r in _load_ledger(state)] == [PART0, PART1]


class TestReview:
    NO_CUE = (
        "gerihtan@<B>ge-rihtan.</B> Hml. Th. i. 40, 29."
        "<B>ge-rinning,</B> e; <I>f. Coagulation</I>@ge-rihtan"
    )

    def test_review_boundaries_are_reported_and_not_applied(self, tmp_path):
        path = tmp_path / "d.txt"
        path.write_text(self.NO_CUE + "\n", encoding="utf-8")
        report = _run(tmp_path, path).run()
        assert report.new_entries == 0
        assert [(r.line_number, r.key, r.headword) for r in report.review] == [
            (1, "gerihtan", "ge-rinning")
        ]
        assert _lines(path) == [self.NO_CUE, ""]

    def test_include_review_applies_them(self, tmp_path):
        path = tmp_path / "d.txt"
        path.write_text(self.NO_CUE + "\n", encoding="utf-8")
        report = _run(tmp_path, path, include_review=True).run()
        assert (report.new_entries, report.review) == (1, ())


class TestAcceptedReview:
    NO_CUE = TestReview.NO_CUE

    def _data(self, tmp_path):
        path = tmp_path / "d.txt"
        path.write_text(self.NO_CUE + "\n", encoding="utf-8")
        return path

    def _accept(self, tmp_path):
        report = _run(tmp_path, self._data(tmp_path)).run(dry_run=True)
        (item,) = report.review
        return Acceptance(item.key, item.headword, item.occurrence, item.context)

    def test_an_accepted_boundary_is_split_and_leaves_the_review_list(self, tmp_path):
        accepted = frozenset({self._accept(tmp_path)})
        report = _run(tmp_path, self._data(tmp_path), accepted=accepted).run()
        assert (report.new_entries, report.review, report.unmatched) == (1, (), ())

    def test_an_accepted_row_that_matches_no_boundary_is_reported(self, tmp_path):
        stale = Acceptance("nokey", "nohead", 1, "")
        report = _run(tmp_path, self._data(tmp_path), accepted=frozenset({stale})).run()
        assert report.unmatched == (stale,)
        assert report.new_entries == 0
