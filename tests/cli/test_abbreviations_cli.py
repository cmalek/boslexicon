"""Tests for ``boslexicon abbreviations expand``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from boslexicon.cli.cli import cli

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import CliRunner

#: Hand-written records: a work, a cross-reference to it, a repeated heading.
RECORDS = [
    {
        "heading": "A. R.",
        "spellings": ["A. R."],
        "text": "The Ancren Riwle, edited for the Camden Society.",
    },
    {"heading": "Anc. R.", "spellings": ["Anc. R."], "text": "v. A. R."},
    {"heading": "Orm.", "spellings": ["Orm."], "text": "The Ormulum, ed. White."},
    {"heading": "Orm.", "spellings": ["Orm."], "text": "Anglo-Saxon homilies."},
]


@pytest.fixture
def files(tmp_path: Path) -> list[str]:
    abbreviations = tmp_path / "abbreviations.json"
    abbreviations.write_text(json.dumps(RECORDS), encoding="utf-8")
    languages = tmp_path / "languages.json"
    languages.write_text("{}", encoding="utf-8")
    return [
        "abbreviations",
        "--abbreviations-file",
        str(abbreviations),
        "--languages-file",
        str(languages),
        "expand",
    ]


def test_expand_prints_record_as_json(runner: CliRunner, files: list[str]) -> None:
    result = runner.invoke(cli, [*files, "a. r."])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["matches"] == 1
    (record,) = data["records"]
    assert record["heading"] == "A. R."
    assert record["spellings"] == ["A. R."]
    assert record["text"].startswith("The Ancren Riwle")
    assert record["described_language"] == "me"
    assert record["language_evidence"]
    assert record["resolved_via"] is None


def test_folding_matches_variants(runner: CliRunner, files: list[str]) -> None:
    result = runner.invoke(cli, [*files, "A.R."])
    assert result.exit_code == 0
    assert json.loads(result.output)["matches"] == 1


def test_cross_reference_names_its_target(runner: CliRunner, files: list[str]) -> None:
    result = runner.invoke(cli, [*files, "Anc. R."])
    (record,) = json.loads(result.output)["records"]
    assert record["described_language"] == "me"
    assert record["resolved_via"] == "A. R."


def test_repeated_heading_lists_every_record(
    runner: CliRunner, files: list[str]
) -> None:
    data = json.loads(runner.invoke(cli, [*files, "Orm."]).output)
    assert data["matches"] == 2
    assert [r["described_language"] for r in data["records"]] == ["me", "oe"]


def test_no_match_exits_1(runner: CliRunner, files: list[str]) -> None:
    result = runner.invoke(cli, [*files, "Zzz."])
    assert result.exit_code == 1
    assert "Zzz." in result.output


def test_no_match_message_goes_to_stderr(runner: CliRunner, files: list[str]) -> None:
    result = runner.invoke(cli, [*files, "Zzz."])
    assert result.exit_code == 1
    assert "no abbreviation matches" in result.stderr
    assert "no abbreviation matches" not in result.stdout


def test_broken_abbreviations_file_is_a_clean_error(
    runner: CliRunner, tmp_path: Path
) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    args = ["abbreviations", "--abbreviations-file", str(broken), "expand", "Orm."]
    result = runner.invoke(cli, args)
    assert result.exit_code != 0
    assert isinstance(result.exception, SystemExit)
    assert "broken.json" in result.stderr


def test_override_for_no_heading_is_warned_on_stderr(
    runner: CliRunner, tmp_path: Path
) -> None:
    abbreviations = tmp_path / "abbreviations.json"
    abbreviations.write_text(json.dumps(RECORDS), encoding="utf-8")
    languages = tmp_path / "languages.json"
    languages.write_text(json.dumps({"Nope.": "oe"}), encoding="utf-8")
    args = ["abbreviations", "--abbreviations-file", str(abbreviations)]
    args += ["--languages-file", str(languages), "expand", "Orm."]
    result = runner.invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert "'Nope.'" in result.stderr
    assert json.loads(result.stdout)["matches"] == 2
