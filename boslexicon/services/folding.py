"""
Text folds for comparing Old English spellings.

Three folds, because they answer different questions. :func:`fold_headword`
ignores hyphens and spaces, so ``ge-hende`` equals ``gehende``.
:func:`fold_text` keeps them, so matching query words against sense text
never glues words together across a word boundary.
:func:`fold_headword_ascii` also spells ``æ``, ``þ`` and ``œ`` the way the
data file's ASCII record keys do, so ``aefdyne`` equals ``æf-dȳne``. This module imports
nothing from :mod:`boslexicon.reconcile`, so that package can import it.
"""

from __future__ import annotations

import re
import unicodedata

#: Folds ``ð``, ``Ð``, ``þ``, and ``Þ`` to one character, so the site is
#: treated as matching either one. No other letter is folded by this table.
ETH_THORN_FOLD = str.maketrans({"ð": "þ", "Ð": "þ", "þ": "þ", "Þ": "þ"})

#: Spells the letters of a folded headword the way the data file's ASCII
#: record keys do (``æ`` as ``ae``, ``þ`` as ``th``, ``œ`` as ``oe``), and
#: drops the marks a headword may carry around optional letters or doubt:
#: ``(``, ``)``, ``[``, ``]``, ``?``, ``=`` and ``'``. Applied after
#: :func:`fold_headword`, which has already lowercased the text, removed
#: accents (``ǣ`` becomes ``æ``) and read ``ð`` as ``þ``.
ASCII_KEY_FOLD = str.maketrans(
    {"æ": "ae", "þ": "th", "œ": "oe"} | dict.fromkeys("()[]?='")
)

#: Words shorter than this are too common to tell entries or passages apart.
MIN_WORD_LENGTH = 3

#: Matches one ``<...>`` markup tag of a raw line.
TAG_PATTERN = re.compile(r"<[^>]*>")

#: One letter with any combining marks (U+0300-U+036F) on it.
_LETTER = r"(?:[^\W\d_][\u0300-\u036f]*)"

#: The shared word rule: a run of letters, or letter runs joined by single
#: hyphens (``ān-līpig``). A space, digit, punctuation mark, or a hyphen
#: with no letter on both sides ends a word.
WORD_PATTERN = re.compile(rf"{_LETTER}+(?:-{_LETTER}+)*")


def word_forms(text: str) -> set[str]:
    """
    Collect the folded forms a query word may match in `text`.

    The word rule is :data:`WORD_PATTERN`. A query word matches a word
    whole (``ān-līpig`` matches ``ān-līpig``) or one hyphen-separated part
    of it (``hende`` matches ``ge-hende``); it never matches across a space
    (``gehende`` does not match ``ge hende``) or glues parts together
    (``gehende`` does not match ``ge-hende``). The sense matcher and the
    entry pane's underlining both use this rule.

    Args:
        text: Any text.

    Returns:
        The folded whole words and the folded parts of hyphenated words.

    """
    forms: set[str] = set()
    for match in WORD_PATTERN.finditer(fold_text(text)):
        word = match.group()
        forms.add(word)
        forms.update(word.split("-"))
    return forms


def fold_text(text: str) -> str:
    """
    Fold `text` for matching: no accents, no case, ``ð`` read as ``þ``.

    Args:
        text: Any text.

    Returns:
        `text` decomposed (NFD), stripped of combining marks, lowercased,
        with ``ð`` read as ``þ``. Spaces and hyphens are kept.

    """
    decomposed = unicodedata.normalize("NFD", text)
    bare = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return bare.lower().translate(ETH_THORN_FOLD)


def fold_headword(text: str) -> str:
    """
    Fold a headword so spellings that differ only in hyphens, spaces,
    accents, or case compare equal.

    Args:
        text: A headword or a search token.

    Returns:
        :func:`fold_text` of `text` with every hyphen and space removed.

    """
    return fold_text(text).replace("-", "").replace(" ", "")


def fold_headword_ascii(text: str) -> str:
    """
    Fold a headword or a record key so the two spellings compare equal.

    Record keys are ASCII (``aefdyne`` for ``æf-dȳne``, ``cwithan`` for
    ``cwīðan``); site headwords keep ``æ``, ``þ`` and ``ð``.

    Args:
        text: A headword, a record key, or a search token.

    Returns:
        :func:`fold_headword` of `text` translated by
        :data:`ASCII_KEY_FOLD`.

    """
    return fold_headword(text).translate(ASCII_KEY_FOLD)
