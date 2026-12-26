"""Apply reviewed thorn corrections to a whole ``oe_bt.txt``, keeping it sorted."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from boslexicon.models.thorn_fix import ThornFixReport, ThornRow
from boslexicon.reconcile.ledger import atomic_write_text, rekey_lines

if TYPE_CHECKING:
    from collections.abc import Sequence

    from boslexicon.services.thorn_fix import ThornFixer


def _signature(row: ThornRow) -> tuple[str, str, str, str, str]:
    """
    Name what a row says, apart from the line it was found on.

    Args:
        row: A reviewed row.

    Returns:
        Its key, place, word, suggestion and context.

    """
    return (row.key, row.where, row.token, row.suggestion, row.context)


class ThornFixRun:
    """
    Apply reviewed thorn rows to the lines of a data file.

    A line whose key changes is moved to its sorted place, after any line
    that already has the new key. The ledger is rewritten before the file,
    so a failed file write leaves rows that a re-run still matches.

    Args:
        fixer: Applies the rows to one line.
        data_file: The ``oe_bt.txt`` file to correct.
        state_dir: Where ``ledger.json`` lives.

    """

    def __init__(self, fixer: ThornFixer, *, data_file: Path, state_dir: Path) -> None:
        """
        Store the collaborators; nothing is read until :meth:`run`.

        Args:
            fixer: Applies the rows to one line.

        Keyword Args:
            data_file: The ``oe_bt.txt`` file to correct.
            state_dir: Where ``ledger.json`` lives.

        """
        #: Applies the rows to one line.
        self.fixer = fixer
        #: The data file to correct.
        self.data_file = Path(data_file)
        #: Where ``ledger.json`` lives.
        self.state_dir = Path(state_dir)

    def run(self, rows: Sequence[ThornRow], *, dry_run: bool = False) -> ThornFixReport:
        """
        Apply `rows` to the data file.

        Args:
            rows: The reviewed rows of a thorn report.

        Keyword Args:
            dry_run: Report what would change and write nothing.

        Side Effects:
            Unless `dry_run`, rewrites ``ledger.json`` and ``run.json``,
            and then the data file, each atomically.

        Returns:
            What was found and done.

        """
        content = self.data_file.read_text(encoding="utf-8")
        trailing = content.endswith("\n")
        lines = content.removesuffix("\n").split("\n")
        by_key: dict[str, list[ThornRow]] = defaultdict(list)
        for row in rows:
            by_key[row.key].append(row)
        renamed: dict[str, str] = {}
        applied: list[ThornRow] = []
        kept: list[str] = []
        moved: list[str] = []
        for line in lines:
            key = line.partition("@")[0]
            fixed = self.fixer.fix(line, by_key[key]) if key in by_key else None
            if fixed is None:
                kept.append(line)
                continue
            renamed[line] = fixed.line
            applied.extend(fixed.applied)
            if fixed.line.partition("@")[0] == key:
                kept.append(fixed.line)
            else:
                moved.append(fixed.line)
        merged = self._merge(kept, moved)
        # Two lines with one key can share a row's word and context: a row
        # counts as matched when an identical one was applied.
        done = {_signature(r) for r in applied}
        unmatched = tuple(r for r in rows if _signature(r) not in done)
        report = ThornFixReport(
            len(renamed),
            len(rows) - len(unmatched),
            len(moved),
            unmatched=unmatched,
        )
        if dry_run or not renamed:
            return report
        rekeyed = rekey_lines(self.state_dir, renamed)
        atomic_write_text(
            self.data_file, "\n".join(merged) + ("\n" if trailing else "")
        )
        return replace(report, rows_rekeyed=rekeyed, written=True)

    @staticmethod
    def _merge(kept: list[str], moved: list[str]) -> list[str]:
        """
        Insert each moved line after the last line with its key or a lower one.

        Args:
            kept: Lines that stay where they are, in key order.
            moved: Lines whose key changed, in file order.

        Returns:
            All lines, in key order.

        """
        merged = list(kept)
        keys = [line.partition("@")[0] for line in merged]
        for line in moved:
            key = line.partition("@")[0]
            at = bisect_right(keys, key)
            keys.insert(at, key)
            merged.insert(at, line)
        return merged
