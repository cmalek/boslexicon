"""
One JSON ledger of reconcile failures, and the run record that tracks one
flag's ``resolve`` run across restarts.

This module does no HTTP, does not edit ``data/oe_bt.txt``, and does not
choose a query. It only reads and writes ``ledger.json`` and ``run.json``
in a given directory, atomically. See
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
section 4 and section 5 for the decision this implements.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from boslexicon.models.entry_split import SplitPart

#: Filename for the ledger of every failure, for every flag.
LEDGER_FILENAME = "ledger.json"

#: Filename for the one run-status record.
RUN_FILENAME = "run.json"

#: A run's status: ``running`` until every start instance is accounted
#: for, then ``finished``.
RunStatus = Literal["running", "finished"]


class Instance(NamedTuple):
    """
    One occurrence of a flag: the raw line that contains it, plus the
    index of the flag string in that line.
    """

    #: The whole raw line containing the flag.
    raw_line: str
    #: The index of the flag string in `raw_line`.
    offset: int


@dataclass(frozen=True)
class Failure:
    """
    One recorded failure to resolve a flag instance.

    Attributes:
        raw_line: The whole raw line containing the flag.
        offset: The index of the flag string in `raw_line`.
        flag: The flag string, e.g. ``UNCERTAIN``.
        reason: Why this instance failed.
        query_words: The advanced-search words chosen for this instance.
            Empty when no request was made.
        field: ``examples`` or ``fulltext``, or ``None`` when no request
            was made.
        passage: The site text compared against the file, or ``None``.
        entry_ids: The ids of the entries whose text holds this instance,
            or ``()`` when none are known.
        origin_raw_line: The raw line of the run-snapshot instance this
            row accounts for, when an edit has since changed `raw_line`.
            ``None`` while the row still sits on its snapshot instance.
        origin_offset: The offset of that snapshot instance, or ``None``
            under the same condition as `origin_raw_line`.

    """

    raw_line: str
    offset: int
    flag: str
    reason: str
    query_words: tuple[str, ...]
    field: str | None
    passage: str | None
    #: The ids of the entries whose text holds this instance.
    entry_ids: tuple[str, ...] = ()
    #: The raw line of the snapshot instance this row accounts for.
    origin_raw_line: str | None = None
    #: The offset of the snapshot instance this row accounts for.
    origin_offset: int | None = None

    @property
    def instance(self) -> Instance:
        """The `(raw_line, offset)` pair this failure is about."""
        return Instance(self.raw_line, self.offset)

    @property
    def origin(self) -> Instance:
        """
        The run-snapshot instance this row accounts for.

        This is the origin pair when both origin fields are set, and
        `instance` otherwise.

        Returns:
            The origin instance of this row.

        """
        if self.origin_raw_line is not None and self.origin_offset is not None:
            return Instance(self.origin_raw_line, self.origin_offset)
        return self.instance


@dataclass(frozen=True)
class Run:
    """
    One ``resolve`` run's status and snapshot.

    Attributes:
        flag: The flag this run walks.
        status: ``running`` until every start instance is a success, a
            remaining failure, or a repair, then ``finished``.
        start: Every instance of `flag` present when this run began.
        successes: Each start instance whose gap was written. A success
            is never a ledger row.
        repairs: Each start instance whose ledger row was dropped,
            because its raw line was no longer in the file, while this
            run was ``running`` for `flag`. A repair is not a success.

    """

    flag: str
    status: RunStatus
    start: tuple[Instance, ...]
    successes: tuple[Instance, ...]
    repairs: tuple[Instance, ...]


@dataclass(frozen=True)
class OpenRun:
    """
    The result of :func:`open_run`.

    Attributes:
        must_exit: ``True`` when a ``running`` snapshot for a different
            flag already exists. Neither `ledger.json` nor `run.json`
            was changed, and the caller must exit without doing anything
            else.
        to_fetch: The start instances not yet a success, a remaining
            failure, or a repair. Empty when `must_exit` is ``True``.

    """

    must_exit: bool
    to_fetch: tuple[Instance, ...]


@dataclass(frozen=True)
class Counts:
    """
    The run numbers for one flag's current snapshot.

    Attributes:
        started: The snapshot's instance count.
        successful: How many start instances were written.
        failed: How many of this flag's ledger rows are still present
            among the start instances, excluding any instance that is
            already a success or a repair.
        repairs: How many start instances were dropped as a repair.
        attempted: `successful` plus `failed` plus `repairs`.

    """

    started: int
    successful: int
    failed: int
    repairs: int
    attempted: int


def _ledger_path(directory: Path) -> Path:
    return directory / LEDGER_FILENAME


def _run_path(directory: Path) -> Path:
    return directory / RUN_FILENAME


def atomic_write_text(path: Path, text: str) -> None:
    """
    Write `text` to `path` by writing a temporary file in `path`'s own
    directory and renaming it over `path`.

    This never leaves a half-written `path`: a reader sees either the
    old content or the new content.

    Args:
        path: The file to replace. Its directory must exist.
        text: The new content, written as UTF-8.

    Side Effects:
        Writes a temporary file in `path`'s directory, then replaces
        `path` with it, keeping `path`'s permission bits when it exists (a
        new file gets the temporary file's owner-only mode). Removes the
        temporary file if the write fails.

    """
    directory = path.parent
    fd, tmp_name = tempfile.mkstemp(
        dir=directory, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        with contextlib.suppress(FileNotFoundError):
            tmp_path.chmod(stat.S_IMODE(path.stat().st_mode))
        tmp_path.replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp_path.unlink()
        raise


def _failure_to_dict(failure: Failure) -> dict[str, Any]:
    return {
        "raw_line": failure.raw_line,
        "offset": failure.offset,
        "flag": failure.flag,
        "reason": failure.reason,
        "query_words": list(failure.query_words),
        "field": failure.field,
        "passage": failure.passage,
        "entry_ids": list(failure.entry_ids),
        "origin_raw_line": failure.origin_raw_line,
        "origin_offset": failure.origin_offset,
    }


def _failure_from_dict(data: dict[str, Any]) -> Failure:
    return Failure(
        raw_line=data["raw_line"],
        offset=data["offset"],
        flag=data["flag"],
        reason=data["reason"],
        query_words=tuple(data.get("query_words") or []),
        field=data.get("field"),
        passage=data.get("passage"),
        entry_ids=tuple(data.get("entry_ids") or []),
        origin_raw_line=data.get("origin_raw_line"),
        origin_offset=data.get("origin_offset"),
    )


def _instance_to_list(instance: Instance) -> list[Any]:
    return [instance.raw_line, instance.offset]


def _instance_from_list(data: Sequence[Any]) -> Instance:
    raw_line, offset = data
    return Instance(raw_line, offset)


def _run_to_dict(run: Run) -> dict[str, Any]:
    return {
        "flag": run.flag,
        "status": run.status,
        "start": [_instance_to_list(i) for i in run.start],
        "successes": [_instance_to_list(i) for i in run.successes],
        "repairs": [_instance_to_list(i) for i in run.repairs],
    }


def _run_from_dict(data: dict[str, Any]) -> Run:
    return Run(
        flag=data["flag"],
        status=data["status"],
        start=tuple(_instance_from_list(i) for i in data["start"]),
        successes=tuple(_instance_from_list(i) for i in data.get("successes", [])),
        repairs=tuple(_instance_from_list(i) for i in data.get("repairs", [])),
    )


def _load_ledger(directory: Path) -> list[Failure]:
    path = _ledger_path(directory)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    return [_failure_from_dict(item) for item in raw]


def _save_ledger(directory: Path, failures: Sequence[Failure]) -> None:
    text = json.dumps(
        [_failure_to_dict(f) for f in failures], indent=2, ensure_ascii=False
    )
    atomic_write_text(_ledger_path(directory), text)


def _load_run(directory: Path) -> Run | None:
    path = _run_path(directory)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    return _run_from_dict(raw)


def _save_run(directory: Path, run: Run) -> None:
    text = json.dumps(_run_to_dict(run), indent=2, ensure_ascii=False)
    atomic_write_text(_run_path(directory), text)


def _accounted_for(run: Run, ledger: Sequence[Failure]) -> set[Instance]:
    remaining_failures = {f.origin for f in ledger if f.flag == run.flag}
    return set(run.successes) | set(run.repairs) | remaining_failures


def _maybe_finish(run: Run, ledger: Sequence[Failure]) -> Run:
    """
    Flip `run` to ``finished`` when every start instance is now a
    success, a remaining failure, or a repair.
    """
    if run.status == "finished":
        return run
    accounted = _accounted_for(run, ledger)
    if all(instance in accounted for instance in run.start):
        return replace(run, status="finished")
    return run


def _resume(directory: Path, run: Run, instances: Sequence[Instance]) -> OpenRun:
    """Resume a ``running`` snapshot for `run`'s own flag."""
    ledger = _load_ledger(directory)
    present_raw_lines = {i.raw_line for i in instances}
    start_set = set(run.start)

    kept_ledger: list[Failure] = []
    repairs = list(run.repairs)
    for row in ledger:
        if row.flag != run.flag or row.raw_line in present_raw_lines:
            kept_ledger.append(row)
            continue
        # This flag's row's raw line is gone: drop it, and record a
        # repair when that instance was part of the running snapshot.
        origin = row.origin
        if origin in start_set and origin not in repairs:
            repairs.append(origin)

    # A start instance that is neither a recorded success nor a
    # recorded repair, and whose raw line is also gone, gets the same
    # treatment as a dropped ledger row: a repair. This is what closes
    # the crash window between a write landing on disk and the
    # matching `record_success` call -- that instance never became a
    # ledger row either, so the loop above would otherwise never see
    # it, and it would stay in `to_fetch` forever, keeping this run
    # `running` and blocking every other flag.
    # A start instance that a surviving row has as its origin is not
    # missing: an edit re-keyed that row, and the row still accounts for it.
    successes_set = set(run.successes)
    repairs_set = set(repairs)
    surviving_origins = {r.origin for r in kept_ledger if r.flag == run.flag}
    for instance in run.start:
        if (
            instance.raw_line not in present_raw_lines
            and instance not in successes_set
            and instance not in repairs_set
            and instance not in surviving_origins
        ):
            repairs.append(instance)
            repairs_set.add(instance)

    updated = _maybe_finish(replace(run, repairs=tuple(repairs)), kept_ledger)

    # Save the run first. If a crash happens between these two writes,
    # the repair is already recorded in `run.json`, and the stale ledger
    # row (still on disk) is dropped again, harmlessly, the next time
    # this flag's run is opened.
    _save_run(directory, updated)
    _save_ledger(directory, kept_ledger)

    excluded = (
        set(updated.successes)
        | set(updated.repairs)
        | {row.origin for row in kept_ledger if row.flag == updated.flag}
    )
    to_fetch = tuple(i for i in updated.start if i not in excluded)
    return OpenRun(must_exit=False, to_fetch=to_fetch)


