"""
Find the bracketed passage a flag sits in.

By the data file's convention a ``[`` ... ``]`` passage is the entry's
etymology. A flag inside one is about etymology text, so the review screen
looks for the words around the flag in the entry's etymology rather than in
its senses.
"""

from __future__ import annotations

import re
from itertools import groupby

from boslexicon.services.entry_ranker import MIN_WORD_LENGTH
from boslexicon.services.folding import fold_text

#: Characters taken on each side of the flag, as in the query window.
WINDOW_CHARS = 60

#: Matches one ``<...>`` markup tag of the raw line.
_TAG = re.compile(r"<[^>]*>")


class BracketPassage:
    """
    Read the words of the ``[`` ... ``]`` passage around a flag.

    A flag written as ``[UNCERTAIN]`` carries brackets of its own; those
    are not the passage's brackets.
    """

    def words(self, raw_line: str, offset: int, flag: str) -> tuple[str, ...]:
        """
        Read the words near `flag` that share its innermost open bracket.

        Args:
            raw_line: The whole raw line.
            offset: The index of the flag string in `raw_line`.
            flag: The flag string.

        Returns:
            The distinct words (folded-distinct, in line order, three
            letters or more, tags removed) within sixty characters of the
            flag on either side and inside the same bracket pair. A
            bracket still open at the end of the line runs to the end of
            the line. Empty when the flag is in no bracket.

        """
        before = raw_line[:offset]
        after = raw_line[offset + len(flag) :]
        if before.endswith("[") and after.startswith("]"):
            before, after = before[:-1], after[1:]
        start = self._open_bracket(before)
        if start is None:
            return ()
        near = (
            _TAG.sub(" ", before[start + 1 :])[-WINDOW_CHARS:]
            + " "
            + _TAG.sub(" ", self._until_close(after))[:WINDOW_CHARS]
        )
        return self._distinct_words(near)

    @staticmethod
    def _open_bracket(text: str) -> int | None:
        """
        Find the innermost ``[`` that `text` leaves open.

        Args:
            text: The line up to the flag.

        Returns:
            Its index, or ``None`` when every ``[`` is closed.

        """
        stack: list[int] = []
        for index, char in enumerate(text):
            if char == "[":
                stack.append(index)
            elif char == "]" and stack:
                stack.pop()
        return stack[-1] if stack else None

    @staticmethod
    def _until_close(text: str) -> str:
        """
        Cut `text` at the ``]`` that closes the open bracket.

        Args:
            text: The line after the flag.

        Returns:
            The text before the closing ``]``, or all of `text` when the
            bracket is never closed.

        """
        depth = 0
        for index, char in enumerate(text):
            if char == "[":
                depth += 1
            elif char == "]":
                if depth == 0:
                    return text[:index]
                depth -= 1
        return text

    @staticmethod
    def _distinct_words(text: str) -> tuple[str, ...]:
        """
        Split `text` into its distinct long-enough words.

        Args:
            text: Tag-free text.

        Returns:
            Letter runs of at least :data:`MIN_WORD_LENGTH` characters,
            each spelling once per folded form, in order.

        """
        seen: dict[str, str] = {}
        for is_letter, chars in groupby(text, key=str.isalpha):
            word = "".join(chars)
            if is_letter and len(word) >= MIN_WORD_LENGTH:
                seen.setdefault(fold_text(word), word)
        return tuple(seen.values())
