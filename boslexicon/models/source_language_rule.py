"""
The keyword rules for the language of a cited work, and what they decide.

The rule tables and their application are in
:mod:`boslexicon.services.source_language_rules`.
"""

from __future__ import annotations

import re  # noqa: TC003 - the dataclass field annotation needs it at runtime
from dataclasses import dataclass
from typing import Literal

from .abbreviation import SourceLanguage  # noqa: TC001 - as above


@dataclass(frozen=True)
class KeywordRule:
    """
    One keyword pattern and the language it is evidence for.

    Args:
        name: A short name for the evidence list.
        pattern: The pattern searched for.
        language: The language a match is evidence for.
        conflicts: Whether a match lowers the confidence of a verdict for
            another language. Publisher and editor rules do not.

    """

    #: A short name for the evidence list.
    name: str
    #: The pattern searched for.
    pattern: re.Pattern[str]
    #: The language a match is evidence for.
    language: SourceLanguage
    #: Whether a match lowers the confidence of a verdict for another
    #: language.
    conflicts: bool = True


@dataclass(frozen=True)
class RuleOutcome:
    """
    What the keyword rules decided for one description.

    Args:
        language: The language decided.
        evidence: The matches, as ``tier: rule ('text')``.
        confidence: ``low`` for a weak decision or conflicting evidence.

    """

    #: The language decided.
    language: SourceLanguage
    #: The matches, as ``tier: rule ('text')``.
    evidence: tuple[str, ...]
    #: ``low`` for a weak decision or conflicting evidence.
    confidence: Literal["high", "low"]
