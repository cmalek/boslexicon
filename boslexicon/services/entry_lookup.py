"""
Find the bosworthtoller.com entry pages for one headword token.

The lookup sends one search in the site's ``headword`` field through
:func:`boslexicon.reconcile.fetch.fetch_entries`, parses each returned
page, and keeps the pages whose headword equals the token under
:func:`~boslexicon.services.folding.fold_headword`. It never opens a
connection itself: HTTP goes through the injected ``transport``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from boslexicon.reconcile.fetch import FetchError, Sleep, Transport, fetch_entries
from boslexicon.services.bt_parser import BTEntryParser, BTParseError
from boslexicon.services.folding import fold_headword

if TYPE_CHECKING:
    from pathlib import Path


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

    def find(self, headword_token: str) -> list[str]:
        """
        The ids of the entry pages whose headword is `headword_token`.

        Args:
            headword_token: The opening token of a raw line.

        Side Effects:
            Sends one search and fetches each result page not already
            cached, writing it to the cache directory.

        Raises:
            LookupFailed: A request failed or the site answered with
                something that is not a search result.

        Returns:
            The six-digit ids, in the order the site listed the pages.
            Empty when no page's headword folds equal to the token. A
            page that does not parse is skipped.

        """
        try:
            pages = fetch_entries(
                [headword_token],
                "headword",
                cache_dir=self._cache_dir,
                wait_seconds=self._wait_seconds,
                user_agent=self._user_agent,
                transport=self._transport,
                sleep=self._sleep,
            )
        except FetchError as exc:
            raise LookupFailed(str(exc)) from exc

        wanted = fold_headword(headword_token)
        ids: list[str] = []
        for page in pages:
            entry_id = page.url.rsplit("/", 1)[-1]
            try:
                entry = self._parser.parse(page.document, entry_id)
            except BTParseError:
                continue
            if fold_headword(entry.headword) == wanted:
                ids.append(entry_id)
        return ids
