"""
Plain sentences for every reason a ledger row or a save refusal can carry.

The ledger reasons come from ``resolve`` (ADR 0002): ``no-query``,
``fetch`` and ``region`` from the judgment itself, and the edit refusals of
:func:`~boslexicon.reconcile.edit.replace_gap`. The save refusals
``flag``, ``file`` and ``newline`` come from
:func:`~boslexicon.reconcile.edit.splice_line` (ADR 0004), and ``stale``
from :meth:`~boslexicon.services.review_session.ReviewSession.save`.
"""

from __future__ import annotations

#: Each reason string mapped to the sentence the review screen shows.
REASON_WORDS: dict[str, str] = {
    "anchor": (
        "No safe anchor words: an anchor around the flag is missing or "
        "repeated, or the site's copies disagree on the text between them."
    ),
    "shared-line": "The line holds the flag more than once, so resolve left it.",
    "tag": "The text between the anchor words contains a tag.",
    "italic": "The flag stands inside italics.",
    "boundary": "The flag sits right against the record key (@key).",
    "region": "A fetched entry page lacks one of the regions resolve compares.",
    "no-query": "No search words could be chosen near the flag.",
    "fetch": "Fetching the search or an entry page failed.",
    "flag": "The snippet still contains the flag being fixed.",
    "file": (
        "The line changed, is not in the file exactly once, or the edit "
        "would change the line count or final newline."
    ),
    "newline": "The snippet contains a line break.",
    "stale": (
        "The line on screen is no longer the current one; the screen was refreshed."
    ),
}


def reason_words(reason: str | None) -> str:
    """
    Put a reason into words.

    Args:
        reason: A ledger or refusal reason, or ``None``.

    Returns:
        The sentence for ``reason``, or the reason itself when it is unknown
        (an empty string for ``None``).

    """
    if reason is None:
        return ""
    return REASON_WORDS.get(reason, reason)
