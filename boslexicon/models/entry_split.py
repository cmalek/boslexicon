"""Data models for splitting smashed ``oe_bt.txt`` lines into one entry each."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Confidence(Enum):
    """How sure the splitter is that a boundary starts a new entry."""

    #: A join colon or an entry-opening cue marks the boundary.
    HIGH = "high"
    #: Only the headword's shape and alphabetical position mark it.
    REVIEW = "review"


@dataclass(frozen=True)
class Boundary:
    """
    A place inside a line where a second entry may start.

    Args:
        position: Index in the line of the entry's opening ``<B>``.
        headword: The new entry's headword, as ``oe_bt.txt`` writes the
            last field (lower case, no macrons, hyphens kept).
        confidence: How sure the splitter is.
        occurrence: Which repeat of `headword` this is among the line's
            boundaries, counting from 1; a run can hold one headword twice.
        context: The text around the boundary in the line.

    """

    #: Index in the line of the new entry's opening ``<B>``.
    position: int
    #: The new entry's headword in last-field form.
    headword: str
    #: How sure the splitter is that this starts a new entry.
    confidence: Confidence
    #: Which repeat of `headword` this is in the line, from 1.
    occurrence: int = 1
    #: The text around the boundary in the line.
    context: str = ""


@dataclass(frozen=True)
class Acceptance:
    """
    A boundary a person chose to split, as written in a review file.

    Args:
        key: The record key of the line.
        headword: The headword of the entry that starts there.
        occurrence: Which repeat of `headword` in the line; ``0`` for any.
        context: The text around the boundary; empty for any.

    """

    #: The record key of the line.
    key: str
    #: The headword of the entry that starts there.
    headword: str
    #: Which repeat of `headword` in the line; ``0`` for any.
    occurrence: int
    #: The text around the boundary; empty for any.
    context: str

    def matches(self, key: str, boundary: Boundary) -> bool:
        """
        Whether this names `boundary` on the line with `key`.

        Args:
            key: The record key of the line the boundary is on.
            boundary: A boundary found on that line.

        Returns:
            ``True`` when key, headword, occurrence and context all agree;
            occurrence ``0`` and an empty context agree with anything, and
            a context that is only the start of the boundary's (a review file
            row cut short) agrees too.

        """
        return (
            self.key == key
            and self.headword == boundary.headword
            and self.occurrence in (0, boundary.occurrence)
            and boundary.context.startswith(self.context)
        )


@dataclass(frozen=True)
class SplitPart:
    """
    One entry cut out of a smashed line.

    Args:
        key: The record key (first field).
        body: The entry text (middle field).
        headword: The headword (last field).
        start: Index in the old line where `body` began.
        end: Index in the old line just past `body`'s last character.

    """

    #: The record key (first field).
    key: str
    #: The entry text (middle field).
    body: str
    #: The headword (last field).
    headword: str
    #: Index in the old line where `body` began.
    start: int
    #: Index in the old line just past the end of `body`.
    end: int

    @property
    def line(self) -> str:
        """
        The part as a whole line.

        Returns:
            ``key@body@headword``.

        """
        return f"{self.key}@{self.body}@{self.headword}"

    @property
    def body_start(self) -> int:
        """
        Where the body begins in :attr:`line`.

        Returns:
            The index just past the key and its ``@``.

        """
        return len(self.key) + 1


@dataclass(frozen=True)
class LineSplit:
    """
    A smashed line and the entries cut out of it.

    Args:
        source: The old line, whole.
        parts: The entries, in order. The first keeps the old key and
            headword.
        skipped: Boundaries found but left for review.

    """

    #: The old line, whole.
    source: str
    #: The entries cut out of it, in order.
    parts: tuple[SplitPart, ...]
    #: Review-tier boundaries that were not applied.
    skipped: tuple[Boundary, ...] = ()


@dataclass(frozen=True)
class ReviewItem:
    """
    A boundary the splitter found but did not apply.

    Args:
        line_number: The 1-based line in the data file before the split.
        key: The record key of that line.
        headword: The headword of the entry that may start there.
        occurrence: Which repeat of `headword` this is in the line.
        context: The text around the boundary.

    """

    #: The 1-based line in the data file before the split.
    line_number: int
    #: The record key of that line.
    key: str
    #: The headword of the entry that may start there.
    headword: str
    #: Which repeat of `headword` this is in the line, from 1.
    occurrence: int
    #: The text around the boundary.
    context: str


@dataclass(frozen=True)
class SplitReport:
    """
    What one ``split-entries`` run found and did.

    Args:
        split_lines: How many lines were split.
        new_entries: How many lines the splits added.
        review: Boundaries left for a person to check.
        dropped_rows: Ledger rows dropped because no entry held their flag.
        written: Whether the data file and ledger were rewritten.
        unmatched: Accepted boundaries that matched nothing, so a person
            can tell a stale review file.

    """

    #: How many lines were split.
    split_lines: int
    #: How many lines the splits added.
    new_entries: int
    #: Boundaries left for a person to check.
    review: tuple[ReviewItem, ...] = ()
    #: Ledger rows dropped because no entry held their flag.
    dropped_rows: int = 0
    #: Whether the data file and ledger were rewritten.
    written: bool = False
    #: Accepted boundaries that matched nothing.
    unmatched: tuple[Acceptance, ...] = ()
