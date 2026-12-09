"""
Tests for ``boslexicon reconcile review``.

These exercise Task 9 of
``docs/superpowers/plans/2026-12-08-reconcile-flags.md`` and the
remediation-screen paragraphs of
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
sections 4 through 6. Every test uses a ``tmp_path`` data file and a
``tmp_path`` state directory; none of them write to the repository's own
``data/oe_bt.txt``, and :mod:`boslexicon.reconcile.review` imports no
HTTP transport, so none of them open a socket.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from textual.widgets import Static

from boslexicon.reconcile.ledger import (
    Failure,
    Instance,
    append_failure,
    open_run,
)
from boslexicon.reconcile.review import (
    HEADER_ID,
    ReviewApp,
    ReviewSession,
    save_line,
)

FLAG = "UNCERTAIN"
OTHER_FLAG = "ILLEGIBLE"


def _failure(
    raw_line: str,
    offset: int,
    *,
    flag: str = FLAG,
    reason: str = "anchor",
    passage: str | None = None,
) -> Failure:
    return Failure(
        raw_line=raw_line,
        offset=offset,
        flag=flag,
        reason=reason,
        query_words=(),
        field=None,
        passage=passage,
    )


def _read_json(path: Path) -> object:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


class TestSaveWritesFileAndDropsRows:
    """A unique line whose replacement clears the flag is written."""

    def test_save_line_writes_file_and_drops_every_row_for_the_old_line(
        self, tmp_path
    ):
        old_line = "theline UNCERTAIN and ILLEGIBLE too"
        new_line = "theline fixed and ILLEGIBLE too"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(old_line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)

        # Two rows share this raw line, under two different flags: a
        # save for FLAG must drop both.
        append_failure(
            state_dir, _failure(old_line, old_line.index(FLAG), flag=FLAG)
        )
        append_failure(
            state_dir,
            _failure(old_line, old_line.index(OTHER_FLAG), flag=OTHER_FLAG),
        )

        result = save_line(data_file, state_dir, FLAG, old_line, new_line)

        assert result.ok
        assert result.reason is None
        assert result.dropped == 2
        assert data_file.read_text(encoding="utf-8") == new_line + "\n"
        assert _read_json(state_dir / "ledger.json") == []

    def test_review_session_save_adds_the_drop_count_to_completed(
        self, tmp_path
    ):
        old_line = "theline UNCERTAIN and ILLEGIBLE too"
        new_line = "theline fixed and ILLEGIBLE too"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(old_line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        append_failure(
            state_dir, _failure(old_line, old_line.index(FLAG), flag=FLAG)
        )
        append_failure(
            state_dir,
            _failure(old_line, old_line.index(OTHER_FLAG), flag=OTHER_FLAG),
        )

        session = ReviewSession(data_file, state_dir, FLAG)
        assert session.completed == 0

        result = session.save(new_line)

        assert result.ok
        assert result.dropped == 2
        assert session.completed == 2


class TestSaveRefusesALineStillCarryingTheFlag:
    """A replacement that still contains the flag leaves everything alone."""

    def test_save_with_flag_still_present_leaves_file_and_ledger_unchanged(
        self, tmp_path
    ):
        old_line = "theline UNCERTAIN here"
        new_line = "theline UNCERTAIN still"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(old_line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        append_failure(state_dir, _failure(old_line, old_line.index(FLAG)))

        ledger_before = (state_dir / "ledger.json").read_bytes()

        result = save_line(data_file, state_dir, FLAG, old_line, new_line)

        assert not result.ok
        assert result.reason == "flag"
        assert result.dropped == 0
        assert data_file.read_text(encoding="utf-8") == old_line + "\n"
        assert (state_dir / "ledger.json").read_bytes() == ledger_before


class TestSaveDuringARunningRun:
    """A save against this flag's running snapshot records a repair."""

    def test_save_records_a_repair_and_a_later_open_run_does_not_fetch_it(
        self, tmp_path
    ):
        line = "theline UNCERTAIN here"
        other_line = "other UNCERTAIN line"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(f"{line}\n{other_line}\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)

        instance = Instance(line, line.index(FLAG))
        other_instance = Instance(other_line, other_line.index(FLAG))
        open_run(state_dir, FLAG, [instance, other_instance])
        append_failure(state_dir, _failure(line, instance.offset))

        new_line = "theline fixed here"
        result = save_line(data_file, state_dir, FLAG, line, new_line)

        assert result.ok
        assert result.dropped == 1

        run_record = _read_json(state_dir / "run.json")
        assert [line, instance.offset] in run_record["repairs"]
        assert run_record["status"] == "running"

        # The file no longer has `line`: a later `resolve` of this same
        # flag would scan only `other_instance` as current.
        opened = open_run(state_dir, FLAG, [other_instance])
        assert instance not in opened.to_fetch
        assert opened.to_fetch == (other_instance,)


class TestSaveDuringAFinishedRun:
    """A save against a finished run drops the row with no repair."""

    def test_save_drops_the_row_and_leaves_the_finished_run_untouched(
        self, tmp_path
    ):
        line = "theline UNCERTAIN here"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)

        instance = Instance(line, line.index(FLAG))
        open_run(state_dir, FLAG, [instance])
        # This failure accounts for the run's only start instance, so
        # `append_failure` itself flips the run to "finished".
        append_failure(state_dir, _failure(line, instance.offset))
        run_before = _read_json(state_dir / "run.json")
        assert run_before["status"] == "finished"
        run_bytes_before = (state_dir / "run.json").read_bytes()

        new_line = "theline fixed here"
        result = save_line(data_file, state_dir, FLAG, line, new_line)

        assert result.ok
        assert result.dropped == 1
        assert data_file.read_text(encoding="utf-8") == new_line + "\n"
        assert _read_json(state_dir / "ledger.json") == []
        assert (state_dir / "run.json").read_bytes() == run_bytes_before


class TestSkip:
    """Skip leaves the row in the ledger and drops it from remaining."""

    def test_skip_increments_skipped_and_remaining_no_longer_counts_it(
        self, tmp_path
    ):
        line = "theline UNCERTAIN here"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        append_failure(state_dir, _failure(line, line.index(FLAG)))

        session = ReviewSession(data_file, state_dir, FLAG)
        assert session.remaining == 1
        assert session.skipped == 0

        session.skip()

        assert session.skipped == 1
        assert session.remaining == 0
        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["raw_line"] == line


class TestReviewAppHeader:
    """The header shows the headword key, line number, flag, and counts."""

    def test_header_shows_values_for_one_planted_row(self, tmp_path):
        line = "headword@ UNCERTAIN gap text"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        append_failure(
            state_dir,
            _failure(line, line.index(FLAG), passage="the passage"),
        )

        session = ReviewSession(data_file, state_dir, FLAG)

        async def _read_header() -> str:
            app = ReviewApp(session)
            async with app.run_test() as pilot:
                await pilot.pause()
                header = app.query_one(f"#{HEADER_ID}", Static)
                return str(header.content)

        header_text = asyncio.run(_read_header())

        assert "headword" in header_text
        assert "line 1" in header_text
        assert FLAG in header_text
        assert "remaining: 1" in header_text
        assert "completed: 0" in header_text
        assert "skipped: 0" in header_text
