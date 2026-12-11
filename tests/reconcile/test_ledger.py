"""
Tests for :mod:`boslexicon.reconcile.ledger`.

These exercise the run-lifecycle rules in
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
sections 4 and 5, and the matching step of
``docs/superpowers/plans/2026-12-08-reconcile-flags.md`` (Task 4). Every
test uses ``tmp_path``; none of them write a real ``reconcile/ledger.json``
into the repository.
"""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from boslexicon.reconcile.ledger import (
    LEDGER_FILENAME,
    Counts,
    Failure,
    Instance,
    OpenRun,
    Run,
    _load_ledger,
    _load_run,
    _maybe_finish,
    _save_ledger,
    _save_run,
    append_failure,
    atomic_write_text,
    counts,
    open_run,
    record_splice,
    record_success,
    set_entry_ids,
    set_entry_ids_many,
)

FLAG = "UNCERTAIN"
OTHER_FLAG = "ILLEGIBLE"

LINE_A = "the first UNCERTAIN line"
LINE_B = "the second UNCERTAIN line"
LINE_C = "the third UNCERTAIN line"

OFFSET_A = LINE_A.index(FLAG)
OFFSET_B = LINE_B.index(FLAG)
OFFSET_C = LINE_C.index(FLAG)

INSTANCE_A = Instance(LINE_A, OFFSET_A)
INSTANCE_B = Instance(LINE_B, OFFSET_B)
INSTANCE_C = Instance(LINE_C, OFFSET_C)


def _failure(
    instance: Instance,
    flag: str = FLAG,
    reason: str = "anchor",
    query_words: tuple[str, ...] = (),
    field: str | None = None,
    passage: str | None = None,
) -> Failure:
    return Failure(
        raw_line=instance.raw_line,
        offset=instance.offset,
        flag=flag,
        reason=reason,
        query_words=query_words,
        field=field,
        passage=passage,
    )


def _read_json(path) -> object:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


class TestAppendFailure:
    """``append_failure`` adds one row and saves atomically."""

    def test_append_adds_one_row(self, tmp_path):
        append_failure(tmp_path, _failure(INSTANCE_A, reason="anchor"))

        rows = _read_json(tmp_path / "ledger.json")
        assert len(rows) == 1
        assert rows[0]["raw_line"] == LINE_A
        assert rows[0]["offset"] == OFFSET_A
        assert rows[0]["flag"] == FLAG
        assert rows[0]["reason"] == "anchor"
        assert rows[0]["query_words"] == []
        assert rows[0]["field"] is None
        assert rows[0]["passage"] is None

    def test_append_twice_keeps_both_rows(self, tmp_path):
        append_failure(tmp_path, _failure(INSTANCE_A))
        append_failure(
            tmp_path,
            _failure(
                INSTANCE_B,
                reason="disagree",
                query_words=("ac", "aec"),
                field="examples",
                passage="(",
            ),
        )

        rows = _read_json(tmp_path / "ledger.json")
        assert len(rows) == 2
        assert rows[1]["reason"] == "disagree"
        assert rows[1]["query_words"] == ["ac", "aec"]
        assert rows[1]["field"] == "examples"
        assert rows[1]["passage"] == "("