def _start_new(directory: Path, flag: str, instances: tuple[Instance, ...]) -> OpenRun:
    """
    Snapshot `instances` as a fresh ``running`` run for `flag`.

    Finishes immediately, the same way `_resume` does, when every
    instance is already accounted for by a surviving ledger row.
    """
    ledger = _load_ledger(directory)
    present_raw_lines = {i.raw_line for i in instances}

    kept_ledger: list[Failure] = []
    surviving: set[Instance] = set()
    for row in ledger:
        if row.flag != flag:
            kept_ledger.append(row)
            continue
        if row.raw_line in present_raw_lines:
            # The snapshot below is taken from the file as it is, so this
            # row's origin is its own instance.
            kept_ledger.append(replace(row, origin_raw_line=None, origin_offset=None))
            surviving.add(row.instance)
        # Else: this flag's row's raw line is gone. The old run was not
        # a running snapshot for this flag, so this is a plain drop, not
        # a repair.

    new_run = Run(
        flag=flag, status="running", start=instances, successes=(), repairs=()
    )
    updated = _maybe_finish(new_run, kept_ledger)

    # Save the run first; see `_resume` for why.
    _save_run(directory, updated)
    _save_ledger(directory, kept_ledger)

    to_fetch = tuple(i for i in instances if i not in surviving)
    return OpenRun(must_exit=False, to_fetch=to_fetch)


