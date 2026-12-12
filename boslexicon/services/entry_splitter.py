"""
Find the entries smashed together on one ``oe_bt.txt`` line, and split them.

Toller's Addenda run short entries one after another, and the data file
sometimes holds a whole run on the line of its first entry, joined by a
``:`` or by nothing at all. Every other line is ``key@body@headword``.
"""

from __future__ import annotations

import re
import unicodedata

from boslexicon.models.entry_split import (
    Boundary,
    Confidence,
    LineSplit,
    SplitPart,
)
from boslexicon.services.folding import fold_headword_ascii

#: A bold span.
_BOLD = re.compile(r"<B>(.*?)</B>")
#: A bold sense marker such as ``I.``, ``II.``, ``B. IV.``, ``a`` or ``3.``.
_SENSE_MARK = re.compile(r"^(?:[A-Z]{1,2}\.? ?)?(?:[IVX]+|[a-z]|\d+)[.,:;]?$")
#: A bold span shaped like a headword: words joined by ``-``, ``'`` or space.
_HEADWORD = re.compile(r"^-?[^\W\d_]+(?:[-' ][^\W\d_]+)*[.,;:]?$")
#: Text that can end one entry: a stop, a colon, a close bracket, or italics.
_ENTRY_END = re.compile(r"(?:[.:\]);]|</I>)$")
#: A cue that the bold word is a reference inside an entry, not a new entry.
_CROSS_REFERENCE = re.compile(
    r"(?:\b(?:v|l|Cf|cf)\.|\bsee|\bhere|\band add|\bto|\band|\bSubstitute(?:</I>)?:?)"
    r"(?:</I>)?[\s,]*$"
)
#: The colon that joins one Addenda entry to the next.
_JOIN = re.compile(r":\s*$")
#: How an Addenda entry opens after its headword.
_OPENER = re.compile(
    r"[.,;:]?\s*(?:<I>(?:Add|Dele|For|Substitute|Take|l\.)|v\.|Cf\.|cf\.)"
)


def _headword_form(bold: str) -> str:
    """
    The last-field spelling of a bold headword.

    Args:
        bold: The text between ``<B>`` and ``</B>``.

    Returns:
        The text before the first ``,`` or ``;``, without a closing stop,
        lower case, with macrons and other marks removed and ``ǣ`` as
        ``æ``, as the last field of ``oe_bt.txt`` spells it.

    """
    first = re.split(r"[,;]", bold)[0].strip().rstrip(".:").lower()
    first = first.replace("ǣ", "æ").replace("ǽ", "æ")
    plain = "".join(
        c for c in unicodedata.normalize("NFD", first) if not unicodedata.combining(c)
    )
    return unicodedata.normalize("NFC", plain)


class EntrySplitter:
    """
    Cut a smashed ``oe_bt.txt`` line into one ``key@body@headword`` line
    per entry.

    A bold word starts a new entry when it is shaped like a headword,
    follows the end of the previous entry rather than a cross-reference
    cue, and sorts at or after the entry before it (Addenda are
    alphabetical). It is ``HIGH`` confidence when a join colon precedes it
    or an Addenda cue (``v.``, ``Add``, ``Dele`` ...) follows it, and
    ``REVIEW`` otherwise.

    Args:
        include_review: Apply ``REVIEW`` boundaries too. Default is to
            leave them for a person to check.

    """

    def __init__(self, *, include_review: bool = False) -> None:
        """
        Choose which confidence tiers to apply.

        Keyword Args:
            include_review: Apply ``REVIEW`` boundaries as well as ``HIGH``.

        """
        #: Whether ``REVIEW`` boundaries are applied.
        self.include_review = include_review

    def boundaries(self, line: str) -> list[Boundary]:
        """
        Every place in `line` where a second entry may start.

        Args:
            line: A whole ``key@body@headword`` line.

        Returns:
            The boundaries, in order, of both confidence tiers.

        """
        key, _, rest = line.partition("@")
        body = rest.rpartition("@")[0]
        offset = len(key) + 1
        spans = list(_BOLD.finditer(body))
        first = body.startswith("<B>")
        previous = fold_headword_ascii(
            _headword_form(spans[0].group(1)) if first and spans else key
        )
        found: list[Boundary] = []
        for span in spans[1:] if first else spans:
            before = body[: span.start()].rstrip()
            word = _headword_form(span.group(1))
            if not self._starts_entry(span.group(1), word, before):
                continue
            folded = fold_headword_ascii(word)
            if folded < previous:
                continue
            previous = folded
            joined = _JOIN.search(before) or _OPENER.match(body, span.end())
            found.append(
                Boundary(
                    offset + span.start(),
                    word,
                    Confidence.HIGH if joined else Confidence.REVIEW,
                )
            )
        return found

    @staticmethod
    def _starts_entry(bold: str, word: str, before: str) -> bool:
        """
        Whether a bold span, by its shape and what precedes it, can open
        an entry.

        Args:
            bold: The text of the bold span.
            word: Its headword form.
            before: The text before the span, right-stripped.

        Returns:
            ``True`` for a headword-shaped word after an entry end and not
            after a cross-reference cue.

        """
        shaped = (
            _HEADWORD.match(bold)
            and not _SENSE_MARK.match(bold)
            and (bold[0].islower() or bold[0] == "-")
            and word
        )
        return bool(
            shaped and _ENTRY_END.search(before) and not _CROSS_REFERENCE.search(before)
        )

    def split(self, line: str) -> LineSplit | None:
        """
        Cut `line` into entries.

        Args:
            line: A whole ``key@body@headword`` line.

        Returns:
            The entries, or ``None`` when no boundary of an applied tier
            was found. The first entry keeps the old key and headword.

        """
        found = self.boundaries(line)
        applied = [
            b for b in found if self.include_review or b.confidence is Confidence.HIGH
        ]
        if not applied:
            return None
        key, _, rest = line.partition("@")
        tail = rest.rpartition("@")[2]
        body_start = len(key) + 1
        body_end = len(line) - len(tail) - 1
        starts = [body_start, *(b.position for b in applied)]
        ends = [*(b.position for b in applied), body_end]
        parts = []
        for index, (start, end) in enumerate(zip(starts, ends, strict=True)):
            text = line[start:end].rstrip().removesuffix(":").rstrip()
            if index == 0:
                parts.append(SplitPart(key, text, tail, start, start + len(text)))
                continue
            word = applied[index - 1].headword
            parts.append(
                SplitPart(
                    fold_headword_ascii(word), text, word, start, start + len(text)
                )
            )
        skipped = tuple(b for b in found if b not in applied)
        return LineSplit(line, tuple(parts), skipped)
