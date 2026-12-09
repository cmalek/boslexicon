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

#: Maximum exclusive-create attempts before giving up on a contended lock file.
_MAX_ACQUIRE_ATTEMPTS = 10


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


def _live_holder_pid(pid: int | None, pid_alive: Callable[[int], bool]) -> int | None:
    if pid is None or pid <= 0:
        return None
    if pid_alive(pid):
        return pid
    return None


def _create_lock_exclusive(path: Path, pid: int) -> None:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        os.write(fd, str(pid).encode("utf-8"))
    finally:
        os.close(fd)


def _claim_lock(path: Path, pid_alive: Callable[[int], bool], my_pid: int) -> None:
    for _ in range(_MAX_ACQUIRE_ATTEMPTS):
        try:
            _create_lock_exclusive(path, my_pid)
            return
        except FileExistsError:
            existing = _read_pid(path)
            holder = _live_holder_pid(existing, pid_alive)
            if holder is not None:
                raise LockHeld(holder) from None
            path.unlink(missing_ok=True)
    msg = (
        f"could not acquire reconcile lock at {path} "
        f"after {_MAX_ACQUIRE_ATTEMPTS} attempts"
    )
    raise RuntimeError(msg)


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

    The lock file is created with an exclusive create so two callers cannot
    both replace an existing lock. If a lock file exists and names a pid
    greater than zero for which ``pid_alive`` is true, the lock is left in
    place and :exc:`LockHeld` is raised. A stale lock, pid ``0`` or below,
    or a file that does not contain an integer is removed and acquisition is
    retried, up to :data:`_MAX_ACQUIRE_ATTEMPTS` times.
    """
    directory.mkdir(parents=True, exist_ok=True)
    path = _lock_path(directory)
    my_pid = os.getpid()
    _claim_lock(path, pid_alive, my_pid)
    try:
        yield
    finally:
        _release_if_ours(directory, my_pid)