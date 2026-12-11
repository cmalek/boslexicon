"""
Link ledger rows to the entry pages already in the cache.

A ledger row records the entries whose text holds its instance, but rows
written before ``entry_ids`` existed have none. This reads the cached
pages, so it never opens the network, and gives such a row every cached
page whose search text holds the row's query words.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from boslexicon.models.entry_backfill import BackfillResult
from boslexicon.reconcile.fetch import (
    contains_all_words,
    fold_eth_thorn,
    resolve_cache_dir,
)
from boslexicon.reconcile.ledger import (
    Failure,
    Instance,
    failures_for,
    set_entry_ids_many,
)
from boslexicon.reconcile.query import to_acute

if TYPE_CHECKING:
    from pathlib import Path

    from boslexicon.services.bt_parser import BTEntryParser


class EntryBackfill:
    """
    Fill in the empty ``entry_ids`` of a flag's ledger rows from the cache.

    A row gains ids only when it has none and names query words. Each of
    its words, converted with :func:`~boslexicon.reconcile.query.to_acute`,
    must occur in the page's ``search`` region, under the same eth-thorn
    fold :func:`~boslexicon.reconcile.fetch.matching_entry_urls` applies.
    Every such page is recorded, sorted by id.

    Args:
        parser: Reads the ``search`` region of a cached page.
        cache_dir: The entry-page cache, holding ``<id>.html`` files. A
            relative path resolves from the repository root.
        state_dir: Where ``ledger.json`` lives.

    """

    def __init__(
        self, parser: BTEntryParser, *, cache_dir: str | Path, state_dir: Path
    ) -> None:
        """
        Store the collaborators; nothing is read until :meth:`run`.

        Args:
            parser: Reads the ``search`` region of a cached page.

        Keyword Args:
            cache_dir: The entry-page cache. A relative path resolves from
                the repository root.
            state_dir: Where ``ledger.json`` lives.

        """
        #: Reads the ``search`` region of a cached page.
        self._parser = parser
        #: The entry-page cache directory.
        self._cache_dir = resolve_cache_dir(cache_dir)
        #: Where ``ledger.json`` lives.
        self._state_dir = state_dir

    def unlinked(self, flag: str) -> int:
        """
        Count the rows of `flag` that :meth:`run` can try to link.

        Args:
            flag: The flag whose ledger rows to count.

        Returns:
            The number of rows of `flag` with empty ``entry_ids`` and at
            least one query word; a row without query words can never be
            linked from the cache, so it is not counted.

        """
        return len(self._pending(flag))

    def run(self, flag: str) -> BackfillResult:
        """
        Link every pending row of `flag` to the cached pages that match it.

        The caller must hold the reconcile pid lock, as
        :func:`~boslexicon.reconcile.ledger.set_entry_ids_many` takes none.

        Args:
            flag: The flag whose ledger rows to link.

        Side Effects:
            Rewrites ``ledger.json`` once when any row gains ids; a row
            that already has ids keeps them, even when it shares its
            instance with a pending row. Reads every cached page once, and
            only when a row is pending.

        Returns:
            How many rows gained ids, and how many cached pages could not
            be read and were skipped.

        """
        pending = self._pending(flag)
        if not pending:
            return BackfillResult(linked=0)
        index, unreadable = self._search_index()
        found: dict[Instance, list[str]] = {}
        for row in pending:
            words = tuple(to_acute(word) for word in row.query_words)
            ids = sorted(
                entry_id
                for entry_id, text in index.items()
                if contains_all_words(text, words)
            )
            if ids:
                found[row.instance] = ids
        linked = set_entry_ids_many(self._state_dir, found, only_empty=True)
        return BackfillResult(linked=linked, unreadable=unreadable)

    def _pending(self, flag: str) -> list[Failure]:
        """
        The rows of `flag` the backfill can link, in ledger order.

        Args:
            flag: The flag whose ledger rows to read.

        Returns:
            Each row of `flag` whose ``entry_ids`` is empty and that has
            query words.

        """
        return [
            row
            for row in failures_for(self._state_dir, flag)
            if not row.entry_ids and row.query_words
        ]

    def _search_index(self) -> tuple[dict[str, str], int]:
        """
        Each cached page's eth-thorn-folded ``search`` text, by entry id.

        Pages that lack a ``search`` region are left out, and so are pages
        that cannot be read as UTF-8. Each page is parsed once.

        Returns:
            A map from the six-digit id, the cache file's stem, to the
            page's folded ``search`` text, empty when the cache directory
            does not exist; and how many pages could not be read.

        """
        index: dict[str, str] = {}
        unreadable = 0
        if not self._cache_dir.is_dir():
            return index, unreadable
        for path in sorted(self._cache_dir.glob("*.html")):
            try:
                document = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                unreadable += 1
                continue
            regions = self._parser.regions(document)
            if regions is not None:
                index[path.stem] = fold_eth_thorn(regions.search)
        return index, unreadable