def open_run(directory: Path, flag: str, instances: Sequence[Instance]) -> OpenRun:
    """
    Decide how a ``resolve`` run for `flag` starts.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        flag: The flag string this run walks, e.g. ``UNCERTAIN``.
        instances: Every current occurrence of `flag`, as the caller
            finds them in the file right now.

    Side Effects:
        When the existing run record is ``running`` for a different
        flag, nothing is written: that snapshot stays byte-for-byte as
        it was. Otherwise, writes `run.json`, and may rewrite
        ``ledger.json`` to drop rows for `flag` whose raw line is gone.

    Returns:
        An :class:`OpenRun` telling the caller whether it must exit, and
        which instances remain to be fetched.

    """
    directory = Path(directory)
    instances_tuple = tuple(instances)
    run = _load_run(directory)

    if run is not None and run.status == "running":
        if run.flag != flag:
            return OpenRun(must_exit=True, to_fetch=())
        return _resume(directory, run, instances_tuple)

    return _start_new(directory, flag, instances_tuple)


def failures_for(directory: Path, flag: str) -> tuple[Failure, ...]:
    """
    Every ledger row for `flag`, in ledger order.

    This is the read side `review` needs: the whole row (reason, query
    words, field, and passage), not just the counts :func:`counts`
    reports.

    Args:
        directory: Where ``ledger.json`` lives.
        flag: The flag to filter on.

    Returns:
        Every :class:`Failure` row whose `flag` is `flag`.

    """
    directory = Path(directory)
    return tuple(row for row in _load_ledger(directory) if row.flag == flag)


