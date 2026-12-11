"""
Evidence for reading ``ge`` + acuted vowel as the prefix, not a diphthong.

The site writes a prefixed word without its hyphen in running text
(``geáhnode``), where it looks like the long diphthong ``eá``. A known stem
printed as ``ge-`` + a long vowel (``ge-āhnian``) is the evidence for the
prefix reading; see ``doc/source/adr/0006-*.rst``.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class GeStemKind(StrEnum):
    """Where a stem's evidence comes from, strongest first."""

    #: A form printed ``ge-`` + a marked long vowel (``ge-āgnian``).
    MARKED = "marked"
    #: A ``ge-`` form printed unmarked (``ge-axian``) whose stem is marked in
    #: another headword (``āxian``).
    UNMARKED = "unmarked"
    #: A variant after a marked headword (``-āhnian`` after ``ge-āgnian``).
    VARIANT = "variant"


class GeStem(BaseModel):
    """One stem known to follow the ``ge-`` prefix with a long vowel."""

    #: Immutable once built.
    model_config = ConfigDict(frozen=True)

    #: The printed form the stem was read from, such as ``ge-āhnian``.
    form: str
    #: Where the evidence comes from.
    kind: GeStemKind


class GeStemMatch(BaseModel):
    """A token read as ``ge-`` + long vowel, and the stem that showed it."""

    #: Immutable once built.
    model_config = ConfigDict(frozen=True)

    #: The folded stem that matched, such as ``ahnian``.
    stem: str
    #: The stem's evidence.
    evidence: GeStem
    #: ``exact`` when the token is ``ge`` + the stem, ``skeleton`` when its
    #: consonants and a regular ending agree.
    how: Literal["exact", "skeleton"]
