"""
``boslexicon reconcile resolve FLAG``: walk every instance of one flag in
``data/oe_bt.txt``, write an agreed gap, and otherwise record a ledger
row.

This module owns the resolve run's control flow: finding instances,
opening the run snapshot, judging each instance with the already
implemented building blocks, applying a write, and logging the four
run numbers. It does not reimplement query selection
(:mod:`boslexicon.reconcile.query`), the run/ledger bookkeeping
(:mod:`boslexicon.reconcile.ledger`), the pid lock
(:mod:`boslexicon.reconcile.lock`), the agreement rule
(:mod:`boslexicon.reconcile.edit`), or the HTTP fetch
(:mod:`boslexicon.reconcile.fetch`). See
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
section 2 through section 4.
"""
from __future__ import annotations

import contextlib
import os
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rich.console import Console

from boslexicon.reconcile.edit import replace_gap
from boslexicon.reconcile.fetch import (
    EntryPage,
    FetchError,
    Response,
    Timeout,
    Transport,
    fetch_entries,
)
from boslexicon.reconcile.ledger import (
    Counts,
    Failure,
    Instance,
    append_failure,
    counts,
    open_run,
    record_success,
)
from boslexicon.reconcile.lock import acquire
from boslexicon.reconcile.query import Query, choose_query
from boslexicon.services.bt_parser import BTEntryParser, MissingRegionError

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The six flag strings this command understands. Any other argument to
#: ``reconcile resolve`` is rejected by the CLI's ``click.Choice``.
FLAGS: tuple[str, ...] = (
    "UNCERTAIN",
    "ILLEGIBLE",
    "ILLIGIBLE",
    "ILLEGABLE",
    "GREEK",
    "HEBREW",
)

#: Characters of the raw line kept on each side of the flag in the resolve log.
_LOG_RADIUS = 40


def progress_line(raw_line: str, offset: int, flag: str, current: Counts) -> str:
    """
    One resolve log line: the lemma, the flag with surrounding raw text,
    and the run counts.

    Args:
        raw_line: The dictionary line that holds this occurrence.
        offset: The index of `flag` in `raw_line`.
        flag: The flag text at `offset`.
        current: The counts after this occurrence was judged.

    Returns:
        A single line. The lemma is the raw text before the first ``@``,
        or `raw_line` when it has none. The snippet keeps
        :data:`_LOG_RADIUS` characters on each side of `flag`, with
        ``...`` where the line continues past that window.

    """
    at = raw_line.find("@")
    lemma = raw_line[:at] if at != -1 else raw_line
    start = max(0, offset - _LOG_RADIUS)
    end = min(len(raw_line), offset + len(flag) + _LOG_RADIUS)
    snippet = raw_line[start:end].replace("\n", " ")
    if start > 0:
        snippet = f"...{snippet}"
    if end < len(raw_line):
        snippet = f"{snippet}..."
    return (
        f"{lemma}    {snippet}    "
        f"Attempted: {current.attempted}  "
        f"Successful: {current.successful}  "
        f"Failed: {current.failed}"
    )


def _repo_root() -> Path:
    # boslexicon/reconcile/resolve.py -> boslexicon/reconcile ->
    # boslexicon -> the repository root.
    return Path(__file__).resolve().parents[2]


def default_data_file() -> Path:
    """``data/oe_bt.txt`` at the repository root."""
    return _repo_root() / "data" / "oe_bt.txt"


def default_state_dir() -> Path:
    """
    ``reconcile/`` at the repository root, where the ledger, the run
    record, and the lock live.
    """
    return _repo_root() / "reconcile"


def opening_tokens(text: str) -> set[str]:
    """
    Every opening token in `text`: the text before the first ``@`` on
    each line.

    Args:
        text: The whole raw file text.

    Returns:
        The set of opening tokens, to pass as :func:`choose_query`'s
        `keys` argument.

    """
    keys: set[str] = set()
    for line in text.splitlines():
        at = line.find("@")
        if at == -1:
            continue
        keys.add(line[:at])
    return keys


def find_instances(text: str, flag: str) -> list[Instance]:
    """
    Every occurrence of `flag` in `text`, one :class:`Instance` per
    occurrence, in file order.

    A flag glued to a neighboring letter, as in ``UNCERTAINdeorc``,
    counts as one occurrence, same as a flag standing on its own.

    """
    instances: list[Instance] = []
    for line in text.splitlines():
        start = 0
        while True:
            at = line.find(flag, start)
            if at == -1:
                break
            instances.append(Instance(line, at))
            start = at + len(flag)
    return instances


def _scan(text: str, flag: str) -> list[tuple[int, Instance]]:
    """Every occurrence of `flag`, paired with its zero-based line index."""
    scanned: list[tuple[int, Instance]] = []
    for index, line in enumerate(text.splitlines()):
        start = 0
        while True:
            at = line.find(flag, start)
            if at == -1:
                break
            scanned.append((index, Instance(line, at)))
            start = at + len(flag)
    return scanned