def _nth_index(text: str, needle: str, n: int) -> int | None:
    """
    Find the index of the `n`-th (0-based) non-overlapping copy of `needle`.

    Args:
        text: The text to search.
        needle: The string to find.
        n: How many earlier copies to pass over.

    Returns:
        The index, or ``None`` when `text` has fewer than ``n + 1`` copies.

    """
    at = -len(needle)
    for _ in range(n + 1):
        at = text.find(needle, at + len(needle))
        if at == -1:
            return None
    return at


def _splice_row(
    row: Failure, new_line: str, window: tuple[int, int], snippet: str, flag: str
) -> Failure | None:
    """
    `row` moved onto `new_line` after a splice, or ``None`` when the
    splice removed what the row was about.

    Args:
        row: A ledger row whose raw line is the spliced old line.
        new_line: The line after the splice.
        window: The `(start, end)` of the replaced window in the old line.
        snippet: The text that took the window's place.
        flag: The flag the splice cleared.

    Returns:
        The row re-keyed to `new_line`, keeping its entry ids and, when
        it has none yet, taking its pre-edit instance as its origin. Or
        ``None`` when the row sat in the window and either is for `flag`
        or has no copy of its flag string left in `snippet`: the row on
        the k-th copy of its flag in the window moves to the k-th copy in
        `snippet`, so two rows of one flag never share an offset. A row
        whose flag straddled a window edge and no longer stands at its
        new offset is dropped too.

    """
    start, end = window
    offset = row.offset
    if start <= offset < end:
        if row.flag == flag:
            return None
        ordinal = row.raw_line[start:offset].count(row.flag)
        at = _nth_index(snippet, row.flag, ordinal)
        if at is None:
            return None
        offset = start + at
    elif offset >= end:
        offset += len(snippet) - (end - start)
    if new_line[offset : offset + len(row.flag)] != row.flag:
        return None  # a flag straddling the window edge was cut
    return replace(
        row,
        raw_line=new_line,
        offset=offset,
        origin_raw_line=row.origin.raw_line,
        origin_offset=row.origin.offset,
    )


def _record_repairs(
    directory: Path, flag: str, dropped: Sequence[Failure], kept: Sequence[Failure]
) -> None:
    """
    Add each of `dropped`'s origins to a running `flag` run's repairs,
    and save that run, finished when `kept` accounts for the rest.

    Args:
        directory: The state directory holding ``run.json``.
        flag: The flag the caller is working.
        dropped: The rows removed from the ledger by this change.
        kept: The rows still in the ledger for `flag`.

    Side Effects:
        Saves ``run.json`` when the run is ``running`` for `flag` and
        changed. A finished or missing run, or a run for another flag,
        is left untouched.

    """
    run = _load_run(directory)
    if run is None or run.status != "running" or run.flag != flag:
        return
    start_set = set(run.start)
    repairs = list(run.repairs)
    for row in dropped:
        if row.origin in start_set and row.origin not in repairs:
            repairs.append(row.origin)
    updated = _maybe_finish(replace(run, repairs=tuple(repairs)), kept)
    if updated != run:
        _save_run(directory, updated)


