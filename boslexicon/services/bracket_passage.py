"""
Find the bracketed passage a flag sits in.

By the data file's convention a ``[`` ... ``]`` passage is the entry's
etymology. A flag inside one is about etymology text, so the review screen
looks for the words around the flag in the entry's etymology rather than in
its senses.
"""

from __future__ import annotations

import html
import re
import unicodedata
from itertools import groupby

from boslexicon.services.folding import MIN_WORD_LENGTH, TAG_PATTERN, fold_text

#: Characters taken on each side of the flag, as in the query window.
WINDOW_CHARS = 60

#: Matches the letters at the start of a window, the end of a cut word.
_LEADING_WORD = re.compile(r"^[^\W\d_]+")

#: Matches the letters at the end of a window, the start of a cut word.
_TRAILING_WORD = re.compile(r"[^\W\d_]+$")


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
            letters or more, tags removed, entities read, composed to NFC)
            within sixty characters of the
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
        left = self._window(self._clean(before[start + 1 :]), nearest_last=True)
        right = self._window(self._clean(self._until_close(after)), nearest_last=False)
        return self._distinct_words(f"{left} {right}")

    @staticmethod
    def _clean(text: str) -> str:
        """
        Make bracket text comparable: tags out, entities read, NFC.

        Args:
            text: Raw text from one side of the flag.

        Returns:
            `text` with each tag replaced by a space, HTML entities such as
            ``&ccedil;`` read as their characters, and composed (NFC), so
            letters and the marks on them form one word.

        """
        return unicodedata.normalize("NFC", html.unescape(TAG_PATTERN.sub(" ", text)))

    @staticmethod
    def _window(text: str, *, nearest_last: bool) -> str:
        """
        Keep the sixty characters of `text` nearest the flag, whole words only.

        A word the window cuts in two is dropped, so the fragment is not
        taken for a word. A window that reaches the end of `text` (the
        bracket's own edge) cuts nothing.

        Args:
            text: The tag-free text between the bracket and the flag, or
                between the flag and the closing bracket.

        Keyword Args:
            nearest_last: ``True`` for the text before the flag (its last
                characters are nearest), ``False`` for the text after it.

        Returns:
            The window's text.

        """
        if len(text) <= WINDOW_CHARS:
            return text
        if nearest_last:
            kept, cut = text[-WINDOW_CHARS:], text[-WINDOW_CHARS - 1]
            if cut.isalpha() and kept[0].isalpha():
                kept = _LEADING_WORD.sub("", kept)
            return kept
        kept, cut = text[:WINDOW_CHARS], text[WINDOW_CHARS]
        if cut.isalpha() and kept[-1].isalpha():
            kept = _TRAILING_WORD.sub("", kept)
        return kept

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