class TestAtomicReplace:
    """
    Both files are replaced by writing a temporary file in the same
    directory and renaming it, so a reader never sees a half-written
    file.
    """

    def test_no_tmp_file_remains_after_append(self, tmp_path):
        append_failure(tmp_path, _failure(INSTANCE_A))

        leftovers = list(tmp_path.glob("*.tmp"))
        assert leftovers == []

    def test_ledger_is_one_complete_document_after_append(self, tmp_path):
        append_failure(tmp_path, _failure(INSTANCE_A))
        append_failure(tmp_path, _failure(INSTANCE_B))

        # json.load raises on a truncated or otherwise malformed file, so
        # a successful parse here is itself proof the file is complete.
        rows = _read_json(tmp_path / "ledger.json")
        assert isinstance(rows, list)
        assert len(rows) == 2

    def test_run_json_is_one_complete_document_after_open(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        record = _read_json(tmp_path / "run.json")
        assert record["flag"] == FLAG
        assert record["status"] == "running"
        leftovers = list(tmp_path.glob("*.tmp"))
        assert leftovers == []


class TestOpenRunFreshStart:
    """A missing or ``finished`` record starts a new ``running`` snapshot."""

    def test_missing_record_starts_running_snapshot_of_all_instances(
        self, tmp_path
    ):
        result = open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        assert result == OpenRun(
            must_exit=False, to_fetch=(INSTANCE_A, INSTANCE_B)
        )
        record = _read_json(tmp_path / "run.json")
        assert record["flag"] == FLAG
        assert record["status"] == "running"
        assert record["start"] == [list(INSTANCE_A), list(INSTANCE_B)]
        assert record["successes"] == []
        assert record["repairs"] == []

    def test_finished_record_starts_a_new_snapshot(self, tmp_path):
        # Run to completion: one success, one failure, so the run
        # finishes on its own.
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

        # A later start, even with the same flag, snapshots fresh.
        result = open_run(tmp_path, FLAG, [INSTANCE_C])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_C,))
        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "running"
        assert record["start"] == [list(INSTANCE_C)]
        assert record["successes"] == []
        assert record["repairs"] == []

    def test_does_not_fetch_this_flags_ledger_rows_still_present(
        self, tmp_path
    ):
        # A failure recorded with no run in progress at all (as if left
        # over from a run that later finished and was never resumed).
        append_failure(tmp_path, _failure(INSTANCE_C, reason="anchor"))

        result = open_run(tmp_path, FLAG, [INSTANCE_C])

        assert result.to_fetch == ()
        rows = _read_json(tmp_path / "ledger.json")
        assert len(rows) == 1
        assert rows[0]["raw_line"] == LINE_C

    def test_fresh_start_with_every_instance_already_a_row_finishes(
        self, tmp_path
    ):
        # Every current instance is already a surviving ledger row for
        # this flag, so there is nothing left to fetch: this fresh open
        # must finish on its own, the same way `_resume` would, instead
        # of leaving `run.json` "running" forever.
        append_failure(tmp_path, _failure(INSTANCE_C, reason="anchor"))

        result = open_run(tmp_path, FLAG, [INSTANCE_C])

        assert result.to_fetch == ()
        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

        # A "running" record for this flag that never finished used to
        # make every other flag's `open_run` call exit early; a
        # finished record must not.
        other_result = open_run(tmp_path, OTHER_FLAG, [INSTANCE_A])

        assert other_result.must_exit is False

    def test_fresh_start_drops_this_flags_row_whose_line_is_gone(
        self, tmp_path
    ):
        append_failure(tmp_path, _failure(INSTANCE_C, reason="anchor"))

        # INSTANCE_C's raw line is not among the current instances.
        result = open_run(tmp_path, FLAG, [INSTANCE_A])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_A,))
        rows = _read_json(tmp_path / "ledger.json")
        assert rows == []
        record = _read_json(tmp_path / "run.json")
        assert record["repairs"] == []

    def test_fresh_start_leaves_other_flags_ledger_rows_untouched(
        self, tmp_path
    ):
        append_failure(tmp_path, _failure(INSTANCE_A, flag=OTHER_FLAG))

        open_run(tmp_path, FLAG, [INSTANCE_B])

        rows = _read_json(tmp_path / "ledger.json")
        assert len(rows) == 1
        assert rows[0]["flag"] == OTHER_FLAG
        assert rows[0]["raw_line"] == LINE_A


