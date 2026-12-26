"""Tests for ``boslexicon reconcile restore-l-stroke``."""

from __future__ import annotations

import importlib

import pytest

from boslexicon.cli.cli import cli
from boslexicon.reconcile.lock import acquire

OLD = "aa@<B>aa.</B> :-- Gēmde l hǣlde hiā, Lk. 6, 1.@aa"
NEW = OLD.replace(" l ", " ł ")


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "oe_bt.txt"
    data.write_text(OLD + "\n", encoding="utf-8")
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
            "restore-l-stroke",
            "--data-file",
            str(data),
            "--state-dir",
            str(state),
            *extra,
        ],
    )


def test_restores_the_file_and_prints_a_summary(runner, paths, printed):
    result = _invoke(runner, paths)
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8") == NEW + "\n"
    assert printed == ["restored ł on 1 lines (1 words); 0 ledger rows re-keyed"]


def test_dry_run_changes_nothing(runner, paths, printed):
    result = _invoke(runner, paths, "--dry-run")
    assert result.exit_code == 0, result.output
    assert paths[0].read_text(encoding="utf-8") == OLD + "\n"
    assert printed == ["would restore ł on 1 lines (1 words)"]


@pytest.mark.usefixtures("printed")
def test_the_changes_file_lists_each_restored_word(runner, paths, tmp_path):
    changes = tmp_path / "changes.tsv"
    result = _invoke(runner, paths, "--dry-run", "--changes-file", str(changes))
    assert result.exit_code == 0, result.output
    row = changes.read_text(encoding="utf-8").splitlines()[0].split("\t")
    assert row[:2] == ["1", "aa"]
    assert "Gēmde ł hǣlde" in row[2]


def test_a_held_lock_stops_the_run(runner, paths):
    with acquire(paths[1]):
        result = _invoke(runner, paths)
    assert result.exit_code == 1
    assert paths[0].read_text(encoding="utf-8") == OLD + "\n"


def test_help_shows_only_the_summary(runner):
    result = runner.invoke(cli, ["reconcile", "restore-l-stroke", "--help"])
    assert result.exit_code == 0, result.output
    assert "Args:" not in result.output
