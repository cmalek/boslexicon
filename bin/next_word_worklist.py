#!/usr/bin/env python
"""
List every "next/preceding/following word" note for checking against the print edition.

Usage: ``python bin/next_word_worklist.py DATA_FILE OUT_TSV``

One row per note: the line, key, headword, which kind of note it is, the note
in context, the entries before and after in the file (a first guess only, since
the file mixes the print volumes), and an empty ``print_word`` column to fill in.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

NOTE = re.compile(r"(?:See|see|v\.)\s+(?:the\s+)?(next|preceding|following)\s+word")
TAGS = re.compile(r"<[^>]+>")
CONTEXT = 70
COLUMNS = (
    "line", "key", "headword", "kind", "note",
    "file_prev", "file_next", "guess", "print_word",
)  # fmt: skip


def _headword(line: str) -> str:
    return line.rpartition("@")[2].split(",")[0]


def rows(lines: list[str]) -> list[dict[str, str]]:
    """
    Build one row for each note in `lines`.

    Args:
        lines: The ``key@body@headword`` lines of the data file, in order.

    Returns:
        The rows, in file order, keyed by `COLUMNS`.

    """
    out: list[dict[str, str]] = []
    for i, line in enumerate(lines):
        key, _, rest = line.partition("@")
        body = TAGS.sub("", rest.rpartition("@")[0])
        prev = _headword(lines[i - 1]) if i else ""
        nxt = _headword(lines[i + 1]) if i + 1 < len(lines) else ""
        for m in NOTE.finditer(body):
            kind = m.group(1)
            out.append(
                {
                    "line": str(i + 1),
                    "key": key,
                    "headword": _headword(line),
                    "kind": kind,
                    "note": body[max(0, m.start() - CONTEXT) : m.end() + CONTEXT],
                    "file_prev": prev,
                    "file_next": nxt,
                    "guess": prev if kind == "preceding" else nxt,
                    "print_word": "",
                }
            )
    return out


def main(argv: list[str]) -> None:
    """Read the data file in ``argv[0]`` and write the work list to ``argv[1]``."""
    lines = [ln for ln in Path(argv[0]).read_text(encoding="utf-8").split("\n") if ln]
    with Path(argv[1]).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows(lines))


if __name__ == "__main__":
    main(sys.argv[1:])
