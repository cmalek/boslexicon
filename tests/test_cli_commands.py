"""
Tests for CLI commands with low coverage.
"""

from __future__ import annotations

import importlib
import json
import os

import pytest

from boslexicon.cli.cli import cli
from boslexicon.cli.review_app.app import ReviewApp
from boslexicon.models.entry_backfill import BackfillResult
from boslexicon.reconcile.lock import LOCK_FILENAME, acquire
from boslexicon.services.bt_parser import BTEntryParser


class TestCLIVersion:
    """Test the version command."""

    def test_version_command(self, runner):
        """Test the version command displays version information."""
        result = runner.invoke(cli, ["version"])
        assert result.exit_code == 0
        # The command should run successfully without errors
        # Rich console output may not be captured in test environment

    def test_version_command_with_verbose(self, runner):
        """Test the version command with verbose flag."""
        result = runner.invoke(cli, ["--verbose", "version"])
        assert result.exit_code == 0

    def test_version_command_with_quiet(self, runner):
        """Test the version command with quiet flag."""
        result = runner.invoke(cli, ["--quiet", "version"])
        assert result.exit_code == 0


class TestCLISettings:
    """Test the settings command."""

    def test_settings_command_table_output(self, runner):
        """Test the settings command with table output."""
        result = runner.invoke(cli, ["settings"])
        assert result.exit_code == 0

    def test_settings_command_json_output(self, runner):
        """Test the settings command with JSON output."""
        result = runner.invoke(cli, ["--output", "json", "settings"])
        assert result.exit_code == 0
        # Should be valid JSON
        data = json.loads(result.output)
        assert isinstance(data, dict)

    def test_settings_command_text_output(self, runner):
        """Test the settings command with text output."""
        result = runner.invoke(cli, ["--output", "text", "settings"])
        assert result.exit_code == 0

    def test_settings_command_with_verbose(self, runner):
        """Test the settings command with verbose flag."""
        result = runner.invoke(cli, ["--verbose", "settings"])
        assert result.exit_code == 0

    def test_settings_command_with_config_file(self, runner, temp_dir):
        """Test the settings command with custom config file."""
        config_file = temp_dir / "test_config.toml"
        config_file.write_text('default_output_format = "json"', encoding="utf-8")

        result = runner.invoke(cli, ["--config-file", str(config_file), "settings"])
        assert result.exit_code == 0


