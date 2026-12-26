"""Data models for restoring ł in ``oe_bt.txt``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LStrokeChange:
    """
    One ``l`` restored to ł.

    Args:
        line_number: The 1-based line of the data file.
        key: The record key of that line.
        context: The text around the restored ł, with the ł in place.

    """

    #: The 1-based line of the data file.
    line_number: int
    #: The record key of that line.
    key: str
    #: The text around the restored ł, with the ł in place.
    context: str


@dataclass(frozen=True)
class LStrokeReport:
    """
    What a restore run found and did.

    Args:
        changed_lines: How many lines hold at least one restored ł.
        restored: How many ł were restored in all.
        changes: Every restored ł, in file order.
        rows_rekeyed: How many ledger rows were moved to a changed line.
        written: Whether the files were rewritten (``False`` on a dry run
            or when nothing changed).

    """

    #: How many lines hold at least one restored ł.
    changed_lines: int
    #: How many ł were restored in all.
    restored: int
    #: Every restored ł, in file order.
    changes: tuple[LStrokeChange, ...] = ()
    #: How many ledger rows were moved to a changed line.
    rows_rekeyed: int = 0
    #: Whether the files were rewritten.
    written: bool = False
