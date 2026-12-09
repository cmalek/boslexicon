"""
PID file lock so ``resolve`` and ``review`` do not write reconcile state at
the same time.

The lock file is ``reconcile.lock`` in a directory the caller supplies (for
example the repo-root ``reconcile/`` directory). It contains the holder's
process id as text.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

#: Basename of the lock file inside the reconcile directory.
LOCK_FILENAME = "reconcile.lock"


class LockHeld(Exception):
    """Another live process already holds the reconcile lock."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        super().__init__(f"reconcile lock held by process {pid}")


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _lock_path(directory: Path) -> Path:
    return directory / LOCK_FILENAME


def _read_pid(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _release_if_ours(directory: Path, pid: int) -> None:
    path = _lock_path(directory)
    if not path.exists():
        return
    if _read_pid(path) == pid:
        path.unlink(missing_ok=True)


@contextmanager
def acquire(
    directory: Path,
    pid_alive: Callable[[int], bool] = _pid_alive,
) -> Iterator[None]:
    """
    Hold the reconcile lock for the duration of the ``with`` block.

    If a lock file exists and names a pid for which ``pid_alive`` is true,
    the lock is left in place and :exc:`LockHeld` is raised. A stale lock (dead
    pid) or a file that does not contain an integer is removed before
    acquiring.
    """
    directory.mkdir(parents=True, exist_ok=True)
    path = _lock_path(directory)

    if path.exists():
        existing = _read_pid(path)
        if existing is not None and pid_alive(existing):
            raise LockHeld(existing)
        path.unlink(missing_ok=True)

    my_pid = os.getpid()
    path.write_text(str(my_pid), encoding="utf-8")
    try:
        yield
    finally:
        _release_if_ours(directory, my_pid)