"""
Models for Bosworth-Toller's list of abbreviations.

``data/bosworth_and_toller_abbreviations.json`` lists the abbreviations the
dictionary uses for the works it quotes. :class:`Abbreviation` is one record
of that list; :class:`AttributionMatch` is a place where an example's text
names one; :class:`SourceLanguageVerdict` says which language the texts of a
cited work are in (not the language its description is written in).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SourceLanguage(StrEnum):
    """The language of the texts an abbreviation cites."""

    #: Old English (Anglo-Saxon).
    OE = "oe"
    #: Middle English (and the early English the 19th century called Old).
    ME = "me"
    #: Old Norse or Icelandic.
    ON = "on"
    #: Gothic.
    GOTH = "goth"
    #: Old Saxon.
    OSAX = "osax"
    #: Old High German.
    OHG = "ohg"
    #: Another Germanic language (Old Frisian, Old Low German, ...).
    OTHER_GERMANIC = "other_germanic"
    #: Latin.
    LAT = "lat"
    #: Any other language, or a work with no evidence of its language.
    OTHER = "other"
    #: A journal, series or reference work: it cites no texts of its own.
    NOT_A_TEXT = "not_a_text"


class _Frozen(BaseModel):
    """Base for the abbreviation models: immutable once built."""

    #: Pydantic settings: instances cannot be changed after construction.
    model_config = ConfigDict(frozen=True)


class Abbreviation(_Frozen):
    """One record of the abbreviations list, HTML entities unescaped."""

    #: The heading as printed, such as ``Blickl. Homl. or Homl. Blick.``.
    heading: str
    #: Every spelling the heading stands for, such as ``Blickl. Homl.``.
    spellings: tuple[str, ...] = ()
    #: The description of the work, or a cross-reference such as ``v. X``.
    text: str
    #: The record's index in the file; ``v. preceding`` refers to it.
    position: int = Field(ge=0)


class AttributionMatch(_Frozen):
    """A known abbreviation in a text, followed by a reference."""

    #: The record the abbreviation names (the first, when several match).
    abbreviation: Abbreviation
    #: Offset of the abbreviation's first character in the text.
    start: int = Field(ge=0)
    #: Offset just past the abbreviation's last character.
    end: int = Field(ge=0)


class SourceLanguageVerdict(_Frozen):
    """The language of the texts an abbreviation record cites."""

    #: The language decided.
    language: SourceLanguage
    #: The rules or keywords that decided it, in the order they applied.
    evidence: tuple[str, ...] = ()
    #: The heading followed for a cross-reference, or ``None``.
    resolved_via: str | None = None
    #: ``low`` when the rules disagreed or only weak evidence was found.
    confidence: Literal["high", "low"] = "high"
