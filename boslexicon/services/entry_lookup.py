"""
Find the bosworthtoller.com entry pages for one headword token.

The lookup sends one search in the site's ``headword`` field through
:func:`boslexicon.reconcile.fetch.fetch_entries`, fetches each result whose
own headword (``orthographic``) or body text matches, parses each returned
page, and keeps the pages whose headword equals the query, or the line's
record key, under :func:`~boslexicon.services.folding.fold_headword_ascii`.
It never opens a connection itself: HTTP goes through the injected
``transport``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from boslexicon.models.bt_entry import is_entry_id
from boslexicon.reconcile.fetch import FetchError, Sleep, Transport, fetch_entries
from boslexicon.reconcile.query import to_acute
from boslexicon.services.bt_parser import BTEntryParser, BTParseError
from boslexicon.services.folding import fold_headword_ascii

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

    from boslexicon.reconcile.fetch import EntryPage

#: Where :meth:`EntryLookup.find` reports the pages it had to skip.
logger = logging.getLogger(__name__)


def _folded_headword(result: dict) -> str:
    """
    Fold a search result's own headword for comparison with a record key.

    Args:
        result: One item of the search response's ``data`` array.

    Returns:
        :func:`fold_headword_ascii` of its ``orthographic`` field, or an
        empty string when the field is missing or not text.

    """
    headword = result.get("orthographic")
    return fold_headword_ascii(headword) if isinstance(headword, str) else ""


class LookupFailed(Exception):
    """The headword search or one of its entry pages could not be fetched."""


class EntryLookup:
    """
    Look up entry ids by headword.

    Args:
        parser: Reads each fetched page's headword.
        cache_dir: Where entry pages are cached.
        wait_seconds: Seconds to sleep after every request.
        user_agent: Sent as the ``User-Agent`` header on every request.
        transport: Makes the HTTP calls; tests pass a fake.
        sleep: Called after every request; tests pass a no-op.

    """

    def __init__(  # noqa: PLR0913
        self,
        parser: BTEntryParser,
        *,
        cache_dir: str | Path,
        wait_seconds: float,
        user_agent: str,
        transport: Transport,
        sleep: Sleep,
    ) -> None:
        """
        Store the collaborators; nothing is fetched until :meth:`find`.

        Args:
            parser: Reads each fetched page's headword.

        Keyword Args:
            cache_dir: Where entry pages are cached.
            wait_seconds: Seconds to sleep after every request.
            user_agent: Sent as the ``User-Agent`` header.
            transport: Makes the HTTP calls.
            sleep: Called after every request.

        """
        #: Reads each fetched page's headword.
        self._parser = parser
        #: Where entry pages are cached.
        self._cache_dir = cache_dir
        #: Seconds to sleep after every request.
        self._wait_seconds = wait_seconds
        #: The ``User-Agent`` header value.
        self._user_agent = user_agent
        #: Makes the HTTP calls.
        self._transport = transport
        #: Called after every request.
        self._sleep = sleep

    def find(self, headword_token: str, *, key: str | None = None) -> list[str]:
        """
        The ids of the entry pages whose headword is `headword_token` or `key`.

        The query goes out with macrons turned into acutes. A result is
        fetched when its ``orthographic`` headword matches, because its
        ``search`` text is the entry body. Both sides fold to the ASCII
        spelling of record keys: ``aefdyne`` matches ``æf-dȳne``.

        Args:
            headword_token: The search query: the raw line's own ``<B>``
                headword when it has one, otherwise its record key.

        Keyword Args:
            key: The raw line's record key, also accepted as a match; only
                `headword_token` is sent to the site.

        Side Effects:
            Sends one search and fetches each result page not already
            cached, writing it to the cache directory.

        Raises:
            LookupFailed: A request failed or the site answered with
                something that is not a search result.
            OSError: A fetched page could not be written to the cache.
            UnicodeDecodeError: A fetched page is not UTF-8.

        Returns:
            The six-digit ids, in the order the site listed the pages.
            Empty when no page's headword folds equal to either. A
            page that does not parse, or whose URL does not end in a
            six-digit id, is skipped with a warning on :data:`logger`.

        """
        wanted = {fold_headword_ascii(headword_token)}
        if key is not None:
            wanted.add(fold_headword_ascii(key))
        wanted.discard("")
        try:
            pages = fetch_entries(
                [to_acute(headword_token)],
                "headword",
                cache_dir=self._cache_dir,
                wait_seconds=self._wait_seconds,
                user_agent=self._user_agent,
                transport=self._transport,
                sleep=self._sleep,
                also_keep=lambda item: _folded_headword(item) in wanted,
            )
        except FetchError as exc:
            raise LookupFailed(str(exc)) from exc
        return [entry_id for entry_id, folded in self._ids(pages) if folded in wanted]

    def _ids(self, pages: Sequence[EntryPage]) -> Iterator[tuple[str, str]]:
        """
        Parse each fetched page and pair its id with its folded headword.

        Args:
            pages: The pages :func:`fetch_entries` returned.

        Yields:
            ``(entry_id, folded headword)`` per page that parses and whose
            URL ends in a six-digit id; every other page is logged and
            skipped.

        """
        for page in pages:
            entry_id = page.entry_id
            if not is_entry_id(entry_id):
                logger.warning("skipped %s: not an entry page URL", page.url)
                continue
            try:
                entry = self._parser.parse(page.document, entry_id)
            except BTParseError as exc:
                logger.warning("skipped entry %s: %s", entry_id, exc)
                continue
            yield entry_id, fold_headword_ascii(entry.headword)
