"""
Render the review screen's header line and reason strip.

Both renderers are pure layout over a
:class:`~boslexicon.services.review_session.ReviewStep` and the session's
counts; the app wraps each result in a ``Static``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rich.text import Text

from boslexicon.cli.review_app.reasons import reason_words

if TYPE_CHECKING:
    from boslexicon.services.review_session import ReviewStep

#: Style of the headword key.
HEADWORD_STYLE = "bold"

#: Style of the flag name.
FLAG_STYLE = "bold reverse"

#: Style of a label such as ``searched:``.
LABEL_STYLE = "dim"

#: Style of the status shown while a lookup runs.
BUSY_STYLE = "bold yellow"

#: Characters of the stored site passage shown in the reason strip.
PASSAGE_CHARS = 300

#: The quit hint that ends every header, so it survives any status message.
QUIT_HINT = "Ctrl+Q quits"

#: The separator between header fields.
_SEP = "  ·  "


@dataclass(frozen=True)
class Counts:
    """
    The session's running totals as the header shows them.

    Args:
        completed: Rows saved this session.
        skipped: Rows skipped this session.
        remaining: Rows neither saved nor skipped.

    """

    #: Rows saved this session.
    completed: int
    #: Rows skipped this session.
    skipped: int
    #: Rows neither saved nor skipped.
    remaining: int

    @property
    def total(self) -> int:
        """
        Count every row the session has seen.

        Returns:
            Saved plus skipped plus remaining.

        """
        return self.completed + self.skipped + self.remaining

    @property
    def done(self) -> int:
        """
        Count the rows dealt with, saved or skipped.

        Returns:
            Saved plus skipped.

        """
        return self.completed + self.skipped


def render_header(
    step: ReviewStep | None, flag: str, counts: Counts, *, busy: str | None = None
) -> Text:
    """
    Render the header line.

    Args:
        step: The current step, or ``None`` when nothing is left.
        flag: The flag under review.
        counts: The session's totals.

    Keyword Args:
        busy: A status to append, such as ``looking up…``, or ``None``.

    Returns:
        The headword key, line number, flag, reason, the counts, on a
        line with several steps ``flag N of M on this line``, then
        :data:`QUIT_HINT`.

    """
    text = Text(no_wrap=False)
    if step is None:
        text.append("nothing left to review", style=HEADWORD_STYLE)
    else:
        line = "?" if step.line_number is None else str(step.line_number)
        text.append(step.headword, style=HEADWORD_STYLE)
        text.append(f"{_SEP}line {line}{_SEP}")
        text.append(flag, style=FLAG_STYLE)
        text.append(f"{_SEP}{step.failures[0].reason}")
    text.append(
        f"{_SEP}saved {counts.completed} / skipped {counts.skipped}"
        f" / remaining {counts.remaining}"
    )
    if step is not None and step.line_flags > 1:
        text.append(f"{_SEP}flag {step.position} of {step.line_flags} on this line")
    if busy:
        text.append(_SEP)
        text.append(busy, style=BUSY_STYLE)
    text.append(_SEP)
    text.append(QUIT_HINT, style=LABEL_STYLE)
    return text


def render_reasons(step: ReviewStep | None) -> Text:
    """
    Render the reason strip.

    Args:
        step: The current step, or ``None`` when nothing is left.

    Returns:
        The step's reasons in words, the search words and field, and the
        stored site passage when the first row has one.

    """
    text = Text(no_wrap=False)
    if step is None:
        return text
    reasons = dict.fromkeys(row.reason for row in step.failures)
    text.append(" ".join(reason_words(reason) for reason in reasons))
    first = step.failures[0]
    if first.query_words:
        text.append("\nsearched: ", style=LABEL_STYLE)
        text.append(" ".join(first.query_words))
        if first.field:
            text.append(" in ", style=LABEL_STYLE)
            text.append(first.field)
    if first.passage:
        passage = first.passage
        if len(passage) > PASSAGE_CHARS:
            passage = passage[:PASSAGE_CHARS] + "…"
        text.append("\nsite passage: ", style=LABEL_STYLE)
        text.append(passage)
    return text