class TestOpenRunResume:
    """Resuming a ``running`` snapshot for the same flag."""

    def test_resume_skips_a_recorded_failure(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        result = open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_A,))

    def test_resume_skips_a_recorded_success_not_in_the_ledger(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)

        # The success is never a ledger row.
        assert _read_json(tmp_path / "ledger.json") == []

        result = open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_B,))

    def test_resume_drops_a_missing_raw_line_and_records_a_repair(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        # The file has changed out from under the run: INSTANCE_B's raw
        # line is gone. INSTANCE_A was never attempted, so it is still
        # to be fetched; the run is not finished yet.
        result = open_run(tmp_path, FLAG, [INSTANCE_A])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_A,))
        rows = _read_json(tmp_path / "ledger.json")
        assert rows == []
        record = _read_json(tmp_path / "run.json")
        assert record["repairs"] == [list(INSTANCE_B)]
        assert record["status"] == "running"

    def test_resume_repairs_an_unjudged_instance_whose_raw_line_vanished(
        self, tmp_path
    ):
        # Neither instance has been judged yet: no success, no ledger
        # row for either one. INSTANCE_B's raw line is gone anyway --
        # the crash window between a successful write landing on disk
        # and the matching `record_success` call leaves exactly this
        # shape, with no ledger row to catch it.
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        result = open_run(tmp_path, FLAG, [INSTANCE_A])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_A,))
        record = _read_json(tmp_path / "run.json")
        assert record["repairs"] == [list(INSTANCE_B)]
        assert list(INSTANCE_B) not in record["successes"]
        # INSTANCE_A is still unjudged, so the run is not finished yet.
        assert record["status"] == "running"

    def test_resume_with_no_current_instances_repairs_the_sole_start_instance(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A])

        result = open_run(tmp_path, FLAG, [])

        assert result == OpenRun(must_exit=False, to_fetch=())
        record = _read_json(tmp_path / "run.json")
        assert record["repairs"] == [list(INSTANCE_A)]
        assert record["successes"] == []
        assert record["status"] == "finished"

    def test_resume_does_not_repair_a_success_whose_raw_line_is_absent(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)

        # INSTANCE_A's raw line is gone from the file too, exactly as
        # a real write would leave it. INSTANCE_B is still unjudged.
        result = open_run(tmp_path, FLAG, [INSTANCE_B])

        assert result == OpenRun(must_exit=False, to_fetch=(INSTANCE_B,))
        record = _read_json(tmp_path / "run.json")
        assert record["successes"] == [list(INSTANCE_A)]
        assert list(INSTANCE_A) not in record["repairs"]

    def test_resumed_run_finishes_once_every_start_instance_is_accounted_for(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

    def test_repair_is_not_a_success(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))
        open_run(tmp_path, FLAG, [INSTANCE_A])

        record = _read_json(tmp_path / "run.json")
        assert record["repairs"] == [list(INSTANCE_B)]
        assert list(INSTANCE_B) not in record["successes"]


class TestCrashBetweenRunWriteAndLedgerWrite:
    """
    ``run.json`` is saved before ``ledger.json``, so a crash between the
    two writes leaves a repair recorded in ``run.json`` while the stale
    ledger row it replaces is still on disk. The next call must not
    refetch that instance, must drop the stale row once it runs again,
    and must not count that row as both a failure and a repair in the
    meantime.
    """

    @staticmethod
    def _simulate_crash(tmp_path):
        # `run.json` already shows INSTANCE_B as a repair, as if the
        # process died right after that write landed...
        run_record = {
            "flag": FLAG,
            "status": "running",
            "start": [list(INSTANCE_A), list(INSTANCE_B)],
            "successes": [],
            "repairs": [list(INSTANCE_B)],
        }
        (tmp_path / "run.json").write_text(
            json.dumps(run_record), encoding="utf-8"
        )
        # ...but `ledger.json` was never rewritten: INSTANCE_B's row,
        # which that repair was supposed to replace, is still there.
        stale_rows = [
            {
                "raw_line": INSTANCE_B.raw_line,
                "offset": INSTANCE_B.offset,
                "flag": FLAG,
                "reason": "anchor",
                "query_words": [],
                "field": None,
                "passage": None,
            }
        ]
        (tmp_path / "ledger.json").write_text(
            json.dumps(stale_rows), encoding="utf-8"
        )

    def test_counts_do_not_double_count_the_stale_row(self, tmp_path):
        self._simulate_crash(tmp_path)

        result = counts(tmp_path, FLAG)

        assert result.repairs == 1
        assert result.failed == 0

    def test_next_open_run_does_not_refetch_and_drops_the_stale_row(
        self, tmp_path
    ):
        self._simulate_crash(tmp_path)

        # INSTANCE_B's raw line is still gone from the file.
        result = open_run(tmp_path, FLAG, [INSTANCE_A])

        assert INSTANCE_B not in result.to_fetch
        assert result.to_fetch == (INSTANCE_A,)

        rows = _read_json(tmp_path / "ledger.json")
        assert rows == []

        final_counts = counts(tmp_path, FLAG)
        assert final_counts.repairs == 1
        assert final_counts.failed == 0


