"""Tests for ``boslexicon reconcile fix-thorn``."""

from __future__ import annotations

import importlib

import pytest

from boslexicon.cli.cli import cli
from boslexicon.reconcile.lock import acquire

OLD = "aa@<B>aa.</B> :-- Hē sæde bæs wordes, and wæs@aa"
NEW = OLD.replace("sæde bæs", "sæde þæs")
HEADER = "line\tkey\twhere\ttoken\tsuggestion\tseen\tsuggestion_seen\tscore\tcontext\n"
ROW = (
    "1\taa\tbody\tbæs\tþæs\t1\t2400\t2400\t<B>aa.</B> :-- Hē sæde bæs wordes, and wæs\n"
)


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "oe_bt.txt"
    data.write_text(OLD + "\n", encoding="utf-8")
    report = tmp_path / "thorn.tsv"
    report.write_text(HEADER + ROW, encoding="utf-8")
    return data, tmp_path / "state", report


@pytest.fixture
def printed(monkeypatch):
    lines: list[str] = []
    module = importlib.import_module("boslexicon.cli.cli")
    monkeypatch.setattr(
        module.console, "print", lambda text, *_a, **_k: lines.append(str(text))
    )
    return lines


def _invoke(runner, paths, *extra):
    data, state, report = paths
    return runner.invoke(
        cli,
        [
            "reconcile",
            "fix-thorn",
            "--data-file",
            str(data),
            "--state-dir",
            str(state),
            "--apply-review-file",
            str(report),
            *extra,
        ],
    )


def test_applies_the_rows_and_prints_a_summary(runner, paths, printed):
    result = _invoke(runner, paths)
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8") == NEW + "\n"
    assert printed == ["fixed þ on 1 lines (1 rows), 0 moved; 0 ledger rows re-keyed"]


def test_dry_run_changes_nothing(runner, paths, printed):
    result = _invoke(runner, paths, "--dry-run")
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8") == OLD + "\n"
    assert printed == ["would fix þ on 1 lines (1 rows), 0 moved"]


def test_rows_that_match_nothing_are_listed(runner, paths, printed):
    paths[2].write_text(
        HEADER + ROW + "2\tgone\tbody\tbæs\tþæs\t1\t9\t9\tbæs\n", encoding="utf-8"
    )
    result = _invoke(runner, paths)
    assert result.exit_code == 0, result.output
    assert "1 rows of the review file matched nothing" in printed[-1]
    assert "gone/bæs" in printed[-1]


def test_a_held_lock_stops_the_run(runner, paths):
    with acquire(paths[1]):
        result = _invoke(runner, paths)
    assert result.exit_code == 1
    assert paths[0].read_text(encoding="utf-8") == OLD + "\n"


def test_the_review_file_is_required(runner, paths):
    result = runner.invoke(
        cli, ["reconcile", "fix-thorn", "--data-file", str(paths[0])]
    )
    assert result.exit_code != 0


def test_help_shows_only_the_summary(runner):
    result = runner.invoke(cli, ["reconcile", "fix-thorn", "--help"])
    assert result.exit_code == 0, result.output
    assert "Args:" not in result.output
