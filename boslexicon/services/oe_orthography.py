"""
Spell Old English the way this project does: with macrons.

bosworthtoller.com marks long vowels with acute accents and marks a long
diphthong with the acute on its second vowel (``eá``, ``ió``, ``eó``, ``ié``).
The parsed entry model spells them with macrons, with the mark on the first
vowel of a diphthong (``ēa``, ``īo``, ``ēo``, ``īe``).
:class:`OEOrthography` converts the site's spelling to that one. It is applied
only to text the parser knows to be Old English; see
:mod:`boslexicon.services.bt_parser`.

``data/oe_bt.txt`` is a different spelling again: it marks a long diphthong on
its second vowel (``heāfod``, ``eā``), so its macrons and the model's
(``hēafod``) differ for diphthongs. Every comparison between the two goes
through :func:`boslexicon.services.folding.fold_text` and its relatives, which
strip marks, so ``heāfod`` and ``hēafod`` fold to the same word. Nothing may
compare them raw.
"""

from __future__ import annotations

import re
import unicodedata

#: Acuted vowel to macron vowel, both cases. ``ǽ`` becomes ``ǣ``.
ACUTE_TO_MACRON = str.maketrans(
    {
        "á": "ā",
        "é": "ē",
        "í": "ī",
        "ó": "ō",
        "ú": "ū",
        "ý": "ȳ",
        "ǽ": "ǣ",
        "Á": "Ā",
        "É": "Ē",
        "Í": "Ī",
        "Ó": "Ō",
        "Ú": "Ū",
        "Ý": "Ȳ",
        "Ǽ": "Ǣ",
    }
)

#: The first vowel of a long diphthong, with the macron it takes.
_FIRST_WITH_MACRON = str.maketrans({"e": "ē", "E": "Ē", "i": "ī", "I": "Ī"})

#: The second vowel of a long diphthong with its acute taken off.
_SECOND_UNMARKED = str.maketrans(
    {"á": "a", "Á": "A", "é": "e", "É": "E", "ó": "o", "Ó": "O"}
)

#: A long diphthong as the site spells it: ``eá``, ``ió``, ``eó`` or ``ié``,
#: in any mix of cases, with the acute on the second vowel.
_SITE_DIPHTHONG = re.compile(r"([eE][áÁóÓ]|[iI][óÓéÉ])")


class OEOrthography:
    """
    Convert acute-accent Old English spelling to macron spelling.

    Stateless: one instance can be shared. The caller decides which text is
    Old English and passes only that.

    The diphthong rule is purely orthographic. A prefix followed by an acuted
    vowel that the site writes unhyphenated (``ge`` + ``á`` in ``geáhnode``)
    looks like the diphthong ``eá`` and becomes ``gēahnode``; the rule does not
    try to tell the two apart.

    """

    def to_macrons(self, text: str) -> str:
        """
        Convert Old English `text` from acutes to macrons.

        A long diphthong (``eá``, ``ió``, ``eó``, ``ié``) is converted first, to
        a macron on its first vowel and the case of each letter kept. Every
        other acuted vowel then becomes its macron. Marks other than the acute
        are left as they are. Converting twice gives the same result.

        Args:
            text: Old English text, composed or decomposed.

        Returns:
            The text in NFC with macrons in place of acutes.

        """
        composed = unicodedata.normalize("NFC", text)
        swapped = _SITE_DIPHTHONG.sub(self._swap_diphthong, composed)
        return unicodedata.normalize("NFC", swapped.translate(ACUTE_TO_MACRON))

    def to_macrons_outside_brackets(self, text: str) -> str:
        """
        Convert `text` except for passages in square brackets.

        The grammar line of an entry holds forms outside its brackets and the
        cognates and glosses inside them, which are not Old English.

        Args:
            text: A grammar line.

        Returns:
            The text in NFC with the unbracketed parts converted by
            :meth:`to_macrons`. A bracketed passage (nested brackets by
            depth, an unclosed one to the end) is composed to NFC but
            otherwise kept as it is.

        """
        return "".join(
            unicodedata.normalize("NFC", part) if bracketed else self.to_macrons(part)
            for part, bracketed in self._segments(text)
        )

    def to_macrons_except(self, text: str, spans: list[tuple[int, int]]) -> str:
        """
        Convert `text` except for the given spans.

        Args:
            text: Old English text in NFC, such as a run of an example.
            spans: ``(start, end)`` offsets into `text` to keep as they are,
                in order and not overlapping.

        Returns:
            The text with every part outside `spans` converted by
            :meth:`to_macrons` and the spans composed to NFC.

        """
        parts: list[str] = []
        cursor = 0
        for start, end in spans:
            parts.append(self.to_macrons(text[cursor:start]))
            parts.append(unicodedata.normalize("NFC", text[start:end]))
            cursor = end
        parts.append(self.to_macrons(text[cursor:]))
        return "".join(parts)

    @staticmethod
    def _segments(text: str) -> list[tuple[str, bool]]:
        """
        Split `text` into runs inside and outside square brackets.

        Args:
            text: Any text.

        Returns:
            ``(run, bracketed)`` pairs in order. A bracketed run holds its
            brackets and any nested ones; a ``]`` with no opening ``[`` is
            ordinary text.

        """
        segments: list[tuple[str, bool]] = []
        depth = 0
        start = 0
        for index, char in enumerate(text):
            if char == "[":
                if depth == 0 and index > start:
                    segments.append((text[start:index], False))
                    start = index
                depth += 1
            elif char == "]" and depth:
                depth -= 1
                if depth == 0:
                    segments.append((text[start : index + 1], True))
                    start = index + 1
        if start < len(text):
            segments.append((text[start:], depth > 0))
        return segments

    @staticmethod
    def _swap_diphthong(match: re.Match[str]) -> str:
        """
        Move a diphthong's acute from its second vowel to its first.

        Args:
            match: A match of the site diphthong pattern.

        Returns:
            The diphthong with a macron on the first vowel and the second
            vowel unmarked.

        """
        pair = match.group()
        return pair[0].translate(_FIRST_WITH_MACRON) + pair[1].translate(
            _SECOND_UNMARKED
        )