class TestOpenRunOtherFlagRunning:
    """A ``running`` snapshot for a different flag is left untouched."""

    def test_different_flag_must_exit_without_changing_anything(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        run_before = (tmp_path / "run.json").read_bytes()
        ledger_before = (tmp_path / "ledger.json").read_bytes()

        result = open_run(tmp_path, OTHER_FLAG, [INSTANCE_C])

        assert result == OpenRun(must_exit=True, to_fetch=())
        assert (tmp_path / "run.json").read_bytes() == run_before
        assert (tmp_path / "ledger.json").read_bytes() == ledger_before
        assert list(tmp_path.glob("*.tmp")) == []


class TestRecordSuccess:
    """``record_success`` adds to the running snapshot's successes."""

    def test_raises_without_a_running_snapshot(self, tmp_path):
        with pytest.raises(RuntimeError):
            record_success(tmp_path, LINE_A, OFFSET_A)

    def test_success_is_added_to_the_running_snapshot(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        record_success(tmp_path, LINE_A, OFFSET_A)

        record = _read_json(tmp_path / "run.json")
        assert record["successes"] == [list(INSTANCE_A)]
        assert record["status"] == "running"

    def test_run_finishes_once_every_start_instance_is_a_success(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])

        record_success(tmp_path, LINE_A, OFFSET_A)
        record_success(tmp_path, LINE_B, OFFSET_B)

        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

    def test_repeated_success_for_the_same_instance_does_not_raise(
        self, tmp_path
    ):
        # Two byte-identical flagged lines are one `Instance`, so the
        # resolve loop can judge it twice. The second `record_success`
        # call for it runs after the run has already finished, and must
        # neither raise nor change the record.
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

        record_success(tmp_path, LINE_A, OFFSET_A)

        assert _read_json(tmp_path / "run.json") == record

    def test_a_not_yet_recorded_instance_against_a_finished_run_still_raises(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        record_success(tmp_path, LINE_A, OFFSET_A)
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        record = _read_json(tmp_path / "run.json")
        assert record["status"] == "finished"

        with pytest.raises(RuntimeError):
            record_success(tmp_path, LINE_C, OFFSET_C)


class TestStartedCountsGluedFlag:
    """
    Started is every occurrence of the flag string, including a flag
    glued to a neighboring letter, as in ``UNCERTAINdeorc``.
    """

    def test_glued_flag_in_m_uncertaindeorc_counts_as_one_instance(
        self, tmp_path
    ):
        line = "M UNCERTAINdeorc"
        offset = line.index("UNCERTAIN")
        glued_instance = Instance(line, offset)

        open_run(tmp_path, FLAG, [glued_instance])

        result = counts(tmp_path, FLAG)
        assert result.started == 1

    def test_glued_flag_is_also_the_start_raw_line_in_run_json(
        self, tmp_path
    ):
        line = "M UNCERTAINdeorc"
        offset = line.index("UNCERTAIN")

        open_run(tmp_path, FLAG, [Instance(line, offset)])

        record = _read_json(tmp_path / "run.json")
        assert record["start"] == [[line, offset]]


class TestCounts:
    """``counts`` reports started, successful, failed, repairs, attempted."""

    def test_no_run_record_is_all_zero(self, tmp_path):
        result = counts(tmp_path, FLAG)
        assert result == Counts(
            started=0, successful=0, failed=0, repairs=0, attempted=0
        )

    def test_run_record_for_a_different_flag_is_all_zero(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A])

        result = counts(tmp_path, OTHER_FLAG)

        assert result == Counts(
            started=0, successful=0, failed=0, repairs=0, attempted=0
        )

    def test_attempted_is_successful_plus_failed_plus_repairs(
        self, tmp_path
    ):
        open_run(
            tmp_path, FLAG, [INSTANCE_A, INSTANCE_B, INSTANCE_C]
        )
        record_success(tmp_path, LINE_A, OFFSET_A)
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))

        result = counts(tmp_path, FLAG)

        assert result == Counts(
            started=3, successful=1, failed=1, repairs=0, attempted=2
        )

    def test_failed_only_counts_this_flags_rows_still_in_the_snapshot(
        self, tmp_path
    ):
        open_run(tmp_path, FLAG, [INSTANCE_A])
        append_failure(tmp_path, _failure(INSTANCE_A, flag=OTHER_FLAG))

        result = counts(tmp_path, FLAG)

        assert result.failed == 0

    def test_repairs_are_counted_but_are_not_successes(self, tmp_path):
        open_run(tmp_path, FLAG, [INSTANCE_A, INSTANCE_B])
        append_failure(tmp_path, _failure(INSTANCE_B, reason="anchor"))
        open_run(tmp_path, FLAG, [INSTANCE_A])

        result = counts(tmp_path, FLAG)

        assert result.repairs == 1
        assert result.successful == 0
        assert result.started == 2
        assert result.attempted == 1