#: Reads the three entry regions from a page. Stateless, so one is shared.
_PARSER = BTEntryParser()


def _joined_regions(pages: Sequence[EntryPage]) -> tuple[list[str], str | None]:
    """
    Every region string read from `pages`'s Entry preview, examples
    body, and search snippet, plus the text to store as a ledger row's
    passage.

    Raises:
        MissingRegionError: Any page in `pages` is missing one of those
            three regions.

    Returns:
        The flattened region list for :func:`replace_gap`, and the
        joined passage text, or ``None`` when `pages` is empty.

    """
    regions: list[str] = []
    for page in pages:
        page_regions = _PARSER.regions(page.document)
        if page_regions is None:
            msg = f"{page.url}: a region is missing from the page."
            raise MissingRegionError(msg)
        regions.extend(
            [page_regions.preview, page_regions.examples, page_regions.search]
        )
    passage = "\n\n".join(regions) if regions else None
    return regions, passage


@dataclass(frozen=True)
class _Judgment:
    """The outcome of judging one flag instance."""

    #: ``True`` when the gap was written.
    success: bool
    #: The corrected raw line, when `success` is ``True``.
    new_line: str | None
    #: The ledger row to record, when `success` is ``False``.
    failure: Failure | None


def _page_entry_ids(pages: Sequence[EntryPage]) -> tuple[str, ...]:
    """
    The entry ids of fetched pages.

    Args:
        pages: The pages fetched for one instance.

    Returns:
        Each page URL's last path segment, zero-padded to six digits.

    """
    return tuple(page.url.rsplit("/", 1)[-1].zfill(6) for page in pages)


def _failed(  # noqa: PLR0913
    instance: Instance,
    flag: str,
    reason: str,
    query: Query | None,
    *,
    passage: str | None = None,
    entry_ids: tuple[str, ...] = (),
) -> _Judgment:
    """
    A failed judgment carrying the ledger row for `instance`.

    Args:
        instance: The flag instance that failed.
        flag: The flag string.
        reason: Why it failed.
        query: The chosen query, or ``None`` when none was chosen.

    Keyword Args:
        passage: The site text compared against the file.
        entry_ids: The fetched pages' entry ids.

    Returns:
        A :class:`_Judgment` with `success` ``False``.

    """
    return _Judgment(
        success=False,
        new_line=None,
        failure=Failure(
            raw_line=instance.raw_line,
            offset=instance.offset,
            flag=flag,
            reason=reason,
            query_words=query.words if query is not None else (),
            field=query.field if query is not None else None,
            passage=passage,
            entry_ids=entry_ids,
        ),
    )


def _judge_instance(
    instance: Instance,
    flag: str,
    keys: set[str],
    *,
    cache_dir: str | Path,
    wait_seconds: float,
    user_agent: str,
    transport: Transport,
    sleep,
) -> _Judgment:
    """
    Decide one flag instance: search, fetch, and compare.

    A line with more than one occurrence of `flag` is still searched
    here; :func:`~boslexicon.reconcile.edit.replace_gap` itself refuses
    such a line with reason ``shared-line`` before it looks at any
    region, so the outcome is the same whether or not a page was
    fetched.

    A failure after a successful fetch (``region`` or an edit refusal)
    carries the fetched pages' entry ids; ``no-query`` and ``fetch``
    carry none, because no page was fetched.
    """
    query = choose_query(instance.raw_line, instance.offset, keys)
    if query is None:
        return _failed(instance, flag, "no-query", None)

    try:
        pages = fetch_entries(
            query.acute_words,
            query.field,
            cache_dir=cache_dir,
            wait_seconds=wait_seconds,
            user_agent=user_agent,
            transport=transport,
            sleep=sleep,
        )
    except FetchError:
        return _failed(instance, flag, "fetch", query)

    entry_ids = _page_entry_ids(pages)
    try:
        regions, passage = _joined_regions(pages)
    except MissingRegionError:
        return _failed(instance, flag, "region", query, entry_ids=entry_ids)

    edit = replace_gap(instance.raw_line, flag, regions)
    if edit.ok:
        return _Judgment(success=True, new_line=edit.text, failure=None)
    return _failed(
        instance,
        flag,
        edit.reason or "anchor",
        query,
        passage=passage,
        entry_ids=entry_ids,
    )


def _atomic_write_text(path: Path, text: str) -> None:
    """Replace `path` with `text` by writing a temp file and renaming it."""
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=directory, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp_path.unlink()
        raise


