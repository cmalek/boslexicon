"""
Apply reviewed thorn corrections to the lines of ``oe_bt.txt``.

A correction in attestation text changes one letter in place. A correction
in the headword field changes the same letter in the field and in the first
bold span, and moves the key with it, so the line must be re-sorted.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from typing import TYPE_CHECKING

from boslexicon.models.thorn_fix import LineFix, ThornRow
from boslexicon.services.folding import fold_headword_ascii

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

#: How much text a report row keeps before its word.
CONTEXT_WIDTH = 30
#: The first bold span of a body.
_FIRST_BOLD = re.compile(r"<B>(.*?)</B>", re.DOTALL)
#: Italic and bold spans and [bracketed] text, where the report never looks.
_SPANS = re.compile(r"<I>.*?</I>|<B>.*?</B>|\[[^\]]*\]", re.DOTALL)
#: A word of letters.
_WORD = re.compile(r"[^\W\d_]+")


def _plain(word: str) -> str:
    """
    Lower-case `word` and drop its accents and macrons.

    Args:
        word: A word of letters.

    Returns:
        The plain lower-case form.

    """
    folded = unicodedata.normalize("NFD", word.lower())
    return "".join(c for c in folded if unicodedata.category(c) != "Mn")


def read_thorn_rows(path: Path) -> list[ThornRow]:
    """
    Read a thorn report, as written by ``bin/thorn_report.py``.

    Args:
        path: The tab-separated report, with its header row.

    Returns:
        One row per line of the report, in order.

    """
    with path.open(encoding="utf-8", newline="") as handle:
        return [
            ThornRow(
                int(r["line"]),
                r["key"],
                r["where"],
                r["token"],
                r["suggestion"],
                r["context"],
            )
            for r in csv.DictReader(handle, delimiter="\t")
        ]


class ThornFixer:
    """
    Apply reviewed thorn rows to one data line at a time.

    A row applies only when the text around its word is found once in the
    line, so a line that has changed since the report is left alone.
    """

    def fix(self, line: str, rows: Sequence[ThornRow]) -> LineFix | None:
        """
        Apply the rows that belong to `line`.

        Every row is matched against the line as it was, so rows close
        together do not spoil each other.

        Args:
            line: A whole ``key@body@headword`` line.
            rows: Reviewed rows; those for other keys are ignored.

        Returns:
            The corrected line with the rows applied, or ``None`` when
            none applied.

        """
        key, _, rest = line.partition("@")
        body, _, head = rest.rpartition("@")
        mine = [r for r in rows if r.key == key]
        edits = self._body_edits(body, [r for r in mine if r.where == "body"])
        applied = {id(row) for row in edits.values()}
        new_body = body
        for start in sorted(edits, reverse=True):
            row = edits[start]
            end = start + len(row.token)
            new_body = new_body[:start] + row.suggestion + new_body[end:]
        new_head = head
        for row in (r for r in mine if r.where == "headword"):
            changed = self._fix_headword(new_body, new_head, row)
            if changed is not None:
                new_body, new_head = changed
                applied.add(id(row))
        if not applied:
            return None
        new_key = key
        if key == fold_headword_ascii(head.split(",")[0]):
            new_key = fold_headword_ascii(new_head.split(",")[0])
        done = tuple(r for r in rows if id(r) in applied)
        return LineFix(f"{new_key}@{new_body}@{new_head}", done)

    @staticmethod
    def _body_edits(body: str, rows: Sequence[ThornRow]) -> dict[int, ThornRow]:
        """
        Find where in `body` each row's word stands.

        Args:
            body: The body field, as it is before any edit.
            rows: The ``body`` rows for this line.

        Returns:
            The index of each word to replace, with its row; only plain text
            counts, as in the report. A row whose
            context is not found exactly once, or whose word cannot be
            told apart, is left out.

        """
        edits: dict[int, ThornRow] = {}
        inside = {i for m in _SPANS.finditer(body) for i in range(m.start(), m.end())}
        for row in rows:
            at = body.find(row.context)
            if at == -1 or body.count(row.context) != 1:
                continue
            spots = [
                m.start()
                for m in re.finditer(
                    rf"(?<![^\W\d_]){re.escape(row.token)}(?![^\W\d_])", row.context
                )
            ]
            # A word 30 or more characters in has its context cut 30 back;
            # nearer the start the context begins at the body's start.
            if at > 0:
                spots = [s for s in spots if s == CONTEXT_WIDTH]
            free = [
                at + s for s in spots if at + s not in edits and at + s not in inside
            ]
            if free:
                edits[free[0]] = row
        return edits

    @staticmethod
    def _fix_headword(body: str, head: str, row: ThornRow) -> tuple[str, str] | None:
        """
        Replace the row's word in the headword field and the first bold span.

        Args:
            body: The body field.
            head: The headword field.
            row: A ``headword`` row.

        Returns:
            The new body and headword field, or ``None`` when either has
            no such word.

        """
        pattern = rf"(?<![^\W\d_]){re.escape(row.token)}(?![^\W\d_])"
        new_head = re.sub(pattern, row.suggestion, head)
        bold = _FIRST_BOLD.match(body)
        if bold is None or new_head == head:
            return None
        at = next(
            i for i, (a, b) in enumerate(zip(row.token, row.suggestion)) if a != b
        )

        def fix_word(match: re.Match[str]) -> str:
            word = match.group(0)
            if (
                _plain(word) != row.token
                or len(word) != len(row.token)
                or word[at] not in "bBpP"
            ):
                return word
            return word[:at] + ("Þ" if word[at].isupper() else "þ") + word[at + 1 :]

        new_bold = _WORD.sub(fix_word, bold.group(1))
        if new_bold == bold.group(1):
            return None
        start, end = bold.span(1)
        return body[:start] + new_bold + body[end:], new_head