class TestDataclasses:
    """The small, named shapes hold the fields the ADR requires."""

    def test_failure_holds_all_required_fields(self):
        failure = Failure(
            raw_line=LINE_A,
            offset=OFFSET_A,
            flag=FLAG,
            reason="anchor",
            query_words=("ac",),
            field="examples",
            passage=None,
        )
        assert failure.instance == INSTANCE_A

    def test_run_holds_flag_status_and_three_instance_lists(self):
        run = Run(
            flag=FLAG,
            status="running",
            start=(INSTANCE_A,),
            successes=(),
            repairs=(),
        )
        assert run.flag == FLAG
        assert run.status == "running"
        assert run.start == (INSTANCE_A,)


OLD_LINE = "the old UNCERTAIN line"
NEW_LINE = "the new, edited UNCERTAIN line"
OLD_OFFSET = 90
NEW_OFFSET = 87


def _rekeyed_row() -> Failure:
    """A row whose line was edited: new key, original start instance."""
    return Failure(
        raw_line=NEW_LINE,
        offset=NEW_OFFSET,
        flag=FLAG,
        reason="anchor",
        query_words=(),
        field=None,
        passage=None,
        entry_ids=("000465",),
        origin_raw_line=OLD_LINE,
        origin_offset=OLD_OFFSET,
    )


def _running_run_over_old_instance() -> Run:
    return Run(
        flag=FLAG,
        status="running",
        start=(Instance(OLD_LINE, OLD_OFFSET),),
        successes=(),
        repairs=(),
    )


class TestOriginAccounting:
    """A row's origin is the start instance it accounts for."""

    def test_old_rows_load_with_defaults(self, tmp_path):
        old_row = {
            "raw_line": LINE_A,
            "offset": OFFSET_A,
            "flag": FLAG,
            "reason": "anchor",
            "query_words": [],
            "field": None,
            "passage": None,
        }
        (tmp_path / "ledger.json").write_text(json.dumps([old_row]))

        (row,) = _load_ledger(tmp_path)

        assert row.entry_ids == ()
        assert row.origin == row.instance == INSTANCE_A

    def test_round_trip_keeps_new_fields(self, tmp_path):
        row = _rekeyed_row()
        assert row.origin != row.instance

        _save_ledger(tmp_path, [row])

        assert _load_ledger(tmp_path) == [row]

    def test_rekeyed_row_still_accounts_for_its_start_instance(
        self, tmp_path
    ):
        run = _running_run_over_old_instance()
        _save_run(tmp_path, run)
        _save_ledger(tmp_path, [_rekeyed_row()])

        finished = _maybe_finish(run, [_rekeyed_row()])

        assert finished.status == "finished"
        assert counts(tmp_path, FLAG) == Counts(
            started=1, successful=0, failed=1, repairs=0, attempted=1
        )

    def test_resume_keeps_a_rekeyed_row_and_does_not_repair_its_start_instance(
        self, tmp_path
    ):
        _save_run(tmp_path, _running_run_over_old_instance())
        _save_ledger(tmp_path, [_rekeyed_row()])

        # OLD_LINE is gone from the file; NEW_LINE holds the flag.
        result = open_run(tmp_path, FLAG, [Instance(NEW_LINE, NEW_OFFSET)])

        assert result == OpenRun(must_exit=False, to_fetch=())
        run = _load_run(tmp_path)
        assert run is not None
        assert run.repairs == ()
        assert _load_ledger(tmp_path) == [_rekeyed_row()]

    def test_new_run_resets_origins(self, tmp_path):
        finished = replace(_running_run_over_old_instance(), status="finished")
        _save_run(tmp_path, finished)
        _save_ledger(tmp_path, [_rekeyed_row()])

        result = open_run(tmp_path, FLAG, [Instance(NEW_LINE, NEW_OFFSET)])

        assert result == OpenRun(must_exit=False, to_fetch=())
        (row,) = _load_ledger(tmp_path)
        assert row.origin == row.instance == Instance(NEW_LINE, NEW_OFFSET)
        assert row.origin_raw_line is None
        assert row.origin_offset is None
        run = _load_run(tmp_path)
        assert run is not None
        assert run.start == (Instance(NEW_LINE, NEW_OFFSET),)
        assert run.status == "finished"


SPLICE_FLAG = "UNCERTAIN"
SPLICE_OLD_LINE = (
    SPLICE_FLAG
    + " "
    + "a" * 240
    + " "
    + "b" * 140
    + SPLICE_FLAG
    + " tail"
)


