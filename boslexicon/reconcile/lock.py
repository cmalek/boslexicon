"""
PID file lock so ``resolve`` and ``review`` do not write reconcile state at
the same time.

The lock file is ``reconcile.lock`` in a directory the caller supplies (for
example the repo-root ``reconcile/`` directory). It contains the holder's
process id as text. A non-blocking ``flock`` on that file serializes
acquire and release so one process cannot unlink a lock another has taken.
"""
from __future__ import annotations

import fcntl
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

#: Basename of the lock file inside the reconcile directory.
LOCK_FILENAME = "reconcile.lock"

#: Bytes read when loading a pid from the lock file.
_PID_READ_SIZE = 64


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


def _read_pid_fd(fd: int) -> int | None:
    os.lseek(fd, 0, os.SEEK_SET)
    try:
        raw = os.read(fd, _PID_READ_SIZE)
    except OSError:
        return None
    try:
        return int(raw.decode("utf-8").strip())
    except ValueError:
        return None


def _write_pid_fd(fd: int, pid: int) -> None:
    os.ftruncate(fd, 0)
    os.lseek(fd, 0, os.SEEK_SET)
    os.write(fd, str(pid).encode("utf-8"))


@contextmanager
def acquire(
    directory: Path,
    pid_alive: Callable[[int], bool] = _pid_alive,
) -> Iterator[None]:
    """
    Hold the reconcile lock for the duration of the ``with`` block.

    Acquisition opens ``reconcile.lock`` and takes a non-blocking exclusive
    ``flock``. If another process already holds the flock, or the file names
    a live pid that is not this process, the lock file is left unchanged and
    :exc:`LockHeld` is raised. Otherwise the file is truncated and this
    process's pid is written while the flock stays held until exit.
    """
    directory.mkdir(parents=True, exist_ok=True)
    path = _lock_path(directory)
    my_pid = os.getpid()
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o644)

    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, OSError):
        existing = _read_pid_fd(fd)
        holder = existing if existing is not None and existing > 0 else 0
        os.close(fd)
        raise LockHeld(holder) from None

    existing = _read_pid_fd(fd)
    if (
        existing is not None
        and existing > 0
        and existing != my_pid
        and pid_alive(existing)
    ):
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
        raise LockHeld(existing) from None

    _write_pid_fd(fd, my_pid)
    try:
        yield
    finally:
        current = _read_pid_fd(fd)
        if current == my_pid:
            path.unlink(missing_ok=True)
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)