def _partition_rows(
    ledger: list[Failure],
    old_line: str,
    splice: Callable[[Failure], Failure | None],
) -> tuple[list[Failure], list[Failure]]:
    """
    Split the ledger into the rows a splice keeps and the rows it drops.

    Args:
        ledger: Every ledger row, in order.
        old_line: The raw line the splice changed.
        splice: Moves one row of `old_line` onto the new line, or returns
            ``None`` when the splice clears it.

    Returns:
        The kept rows, in ledger order, with the rows of `old_line` moved;
        and the dropped rows of `old_line`.

    """
    kept: list[Failure] = []
    dropped: list[Failure] = []
    for row in ledger:
        if row.raw_line != old_line:
            kept.append(row)
            continue
        moved = splice(row)
        if moved is None:
            dropped.append(row)
        else:
            kept.append(moved)
    return kept, dropped


def record_splice(  # noqa: PLR0913, PLR0917
    directory: Path,
    flag: str,
    old_line: str,
    new_line: str,
    start: int,
    end: int,
    snippet: str,
) -> int:
    """
    Re-key the ledger rows of `old_line` after ``old_line[start:end]``
    was replaced by `snippet`, giving `new_line`.

    A whole-line edit is `start` of ``0`` and `end` of ``len(old_line)``.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        flag: The flag the splice cleared.
        old_line: The exact raw line before the splice.
        new_line: The raw line after the splice.
        start: Index in `old_line` where the replaced window starts.
        end: Index in `old_line` where the replaced window ends.
        snippet: The text that took the window's place.

    Side Effects:
        Rows of `old_line` before `start` keep their offset, and rows at
        or after `end` shift by the change in length; both move onto
        `new_line` and keep their entry ids and origin, taking their
        pre-edit instance as origin when they had none. A row inside the
        window is dropped when its flag is `flag`, and otherwise kept
        only if `snippet` still has a copy of its flag string for it: the
        row on the k-th copy in the window takes the k-th copy in
        `snippet`. A row outside the window whose flag straddled its edge
        and was cut is dropped. Rewrites ``ledger.json`` when any
        row changed. When ``run.json`` is ``running`` for `flag`, the
        origin of each dropped row that is in its start snapshot, and is
        not already a repair, joins `repairs`; that run is saved before
        the ledger, and the finish check runs against the new ledger.
        A finished run, a missing run, or a run for another flag is left
        byte-for-byte unchanged.

    Returns:
        How many ledger rows were dropped.

    """
    directory = Path(directory)
    ledger = _load_ledger(directory)
    kept, dropped = _partition_rows(
        ledger,
        old_line,
        lambda row: _splice_row(row, new_line, (start, end), snippet, flag),
    )
    if kept == ledger:
        return 0

    _record_repairs(directory, flag, dropped, kept)
    _save_ledger(directory, kept)
    return len(dropped)


def _split_row(row: Failure, parts: Sequence[SplitPart]) -> Failure | None:
    """
    `row` moved onto the split part that holds its flag.

    Args:
        row: A ledger row whose raw line was split.
        parts: The entries cut out of that line.

    Returns:
        The row re-keyed to the part's line, keeping its entry ids and,
        when it has none yet, taking its pre-split instance as origin. Or
        ``None`` when no part holds the flag where the row says it is.

    """
    for part in parts:
        if part.start <= row.offset < part.end:
            offset = row.offset - part.start + part.body_start
            if part.line[offset : offset + len(row.flag)] != row.flag:
                return None
            return replace(
                row,
                raw_line=part.line,
                offset=offset,
                origin_raw_line=row.origin.raw_line,
                origin_offset=row.origin.offset,
            )
    return None


