"""
Match a hyphen-less ``ge`` + long-vowel token against known ``ge-`` stems.

A token matches a stem exactly (``geáhnian``, stem ``āhnian``) or by its
consonant skeleton followed by a regular ending of the stem's class
(``geáhnode``: skeleton ``hn`` and the weak-verb ending ``-ode``). The
skeleton ignores vowels after the first, so dialect spellings of one stem
(``-axian``/``-acsian``, ``-ascade``/``-ascodon``) agree.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..models.ge_prefix import GeStemMatch
from .folding import fold_text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from ..models.ge_prefix import GeStem

#: Vowels, dropped from a skeleton.
_VOWELS = frozenset("aeiouyæœ")

#: A token that may be ``ge`` + long vowel: ``ge`` and an acuted ``á``/``ó``.
_GE_TOKEN = re.compile(r"[gG][eE]([áÁóÓ][^\W\d_]*)")

#: Consonants a root needs before ``a`` may stand for its ``æ``.
_DIALECT_CONSONANTS = 2

#: Infinitive suffixes of a weak class-2 verb, longest first.
_WEAK_TWO = ("igean", "igan", "ian")

#: Endings that may follow a stem's root, by the stem's class. A weak
#: class-2 verb keeps its ``i``/``ig`` or takes ``-od``/``-ad``/``-ung``; a
#: bare ``i`` is not enough (``geárríme`` is not ``ge-ārian``).
ENDINGS: dict[str, tuple[str, ...]] = {
    "weak2": ("ia", "ie", "ig", "od", "ad", "ed", "ud", "ung", "ast", "aþ"),
    "verb": ("an", "e", "est", "eþ", "aþ", "ende", "en", "on", "de", "te", "ed", "od"),
    "nominal": (
        "",
        "e",
        "es",
        "a",
        "um",
        "an",
        "ne",
        "ra",
        "re",
        "u",
        "o",
        "ena",
        "ost",
        "or",
    ),
}


def skeleton(text: str) -> str:
    """
    Reduce a word to its consonants, for dialect-tolerant comparison.

    Args:
        text: A word.

    Returns:
        The folded word with ``x`` read as ``ks`` and ``c`` as ``k`` (so
        ``acsian`` and ``axian`` agree), vowels and non-letters
        dropped and doubled consonants written once.

    """
    out: list[str] = []
    for char in fold_text(text).replace("x", "ks").replace("c", "k"):
        if char in _VOWELS or not char.isalpha() or (out and out[-1] == char):
            continue
        out.append(char)
    return "".join(out)


class GeStemMatcher:
    """
    Tell whether a ``ge`` + acuted-vowel token is the prefix + a long vowel.

    Stateless. A stem matches when the token's remainder after ``ge``,
    folded, equals it, or when the remainder begins with the stem's root
    (the stem less its infinitive suffix), compared by skeleton with the
    same first vowel (``a`` also matching a stem in ``æ`` whose root has at
    least two consonants), and continues
    with an ending of the stem's class.
    """

    def match(self, token: str, stems: Mapping[str, GeStem]) -> GeStemMatch | None:
        """
        Find the stem that shows `token` is ``ge-`` + a long vowel.

        Args:
            token: One word as the site prints it, such as ``geáhnode``.
            stems: Folded stems to their evidence, strongest first.

        Returns:
            The exact match, else the first skeleton match, else ``None``
            (read the token as the diphthong). A token that is not ``ge`` +
            ``á``/``ó`` never matches.

        """
        found = _GE_TOKEN.fullmatch(token)
        if found is None:
            return None
        remainder = fold_text(found.group(1))
        if remainder in stems:
            return GeStemMatch(stem=remainder, evidence=stems[remainder], how="exact")
        for stem, evidence in stems.items():
            if self._skeleton_match(remainder, stem):
                return GeStemMatch(stem=stem, evidence=evidence, how="skeleton")
        return None

    @staticmethod
    def _skeleton_match(remainder: str, stem: str) -> bool:
        """
        Compare a remainder with a stem by root skeleton and ending.

        Args:
            remainder: The folded token after ``ge``.
            stem: A folded stem.

        Returns:
            ``True`` when some prefix of `remainder` has the root's skeleton
            and the rest starts with an ending of a verb stem's class, or is
            exactly one ending (or nothing) for a noun or adjective stem.

        """
        if remainder[0] != stem[0].replace("æ", "a"):
            return False
        root, endings = GeStemMatcher._root(stem)
        target = skeleton(root)
        if remainder[0] != stem[0] and len(target) < _DIALECT_CONSONANTS:
            # ``ā`` for ``ǣ`` needs more than one consonant: ``tōgēanes`` is
            # not ``ge-ǣnan``, though ``geáscodon`` is ``ge-ǣsce``.
            return False
        nominal = endings is ENDINGS["nominal"]
        for cut in range(1, len(remainder) + 1):
            if remainder[cut - 1] in _VOWELS or skeleton(remainder[:cut]) != target:
                # The root ends on a consonant, so a vowel after it belongs
                # to the ending: "andȳne" is not "andy" + "-ne".
                continue
            rest = remainder[cut:]
            # A verb's ending may run on (-od-e, -ig-ende); a noun's or
            # adjective's must end the word, so gēan-dȳne is no ge- + ānd-.
            if (rest in endings) if nominal else rest.startswith(endings):
                return True
        return False

    @staticmethod
    def _root(stem: str) -> tuple[str, tuple[str, ...]]:
        """
        Split a stem into its root and the endings that may follow it.

        Args:
            stem: A folded stem.

        Returns:
            The root and its class's endings: a weak class-2 verb without
            ``-ian``/``-igan``/``-igean``, another verb without ``-an``, or
            the whole stem as a noun or adjective.

        """
        for suffix in _WEAK_TWO:
            if stem.endswith(suffix):
                return stem.removesuffix(suffix), ENDINGS["weak2"]
        if stem.endswith("an"):
            return stem.removesuffix("an"), ENDINGS["verb"]
        return stem, ENDINGS["nominal"]
