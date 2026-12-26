"""Tests for ``boslexicon reconcile split-entries``."""

from __future__ import annotations

import importlib

import pytest

from boslexicon.cli.cli import cli
from boslexicon.reconcile.lock import acquire

SMASHED = "aa@<B>aa.</B> v. x: <B>bb.</B> <I>Add:</I> v. y@aa"
SPLIT = ["aa@<B>aa.</B> v. x@aa", "bb@<B>bb.</B> <I>Add:</I> v. y@bb", ""]
NO_CUE = "cc@<B>cc.</B> Hml. i. 4.<B>cd,</B> e; <I>f. Coagulation</I>@cc"


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "oe_bt.txt"
    data.write_text(SMASHED + "\n", encoding="utf-8")
    return data, tmp_path / "state"


@pytest.fixture
def printed(monkeypatch):
    lines: list[str] = []
    module = importlib.import_module("boslexicon.cli.cli")
    monkeypatch.setattr(
        module.console, "print", lambda text, *_a, **_k: lines.append(str(text))
    )
    return lines


def _invoke(runner, paths, *extra):
    data, state = paths
    return runner.invoke(
        cli,
        [
            "reconcile",
            "split-entries",
            "--data-file",
            str(data),
            "--state-dir",
            str(state),
            *extra,
        ],
    )


def test_splits_the_file_and_prints_a_summary(runner, paths, printed):
    result = _invoke(runner, paths)
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8").split("\n") == SPLIT
    assert printed == ["split 1 lines, adding 1 entries; 0 boundaries left for review"]


def test_dry_run_changes_nothing(runner, paths, printed):
    result = _invoke(runner, paths, "--dry-run")
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8") == SMASHED + "\n"
    assert printed == [
        "would split 1 lines, adding 1 entries; 0 boundaries left for review"
    ]


def test_review_boundaries_go_to_the_review_file(runner, tmp_path, printed):
    data = tmp_path / "d.txt"
    data.write_text(NO_CUE + "\n", encoding="utf-8")
    review = tmp_path / "review.tsv"
    result = _invoke(runner, (data, tmp_path / "state"), "--review-file", str(review))
    assert result.exit_code == 0, result.output
    row = review.read_text(encoding="utf-8").splitlines()[0].split("\t")
    assert row[:4] == ["1", "cc", "cd", "1"]
    assert "<B>cd,</B>" in row[4]
    assert printed == ["split 0 lines, adding 0 entries; 1 boundaries left for review"]


@pytest.mark.usefixtures("printed")
def test_include_review_applies_the_review_tier(runner, tmp_path):
    data = tmp_path / "d.txt"
    data.write_text(NO_CUE + "\n", encoding="utf-8")
    result = _invoke(runner, (data, tmp_path / "state"), "--include-review")
    assert result.exit_code == 0, result.output
    assert len(data.read_text(encoding="utf-8").splitlines()) == 2


def test_a_held_lock_stops_the_run(runner, paths):
    state = paths[1]
    with acquire(state):
        # The lock is held by this very process, so a second acquire is refused.
        result = _invoke(runner, paths)
    assert result.exit_code == 1
    assert paths[0].read_text(encoding="utf-8") == SMASHED + "\n"


def test_help_shows_only_the_summary(runner):
    result = runner.invoke(cli, ["reconcile", "split-entries", "--help"])
    assert result.exit_code == 0, result.output
    assert "Args:" not in result.output


def test_apply_review_file_splits_only_the_rows_left_in_it(runner, tmp_path, printed):
    data = tmp_path / "d.txt"
    data.write_text(NO_CUE + "\n", encoding="utf-8")
    review = tmp_path / "review.tsv"
    _invoke(
        runner, (data, tmp_path / "state"), "--dry-run", "--review-file", str(review)
    )
    printed.clear()
    result = _invoke(
        runner, (data, tmp_path / "state"), "--apply-review-file", str(review)
    )
    assert result.exit_code == 0, result.output
    assert len(data.read_text(encoding="utf-8").splitlines()) == 2
    assert printed == ["split 1 lines, adding 1 entries; 0 boundaries left for review"]


def test_a_stale_apply_review_row_is_warned_about(runner, tmp_path, printed):
    data = tmp_path / "d.txt"
    data.write_text(NO_CUE + "\n", encoding="utf-8")
    listed = tmp_path / "keep.tsv"
    listed.write_text("1\tnokey\tnohead\t1\t'ctx'\n", encoding="utf-8")
    result = _invoke(
        runner, (data, tmp_path / "state"), "--apply-review-file", str(listed)
    )
    assert result.exit_code == 0, result.output
    assert any("matched no boundary" in line and "nokey" in line for line in printed)