def record_splits(directory: Path, splits: Mapping[str, Sequence[SplitPart]]) -> int:
    """
    Re-key the ledger rows of lines that were split into several entries.

    Args:
        directory: Where ``ledger.json`` lives.
        splits: Each old raw line that was split, mapped to the entries
            cut out of it.

    Side Effects:
        Each row of a split line moves onto the entry that holds its
        flag, with its offset rebased, keeping its entry ids and origin.
        Rewrites ``ledger.json`` only when a row changed.

    Returns:
        How many rows were dropped because no entry held their flag.

    """
    directory = Path(directory)
    ledger = _load_ledger(directory)
    kept: list[Failure] = []
    dropped = 0
    for row in ledger:
        parts = splits.get(row.raw_line)
        if parts is None:
            kept.append(row)
            continue
        moved = _split_row(row, parts)
        if moved is None:
            dropped += 1
        else:
            kept.append(moved)
    if kept != ledger:
        _save_ledger(directory, kept)
    return dropped


def rekey_lines(directory: Path, renamed: Mapping[str, str]) -> int:
    """
    Point ledger rows and the run snapshot at lines whose text changed.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        renamed: Each old raw line, mapped to its new text. Any change in
            length must lie before every flag on the line (in the key), so
            each offset moves by exactly the length difference.

    Side Effects:
        Rewrites ``ledger.json`` and ``run.json``, each only when
        something in it changed.

    Returns:
        How many ledger rows were re-keyed.

    """
    directory = Path(directory)

    def move(line: str, offset: int | None = None) -> Any:
        new = renamed.get(line, line)
        if offset is None:
            return new
        return new, offset + len(new) - len(line)

    ledger = _load_ledger(directory)
    moved = []
    for row in ledger:
        raw_line, offset = move(row.raw_line, row.offset)
        origin_line, origin_offset = row.origin_raw_line, row.origin_offset
        if origin_line is not None and origin_offset is not None:
            origin_line, origin_offset = move(origin_line, origin_offset)
        moved.append(
            replace(
                row,
                raw_line=raw_line,
                offset=offset,
                origin_raw_line=origin_line,
                origin_offset=origin_offset,
            )
        )
    if moved != ledger:
        _save_ledger(directory, moved)

    run = _load_run(directory)
    if run is not None:

        def follow(items: tuple[Instance, ...]) -> tuple[Instance, ...]:
            return tuple(Instance(*move(i.raw_line, i.offset)) for i in items)

        updated = replace(
            run,
            start=follow(run.start),
            successes=follow(run.successes),
            repairs=follow(run.repairs),
        )
        if updated != run:
            _save_run(directory, updated)
    return sum(a != b for a, b in zip(ledger, moved, strict=True))


def append_failure(directory: Path, failure: Failure) -> None:
    """
    Record `failure` in the ledger.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        failure: The failure to append.

    Side Effects:
        Appends to ``ledger.json`` atomically. When a ``running``
        snapshot for `failure.flag` exists and this failure accounts for
        its last unaccounted-for start instance, also marks ``run.json``
        ``finished``.

    """
    directory = Path(directory)
    ledger = _load_ledger(directory)
    ledger.append(failure)
    _save_ledger(directory, ledger)

    run = _load_run(directory)
    if run is not None and run.status == "running" and run.flag == failure.flag:
        updated = _maybe_finish(run, ledger)
        if updated is not run:
            _save_run(directory, updated)


def set_entry_ids(
    directory: Path, instance: Instance, entry_ids: Sequence[str]
) -> None:
    """
    Record the entries a ledger row's instance was found on.

    Takes no lock: the caller must hold the reconcile pid lock (``review``
    holds it for the whole session).

    Args:
        directory: Where ``ledger.json`` lives.
        instance: The `(raw_line, offset)` of the row to update. When two
            rows share it, both are updated.
        entry_ids: The entry ids to store on the row.

    Side Effects:
        Rewrites ``ledger.json`` atomically when a row matches. No other
        row, and not ``run.json``, is touched. Nothing is written when no
        row sits on `instance` (it may have been saved away meanwhile).

    Raises:
        json.JSONDecodeError: ``ledger.json`` is not valid JSON.
        KeyError: A ledger row lacks a required field.

    """
    directory = Path(directory)
    ids = tuple(entry_ids)
    ledger = _load_ledger(directory)
    updated = [
        replace(row, entry_ids=ids) if row.instance == instance else row
        for row in ledger
    ]
    if updated != ledger:
        _save_ledger(directory, updated)