class TestCLIGlobalOptions:
    """Test global CLI options."""

    def test_verbose_flag(self, runner):
        """Test verbose flag is properly set."""
        result = runner.invoke(cli, ["--verbose", "version"])
        assert result.exit_code == 0

    def test_quiet_flag(self, runner):
        """Test quiet flag is properly set."""
        result = runner.invoke(cli, ["--quiet", "version"])
        assert result.exit_code == 0

    def test_output_format_default(self, runner):
        """Test default output format is table."""
        result = runner.invoke(cli, ["settings"])
        assert result.exit_code == 0

    def test_output_format_json(self, runner):
        """Test JSON output format."""
        result = runner.invoke(cli, ["--output", "json", "settings"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data, dict)

    def test_output_format_text(self, runner):
        """Test text output format."""
        result = runner.invoke(cli, ["--output", "text", "settings"])
        assert result.exit_code == 0

    def test_invalid_output_format(self, runner):
        """Test invalid output format."""
        result = runner.invoke(cli, ["--output", "invalid", "settings"])
        assert result.exit_code != 0


class TestCLIErrorHandling:
    """Test CLI error handling."""

    def test_cli_without_arguments(self, runner):
        """Test CLI without arguments shows help."""
        result = runner.invoke(cli, [])
        # Click expects a command, so exit code 2 is correct for missing command
        assert result.exit_code == 2  # noqa: PLR2004
        assert "Usage:" in result.output

    def test_invalid_command(self, runner):
        """Test invalid command shows error."""
        result = runner.invoke(cli, ["invalid-command"])
        assert result.exit_code != 0
        assert "No such command" in result.output


class TestReviewCommand:
    """``reconcile review`` is wired to the snippet screen."""

    def test_review_command_passes_group_options_through(
        self, runner, tmp_path, monkeypatch
    ):
        """The group's fetcher options and the command's paths reach run_review."""
        cli_module = importlib.import_module("boslexicon.cli.cli")

        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text("alpha UNCERTAIN omega\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"
        seen: dict[str, object] = {}

        def _fake_run_review(flag, **kwargs):
            seen["flag"] = flag
            seen.update(kwargs)

        monkeypatch.setattr(cli_module, "run_review", _fake_run_review)

        result = runner.invoke(
            cli,
            [
                "reconcile",
                "--user-agent",
                "test-agent",
                "--wait",
                "2.5",
                "--cache-dir",
                str(cache_dir),
                "review",
                "UNCERTAIN",
                "--data-file",
                str(data_file),
                "--state-dir",
                str(state_dir),
            ],
        )

        assert result.exit_code == 0, result.output
        parser = seen.pop("parser")
        assert seen == {
            "flag": "UNCERTAIN",
            "data_file": data_file,
            "state_dir": state_dir,
            "cache_dir": cache_dir,
            "wait_seconds": 2.5,
            "user_agent": "test-agent",
        }
        # The parser carries the abbreviation services from the settings.
        assert isinstance(parser, BTEntryParser)
        assert parser._untagged is not None
        # ... and the ge- stems of the data file it edits.
        assert parser._ge_lexicon._data_file == data_file

    def test_review_help_no_longer_claims_it_never_fetches(self, runner):
        """The help says a lookup happens only on F5."""
        result = runner.invoke(cli, ["reconcile", "review", "--help"])

        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "Does not fetch" not in text
        assert "does not open the network" not in text
        assert "F5" in text

    def test_review_still_fails_when_resolve_holds_the_lock(
        self, runner, tmp_path, monkeypatch
    ):
        """A held reconcile lock stops review before the app ever runs."""
        cli_module = importlib.import_module("boslexicon.cli.cli")
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text("alpha UNCERTAIN omega\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        app_runs: list[bool] = []
        errors: list[str] = []

        monkeypatch.setattr(ReviewApp, "run", lambda _self: app_runs.append(True))
        monkeypatch.setattr(cli_module, "print_error", errors.append)

        with acquire(state_dir):
            result = runner.invoke(
                cli,
                [
                    "reconcile",
                    "--cache-dir",
                    str(tmp_path / "cache"),
                    "review",
                    "UNCERTAIN",
                    "--data-file",
                    str(data_file),
                    "--state-dir",
                    str(state_dir),
                ],
            )
            holder = (state_dir / LOCK_FILENAME).read_text(encoding="utf-8")

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert errors
        assert "reconcile lock held" in errors[0]
        assert app_runs == []
        assert holder == str(os.getpid())


class TestLinkEntriesCommand:
    """``reconcile link-entries`` runs the backfill under the pid lock."""

    @staticmethod
    def _stub_backfill(cli_module, monkeypatch, seen, unreadable=0):
        class _Backfill:
            def __init__(self, parser, *, cache_dir, state_dir):
                seen["init"] = (cache_dir, state_dir)
                seen["untagged_rule"] = parser._untagged is not None
                seen["ge_lexicon"] = parser._ge_lexicon is not None

            def unlinked(self, _flag):
                return 5

            def run(self, flag):
                seen["flag"] = flag
                return BackfillResult(linked=3, unreadable=unreadable)

        monkeypatch.setattr(cli_module, "EntryBackfill", _Backfill)

    @pytest.mark.parametrize(
        ("unreadable", "summary"),
        [
            (0, "linked 3 of 5 rows"),
            (2, "linked 3 of 5 rows (2 unreadable cached pages skipped)"),
        ],
    )
    def test_link_entries_prints_the_summary_line(
        self, runner, tmp_path, monkeypatch, unreadable, summary
    ):
        """The service gets the cache and state dirs; one summary line prints."""
        cli_module = importlib.import_module("boslexicon.cli.cli")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"
        seen: dict[str, object] = {}
        lines: list[str] = []
        self._stub_backfill(cli_module, monkeypatch, seen, unreadable)
        monkeypatch.setattr(
            cli_module.console, "print", lambda text, *_a, **_k: lines.append(str(text))
        )

        result = runner.invoke(
            cli,
            [
                "reconcile",
                "--cache-dir",
                str(cache_dir),
                "link-entries",
                "UNCERTAIN",
                "--state-dir",
                str(state_dir),
            ],
        )

        assert result.exit_code == 0, result.output
        assert seen == {
            "init": (cache_dir, state_dir),
            "untagged_rule": True,
            "ge_lexicon": True,
            "flag": "UNCERTAIN",
        }
        assert lines == [summary]

    def test_link_entries_help_shows_only_the_summary(self, runner):
        """The docstring's Args section stays out of ``--help`` (after a form feed)."""
        result = runner.invoke(cli, ["reconcile", "link-entries", "--help"])
        assert result.exit_code == 0, result.output
        description = result.output.split("\n\n")[1]
        assert description == (
            "  Fill in the entry ids of FLAG's ledger rows that have none, "
            "from the cached\n  entry pages. Never opens the network."
        )
        assert "Args:" not in result.output
        assert "ctx:" not in result.output

    def test_link_entries_has_no_data_file_option(self, runner, tmp_path):
        """The command never reads the data file, so it takes no such option."""
        help_result = runner.invoke(cli, ["reconcile", "link-entries", "--help"])
        assert help_result.exit_code == 0, help_result.output
        assert "--data-file" not in help_result.output
        result = runner.invoke(
            cli,
            [
                "reconcile",
                "link-entries",
                "UNCERTAIN",
                "--data-file",
                str(tmp_path / "missing.txt"),
                "--state-dir",
                str(tmp_path / "state"),
            ],
        )
        assert result.exit_code == 2
        assert "No such option" in result.output

    def test_link_entries_fails_when_the_lock_is_held(
        self, runner, tmp_path, monkeypatch
    ):
        """A held reconcile lock stops link-entries before the service runs."""
        cli_module = importlib.import_module("boslexicon.cli.cli")
        state_dir = tmp_path / "state"
        seen: dict[str, object] = {}
        errors: list[str] = []
        self._stub_backfill(cli_module, monkeypatch, seen)
        monkeypatch.setattr(cli_module, "print_error", errors.append)

        with acquire(state_dir):
            result = runner.invoke(
                cli,
                [
                    "reconcile",
                    "--cache-dir",
                    str(tmp_path / "cache"),
                    "link-entries",
                    "UNCERTAIN",
                    "--state-dir",
                    str(state_dir),
                ],
            )
            holder = (state_dir / LOCK_FILENAME).read_text(encoding="utf-8")

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert errors
        assert "reconcile lock held" in errors[0]
        assert "flag" not in seen
        assert holder == str(os.getpid())
