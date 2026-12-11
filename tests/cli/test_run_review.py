"""Tests for :func:`boslexicon.cli.review_app.run_review`. No network."""

from __future__ import annotations

from typing import TYPE_CHECKING

from boslexicon.cli import review_app
from boslexicon.cli.review_app.app import ReviewApp
from boslexicon.reconcile.lock import LOCK_FILENAME
from boslexicon.services.bt_parser import BTEntryParser

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_run_review_wires_the_session_and_provider_under_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_file = tmp_path / "data.txt"
    data_file.write_text("", encoding="utf-8")
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    seen: dict[str, object] = {}

    def fake_run(app: ReviewApp) -> None:
        seen["session"] = app._session
        seen["provider"] = app._entries
        seen["locked"] = (state_dir / LOCK_FILENAME).exists()

    monkeypatch.setattr(ReviewApp, "run", fake_run)
    review_app.run_review(
        "UNCERTAIN",
        data_file=data_file,
        state_dir=state_dir,
        cache_dir=tmp_path / "cache",
        wait_seconds=0.0,
        user_agent="test-agent",
    )
    session = seen["session"]
    assert session.flag == "UNCERTAIN"  # type: ignore[attr-defined]
    assert session.data_file == data_file  # type: ignore[attr-defined]
    assert session.state_dir == state_dir  # type: ignore[attr-defined]
    assert type(seen["provider"]).__name__ == "EntryProvider"
    assert seen["locked"] is True
    assert not (state_dir / LOCK_FILENAME).exists()


def test_run_review_uses_the_parser_it_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_file = tmp_path / "data.txt"
    data_file.write_text("", encoding="utf-8")
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    seen: dict[str, object] = {}
    parser = BTEntryParser()

    def fake_run(app: ReviewApp) -> None:
        seen["parser"] = app._entries._parser  # type: ignore[attr-defined]

    monkeypatch.setattr(ReviewApp, "run", fake_run)
    review_app.run_review(
        "UNCERTAIN",
        data_file=data_file,
        state_dir=state_dir,
        cache_dir=tmp_path / "cache",
        wait_seconds=0.0,
        user_agent="test-agent",
        parser=parser,
    )
    assert seen["parser"] is parser
