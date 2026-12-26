"""
Restore the abbreviation ł (Old English *oððe*, "or") that OCR read as ``l``.

In the Old English of an attestation the abbreviation stands alone as a
one-letter word. In citations and sense numbers the same shape is almost
always the digit ``1`` misread as ``l`` (``Bt. 32, l;``, ``(l) an object``),
so a bare ``l`` is only restored when a plain word stands on each side.
"""

from __future__ import annotations

import re

#: Italic and bold spans, which are never restored.
_SPANS = re.compile(r"<(I|B)>.*?</\1>", re.DOTALL)
#: An italic or bold tag.
_TAG = re.compile(r"</?[IB]>")
#: A word of letters, with ``-`` or an apostrophe inside it.
_WORD = r"[^\W\d_](?:[^\W\d_]|[-'\u2019])*"
#: A word, an optional comma or bracket, then space, at the end of the text before.
_BEFORE = re.compile(rf"(?:^|[\s(\[])({_WORD}),?\)?\s+$")
#: A word at the start of the text after.
_AFTER = re.compile(rf"\s*[(\[]?{_WORD}")
#: A one-letter word: no letter, digit, period, hyphen or apostrophe touches it.
_BARE = re.compile(r"(?<![\w.'\u2019-])l(?![\w.'\u2019-])")
#: A capital roman numeral, as in a sense number ``VII. 1 a.``.
_ROMAN = re.compile(r"[IVX]+")
#: A sub-sense label such as ``a.`` right after.
_SENSE_LABEL = re.compile(r"\s*[a-z]\.")
#: A book name next, ``Pet.`` or ``Kings 19``: the ``l`` is a ``1`` (1 Peter).
_BOOK = re.compile(r"\s*[A-Z][a-z]+(?:\.|\s+\d)")
#: How much text on each side is read for the neighbouring words.
_NEIGHBOUR_WIDTH = 40


class LStrokeRestorer:
    """
    Find the ``l`` of a data line that is really ł, and restore it.

    Only the body of a ``key@body@headword`` line is read, and never the
    inside of an italic or bold span. ł is one character, like ``l``, so
    a restored line is as long as before and every offset in it holds.
    """

    def positions(self, line: str) -> list[int]:
        """
        Where `line` holds an ``l`` that should be ł.

        Args:
            line: A whole ``key@body@headword`` line.

        Returns:
            The indexes in `line`, in order.

        """
        key, _, rest = line.partition("@")
        body = rest.rpartition("@")[0]
        offset = len(key) + 1
        outside = _SPANS.sub(lambda m: "\0" * len(m.group(0)), body)
        return [
            offset + m.start()
            for m in _BARE.finditer(outside)
            if self._is_word_between_words(body, m.start())
        ]

    def restore(self, line: str) -> str:
        """
        Replace each such ``l`` in `line` with ł.

        Args:
            line: A whole ``key@body@headword`` line.

        Returns:
            `line`, with the same length, or `line` itself when nothing
            is restored.

        """
        at = self.positions(line)
        if not at:
            return line
        chars = list(line)
        for index in at:
            chars[index] = "ł"
        return "".join(chars)

    @staticmethod
    def _is_word_between_words(body: str, at: int) -> bool:
        """
        Whether the ``l`` at `at` in `body` has a plain word on each side.

        Args:
            body: The body field.
            at: The index of the ``l`` in `body`.

        Returns:
            ``True`` when a word of letters precedes and follows it, the
            word before is not a roman numeral, and neither a sub-sense
            label nor a book name follows.

        """
        before = _TAG.sub("", body[:at])[-_NEIGHBOUR_WIDTH:]
        after = _TAG.sub("", body[at + 1 :])[:_NEIGHBOUR_WIDTH]
        word = _BEFORE.search(before)
        return bool(
            word
            and _AFTER.match(after)
            and not _ROMAN.fullmatch(word.group(1))
            and not _SENSE_LABEL.match(after)
            and not _BOOK.match(after)
        )
