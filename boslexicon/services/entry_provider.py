"""
Supply the review screen with the parsed entry pages for one ledger row.

Reading cached pages, parsing them and matching senses is offline work.
Looking an entry up by headword goes through :class:`EntryLookup` and is a
separate, explicit step. Nothing here imports a UI toolkit.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from boslexicon.models.bt_entry import is_entry_id
from boslexicon.models.entry_ranking import CLOSE_CALL_MARGIN, CLOSE_CALL_RANKS
from boslexicon.reconcile.fetch import resolve_cache_dir
from boslexicon.reconcile.ledger import set_entry_ids
from boslexicon.services.bracket_passage import BracketPassage
from boslexicon.services.bt_parser import BTParseError
from boslexicon.services.entry_ranker import EntryRanker
from boslexicon.services.sense_match import SenseMatcher

if TYPE_CHECKING:
    from pathlib import Path

    from boslexicon.models.bt_entry import BTEntry
    from boslexicon.reconcile.ledger import Failure
    from boslexicon.services.bt_parser import BTEntryParser
    from boslexicon.services.entry_lookup import EntryLookup
    from boslexicon.services.sense_match import SenseMatch

#: The row names no entry id, and no lookup has been made.
PROBLEM_NO_ENTRY_RECORDED = "no entry recorded"
#: No page named by the row is in the cache.
PROBLEM_NOT_CACHED = "page not cached"
#: No page named by the row could be read and parsed.
PROBLEM_UNREADABLE = "unreadable page"
#: The headword lookup failed (network, cache write, or page decoding).
PROBLEM_LOOKUP_FAILED = "lookup failed"
#: The headword lookup ran and found no matching page.
PROBLEM_NO_ENTRY_FOUND = "no entry found"

#: Every value :attr:`EntryView.problem` can take besides ``None``.
PROBLEMS = (
    PROBLEM_NO_ENTRY_RECORDED,
    PROBLEM_NOT_CACHED,
    PROBLEM_UNREADABLE,
    PROBLEM_LOOKUP_FAILED,
    PROBLEM_NO_ENTRY_FOUND,
)


@dataclass(frozen=True)
class EntryView:
    """
    The entries to show beside one ledger row.

    Args:
        entries: The parsed pages that could be read, best match to the
            row's raw line first.
        matches: One :class:`SenseMatch` per entry, in the same order.
        problem: ``None`` when at least one page was read; otherwise one
            of :data:`PROBLEMS`.
        scores: One match score per entry, in the same order: the share of
            the entry's words the raw line holds. Empty without entries.
        detail: Why the problem happened, such as the lookup's error text,
            or ``None`` when there is nothing to add to `problem`.

    """

    #: The parsed pages that could be read.
    entries: tuple[BTEntry, ...]
    #: One sense match per entry, same order as `entries`.
    matches: tuple[SenseMatch, ...]
    #: Why there is nothing to show, or ``None``.
    problem: str | None
    #: One match score per entry, same order as `entries`.
    scores: tuple[float, ...] = ()
    #: Why the problem happened, or ``None``.
    detail: str | None = None

    @property
    def close_call(self) -> bool:
        """
        Whether the two best entries score almost the same.

        Returns:
            ``True`` when there are two or more scores, the best is above
            zero, and the first two differ by less than
            ``CLOSE_CALL_MARGIN`` (compared to six places).

        """
        if len(self.scores) < CLOSE_CALL_RANKS or self.scores[0] <= 0:
            return False
        # Round away float noise: 0.70 - 0.65 is 0.0499999... but is 0.05.
        return round(self.scores[0] - self.scores[1], 6) < CLOSE_CALL_MARGIN


class EntryProvider:
    """
    Build an :class:`EntryView` for a ledger row, offline or by lookup.

    Args:
        parser: Parses cached entry pages.
        lookup: Finds entry ids by headword; only :meth:`lookup` uses it.
        cache_dir: Where entry pages are cached as ``<id>.html``.
        state_dir: Where ``ledger.json`` lives.
        ranker: Orders the row's entries best match first; defaults to an
            :class:`~boslexicon.services.entry_ranker.EntryRanker`.

    """

    def __init__(
        self,
        parser: BTEntryParser,
        lookup: EntryLookup,
        *,
        cache_dir: Path,
        state_dir: Path,
        ranker: EntryRanker | None = None,
    ) -> None:
        """
        Store the collaborators; nothing is read until a method is called.

        Args:
            parser: Parses cached entry pages.
            lookup: Finds entry ids by headword.

        Keyword Args:
            cache_dir: Where entry pages are cached.
            state_dir: Where ``ledger.json`` lives.
            ranker: Orders the row's entries best match first.

        """
        #: Parses cached entry pages.
        self._parser = parser
        #: Finds entry ids by headword.
        self._lookup = lookup
        #: Where entry pages are cached.
        self._cache_dir = resolve_cache_dir(cache_dir)
        #: Where ``ledger.json`` lives.
        self._state_dir = state_dir
        #: Scores each entry against a row's query words.
        self._matcher = SenseMatcher()
        #: Reads the bracketed passage around a row's flag.
        self._passage = BracketPassage()
        #: Orders a row's entries by overlap with its raw line.
        self._ranker = ranker or EntryRanker()

    def for_row(self, failure: Failure) -> EntryView:
        """
        Read and parse the cached pages `failure` names. Never goes online.

        Args:
            failure: The ledger row to show.

        Returns:
            The readable entries, best match to the raw line first, with
            one sense match and one score each and ``problem=None``. When
            no page is readable, no entries and a problem:
            ``"no entry recorded"`` for a row without ids,
            ``"page not cached"`` when every page is missing (an id that
            is not six ASCII digits counts as missing), otherwise
            ``"unreadable page"``.

        """
        if not failure.entry_ids:
            return EntryView((), (), PROBLEM_NO_ENTRY_RECORDED)
        entries: list[BTEntry] = []
        unreadable = False
        for entry_id in failure.entry_ids:
            if not is_entry_id(entry_id):
                continue  # never join a malformed id into a cache path
            path = self._cache_dir / f"{entry_id}.html"
            if not path.is_file():
                continue
            entry = self._read(path, entry_id)
            if entry is None:
                unreadable = True
            else:
                entries.append(entry)
        if entries:
            return self._view(failure, entries)
        problem = PROBLEM_UNREADABLE if unreadable else PROBLEM_NOT_CACHED
        return EntryView((), (), problem)

    def lookup(
        self, failure: Failure, headword: str, key: str | None = None
    ) -> EntryView:
        """
        Find the entries for `headword`, record them on the row, show them.

        This runs on a worker thread in the app. It does not take the
        reconcile pid lock; the caller must already hold it, because
        :func:`~boslexicon.reconcile.ledger.set_entry_ids` takes no lock.

        Args:
            failure: The ledger row to update.
            headword: The query: the raw line's own bold headword, or its
                record key.
            key: The raw line's record key, also accepted as a match.

        Side Effects:
            Sends a search and caches fetched pages; when ids are found,
            rewrites ``ledger.json`` with them on every row sharing the
            instance.

        Raises:
            OSError: The ledger could not be read or written after ids
                were found.
            ValueError: ``ledger.json`` is not valid JSON.
            KeyError: A ledger row lacks a required field.

        Returns:
            :meth:`for_row` of the updated row; ``"lookup failed"`` with
            the error text as ``detail`` when the search failed,
            ``"no entry found"`` (nothing written) when
            no page's headword matched.

        """
        try:
            ids = self._lookup.find(headword, key=key)
        except Exception as exc:  # noqa: BLE001
            # Deliberately broad: besides LookupFailed, find() can let
            # OSError (cache write) or UnicodeDecodeError escape, and an
            # uncaught error on the worker thread would take the screen down.
            return EntryView((), (), PROBLEM_LOOKUP_FAILED, detail=str(exc))
        if not ids:
            return EntryView((), (), PROBLEM_NO_ENTRY_FOUND)
        set_entry_ids(self._state_dir, failure.instance, ids)
        return self.for_row(replace(failure, entry_ids=tuple(ids)))

    def _view(self, failure: Failure, entries: list[BTEntry]) -> EntryView:
        """
        Rank `entries` against the row and match senses in the shown order.

        Args:
            failure: The ledger row.
            entries: The readable entries, in the row's order.

        Returns:
            The view with entries, matches and scores in ranked order.

        """
        ranked = self._ranker.rank(entries, failure.raw_line)
        ordered = tuple(entries[candidate.index] for candidate in ranked)
        passage = self._passage.words(failure.raw_line, failure.offset, failure.flag)
        matches = tuple(
            self._matcher.match(entry, failure.query_words, passage_words=passage)
            for entry in ordered
        )
        scores = tuple(candidate.score for candidate in ranked)
        return EntryView(ordered, matches, None, scores)

    def _read(self, path: Path, entry_id: str) -> BTEntry | None:
        """
        Read and parse one cached page.

        Args:
            path: The cache file.
            entry_id: The page's six-digit id.

        Returns:
            The entry, or ``None`` when the file cannot be read as UTF-8
            or does not parse.

        """
        try:
            return self._parser.parse(path.read_text(encoding="utf-8"), entry_id)
        except (BTParseError, UnicodeDecodeError, OSError):
            return None
