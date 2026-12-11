"""Data models for ranking candidate site entries against a raw line."""

from __future__ import annotations

from dataclasses import dataclass

#: Two top scores closer than this are a close call: the reviewer should
#: look at both entries.
CLOSE_CALL_MARGIN = 0.05

#: How many of the best-ranked candidates a close call concerns: the top
#: two are compared, and the close-call mark goes on both.
CLOSE_CALL_RANKS = 2


@dataclass(frozen=True)
class RankedCandidate:
    """
    One candidate entry and how closely its text matches the raw line.

    Args:
        entry_id: The six-digit entry id.
        score: The share of the entry's words that also occur in the line,
            from ``0.0`` to ``1.0``.
        index: The candidate's position in the list that was ranked.

    """

    #: The six-digit entry id.
    entry_id: str
    #: Share of the entry's words found in the raw line.
    score: float
    #: Position of the entry in the list given to the ranker.
    index: int
