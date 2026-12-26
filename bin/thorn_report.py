#!/usr/bin/env python
"""
Report words of ``oe_bt.txt`` whose thorn may have been read as ``b`` or ``p``.

Usage: ``python bin/thorn_report.py DATA_FILE OUT_TSV``

A word is reported when it holds a ``b`` or ``p``, is rare, and swapping one
such letter for þ gives a word the file uses far more often. Only attestation
text is read (never italics, bold or [bracketed] etymology), plus the
headword field. The report is ranked and never changes the data: ``b`` and
``p`` are real letters, and a swap that exists is a lead, not proof.
"""

from __future__ import annotations

import csv
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

SPANS = re.compile(r"<I>.*?</I>|<B>.*?</B>|\[[^\]]*\]", re.DOTALL)
ITALIC = re.compile(r"<I>(.*?)</I>", re.DOTALL)
WORD = re.compile(r"[^\W\d_]+")
CONTEXT = 30
MIN_VARIANT = 8  #: the thorn form must be used at least this often
RATIO = 8  #: and this many times more often than the word as written
MAX_SEEN = 3  #: a word seen more often than this is treated as real
SHORT_VARIANT = 200  #: a two-letter word needs a far commoner variant
SHORT_MAX_SEEN = 5
MAX_ITALIC = 1  #: a word seen more often in italics is English or Latin
COLUMNS = (
    "line", "key", "where", "token", "suggestion",
    "seen", "suggestion_seen", "score", "context",
)  # fmt: skip


def norm(text: str) -> str:
    """Lower-case `text`, drop accents and macrons, and fold the ꝥ sign to þ."""
    folded = unicodedata.normalize("NFD", text.lower())
    kept = "".join(c for c in folded if unicodedata.category(c) != "Mn")
    return kept.replace("ꝥ", "þ")


def _split(line: str) -> tuple[str, str, str]:
    key, _, rest = line.partition("@")
    body, _, head = rest.rpartition("@")
    return key, body, head


def _vocabulary(lines: list[str]) -> tuple[Counter[str], Counter[str]]:
    roman: Counter[str] = Counter()
    italic: Counter[str] = Counter()
    for line in lines:
        body = _split(line)[1]
        roman.update(norm(w) for w in WORD.findall(SPANS.sub(" ", body)))
        for span in ITALIC.findall(body):
            italic.update(norm(w) for w in WORD.findall(span))
    return roman, italic


def _best_swap(
    token: str, roman: Counter[str], italic: Counter[str]
) -> tuple[str, int] | None:
    """The thorn form of `token` and its count, when the swap is worth reporting."""
    seen = roman[norm(token)]
    short = len(norm(token)) < 3  # noqa: PLR2004
    allowed = seen <= (SHORT_MAX_SEEN if short else MAX_SEEN)
    if not allowed or italic[norm(token)] > MAX_ITALIC:
        return None
    best: tuple[str, int] | None = None
    for at, char in enumerate(token):
        if char not in "bBpP":
            continue
        swapped = token[:at] + ("Þ" if char.isupper() else "þ") + token[at + 1 :]
        count = roman[norm(swapped)]
        need = SHORT_VARIANT if short else max(MIN_VARIANT, RATIO * max(seen, 1))
        if count >= need and (best is None or count > best[1]):
            best = (swapped, count)
    return best


def candidates(lines: list[str]) -> list[dict[str, str]]:
    """
    Find the words that may have lost a thorn.

    Args:
        lines: The ``key@body@headword`` lines of the data file.

    Returns:
        One row per word, in file order, keyed by `COLUMNS`.

    """
    roman, italic = _vocabulary(lines)
    rows: list[dict[str, str]] = []
    for number, line in enumerate(lines, 1):
        key, body, head = _split(line)
        outside = SPANS.sub(lambda m: " " * len(m.group(0)), body)
        sources = [("body", body, m) for m in WORD.finditer(outside)] + [
            ("headword", head, m) for m in WORD.finditer(head)
        ]
        for where, text, match in sources:
            found = _best_swap(match.group(0), roman, italic)
            if found is None:
                continue
            seen = roman[norm(match.group(0))]
            rows.append(
                {
                    "line": str(number),
                    "key": key,
                    "where": where,
                    "token": match.group(0),
                    "suggestion": found[0],
                    "seen": str(seen),
                    "suggestion_seen": str(found[1]),
                    "score": f"{found[1] / max(seen, 1):.0f}",
                    "context": text[
                        max(0, match.start() - CONTEXT) : match.end() + CONTEXT
                    ],
                }
            )
    return rows


def main(argv: list[str]) -> None:
    """Read the data file in ``argv[0]``; write the ranked report to ``argv[1]``."""
    lines = [ln for ln in Path(argv[0]).read_text(encoding="utf-8").split("\n") if ln]
    rows = sorted(candidates(lines), key=lambda r: -int(r["score"]))
    with Path(argv[1]).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