def _row_on(
    raw_line: str, offset: int, flag: str = SPLICE_FLAG, **extra
) -> Failure:
    return Failure(
        raw_line=raw_line,
        offset=offset,
        flag=flag,
        reason="anchor",
        query_words=(),
        field=None,
        passage=None,
        entry_ids=("000465",),
        **extra,
    )


class TestRecordSplice:
    """``record_splice`` re-keys the rows of a line after a window edit."""

    def test_shifts_later_rows_and_drops_cleared_ones(self, tmp_path):
        old_line = "x" * 10 + FLAG + "y" * 381 + FLAG + "z" * 20
        first, second = 10, 400
        assert old_line[first : first + len(FLAG)] == FLAG
        assert old_line[second : second + len(FLAG)] == FLAG
        start, end = 0, 249
        snippet = "s" * (end - start - 30)
        new_line = old_line[:start] + snippet + old_line[end:]
        _save_ledger(
            tmp_path,
            [_row_on(old_line, first), _row_on(old_line, second)],
        )

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, start, end, snippet
        )

        assert dropped == 1
        (row,) = _load_ledger(tmp_path)
        assert row.raw_line == new_line
        assert row.offset == 370
        assert new_line[row.offset : row.offset + len(FLAG)] == FLAG
        assert row.origin == Instance(old_line, second)
        assert row.entry_ids == ("000465",)

    def test_keeps_other_flag_inside_window_when_it_survives(self, tmp_path):
        old_line = f"aa {FLAG} bb {OTHER_FLAG} cc {OTHER_FLAG} dd"
        start, end = 0, old_line.index(" dd")
        snippet = f"zz {OTHER_FLAG} yy"
        new_line = old_line[:start] + snippet + old_line[end:]
        survivor = _row_on(
            old_line, old_line.index(OTHER_FLAG), flag=OTHER_FLAG
        )
        gone_flag = "GAP"
        gone = _row_on(old_line, 3, flag=gone_flag)
        cleared = _row_on(old_line, old_line.index(FLAG))
        _save_ledger(tmp_path, [cleared, survivor, gone])

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, start, end, snippet
        )

        assert dropped == 2
        (row,) = _load_ledger(tmp_path)
        assert row.flag == OTHER_FLAG
        assert row.raw_line == new_line
        assert row.offset == start + snippet.index(OTHER_FLAG)
        assert row.origin == survivor.instance

    def test_two_rows_of_one_other_flag_in_a_window_keep_distinct_offsets(
        self, tmp_path
    ):
        old_line = f"aa {FLAG} bb {OTHER_FLAG} cc {OTHER_FLAG} dd"
        start, end = 0, old_line.index(" dd")
        snippet = f"zz {OTHER_FLAG} yy {OTHER_FLAG} xx"
        new_line = old_line[:start] + snippet + old_line[end:]
        first_at = old_line.index(OTHER_FLAG)
        second_at = old_line.index(OTHER_FLAG, first_at + 1)
        rows = [
            _row_on(old_line, old_line.index(FLAG)),
            _row_on(old_line, first_at, flag=OTHER_FLAG),
            _row_on(old_line, second_at, flag=OTHER_FLAG),
        ]
        _save_ledger(tmp_path, rows)

        assert record_splice(tmp_path, FLAG, old_line, new_line, start, end, snippet)

        first, second = _load_ledger(tmp_path)
        expected_first = snippet.index(OTHER_FLAG)
        assert first.offset == expected_first
        assert second.offset == snippet.index(OTHER_FLAG, expected_first + 1)
        assert first.origin == Instance(old_line, first_at)
        assert second.origin == Instance(old_line, second_at)

    def test_a_second_other_flag_row_without_a_copy_left_is_dropped(self, tmp_path):
        old_line = f"aa {FLAG} bb {OTHER_FLAG} cc {OTHER_FLAG} dd"
        start, end = 0, old_line.index(" dd")
        snippet = f"zz {OTHER_FLAG} yy"
        new_line = old_line[:start] + snippet + old_line[end:]
        first_at = old_line.index(OTHER_FLAG)
        second_at = old_line.index(OTHER_FLAG, first_at + 1)
        rows = [
            _row_on(old_line, first_at, flag=OTHER_FLAG),
            _row_on(old_line, second_at, flag=OTHER_FLAG),
        ]
        _save_ledger(tmp_path, rows)

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, start, end, snippet
        )

        assert dropped == 1
        (row,) = _load_ledger(tmp_path)
        assert row.offset == snippet.index(OTHER_FLAG)
        assert row.origin == Instance(old_line, first_at)

    def test_a_flag_straddling_the_window_edge_is_dropped_when_cut(self, tmp_path):
        old_line = f"aa {OTHER_FLAG} bb {FLAG} cc"
        straddle = old_line.index(OTHER_FLAG)
        start = straddle + 3  # the window starts inside the other flag
        end = old_line.index(" cc")
        snippet = "fixed"
        new_line = old_line[:start] + snippet + old_line[end:]
        _save_ledger(tmp_path, [_row_on(old_line, straddle, flag=OTHER_FLAG)])

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, start, end, snippet
        )

        assert dropped == 1
        assert _load_ledger(tmp_path) == []

    def test_a_flag_touching_the_window_edge_is_kept(self, tmp_path):
        old_line = f"aa {OTHER_FLAG}{FLAG} cc"
        before = old_line.index(OTHER_FLAG)
        start = old_line.index(FLAG)
        end = start + len(FLAG)
        snippet = "fixed"
        new_line = old_line[:start] + snippet + old_line[end:]
        _save_ledger(tmp_path, [_row_on(old_line, before, flag=OTHER_FLAG)])

        record_splice(tmp_path, FLAG, old_line, new_line, start, end, snippet)

        (row,) = _load_ledger(tmp_path)
        assert (row.raw_line, row.offset) == (new_line, before)

    def test_rows_before_the_window_keep_their_offset(self, tmp_path):
        old_line = f"{FLAG} head tail {FLAG} end"
        start = old_line.index(" tail")
        end = start + 5
        snippet = " TAIL!!"
        new_line = old_line[:start] + snippet + old_line[end:]
        later = old_line.index(FLAG, 1)
        _save_ledger(
            tmp_path,
            [_row_on(old_line, 0), _row_on(old_line, later)],
        )

        record_splice(
            tmp_path, OTHER_FLAG, old_line, new_line, start, end, snippet
        )

        first, second = _load_ledger(tmp_path)
        assert (first.raw_line, first.offset) == (new_line, 0)
        assert first.origin == Instance(old_line, 0)
        assert second.offset == later + len(snippet) - (end - start)

    def test_records_repairs_by_origin(self, tmp_path):
        old_line = f"{FLAG} one and {FLAG} two"
        second = old_line.index(FLAG, 1)
        start, end = 0, len(FLAG)
        snippet = "fixed"
        new_line = old_line[:start] + snippet + old_line[end:]
        other = Instance("other line UNCERTAIN", 11)
        run = Run(
            flag=FLAG,
            status="running",
            start=(Instance(old_line, 0), Instance(old_line, second), other),
            successes=(),
            repairs=(),
        )
        _save_run(tmp_path, run)
        _save_ledger(
            tmp_path,
            [_row_on(old_line, 0), _row_on(old_line, second)],
        )

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, start, end, snippet
        )

        assert dropped == 1
        saved = _load_run(tmp_path)
        assert saved is not None
        assert saved.repairs == (Instance(old_line, 0),)
        assert saved.status == "running"
        (row,) = _load_ledger(tmp_path)
        assert row.origin == Instance(old_line, second)

    def test_repair_uses_origin_of_a_rekeyed_row(self, tmp_path):
        # A row already re-keyed once is dropped by a second splice: the
        # repair is its origin, not its current instance.
        run = _running_run_over_old_instance()
        _save_run(tmp_path, run)
        _save_ledger(tmp_path, [_rekeyed_row()])

        # NEW_OFFSET is a stand-in key, so the window is sized to cover it.
        dropped = record_splice(
            tmp_path, FLAG, NEW_LINE, "fixed line", 0, NEW_OFFSET + 9, "fixed line"
        )

        assert dropped == 1
        saved = _load_run(tmp_path)
        assert saved is not None
        assert saved.repairs == (Instance(OLD_LINE, OLD_OFFSET),)
        assert saved.status == "finished"

    def test_finished_run_is_left_byte_identical(self, tmp_path):
        old_line = f"{FLAG} one"
        new_line = "fixed one"
        finished = Run(
            flag=FLAG,
            status="finished",
            start=(Instance(old_line, 0),),
            successes=(),
            repairs=(),
        )
        _save_run(tmp_path, finished)
        before = (tmp_path / "run.json").read_bytes()
        _save_ledger(tmp_path, [_row_on(old_line, 0)])

        dropped = record_splice(
            tmp_path, FLAG, old_line, new_line, 0, len(FLAG), "fixed"
        )

        assert dropped == 1
        assert (tmp_path / "run.json").read_bytes() == before
        assert _load_ledger(tmp_path) == []

    def test_resume_after_saving_one_of_two_flags_keeps_the_other(
        self, tmp_path
    ):
        old_line = f"{FLAG} one and {FLAG} two"
        second = old_line.index(FLAG, 1)
        start, end = 0, len(FLAG) + 4
        snippet = "fixed"
        new_line = old_line[:start] + snippet + old_line[end:]
        unrelated = Instance("unrelated UNCERTAIN line", 10)
        _save_run(
            tmp_path,
            Run(
                flag=FLAG,
                status="running",
                start=(
                    Instance(old_line, 0),
                    Instance(old_line, second),
                    unrelated,
                ),
                successes=(),
                repairs=(),
            ),
        )
        _save_ledger(
            tmp_path,
            [_row_on(old_line, 0), _row_on(old_line, second)],
        )
        record_splice(tmp_path, FLAG, old_line, new_line, start, end, snippet)
        (kept,) = _load_ledger(tmp_path)

        result = open_run(
            tmp_path, FLAG, [Instance(new_line, kept.offset), unrelated]
        )

        assert result == OpenRun(must_exit=False, to_fetch=(unrelated,))
        run = _load_run(tmp_path)
        assert run is not None
        assert run.repairs == (Instance(old_line, 0),)
        assert _load_ledger(tmp_path) == [kept]
        assert kept.origin == Instance(old_line, second)


