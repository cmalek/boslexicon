"""
Spell Old English the way this project does: with macrons.

bosworthtoller.com marks long vowels with acute accents and marks a long
diphthong with the acute on its second vowel (``eá``, ``ió``, ``eó``, ``ié``).
The rest of this project, and the dictionary data file, use macrons, with the
mark on the first vowel of a diphthong (``ēa``, ``īo``, ``ēo``, ``īe``).
:class:`OEOrthography` converts the first spelling to the second. It is applied
only to text the parser knows to be Old English; see
:mod:`boslexicon.services.bt_parser`.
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

#: One square-bracketed passage, or an unclosed one running to the end.
_BRACKETED = re.compile(r"(\[[^\]]*(?:\]|$))")


class OEOrthography:
    """
    Convert acute-accent Old English spelling to macron spelling.

    Stateless: one instance can be shared. The caller decides which text is
    Old English and passes only that.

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
        return swapped.translate(ACUTE_TO_MACRON)

    def to_macrons_outside_brackets(self, text: str) -> str:
        """
        Convert `text` except for passages in square brackets.

        The grammar line of an entry holds forms outside its brackets and the
        cognates and glosses inside them, which are not Old English.

        Args:
            text: A grammar line.

        Returns:
            The text with the unbracketed parts converted by
            :meth:`to_macrons`; bracketed passages are kept as they are.

        """
        parts = _BRACKETED.split(text)
        return "".join(
            part if part.startswith("[") else self.to_macrons(part) for part in parts
        )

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
