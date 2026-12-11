"""The ``boslexicon`` review screen: widgets and the Textual app."""

from __future__ import annotations

import time
from pathlib import Path

from boslexicon.cli.review_app.app import ReviewApp
from boslexicon.reconcile.lock import acquire
from boslexicon.reconcile.resolve import http_transport
from boslexicon.services.bt_parser import BTEntryParser
from boslexicon.services.entry_lookup import EntryLookup
from boslexicon.services.entry_provider import EntryProvider
from boslexicon.services.review_session import ReviewSession

__all__ = ["run_review"]


def run_review(  # noqa: PLR0913
    flag: str,
    *,
    data_file: Path,
    state_dir: Path,
    cache_dir: str | Path,
    wait_seconds: float,
    user_agent: str,
    parser: BTEntryParser | None = None,
) -> None:
    """
    Assemble the review collaborators and run the screen for `flag`.

    Args:
        flag: One of :data:`boslexicon.reconcile.resolve.FLAGS`.

    Keyword Args:
        data_file: The dictionary text file a save edits.
        state_dir: Where ``ledger.json``, ``run.json``, and
            ``reconcile.lock`` live.
        cache_dir: The entry-page cache directory.
        wait_seconds: Seconds to sleep after every ``F5`` request.
        user_agent: Sent as the ``User-Agent`` header on every request.
        parser: Parses entry pages; a parser without the abbreviation
            services when ``None``.

    Side Effects:
        Acquires `state_dir`'s pid lock for the duration of the call.
        Fetches only when the person presses ``F5``. May rewrite
        `data_file`, ``ledger.json``, and ``run.json``, once per save.

    Raises:
        LockHeld: ``resolve`` or another ``review`` holds the lock.

    """
    parser = parser or BTEntryParser()
    lookup = EntryLookup(
        parser,
        cache_dir=cache_dir,
        wait_seconds=wait_seconds,
        user_agent=user_agent,
        transport=http_transport,
        sleep=time.sleep,
    )
    provider = EntryProvider(
        parser, lookup, cache_dir=Path(cache_dir), state_dir=Path(state_dir)
    )
    with acquire(Path(state_dir)):
        session = ReviewSession(Path(data_file), Path(state_dir), flag)
        ReviewApp(session, provider).run()