def test_set_entry_ids_updates_only_the_matching_row(tmp_path) -> None:
    other = replace(_failure(INSTANCE_B), entry_ids=("000001",))
    _save_ledger(tmp_path, [_failure(INSTANCE_A), other])

    set_entry_ids(tmp_path, INSTANCE_A, ["048274", "000465"])

    rows = _load_ledger(tmp_path)
    assert rows[0].entry_ids == ("048274", "000465")
    assert rows[1] == other
    assert not list(tmp_path.glob(".*.tmp"))


def test_set_entry_ids_many_updates_each_row_in_one_save(tmp_path) -> None:
    untouched = _failure(INSTANCE_C)
    _save_ledger(
        tmp_path, [_failure(INSTANCE_A), _failure(INSTANCE_B), untouched]
    )

    changed = set_entry_ids_many(
        tmp_path,
        {INSTANCE_A: ["048274"], INSTANCE_B: ["000465", "048274"]},
    )

    rows = _load_ledger(tmp_path)
    assert changed == 2
    assert rows[0].entry_ids == ("048274",)
    assert rows[1].entry_ids == ("000465", "048274")
    assert rows[2] == untouched
    assert not list(tmp_path.glob(".*.tmp"))


def test_set_entry_ids_many_does_not_rewrite_when_nothing_changes(tmp_path) -> None:
    _save_ledger(tmp_path, [_failure(INSTANCE_A)])
    before = (tmp_path / LEDGER_FILENAME).read_bytes()
    stat = (tmp_path / LEDGER_FILENAME).stat().st_mtime_ns

    assert set_entry_ids_many(tmp_path, {}) == 0
    assert set_entry_ids_many(tmp_path, {INSTANCE_A: []}) == 0

    assert (tmp_path / LEDGER_FILENAME).read_bytes() == before
    assert (tmp_path / LEDGER_FILENAME).stat().st_mtime_ns == stat


class TestAtomicWriteText:
    """``atomic_write_text`` replaces a file without changing its mode."""

    def test_an_existing_files_mode_is_kept(self, tmp_path):
        target = tmp_path / "data.txt"
        target.write_text("old\n", encoding="utf-8")
        target.chmod(0o644)
        atomic_write_text(target, "new\n")
        assert target.read_text(encoding="utf-8") == "new\n"
        assert target.stat().st_mode & 0o777 == 0o644

    def test_a_new_file_is_written(self, tmp_path):
        target = tmp_path / "ledger.json"
        atomic_write_text(target, "[]")
        assert target.read_text(encoding="utf-8") == "[]"
        # A new file keeps the temporary file's owner-only mode.
        assert target.stat().st_mode & 0o777 == 0o600
