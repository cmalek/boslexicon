"""Data model for the result of linking ledger rows to cached entry pages."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BackfillResult:
    """
    What one ``link-entries`` run did.

    Args:
        linked: How many ledger rows gained entry ids.
        unreadable: How many cached pages could not be read (not UTF-8, or
            an I/O error) and were skipped.

    """

    #: How many ledger rows gained entry ids.
    linked: int
    #: How many cached pages were skipped as unreadable.
    unreadable: int = 0