@dataclass(frozen=True)
class ResolveOutcome:
    """What one :func:`run_resolve` call did."""

    #: ``True`` when a different flag's running snapshot made this call
    #: exit without touching anything.
    exited: bool
    #: This flag's run numbers after the call.
    counts: Counts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An opener that never follows a redirect on its own."""

    def redirect_request(self, *args, **kwargs):  # noqa: ARG002
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http_transport(
    method: str, url: str, headers: dict[str, str], timeout: Timeout
) -> Response:
    """
    The real bosworthtoller.com transport, built on :mod:`urllib`.

    A connection failure or timeout is raised as
    :class:`~boslexicon.reconcile.fetch.FetchError`, the same exception
    :func:`~boslexicon.reconcile.fetch.fetch_entries` itself raises on a
    bad status, so a caller only ever needs to catch one exception type.
    A redirect is never followed here; the caller
    (:func:`~boslexicon.reconcile.fetch.fetch_entries`) decides whether
    to retry it.

    Args:
        method: The HTTP method.
        url: The page to request.
        headers: The request headers, including the user agent.
        timeout: The request timeout.

    Returns:
        The response status and body.

    """
    # bosworthtoller.com only; never a file: or other custom scheme.
    request = urllib.request.Request(url, method=method, headers=headers)  # noqa: S310
    try:
        with _OPENER.open(request, timeout=timeout.total) as response:
            return Response(response.status, response.read())
    except urllib.error.HTTPError as exc:
        return Response(exc.code, exc.read())
    except urllib.error.URLError as exc:
        msg = f"{method} {url} failed: {exc.reason}"
        raise FetchError(msg) from exc
    except TimeoutError as exc:
        msg = f"{method} {url} timed out."
        raise FetchError(msg) from exc


def run_resolve(
    flag: str,
    *,
    data_file: Path,
    state_dir: Path,
    cache_dir: str | Path,
    wait_seconds: float,
    user_agent: str,
    transport: Transport | None = None,
    console: Console | None = None,
) -> ResolveOutcome:
    """
    Run one ``resolve`` pass for `flag`.

    Args:
        flag: One of :data:`FLAGS`.
        data_file: The dictionary text file to walk and, on an
            agreement, edit.
        state_dir: Where ``ledger.json``, ``run.json``, and
            ``reconcile.lock`` live.
        cache_dir: The entry-page cache directory, forwarded to
            :func:`~boslexicon.reconcile.fetch.fetch_entries` unchanged;
            a relative path is resolved there, against the repository
            root, not against `state_dir`.
        wait_seconds: Seconds to sleep after every request.
        user_agent: Sent as the ``User-Agent`` header on every request.
        transport: Overrides the real HTTP transport. ``None`` uses
            :func:`http_transport`, resolved at call time so a test can
            monkeypatch that name.
        console: Overrides the Rich console the run log prints to.
            ``None`` builds a fresh one.

    Side Effects:
        Acquires `state_dir`'s pid lock for the duration of the call.
        May rewrite `data_file` once per instance written. Writes
        `state_dir`'s ``ledger.json`` and ``run.json``.

    Returns:
        A :class:`ResolveOutcome`.

    """
    console = console if console is not None else Console(soft_wrap=True)
    data_file = Path(data_file)
    state_dir = Path(state_dir)
    active_transport: Transport = (
        transport if transport is not None else http_transport
    )

    with acquire(state_dir):
        content = data_file.read_text(encoding="utf-8")
        trailing_newline = content.endswith("\n")
        lines = content.splitlines()
        keys = opening_tokens(content)

        scanned = _scan(content, flag)
        current_instances = tuple(instance for _, instance in scanned)

        opened = open_run(state_dir, flag, current_instances)

        if opened.must_exit:
            console.print(
                "A running snapshot for a different flag already exists; "
                "exiting without touching it."
            )
            return ResolveOutcome(exited=True, counts=counts(state_dir, flag))

        # `started` is the original run's own start count, not this
        # call's fresh scan: a resumed run reports the count recorded
        # when the run began, even though the file may have changed
        # since.
        console.print(f"Started: {counts(state_dir, flag).started}")

        to_fetch = set(opened.to_fetch)
        for line_index, instance in scanned:
            if instance not in to_fetch:
                continue

            judgment = _judge_instance(
                instance,
                flag,
                keys,
                cache_dir=cache_dir,
                wait_seconds=wait_seconds,
                user_agent=user_agent,
                transport=active_transport,
                sleep=time.sleep,
            )

            if judgment.success:
                assert judgment.new_line is not None  # noqa: S101
                lines[line_index] = judgment.new_line
                new_content = "\n".join(lines) + ("\n" if trailing_newline else "")
                _atomic_write_text(data_file, new_content)
                record_success(state_dir, instance.raw_line, instance.offset)
            else:
                assert judgment.failure is not None  # noqa: S101
                append_failure(state_dir, judgment.failure)

            current = counts(state_dir, flag)
            console.print(
                progress_line(instance.raw_line, instance.offset, flag, current),
                markup=False,
                highlight=False,
            )

        return ResolveOutcome(exited=False, counts=counts(state_dir, flag))
