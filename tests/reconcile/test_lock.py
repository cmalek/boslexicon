"""
Tests for :mod:`boslexicon.reconcile.lock`.

Task 5 of ``docs/superpowers/plans/2026-12-08-reconcile-flags.md``: a PID lock
on ``reconcile.lock`` in a caller-supplied directory. Every test uses
``tmp_path``; none of them create a lock in the repository.
"""
from __future__ import annotations

import os

import pytest

from boslexicon.reconcile.lock import LOCK_FILENAME, LockHeld, acquire


class TestAcquire:
    """``acquire`` writes ``reconcile.lock`` and removes it on exit."""

    def test_writes_current_pid_while_held(self, tmp_path):
        lock_path = tmp_path / LOCK_FILENAME

        with acquire(tmp_path, pid_alive=lambda pid: True):
            assert lock_path.is_file()
            assert lock_path.read_text(encoding="utf-8") == str(os.getpid())

        assert not lock_path.exists()

    def test_second_acquire_raises_when_holder_pid_is_alive(self, tmp_path):
        live_pid = 42_424
        lock_path = tmp_path / LOCK_FILENAME
        lock_path.write_text(str(live_pid), encoding="utf-8")

        with pytest.raises(LockHeld):
            with acquire(tmp_path, pid_alive=lambda pid: pid == live_pid):
                pass

        assert lock_path.read_text(encoding="utf-8") == str(live_pid)

    def test_stale_lock_removed_then_acquire_succeeds(self, tmp_path):
        dead_pid = 99_999
        lock_path = tmp_path / LOCK_FILENAME
        lock_path.write_text(str(dead_pid), encoding="utf-8")

        with acquire(tmp_path, pid_alive=lambda pid: False):
            assert lock_path.read_text(encoding="utf-8") == str(os.getpid())

        assert not lock_path.exists()

    def test_non_integer_lock_removed_then_acquire_succeeds(self, tmp_path):
        lock_path = tmp_path / LOCK_FILENAME
        lock_path.write_text("not-a-pid", encoding="utf-8")

        with acquire(tmp_path, pid_alive=lambda pid: True):
            assert lock_path.read_text(encoding="utf-8") == str(os.getpid())

    def test_exception_inside_block_still_releases_lock(self, tmp_path):
        lock_path = tmp_path / LOCK_FILENAME

        with pytest.raises(RuntimeError, match="boom"):
            with acquire(tmp_path, pid_alive=lambda pid: True):
                raise RuntimeError("boom")

        assert not lock_path.exists()

    def test_exit_leaves_lock_if_file_now_holds_another_pid(self, tmp_path):
        other_pid = 55_555
        lock_path = tmp_path / LOCK_FILENAME
        my_pid = os.getpid()

        with acquire(tmp_path, pid_alive=lambda pid: True):
            lock_path.write_text(str(other_pid), encoding="utf-8")

        assert lock_path.is_file()
        assert lock_path.read_text(encoding="utf-8") == str(other_pid)
        assert other_pid != my_pid