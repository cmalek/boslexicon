"""Data models for applying reviewed thorn corrections to ``oe_bt.txt``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThornRow:
    """
    One reviewed correction, as a thorn report row.

    Args:
        line_number: The 1-based line the report found it on.
        key: The record key of that line.
        where: ``body`` for attestation text, or ``headword`` for the
            headword field.
        token: The word as written, with a ``b`` or ``p``.
        suggestion: The same word with that letter as þ.
        context: The text around the word, as the report cut it.

    """

    #: The 1-based line the report found it on.
    line_number: int
    #: The record key of that line.
    key: str
    #: ``body`` or ``headword``.
    where: str
    #: The word as written.
    token: str
    #: The word with its thorn restored.
    suggestion: str
    #: The text around the word.
    context: str


@dataclass(frozen=True)
class LineFix:
    """
    A data line after its reviewed corrections.

    Args:
        line: The corrected line.
        applied: The rows that were applied to it.

    """

    #: The corrected line.
    line: str
    #: The rows that were applied to it.
    applied: tuple[ThornRow, ...]


@dataclass(frozen=True)
class ThornFixReport:
    """
    What a thorn-fix run found and did.

    Args:
        fixed_lines: How many lines changed.
        applied: How many rows were applied.
        moved_lines: How many lines moved because their key changed.
        rows_rekeyed: How many ledger rows were moved to a changed line.
        unmatched: The rows that matched nothing (already applied, a
            changed line, or a case that needs a hand fix).
        written: Whether the files were rewritten.

    """

    #: How many lines changed.
    fixed_lines: int
    #: How many rows were applied.
    applied: int
    #: How many lines moved because their key changed.
    moved_lines: int = 0
    #: How many ledger rows were moved to a changed line.
    rows_rekeyed: int = 0
    #: The rows that matched nothing.
    unmatched: tuple[ThornRow, ...] = ()
    #: Whether the files were rewritten.
    written: bool = False