def set_entry_ids_many(
    directory: Path,
    entry_ids: Mapping[Instance, Sequence[str]],
    *,
    only_empty: bool = False,
) -> int:
    """
    Record the entries of many ledger rows with one load and one save.

    Takes no lock: the caller must hold the reconcile pid lock.

    Args:
        directory: Where ``ledger.json`` lives.
        entry_ids: For each `(raw_line, offset)` instance, the entry ids
            to store on every row sitting on it, as
            :func:`set_entry_ids` does for one.

    Keyword Args:
        only_empty: Leave a row that already has entry ids alone, even
            when its instance is in `entry_ids`.

    Raises:
        json.JSONDecodeError: ``ledger.json`` is not valid JSON.
        KeyError: A ledger row lacks a required field.

    Side Effects:
        Rewrites ``ledger.json`` atomically, once, when any row changes.
        No other row, and not ``run.json``, is touched.

    Returns:
        The number of rows whose ``entry_ids`` changed.

    """
    directory = Path(directory)
    ledger = _load_ledger(directory)
    updated: list[Failure] = []
    changed = 0
    for row in ledger:
        ids = tuple(entry_ids[row.instance]) if row.instance in entry_ids else None
        if only_empty and row.entry_ids:
            ids = None
        if ids is not None and ids != row.entry_ids:
            row = replace(row, entry_ids=ids)  # noqa: PLW2901
            changed += 1
        updated.append(row)
    if changed:
        _save_ledger(directory, updated)
    return changed


def record_success(directory: Path, raw_line: str, offset: int) -> None:
    """
    Record that the instance `(raw_line, offset)` was written.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        raw_line: The start raw line that held the flag.
        offset: The flag's offset in `raw_line`.

    Side Effects:
        Saves `run.json` atomically with `(raw_line, offset)` added to
        the running snapshot's successes. Marks it ``finished`` when
        every start instance is now a success, a remaining failure, or a
        repair. When `(raw_line, offset)` is already recorded as a
        success, nothing is written, even when the run has since
        finished: the same instance can be judged twice when a line
        glues two byte-identical flagged lines together as one
        :class:`Instance`, and the second judgment must not raise just
        because the first one already finished the run.

    Raises:
        RuntimeError: `(raw_line, offset)` is not already a recorded
            success, and there is no ``running`` snapshot to record it
            against.

    """
    directory = Path(directory)
    run = _load_run(directory)
    instance = Instance(raw_line, offset)

    if run is not None and instance in run.successes:
        return

    if run is None or run.status != "running":
        msg = "No running snapshot to record a success against."
        raise RuntimeError(msg)

    successes = (*run.successes, instance)

    ledger = _load_ledger(directory)
    updated = _maybe_finish(replace(run, successes=successes), ledger)
    _save_run(directory, updated)


def counts(directory: Path, flag: str) -> Counts:
    """
    The run numbers for `flag`'s current snapshot.

    Args:
        directory: Where ``ledger.json`` and ``run.json`` live.
        flag: The flag to count.

    Returns:
        A :class:`Counts` with every field ``0`` when there is no run
        record, or its flag is not `flag`.

    """
    directory = Path(directory)
    run = _load_run(directory)
    if run is None or run.flag != flag:
        return Counts(started=0, successful=0, failed=0, repairs=0, attempted=0)

    ledger = _load_ledger(directory)
    start_set = set(run.start)
    successes_set = set(run.successes)
    repairs_set = set(run.repairs)
    failed = sum(
        1
        for row in ledger
        if row.flag == flag
        and row.origin in start_set
        and row.origin not in successes_set
        and row.origin not in repairs_set
    )
    successful = len(run.successes)
    repairs = len(run.repairs)
    return Counts(
        started=len(run.start),
        successful=successful,
        failed=failed,
        repairs=repairs,
        attempted=successful + failed + repairs,
    )
