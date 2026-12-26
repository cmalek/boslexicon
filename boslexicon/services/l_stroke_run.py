"""Restore ł across a whole ``oe_bt.txt`` and keep the ledger in step."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from boslexicon.models.l_stroke import LStrokeChange, LStrokeReport
from boslexicon.reconcile.ledger import atomic_write_text, rekey_lines

if TYPE_CHECKING:
    from boslexicon.services.l_stroke import LStrokeRestorer

#: How much text is shown on each side of a restored ł.
_CONTEXT_WIDTH = 30


class LStrokeRun:
    """
    Restore ł on every line of a data file that needs it.

    The ledger is rewritten before the file, so a failed file write
    leaves rows that already name the restored lines, and a re-run
    restores the file the same way.

    Args:
        restorer: Finds and restores the ł of a line.
        data_file: The ``oe_bt.txt`` file to restore.
        state_dir: Where ``ledger.json`` lives.

    """

    def __init__(
        self, restorer: LStrokeRestorer, *, data_file: Path, state_dir: Path
    ) -> None:
        """
        Store the collaborators; nothing is read until :meth:`run`.

        Args:
            restorer: Finds and restores the ł of a line.

        Keyword Args:
            data_file: The ``oe_bt.txt`` file to restore.
            state_dir: Where ``ledger.json`` lives.

        """
        #: Finds and restores the ł of a line.
        self.restorer = restorer
        #: The data file to restore.
        self.data_file = Path(data_file)
        #: Where ``ledger.json`` lives.
        self.state_dir = Path(state_dir)

    def run(self, *, dry_run: bool = False) -> LStrokeReport:
        """
        Restore ł in the data file.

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
        renamed: dict[str, str] = {}
        changes: list[LStrokeChange] = []
        for index, line in enumerate(lines):
            at = self.restorer.positions(line)
            if not at:
                continue
            lines[index] = self.restorer.restore(line)
            renamed[line] = lines[index]
            key = line.partition("@")[0]
            changes.extend(
                LStrokeChange(index + 1, key, self._around(lines[index], i)) for i in at
            )
        report = LStrokeReport(len(renamed), len(changes), tuple(changes))
        if dry_run or not renamed:
            return report
        rekeyed = rekey_lines(self.state_dir, renamed)
        atomic_write_text(self.data_file, "\n".join(lines) + ("\n" if trailing else ""))
        return replace(report, rows_rekeyed=rekeyed, written=True)

    @staticmethod
    def _around(line: str, at: int) -> str:
        """
        Show the text around index `at` of `line`.

        Args:
            line: A restored line.
            at: The index of a restored ł.

        Returns:
            The surrounding text, on one line.

        """
        return line[max(0, at - _CONTEXT_WIDTH) : at + _CONTEXT_WIDTH + 1]
