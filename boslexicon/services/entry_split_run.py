"""
Split every smashed line of ``oe_bt.txt`` and keep the ledger in step.

New entries are inserted in key order, after any line that already has
their key, so the file stays sorted and an Addenda entry follows the
main entry it amends.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from boslexicon.models.entry_split import (
    Acceptance,
    Confidence,
    LineSplit,
    ReviewItem,
    SplitPart,
    SplitReport,
)
from boslexicon.reconcile.ledger import atomic_write_text, record_splits

if TYPE_CHECKING:
    from boslexicon.services.entry_splitter import EntrySplitter


class EntrySplitRun:
    """
    Split the smashed lines of a data file, in sorted order.

    The ledger is rewritten before the file, so a failed file write
    leaves a ledger that a re-run still matches: the rows already name
    the split lines, and the re-run splits the file the same way.

    Args:
        splitter: Finds and cuts the entries on a line.
        data_file: The ``oe_bt.txt`` file to split.
        state_dir: Where ``ledger.json`` lives.

    """

    def __init__(
        self, splitter: EntrySplitter, *, data_file: Path, state_dir: Path
    ) -> None:
        """
        Store the collaborators; nothing is read until :meth:`run`.

        Args:
            splitter: Finds and cuts the entries on a line.

        Keyword Args:
            data_file: The ``oe_bt.txt`` file to split.
            state_dir: Where ``ledger.json`` lives.

        """
        #: Finds and cuts the entries on a line.
        self.splitter = splitter
        #: The data file to split.
        self.data_file = Path(data_file)
        #: Where ``ledger.json`` lives.
        self.state_dir = Path(state_dir)

    def run(self, *, dry_run: bool = False) -> SplitReport:
        """
        Split the data file.

        Keyword Args:
            dry_run: Report what would change and write nothing.

        Side Effects:
            Unless `dry_run`, rewrites ``ledger.json`` and then the data
            file, each atomically.

        Returns:
            What was found and done.

        """
        content = self.data_file.read_text(encoding="utf-8")
        trailing = content.endswith("\n")
        lines = content.removesuffix("\n").split("\n")
        splits, review = self._find(lines)
        new_entries = sum(len(s.parts) - 1 for s in splits.values())
        report = SplitReport(
            len(splits),
            new_entries,
            tuple(review),
            unmatched=self._unmatched(lines),
        )
        if dry_run or not splits:
            return report
        dropped = record_splits(
            self.state_dir, {s.source: s.parts for s in splits.values()}
        )
        merged = self._merge(lines, splits)
        atomic_write_text(
            self.data_file, "\n".join(merged) + ("\n" if trailing else "")
        )
        return replace(report, dropped_rows=dropped, written=True)

    def _find(self, lines: list[str]) -> tuple[dict[int, LineSplit], list[ReviewItem]]:
        """
        Split each line that holds more than one entry.

        Args:
            lines: Every data line.

        Returns:
            The splits by 0-based line index, and the review boundaries.

        """
        splits: dict[int, LineSplit] = {}
        review: list[ReviewItem] = []
        for index, line in enumerate(lines):
            split = self.splitter.split(line)
            if split is not None:
                splits[index] = split
            left = (
                split.skipped
                if split is not None
                else [b for b in self.splitter.boundaries(line) if self._left(b)]
            )
            key = line.partition("@")[0]
            review.extend(
                ReviewItem(
                    index + 1,
                    key,
                    b.headword,
                    b.occurrence,
                    b.context,
                )
                for b in left
            )
        return splits, review

    def _unmatched(self, lines: list[str]) -> tuple[Acceptance, ...]:
        """
        The accepted pairs that no boundary in `lines` matches.

        Args:
            lines: Every data line.

        Returns:
            The accepted rows that no boundary matches, in a stable order;
            empty when nothing was accepted.

        """
        if not self.splitter.accepted:
            return ()
        unmatched = set(self.splitter.accepted)
        for line in lines:
            key = line.partition("@")[0]
            for b in self.splitter.boundaries(line):
                unmatched = {a for a in unmatched if not a.matches(key, b)}
        return tuple(
            sorted(
                unmatched, key=lambda a: (a.key, a.headword, a.occurrence, a.context)
            )
        )

    def _left(self, boundary) -> bool:
        """
        Whether the splitter leaves `boundary` for review.

        Args:
            boundary: A boundary the splitter found.

        Returns:
            ``True`` for a ``REVIEW`` boundary when review is not applied.

        """
        return (
            boundary.confidence is Confidence.REVIEW
            and not self.splitter.include_review
        )

    @staticmethod
    def _merge(lines: list[str], splits: dict[int, LineSplit]) -> list[str]:
        """
        Put each split's first entry in place and the rest in key order.

        Args:
            lines: Every data line before the split.
            splits: The splits by 0-based line index.

        Returns:
            The new data lines.

        """
        keys = [line.partition("@")[0] for line in lines]
        added: list[tuple[int, str, int, SplitPart]] = []
        for index, split in splits.items():
            added.extend(
                (bisect_right(keys, part.key), part.key, index, part)
                for part in split.parts[1:]
            )
        added.sort(key=lambda item: item[:3])
        merged: list[str] = []
        cursor = 0
        for gap in range(len(lines) + 1):
            while cursor < len(added) and added[cursor][0] == gap:
                merged.append(added[cursor][3].line)
                cursor += 1
            if gap < len(lines):
                cut = splits.get(gap)
                merged.append(cut.parts[0].line if cut else lines[gap])
        return merged
